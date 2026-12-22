# SPDX-License-Identifier: GPL-3.0-or-later
"""Effective settings shared by the defaults, scene panel and operator."""
from typing import NamedTuple


class MeshOptions(NamedTuple):
    join: bool
    realize: bool
    share: bool


def mesh_options(settings):
    join = settings.export_mode != "INDIVIDUAL" and settings.export_combine_meshes
    return MeshOptions(join, join or settings.export_combine_instances,
                       settings.export_format == "FBX" and not join and settings.fbx_preserve_shared_meshes)


def draw_mesh_options(layout, settings):
    options = mesh_options(settings)
    layout.prop(settings, "delete_mats_before_export", text="Delete All Materials")
    if settings.export_mode != "INDIVIDUAL":
        layout.prop(settings, "export_combine_meshes", text="Combine All Meshes")
    if options.join:
        row = layout.row()
        row.enabled = False
        row.label(text="Combine Instances", icon="CHECKBOX_HLT")
    else:
        layout.prop(settings, "export_combine_instances")
    layout.prop(settings, "triangulate_before_export", text="Triangulate Meshes")
    if settings.export_format == "FBX":
        if options.join:
            row = layout.row()
            row.enabled = False
            row.label(text="Preserve Shared Meshes", icon="CHECKBOX_DEHLT")
        else:
            layout.prop(settings, "fbx_preserve_shared_meshes")


# Retain the saved Apply Rotation boolean from older .blend files and scripts.
# This enum only presents the two stored booleans as a mutually exclusive UI.
ROTATION_ITEMS = (
    ("KEEP", "Keep", "Keep the object transform where the format supports it", 0),
    ("APPLY", "Apply", "Bake object rotation into the exported geometry", 1),
    ("CLEAR", "Clear", "Discard export root rotation before axis conversion. Keep child transforms", 2),
)


def get_rotation(settings):
    return 2 if settings.clear_rotation else int(settings.apply_rot)


def set_rotation(settings, value):
    settings.apply_rot = value == 1
    settings.clear_rotation = value == 2


def draw_rotation_options(layout, settings):
    row = layout.split(factor=0.5, align=True)
    row.label(text="Object Rotation")
    row.prop(settings, "object_rotation", text="")
    layout.prop(settings, "convert_axes", text="Axis Conversion")
    if not settings.convert_axes:
        layout.label(text="Blender axes (+Y forward, Z up)", icon="INFO")
    if settings.export_format == "OBJ":
        layout.label(text="OBJ bakes Keep and Apply", icon="INFO")
