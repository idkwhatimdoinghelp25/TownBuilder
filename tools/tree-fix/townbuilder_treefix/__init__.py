bl_info={
    'name':'TownBuilder Tree Fix 0.2 — CURRENT SCENE TEST',
    'author':'TownBuilder / ARIA',
    'version':(0,2,0),
    'blender':(4,2,0),
    'location':'3D Viewport > N > Tree Fix',
    'description':'Visibly simplify and batch the trees in the current town scene, with Restore',
    'category':'Object',
}

import bpy,json
from . import scene_ops

def notice(context,message):
    context.scene['tbtf02_message']=message
    print('[Tree Fix Scene]',message,flush=True)

class TBTF02_OT_scan(bpy.types.Operator):
    bl_idname='tbtf02.scan';bl_label='Scan Current Scene'
    def execute(self,context):
        try:
            result=scene_ops.scan(context.scene)
            notice(context,f"{result['trees']:,} trees: target {result['target_tree_triangles_after']:,} triangles.")
            self.report({'INFO'},context.scene['tbtf02_message']);return {'FINISHED'}
        except Exception as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}

class TBTF02_OT_optimize(bpy.types.Operator):
    bl_idname='tbtf02.optimize';bl_label='Optimize Trees IN THIS SCENE'
    bl_description='Visible tree changes; originals moved to a restorable archive, not deleted. Normal AC preparation afterward'
    bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context):return context.mode=='OBJECT' and not context.scene.get(scene_ops.STATE)
    def draw(self,context):
        col=self.layout.column()
        col.label(text='Changes trees in the CURRENT scene.')
        col.label(text='Simpler shapes; placements kept.')
        col.label(text='Originals archived for Restore, not deleted.')
        col.label(text='Save a separate .blend copy first.')
        col.label(text='May take several minutes; please wait.')
    def invoke(self,context,event):return context.window_manager.invoke_props_dialog(self,width=390)
    def execute(self,context):
        context.window_manager.progress_begin(0,1)
        try:
            result=scene_ops.optimize(context,lambda m:notice(context,m))
            message=f"DONE: {result['trees']:,} trees -> {result['batch_objects']:,} batches; {result['triangles_after']:,} triangles."
            notice(context,message);self.report({'INFO'},message)
            return {'FINISHED'}
        except Exception as exc:
            import traceback;traceback.print_exc()
            notice(context,'FAILED: '+(str(exc) or 'Unexpected tree layout.'))
            self.report({'ERROR'},context.scene['tbtf02_message']);return {'CANCELLED'}
        finally:context.window_manager.progress_end()

class TBTF02_OT_restore(bpy.types.Operator):
    bl_idname='tbtf02.restore';bl_label='Restore Original Trees'
    bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,context):return context.mode=='OBJECT' and bool(context.scene.get(scene_ops.STATE))
    def execute(self,context):
        try:
            n=scene_ops.restore(context)
            notice(context,f'Restored {n:,} original trees. Optimized batches archived, not deleted.')
            self.report({'INFO'},context.scene['tbtf02_message']);return {'FINISHED'}
        except Exception as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}

class TBTF02_OT_summary(bpy.types.Operator):
    bl_idname='tbtf02.summary';bl_label='Copy Scene Fix Summary'
    def execute(self,context):
        context.window_manager.clipboard='\n'.join([context.scene.get('tbtf02_message','Not run.'),context.scene.get(scene_ops.STATE,'')])
        self.report({'INFO'},'Scene Tree Fix summary copied.');return {'FINISHED'}

class TBTF02_PT_panel(bpy.types.Panel):
    bl_label='Tree Fix 0.2 — CURRENT SCENE'
    bl_idname='TBTF02_PT_panel'
    bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Tree Fix'
    def draw(self,context):
        col=self.layout.column()
        col.label(text='Works on the map you are looking at.')
        col.label(text='NO FBX picker. NO separate export step.')
        col.operator('tbtf02.scan',icon='VIEWZOOM')
        col.operator('tbtf02.optimize',icon='MOD_DECIM')
        col.operator('tbtf02.restore',icon='LOOP_BACK')
        box=col.box()
        text=context.scene.get('tbtf02_message','Save As a separate .blend before trying.')
        for start in range(0,len(text),48):box.label(text=text[start:start+48])
        col.operator('tbtf02.summary',icon='COPYDOWN')
        col.separator()
        col.label(text='After DONE: save your .blend.')
        col.label(text='Then Prepare AC Source Package normally.')
        col.label(text='Open its ordinary source/town.fbx in ksEditor.')

_classes=(TBTF02_OT_scan,TBTF02_OT_optimize,TBTF02_OT_restore,TBTF02_OT_summary,TBTF02_PT_panel)

def register():
    for cls in _classes:bpy.utils.register_class(cls)

def unregister():
    for cls in reversed(_classes):bpy.utils.unregister_class(cls)

if __name__=='__main__':register()