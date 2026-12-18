bl_info = {
    'name': 'TownBuilder Quick Resize 0.1.1 TEST',
    'author': 'TownBuilder Tools',
    'version': (0, 1, 1),
    'blender': (3, 6, 0),
    'location': 'View3D > N > Quick Resize',
    'description': 'Resize matching street-sign and traffic-light assemblies',
    'category': 'Object',
}

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty,
                       FloatProperty, FloatVectorProperty, PointerProperty, StringProperty)
from .core import family, feature_root, scaled


def top_roots(objects):
    objects = list(objects)
    ids = {o.as_pointer() for o in objects}
    result = []
    for obj in objects:
        parent = obj.parent
        while parent is not None and parent.as_pointer() not in ids:
            parent = parent.parent
        if parent is None:
            result.append(obj)
    return result


def descendants(roots):
    result = {}
    stack = list(roots)
    while stack:
        obj = stack.pop()
        if obj.as_pointer() in result:
            continue
        result[obj.as_pointer()] = obj
        stack.extend(obj.children)
    return list(result.values())


def editable(context, objects):
    for obj in objects:
        if obj.get('tbtf02_batch') or obj.name.startswith('TREEFIX_LOW_DETAIL'):
            raise ValueError('Joined Tree Fix batches cannot be resized individually.')
        if obj.library or obj.override_library or any(s != context.scene for s in obj.users_scene):
            raise ValueError('Linked, overridden or multi-scene object: ' + obj.name)
        if obj.animation_data or obj.constraints or any(obj.lock_scale):
            raise ValueError('Animated, constrained or scale-locked object: ' + obj.name)
        parent = obj.parent
        while parent:
            if parent.animation_data or parent.constraints:
                raise ValueError('Animated/constrained parent: ' + parent.name)
            parent = parent.parent


def candidates(context, settings):
    collection = settings.collection
    if collection is None:
        raise ValueError('Pick a collection, or click Use Selected Item first.')
    if collection not in list(context.scene.collection.children_recursive) + [context.scene.collection]:
        raise ValueError('The collection must belong to the current scene.')
    objects = [o for o in collection.all_objects
               if context.view_layer.objects.get(o.name) == o and o.visible_get()
               and o.name != 'SS_PREVIEW_ADJUSTMENTS']
    if settings.mode == 'MATCH':
        if settings.seed is None:
            raise ValueError('Select a representative item and click Use Selected Item.')
        key = family(feature_root(settings.seed))
        if key == 'BLOCKED_BATCH':
            raise ValueError('Tree Fix batches are joined meshes; use original trees instead.')
        objects = [o for o in objects if feature_root(o) == o and family(o) == key]
    roots = top_roots(objects)
    if not roots:
        raise ValueError('No visible matching items in this collection/view layer.')
    editable(context, descendants(roots))
    return roots


class TBQRItem(bpy.types.PropertyGroup):
    obj: PointerProperty(type=bpy.types.Object)
    base: FloatVectorProperty(size=3, default=(1, 1, 1))
    expected: FloatVectorProperty(size=3, default=(1, 1, 1))


class TBQRSettings(bpy.types.PropertyGroup):
    seed: PointerProperty(name='Example item', type=bpy.types.Object)
    collection: PointerProperty(name='Within collection', type=bpy.types.Collection)
    mode: EnumProperty(name='Affect', items=[
        ('MATCH', 'Same kind as example', 'Match assembly metadata or numbered name family'),
        ('ALL', 'Whole chosen collection', 'Resize every visible root in this collection')], default='MATCH')
    uniform: FloatProperty(name='Overall size', default=1, min=.01, max=100, precision=3)
    x: FloatProperty(name='Local X / width', default=1, min=.01, max=100, precision=3)
    y: FloatProperty(name='Local Y / depth', default=1, min=.01, max=100, precision=3)
    z: FloatProperty(name='Local Z / height', default=1, min=.01, max=100, precision=3)
    items: CollectionProperty(type=TBQRItem)
    session: BoolProperty(default=False)
    message: StringProperty(default='Select an item in the Outliner or viewport.')
    label: StringProperty()


def reset_factors(settings):
    settings.uniform = settings.x = settings.y = settings.z = 1


def checked_session(context, settings):
    if not settings.session or not settings.items:
        raise ValueError('Capture matching items first.')
    objects = []
    for row in settings.items:
        obj = row.obj
        if obj is None or context.scene.objects.get(obj.name) != obj:
            raise ValueError('A captured item is missing. Undo that scene edit first.')
        if any(abs(a-b) > 1e-5 * max(1, abs(b)) for a, b in zip(obj.scale, row.expected)):
            raise ValueError('Item scaled outside this panel. Undo that change: ' + obj.name)
        objects.append(obj)
    editable(context, descendants(objects))
    if len(top_roots(objects)) != len(objects):
        raise ValueError('Captured hierarchy changed. Undo reparenting before continuing.')
    return objects


class TBQR_OT_Action(bpy.types.Operator):
    bl_idname = 'tbqr.action'
    bl_label = 'Quick Resize'
    bl_options = {'REGISTER', 'UNDO'}
    action: StringProperty()

    @classmethod
    def poll(cls, context):
        return context.scene is not None and context.mode == 'OBJECT'

    def execute(self, context):
        s = context.scene.tbqr
        try:
            if self.action == 'SEED':
                if s.session:
                    raise ValueError('Keep or Restore the current session first.')
                obj = context.view_layer.objects.active
                if obj is None:
                    raise ValueError('Select a sign/light object in the Outliner or viewport.')
                root = feature_root(obj)
                if family(root) == 'BLOCKED_BATCH':
                    raise ValueError('This is a joined tree batch, not an individual tree.')
                if not root.users_collection:
                    raise ValueError('Selected item has no collection.')
                s.seed = root
                s.collection = root.users_collection[0]
                s.mode = 'MATCH'
                s.message = 'Example: ' + root.name + ' | ' + family(root)
            elif self.action == 'CAPTURE':
                if s.session:
                    raise ValueError('Keep or Restore the current session first.')
                roots = candidates(context, s)
                s.items.clear()
                for obj in roots:
                    row = s.items.add()
                    row.obj = obj
                    row.base = row.expected = tuple(obj.scale)
                s.session = True
                s.label = '{} assemblies in {}'.format(len(roots), s.collection.name)
                reset_factors(s)
                s.message = 'Captured ' + s.label + '. No sizes changed yet.'
            elif self.action in {'PREVIEW', 'RESTORE'}:
                checked_session(context, s)
                old = [(r, tuple(r.obj.scale), tuple(r.expected)) for r in s.items]
                try:
                    for row in s.items:
                        value = (tuple(row.base) if self.action == 'RESTORE' else
                                 scaled(row.base, s.uniform, s.x, s.y, s.z))
                        row.obj.scale = value
                        row.expected = value
                    context.view_layer.update()
                except Exception:
                    for row, value, expected in old:
                        row.obj.scale = value
                        row.expected = expected
                    context.view_layer.update()
                    raise
                for name in ('ss_settings', 'sgw_settings', 'tl_settings'):
                    settings = getattr(context.scene, name, None)
                    if settings is not None and hasattr(settings, 'reviewed'):
                        settings.reviewed = False
                if self.action == 'RESTORE':
                    s.items.clear()
                    s.session = False
                    reset_factors(s)
                    s.message = 'Original sizes restored. Review flags remain unchecked.'
                else:
                    s.message = 'Preview applied to ' + s.label + '. Keep or Restore below.'
            elif self.action == 'KEEP':
                checked_session(context, s)
                s.items.clear()
                s.session = False
                reset_factors(s)
                s.message = 'Current sizes kept. Save your .blend when ready.'
            else:
                raise ValueError('Unknown action')
            self.report({'INFO'}, s.message)
            return {'FINISHED'}
        except Exception as exc:
            s.message = str(exc)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}


class TBQR_PT_Panel(bpy.types.Panel):
    bl_label = 'TownBuilder Quick Resize 0.1.1 TEST'
    bl_idname = 'TBQR_PT_panel'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Quick Resize'

    def draw(self, context):
        layout = self.layout
        s = context.scene.tbqr
        layout.label(text='Save As a separate .blend before testing.', icon='INFO')
        box = layout.box()
        box.enabled = not s.session
        box.operator('tbqr.action', text='1. Use Selected Item', icon='EYEDROPPER').action = 'SEED'
        box.prop(s, 'seed')
        box.prop(s, 'collection')
        box.prop(s, 'mode')
        if s.mode == 'ALL':
            box.label(text='ALL visible roots, not just signs!', icon='ERROR')
        box.operator('tbqr.action', text='2. Capture Matching Items').action = 'CAPTURE'
        col = layout.column()
        col.enabled = s.session
        if s.session:
            col.label(text=s.label)
        col.prop(s, 'uniform')
        col.prop(s, 'x')
        col.prop(s, 'y')
        col.prop(s, 'z')
        col.label(text='1.0 = original; 1.5 = 50% larger')
        col.operator('tbqr.action', text='3. Preview Sizes', icon='VIEWZOOM').action = 'PREVIEW'
        row = col.row(align=True)
        row.operator('tbqr.action', text='Restore Original').action = 'RESTORE'
        row.operator('tbqr.action', text='Keep Current').action = 'KEEP'
        layout.label(text='Local axes rotate with each sign/light.')
        layout.label(text='Click Preview after changing values.')
        import textwrap
        for line in textwrap.wrap(s.message, width=44):
            layout.label(text=line)


CLASSES = (TBQRItem, TBQRSettings, TBQR_OT_Action, TBQR_PT_Panel)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.tbqr = PointerProperty(type=TBQRSettings)


def unregister():
    if any(getattr(scene, 'tbqr', None) and scene.tbqr.session for scene in bpy.data.scenes):
        raise RuntimeError('Keep or Restore Quick Resize sessions before disabling the add-on.')
    del bpy.types.Scene.tbqr
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == '__main__':
    register()