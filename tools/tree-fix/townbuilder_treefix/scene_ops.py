"""Reversible scene operations. Does not read/export an FBX or delete datablocks."""
import bpy
import numpy as np
import json,math
from collections import defaultdict
from uuid import uuid4
from .geometry import reduce_tree,world_vertices,chunks

STATE='tbtf02_state'
LINKS='tbtf02_original_links'

def root_collection(scene):
    root=bpy.data.collections.get(scene.get('tb2_collection',''))
    def contains(collection):
        return collection==root or any(contains(c) for c in collection.children)
    if root is None or not contains(scene.collection):
        raise ValueError('Switch to your original generated town scene. Its TownBuilder source collection was not found.')
    return root

def source_trees(scene):
    root=root_collection(scene)
    trees=[o for o in root.all_objects if o.type=='MESH' and o.name.startswith('TREE_AERIAL_CANDIDATE') and not o.hide_get() and not o.hide_render]
    if not trees:raise ValueError('No visible original TownBuilder trees found in this scene. Do not import an FBX; open the original town .blend.')
    for obj in trees:
        if '_EXPORT_' in obj.name or '_MAT_' in obj.name:raise ValueError('This appears to be an export scene. Switch to the original generated map scene.')
        if obj.library or obj.data.library or obj.override_library:raise ValueError('Linked/library tree objects are not supported.')
        if obj.parent or obj.modifiers or obj.constraints or obj.animation_data or obj.data.shape_keys:
            raise ValueError('Tree has a parent/modifier/constraint/animation/shape key: '+obj.name)
        if any(s!=scene for s in obj.users_scene):raise ValueError('Trees are shared with another scene. Use the original non-shared project copy.')
        if len(obj.material_slots)!=2 or any(s.material is None for s in obj.material_slots):raise ValueError('Expected the original bark and foliage material slots.')
        world_vertices([[0,0,0]],np.array(obj.matrix_world,dtype=float))
    return root,trees

def template(data):
    data.calc_loop_triangles()
    vertices=np.array([v.co[:] for v in data.vertices],dtype=float)
    faces=np.array([t.vertices[:] for t in data.loop_triangles],dtype=np.int32)
    materials=np.array([data.polygons[t.polygon_index].material_index for t in data.loop_triangles],dtype=np.int32)
    uv_layer=data.uv_layers.active
    if uv_layer is None:raise ValueError('Tree source mesh has no UV layer.')
    uv=np.zeros((len(vertices),2));seen=np.zeros(len(vertices),dtype=bool)
    for loop in data.loops:
        vi=loop.vertex_index;value=np.asarray(uv_layer.data[loop.index].uv[:],dtype=float)
        if seen[vi] and not np.allclose(uv[vi],value,rtol=0,atol=1e-7):
            raise ValueError('Tree UV seams/edits are not supported by this version.')
        uv[vi]=value;seen[vi]=True
    return reduce_tree(vertices,faces,materials,uv),uv_layer.name

def create_batch(collection,members,material,uv_name,index):
    vertices=[];faces=[];uv=[]
    for obj,part,matrix in members:
        world=world_vertices(part['vertices'],matrix)
        offset=len(vertices);vertices.extend(world.tolist());faces.extend((part['faces']+offset).tolist());uv.extend(part['uv'].tolist())
    if len(faces)*3>48000 or len(vertices)>48000:raise ValueError('Tree batch exceeded its mesh budget.')
    mesh=bpy.data.meshes.new('TREEFIX_LOW_DETAIL_MESH')
    mesh.from_pydata(vertices,[],faces);mesh.update()
    mesh.materials.append(material)
    layer=mesh.uv_layers.new(name=uv_name)
    loops=np.empty(len(mesh.loops),dtype=np.int32);mesh.loops.foreach_get('vertex_index',loops)
    layer.data.foreach_set('uv',np.asarray(uv,dtype=np.float32)[loops].ravel())
    mesh.polygons.foreach_set('use_smooth',np.ones(len(mesh.polygons),dtype=bool))
    obj=bpy.data.objects.new(f'TREEFIX_LOW_DETAIL_{index:04d}',mesh)
    collection.objects.link(obj)
    obj['tbtf02_batch']=True
    # World positions are baked into new meshes; the object keeps identity TRS.
    return obj

def scan(scene):
    root,trees=source_trees(scene)
    return {'source_collection':root.name,'trees':len(trees),'estimated_tree_triangles_before':len(trees)*848,
            'target_tree_triangles_after':len(trees)*128}

def optimize(context,progress=lambda message:None):
    scene=context.scene
    if scene.get(STATE):raise ValueError('A Tree Fix session already exists. Use Restore Original Trees before running again.')
    if context.mode!='OBJECT':raise ValueError('Switch to Object Mode first.')
    root,trees=source_trees(scene)
    progress(f'Validating {len(trees):,} trees in the current scene.')
    cache={};groups=defaultdict(list);material_by_key={}
    for obj in trees:
        key=obj.data.as_pointer()
        if key not in cache:cache[key]=template(obj.data)
        parts,uv_name=cache[key];matrix=np.array(obj.matrix_world,dtype=float)
        cell=(math.floor(matrix[0,3]/200),math.floor(matrix[1,3]/200))
        for slot,part in parts.items():
            mat=obj.material_slots[slot].material;group=(mat.as_pointer(),uv_name,*cell)
            material_by_key[group]=mat;groups[group].append((obj,part,matrix))
    # All topology validation finishes BEFORE creating anything or unlinking trees.
    token=uuid4().hex[:8]
    backup=bpy.data.collections.new('TREEFIX_ORIGINALS_'+token);backup.use_fake_user=True
    batches=bpy.data.collections.new('TREEFIX_OPTIMIZED_'+token);batches.use_fake_user=True
    records={obj.name:{'collections':[c.name for c in obj.users_collection],'selected':obj.select_get()} for obj in trees}
    backup[LINKS]=json.dumps(records)
    state={'archive':backup.name,'batches':batches.name,'root':root.name,'status':'building',
           'active_before':context.view_layer.objects.active.name if context.view_layer.objects.active else ''}
    scene[STATE]=json.dumps(state)
    created=[]
    try:
        for key,members in groups.items():
            for part in chunks(members):
                created.append(create_batch(batches,part,material_by_key[key],key[1],len(created)))
        actual=0
        for obj in created:
            obj.data.calc_loop_triangles();n=len(obj.data.loop_triangles);actual+=n
            if n*3>48000 or len(obj.data.vertices)>48000:raise ValueError('Scene batch validation failed.')
        if actual!=len(trees)*128:raise ValueError('Scene triangle total did not match expected output.')
        progress('Installing optimized trees into the visible scene; originals are retained in a restorable archive.')
        for obj in trees:
            backup.objects.link(obj)
            for col in list(obj.users_collection):
                if col!=backup:col.objects.unlink(obj)
        root.children.link(batches)
        context.view_layer.update()
        visible=set(o.as_pointer() for o in root.all_objects)
        if any(o.as_pointer() in visible for o in trees):raise ValueError('An original tree remained in the export collection.')
        if not all(o.as_pointer() in visible for o in created):raise ValueError('An optimized batch is outside the export collection.')
        state.update(status='optimized',trees=len(trees),triangles_before=len(trees)*848,triangles_after=actual,batch_objects=len(created))
        scene[STATE]=json.dumps(state)
        report=bpy.data.texts.new('TREEFIX_SCENE_REPORT_'+token+'.json');report.write(json.dumps(state,indent=2))
        return state
    except Exception:
        # Restore collection membership; keep all newly created data archived.
        restore(context)
        raise

def restore(context):
    scene=context.scene
    if not scene.get(STATE):raise ValueError('No Tree Fix archive is recorded for this scene.')
    state=json.loads(scene[STATE]);backup=bpy.data.collections.get(state['archive']);batches=bpy.data.collections.get(state['batches'])
    if backup is None:raise ValueError('Original-tree archive is missing. No restoration changes were made.')
    records=json.loads(backup[LINKS])
    # Full preflight before relinking anything.
    for name,row in records.items():
        if bpy.data.objects.get(name) is None:raise ValueError('Original tree is missing: '+name)
        for colname in row['collections']:
            if bpy.data.collections.get(colname) is None:raise ValueError('Original collection is missing: '+colname)
    for name,row in records.items():
        obj=bpy.data.objects[name]
        for colname in row['collections']:
            col=bpy.data.collections[colname]
            if obj.name not in col.objects:col.objects.link(obj)
        if obj.name in backup.objects:backup.objects.unlink(obj)
    if batches:
        # Archive optimized batches too; no mesh/object/collection is deleted.
        def unlink_tree(parent):
            for child in list(parent.children):
                if child==batches:parent.children.unlink(child)
                else:unlink_tree(child)
        unlink_tree(scene.collection);batches.use_fake_user=True
    context.view_layer.update()
    for name,row in records.items():bpy.data.objects[name].select_set(row['selected'])
    active=bpy.data.objects.get(state.get('active_before',''))
    if active and active.name in scene.objects:context.view_layer.objects.active=active
    state.update(status='restored')
    # Keep history instead of deleting state/data. The empty marker enables a new run.
    scene['tbtf02_last_restore']=json.dumps(state)
    scene[STATE]=''
    return len(records)