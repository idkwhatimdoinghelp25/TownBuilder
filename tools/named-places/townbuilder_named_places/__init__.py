"""Independent named-building gap filler test build; no original replacements."""

bl_info = {
    'name': 'TownBuilder Named Buildings — Gap Filler',
    'author': 'TownBuilder Tools',
    'version': (0, 2, 0),
    'blender': (4, 2, 0),
    'location': '3D View > N > Named Places',
    'description': 'Whole-map named-building infill preview, inferred shop strips and explicit export approval. Never replaces original buildings. TEST BUILD.',
    'category': 'Object',
}


def register():
    from . import blender_ui
    blender_ui.register()


def unregister():
    from . import blender_ui
    blender_ui.unregister()