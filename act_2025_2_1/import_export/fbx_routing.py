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
            # ACT bakes the axis basis itself. The legacy scene pre-rotation
            # must never run for either Unity preset with the ACT writer.
            return ExportRoute("ACT", "UNITY")
        return ExportRoute("ACT", target, "ACT FBX supports Unity only; select Blender FBX Exporter for this target")
    return ExportRoute(backend, target, "Unknown FBX exporter; select a valid exporter")
