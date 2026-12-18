bl_info = {
    'name': 'TownBuilder Traffic Light Tool (independent)',
    'author': 'TownBuilder Tools', 'version': (0, 1, 0), 'blender': (4, 2, 0),
    'location': '3D View > N > Traffic Lights', 'category': 'Object',
    'description': 'Whole-map mapped traffic-light sets; editable preview and explicit export approval',
}

import json
import math
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4
import bpy
from bpy.props import BoolProperty, FloatProperty, PointerProperty, StringProperty
from mathutils import Vector
from . import core
from .geometry import assembly
from .surfaces import sampler

OWNER = core.OWNER
_POOL = None
_BUSY = False


def identity(scene):
    return (scene.get('tb2_collection', ''),
            json.dumps(json.loads(scene.get('tb048_project', 'null')), sort_keys=True),
            float(scene.get('tb045_expected_width_m', 0)) / 2)


def contract(scene):
    if bpy.context.mode != 'OBJECT':
        raise ValueError('Switch to Object Mode')
    base = bpy.data.collections.get(scene.get('tb2_collection', ''))
    if base is None or base.name not in {c.name for c in scene.collection.children_recursive}:
        raise ValueError('Open the saved generated TownBuilder map scene')
    if abs(scene.unit_settings.scale_length - 1) > 1e-8:
        raise ValueError('Keep original scene scale_length=1; no pre-scaling')
    for obj in base.all_objects:
        if obj.type == 'MESH' and obj.name.startswith(('1ROAD', '1GRASS', '1DIRT', '1CONCRETE')):
            if any(abs(obj.matrix_world[i][j] - (1 if i == j else 0)) > 1e-5 for i in range(4) for j in range(4)):
                raise ValueError('Base map surface transformed; geographic alignment unverified')
    return base


def owned_collection(scene, key):
    name = scene.get(key, '')
    col = bpy.data.collections.get(name)
    if name and col is None:
        raise ValueError('Saved traffic-light collection is missing; inspect scene before continuing')
    if col is not None:
        if col.get('tl_owner') != OWNER or col.children or any(o.get('tl_owner') != OWNER for o in col.all_objects):
            raise ValueError('Foreign or nested output in traffic-light collection; refusing to change it')
        if any(any(parent != col for parent in obj.users_collection) for obj in col.all_objects):
            raise ValueError('Traffic-light object also linked to another collection; refusing to change shared output')
    return col


def preflight_links(scene, col, base, preview=False):
    if col is None:
        return
    for other in bpy.data.scenes:
        if other != scene and col.name in {c.name for c in other.collection.children_recursive}:
            raise ValueError('Traffic-light collection also used by another scene; refusing to archive/relink it')
    parents = [p for p in bpy.data.collections if col.name in p.children]
    if any(p != base for p in parents) or preview and parents:
        raise ValueError('Traffic-light collection has unexpected links; keep preview outside export hierarchy')
    if preview and col.name not in scene.collection.children:
        raise ValueError('Preview must be linked directly under current scene')


def archive(scene, col, base):
    if col is None:
        return
    if col.get('tl_owner') != OWNER or col.children or any(o.get('tl_owner') != OWNER for o in col.all_objects):
        raise ValueError('Refusing to archive foreign output')
    if any(any(parent != col for parent in obj.users_collection) for obj in col.all_objects):
        raise ValueError('Refusing to archive objects shared with another collection')
    preflight_links(scene, col, base)
    if col.name not in scene.collection.children:
        scene.collection.children.link(col)
    if col.name in base.children:
        base.children.unlink(col)
    col.hide_render = True
    col.hide_viewport = True
    col['tl_state'] = 'ARCHIVED_NOT_EXPORTED'


def report_text(scene, value):
    text = bpy.data.texts.new('TL_REPORT_' + uuid4().hex[:8] + '.json')
    text.write(json.dumps(value, indent=2, ensure_ascii=False))
    scene['tl_report_text'] = text.name
    return text.name


def legacy_candidates(scene):
    # Read-only warnings only. Never remove, hide or change Streetside objects.
    candidates = []
    for obj in scene.objects:
        if not obj.get('ss_owner'):
            continue
        raw = str(obj.get('ss_feature_json', ''))
        if 'traffic_signals' in raw or 'traffic_signals' in obj.name.lower():
            candidates.append({'object': obj.name, 'xy': list(obj.matrix_world.translation[:2])})
    return candidates


def build_preview(scene, source, project, radius, options):
    base = contract(scene)
    previous = owned_collection(scene, 'tl_preview')
    owned_collection(scene, 'tl_active')
    preflight_links(scene, previous, base, preview=True)
    result = core.plan(source, project, radius, options['inferred'])
    surface = sampler(base) if result['features'] else None
    fitted = []
    for feature in result['features']:
        try:
            fitted.append(core.fit(feature, surface.road_distance, surface, surface.building_distance,
                radius, options['clearance'], [(f['xy'], f['footprint_radius_m']) for f in fitted]))
        except ValueError as exc:
            result['skipped'].append({'osm_node': feature['osm_node'], 'feature_id': feature['id'],
                                      'source_xy': feature['source_xy'], 'reason': str(exc)})
    result['features'] = fitted
    result['placed_sets'] = len(fitted)
    result['legacy_signal_candidates'] = legacy_candidates(scene)
    result['possible_legacy_duplicates'] = [
        {'feature': f['id'], 'legacy_object': old['object'], 'distance_m': math.dist(f['xy'], old['xy'])}
        for f in fitted for old in result['legacy_signal_candidates'] if math.dist(f['xy'], old['xy']) < 15]
    result['no_preview_created'] = not fitted
    report_text(scene, result)
    scene['tl_status'] = json.dumps({'mapped_signal_nodes': result['mapped_signal_nodes'],
        'placed_sets': len(fitted), 'skipped': len(result['skipped']), 'legacy': len(result['legacy_signal_candidates'])})
    if not fitted:
        scene['tl_acquisition_status'] = 'Download complete; no safe supported sets. Previous output retained. See report.'
        return result
    stage = bpy.data.collections.new('TL_PREVIEW_' + uuid4().hex[:8])
    stage['tl_owner'] = OWNER
    stage['tl_state'] = 'PREVIEW_NOT_EXPORTED'
    stage['tl_identity'] = json.dumps(identity(scene))
    stage['tl_plan_json'] = json.dumps(result)
    scene.collection.children.link(stage)
    try:
        for feature in fitted:
            root = bpy.data.objects.new('TL_SET_' + feature['id'] + '_' + uuid4().hex[:6], None)
            stage.objects.link(root)
            root['tl_owner'] = OWNER
            root['tl_feature_json'] = json.dumps(feature)
            root.empty_display_type = 'ARROWS'
            root.empty_display_size = .5
            root.location = (*feature['xy'], feature['z'])
            root.rotation_euler.z = math.atan2(-feature['normal'][0], feature['normal'][1])
            assembly(stage, root)
        archive(scene, previous, base)
        scene['tl_preview'] = stage.name
        scene.tl_settings.reviewed = False
        scene['tl_acquisition_status'] = 'Whole-map preview ready: static editable sets, not complete physical pole coverage'
    except Exception:
        stage.hide_render = True
        stage.hide_viewport = True
        stage['tl_state'] = 'FAILED_NOT_EXPORTED'
        raise
    return result


class TLSettings(bpy.types.PropertyGroup):
    offline: BoolProperty(name='Offline: exact caches only', default=False)
    refresh: BoolProperty(name='Refresh (retain old caches)', default=False)
    cache_root: StringProperty(name='Moved cache root (optional)', subtype='DIR_PATH')
    inferred: BoolProperty(name='Allow labelled junction/one-way inference', default=True)
    clearance: FloatProperty(name='Extra road clearance (m)', default=.75, min=.35, max=2)
    reviewed: BoolProperty(name='I checked positions, facing, ground contact and legacy duplicates', default=False)
    advanced: BoolProperty(name='Acquisition / placement options', default=False)


class TLPreview(bpy.types.Operator):
    bl_idname = 'traffic_lights.preview'
    bl_label = 'BUILD WHOLE MAP — TRAFFIC LIGHT SETS'
    bl_description = 'Automatic current-map sources and all supported mapped approaches; no manual chunks or node IDs'

    def invoke(self, context, event):
        global _BUSY, _POOL
        if _BUSY:
            self.report({'WARNING'}, 'A traffic-light download is already running')
            return {'CANCELLED'}
        try:
            self._tl_scene = context.scene
            base = contract(self._tl_scene)
            s = self._tl_scene.tl_settings
            self._tl_project, self._tl_radius, root = core.recover_scene(self._tl_scene, bpy.data.filepath, bpy.path.abspath, s.cache_root)
            self._tl_identity = identity(self._tl_scene)
            self._tl_build_settings = {'inferred': s.inferred, 'clearance': s.clearance}
            self._tl_cancel = Event()
            if _POOL is None:
                _POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix='TL_download')
            self._tl_timer = context.window_manager.event_timer_add(.4, window=context.window)
            self._tl_future = _POOL.submit(core.acquire, root, self._tl_project, self._tl_radius,
                s.offline, s.refresh, cancelled=self._tl_cancel.is_set)
            context.window_manager.modal_handler_add(self)
            _BUSY = True
            self._tl_scene['tl_acquisition_status'] = 'Downloading this map: official OSM first, Overpass fallback. ESC cancels preview.'
            return {'RUNNING_MODAL'}
        except Exception as exc:
            if hasattr(self, '_tl_timer'):
                context.window_manager.event_timer_remove(self._tl_timer)
            if hasattr(self, '_tl_cancel'):
                self._tl_cancel.set()
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

    def modal(self, context, event):
        global _BUSY
        if event.type == 'ESC':
            self._tl_cancel.set()
            self._tl_future.cancel()
            context.window_manager.event_timer_remove(self._tl_timer)
            _BUSY = False
            self._tl_scene['tl_acquisition_status'] = 'Preview cancelled; an in-flight response may finish caching only'
            return {'CANCELLED'}
        if event.type != 'TIMER' or not self._tl_future.done():
            return {'PASS_THROUGH'}
        context.window_manager.event_timer_remove(self._tl_timer)
        _BUSY = False
        try:
            source = self._tl_future.result()
            if context.scene != self._tl_scene or identity(context.scene) != self._tl_identity:
                raise ValueError('Map changed during download; cached only, build again in the intended scene')
            result = build_preview(self._tl_scene, source, self._tl_project, self._tl_radius, self._tl_build_settings)
            level = {'WARNING'} if result['no_preview_created'] else {'INFO'}
            self.report(level, f"Traffic lights: {result['placed_sets']} sets; {len(result['skipped'])} skipped. Review report and preview.")
            return {'FINISHED'}
        except Exception as exc:
            report_text(self._tl_scene, {'error': str(exc), 'audit': getattr(exc, 'audit', None), 'confirmed_zero': False})
            self._tl_scene['tl_acquisition_status'] = 'UNAVAILABLE / not built — NOT zero signals. Previous output retained; see report.'
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


def validate_preview(context, base, col):
    scene = context.scene
    if col is None or col.get('tl_state') != 'PREVIEW_NOT_EXPORTED':
        raise ValueError('Build a new preview first')
    if not scene.tl_settings.reviewed:
        raise ValueError('Review all sets and tick the review checkbox first')
    if col.hide_render or col.hide_viewport:
        raise ValueError('Unhide preview before reviewing')
    if col.get('tl_identity') != json.dumps(identity(scene)):
        raise ValueError('Map origin/size/collection changed; rebuild preview')
    preflight_links(scene, col, base, preview=True)
    context.view_layer.update()
    radius = identity(scene)[2]
    surface = sampler(base)
    mesh_count = 0
    for obj in col.all_objects:
        if obj.type not in ('MESH', 'EMPTY'):
            raise ValueError('Only owned MESH/EMPTY objects supported')
        if obj.hide_get() or obj.hide_render or obj.hide_viewport or obj.constraints or obj.animation_data:
            raise ValueError('Unhide output and remove/review constraints or animation before static export approval')
        if obj.type == 'MESH':
            mesh_count += 1
            if obj.parent is None or obj.parent.name not in {o.name for o in col.all_objects}:
                raise ValueError('Keep signal mesh parts parented to an owned set in this preview')
            if obj.modifiers or obj.data.shape_keys or not len(obj.data.polygons):
                raise ValueError('No empty, modified or shape-key signal meshes supported by the frozen exporter')
            if not obj.data.materials or any(m is None for m in obj.data.materials):
                raise ValueError('Signal mesh needs explicit material assignments')
            corners = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
            if any(not math.isfinite(value) for v in corners for value in v):
                raise ValueError('Non-finite edited signal geometry')
            cx, cy = sum(v.x for v in corners) / 8, sum(v.y for v in corners) / 8
            extent = max(math.hypot(v.x - cx, v.y - cy) for v in corners)
            if any(max(abs(v.x), abs(v.y)) >= radius - 1 for v in corners):
                raise ValueError('Edited light geometry outside map bounds')
            if surface.road_distance(cx, cy) < extent + .35:
                raise ValueError('Edited light overlaps road; move entire set onto safe verge')
            if surface.building_distance(cx, cy) < extent + .4:
                raise ValueError('Edited light overlaps building')
        if obj.get('tl_feature_json'):
            p = obj.matrix_world.translation
            if obj.parent or any(abs(v - 1) > 1e-5 for v in obj.matrix_world.to_scale()):
                raise ValueError('Keep set root unparented with scale 1')
            rotation = obj.matrix_world.to_euler()
            if abs(rotation.x) > .01 or abs(rotation.y) > .01:
                raise ValueError('Keep light poles upright')
            if abs(p.z - surface(p.x, p.y)) > .2:
                raise ValueError('Correct pole ground contact before approval')
    if not mesh_count:
        raise ValueError('No meshes to approve')


class TLCommit(bpy.types.Operator):
    bl_idname = 'traffic_lights.commit'
    bl_label = 'Approve Preview for Existing AC Export'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        try:
            base = contract(scene)
            col = owned_collection(scene, 'tl_preview')
            old = owned_collection(scene, 'tl_active')
            if old is col and col is not None:
                raise ValueError('Preview is already active; build a separate preview first')
            preflight_links(scene, old, base)
            validate_preview(context, base, col)
            old_flags = (old.hide_render, old.hide_viewport, old.get('tl_state')) if old else None
            old_in_base = old is not None and old.name in base.children
            old_in_scene = old is not None and old.name in scene.collection.children
            try:
                base.children.link(col)
                archive(scene, old, base)
                scene.collection.children.unlink(col)
            except Exception:
                if col.name in base.children:
                    base.children.unlink(col)
                if col.name not in scene.collection.children:
                    scene.collection.children.link(col)
                if old:
                    if old_in_base and old.name not in base.children:
                        base.children.link(old)
                    if not old_in_scene and old.name in scene.collection.children:
                        scene.collection.children.unlink(old)
                    old.hide_render, old.hide_viewport = old_flags[:2]
                    old['tl_state'] = old_flags[2]
                raise
            col['tl_state'] = 'APPROVED_FOR_ORIGINAL_PREPARED_EXPORT'
            scene['tl_active'] = col.name
            scene['tl_preview'] = ''
            scene.tl_settings.reviewed = False
            self.report({'INFO'}, 'Approved static light sets. Use unchanged TownBuilder prepared FBX / ksEditor / corrected KN5 workflow.')
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TLReport(bpy.types.Operator):
    bl_idname = 'traffic_lights.show_report'
    bl_label = 'Open Latest Traffic Light Report'

    def execute(self, context):
        text = bpy.data.texts.get(context.scene.get('tl_report_text', ''))
        if text is None:
            self.report({'WARNING'}, 'No report yet; build the whole-map preview first')
            return {'CANCELLED'}
        context.area.type = 'TEXT_EDITOR'
        context.area.spaces.active.text = text
        return {'FINISHED'}


class TLPanel(bpy.types.Panel):
    bl_idname = 'TL_PT_tool'
    bl_label = 'TRAFFIC LIGHT SETS 0.1.0'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Traffic Lights'

    def draw(self, context):
        layout, scene = self.layout, context.scene
        s = scene.tl_settings
        layout.label(text='Independent tool — whole saved map')
        layout.label(text='Static editable sets first; no animation / AI')
        row = layout.row()
        row.enabled = not _BUSY
        row.operator('traffic_lights.preview')
        status = scene.get('tl_acquisition_status', 'Ready — reads this map origin and width')
        for start in range(0, len(status), 45):
            layout.label(text=status[start:start + 45])
        if scene.get('tl_status'):
            status = json.loads(scene['tl_status'])
            layout.label(text=f"Mapped signal nodes: {status['mapped_signal_nodes']}")
            layout.label(text=f"Placed sets: {status['placed_sets']} / skipped: {status['skipped']}")
            if status['legacy']:
                layout.label(text='Legacy Streetside lights detected — check duplicates', icon='ERROR')
        layout.prop(s, 'advanced', toggle=True)
        if s.advanced:
            for key in ('offline', 'refresh', 'cache_root', 'inferred', 'clearance'):
                layout.prop(s, key)
        layout.label(text='Move/rotate TL_SET roots to edit whole sets')
        layout.prop(s, 'reviewed')
        row = layout.row()
        row.enabled = not _BUSY
        row.operator('traffic_lights.commit')
        layout.operator('traffic_lights.show_report')
        layout.label(text='Prior sets archived, never deleted')
        layout.label(text='Existing tools and exporter unchanged')


CLASSES = (TLSettings, TLPreview, TLCommit, TLReport, TLPanel)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.tl_settings = PointerProperty(type=TLSettings)


def unregister():
    global _POOL
    if _BUSY:
        raise RuntimeError('Cancel/wait for traffic-light acquisition before disabling')
    if _POOL is not None:
        _POOL.shutdown(wait=False, cancel_futures=True)
        _POOL = None
    del bpy.types.Scene.tl_settings
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)