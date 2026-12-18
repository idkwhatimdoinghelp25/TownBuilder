"""Blender adapter: additive preview ONLY, no deletion/replacement/export ops."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from uuid import uuid4
import json
import math
import bpy
from bpy.props import BoolProperty, FloatProperty, PointerProperty, StringProperty
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from . import acquisition, context as saved_map, core, difference, matching, microsoft, namefill, planner, recovery

# This is a private vendored module, NOT the installed Named Places module.
acquisition.CACHE = 'missing_buildings_cache'
_POOL = None
_ACTIVE = None
GROUND = ('1GRASS', '1DIRT', '1CONCRETE')
NON_BUILDING = GROUND + ('1ROAD', 'MAPPED_SURFACE_', 'TB_REFERENCE_TERRAIN',
    'TB_TREE', 'TREE', 'EVIDENCE_GUIDED_', 'AC_', 'START_', 'PIT_')


def base_collection(scene):
    config = saved_map.read_map(scene)
    base = bpy.data.collections.get(config['collection'])
    if base is None or base.name not in {c.name for c in scene.collection.children_recursive}:
        raise ValueError('Saved TownBuilder collection is missing from this scene')
    if abs(scene.unit_settings.scale_length - 1) > 1e-8:
        raise ValueError('Keep original scene scale_length = 1; do not pre-scale')
    if base.instance_offset.length > 1e-8:
        raise ValueError('Generated collection instance offset is not supported')
    return base


def identity_matrix(obj):
    return all(abs(obj.matrix_world[i][j] - (1 if i == j else 0)) < 1e-5
               for i in range(4) for j in range(4))


def inspect_scene(scene):
    base = base_collection(scene)
    existing, unsupported, ground, roads = {}, [], [], []
    for obj in base.all_objects:
        if obj.type != 'MESH':
            continue
        if obj.name.startswith(GROUND + ('1ROAD',)):
            if not identity_matrix(obj) or obj.modifiers or obj.constraints:
                raise ValueError('Terrain/road transformed or modified; map alignment is unverified')
            (roads if obj.name.startswith('1ROAD') else ground).append(obj)
    if not ground or not roads:
        raise ValueError('Original generated terrain and 1ROAD meshes are required')
    # Hidden/previous additive buildings count as occupied, too. Never replace them.
    # Foreign mesh objects are conservative obstacles, not assumed buildings.
    for obj in scene.objects:
        if obj.type != 'MESH' or obj.name.startswith(NON_BUILDING):
            continue
        if any(obj.get(key) for key in ('ss_owner', 'sgw_owner', 'tl_owner', 'npv_owner')):
            continue
        box = None
        try:
            bounds = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
            box = (min(v.x for v in bounds), min(v.y for v in bounds),
                   max(v.x for v in bounds), max(v.y for v in bounds))
            if not all(math.isfinite(value) for value in box):
                box = None
                raise ValueError('Nonfinite object bounds')
            known_building = obj.name.startswith('HOUSE_') and obj.name in base.all_objects
            if not known_building and obj.get('mba_owner') != planner.OWNER:
                raise ValueError('Unclassified mesh; conservatively treated as obstacle')
            if obj.modifiers or obj.constraints or obj.data.shape_keys:
                raise ValueError('Modified/constrained/shape-key building; evaluated footprint unsupported')
            vertices = [tuple(obj.matrix_world @ v.co) for v in obj.data.vertices]
            faces = [tuple(p.vertices) for p in obj.data.polygons]
            signature = matching.signature(vertices, faces)
            if obj.get('mba_shape_signature') == signature and obj.get('mba_effective_footprint'):
                footprint = difference.normalized(json.loads(obj['mba_effective_footprint']))
            else:
                footprint = matching.footprint(vertices, faces)
            existing[obj.name] = {'footprint': footprint,
                'signature': signature,
                'basis': str(obj.get('basis', '')), 'hidden': obj.hide_get() or obj.hide_render}
        except (ValueError, RuntimeError) as exc:
            unsupported.append({'object': obj.name, 'bounds': box, 'reason': str(exc)})
    return existing, unsupported, ground, roads


def sampler(objects):
    vertices, triangles = [], []
    for obj in objects:
        obj.data.calc_loop_triangles()
        offset = len(vertices)
        vertices.extend(tuple(obj.matrix_world @ v.co) for v in obj.data.vertices)
        triangles.extend(tuple(offset + i for i in triangle.vertices) for triangle in obj.data.loop_triangles)
    if not triangles:
        raise ValueError('No usable terrain/road triangles')
    tree = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)
    ceiling = max(v[2] for v in vertices) + 100
    def sample(point):
        hit, _, _, _ = tree.ray_cast(Vector((point[0], point[1], ceiling)), Vector((0, 0, -1)))
        return float(hit.z) if hit is not None else None
    return sample


def acquire_sources(root, origin, radius, **options):
    named_only = options.pop('named_only', False)
    if named_only and options.pop('have_markers', False):
        return {}, {'source': 'Active scene name markers; no network required'}, {}
    records, osm_audit = acquisition.acquire(root, origin, radius, **options)
    if named_only:
        return records, {'OSM': osm_audit}, {}
    features, ms_audit = microsoft.acquire(root, origin, radius, **options)
    return records, {'OSM': osm_audit, 'Microsoft': ms_audit}, features


def scene_names(scene):
    """Read active Named Places markers only. Never move or change labels."""
    collection = bpy.data.collections.get(scene.get('npv_preview', ''))
    if collection is None:
        return None
    if collection.name not in {item.name for item in scene.collection.children_recursive}:
        return None
    places = []
    for obj in collection.all_objects:
        if obj.get('npv_kind') != 'AUDIT_MARKER_NOT_ARCHITECTURE' or not obj.get('npv_feature'):
            continue
        place = json.loads(obj['npv_feature'])
        point = obj.matrix_world.translation
        place['placement_xy'] = [float(point.x), float(point.y)]
        places.append(place)
    return places or None


def build_preview(scene, records, audit, expected_identity, default_height, microsoft_features=None,
                  name_first=True, named_places=None):
    if saved_map.identity(scene) != expected_identity:
        raise ValueError('Map origin, extent or collection changed during acquisition; no build')
    config = saved_map.read_map(scene)
    base = base_collection(scene)
    existing, unsupported, ground, roads = inspect_scene(scene)
    report = (namefill.plan(records, config, existing, unsupported, default_height, named_places) if name_first else
              planner.plan(records, config, existing, unsupported, default_height))
    if not name_first and microsoft_features is not None:
        recovery.add_microsoft(report, records, config, existing, unsupported, microsoft_features, default_height)
    report.update(acquisition=audit, scene_buildings=existing,
                  terrain_method='Actual terrain vertices + interior-anchor downward rays; no guessed Z',
                  road_check='Vertex/interior-anchor rays only; not an exhaustive polygon/road collision test')
    ground_z, road_z = sampler(ground), sampler(roads)
    prepared = []
    for entry in report['buildings']:
        if entry['status'] != 'candidate_missing_footprint':
            continue
        if entry.get('estimated_placeholder'):
            # Keep the name position fixed; shrink only the generic house, not the name.
            for scale in (1, .75, .5, .25):
                if scale > entry['placeholder_scale']:
                    continue
                shape = namefill.rectangle(entry['anchor_xy'], scale)
                points = planner.shape_points(shape) + [entry['anchor_xy']]
                if any(road_z(point) is not None for point in points):
                    continue
                try:
                    planner.prism(shape['polygons'][0]['outer'], [ground_z(point) for point in points], entry['height_m'])
                except ValueError:
                    continue
                # Every shared name must remain inside the shrunken house.
                if any(core.contains(place['point_xy'], shape) == 'outside' for place in entry['associated_places']):
                    continue
                entry.update(shape=shape, placeholder_scale=scale)
                break
            else:
                entry.update(status='road_or_terrain_at_name_review',
                    error='No tested house size fits terrain/road samples at the fixed name location')
                continue
        ring = entry['shape']['polygons'][0]['outer']
        pieces = entry.get('recovery_pieces')
        if pieces:
            retained = []
            for piece in pieces:
                centre = tuple(sum(point[i] for point in piece) / len(piece) for i in (0, 1))
                if not any(road_z(point) is not None for point in piece + [centre]):
                    retained.append(piece)
            entry['road_excluded_piece_count'] = len(pieces) - len(retained)
            remaining_area = sum(abs(core.signed_area(piece)) for piece in retained)
            if not retained or remaining_area < max(4, .05 * entry['source_area_m2']):
                entry['status'] = 'sampled_road_overlap_review'
                continue
            pieces = retained
            entry['recovery_pieces'] = pieces
            entry['recovered_shape'] = difference.as_shape(pieces)
            entry['uncovered_area_before_road_filter_m2'] = entry['uncovered_area_m2']
            entry['uncovered_area_m2'] = remaining_area
            entry['associated_places_in_uncovered_area'] = [place for place in entry['associated_places']
                if core.contains(place['point_xy'], entry['recovered_shape']) == 'inside']
            largest = max(pieces, key=lambda piece: abs(core.signed_area(piece)))
            entry['anchor_xy'] = tuple(sum(point[i] for point in largest) / len(largest) for i in (0, 1))
        points = ([point for piece in pieces for point in piece] if pieces else ring) + [entry['anchor_xy']]
        # A partial road conflict is reported, never silently forced through.
        if any(road_z(p) is not None for p in points):
            entry['status'] = 'sampled_road_overlap_review'
            continue
        heights = [ground_z(p) for p in points]
        try:
            vertices, faces = (difference.prisms(pieces, heights, entry['height_m']) if pieces else
                               planner.prism(ring, heights, entry['height_m']))
        except ValueError as exc:
            entry.update(status='terrain_grounding_review', error=str(exc))
            continue
        entry.update(status='preview_shell_created', terrain_samples=heights,
                     shell_top_z=max(heights) + entry['height_m'])
        prepared.append((entry, vertices, faces))
    by_source = {entry['source_id']: entry for entry in report['buildings']}
    for entry in report['buildings']:
        if entry.get('shared_source_id') and by_source[entry['shared_source_id']]['status'] != 'preview_shell_created':
            entry.update(status='shared_placeholder_blocked_review',
                         error=by_source[entry['shared_source_id']].get('error', 'Shared house not created'))
    planner.recount(report)
    # All planning/ground checks precede Blender datablock creation.
    token = uuid4().hex[:8]
    collection = None
    try:
        if prepared:
            collection = bpy.data.collections.new('MBA_PREVIEW_' + token)
            collection['mba_owner'] = planner.OWNER
            collection['mba_map_identity'] = expected_identity
            collection['mba_export_approved'] = False
            collection.hide_render = True
            material = bpy.data.materials.new('MBA_Experimental_Amber_' + token)
            material.diffuse_color = (0.9, 0.38, 0.05, 1)
            for entry, vertices, faces in prepared:
                names = list(dict.fromkeys(p['name'] for p in entry['associated_places']))
                title = ' / '.join(names) if names else 'Unnamed mapped building'
                short = title.encode('utf-8')[:40].decode('utf-8', errors='ignore')
                mesh = bpy.data.meshes.new('MBA_' + token + '_' + entry['source_id'].replace('/', '_'))
                mesh.from_pydata(vertices, [], faces)
                mesh.update()
                obj = bpy.data.objects.new('MBA ' + short, mesh)
                collection.objects.link(obj)
                mesh.materials.append(material)
                obj.color = material.diffuse_color
                obj['mba_owner'] = planner.OWNER
                obj['mba_source_id'] = entry['source_id']
                obj['mba_export_approved'] = False
                obj['mba_evidence'] = json.dumps(entry, ensure_ascii=False, allow_nan=False)
                obj['mba_effective_footprint'] = json.dumps(entry.get('recovered_shape', entry['shape']), allow_nan=False)
                obj['mba_shape_signature'] = matching.signature(vertices, faces)
                obj['basis'] = entry.get('source_provider', 'OSM') + ' footprint; flat-roof placeholder; ' + entry['height_basis']
                entry['preview_object'] = obj.name
            # Sibling of the base, never under the frozen export collection.
            scene.collection.children.link(collection)
            if collection.name in {c.name for c in base.children_recursive}:
                raise ValueError('Preview unexpectedly inside export collection')
        report['preview_collection'] = collection.name if collection else None
        text = bpy.data.texts.new('MBA_REPORT_' + token + '.json')
        text.write(recovery.compact(report) if name_first else json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
        summary = bpy.data.texts.new('MBA_SMALL_SUMMARY_' + token + '.txt')
        small = recovery.compact(report)
        summary.write(small)
        if collection:
            collection['mba_report'] = text.name
        scene['mba_last_report'] = text.name
        scene['mba_last_summary'] = summary.name
        scene['mba_summary_text'] = small
        scene['mba_status'] = f'v{planner.VERSION}: {len(prepared)} new houses. Copy small summary below.'
        return report
    except Exception:
        # No destructive rollback: retain partial new evidence hidden, never
        # alter any pre-existing object, collection, report or map/export state.
        if collection:
            collection.hide_viewport = True
            collection.hide_render = True
            collection['mba_failed_build'] = True
        raise


class MBA_Settings(bpy.types.PropertyGroup):
    cache_root: StringProperty(name='Moved/cache folder', subtype='DIR_PATH', default='')
    offline: BoolProperty(name='Offline: matching cache only', default=False)
    refresh: BoolProperty(name='Refresh source (retain old cache)', default=False)
    default_height: FloatProperty(name='Estimated height (m)', default=3, min=2, max=30)


class MBA_OT_Build(bpy.types.Operator):
    bl_idname = 'mba.preview_missing_buildings'
    bl_label = 'Fill Names With Placeholder Houses'
    bl_description = 'Add a generic house at each building-type name without an existing building; no naming changes'
    _timer = None

    def execute(self, context):
        global _POOL, _ACTIVE
        if _ACTIVE is not None:
            self.report({'ERROR'}, 'A Missing Buildings request is already running')
            return {'CANCELLED'}
        try:
            if context.mode != 'OBJECT':
                raise ValueError('Switch to Object Mode')
            self._scene = context.scene
            config = saved_map.read_map(self._scene)
            inspect_scene(self._scene)
            self._identity = saved_map.identity(self._scene)
            settings = self._scene.mba_settings
            self._height = settings.default_height
            self._places = scene_names(self._scene)
            self._cancel = Event()
            root = str(Path(bpy.path.abspath(settings.cache_root.strip() or config['output'])).expanduser())
            if _POOL is None:
                _POOL = ThreadPoolExecutor(max_workers=1)
            self._future = _POOL.submit(acquire_sources, root, config['origin'], config['half_extent_m'],
                offline=settings.offline, refresh=settings.refresh, cancelled=self._cancel.is_set,
                named_only=True, have_markers=bool(self._places))
            self._timer = context.window_manager.event_timer_add(.5, window=context.window)
            context.window_manager.modal_handler_add(self)
            _ACTIVE = self
            self._scene['mba_status'] = 'Reading named places for generic houses. ESC cancels; originals untouched.'
            return {'RUNNING_MODAL'}
        except Exception as exc:
            if hasattr(self, '_cancel'):
                self._cancel.set()
            self.finish(context)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

    def finish(self, context):
        global _ACTIVE
        if self._timer:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        if _ACTIVE is self:
            _ACTIVE = None

    def modal(self, context, event):
        if event.type == 'ESC':
            self._cancel.set()
            self._scene['mba_status'] = 'Cancellation requested; waiting for in-flight request to return.'
        if event.type != 'TIMER' or not self._future.done():
            return {'PASS_THROUGH'}
        try:
            records, audit, microsoft_features = self._future.result()
            if self._cancel.is_set():
                raise ValueError('Cancelled; no scene additions made')
            if context.scene != self._scene:
                raise ValueError('Active scene changed; no preview made')
            # Re-read positions after download: respect current names, do not restore stale locations.
            build_preview(self._scene, records, audit, self._identity, self._height, microsoft_features,
                          name_first=True, named_places=scene_names(self._scene) or self._places)
            self.finish(context)
            self.report({'INFO'}, 'Missing Buildings preview complete; no export changes')
            return {'FINISHED'}
        except Exception as exc:
            try:
                self._scene['mba_status'] = str(exc)
            except ReferenceError:
                pass
            self.finish(context)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}

    def cancel(self, context):
        if hasattr(self, '_cancel'):
            self._cancel.set()
        self.finish(context)


class MBA_OT_CopySummary(bpy.types.Operator):
    bl_idname = 'mba.copy_summary'
    bl_label = 'Copy Small Summary'
    bl_description = 'Copy the bounded diagnostic summary; paste directly in ARIA, no editor switching'

    def execute(self, context):
        value = context.scene.get('mba_summary_text')
        if not value:
            self.report({'WARNING'}, 'No new summary yet; run Fill Names first')
            return {'CANCELLED'}
        context.window_manager.clipboard = value
        self.report({'INFO'}, 'Small summary copied. Paste into ARIA.')
        return {'FINISHED'}


class MBA_PT_Panel(bpy.types.Panel):
    bl_label = 'Missing Buildings 0.3.0 — Name Fill'
    bl_idname = 'MBA_PT_main'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Missing Buildings'

    def draw(self, context):
        layout = self.layout
        layout.label(text='EXPERIMENTAL • NO EXPORT APPROVAL', icon='INFO')
        try:
            config = saved_map.read_map(context.scene)
            layout.label(text=f"Origin: {config['origin']['latitude']:.6f}, {config['origin']['longitude']:.6f}")
            layout.label(text=f"Full map width: {2 * config['half_extent_m']:g} m")
        except Exception as exc:
            layout.label(text=str(exc)[:100], icon='ERROR')
        options = context.scene.mba_settings
        layout.prop(options, 'cache_root')
        layout.prop(options, 'offline')
        layout.prop(options, 'refresh')
        layout.prop(options, 'default_height')
        row = layout.row()
        row.enabled = _ACTIVE is None
        row.operator('mba.preview_missing_buildings')
        layout.label(text='v0.3.0 • Name without building = generic house')
        layout.label(text='Existing and older preview buildings are retained.')
        layout.label(text='Hide preview using its Outliner collection eye.')
        if context.scene.get('mba_status'):
            layout.label(text=context.scene['mba_status'])
        if context.scene.get('mba_last_report'):
            layout.label(text='Text Editor: ' + context.scene['mba_last_report'])
        if context.scene.get('mba_last_summary'):
            layout.label(text='Send: ' + context.scene['mba_last_summary'])
        layout.operator('mba.copy_summary', icon='COPYDOWN')


CLASSES = (MBA_Settings, MBA_OT_Build, MBA_OT_CopySummary, MBA_PT_Panel)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.mba_settings = PointerProperty(type=MBA_Settings)


def unregister():
    global _POOL
    if _ACTIVE is not None:
        _ACTIVE._cancel.set()
    if _POOL is not None:
        _POOL.shutdown(wait=False, cancel_futures=True)
        _POOL = None
    if hasattr(bpy.types.Scene, 'mba_settings'):
        del bpy.types.Scene.mba_settings
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)