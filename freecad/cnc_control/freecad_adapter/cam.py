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


def _iter_features(obj):
    """Yield active Path features below a container, including nested groups."""
    if hasattr(obj, "Group"):
        for child in obj.Group:
            if _is_active(child):
                yield from _iter_features(child)
        return
    if hasattr(obj, "Path"):
        yield obj


def exported_job() -> PostResult | None:
    """Return the exact G-code FreeCAD's own post processor would export.

    This mirrors ``CAM_Post``'s Activated() (PostProcessorFactory +
    export()) without writing a file or opening the G-code editor. Calling
    ``export()`` matters: FreeCAD's shipped posts are scripts wrapped in
    ``WrapperPost``, whose ``export()`` dispatches to the script's own
    ``export(objectslist, filename, argstring)``. Calling
    ``process_postables()`` instead would silently produce different G-code.
    The job's CycleTime and tool controllers are collected for the panel's
    summary.
    """
    import Path
    import Path.Base.Util as PathUtil
    from Path.Post.Processor import PostProcessor, PostProcessorFactory

    job = selected_job()
    if job is None or not hasattr(job, "Operations"):
        return None
    name = str(getattr(job, "PostProcessor", "") or "").strip()
    if not name:
        name = str(Path.Preferences.defaultPostProcessor() or "").strip()
    if not name:
        raise RuntimeError("No FreeCAD post processor is selected for this Job")
    if not PostProcessor.exists(name):
        raise RuntimeError(f"FreeCAD post processor '{name}' is not available")
    processor = PostProcessorFactory.get_post_processor(job, name)
    if processor is None:
        raise RuntimeError(f"FreeCAD post processor '{name}' could not be loaded")
    # export() parses Job.PostProcessorArgs again for class-based posts, so
    # suppress the editor after that parsing instead of before it. Wrapping
    # the fresh processor instance keeps FreeCAD's export path untouched for
    # WrapperPost scripts, which never open the editor themselves.
    process_arguments = processor.process_arguments
    accepted: bool | None = None

    def process_arguments_without_editor():
        nonlocal accepted
        result = process_arguments()
        accepted = bool(result[0])
        if hasattr(processor, "values"):
            processor.values["SHOW_EDITOR"] = False
        return result

    processor.process_arguments = process_arguments_without_editor
    try:
        sections = processor.export()
    finally:
        del processor.process_arguments
    if accepted is False:
        raise RuntimeError(
            "FreeCAD post processor returned argument help instead of G-code; "
            "check the Job's PostProcessorArgs"
        )

    lines: list[str] = []
    for _part, gcode in sections:
        if gcode is None:
            continue
        # FreeCAD writes each section verbatim to its exported .nc file. Do
        # not inject comments here: the panel must run the exported bytes.
        lines.extend(gcode.splitlines())
    if not lines:
        return None

    operations: list[str] = []
    tools: list[str] = []
    seen: set[tuple[int, str]] = set()
    for container in job.Operations.Group:
        if not _is_active(container):
            continue
        label = str(getattr(container, "Label", None)
                    or getattr(container, "Name", ""))
        if label:
            operations.append(label)
        for feature in _iter_features(container):
            controller = PathUtil.toolControllerForOp(feature)
            if controller is None:
                continue
            key = (int(controller.ToolNumber), str(getattr(controller, "Label", "")))
            if key in seen:
                continue
            seen.add(key)
            tools.append(f"T{key[0]} {key[1]}".strip())

    cycle_time = str(getattr(job, "CycleTime", "") or "") or None
    warnings = []
    if len(sections) > 1:
        warnings.append(
            f"{len(sections)} exported parts concatenated; "
            "FreeCAD would write one .nc file per part"
        )
    return PostResult(
        lines=lines,
        warnings=warnings,
        operations=operations,
        tools=tools,
        cycle_time=cycle_time,
        post_processor=name,
        source="freecad-export",
    )
