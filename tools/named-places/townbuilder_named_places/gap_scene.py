"""Blender gap preview/approval transactions. No original-object deletion/replacement."""
import json
from uuid import uuid4
import bpy
from . import core, matching, gaps, context as saved_map, presentation


def check(scene,col,approved=False):
    from . import blender_ui as ui
    base=ui.base_collection(scene)
    if col.get('npv_owner')!=core.OWNER or col.get('npv_gap_batch') is None or col.children:
        raise ValueError('Foreign/nested infill collection; no changes made')
    if any(o.get('npv_kind')!='GAP_PLACEHOLDER' or o.get('npv_owner')!=core.OWNER or len(o.users_collection)!=1 for o in col.objects):
        raise ValueError('Foreign/shared infill objects; move them to a separate collection before rebuilding')
    parents=[c for c in bpy.data.collections if col.name in c.children]
    if approved:
        if parents!=[base] or col.name in scene.collection.children:
            raise ValueError('Approved batch links changed; inspect before continuing')
    elif parents or col.name not in scene.collection.children:
        raise ValueError('Preview must be directly under the scene, outside export')
    if any(s!=scene and col.name in {c.name for c in s.collection.children_recursive} for s in bpy.data.scenes):
        raise ValueError('Infill shared with another scene; no changes made')
    return col


def preview(scene):
    name=scene.get('npv_gap_preview','')
    col=bpy.data.collections.get(name)
    # Deletion/rescan is supported. Missing collections are never reconstructed
    # as a prerequisite, and no surviving objects are deleted to clear pointers.
    return check(scene,col) if col is not None else None


def box_shape(obj):
    points=[tuple(obj.matrix_world@v.co) for v in obj.data.vertices]
    if not points: return None
    a,b=min(v[0] for v in points),min(v[1] for v in points)
    c,d=max(v[0] for v in points),max(v[1] for v in points)
    if c-a<.01 or d-b<.01: return None
    return gaps.poly([(a,b),(c,b),(c,d),(a,d)])


def obstacles(scene,buildings,unsupported):
    from . import blender_ui as ui
    extras=[];seen=[]
    unsupported_names={p['object'] for p in unsupported}
    for obj in ui.base_collection(scene).all_objects:
        if obj.type!='MESH': continue
        if obj.get('npv_kind')=='GAP_PLACEHOLDER' or obj.name in unsupported_names:
            shape=box_shape(obj)
            if shape: extras.append(shape)
            if obj.get('npv_kind')=='GAP_PLACEHOLDER':
                seen.extend(json.loads(obj.get('npv_gap_sources','[]')))
        elif obj.name.startswith(('1ROAD','MAPPED_SURFACE_')):
            if obj.modifiers or obj.constraints:
                raise ValueError('Road/paved geometry has modifiers; collision checks cannot be guaranteed')
            obj.data.calc_loop_triangles()
            for tri in obj.data.loop_triangles:
                ring=[tuple(obj.matrix_world@obj.data.vertices[i].co)[:2] for i in tri.vertices]
                if abs(core.signed_area(ring))>.01: extras.append(gaps.poly(ring))
    return extras,seen


def material(inferred):
    # Never reuse/edit a material by name: a user may own that datablock.
    mat=bpy.data.materials.new('Inferred shop placeholder' if inferred else 'Mapped footprint placeholder')
    mat.diffuse_color=(.65,.34,.12,1.) if inferred else (.40,.43,.46,1.)
    mat.use_nodes=True
    bs=next((n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
    if bs: bs.inputs['Base Color'].default_value=mat.diffuse_color
    return mat


def build(scene,records,audit,expected_identity,options):
    from . import blender_ui as ui
    if saved_map.identity(scene)!=expected_identity:
        raise ValueError('Saved map changed during download; previous infill retained')
    base=ui.base_collection(scene);previous=preview(scene)
    config=saved_map.read_map(scene)
    buildings,unsupported,surfaces=ui.inspect_buildings(scene)
    extra,seen=obstacles(scene,buildings,unsupported)
    inventory=core.inventory(records,config['origin'],config['half_extent_m'])
    roads=gaps.road_context(records,config['origin'])
    plan=gaps.plan(inventory,buildings,roads,config['half_extent_m'],extra_blockers=extra,seen_ids=seen,
        **{k:v for k,v in options.items() if k!='height'})
    ground=ui.surface_sampler(scene,buildings,include_buildings=False)
    stage=bpy.data.collections.new('Missing Buildings — Preview')
    stage['npv_owner']=core.OWNER;stage['npv_gap_batch']=uuid4().hex
    stage['npv_state']='BUILDING_NOT_EXPORTED';stage['npv_map_identity']=expected_identity
    scene.collection.children.link(stage)
    built=[]
    try:
        mats={}
        for proposal in plan['proposals']:
            try: vertices,faces=gaps.mesh(proposal['parts'],ground,options['height'])
            except core.GeometryError as exc:
                plan['notes'].append({'names':proposal['names'],'status':'No safe ground placement','reason':str(exc)});continue
            name=presentation.readable_name({'name':proposal['names'][0]})
            data=bpy.data.meshes.new(name+' — placeholder mesh')
            data.from_pydata(vertices,[],faces);data.update()
            obj=bpy.data.objects.new(name,data);stage.objects.link(obj)
            obj['npv_owner']=core.OWNER;obj['npv_kind']='GAP_PLACEHOLDER'
            obj['npv_gap_sources']=json.dumps(proposal['source_ids'])
            obj['npv_gap_basis']=proposal['basis'];obj['npv_gap_names']=json.dumps(proposal['names'],ensure_ascii=False)
            obj['npv_gap_key']=proposal['key'];obj['npv_gap_inferred']=proposal['inferred_outline']
            obj['npv_gap_batch']=stage['npv_gap_batch']
            if proposal['inferred_outline'] not in mats: mats[proposal['inferred_outline']]=material(proposal['inferred_outline'])
            data.materials.append(mats[proposal['inferred_outline']])
            built.append(proposal)
        report={'scope':'Simple missing-building infill preview, NOT faithful branch reconstruction',
            'map':config,'acquisition':audit,'proposals':plan,'built_keys':[p['key'] for p in built],
            'unsupported_scene_buildings':unsupported,'original_surface_inventory':surfaces,
            'export_approved_at_report_creation':False,'ground_basis':'Actual generated ground/road BVH; no roof datum',
            'inference_warning':'Strip depths, chunk boundaries, building heights and corner joins are proposals, not surveyed geometry'}
        text=bpy.data.texts.new('Missing Buildings — Report.json')
        text.write(json.dumps(report,indent=2,ensure_ascii=False))
        stage['npv_gap_report']=text.name
        stage['npv_gap_grounded']=True
        if not built:
            stage['npv_state']='EMPTY_NOT_EXPORTED';stage.hide_render=True;stage.hide_viewport=True
            scene['npv_gap_status']='No safe new buildings; previous preview retained. See '+text.name
            scene['npv_gap_counts']=json.dumps({'New placeholders':0,'Review/skipped':len(plan['notes'])})
            return
        check(scene,stage)
        if stage.name in {c.name for c in base.children_recursive}: raise ValueError('Stage entered export unexpectedly')
        old_pointer=scene.get('npv_gap_preview','')
        old_state=previous.get('npv_state') if previous else None
        old_hidden=(previous.hide_render,previous.hide_viewport) if previous else None
        try:
            if previous:
                previous['npv_state']='ARCHIVED_NOT_EXPORTED'
                previous.hide_render=True;previous.hide_viewport=True
            stage['npv_state']='PREVIEW_NOT_EXPORTED';scene['npv_gap_preview']=stage.name
            if scene.get('npv_gap_preview')!=stage.name: raise ValueError('Preview pointer read-back failed')
        except Exception:
            scene['npv_gap_preview']=old_pointer
            if previous:
                previous['npv_state']=old_state
                previous.hide_render,previous.hide_viewport=old_hidden
            raise
        scene['npv_gap_counts']=json.dumps({'New placeholders':len(built),
            'Mapped outlines':sum(not p['inferred_outline'] for p in built),
            'Inferred outlines':sum(p['inferred_outline'] for p in built),'Existing/review/skipped':len(plan['notes'])})
        scene['npv_gap_status']='Preview ready — review roofs/roads/strip shape before approval.'
    except Exception:
        stage['npv_state']='FAILED_NOT_EXPORTED';stage.hide_render=True;stage.hide_viewport=True
        raise


def collision_check(scene,col):
    from . import blender_ui as ui
    buildings,unsupported,_=ui.inspect_buildings(scene)
    extras,_=obstacles(scene,buildings,unsupported)
    fixed=gaps.Blockers([v['footprint'] for v in buildings.values()]+extras)
    accepted=[]
    for obj in col.objects:
        if obj.type!='MESH' or obj.modifiers or obj.constraints or obj.hide_get() or obj.hide_render:
            raise ValueError('Hidden/non-mesh/modified placeholders need review before approval')
        obj.data.calc_loop_triangles()
        rings=[]
        for tri in obj.data.loop_triangles:
            ring=[tuple(obj.matrix_world@obj.data.vertices[i].co)[:2] for i in tri.vertices]
            ring=gaps.clean(ring)
            if ring: rings.append(ring)
        if not rings: raise ValueError('Empty/degenerate placeholder geometry')
        for ring in rings:
            for blocker in fixed.nearby(ring):
                overlap=matching.clip_convex(ring,blocker)
                if len(overlap)>=3 and abs(core.signed_area(overlap))>.03:
                    raise ValueError('A placeholder overlaps an existing building/road/paved surface; edit and retry')
        # Existing preview chunks were mutually clipped at generation. Re-check
        # cross-object edits without rejecting touching seams or shared roof/floor.
        prior=gaps.Blockers([gaps.poly(r) for r in accepted])
        for ring in rings:
            for blocker in prior.nearby(ring):
                overlap=matching.clip_convex(ring,blocker)
                if len(overlap)>=3 and abs(core.signed_area(overlap))>.03:
                    raise ValueError('Placeholder chunks overlap after editing; separate/trim before approval')
        accepted.extend(rings)


def approve(scene):
    from . import blender_ui as ui
    col=preview(scene)
    if col is None or not col.objects: raise ValueError('Build a missing-building preview first')
    if col.get('npv_map_identity')!=saved_map.identity(scene): raise ValueError('Preview belongs to different map coordinates/extent')
    collision_check(scene,col)
    base=ui.base_collection(scene)
    old=col.get('npv_state');pointer=scene.get('npv_gap_preview','')
    linked=False;unlinked=False
    try:
        base.children.link(col);linked=True
        scene.collection.children.unlink(col);unlinked=True
        col['npv_state']='APPROVED_FOR_EXPORT';scene['npv_gap_preview']=''
        check(scene,col,approved=True)
    except Exception:
        if col.name not in scene.collection.children: scene.collection.children.link(col)
        if col.name in base.children: base.children.unlink(col)
        col['npv_state']=old;scene['npv_gap_preview']=pointer
        raise
    scene['npv_gap_status']='Approved: '+col.name+'. Original Prepare AC Source Package route unchanged.'


def revoke(scene,obj):
    from . import blender_ui as ui
    if obj is None or obj.get('npv_kind')!='GAP_PLACEHOLDER' or len(obj.users_collection)!=1:
        raise ValueError('Select one gap building from the approved batch to return')
    col=obj.users_collection[0]
    check(scene,col,approved=True)
    if preview(scene) is not None: raise ValueError('An active preview already exists; archive/move it before returning this batch')
    base=ui.base_collection(scene);old=col.get('npv_state');pointer=scene.get('npv_gap_preview','')
    linked=False;unlinked=False
    try:
        scene.collection.children.link(col);linked=True
        base.children.unlink(col);unlinked=True
        col['npv_state']='PREVIEW_NOT_EXPORTED';scene['npv_gap_preview']=col.name
        check(scene,col)
    except Exception:
        if col.name not in base.children: base.children.link(col)
        if col.name in scene.collection.children: scene.collection.children.unlink(col)
        col['npv_state']=old;scene['npv_gap_preview']=pointer
        raise
    scene['npv_gap_status']='Batch returned to editable preview; excluded from export.'