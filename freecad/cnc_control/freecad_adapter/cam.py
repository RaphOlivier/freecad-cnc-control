"""Read a selected FreeCAD CAM Job and convert it to GRBL lines.

Only this module imports FreeCAD modules. The command conversion itself lives
in :mod:`core.cam_post`, which stays free of FreeCAD and Qt. Verified against
FreeCAD 1.1.4: ``job.Operations.Group``, ``obj.InList``,
``PathUtil.activeForOp``, ``obj.Path.Commands``, ``Command.Name`` and
``Command.Parameters``.

FreeCAD 1.1.4 keeps ``PathUtils`` in the legacy ``PathScripts`` package, so a
bare ``import PathUtils`` fails from an add-on. The Job is resolved by walking
the document's ``InList`` links instead, which is the same traversal used by
``PathScripts.PathUtils.findParentJob``.
"""

from freecad.cnc_control.core.cam_post import (
    CamCommand,
    CamOperation,
    PostResult,
    post_process,
)


def _looks_like_job(obj) -> bool:
    """True when obj exposes a CAM Job's Operations group."""
    operations = getattr(obj, "Operations", None)
    return operations is not None and hasattr(operations, "Group")


def _find_parent_job(obj, _seen=None):
    """Resolve the Job that owns a selected CAM object.

    Walks ``InList`` parents recursively, including the ``Operations`` group
    between an operation and its Job. Cycles in the document graph are ignored.
    """
    if obj is None:
        return None
    if _seen is None:
        _seen = set()
    if id(obj) in _seen:
        return None
    _seen.add(id(obj))
    if _looks_like_job(obj):
        return obj
    for parent in getattr(obj, "InList", ()) or ():
        found = _find_parent_job(parent, _seen)
        if found is not None:
            return found
    return None


def _is_active(op) -> bool:
    """True when the operation is enabled (FreeCAD API)."""
    import Path.Base.Util as PathUtil  # type: ignore[import-not-found]

    return bool(PathUtil.activeForOp(op))


def selected_job():
    """Return the single selected CAM Job, or None."""
    import FreeCADGui  # type: ignore[import-not-found]

    selection = FreeCADGui.Selection.getSelectionEx()
    if len(selection) != 1:
        return None
    return _find_parent_job(selection[0].Object)


def _iter_operations(obj):
    """Yield one ``CamOperation`` per active Path feature below ``obj``."""
    if hasattr(obj, "Group"):
        for child in obj.Group:
            if _is_active(child):
                yield from _iter_operations(child)
        return
    if not hasattr(obj, "Path"):
        return
    commands = [
        CamCommand(str(command.Name), dict(command.Parameters))
        for command in obj.Path.Commands
    ]
    if not commands:
        return
    label = getattr(obj, "Label", None) or getattr(obj, "Name", "Operation")
    yield CamOperation(str(label), commands)


def post_process_selected_job() -> PostResult | None:
    """Post-process the active operations of the selected Job."""
    job = selected_job()
    if job is None or not hasattr(job, "Operations"):
        return None
    operations: list[CamOperation] = []
    for obj in job.Operations.Group:
        if not _is_active(obj):
            continue
        operations.extend(_iter_operations(obj))
    if not operations:
        return None
    return post_process(operations)
