"""Read-only actual-scene terrain, road and building footprint queries."""
import math
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def sampler(base):
    groups={key:([],[]) for key in ('terrain','road','house')}
    for obj in base.all_objects:
        if obj.type!='MESH' or obj.get('sgw_owner') or obj.get('ss_owner'): continue
        if obj.name.startswith(('1GRASS','1DIRT','1CONCRETE')): key='terrain'
        elif obj.name.startswith('1ROAD'): key='road'
        elif obj.name.startswith('HOUSE_'): key='house'
        else: continue
        if obj.modifiers:
            raise ValueError('Base surface/building modifiers require applied verified geometry before placement')
        vertices,faces=groups[key]
        offset=len(vertices)
        vertices.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        obj.data.calc_loop_triangles()
        faces.extend(tuple(offset+i for i in tri.vertices) for tri in obj.data.loop_triangles)
    def tree(key,flat=False):
        vertices,faces=groups[key]
        if flat:
            vertices=[(v.x,v.y,0.) for v in vertices]
            faces=[tri for tri in faces if abs(
                (vertices[tri[1]][0]-vertices[tri[0]][0])*(vertices[tri[2]][1]-vertices[tri[0]][1])-
                (vertices[tri[1]][1]-vertices[tri[0]][1])*(vertices[tri[2]][0]-vertices[tri[0]][0]))>1e-8]
        return BVHTree.FromPolygons(vertices,faces,all_triangles=True) if faces else None
    terrain,road,flat_road,flat_house=tree('terrain'),tree('road'),tree('road',True),tree('house',True)
    if flat_road is None: raise ValueError('No actual 1ROAD mesh footprint; unsafe placement refused')
    def height(x,y):
        for t in (terrain,road):
            if t:
                hit,_,_,_=t.ray_cast(Vector((x,y,10000)),Vector((0,0,-1)))
                if hit is not None: return hit.z
        raise ValueError('No actual map ground at requested pole position')
    def distance(t,x,y):
        if t is None: return math.inf
        hit,_,_,dist=t.find_nearest(Vector((x,y,0)))
        return dist if hit is not None else math.inf
    height.road_distance=lambda x,y:distance(flat_road,x,y)
    height.building_distance=lambda x,y:distance(flat_house,x,y)
    return height