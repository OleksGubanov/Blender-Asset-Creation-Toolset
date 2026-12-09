# SPDX-License-Identifier: GPL-3.0-or-later
"""Temporary root location reset for All-to-One export."""
from contextlib import contextmanager


def enabled(settings):
    return (settings.export_mode == "ALL" and not settings.export_combine_meshes
            and settings.reset_loc)


def roots_for_reset(objects):
    """Keep hierarchies intact; reject incomplete or non-editable roots."""
    selected = set(objects)
    roots = [obj for obj in objects if obj.parent is None]
    if not roots:
        raise RuntimeError("Reset Location requires a selected root object")
    for obj in objects:
        if obj.parent is not None and obj.parent not in selected:
            raise RuntimeError(f"Select the parent of {obj.name} before using Reset Location")
    for obj in roots:
        if obj.library is not None and obj.override_library is None:
            raise RuntimeError(f"Cannot reset linked root {obj.name}")
        if any(not c.mute and c.influence != 0 for c in obj.constraints):
            raise RuntimeError(f"Reset Location does not support constrained root {obj.name}")
        anim = obj.animation_data
        if anim is not None and (anim.action or anim.drivers or anim.nla_tracks):
            raise RuntimeError(f"Reset Location does not support animated root {obj.name}")
    return roots


@contextmanager
def temporary_locations(context, objects, active):
    """Move roots only; restore channels even if the exporter fails."""
    if not active:
        yield
        return
    roots = roots_for_reset(objects)
    saved = [(obj, tuple(obj.location), tuple(obj.delta_location)) for obj in roots]
    try:
        for obj, _, _ in saved:
            obj.location = (0.0, 0.0, 0.0)
            obj.delta_location = (0.0, 0.0, 0.0)
        context.view_layer.update()
        yield
    finally:
        for obj, location, delta in saved:
            obj.location = location
            obj.delta_location = delta
        context.view_layer.update()
