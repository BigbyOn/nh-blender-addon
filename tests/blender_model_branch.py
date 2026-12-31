"""Run in a disposable Blender profile with --factory-startup --background."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("NH_TEST_PACKAGE_ROOT", str(ROOT)))
import NH_Blender as addon
from NH_Blender import nh_model_branch as model, nh_model_branch_ui as ui


class TestRow:
    alert = False

    def row(self, align):
        self.labels = []
        return self

    def label(self, *, text, **kwargs):
        self.labels.append(text)


def run():
    ctx = bpy.context
    row = TestRow()
    panel = SimpleNamespace(layout=row)
    assert hasattr(bpy.types, ui.CRAY_PT_ModelBranch.bl_idname)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        repo = root / "assets"
        repo.mkdir()
        (repo / ".git").mkdir()
        head = repo / ".git/HEAD"
        head.write_text("ref: refs/heads/main\n")
        source = str(repo / "example.p3d")
        obj = ctx.active_object
        obj["cray_source_p3d"] = source
        branch = model.status_for_context
        assert branch(ctx)["is_main"]
        assert branch(ctx, str(root / "outside.p3d"))["state"] == "unknown"
        ui.CRAY_PT_ModelBranch.draw(panel, ctx)
        assert bpy.app.timers.is_registered(ui._refresh)
        assert ui._refresh() == 2.0
        ui.CRAY_PT_ModelBranch.draw(panel, ctx)
        assert row.alert and "main" in row.labels[0]
        head.write_text("ref: refs/heads/feature/beam\n")
        assert branch(ctx)["branch"] == "feature/beam"
        ui._refresh()
        ui.CRAY_PT_ModelBranch.draw(panel, ctx)
        assert not row.alert and "feature/beam" in row.labels[0]
        assert head.read_text().strip() == "ref: refs/heads/feature/beam"
        col = obj.users_collection[0]
        col["cray_source_p3d"] = source
        del obj["cray_source_p3d"]
        assert branch(ctx)["source"] == "P3D"
        other = bpy.data.collections.new("second source")
        ctx.scene.collection.children.link(other)
        other.objects.link(obj)
        other["cray_source_p3d"] = str(root / "unknown.p3d")
        assert branch(ctx)["state"] == "ambiguous"
        bpy.data.collections.remove(other)
        del col["cray_source_p3d"]
        ctx.scene.cray_ie_settings.quick_add_search_root = str(repo)
        assert branch(ctx)["source"] == "NH_Objects"
        assert branch(ctx)["branch"] == "feature/beam"
        assert branch(ctx, source)["source"] == "Target"


addon.register()
try:
    run()
finally:
    addon.unregister()
assert not bpy.app.timers.is_registered(ui._refresh)
assert not hasattr(bpy.types, ui.CRAY_PT_ModelBranch.bl_idname)
print("Branch panel and preflight OK")
