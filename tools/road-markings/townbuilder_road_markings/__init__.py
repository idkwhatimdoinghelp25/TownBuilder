bl_info = {
    'name': 'TownBuilder Road Markings — PREVIEW TEST',
    'author': 'TownBuilder Tools', 'version': (0, 2, 2), 'blender': (4, 2, 0),
    'location': '3D View > N > Road Markings', 'category': 'Object',
    'description': 'Independent AU marking preview; explicit Accept / Deny; master unchanged',
}

import hashlib
import importlib
import json
import math
import traceback
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4
import bpy
from bpy.props import BoolProperty, FloatProperty, PointerProperty, StringProperty
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from . import planner, source_core, placement

OWNER = planner.OWNER
POOL = None
BUSY = False


def contract(scene):
    if bpy.context.mode != 'OBJECT':
        raise ValueError('Switch to Object Mode')
    base = bpy.data.collections.get(scene.get('tb2_collection', ''))
    if base is None or not any(c == base for c in scene.collection.children_recursive):
        raise ValueError('Open the original generated TownBuilder map scene')
    if abs(scene.unit_settings.scale_length-1) > 1e-8:
        raise ValueError('Original metre scale required; scene scale_length must be 1')
    roads = [o for o in base.all_objects if o.type == 'MESH' and o.name.startswith('1ROAD')
             and not o.name.startswith('1ROAD_BRIDGE')]
    if not roads:
        raise ValueError('No 1ROAD meshes found; no road surface means no safe paint placement')
    for obj in roads:
        if obj.modifiers:
            raise ValueError('Road modifiers present; use original generated road mesh')
        if any(abs(obj.matrix_world[i][j]-(1 if i == j else 0)) > 1e-5 for i in range(4) for j in range(4)):
            raise ValueError('Road transformed; original geographic alignment is required')
    return base, roads


def identity(scene, base, roads):
    h = hashlib.sha256()
    for obj in sorted(roads, key=lambda o: o.name):
        h.update(obj.name.encode())
        for v in obj.data.vertices:
            h.update((','.join(float(x).hex() for x in v.co)+';').encode())
        for p in obj.data.polygons:
            h.update(str(tuple(p.vertices)).encode())
    return json.dumps(dict(base=base.name, project=json.loads(scene.get('tb048_project', 'null')),
                          width=scene.get('tb045_expected_width_m'), roads=h.hexdigest()), sort_keys=True)


def road_sampler(roads):
    vertices, faces = [], []
    for obj in roads:
        offset = len(vertices)
        vertices.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        obj.data.calc_loop_triangles()
        faces.extend(tuple(offset+i for i in t.vertices) for t in obj.data.loop_triangles)
    if not faces:
        raise ValueError('Road mesh has no triangles')
    tree = BVHTree.FromPolygons(vertices, faces, all_triangles=True)
    def height(x, y):
        hit, normal, _, _ = tree.ray_cast(Vector((x,y,100000)), Vector((0,0,-1)))
        if hit is None or abs(normal.z) < .5:
            return None
        return hit.z
    return height


def owned(scene, key, expected=None):
    name = scene.get(key, '')
    col = bpy.data.collections.get(name)
    if name and col is None:
        # Missing means gone. Forget ONLY the stale name; do not search, adopt,
        # reconstruct or restore any old collection/object/preview.
        scene[key]=''
        if key=='rm_preview':
            scene.rm_settings.reviewed=False
        return None
    if col is not None:
        if col.get('rm_owner') != OWNER or col.children:
            raise ValueError('Unexpected collection ownership or nested output; refusing to modify')
        if any(o.get('rm_owner') != OWNER for o in col.objects):
            raise ValueError('Foreign object in markings collection; move it out first')
        if expected and col.get('rm_state') != expected:
            raise ValueError('Output state changed; rebuild preview')
    return col


def check_links(scene, col, base, preview=False):
    parents = [c for c in bpy.data.collections if col.name in c.children]
    permitted = (scene.collection,) if preview else (scene.collection, base)
    if any(c not in permitted for c in parents):
        raise ValueError('Output linked elsewhere; restore original collection links')
    if preview and col.name not in scene.collection.children:
        raise ValueError('Preview must stay separate at the scene root until accepted')
    # Includes other scene roots, which are not in bpy.data.collections.
    if any(s != scene and col.name in s.collection.children for s in bpy.data.scenes):
        raise ValueError('Output shared with another scene; refusing mutation')
    if any(len(o.users_collection) != 1 or o.users_collection[0] != col for o in col.objects):
        raise ValueError('Preview/active objects linked elsewhere; restore original links')


def archive(scene, col, base, state):
    if col is None:
        return
    if col.name in base.children:
        base.children.unlink(col)
    if col.name not in scene.collection.children:
        scene.collection.children.link(col)
    col.hide_render = True
    col.hide_viewport = True
    col['rm_state'] = state


def report(scene, data):
    text = bpy.data.texts.new('ROAD_MARKINGS_REPORT_'+uuid4().hex[:8]+'.json')
    text.write(json.dumps(data, indent=2, default=str))
    scene['rm_report'] = text.name


def material():
    mat = bpy.data.materials.new('RM_PAINT_WHITE_'+uuid4().hex[:6])
    mat['rm_owner'] = OWNER
    mat.diffuse_color = (.92,.92,.88,1)
    mat.use_nodes = True
    node = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    node.inputs['Base Color'].default_value = (.92,.92,.88,1)
    node.inputs['Roughness'].default_value = .85
    return mat


def build(scene, data, project, radius, options, stamp):
    base, roads = contract(scene)
    if identity(scene, base, roads) != stamp:
        raise ValueError('Map origin, road mesh or size changed during download; scan again')
    previous = owned(scene, 'rm_preview', 'PREVIEW_NOT_EXPORTED')
    if previous:
        check_links(scene, previous, base, preview=True)
    plan = planner.plan(data, project, radius, **options)
    plan['helper_versions']={'planner':getattr(planner,'VERSION','unknown'),
                             'placement':getattr(placement,'VERSION','unknown')}
    height = road_sampler(roads)
    plan['candidate_count'] = len(plan['features'])
    features, skipped = placement.fit_all(plan,data,project,height,radius,options['setback'])
    plan['skipped'] = skipped
    plan['features'] = features
    plan['feature_list_scope'] = 'Successfully road-fitted features only; rejected candidates appear under skipped.'
    ready = []
    for feature in plan['features']:
        try:
            vertices, faces = planner.tessellate(feature, height, radius)
            ready.append((feature, vertices, faces))
        except ValueError as exc:
            plan['skipped'].append({'id':feature['id'], 'reason':str(exc)})
    plan['fitted_count'] = len(ready)
    plan['counts'] = {k:sum(f['kind'] == k for f, _, _ in ready) for k in ('stop','give_way','zebra')}
    plan['scene_scan'] = dict(roads=len(roads), existing_paint_objects=[o.name for o in base.all_objects
        if o.type == 'MESH' and ('DASH' in o.name.upper() or 'MARKING' in o.name.upper() or o.get('rm_owner'))])
    report(scene, plan)
    scene.rm_settings.reviewed = False
    if not ready:
        scene['rm_status'] = 'No safe supported candidates. Previous output retained; see report (not proof of no real markings).'
        return
    stage = bpy.data.collections.new('RM_PREVIEW_'+uuid4().hex[:8])
    stage['rm_owner'] = OWNER
    stage['rm_state'] = 'BUILDING_NOT_EXPORTED'
    stage['rm_identity'] = stamp
    stage['rm_radius'] = radius
    stage['rm_report'] = scene['rm_report']
    scene.collection.children.link(stage)
    try:
        mat = material()
        for feature, vertices, faces in ready:
            mesh = bpy.data.meshes.new('RM_'+feature['id'])
            mesh.from_pydata(vertices, [], faces)
            mesh.update()
            mesh.materials.append(mat)
            uv = mesh.uv_layers.new(name='UVMap')
            for loop in mesh.loops:
                co = mesh.vertices[loop.vertex_index].co
                uv.data[loop.index].uv = (co.x, co.y)
            obj = bpy.data.objects.new('RM_'+feature['kind'].upper()+'_'+feature['id'], mesh)
            stage.objects.link(obj)
            obj['rm_owner'] = OWNER
            obj['rm_evidence'] = feature['evidence']
            obj['rm_feature'] = json.dumps(feature)
        stage['rm_state'] = 'PREVIEW_NOT_EXPORTED'
        archive(scene, previous, base, 'SUPERSEDED_PREVIEW_RETAINED')
        scene['rm_preview'] = stage.name
        scene['rm_status'] = 'Preview: '+', '.join('%s %s' % (v,k) for k,v in plan['counts'].items())+'. Review, then Accept or Deny.'
    except Exception:
        archive(scene, stage, base, 'FAILED_BUILD_RETAINED')
        raise


class RMSettings(bpy.types.PropertyGroup):
    cache_root: StringProperty(name='Moved cache root (optional)', subtype='DIR_PATH')
    offline: BoolProperty(name='Cached data only', default=False)
    refresh: BoolProperty(name='Refresh map data', default=False)
    inferred: BoolProperty(name='Allow inferred approach directions', default=True)
    roundabouts: BoolProperty(name='Suggest roundabout entry give-way lines', default=True)
    setback: FloatProperty(name='Behind junction mouth (m)', default=1, min=.3, max=6,
        description='Estimated distance behind crossing-road edge, NOT behind the mapped sign position')
    reviewed: BoolProperty(name='I reviewed the paint positions and estimates', default=False)


class RMScan(bpy.types.Operator):
    bl_idname = 'townbuilder_rm.scan'
    bl_label = 'Scan Scene & Build Preview'
    bl_description = 'Reads saved location; downloads whole-map OSM; fits supported candidates to actual road mesh'

    def invoke(self, context, event):
        global BUSY, POOL
        if BUSY:
            self.report({'WARNING'}, 'Download already running')
            return {'CANCELLED'}
        try:
            self.scene = context.scene
            base, roads = contract(self.scene)
            # Forget missing output names before download. No old preview is required.
            owned(self.scene,'rm_preview','PREVIEW_NOT_EXPORTED')
            owned(self.scene,'rm_active','ACCEPTED_FOR_EXPORT')
            s = self.scene.rm_settings
            if s.offline and s.refresh:
                raise ValueError('Choose cached-only OR refresh, not both')
            # Snapshot everything on main thread; worker never accesses bpy.
            self.project, self.radius, root = source_core.recover_scene(
                self.scene, bpy.data.filepath, bpy.path.abspath, s.cache_root)
            self.stamp = identity(self.scene, base, roads)
            self._rm_options = dict(inferred=s.inferred, roundabouts=s.roundabouts, setback=s.setback)
            self.cancel_event = Event()
            if POOL is None:
                POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix='RM_download')
            self.future = POOL.submit(source_core.acquire, root, self.project, self.radius,
                                      s.offline, s.refresh, cancelled=self.cancel_event.is_set)
            self.timer = context.window_manager.event_timer_add(.4, window=context.window)
            context.window_manager.modal_handler_add(self)
            BUSY = True
            self.scene['rm_status'] = 'Reading mapped road context. ESC cancels; no preview auto-accepted.'
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

    def modal(self, context, event):
        global BUSY
        if event.type == 'ESC':
            self.cancel_event.set()
            self.future.cancel()
            context.window_manager.event_timer_remove(self.timer)
            BUSY = False
            self.scene['rm_status'] = 'Cancelled. In-flight HTTP may finish caching; no scene result will be applied.'
            return {'CANCELLED'}
        if event.type != 'TIMER' or not self.future.done():
            return {'PASS_THROUGH'}
        context.window_manager.event_timer_remove(self.timer)
        BUSY = False
        try:
            data = self.future.result()
            if context.scene != self.scene:
                raise ValueError('Scene changed; data cached only. Scan in the original scene.')
            build(self.scene, data, self.project, self.radius, self._rm_options, self.stamp)
            self.report({'INFO'}, self.scene['rm_status'])
            return {'FINISHED'}
        except Exception as exc:
            self.scene['rm_status'] = 'Not built: '+str(exc)
            report(self.scene, {'error':str(exc), 'error_type':type(exc).__name__,
                'traceback':traceback.format_exc(),
                'helper_versions':{'planner':getattr(planner,'VERSION','unknown'),
                                   'placement':getattr(placement,'VERSION','unknown')},
                'audit':getattr(exc,'audit',None), 'absence_confirmed':False})
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class RMAccept(bpy.types.Operator):
    bl_idname = 'townbuilder_rm.accept'
    bl_label = 'Accept Preview'
    bl_description = 'Links reviewed paint into this town export hierarchy; retains previous accepted paint hidden outside export'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            scene = context.scene
            if BUSY:
                raise ValueError('Wait for scan or cancel it first')
            base, roads = contract(scene)
            col = owned(scene, 'rm_preview', 'PREVIEW_NOT_EXPORTED')
            if col is None or not col.objects:
                raise ValueError('Build a non-empty preview first')
            if not scene.rm_settings.reviewed:
                raise ValueError('Inspect paint, then tick the review checkbox')
            if col.get('rm_identity') != identity(scene, base, roads):
                raise ValueError('Map changed after preview; scan again')
            if col.hide_render or col.hide_viewport:
                raise ValueError('Unhide the preview and review before accepting')
            check_links(scene, col, base, preview=True)
            previous = owned(scene, 'rm_active', 'ACCEPTED_FOR_EXPORT')
            if previous:
                check_links(scene, previous, base)
            height = road_sampler(roads)
            radius = col['rm_radius']
            for obj in col.objects:
                if obj.type != 'MESH' or obj.modifiers or obj.hide_render or obj.hide_get():
                    raise ValueError('Preview contains hidden/non-mesh/modified objects; rebuild or unhide')
                if not obj.data.vertices or not obj.data.polygons:
                    raise ValueError('Preview contains empty geometry; rebuild')
                for v in obj.data.vertices:
                    p = obj.matrix_world @ v.co
                    z = height(p.x, p.y)
                    if max(abs(p.x),abs(p.y)) >= radius or z is None or not .003 <= p.z-z <= .06:
                        raise ValueError('Edited preview leaves road surface; undo edit or rebuild')
                # Prevent accepting stretched/edited paint with unsampled large faces.
                for polygon in obj.data.polygons:
                    coords = [obj.matrix_world @ obj.data.vertices[i].co for i in polygon.vertices]
                    if len(coords) != 4 or any((a-b).length > .42 for a,b in zip(coords,coords[1:]+coords[:1])):
                        raise ValueError('Preview mesh topology/scale changed; rebuild for safe road sampling')
                    center = sum(coords, Vector())/len(coords)
                    z = height(center.x, center.y)
                    if z is None or not .003 <= center.z-z <= .06:
                        raise ValueError('Paint face no longer follows road; rebuild')
            # All validation above precedes changes to approved export hierarchy.
            archive(scene, previous, base, 'SUPERSEDED_ACCEPTED_RETAINED')
            base.children.link(col)
            scene.collection.children.unlink(col)
            col['rm_state'] = 'ACCEPTED_FOR_EXPORT'
            scene['rm_active'] = col.name
            scene['rm_preview'] = ''
            scene.rm_settings.reviewed = False
            scene['rm_status'] = 'Accepted into town export collection. Save .blend; master installer unchanged.'
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class RMDeny(bpy.types.Operator):
    bl_idname = 'townbuilder_rm.deny'
    bl_label = 'Deny Preview'
    bl_description = 'Hides and retains preview outside export; no objects deleted; accepted paint unchanged'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            if BUSY:
                raise ValueError('Wait for scan or ESC to cancel first')
            scene = context.scene
            base, _ = contract(scene)
            col = owned(scene, 'rm_preview', 'PREVIEW_NOT_EXPORTED')
            if col is None:
                raise ValueError('No preview to deny')
            check_links(scene, col, base, preview=True)
            archive(scene, col, base, 'DENIED_RETAINED_NOT_EXPORTED')
            scene['rm_preview'] = ''
            scene.rm_settings.reviewed = False
            scene['rm_status'] = 'Preview denied and retained hidden outside export. Existing accepted paint unchanged.'
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class RMPanel(bpy.types.Panel):
    bl_label = 'Road Markings — TEST 0.2.2'
    bl_idname = 'RM_PT_panel'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Road Markings'

    def draw(self, context):
        layout = self.layout
        s = context.scene.rm_settings
        layout.label(text='Independent installer — master unchanged', icon='INFO')
        layout.label(text='AU left-hand traffic; estimated paint geometry')
        settings = layout.column()
        settings.enabled = not BUSY
        for key in ('cache_root','offline','refresh','inferred','roundabouts','setback'):
            settings.prop(s,key)
        settings.operator('townbuilder_rm.scan',icon='VIEWZOOM')
        layout.label(text='Preview stays OUT of town export until accepted.')
        layout.prop(s,'reviewed')
        row = layout.row()
        row.enabled = not BUSY
        row.operator('townbuilder_rm.accept',icon='CHECKMARK')
        row.operator('townbuilder_rm.deny',icon='CANCEL')
        box = layout.box()
        # Blender labels do not wrap; short slices keep full status accessible.
        status = context.scene.get('rm_status','Ready: open generated map, then Scan Scene.')
        for i in range(0,len(status),48):
            box.label(text=status[i:i+48])
        layout.label(text='Report: '+context.scene.get('rm_report','none yet'))
        layout.label(text='Read JSON report in Blender Text Editor.')


CLASSES = (RMSettings, RMScan, RMAccept, RMDeny, RMPanel)


def register():
    # Blender can retain Python submodules across add-on disable/update/enable.
    # Reload only our bundled code; never restore any old scene output.
    importlib.invalidate_caches()
    importlib.reload(planner)
    importlib.reload(placement)
    if planner.VERSION!='0.2.2' or placement.VERSION!='0.2.2':
        raise RuntimeError('Road Markings helper files do not match 0.2.2; reinstall the complete ZIP')
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.rm_settings = PointerProperty(type=RMSettings)


def unregister():
    global POOL
    if BUSY:
        raise RuntimeError('Finish or ESC-cancel the scan before disabling this add-on')
    if POOL is not None:
        POOL.shutdown(wait=False, cancel_futures=True)
        POOL = None
    del bpy.types.Scene.rm_settings
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)