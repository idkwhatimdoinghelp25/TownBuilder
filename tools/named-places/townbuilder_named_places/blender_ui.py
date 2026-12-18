"""Blender discovery/matching preview adapter. NO export/replacement operation."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import json
import math
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4
import bpy
from bpy.props import BoolProperty, PointerProperty, StringProperty, FloatProperty
from . import acquisition, context as saved_map, core, matching, presentation

_POOL=None
_BUSY=False
_CURRENT_CANCEL=None


def base_collection(scene):
    config=saved_map.read_map(scene)
    base=bpy.data.collections.get(config['collection'])
    if base is None or base.name not in {c.name for c in scene.collection.children_recursive}:
        raise ValueError('Saved generated collection is missing from this scene')
    if abs(scene.unit_settings.scale_length-1)>1e-8:
        raise ValueError('Keep the original metric scene scale; no pre-scaling')
    return base


def preview_collection(scene):
    name=scene.get('npv_preview','')
    col=bpy.data.collections.get(name)
    # A user-deleted preview is not a dependency. Surviving foreign/shared
    # collections are still validated below; never delete anything to recover.
    if name and col is None: return None
    if col is not None:
        if col.get('npv_owner')!=core.OWNER or col.children:
            raise ValueError('Foreign/nested preview content; no existing output changed')
        if any(obj.get('npv_owner')!=core.OWNER or len(obj.users_collection)!=1 for obj in col.all_objects):
            raise ValueError('Foreign/shared preview object; no existing output changed')
        if col.name not in scene.collection.children or any(col.name in c.children for c in bpy.data.collections):
            raise ValueError('Preview has unexpected collection links; no changes made')
        if any(other!=scene and col.name in {c.name for c in other.collection.children_recursive} for other in bpy.data.scenes):
            raise ValueError('Preview shared with another scene; no changes made')
    return col


def inspect_buildings(scene):
    base=base_collection(scene)
    found,unsupported={},[]
    surface_counts={}
    for obj in base.all_objects:
        if obj.type=='MESH' and obj.name.startswith(('1ROAD','1GRASS','1DIRT','1CONCRETE')):
            surface_counts[obj.name]={'vertices':len(obj.data.vertices),'faces':len(obj.data.polygons)}
            if any(abs(obj.matrix_world[i][j]-(1 if i==j else 0))>1e-5 for i in range(4) for j in range(4)):
                raise ValueError('Generated terrain/road transformed; geographic alignment unverified')
        if obj.type!='MESH' or not obj.name.startswith('HOUSE_'):
            continue
        try:
            if obj.modifiers or obj.constraints:
                raise ValueError('Modifiers/constraints require evaluated-mesh support; not silently ignored')
            if any(obj.get(key) for key in ('ss_owner','sgw_owner','tl_owner','npv_owner')):
                raise ValueError('Object owned by a companion tool')
            vertices=[tuple(obj.matrix_world@v.co) for v in obj.data.vertices]
            faces=[tuple(p.vertices) for p in obj.data.polygons]
            found[obj.name]={'footprint':matching.footprint(vertices,faces),
                'signature':matching.signature(vertices,faces),
                'zmin':min(v[2] for v in vertices),'zmax':max(v[2] for v in vertices),
                'visible_for_prepared_export':not obj.hide_get() and not obj.hide_render,
                'source_basis':str(obj.get('basis',''))}
        except (ValueError,RuntimeError) as exc:
            unsupported.append({'object':obj.name,'reason':str(exc)})
    if not any(name.startswith('1ROAD') for name in surface_counts):
        raise ValueError('No original generated 1ROAD geometry found')
    return found,unsupported,surface_counts


def enrich_inventory(result,proposals,buildings):
    for place in result['places']:
        place['scene_candidates']=[{'source_building':bid,**proposals[bid]}
                  for bid in place['source_buildings'] if bid in proposals]
        strong=[p for p in place['scene_candidates'] if p['status']=='strong_spatial_association_not_identity_proof']
        if len(strong)==1 and len(place['source_buildings'])==1 and place['association'] in (
                'point_inside_source_building','named_source_footprint'):
            candidate=strong[0]['candidates'][0]
            if buildings[candidate['object']]['visible_for_prepared_export']:
                place['scene_match']='strong_spatial_association_requires_review'
                place['matched_object']=candidate['object']
        # Lookup matching alone never authorizes a reference-backed replacement.
        # Separate gap batches have their own explicit export approval path.
        place['replacement_eligible']=False
        point,basis=presentation.anchor(place['geometry'])
        place['preview_anchor_xy']=point
        place['preview_anchor_basis']=basis
        place['review_status']=presentation.review_status(place)
        place['google_maps_reference_url']='https://www.google.com/maps/search/?'+urlencode({
            'api':1,'query':f"{result['origin']['latitude']+point[1]/111320:.7f},"
            f"{result['origin']['longitude']+point[0]/(111320*math.cos(math.radians(result['origin']['latitude']))):.7f}"})
    return result


def make_label(col,place,z):
    point=place['preview_anchor_xy']
    name=presentation.readable_name(place)
    root=bpy.data.objects.new(name,None)
    col.objects.link(root)
    root.location=(*point,z)
    root.empty_display_type='PLAIN_AXES'
    root.empty_display_size=1.5
    root['npv_owner']=core.OWNER
    root['npv_feature']=json.dumps(place,ensure_ascii=False)
    root['npv_reference_url']=place['google_maps_reference_url']
    root['npv_kind']='AUDIT_MARKER_NOT_ARCHITECTURE'
    root['npv_source_id']=place['id']
    root['npv_review_status']=place['review_status']
    text=bpy.data.curves.new(name+' — label','FONT')
    text.body=place['name'][:100]
    if not place.get('matched_object'):
        text.body+='\n[location only]'
    elif place.get('shared_building_review'):
        text.body+='\n[shared building]'
    text.size=1.0
    text.align_x='CENTER'
    label=bpy.data.objects.new(name+' — label',text)
    col.objects.link(label)
    label.parent=root
    label.location=(0,0,.2)
    label.show_in_front=True
    label['npv_owner']=core.OWNER
    label['npv_kind']='AUDIT_MARKER_NOT_EXPORT_SIGNAGE'
    label['npv_source_id']=place['id']
    root.show_name=False
    if 'matched_object' in place:
        root['npv_matched_object']=place['matched_object']


def surface_sampler(scene,buildings,include_buildings=True):
    """Read-only BVH of actual supported roofs/roads/ground, not a DEM guess."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    vertices,triangles=[],[]
    for obj in base_collection(scene).all_objects:
        if obj.type!='MESH' or obj.hide_get() or obj.hide_render: continue
        if not ((include_buildings and obj.name in buildings) or obj.name.startswith(('1ROAD','1GRASS','1DIRT','1CONCRETE'))): continue
        if obj.modifiers or obj.constraints: continue
        obj.data.calc_loop_triangles()
        offset=len(vertices)
        vertices.extend(tuple(obj.matrix_world@v.co) for v in obj.data.vertices)
        triangles.extend(tuple(offset+i for i in t.vertices) for t in obj.data.loop_triangles)
    if not triangles: return lambda point:None
    ceiling=max(v[2] for v in vertices)+100
    tree=BVHTree.FromPolygons(vertices,triangles,all_triangles=True)
    def sample(point):
        hit,_,_,_=tree.ray_cast(Vector((point[0],point[1],ceiling)),Vector((0,0,-1)))
        return hit.z if hit is not None else None
    return sample


def rename_existing(scene):
    """Names only; preserve edited locations, label text, reports and source IDs."""
    col=preview_collection(scene)
    if col is None: raise ValueError('No existing Named Places preview in this scene')
    planned=[]
    for obj in col.all_objects:
        if obj.get('npv_kind')!='AUDIT_MARKER_NOT_ARCHITECTURE': continue
        place=json.loads(obj['npv_feature'])
        name=presentation.readable_name(place)
        planned.append((obj,name))
        for child in obj.children:
            if child.get('npv_owner')==core.OWNER and child.get('npv_kind')=='AUDIT_MARKER_NOT_EXPORT_SIGNAGE':
                planned.append((child,name+' — label'))
    old=[(obj,obj.name) for obj,_ in planned]
    try:
        for obj,name in planned: obj.name=name
    except Exception:
        for obj,name in old: obj.name=name
        raise
    return sum(obj.get('npv_kind')=='AUDIT_MARKER_NOT_ARCHITECTURE' for obj,_ in planned)


def build_preview(scene,records,audit,expected_identity):
    if saved_map.identity(scene)!=expected_identity:
        raise ValueError('Map coordinates/extent/collection changed during download; previous output retained')
    base=base_collection(scene)
    previous=preview_collection(scene)
    config=saved_map.read_map(scene)
    buildings,unsupported,surfaces=inspect_buildings(scene)
    result=core.inventory(records,config['origin'],config['half_extent_m'])
    proposals=matching.associate(result,buildings,config['half_extent_m'])
    result=enrich_inventory(result,proposals,buildings)
    result.update(acquisition=audit,scene_geometry_inspected=True,
                  unsupported_scene_buildings=unsupported,source_scene_buildings=buildings,
                  source_building_scene_matches=proposals,original_surface_inventory=surfaces,
                  note='Discovery/matching overlay only. Labels are not architectural reconstructions and cannot be approved. Gap building batches have a separate explicit approval path; original-building suppression is not implemented.')
    sample_surface=surface_sampler(scene,buildings)
    global_top=max((v['zmax'] for v in buildings.values()),default=0)+2
    for place in result['places']:
        place['preview_z'],place['preview_height_basis']=presentation.pin_height(
            place['preview_anchor_xy'],buildings.get(place.get('matched_object')),sample_surface,global_top)
    text=bpy.data.texts.new('Named Places — Report.json')
    text.write(json.dumps(result,indent=2,ensure_ascii=False))
    scene['npv_report']=text.name
    scene['npv_counts']=json.dumps({'named_places':len(result['places']),
        'strong_scene_matches':sum('matched_object' in p for p in result['places']),
        'source_or_site_only':sum('matched_object' not in p for p in result['places']),
        'source_geometry_unresolved':len(result['unresolved_geometry']),
        'unsupported_scene_buildings':len(unsupported)})
    if not result['places']:
        scene['npv_status']='Acquisition complete; no named in-bounds candidates with usable geometry. Previous preview retained; inspect unresolved geometry/report.'
        return
    stage=bpy.data.collections.new('Named Places — Preview')
    stage['npv_owner']=core.OWNER
    stage['npv_state']='BUILDING_NOT_EXPORTED'
    stage['npv_map_identity']=expected_identity
    scene.collection.children.link(stage)
    try:
        for place in result['places']:
            make_label(stage,place,place['preview_z'])
        if stage.name in {c.name for c in base.children_recursive} or stage==base:
            raise ValueError('Preview unexpectedly entered export hierarchy')
        if any(o.get('npv_owner')!=core.OWNER for o in stage.all_objects):
            raise ValueError('Unexpected foreign preview content')
        # Commit scene pointers only after the complete stage exists. Previous
        # preview data and manual edits are retained, not deleted.
        old_previous_state=previous.get('npv_state') if previous else None
        old_hidden=(previous.hide_render,previous.hide_viewport) if previous else None
        old_pointer=scene.get('npv_preview','')
        try:
            if previous:
                previous['npv_state']='ARCHIVED_NOT_EXPORTED'
                previous.hide_render=True
                previous.hide_viewport=True
            stage['npv_state']='PREVIEW_NOT_EXPORTED'
            scene['npv_preview']=stage.name
            if scene.get('npv_preview')!=stage.name:
                raise ValueError('Preview state read-back failed')
        except Exception:
            scene['npv_preview']=old_pointer
            if previous:
                previous['npv_state']=old_previous_state or 'PREVIEW_NOT_EXPORTED'
                previous.hide_render,previous.hide_viewport=old_hidden
            raise
    except Exception:
        stage['npv_state']='FAILED_STAGE_NOT_EXPORTED'
        stage.hide_render=True
        stage.hide_viewport=True
        raise
    scene['npv_status']='Preview complete. Select a named pin for location/match details. No building or export changes.'


class NPVSettings(bpy.types.PropertyGroup):
    cache_root: StringProperty(name='Moved/cache root',subtype='DIR_PATH',description='Blank uses this saved map’s output directory; never changes the map’s original output setting')
    offline: BoolProperty(name='Offline: matching cache only',default=False)
    refresh: BoolProperty(name='Refresh: retain older cache versions',default=False)
    gap_depth: FloatProperty(name='Inferred shop depth (m)',default=12.,min=4.,max=35.)
    gap_width: FloatProperty(name='Isolated shop width (m)',default=9.,min=3.,max=25.)
    gap_height: FloatProperty(name='Placeholder height (m)',default=4.,min=2.,max=15.)
    gap_join: FloatProperty(name='Max shop-row spacing (m)',default=26.,min=5.,max=40.)


class NPV_OT_Build(bpy.types.Operator):
    bl_idname='npv.build_whole_map'
    bl_label='Discover Whole Map — Matching Preview'
    bl_description='Read saved map coordinates, download/cache whole-map sources and create a non-exported audit overlay. No original buildings are modified'
    _timer=None

    def execute(self,context):
        global _BUSY,_POOL,_CURRENT_CANCEL
        if _BUSY:
            self.report({'ERROR'},'Named-place acquisition already running')
            return {'CANCELLED'}
        try:
            if context.mode!='OBJECT': raise ValueError('Switch to Object Mode')
            scene=context.scene
            config=saved_map.read_map(scene)
            base_collection(scene)
            if getattr(self,'gap_mode',False):
                from . import gap_scene
                gap_scene.preview(scene)
            else: preview_collection(scene)
            self._identity=saved_map.identity(scene)
            self._scene=scene
            self._cancel=Event()
            _CURRENT_CANCEL=self._cancel
            options=scene.npv_settings
            if getattr(self,'gap_mode',False):
                self._gap_options={'depth':options.gap_depth,'width':options.gap_width,
                                   'height':options.gap_height,'strip_gap':options.gap_join}
            root=options.cache_root.strip() or config['output']
            root=str(Path(bpy.path.abspath(root)).expanduser())
            if _POOL is None: _POOL=ThreadPoolExecutor(max_workers=1)
            self._future=_POOL.submit(acquisition.acquire,root,config['origin'],config['half_extent_m'],
                offline=options.offline,refresh=options.refresh,cancelled=self._cancel.is_set)
            self._timer=context.window_manager.event_timer_add(.5,window=context.window)
            context.window_manager.modal_handler_add(self)
            _BUSY=True
            scene['npv_status']='Downloading/caching whole-map named-place sources. ESC cancels; existing previews/maps remain intact.'
            return {'RUNNING_MODAL'}
        except Exception as exc:
            if hasattr(self,'_cancel'): self._cancel.set()
            if self._timer:
                context.window_manager.event_timer_remove(self._timer)
                self._timer=None
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}

    def finish(self,context):
        global _BUSY
        if self._timer:
            context.window_manager.event_timer_remove(self._timer)
            self._timer=None
        _BUSY=False

    def modal(self,context,event):
        if event.type=='ESC':
            self._cancel.set()
            self._scene['npv_status']='Cancellation requested. In-flight network request may finish; existing preview retained.'
            # Keep polling until the worker exits; never start another build in
            # parallel with a still-running cancelled request.
        if event.type!='TIMER' or not self._future.done():
            return {'PASS_THROUGH'}
        try:
            records,audit=self._future.result()
            if self._cancel.is_set(): raise ValueError('Cancelled; no scene build performed')
            if context.scene!=self._scene: raise ValueError('Active scene changed; no preview built')
            if getattr(self,'gap_mode',False):
                from . import gap_scene
                gap_scene.build(self._scene,records,audit,self._identity,self._gap_options)
            else: build_preview(self._scene,records,audit,self._identity)
            self.finish(context)
            self.report({'INFO'},'Missing-building preview complete — review before export' if getattr(self,'gap_mode',False) else 'Named-place lookup complete — no building changes')
            return {'FINISHED'}
        except Exception as exc:
            try: self._scene['npv_status']=str(exc)+'; existing geometry retained.'
            except ReferenceError: pass
            self.finish(context)
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}

    def cancel(self,context):
        if hasattr(self,'_cancel'): self._cancel.set()
        self.finish(context)


class NPV_OT_Gaps(bpy.types.Operator):
    bl_idname='npv.fill_missing_buildings'
    bl_label='Fill Missing Buildings — Whole Map'
    bl_description='Keep existing buildings; preview named missing footprints and inferred shop strips. No original buildings changed; approval required for export'
    gap_mode=True
    _timer=None
    execute=NPV_OT_Build.execute
    modal=NPV_OT_Build.modal
    finish=NPV_OT_Build.finish
    cancel=NPV_OT_Build.cancel


class NPV_OT_ApproveGaps(bpy.types.Operator):
    bl_idname='npv.approve_gap_preview'
    bl_label='Approve Gap Buildings for Export'
    bl_description='Explicitly include the CURRENT gap-building preview in the original export hierarchy; originals remain unchanged'

    def execute(self,context):
        if _BUSY: return {'CANCELLED'}
        try:
            from . import gap_scene
            gap_scene.approve(context.scene)
        except Exception as exc:
            self.report({'ERROR'},str(exc));return {'CANCELLED'}
        self.report({'INFO'},'Gap buildings approved. Original exporter/units unchanged.')
        return {'FINISHED'}


class NPV_OT_RevokeGaps(bpy.types.Operator):
    bl_idname='npv.revoke_gap_preview'
    bl_label='Return Selected Approved Batch to Preview'

    def execute(self,context):
        if _BUSY: return {'CANCELLED'}
        try:
            from . import gap_scene
            gap_scene.revoke(context.scene,context.object)
        except Exception as exc:
            self.report({'ERROR'},str(exc));return {'CANCELLED'}
        return {'FINISHED'}


class NPV_OT_Rename(bpy.types.Operator):
    bl_idname='npv.rename_existing_pins'
    bl_label='Use Place Names on Existing Pins'
    bl_description='Rename only this preview’s pins/label objects; keep edited positions and label text. No download or regeneration'

    def execute(self,context):
        if _BUSY:
            self.report({'ERROR'},'Wait for discovery to finish before renaming')
            return {'CANCELLED'}
        try:
            count=rename_existing(context.scene)
        except (ValueError,KeyError,TypeError,RuntimeError) as exc:
            self.report({'ERROR'},str(exc))
            return {'CANCELLED'}
        self.report({'INFO'},f'{count} place pins renamed; locations and edits retained')
        return {'FINISHED'}


class NPV_OT_Reference(bpy.types.Operator):
    bl_idname='npv.open_maps_reference'
    bl_label='Open Selected Place in Google Maps'
    bl_description='Optional coordinate-specific reference in your browser; no Google login/key is required by this add-on, and no Google imagery is downloaded or copied'

    def execute(self,context):
        obj=context.object
        while obj and not obj.get('npv_reference_url'): obj=obj.parent
        if not obj or obj.get('npv_owner')!=core.OWNER:
            self.report({'ERROR'},'Select a named-place pin or its label')
            return {'CANCELLED'}
        url=obj['npv_reference_url']
        if not url.startswith('https://www.google.com/maps/search/?'):
            self.report({'ERROR'},'Unexpected reference URL; no browser opened')
            return {'CANCELLED'}
        bpy.ops.wm.url_open(url=url)
        return {'FINISHED'}


class NPV_PT_Panel(bpy.types.Panel):
    bl_label='Named Buildings — Gap Filler 0.2 TEST'
    bl_idname='NPV_PT_panel'
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category='Named Places'

    def draw(self,context):
        layout=self.layout
        layout.label(text='GAP FILLER 0.2 — TEST BUILD',icon='INFO')
        layout.label(text='Adds placeholders; never replaces originals.')
        try:
            config=saved_map.read_map(context.scene)
            layout.label(text=f"Origin: {config['origin']['latitude']:.6f}, {config['origin']['longitude']:.6f}")
            layout.label(text=f"Full map width: {config['half_extent_m']*2:g} m")
        except ValueError as exc:
            layout.label(text=str(exc)[:100],icon='ERROR')
        opts=context.scene.npv_settings
        layout.prop(opts,'cache_root')
        layout.prop(opts,'offline')
        layout.prop(opts,'refresh')
        gapbox=layout.box()
        gapbox.label(text='Missing shops / shared strip proposals')
        for prop in ('gap_depth','gap_width','gap_height','gap_join'): gapbox.prop(opts,prop)
        grow=gapbox.row();grow.enabled=not _BUSY
        grow.operator('npv.fill_missing_buildings')
        try:
            for key,value in json.loads(context.scene.get('npv_gap_counts','{}')).items():
                gapbox.label(text=key+': '+str(value))
        except (ValueError,TypeError): pass
        gapbox.label(text='Orange = inferred outline; grey = mapped.')
        arow=gapbox.row();arow.enabled=not _BUSY
        arow.operator('npv.approve_gap_preview')
        gapbox.operator('npv.revoke_gap_preview')
        status=context.scene.get('npv_gap_status','')
        if status: gapbox.label(text=status[:95])
        layout.label(text='Optional: names-only lookup overlay')
        row=layout.row()
        row.enabled=not _BUSY
        row.operator('npv.build_whole_map')
        rename=layout.row()
        rename.enabled=not _BUSY
        rename.operator('npv.rename_existing_pins')
        if _BUSY: layout.label(text='Downloading… ESC cancels; previous output retained.')
        try:
            titles={'named_places':'Places found','strong_scene_matches':'Building matches to review',
                    'source_or_site_only':'No confirmed building match','source_geometry_unresolved':'Missing source geometry',
                    'unsupported_scene_buildings':'Unsupported building meshes'}
            for k,v in json.loads(context.scene.get('npv_counts','{}')).items():
                layout.label(text=titles.get(k,k.replace('_',' '))+': '+str(v))
        except (ValueError,TypeError): pass
        report=context.scene.get('npv_report')
        if report: layout.label(text='Text Editor report: '+report)
        obj=context.object
        if obj and obj.get('npv_kind')=='GAP_PLACEHOLDER':
            box=layout.box()
            box.label(text=obj.name,icon='MESH_CUBE')
            box.label(text='Inferred outline — review' if obj.get('npv_gap_inferred') else 'Mapped outline — simple placeholder')
            box.label(text='No existing building replaced.')
        while obj and not obj.get('npv_feature'): obj=obj.parent
        if obj and obj.get('npv_owner')==core.OWNER:
            try:
                place=json.loads(obj['npv_feature'])
                box=layout.box()
                box.label(text=place.get('name','Unnamed place'),icon='PINNED')
                box.label(text=presentation.review_status(place))
                if place.get('matched_object'): box.label(text='Mesh: '+place['matched_object'])
                else: box.label(text='No nearest-building snap applied.')
                box.label(text=place.get('preview_anchor_basis','Mapped source position'))
                if place.get('preview_height_basis'): box.label(text=place['preview_height_basis'])
                else: box.label(text='Old floating preview: rebuild to ground pins.')
                if place.get('lifecycle') not in (None,'mapped_current_unverified'):
                    box.label(text='Listing status: '+str(place['lifecycle']).replace('_',' '))
            except (ValueError,TypeError): pass
        layout.operator('npv.open_maps_reference')
        layout.label(text='Markers/labels are an audit overlay, not real signage.')


CLASSES=(NPVSettings,NPV_OT_Build,NPV_OT_Gaps,NPV_OT_ApproveGaps,NPV_OT_RevokeGaps,NPV_OT_Rename,NPV_OT_Reference,NPV_PT_Panel)


def register():
    # Installation/enablement does not acquire data or touch scene geometry.
    for cls in CLASSES: bpy.utils.register_class(cls)
    bpy.types.Scene.npv_settings=PointerProperty(type=NPVSettings)


def unregister():
    global _POOL,_BUSY,_CURRENT_CANCEL
    if _CURRENT_CANCEL is not None: _CURRENT_CANCEL.set()
    if _POOL is not None:
        _POOL.shutdown(wait=False,cancel_futures=True)
        _POOL=None
    if hasattr(bpy.types.Scene,'npv_settings'): del bpy.types.Scene.npv_settings
    for cls in reversed(CLASSES): bpy.utils.unregister_class(cls)
    _BUSY=False
    # Do not remove preview objects, archives, reports or caches on disablement.