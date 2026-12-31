"""Read the branch of an asset's working tree, including linked worktrees.

This module never executes Git or modifies the checkout. The UI can cache a
snapshot. For a preflight call status_for_context with the actual target path.
"""

import os
from pathlib import Path
import re


def _status(state="unknown", root="", branch=""):
    return dict(state=state, root=str(root), branch=branch, is_main=branch == "main")


def _line(path):
    with path.open("rb") as stream:
        return stream.readline(4096).decode("utf-8").rstrip("\r\n")


def branch_status(path):
    """Return a fresh snapshot; never default to Blender's current directory."""
    if not path or not os.path.isabs(path):
        return _status()
    try:
        # A model drive can be a junction to a subfolder of a larger checkout.
        folder = Path(path).resolve()
        if not folder.is_dir():
            folder = folder.parent
        for root in (folder, *folder.parents):
            marker = root / ".git"
            if marker.is_file():
                line = _line(marker)
                if not line.startswith("gitdir: ") or not line[8:]:
                    return _status()
                gitdir = root / line[8:]
            elif marker.is_dir():
                gitdir = marker
            else:
                continue
            head = _line(gitdir / "HEAD")
            prefix = "ref: refs/heads/"
            if head.startswith(prefix) and head[len(prefix):]:
                return _status("branch", root, head[len(prefix):])
            if re.fullmatch(r"[a-fA-F0-9]{40}(?:[a-fA-F0-9]{24})?", head):
                return _status("detached", root)
            return _status()
    except (OSError, ValueError, RuntimeError):
        return _status()
    return _status()


def _absolute(path):
    import bpy
    if not path or (path.startswith("//") and not bpy.data.filepath):
        return ""
    return bpy.path.abspath(path)


def context_paths(context):
    """Snapshot Blender data only. Don't walk project folders from Panel.draw."""
    obj = context.active_object
    if obj:
        for owners in ((obj,), (obj.instance_collection,), obj.users_collection):
            tags = (ob.get("cray_source_p3d") for ob in owners if ob)
            paths = {_absolute(tag) for tag in tags if isinstance(tag, str) and tag}
            if paths:
                return ("P3D", tuple(sorted(paths)))
    layer = context.view_layer.active_layer_collection
    if layer:
        source = layer.collection.get("cray_source_p3d")
        if isinstance(source, str) and source:
            return ("P3D", (_absolute(source),))
    settings = getattr(context.scene, "cray_ie_settings", None)
    root = _absolute(getattr(settings, "quick_add_search_root", ""))
    return ("fallback", (context.blend_data.filepath, root))


def resolve_paths(key):
    source, paths = key
    if source == "fallback":
        blend, project = paths
        result = branch_status(blend)
        if result["state"] != "unknown":
            return dict(result, source="Blend", path=blend)
        return dict(branch_status(project), source="NH_Objects", path=project)
    results = [branch_status(path) for path in paths]
    if any(item != results[0] for item in results):
        return dict(_status("ambiguous"), source=source, path="")
    return dict(results[0], source=source, path=paths[0])


def status_for_context(context, path=None):
    """Preflight API. An explicit edit/export destination always takes priority."""
    if path is not None:
        return resolve_paths(("Target", (_absolute(os.fspath(path)),)))
    return resolve_paths(context_paths(context))
