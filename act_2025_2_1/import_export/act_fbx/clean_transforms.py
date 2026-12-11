# SPDX-License-Identifier: GPL-3.0-or-later
"""Conservative cleanup of static FBX local TRS, in Python double precision."""
import math


def _snap(value, digits, tolerance):
    value = float(value)
    if not math.isfinite(value):
        return value
    target = round(value, digits)
    if abs(value - target) <= tolerance:
        return 0.0 if target == 0.0 else target
    return value


def _position(value, meters_per_unit):
    value = float(value)
    meters = value * meters_per_unit
    if not math.isfinite(meters):
        return value
    # mathutils matrices use float32. Allow two ULPs for larger positions,
    # capped at 0.01 mm, one tenth of the 0.1 mm grid.
    exponent = math.frexp(abs(meters))[1]
    ulp = math.ldexp(1.0, exponent - 24)
    tolerance = min(1e-5, max(2e-6, 2.0 * ulp))
    snapped = _snap(meters, 4, tolerance)
    if snapped == meters:
        return 0.0 if value == 0.0 else value
    return snapped / meters_per_unit


def _scale(value):
    value = float(value)
    snapped = _snap(value, 4, 2e-6)
    # Never collapse a small nonzero (including mirrored) scale.
    return value if snapped == 0.0 and value != 0.0 else snapped


def clean_local_trs(location, rotation_degrees, scale, unit_scale):
    """Return tuples for FBX serialization; unit_scale is centimeters per unit."""
    meters_per_unit = float(unit_scale) / 100.0
    if not math.isfinite(meters_per_unit) or meters_per_unit <= 0.0:
        raise ValueError("Invalid FBX unit scale")
    return (
        tuple(_position(v, meters_per_unit) for v in location),
        tuple(_snap(v, 2, 5e-5) for v in rotation_degrees),
        tuple(_scale(v) for v in scale),
    )
