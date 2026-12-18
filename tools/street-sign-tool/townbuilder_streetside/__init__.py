bl_info = {
    "name": "TownBuilder Streetside (separate companion)", "author": "TownBuilder Streetside",
    "version": (0, 2, 2), "blender": (4, 2, 0), "location": "3D View > N > Streetside",
    "description": "Whole-map OSM signs and static lights for TownBuilder 0.5.6", "category": "Object",
}

import json
import math
from pathlib import Path
from uuid import uuid4
import bpy
from bpy.props import BoolProperty, FloatProperty, PointerProperty, StringProperty
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from . import core

OWNER = "TownBuilderStreetside-0.1"
# Keep owner token stable across companion upgrades so old sets are archived,
# never mistaken for unowned base-map data.
_TEXT_MESH_CACHE = {}


def contract(scene):
    if bpy.context.mode != 'OBJECT':
        raise ValueError("Switch to Object Mode")
    base = bpy.data.collections.get(scene.get('tb2_collection', ''))
    project = json.loads(scene.get('tb048_project', 'null'))
    if base is None or not isinstance(project, dict):
        raise ValueError("Select the generated TownBuilder 0.5.6 map scene")
    if scene.unit_settings.scale_length != 1:
        raise ValueError("Scene scale_length must remain 1; do not pre-scale for ksEditor")
    for key in ('latitude', 'longitude'):
        if not isinstance(project.get(key), (float, int)) or not math.isfinite(project[key]):
            raise ValueError("Missing geographic origin")
    width = float(scene.get('tb045_expected_width_m', 0))
    if width < 60:
        raise ValueError("Map is too small for guarded intersection placement")
    # Geographic metadata assumes the base geometry has not been moved/scaled.
    for obj in base.all_objects:
        if obj.get('ss_owner') == OWNER:
            continue
        if obj.type == 'MESH' and obj.name.startswith(('1GRASS', '1DIRT', '1CONCRETE', '1ROAD')):
            if any(abs(obj.matrix_world[i][j]-(1 if i == j else 0)) > 1e-5 for i in range(4) for j in range(4)):
                raise ValueError("Transformed base surface: geographic alignment no longer verified")
    return base, project, width/2


def material(name, rgb):
    name = 'SS_' + name
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = (*rgb, 1)
        mat.use_nodes = True
        bs = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        bs.inputs['Base Color'].default_value = (*rgb, 1)
        bs.inputs['Roughness'].default_value = .85
        bs.inputs['Metallic'].default_value = 0
    return mat


def mesh(col, root, name, vertices, faces, mat, evidence):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    data.materials.append(mat)
    data.uv_layers.new(name='UVMap')
    obj = bpy.data.objects.new(name, data)
    col.objects.link(obj)
    obj.parent = root
    obj['ss_owner'] = OWNER
    obj['ss_evidence'] = evidence
    return obj


def box(col, root, name, x, y, z, sx, sy, sz, mat, evidence):
    verts = [(x+a*sx/2, y+b*sy/2, z+c*sz/2) for a, b, c in
             [(-1,-1,-1), (1,-1,-1), (1,1,-1), (-1,1,-1),
              (-1,-1,1), (1,-1,1), (1,1,1), (-1,1,1)]]
    return mesh(col, root, name, verts,
        [(0,3,2,1), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)], mat, evidence)


def face(col, root, name, points, y, z, mat, evidence):
    # x/z polygon coordinates: CCW here produces -Y, opposite our +Y front.
    area = sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1]))
    order = tuple(reversed(range(len(points)))) if area > 0 else tuple(range(len(points)))
    return mesh(col, root, name, [(x, y, zz+z) for x, zz in points],
                [order], mat, evidence)


def lettering(col, root, text, y, z, width, mat, evidence):
    # Editable font source retained hidden; visible lettering is MESH because
    # v8's prepared exporter explicitly excludes FONT and flattens textures.
    key = (text, width, mat.name)
    cached = _TEXT_MESH_CACHE.get(key)
    if cached:
        obj = bpy.data.objects.new('SS_LETTERS_'+text[:30], cached)
        col.objects.link(obj)
        obj.parent = root
        obj.rotation_euler = (math.pi/2, 0, math.pi)
        obj.location = (0, y, z)
        obj['ss_owner'] = OWNER
        obj['ss_evidence'] = evidence
        return obj
    curve = bpy.data.curves.new('SS_FONT_SOURCE', 'FONT')
    curve.body = text
    curve.align_x = 'CENTER'
    curve.align_y = 'CENTER'
    curve.size = .18
    curve.resolution_u = 3
    curve.extrude = .001
    src = bpy.data.objects.new('SS_EDITABLE_TEXT_SOURCE', curve)
    col.objects.link(src)
    src.parent = root
    src.rotation_euler = (math.pi/2, 0, math.pi)
    src.location = (0, y, z)
    src['ss_owner'] = OWNER
    bpy.context.view_layer.update()
    if src.dimensions.x > width:
        curve.size *= width/src.dimensions.x
    bpy.context.view_layer.update()
    evaluated = src.evaluated_get(bpy.context.evaluated_depsgraph_get())
    data = bpy.data.meshes.new_from_object(evaluated)
    data.materials.append(mat)
    if not data.uv_layers:
        data.uv_layers.new(name='UVMap')
    obj = bpy.data.objects.new('SS_LETTERS_'+text[:30], data)
    col.objects.link(obj)
    obj.parent = root
    obj.matrix_basis = src.matrix_basis.copy()
    obj['ss_owner'] = OWNER
    obj['ss_evidence'] = evidence
    _TEXT_MESH_CACHE[key] = data
    src.hide_render = True
    src.hide_set(True)
    return obj


def name_blade(col, root, text, height, evidence):
    white = material('WHITE',(.9,.9,.85))
    green = material('QLD_GREEN',(.015,.18,.065))
    width = min(2.8,max(1.,len(text)*.105))
    box(col,root,'SS_NAME_BLADE',0,0,height,width,.045,.30,white,evidence)
    points = [(-width/2+.025,-.125),(width/2-.025,-.125),
              (width/2-.025,.125),(-width/2+.025,.125)]
    face(col,root,'SS_GREEN_FACE',points,.024,height,green,evidence)
    lettering(col,root,text,.028,height,width-.10,white,evidence)
    back = bpy.data.objects.new('SS_BLADE_REVERSE',None)
    col.objects.link(back)
    back.parent = root
    back.empty_display_size = .025
    back.rotation_euler.z = math.pi
    back['ss_owner'] = OWNER
    face(col,back,'SS_GREEN_REVERSE',points,.024,height,green,evidence)
    lettering(col,back,text,.028,height,width-.10,white,evidence)


def geometry(col, root, feature):
    evidence = feature['evidence']
    steel = material('GALVANISED', (.40,.43,.43))
    red = material('RED', (.65,.015,.012))
    white = material('WHITE', (.9,.9,.85))
    green = material('QLD_GREEN', (.015,.18,.065))
    black = material('SIGNAL_BLACK', (.018,.018,.018))
    kind = feature['kind']
    blades = feature.get('blades',[feature])
    height = 3.7 if kind == 'traffic_signals' else 2.7+.34*(len(blades)-1)
    box(col, root, 'SS_POLE', 0, 0, height/2, .075, .075, height, steel, evidence)
    if kind == 'street_name':
        base_yaw = math.atan2(-feature['normal'][0],feature['normal'][1])
        for i,blade in enumerate(blades):
            arm = bpy.data.objects.new('SS_NAME_ARM',None)
            col.objects.link(arm)
            arm.parent = root
            arm.empty_display_size = .025
            arm.rotation_euler.z = math.atan2(-blade['normal'][0],blade['normal'][1])-base_yaw
            arm['ss_owner'] = OWNER
            arm['ss_name'] = blade['text']
            name_blade(col,arm,blade['text'],2.6+i*.34,evidence)
    elif kind in ('stop', 'give_way'):
        if kind == 'stop':
            points = [(.375*math.cos(math.pi/8+i*math.pi/4),
                       .375*math.sin(math.pi/8+i*math.pi/4)) for i in range(8)]
            face(col, root, 'SS_STOP_BORDER', points, .046, 2.2, white, evidence)
            face(col, root, 'SS_STOP_RED', [(x*.92,z*.92) for x,z in points], .048, 2.2, red, evidence)
            lettering(col, root, 'STOP', .052, 2.2, .55, white, evidence)
        else:
            points = [(-.45,.26),(.45,.26),(0,-.52)]
            face(col, root, 'SS_GIVEWAY_BORDER', points, .046, 2.2, red, evidence)
            face(col, root, 'SS_GIVEWAY_INNER', [(x*.78,z*.78) for x,z in points], .048, 2.2, white, evidence)
            lettering(col, root, 'GIVE', .052, 2.24, .40, black, evidence)
            lettering(col, root, 'WAY', .052, 2.09, .33, black, evidence)
    else:
        # Static three-aspect assembly. Deliberately no emission/animation/CSP logic.
        box(col, root, 'SS_SIGNAL_HOUSING', 0, .10, 3.2, .32, .24, .95, black, evidence)
        for i, (label, rgb) in enumerate([('RED',(.4,.01,.008)),
                                         ('AMBER',(.35,.16,.005)), ('GREEN',(.005,.18,.055))]):
            points = [(.10*math.cos(a*math.tau/16),.10*math.sin(a*math.tau/16)) for a in range(16)]
            face(col, root, 'SS_LENS_'+label, points, .225, 3.50-i*.30, material('LENS_'+label,rgb), evidence)
            box(col, root, 'SS_VISOR_'+label, 0, .29, 3.61-i*.30, .25, .20, .025, black, evidence)


def archive(scene, key, base):
    """No object/data deletion. Retain manual edits in an excluded archive."""
    col = bpy.data.collections.get(scene.get(key, ''))
    if col is None:
        return
    if col.get('ss_owner') != OWNER:
        raise ValueError('Refusing to archive a collection not owned by Streetside')
    if col.name in base.children:
        base.children.unlink(col)
    if col.name not in scene.collection.children:
        scene.collection.children.link(col)
    col.hide_render = True
    col.hide_viewport = True
    col['ss_state'] = 'ARCHIVED_NOT_EXPORTED'


def surface_height(base, x, y):
    # Use existing rendered geometry rather than repeat DEM/datum logic.
    # Cast only base terrain/road surfaces, never roofs or Streetside objects.
    terrain, roads = [], []
    for obj in base.all_objects:
        if obj.type != 'MESH' or obj.get('ss_owner') == OWNER or not obj.name.startswith(('1GRASS','1DIRT','1CONCRETE','1ROAD')):
            continue
        inv = obj.matrix_world.inverted()
        origin = inv @ Vector((x,y,10000))
        direction = (inv.to_3x3() @ Vector((0,0,-1))).normalized()
        hit, loc, _, _ = obj.ray_cast(origin, direction)
        if hit:
            (roads if obj.name.startswith('1ROAD') else terrain).append((obj.matrix_world @ loc).z)
    values = terrain or roads
    if not values:
        raise ValueError(f'No base surface at {x:.2f}, {y:.2f}; adjust/review map bounds')
    return max(values)


def height_sampler(base):
    """Build two BVHs once for the whole map; never raycast roofs/signs."""
    terrain_verts, terrain_faces, road_verts, road_faces = [], [], [], []
    house_verts, house_faces = [],[]
    for obj in base.all_objects:
        if obj.type != 'MESH' or obj.get('ss_owner') == OWNER:
            continue
        if obj.name.startswith(('1GRASS','1DIRT','1CONCRETE')):
            verts, faces = terrain_verts, terrain_faces
        elif obj.name.startswith('1ROAD'):
            verts, faces = road_verts, road_faces
        elif obj.name.startswith('HOUSE_'):
            verts, faces = house_verts, house_faces
        else:
            continue
        offset = len(verts)
        verts.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        obj.data.calc_loop_triangles()
        faces.extend(tuple(offset+i for i in tri.vertices) for tri in obj.data.loop_triangles)
    terrain = BVHTree.FromPolygons(terrain_verts,terrain_faces,all_triangles=True) if terrain_faces else None
    road = BVHTree.FromPolygons(road_verts,road_faces,all_triangles=True) if road_faces else None
    def flattened(verts,faces):
        flat = [(v.x,v.y,0.) for v in verts]
        valid = []
        for tri in faces:
            a,b,c = [flat[i] for i in tri]
            if abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))>1e-8:
                valid.append(tri)
        return BVHTree.FromPolygons(flat,valid,all_triangles=True) if valid else None
    flat_road = flattened(road_verts,road_faces)
    flat_houses = flattened(house_verts,house_faces)
    if flat_road is None:
        raise ValueError('No usable actual road footprint found; refusing unchecked placements')
    def sample(x,y):
        for tree in (terrain,road):
            if tree:
                hit,_,_,_ = tree.ray_cast(Vector((x,y,10000)),Vector((0,0,-1)))
                if hit is not None:
                    return hit.z
        raise ValueError(f'No map surface at {x:.2f}, {y:.2f}')
    def distance(tree,x,y):
        if tree is None:
            return float('inf')
        hit,_,_,dist = tree.find_nearest(Vector((x,y,0.)))
        return dist if hit is not None else float('inf')
    sample.road_distance = lambda x,y:distance(flat_road,x,y)
    sample.building_distance = lambda x,y:distance(flat_houses,x,y)
    return sample


def offsets(self, context):
    scene = context.scene
    root = bpy.data.objects.get(scene.get('ss_preview_root', ''))
    if root and root.get('ss_owner') == OWNER:
        center = scene.get('ss_preview_center', (0, 0))
        root.location = (center[0]+self.offset_e, center[1]+self.offset_n, self.offset_z)
        root.rotation_euler.z = math.radians(self.yaw)


class SSSettings(bpy.types.PropertyGroup):
    offline: BoolProperty(name='Offline / cache only', default=False)
    cache_root: StringProperty(name='Existing source cache (optional)',subtype='DIR_PATH',
        description='Normally automatic from saved map. Only set this if you moved the cache folder')
    advanced: BoolProperty(name='Placement adjustments', default=False)
    setback: FloatProperty(name='Name pole setback (m)', default=9, min=3, max=20)
    clearance: FloatProperty(name='Verge clearance (m)', default=1, min=.2, max=5)
    repeat_distance: FloatProperty(name='Same-name repeat spacing (m)',default=80,min=0,max=500)
    offset_e: FloatProperty(name='East adjustment (m)', default=0, update=offsets)
    offset_n: FloatProperty(name='North adjustment (m)', default=0, update=offsets)
    offset_z: FloatProperty(name='Height adjustment (m)', default=0, update=offsets)
    yaw: FloatProperty(name='Preview yaw (degrees)', default=0, min=-180, max=180, update=offsets)
    reviewed: BoolProperty(name='I reviewed placement, directions and scale', default=False)


class SSPreview(bpy.types.Operator):
    bl_idname = 'streetside.preview'
    bl_label = 'Build Signs & Lights — Whole Map'
    bl_description = 'Automatic cached OSM acquisition; previous preview archived, never deleted'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        global _TEXT_MESH_CACHE
        _TEXT_MESH_CACHE = {}
        scene = context.scene
        stage = None
        try:
            base, project, radius = contract(scene)
            s = scene.ss_settings
            saved = core.saved_scene_settings(scene,bpy.data.filepath,bpy.path.abspath,s.cache_root)
            source, acquisition = core.load_map_sources(saved['cache_root'], project, radius, s.offline)
            result = core.plan_map(source, project, radius, s.setback, s.clearance,
                controls_complete=acquisition['controls_complete'],
                road_width_multiplier=saved['road_width_multiplier'])
            result = core.compact_name_layout(result,s.repeat_distance)
            result['saved_settings_recovery'] = saved
            result['warnings'].extend(saved['warnings'])
            result['warnings'].extend(acquisition.get('warnings',[]))
            result['acquisition'] = acquisition
            result['base_source_sha256'] = core.BASE_SHA256
            sampler = height_sampler(base)
            positioned = []
            for feature in result['features']:
                try:
                    occupied = [(f['xy'],f['footprint_radius_m']) for f,z in positioned]
                    positioned.append(core.fit_to_verge(feature,sampler.road_distance,sampler,
                        sampler.building_distance,radius,s.clearance,occupied))
                except ValueError as exc:
                    result['skipped'].append({'id':feature['id'],'reason':str(exc)})
            result['features'] = [f for f,z in positioned]
            result['counts'] = {kind:sum(f['kind']==kind for f,z in positioned) for kind in
                               ('street_name','stop','give_way','traffic_signals')}
            if not positioned:
                raise ValueError('No supported furniture found on map surfaces; original map untouched')
            stage = bpy.data.collections.new('SS_PREVIEW_'+uuid4().hex[:8])
            stage['ss_owner'] = OWNER
            stage['ss_state'] = 'PREVIEW_NOT_EXPORTED'
            scene.collection.children.link(stage)
            group = bpy.data.objects.new('SS_PREVIEW_ADJUSTMENTS', None)
            group['ss_owner'] = OWNER
            group.empty_display_type = 'PLAIN_AXES'
            group.empty_display_size = .05
            stage.objects.link(group)
            # One map-wide group, geographic origin as adjustment pivot.
            jxy = (0.,0.)
            group.location = (*jxy, 0)
            for feature, z in positioned:
                obj = bpy.data.objects.new('SS_'+feature['kind']+'_'+feature['id'], None)
                stage.objects.link(obj)
                obj.parent = group
                obj.empty_display_size = .035
                obj.location = (feature['xy'][0]-jxy[0], feature['xy'][1]-jxy[1], z)
                nx, ny = feature['normal']
                obj.rotation_euler.z = math.atan2(-nx, ny)  # front local +Y
                obj['ss_owner'] = OWNER
                obj['ss_id'] = feature['id']
                obj['ss_evidence'] = feature['evidence']
                obj['ss_feature_json'] = json.dumps(feature, ensure_ascii=False)
                geometry(stage, obj, feature)
            stage['ss_plan_json'] = json.dumps(result, ensure_ascii=False)
            # Archive old preview only after the new preview was fully constructed.
            archive(scene, 'ss_preview', base)
            scene['ss_preview'] = stage.name
            scene['ss_preview_root'] = group.name
            scene['ss_preview_center'] = list(jxy)
            scene['ss_controls_complete'] = result['controls_complete']
            scene['ss_counts_json'] = json.dumps(result['counts'])
            scene['ss_name_blades'] = sum(len(f.get('blades',[f])) for f in result['features'] if f['kind']=='street_name')
            s.offset_e = s.offset_n = s.offset_z = s.yaw = 0
            group.location = (*jxy, 0)
            s.reviewed = False
            text = bpy.data.texts.new('STREETSIDE_PLAN_'+uuid4().hex[:8]+'.json')
            text.write(json.dumps(result, indent=2, ensure_ascii=False))
            scene['ss_plan_text'] = text.name
            # Relationship lines are a viewport overlay, NOT extra exported signs.
            # Keep all objects selectable/editable; do not hide parent hierarchies.
            if context.screen:
                for area in context.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.spaces.active.overlay.show_relationship_lines = False
            counts = result['counts']
            level = {'INFO'} if result['controls_complete'] else {'WARNING'}
            self.report(level, f"Whole map: {counts['street_name']} name posts, {counts['stop']} STOP, {counts['give_way']} GIVE WAY, {counts['traffic_signals']} lights. " +
                        ('Review then approve for AC export.' if result['controls_complete'] else 'Control download unavailable: cached data only, signs/lights may be missing.'))
            return {'FINISHED'}
        except Exception as exc:
            if stage:
                stage.hide_render = True
                stage.hide_viewport = True
                stage['ss_state'] = 'FAILED_NOT_EXPORTED'
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class SSCommit(bpy.types.Operator):
    bl_idname = 'streetside.commit'
    bl_label = 'Approve Preview for Existing AC Export'
    bl_description = 'Link only reviewed meshes into base export collection; old Streetside set archived without deletion'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            scene = context.scene
            base, _, radius = contract(scene)
            if not scene.ss_settings.reviewed:
                raise ValueError('Review preview and tick the approval checkbox first')
            col = bpy.data.collections.get(scene.get('ss_preview', ''))
            if col is None or col.get('ss_owner') != OWNER or col.get('ss_state') != 'PREVIEW_NOT_EXPORTED':
                raise ValueError('Build a new preview first')
            context.view_layer.update()
            sampler = height_sampler(base)
            for obj in col.all_objects:
                if obj.get('ss_feature_json'):
                    feature = json.loads(obj['ss_feature_json'])
                    p = obj.matrix_world.translation
                    extent = core.furniture_radius(feature)
                    if sampler.road_distance(p.x,p.y) < extent+.35:
                        raise ValueError('A sign/light overlaps the road after adjustment. Move the assembly onto the verge before approving.')
                    if sampler.building_distance(p.x,p.y) < extent+.1:
                        raise ValueError('A sign/light overlaps a building after adjustment; move it before approving.')
            count = 0
            for obj in col.all_objects:
                if obj.type == 'MESH':
                    count += 1
                    if any(max(abs((obj.matrix_world @ Vector(c)).x), abs((obj.matrix_world @ Vector(c)).y)) >= radius-1 for c in obj.bound_box):
                        raise ValueError('Preview extends outside map; adjust before export')
            if not count:
                raise ValueError('No mesh geometry to export')
            archive(scene, 'ss_committed', base)
            base.children.link(col)
            if col.name in scene.collection.children:
                scene.collection.children.unlink(col)
            col['ss_state'] = 'APPROVED_FOR_PREPARED_EXPORT'
            col['ss_export_note'] = 'Static diffuse mesh scenery; preserve v8 units and final metres correction'
            scene['ss_committed'] = col.name
            scene['ss_preview'] = ''
            scene['ss_preview_root'] = ''
            self.report({'INFO'}, 'Approved. Now use TownBuilder Prepare AC Source Package (unchanged).')
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class SSPanel(bpy.types.Panel):
    bl_label = 'TownBuilder Streetside 0.2.2 — Verge Placement'
    bl_idname = 'SS_PT_companion'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Streetside'

    def draw(self, context):
        layout = self.layout
        s = context.scene.ss_settings
        layout.label(text='Separate from TownBuilder 0.5.6')
        layout.label(text='Automatic whole-map signs & static lights')
        layout.operator('streetside.preview')
        raw = context.scene.get('ss_counts_json','')
        if raw:
            counts = json.loads(raw)
            layout.label(text=f"Name posts: {counts['street_name']}   Lights: {counts['traffic_signals']}")
            layout.label(text=f"Name blades: {context.scene.get('ss_name_blades',counts['street_name'])}")
            layout.label(text=f"STOP: {counts['stop']}   GIVE WAY: {counts['give_way']}")
            if not context.scene.get('ss_controls_complete',False):
                box = layout.box()
                box.alert = True
                box.label(text='Partial data — build succeeded')
                box.label(text='Control download unavailable')
                box.label(text='STOP/GIVE WAY/lights may be missing')
        layout.prop(s,'advanced',toggle=True)
        if s.advanced:
            for key in ('offline','cache_root','setback','clearance','repeat_distance','offset_e','offset_n','offset_z','yaw'):
                layout.prop(s,key)
            layout.label(text='Meshes remain individually editable')
            layout.label(text='Rebuild keeps old edits in hidden archives')
            layout.label(text='Detailed provenance: STREETSIDE_PLAN text')
        layout.prop(s, 'reviewed')
        layout.operator('streetside.commit')
        layout.label(text='Then use original Prepare AC Source Package')


CLASSES = (SSSettings, SSPreview, SSCommit, SSPanel)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.ss_settings = PointerProperty(type=SSSettings)


def unregister():
    del bpy.types.Scene.ss_settings
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == '__main__':
    register()