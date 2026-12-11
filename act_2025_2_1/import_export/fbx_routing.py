# SPDX-License-Identifier: GPL-3.0-or-later
"""Single FBX route for UI, scene preparation and writer selection."""
from typing import NamedTuple


class ExportRoute(NamedTuple):
    backend: str
    target: str
    error: str = ""


def resolve_route(file_format, backend, target):
    if file_format != "FBX":
        return ExportRoute("NONE", target)
    if backend == "BLENDER":
        return ExportRoute("BLENDER", target)
    if backend == "ACT":
        if target in {"UNITY", "UNITY_PRE_ROTATED"}:
            # Keep the original presets distinct. Pre-Rotated uses ACT's
            # existing scene preparation, not the new writer's axis bake.
            return ExportRoute("ACT", target)
        return ExportRoute("ACT", target, "ACT FBX supports Unity only; select Blender FBX Exporter for this target")
    return ExportRoute(backend, target, "Unknown FBX exporter; select a valid exporter")


def unity_writer_options(target):
    """Axis/scale settings for the private writer after ACT scene preparation."""
    if target not in {"UNITY", "UNITY_PRE_ROTATED"}:
        raise ValueError("Unsupported ACT Unity target: " + target)
    pre_rotated = target == "UNITY_PRE_ROTATED"
    return dict(
        axis_forward="-Z",
        axis_up="Y",
        apply_scale_options="FBX_SCALE_ALL" if pre_rotated else "FBX_SCALE_UNITS",
        apply_unit_scale=True,
        use_space_transform=True,
        bake_space_transform=not pre_rotated,
    )
