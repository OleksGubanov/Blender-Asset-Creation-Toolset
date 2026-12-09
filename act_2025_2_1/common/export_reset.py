# SPDX-License-Identifier: GPL-3.0-or-later
"""Object-level export reset. No Blender operators or mesh data mutations here."""


def available(settings):
    return settings.export_mode in {"ALL", "PARENT"} and not settings.export_combine_meshes


def flags(settings):
    """Return effective (rotation, scale, location) reset flags."""
    if not available(settings):
        return False, False, False
    return settings.reset_rot, settings.reset_scale, settings.reset_loc


def roots_for_reset(objects, mode):
    """Reset whole selected assemblies, never collapse their children."""
    selected = set(objects)
    roots = [obj for obj in objects if obj.parent is None]
    if not roots:
        raise RuntimeError("Reset requires a selected root object")
    for obj in objects:
        parent = obj.parent
        if mode == "ALL" and parent is not None and parent not in selected:
            raise RuntimeError(f"Select the parent of {obj.name} before using Reset")
        while parent is not None and parent.parent is not None:
            parent = parent.parent
        if parent is not None and parent not in selected:
            raise RuntimeError(f"Select the root of {obj.name} before using Reset")
    for obj in roots:
        if obj.library is not None and obj.override_library is None:
            raise RuntimeError(f"Cannot reset linked root {obj.name}")
        if any(not c.mute and c.influence != 0 for c in obj.constraints):
            raise RuntimeError(f"Reset does not support constrained root {obj.name}")
        anim = obj.animation_data
        if anim is not None and (anim.action or anim.drivers or anim.nla_tracks):
            raise RuntimeError(f"Reset does not support animated root {obj.name}")
    return roots


def reset_roots(context, objects, mode, reset):
    if not any(reset):
        return
    roots = roots_for_reset(objects, mode)
    rotation, scale, location = reset
    for obj in roots:
        if location:
            obj.location = (0.0, 0.0, 0.0)
            obj.delta_location = (0.0, 0.0, 0.0)
        if rotation:
            if obj.rotation_mode == "QUATERNION":
                obj.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
            elif obj.rotation_mode == "AXIS_ANGLE":
                obj.rotation_axis_angle = (0.0, 0.0, 1.0, 0.0)
            else:
                obj.rotation_euler = (0.0, 0.0, 0.0)
            obj.delta_rotation_euler = (0.0, 0.0, 0.0)
            obj.delta_rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        if scale:
            obj.scale = (1.0, 1.0, 1.0)
            obj.delta_scale = (1.0, 1.0, 1.0)
    context.view_layer.update()


def apply_flags(settings, obj, reset):
    """Suppress baking a discarded root component, retain child preparation."""
    rotation, scale, _ = reset
    root = obj.parent is None
    return settings.apply_rot and not (root and rotation), settings.apply_scale and not (root and scale)


def draw_apply_toggle(row, settings, prop, reset_index, label):
    if flags(settings)[reset_index]:
        row = row.row(align=True)
        row.enabled = False
    row.prop(settings, prop, text=label,
             icon="CHECKBOX_HLT" if getattr(settings, prop) else "CHECKBOX_DEHLT")


def draw_reset(layout, settings, preferences=False):
    if settings.export_mode not in {"ALL", "PARENT"}:
        return
    if preferences:
        row = layout.row(align=True)
        row.label(text="Reset")
    else:
        box = layout.box()
        box.label(text="Reset:")
        row = box.row(align=True)
    row.enabled = available(settings)
    for prop, label in (("reset_rot", "Rotation"), ("reset_scale", "Scale"), ("reset_loc", "Location")):
        row.prop(settings, prop, text=label,
                 icon="CHECKBOX_HLT" if getattr(settings, prop) else "CHECKBOX_DEHLT")
