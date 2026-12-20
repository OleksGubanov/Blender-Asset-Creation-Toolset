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
