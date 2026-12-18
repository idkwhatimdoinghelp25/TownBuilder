"""Read-only actual TownBuilder geometry checks; never rebuild map surfaces."""
import math
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def sampler(base):
    groups = {key: ([], []) for key in ('terrain', 'road', 'building')}
    for obj in base.all_objects:
        if obj.type != 'MESH' or any(obj.get(key) for key in ('tl_owner', 'ss_owner', 'sgw_owner')):
            continue
        if obj.name.startswith(('1GRASS', '1DIRT', '1CONCRETE')):
            kind = 'terrain'
        elif obj.name.startswith('1ROAD'):
            kind = 'road'
        elif obj.name.startswith('HOUSE_'):
            kind = 'building'
        else:
            continue
        if obj.modifiers or obj.constraints:
            raise ValueError('Base surface/building has modifiers or constraints; verified geometry required, nothing auto-applied')
        vertices, faces = groups[kind]
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        obj.data.calc_loop_triangles()
        faces.extend(tuple(offset + i for i in tri.vertices) for tri in obj.data.loop_triangles)

    def tree(kind, flat=False):
        vertices, faces = groups[kind]
        if flat:
            vertices = [(v.x, v.y, 0.) for v in vertices]
            faces = [tri for tri in faces if abs(
                (vertices[tri[1]][0] - vertices[tri[0]][0]) * (vertices[tri[2]][1] - vertices[tri[0]][1]) -
                (vertices[tri[1]][1] - vertices[tri[0]][1]) * (vertices[tri[2]][0] - vertices[tri[0]][0])) > 1e-8]
        return BVHTree.FromPolygons(vertices, faces, all_triangles=True) if faces else None

    terrain, road = tree('terrain'), tree('road')
    flat_road, flat_building = tree('road', True), tree('building', True)
    if flat_road is None:
        raise ValueError('No actual 1ROAD mesh; unsafe placement refused')

    def height(x, y):
        for bvh in (terrain, road):
            if bvh:
                hit, normal, _, _ = bvh.ray_cast(Vector((x, y, 10000)), Vector((0, 0, -1)))
                if hit is not None and normal.z > .2:
                    return hit.z
        raise ValueError('No upward map ground at pole location')

    def distance(bvh, x, y):
        if bvh is None:
            return math.inf
        hit, _, _, value = bvh.find_nearest(Vector((x, y, 0)))
        return value if hit is not None else math.inf

    height.road_distance = lambda x, y: distance(flat_road, x, y)
    height.building_distance = lambda x, y: distance(flat_building, x, y)
    return height