"""Independent, non-exported TownBuilder Missing Buildings development add-on."""

bl_info = {
    'name': 'TownBuilder Missing Buildings — Additive Preview',
    'author': 'TownBuilder Tools',
    'version': (0, 3, 0),
    'blender': (4, 2, 0),
    'location': '3D View > N > Missing Buildings',
    'description': 'Coordinate-driven missing-footprint audit and additive placeholder preview. No export changes.',
    'category': 'Object',
}


def register():
    from . import blender_ui
    blender_ui.register()


def unregister():
    from . import blender_ui
    blender_ui.unregister()