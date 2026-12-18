bl_info = {
    'name':'TownBuilder STOP & GIVE WAY MAP (independent)',
    'author':'TownBuilder Tools','version':(0,1,4),'blender':(4,2,0),
    'location':'3D View > N > STOP Give Way','category':'Object',
    'description':'Mapped STOP/GIVE WAY mesh scenery; separate preview and guarded export approval',
}

import json
import math
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4
import bpy
from bpy.props import BoolProperty,FloatProperty,PointerProperty,StringProperty
from mathutils import Vector
from . import core
from .surfaces import sampler

OWNER=core.OWNER
_POOL=None
_BUSY=False


def contract(scene):
    if bpy.context.mode!='OBJECT': raise ValueError('Switch to Object Mode')
    base=bpy.data.collections.get(scene.get('tb2_collection',''))
    if base is None: raise ValueError('Open the generated TownBuilder map scene')
    if abs(scene.unit_settings.scale_length-1)>1e-8: raise ValueError('Keep original scene scale_length=1; no pre-scaling')
    for obj in base.all_objects:
        if obj.type=='MESH' and obj.name.startswith(('1ROAD','1GRASS','1DIRT','1CONCRETE')):
            if any(abs(obj.matrix_world[i][j]-(1 if i==j else 0))>1e-5 for i in range(4) for j in range(4)):
                raise ValueError('Base map surface transformed; geographic alignment no longer verified')
    return base


def owned_collection(scene,key):
    col=bpy.data.collections.get(scene.get(key,''))
    if col is not None:
        if col.get('sgw_owner')!=OWNER: raise ValueError('Refusing to touch a collection not owned by STOP/GIVE WAY')
        if col.children: raise ValueError('Unexpected nested collection in STOP/GIVE WAY output; refusing to archive it')
        if any(obj.get('sgw_owner')!=OWNER for obj in col.all_objects):
            raise ValueError('Foreign objects in STOP/GIVE WAY collection; move them out before continuing')
    return col


def archive(scene,key,base):
    col=owned_collection(scene,key)
    if col is None: return
    # Unlink only from THIS map's export hierarchy; retain all data/manual edits.
    parents=[c for c in bpy.data.collections if col.name in c.children]
    if any(c!=base and c!=scene.collection for c in parents):
        raise ValueError('Owned collection linked elsewhere; unlink that extra reference before replacing')
    if col.name in base.children: base.children.unlink(col)
    if col.name not in scene.collection.children: scene.collection.children.link(col)
    col.hide_render=True
    col.hide_viewport=True
    col['sgw_state']='ARCHIVED_NOT_EXPORTED'


def material(label,color):
    name='SGW_'+label
    mat=bpy.data.materials.get(name)
    if mat is not None and mat.get('sgw_owner')!=OWNER:
        mat=None
    if mat is None:
        mat=bpy.data.materials.new(name)
        mat['sgw_owner']=OWNER
        mat.diffuse_color=(*color,1)
        mat.use_nodes=True
        node=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        node.inputs['Base Color'].default_value=(*color,1)
        node.inputs['Roughness'].default_value=.8
    return mat


def mesh(col,parent,name,vertices,faces,mat):
    data=bpy.data.meshes.new('SGW_'+name)
    data.from_pydata(vertices,[],faces); data.update()
    data.materials.append(mat); data.uv_layers.new(name='UVMap')
    obj=bpy.data.objects.new('SGW_'+name,data); col.objects.link(obj)
    obj.parent=parent; obj['sgw_owner']=OWNER
    return obj


def polygon(col,parent,name,points,y,z,mat):
    # CCW in X/Z faces -Y, so reverse for the local +Y sign front.
    area=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(points,points[1:]+points[:1]))
    order=list(range(len(points)))
    if area>0: order.reverse()
    return mesh(col,parent,name,[(x,y,zz+z) for x,zz in points],[order],mat)


GLYPHS={
 'S':['01111','10000','10000','01110','00001','00001','11110'],
 'T':['11111','00100','00100','00100','00100','00100','00100'],
 'O':['01110','10001','10001','10001','10001','10001','01110'],
 'P':['11110','10001','10001','11110','10000','10000','10000'],
 'G':['01111','10000','10000','10111','10001','10001','01110'],
 'I':['11111','00100','00100','00100','00100','00100','11111'],
 'V':['10001','10001','10001','10001','10001','01010','00100'],
 'E':['11111','10000','10000','11110','10000','10000','11111'],
 'W':['10001','10001','10001','10101','10101','10101','01010'],
 'A':['01110','10001','10001','11111','10001','10001','10001'],
 'Y':['10001','10001','01010','00100','00100','00100','00100'],
}


def lettering(col,parent,text,width,z,mat):
    # Font-independent mesh lettering survives flat-colour prepared export.
    unit=width/(len(text)*6-1)
    vertices=[]; faces=[]
    for char_i,char in enumerate(text):
        for row,bits in enumerate(GLYPHS[char]):
            for column,bit in enumerate(bits):
                if bit!='1': continue
                x=-width/2+(char_i*6+column)*unit
                zz=z+(3.5-row)*unit
                i=len(vertices)
                vertices.extend([(x,.083,zz),(x+unit,.083,zz),
                                 (x+unit,.083,zz-unit),(x,.083,zz-unit)])
                faces.append((i,i+1,i+2,i+3))
    return mesh(col,parent,'LETTERS_'+text,vertices,faces,mat)


def geometry(col,parent,kind):
    if kind not in ('stop','give_way'): raise ValueError('Only STOP and GIVE WAY are supported')
    steel=material('STEEL',(.4,.43,.43)); white=material('WHITE',(.93,.93,.89))
    red=material('RED',(.65,.015,.012)); black=material('BLACK',(.012,.012,.012))
    verts=[(x,y,z) for z in (0,2.55) for y in (-.035,.035) for x in (-.035,.035)]
    mesh(col,parent,'POST',verts,[(0,2,3,1),(4,5,7,6),(0,1,5,4),
                                (2,6,7,3),(0,4,6,2),(1,3,7,5)],steel)
    if kind=='stop':
        points=[(.4*math.cos(math.pi/8+i*math.pi/4),.4*math.sin(math.pi/8+i*math.pi/4)) for i in range(8)]
    else: points=[(-.45,.26),(.45,.26),(0,-.52)]
    back=polygon(col,parent,'PLATE_BACK',points,.045,2.25,steel)
    # Give backing thickness via a prism, not a texture or evaluated modifier.
    vertices=[(x,y,z+2.25) for y in (.045,.075) for x,z in points]
    n=len(points); side_faces=[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    mesh(col,parent,'PLATE_EDGES',vertices,side_faces,steel)
    for poly in back.data.polygons: poly.flip()
    polygon(col,parent,'BORDER',points,.076,2.25,white if kind=='stop' else red)
    polygon(col,parent,'FACE',[(x*(.91 if kind=='stop' else .78),z*(.91 if kind=='stop' else .78)) for x,z in points],
            .079,2.25,red if kind=='stop' else white)
    if kind=='stop': lettering(col,parent,'STOP',.56,2.25,white)
    else:
        lettering(col,parent,'GIVE',.38,2.32,black)
        lettering(col,parent,'WAY',.29,2.16,black)


def report_text(scene,payload):
    text=bpy.data.texts.new('SGW_REPORT_'+uuid4().hex[:8]+'.json')
    text.write(json.dumps(payload,indent=2,ensure_ascii=False))
    scene['sgw_report_text']=text.name


def build_preview(scene,source,project,radius,options):
    base=contract(scene)
    owned_collection(scene,'sgw_preview'); owned_collection(scene,'sgw_active')
    result=core.plan(source,project,radius,options['inferred'])
    surface=sampler(base) if result['features'] else None
    fitted=[]
    for feature in result['features']:
        try:
            f=core.fit(feature,surface.road_distance,surface,surface.building_distance,
                       radius,options['clearance'],[(p['xy'],p['footprint_radius_m']) for p in fitted])
            fitted.append(f)
        except ValueError as exc:
            result['skipped'].append({'osm_node':feature['osm_node'],'reason':str(exc)})
    result['planned_before_mesh_fit']=len(result['features'])
    result['features']=fitted
    result['mode']='whole_map'
    result['counts']={k:sum(f['kind']==k for f in fitted) for k in ('stop','give_way')}
    result['no_preview_created']=not fitted
    report_text(scene,result)
    scene['sgw_status']=json.dumps({'mode':result['mode'],'counts':result['counts'],
                                   'mapped_counts':result['mapped_counts'],'skipped':len(result['skipped'])})
    if not fitted:
        scene['sgw_acquisition_status']=('Complete mapped query: no STOP/GIVE WAY evidence returned' if
            not result['skipped'] and not sum(result['mapped_counts'].values()) else
            'Download complete; no safe supported placements. See report; previous output unchanged')
        return result
    stage=bpy.data.collections.new('SGW_PREVIEW_'+uuid4().hex[:8])
    stage['sgw_owner']=OWNER; stage['sgw_state']='PREVIEW_NOT_EXPORTED'
    stage['sgw_mode']=result['mode']; stage['sgw_plan_json']=json.dumps(result)
    stage['sgw_project_json']=json.dumps(project,sort_keys=True); stage['sgw_radius']=radius
    scene.collection.children.link(stage)
    try:
        for f in fitted:
            root=bpy.data.objects.new('SGW_'+f['kind']+'_'+f['id'],None)
            stage.objects.link(root); root['sgw_owner']=OWNER; root['sgw_feature_json']=json.dumps(f)
            root.empty_display_size=.08; root.location=(*f['xy'],f['z'])
            root.rotation_euler.z=math.atan2(-f['normal'][0],f['normal'][1])
            geometry(stage,root,f['kind'])
        archive(scene,'sgw_preview',base)
        scene['sgw_preview']=stage.name
        scene.sgw_settings.reviewed=False
        scene['sgw_acquisition_status']='OSM download complete, NOT all real signs; inspect preview'
    except Exception:
        stage.hide_render=True; stage.hide_viewport=True; stage['sgw_state']='FAILED_NOT_EXPORTED'
        raise
    return result


class SGWSettings(bpy.types.PropertyGroup):
    offline: BoolProperty(name='Offline: exact portable caches only',default=False)
    refresh: BoolProperty(name='Refresh from servers (retain old caches)',default=False)
    cache_root: StringProperty(name='Moved cache root (optional)',subtype='DIR_PATH')
    inferred: BoolProperty(name='Allow labelled inferred direction',default=True)
    clearance: FloatProperty(name='Extra road clearance (m)',default=.75,min=.35,max=2)
    reviewed: BoolProperty(name='I checked positions, facing and ground contact',default=False)
    advanced: BoolProperty(name='Acquisition / placement options',default=False)


class SGWPreview(bpy.types.Operator):
    bl_idname='stop_give_way.preview'
    bl_label='BUILD WHOLE MAP — STOP / GIVE WAY'
    bl_description='All mapped supported controls across the entire saved map; no intersection selection or small-case gate'

    def invoke(self,context,event):
        global _BUSY,_POOL
        if _BUSY:
            self.report({'WARNING'},'An acquisition is already running'); return {'CANCELLED'}
        try:
            self._sgw_scene=context.scene; base=contract(self._sgw_scene); s=self._sgw_scene.sgw_settings
            self._sgw_project,self._sgw_radius,root=core.recover_scene(self._sgw_scene,bpy.data.filepath,bpy.path.abspath,s.cache_root)
            self._sgw_build_settings={'inferred':s.inferred,'clearance':s.clearance}
            self._sgw_identity=(base.name,json.dumps(self._sgw_project,sort_keys=True),self._sgw_radius)
            if _POOL is None: _POOL=ThreadPoolExecutor(max_workers=1,thread_name_prefix='SGW_download')
            self._sgw_cancel_event=Event()
            self._sgw_future=_POOL.submit(core.acquire,root,self._sgw_project,self._sgw_radius,s.offline,s.refresh,
                                      cancelled=self._sgw_cancel_event.is_set)
            self._sgw_scene['sgw_acquisition_status']='Downloading independent controls/context; ESC cancels preview'
            self._sgw_timer=context.window_manager.event_timer_add(.4,window=context.window)
            context.window_manager.modal_handler_add(self); _BUSY=True
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}

    def modal(self,context,event):
        global _BUSY
        if event.type=='ESC':
            self._sgw_cancel_event.set()
            self._sgw_future.cancel()
            # Running HTTP cannot be killed safely. No callback touches Blender.
            context.window_manager.event_timer_remove(self._sgw_timer); _BUSY=False
            self._sgw_scene['sgw_acquisition_status']='Preview cancelled; an in-flight response may finish caching only'
            return {'CANCELLED'}
        if event.type!='TIMER' or not self._sgw_future.done(): return {'PASS_THROUGH'}
        context.window_manager.event_timer_remove(self._sgw_timer); _BUSY=False
        try:
            source=self._sgw_future.result()
            if context.scene!=self._sgw_scene: raise ValueError('Scene changed during download; cached only, build again in original scene')
            base=contract(self._sgw_scene)
            project=json.loads(self._sgw_scene.get('tb048_project','null'))
            identity=(base.name,json.dumps(project,sort_keys=True),float(self._sgw_scene.get('tb045_expected_width_m',0))/2)
            if identity!=self._sgw_identity: raise ValueError('Map changed during download; refusing preview on mismatched map')
            result=build_preview(self._sgw_scene,source,self._sgw_project,self._sgw_radius,self._sgw_build_settings)
            if result.get('no_preview_created'):
                self.report({'WARNING'},'Complete inventory, but no preview created. See report; previous output retained.')
                return {'FINISHED'}
            self.report({'INFO'},f"Preview: {result['counts']['stop']} STOP, {result['counts']['give_way']} GIVE WAY. Review before approval.")
            return {'FINISHED'}
        except Exception as exc:
            payload={'error':str(exc),'audit':getattr(exc,'audit',None),'controls_absent':False}
            report_text(self._sgw_scene,payload)
            self._sgw_scene['sgw_acquisition_status']='UNAVAILABLE / not built — not evidence of absent controls; see report'
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}


class SGWCommit(bpy.types.Operator):
    bl_idname='stop_give_way.commit'
    bl_label='Approve Preview for Existing AC Export'
    bl_options={'REGISTER','UNDO'}

    def execute(self,context):
        scene=context.scene
        try:
            base=contract(scene); col=owned_collection(scene,'sgw_preview')
            if col is None or col.get('sgw_state')!='PREVIEW_NOT_EXPORTED': raise ValueError('Build a new preview first')
            if col.hide_render or col.hide_viewport: raise ValueError('Preview collection is hidden; unhide and review it first')
            if not scene.sgw_settings.reviewed: raise ValueError('Review preview and tick the checkbox first')
            if col.get('sgw_project_json')!=json.dumps(json.loads(scene.get('tb048_project','null')),sort_keys=True):
                raise ValueError('Preview origin does not match current map')
            radius=float(scene.get('tb045_expected_width_m',0))/2
            if radius!=col.get('sgw_radius'): raise ValueError('Map size changed; rebuild preview')
            old=owned_collection(scene,'sgw_active')
            if old==col: raise ValueError('Preview is already active')
            # Preflight archives and foreign links BEFORE any export hierarchy change.
            if old and any(old.name in p.children and p!=base for p in bpy.data.collections):
                raise ValueError('Active set has extra collection links; unlink them first')
            if any(col.name in p.children for p in bpy.data.collections):
                raise ValueError('Preview has extra collection links; it must remain separate until approval')
            context.view_layer.update(); surface=sampler(base); mesh_count=0
            for obj in col.all_objects:
                if obj.type not in ('MESH','EMPTY'): raise ValueError('Only MESH/EMPTY owned output may be approved')
                if obj.type!='MESH': continue
                mesh_count+=1
                if obj.modifiers or obj.constraints: raise ValueError('Apply sign modifiers/constraints and review first')
                if obj.hide_get() or obj.hide_render or obj.hide_viewport: raise ValueError('Hidden sign mesh: unhide before approval')
                points=[obj.matrix_world @ Vector(v) for v in obj.bound_box]
                cx=sum(v.x for v in points)/8; cy=sum(v.y for v in points)/8
                extent=max(math.hypot(v.x-cx,v.y-cy) for v in points)
                if any(max(abs(v.x),abs(v.y))>=radius-1 for v in points): raise ValueError('Sign geometry outside map bounds')
                if surface.road_distance(cx,cy)<extent+.35: raise ValueError('Edited sign overlaps road; move onto safe verge')
                if surface.building_distance(cx,cy)<extent+.4: raise ValueError('Edited sign overlaps house; move onto safe verge')
            for obj in col.all_objects:
                if obj.get('sgw_feature_json'):
                    p=obj.matrix_world.translation
                    if obj.constraints or any(abs(v-1)>1e-5 for v in obj.matrix_world.to_scale()):
                        raise ValueError('Keep assembly scale 1 and apply/review constraints')
                    if abs(obj.matrix_world.to_euler().x)>.01 or abs(obj.matrix_world.to_euler().y)>.01:
                        raise ValueError('Keep posts upright')
                    if abs(p.z-surface(p.x,p.y))>.2: raise ValueError('Post ground contact changed; correct height before approval')
            if not mesh_count: raise ValueError('No visible mesh output')
            old_flags=(old.hide_render,old.hide_viewport,old.get('sgw_state')) if old else None
            try:
                base.children.link(col)
                archive(scene,'sgw_active',base)
                if col.name in scene.collection.children: scene.collection.children.unlink(col)
            except Exception:
                # Roll back export membership/visibility if collection linking fails.
                if col.name in base.children: base.children.unlink(col)
                if col.name not in scene.collection.children: scene.collection.children.link(col)
                if old is not None:
                    if old.name not in base.children: base.children.link(old)
                    if old.name in scene.collection.children: scene.collection.children.unlink(old)
                    old.hide_render,old.hide_viewport=old_flags[:2]
                    old['sgw_state']=old_flags[2]
                raise
            col['sgw_state']='APPROVED_FOR_ORIGINAL_PREPARED_EXPORT'
            scene['sgw_active']=col.name; scene['sgw_preview']=''
            scene.sgw_settings.reviewed=False
            self.report({'INFO'},'Approved. Use original TownBuilder Prepare AC Source Package, then existing KN5/metres workflow.')
            return {'FINISHED'}
        except Exception as exc:
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}


class SGWPanel(bpy.types.Panel):
    bl_idname='SGW_PT_tool'; bl_label='STOP & GIVE WAY MAP 0.1.4'
    bl_space_type='VIEW_3D'; bl_region_type='UI'; bl_category='STOP Give Way'
    def draw(self,context):
        layout=self.layout; scene=context.scene; s=scene.sgw_settings
        layout.label(text='Independent tool — existing tools unchanged')
        layout.label(text='WHOLE MAP — no one-intersection mode')
        layout.label(text='Auto-downloads for THIS saved map origin/size')
        layout.label(text='Street Sign Tool is separate: use its Streetside tab')
        row=layout.row(); row.enabled=not _BUSY; row.operator('stop_give_way.preview')
        status=scene.get('sgw_acquisition_status','Not acquired yet')
        for start in range(0,len(status),48): layout.label(text=status[start:start+48])
        if scene.get('sgw_status'):
            data=json.loads(scene['sgw_status']); c=data['counts']
            layout.label(text=f"Last plan: STOP {c['stop']} / GIVE WAY {c['give_way']} / skipped {data['skipped']}")
        layout.prop(s,'advanced',toggle=True)
        if s.advanced:
            for key in ('offline','refresh','cache_root','inferred','clearance'): layout.prop(s,key)
            layout.label(text='Move/rotate individual SGW assemblies to edit')
        layout.prop(s,'reviewed')
        row=layout.row(); row.enabled=not _BUSY; row.operator('stop_give_way.commit')
        layout.label(text='Report: '+scene.get('sgw_report_text','none'))
        layout.label(text='Archives retain edits; never deleted')


CLASSES=(SGWSettings,SGWPreview,SGWCommit,SGWPanel)


def register():
    for cls in CLASSES: bpy.utils.register_class(cls)
    bpy.types.Scene.sgw_settings=PointerProperty(type=SGWSettings)


def unregister():
    global _POOL
    if _BUSY: raise RuntimeError('Cancel acquisition or wait before disabling add-on')
    if _POOL is not None: _POOL.shutdown(wait=False,cancel_futures=True); _POOL=None
    del bpy.types.Scene.sgw_settings
    for cls in reversed(CLASSES): bpy.utils.unregister_class(cls)