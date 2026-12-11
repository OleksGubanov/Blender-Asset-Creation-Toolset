# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in private FBX writer for static Unity assets; no global monkey patches."""
import bpy

from ..common import utils as common_utils
from .fbx_routing import resolve_route


class FBXBackendError(RuntimeError):
    """ACT restores its temporary export preparation before reporting this error."""


def route_for_context(context):
    act = context.scene.act
    prefs = context.preferences.addons[common_utils.get_package_name()].preferences
    return resolve_route(act.export_format, prefs.fbx_backend, act.export_target_engine)


def validate_static(context, act):
    if bpy.app.version[:2] != (5, 3):
        raise FBXBackendError("ACT FBX currently requires Blender 5.3; select Blender FBX in Preferences")
    if act.export_custom_options and (act.use_custom_export_axes or act.use_custom_export_scale):
        raise FBXBackendError("ACT FBX preview requires standard Unity axes and scale; disable custom axes/scale")
    pending = list(context.selected_objects)
    seen = set()
    while pending:
        obj = pending.pop()
        if obj in seen:
            continue
        seen.add(obj)
        if obj.type not in {"MESH", "EMPTY"}:
            raise FBXBackendError(f"{obj.name}: ACT FBX preview supports static Mesh and Empty only")
        if obj.animation_data is not None or obj.constraints:
            raise FBXBackendError(f"{obj.name}: animation/constraints not supported by ACT FBX preview")
        if obj.parent:
            if obj.parent_type != "OBJECT":
                raise FBXBackendError(f"{obj.name}: non-object parenting not supported by ACT FBX preview")
            pending.append(obj.parent)
        if obj.type == "MESH":
            if obj.data.shape_keys or obj.data.animation_data is not None:
                raise FBXBackendError(f"{obj.name}: animated mesh/shape keys not supported by ACT FBX preview")
            if any(mod.type == "ARMATURE" for mod in obj.modifiers):
                raise FBXBackendError(f"{obj.name}: armature not supported by ACT FBX preview")
        if obj.instance_type == "COLLECTION" and obj.instance_collection:
            pending.extend(obj.instance_collection.all_objects)
        elif obj.is_instancer:
            raise FBXBackendError(f"{obj.name}: non-collection instancer not supported by ACT FBX preview")


class _Reporter:
    @staticmethod
    def report(levels, message):
        if "ERROR" in levels:
            raise FBXBackendError(message)
        print(f"[ACT FBX] {', '.join(sorted(levels))}: {message}")


def export_unity_static(context, act, params, *, clean_transforms=False, trace_transforms=False):
    """Use the bundled native writer and bake axes during serialization."""
    try:
        validate_static(context, act)
        from bpy_extras.io_utils import axis_conversion
        from .act_fbx import export_fbx_bin

        keywords = dict(params)
        keywords.update(
            apply_scale_options="FBX_SCALE_UNITS",
            axis_forward="-Z",
            axis_up="Y",
            apply_unit_scale=True,
            use_space_transform=True,
            bake_space_transform=True,
            bake_anim=False,
            clean_transforms=bool(clean_transforms),
            trace_transforms=bool(trace_transforms),
            object_types={"EMPTY", "MESH"},
        )
        keywords["global_matrix"] = axis_conversion(
            to_forward=keywords["axis_forward"], to_up=keywords["axis_up"]
        ).to_4x4()
        print("[ACT FBX] Bundled writer: Unity static hierarchy conversion (-Z/Y); Unity Bake Axis Conversion OFF")
        print(f"[ACT FBX] Clean Transforms: {'ON' if clean_transforms else 'OFF'}")
        result = export_fbx_bin.save(_Reporter(), context, **keywords)
        if "FINISHED" not in result:
            raise FBXBackendError("ACT FBX writer cancelled")
        return result
    except FBXBackendError:
        raise
    except Exception as exc:
        raise FBXBackendError(str(exc)) from exc
