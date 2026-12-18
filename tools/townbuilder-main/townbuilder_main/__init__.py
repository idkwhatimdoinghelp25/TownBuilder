"""Install-from-disk adapter. 0.5.6 generation/export functions preserved; restricted-context startup hotfix."""
bl_info = {
    'name': 'TownBuilder Main 1.5.1 (frozen 0.5.6 engine)',
    'author': 'TownBuilder Tools', 'version': (1, 5, 1), 'blender': (4, 2, 0),
    'location': '3D View > N > TownBuilder', 'category': 'Object',
    'description': 'Installable wrapper for the preserved TownBuilder generator and AC exporter',
}

import importlib.util
from pathlib import Path
import sys
import bpy
from bpy.app.handlers import persistent

_runtime = None

_pc_load_attempts = 0


def _load_pc_settings_when_ready():
    """Optional path restore must run AFTER Blender's restricted registration."""
    global _pc_load_attempts
    if _runtime is None:
        return None
    scene = getattr(bpy.context, 'scene', None)
    if scene is None:
        _pc_load_attempts += 1
        if _pc_load_attempts < 20:
            return .25
        print('TownBuilder: PC settings deferred too long; use This PC Setup > Load PC Settings.')
        return None
    if not scene.get('tb2_output'):
        try:
            _runtime.tb048_load_pc(scene)
        except Exception as exc:
            print('TownBuilder: saved PC paths not loaded; use This PC Setup: ' + str(exc))
    return None


_CLASS_ORDER = (
    'TB048_Settings', 'TB048_OT_build', 'TB048_PT_panel',
    'TB04_Settings', 'TB04_OT_package', 'TB04_OT_editor', 'TB04_OT_folder',
    'TB04_OT_zip', 'TB04_PT_export', 'TB048_OT_pc_settings', 'TB048_PT_setup',
)
_CALLBACKS = {
    'townbuilder_build_v048': 'build',
    'townbuilder_ac_package': 'prepare_ac_package',
    'townbuilder_ac_zip': 'zip_ac_package',
    'tb048_save_pc': 'tb048_save_pc',
    'tb048_load_pc': 'tb048_load_pc',
}


@persistent
def _restore_driver_namespace(_unused=None):
    # Blender can clear driver_namespace when a .blend is opened. Rebind the
    # ORIGINAL functions, without rerunning registration, generation or export.
    if _runtime is not None:
        for key, attribute in _CALLBACKS.items():
            bpy.app.driver_namespace[key] = getattr(_runtime, attribute)


def _cleanup_runtime():
    global _runtime
    if _runtime is None:
        return
    if bpy.app.timers.is_registered(_load_pc_settings_when_ready):
        bpy.app.timers.unregister(_load_pc_settings_when_ready)
    if _restore_driver_namespace in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_restore_driver_namespace)
    for key, attribute in _CALLBACKS.items():
        if bpy.app.driver_namespace.get(key) is getattr(_runtime, attribute, None):
            bpy.app.driver_namespace.pop(key, None)
    # Remove this adapter's runtime registrations only. No object, collection,
    # scene, .blend, downloaded source or generated/export file is removed.
    for name in ('tb04', 'tb048'):
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)
    for name in reversed(_CLASS_ORDER):
        cls = getattr(_runtime, name, None)
        if cls is not None and getattr(cls, 'is_registered', False):
            bpy.utils.unregister_class(cls)
    sys.modules.pop(_runtime.__name__, None)
    _runtime = None


def register():
    global _runtime, _pc_load_attempts
    if _runtime is not None:
        _restore_driver_namespace()
        return
    # Don't let the script's historic panel replacement touch an already
    # running script/add-on copy. A fresh Blender session resolves that case.
    scene_conflict = any(hasattr(bpy.types.Scene, name) for name in ('tb048', 'tb04'))
    panel_conflict = any(getattr(panel, 'is_registered', False) and
                         getattr(panel, 'bl_category', '') == 'TownBuilder' and
                         panel.__name__.startswith('TB')
                         for panel in bpy.types.Panel.__subclasses__())
    if scene_conflict or panel_conflict:
        raise RuntimeError('Another TownBuilder copy is already running. Save your .blend, restart Blender, and enable only TownBuilder Main 1.5.1; do not run the old script as well.')
    path = Path(__file__).with_name('townbuilder_standalone.py')
    spec = importlib.util.spec_from_file_location(__name__ + '._engine_056', path)
    module = importlib.util.module_from_spec(spec)
    _runtime = module
    sys.modules[module.__name__] = module
    try:
        # The original script self-registers. It is not imported at add-on
        # discovery time and is not called a second time by this adapter.
        spec.loader.exec_module(module)
        _restore_driver_namespace()
        bpy.app.handlers.load_post.append(_restore_driver_namespace)
        _pc_load_attempts = 0
        bpy.app.timers.register(_load_pc_settings_when_ready, first_interval=.1)
    except Exception:
        _cleanup_runtime()
        raise


def unregister():
    _cleanup_runtime()