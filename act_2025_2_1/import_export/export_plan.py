# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve selection and options once, before touching geometry or files."""
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

import bpy
from mathutils import Vector

from ..common.export_options import mesh_options
from ..common.utils import prefilter_export_name
from . import fbx_backend, fbx_collection_instances


@dataclass
class Group:
    name: str
    members: list
    root: object
    offset: Vector


def settings_error(context, route):
    act = context.scene.act
    if route.error:
        return route.error
    if context.mode != "OBJECT" or context.window is None or context.window.scene != context.scene:
        return "Export from the active scene in Object Mode"
    if getattr(context.space_data, "local_view", None):
        return "Leave Local View before exporting"
    if route.backend == "ACT" and bpy.app.version[:2] != (5, 3):
        return "ACT FBX requires Blender 5.3. Select Blender FBX"
    if act.export_custom_options and act.export_format in {"FBX", "OBJ"}:
        if route.backend == "ACT" and ((act.convert_axes and act.use_custom_export_axes) or act.use_custom_export_scale):
            return "Disable custom axes and scale for ACT FBX"
        if act.convert_axes and act.use_custom_export_axes and act.custom_export_forward_axis[-1:] == act.custom_export_up_axis[-1:]:
            return "Choose different Forward and Up axes"
    if act.export_mode == "ALL" and act.set_custom_fbx_name and not act.custom_fbx_name.strip():
        return "Enter a custom file name"
    if act.custom_export_path and not act.export_path.strip():
        return "Enter an export directory"
    if not bpy.data.filepath and (not act.custom_export_path or act.export_path.startswith("//")):
        return "Save the blend file or specify an absolute export path"
    if not context.active_object or not context.active_object.select_get():
        return "Select an active object"
    return object_error(context.active_object, act, route, mesh_options(act))


def filename(value):
    name = prefilter_export_name(value).strip().rstrip(". ")
    if (not name or re.search(r"[\x00-\x1f/\\]", name)
            or re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", name.split(".")[0], re.I)):
        raise ValueError(f"Invalid export name {value!r}. Rename the object or file")
    return name


def groups(context):
    act = context.scene.act
    active = context.active_object
    selected = list(context.selected_objects)
    if active not in selected:
        raise ValueError("Select the active object")
    if act.export_mode == "ALL":
        name = act.custom_fbx_name if act.set_custom_fbx_name else active.name
        yield Group(name, selected, active, Vector())
    elif act.export_mode == "COLLECTION":
        available = {context.scene.collection, *context.scene.collection.children_recursive}
        by_collection = defaultdict(list)
        for obj in selected:
            collections = available.intersection(obj.users_collection)
            if len(collections) != 1:
                raise ValueError(f"{obj.name} needs one unambiguous collection. Use All-to-One")
            by_collection[collections.pop()].append(obj)
        for collection, members in by_collection.items():
            offset = collection.instance_offset.copy() if act.use_collection_instance_offset else Vector()
            yield Group(collection.name, members, members[0], offset)
    elif act.export_mode == "PARENT":
        members = set(selected)
        for root in selected:
            parent = root.parent
            while parent and parent not in members:
                parent = parent.parent
            if parent is None:
                children = [o for o in root.children_recursive if o.name in context.scene.objects]
                yield Group(root.name, [root, *children], root, Vector())
    elif act.export_mode == "INDIVIDUAL":
        for obj in selected:
            yield Group(obj.name, [obj], obj, Vector())
    else:
        raise ValueError("Unknown export mode")


def needs_native(obj):
    return (obj.type == "ARMATURE" or obj.animation_data or obj.constraints
            or (obj.parent and obj.parent_type != "OBJECT")
            or (obj.data and (obj.data.animation_data or getattr(obj.data, "shape_keys", None)))
            or any(m.type == "ARMATURE" for m in obj.modifiers))


def object_error(obj, act, route, options):
    if obj.type not in {"MESH", "CURVE", "FONT", "EMPTY", "ARMATURE"}:
        return f"{obj.name} is an unsupported {obj.type}. Exclude or convert it"
    if obj.instance_type == "COLLECTION":
        if not (obj.instance_collection and options.share and fbx_collection_instances.available(act)):
            return (f"{obj.name} is a collection instance. Use Unity By Collection with "
                    "Preserve Shared Meshes and disable Apply, Join, Triangulate and Delete Materials")
    elif obj.instance_type != "NONE" or obj.particle_systems:
        return f"{obj.name} requires Make Instances Real before export"
    if needs_native(obj) and (
            route.backend == "ACT" or act.export_format == "OBJ" or act.export_mode != "ALL"
            or options.join or options.share or act.object_rotation != "KEEP" or act.apply_scale
            or act.delete_mats_before_export or act.triangulate_before_export):
        return (f"{obj.name} has animation, a rig, constraints or shape keys. Use Blender FBX "
                "or GLTF All-to-One with Rotation Keep and Scale, Combine All, Preserve, Delete and Triangulate off")
    return ""


def plan(context):
    act = context.scene.act
    route = fbx_backend.route_for_context(context)
    error = settings_error(context, route)
    if error:
        raise ValueError(error)
    path = Path(bpy.path.abspath(act.export_path if act.custom_export_path else f"//{act.export_format}s/"))
    if not path.is_absolute() or (act.custom_export_path and not path.is_dir()):
        raise ValueError("Select an existing export directory")
    options = mesh_options(act)
    batches = list(groups(context))
    names = set()
    native = False
    for batch in batches:
        batch.name = filename(batch.name)
        key = unicodedata.normalize("NFC", batch.name).casefold()
        if key in names:
            raise ValueError(f"Multiple groups would overwrite {batch.name}. Rename one")
        names.add(key)
        if act.export_format == "OBJ" and all(obj.type == "EMPTY" for obj in batch.members):
            raise ValueError(f"{batch.name} contains only empties. OBJ needs mesh geometry")
        for obj in batch.members:
            error = object_error(obj, act, route, options)
            if error:
                raise ValueError(error)
            if context.view_layer.objects.get(obj.name) != obj or not obj.visible_get():
                raise ValueError(f"{obj.name} is hidden or excluded. Show it or export the selection only")
            if needs_native(obj):
                native = True
    if native and any(o.instance_type != "NONE" or any(m.type == "NODES" for m in o.modifiers)
                      for o in batches[0].members):
        raise ValueError("Export procedural and animated objects separately")
    if native and act.export_format == "FBX":
        members = batches[0].members
        if (any(getattr(o.data, "shape_keys", None) for o in members)
                and any(m.type != "ARMATURE" and m.show_viewport for o in members for m in o.modifiers)):
            raise ValueError("FBX shape keys require non-armature modifiers to be disabled or applied first")
    return path, batches, options, native
