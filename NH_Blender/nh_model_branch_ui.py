"""Compact, read-only model branch indicator for the NH sidebar."""

from pathlib import Path
import bpy

from .nh_model_branch import context_paths, resolve_paths


# Draw only queues snapshots of plain strings. The timer never holds RNA objects.
_pending = set()
_cache = {}


def _refresh():
    keys = _pending.copy()
    _pending.clear()
    if not keys:
        _cache.clear()
        return None
    fresh = {key: resolve_paths(key) for key in keys}
    _cache.clear()
    _cache.update(fresh)
    for window in bpy.context.window_manager.windows:
        if not window.screen:
            continue
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                for region in area.regions:
                    if region.type == "UI":
                        region.tag_redraw()
    return 2.0


def stop():
    if bpy.app.timers.is_registered(_refresh):
        bpy.app.timers.unregister(_refresh)
    _pending.clear()
    _cache.clear()


class CRAY_PT_ModelBranch(bpy.types.Panel):
    bl_idname = "VIEW3D_PT_cray_model_branch"
    bl_label = "Model Git branch"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "NH Plugin"
    bl_order = 0
    bl_options = {"HIDE_HEADER"}

    def draw(self, context):
        key = context_paths(context)
        _pending.add(key)
        if not bpy.app.timers.is_registered(_refresh):
            bpy.app.timers.register(_refresh, first_interval=0.05)
        row = self.layout.row(align=True)
        status = _cache.get(key)
        if not status:
            row.label(text="Git …", icon="TIME")
            return
        warning = status["is_main"] or status["state"] != "branch"
        row.alert = warning
        branch = status["branch"] or {
            "detached": "detached HEAD",
            "ambiguous": "Multiple repositories",
            "unknown": "No repository",
        }[status["state"]]
        label = "main · Switch branch" if status["is_main"] else branch
        row.label(text=f"Git · {label}", icon="ERROR" if warning else "NETWORK_DRIVE", translate=False)
        source = status["source"]
        suffix = Path(status["root"]).name if source in {"P3D", "Blend"} else source
        if suffix:
            row.label(text=suffix, translate=False)
