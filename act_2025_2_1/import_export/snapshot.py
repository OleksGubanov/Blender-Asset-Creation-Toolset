# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the evaluated view layer while all user objects are still untouched."""
from dataclasses import dataclass
from math import isfinite

import bpy
from mathutils import Matrix


@dataclass
class Piece:
    mesh: object
    family: tuple
    transform: Matrix


@dataclass
class Snapshot:
    world: Matrix
    local: Matrix
    direct: object
    instances: list


def checked(matrix, name):
    if not all(isfinite(x) for row in matrix for x in row) or not matrix.to_3x3().determinant():
        raise ValueError(f"{name} has a singular or non-finite transform. Check scale and instance transforms")
    return matrix


def check_stack(obj):
    for mod in obj.modifiers:
        if not mod.show_viewport:
            continue
        if not mod.show_render:
            raise ValueError(f"{obj.name} / {mod.name} is viewport-only. Match viewport and render visibility")
        if mod.type == "NODES":
            if not mod.node_group:
                raise ValueError(f"{obj.name} / {mod.name} needs a node group")
            for warning in getattr(mod, "node_warnings", ()):
                if warning.type == "ERROR":
                    raise ValueError(f"{obj.name} / {mod.name} — {warning.message}")
        if mod.type == "BOOLEAN":
            if (mod.operand_type == "OBJECT" and not mod.object) or (mod.operand_type == "COLLECTION" and not mod.collection):
                raise ValueError(f"{obj.name} / {mod.name} needs a Boolean operand")


def material_overrides(mesh, obj):
    for i, slot in enumerate(obj.material_slots):
        if i < len(mesh.materials) and slot.link == "OBJECT":
            mesh.materials[i] = slot.material.original if slot.material else None


def check_components(geometry, owner):
    for key in ("curves", "pointcloud", "grease_pencil", "volume"):
        if getattr(geometry, key, None) is not None:
            raise ValueError(f"{owner} outputs {key}. Convert it to mesh in Geometry Nodes first")


class Reader:
    def __init__(self, context, own, share):
        self.own = own
        self.plain_meshes = {} if share else None
        self.graph = context.evaluated_depsgraph_get()
        self.has_instances_api = hasattr(getattr(bpy.types, "GeometrySet", None), "instances_pointcloud")
        self.legacy_instancers = set()
        if not self.has_instances_api:
            self.legacy_instancers = {i.parent.original for i in self.graph.object_instances
                                      if i.is_instance and i.parent}

    def read(self, source):
        obj = source.evaluated_get(self.graph)
        world = checked(obj.matrix_world.copy(), obj.name)
        local = obj.matrix_parent_inverse @ obj.matrix_basis if obj.parent else world
        if obj.type == "EMPTY":
            return Snapshot(world, local, None, [])
        check_stack(obj)
        # Only reuse raw linked geometry when no per-object evaluation or
        # material override can change the exported result.
        plain = (self.plain_meshes is not None and obj.type == "MESH" and not obj.modifiers
                 and not any(slot.link == "OBJECT" for slot in source.material_slots))
        if plain and source.data in self.plain_meshes:
            return Snapshot(world, local, self.plain_meshes[source.data], [])
        instances = []
        if source in self.legacy_instancers:
            raise ValueError(f"{source.name} has live instances. Use Blender 5.3 or add Realize Instances")
        if self.has_instances_api:
            geometry = obj.evaluated_geometry()
            if obj.type == "MESH":
                check_components(geometry, obj.name)
            instances = self.instances(geometry, (source,))
        mesh = self.own(bpy.data.meshes.new_from_object(
            obj, preserve_all_data_layers=True, depsgraph=self.graph))
        direct = None
        if mesh.vertices:
            material_overrides(mesh, source)
            direct = Piece(mesh, (source.data.as_pointer(), source.data.name), Matrix.Identity(4))
        elif not instances:
            raise ValueError(f"{obj.name} has no evaluated mesh or instances")
        if plain:
            self.plain_meshes[source.data] = direct
        return Snapshot(world, local, direct, instances)

    def instances(self, geometry, path):
        # Keep references alive while copying. Blender owns all GeometrySet RNA.
        cloud = geometry.instances_pointcloud()
        if not cloud or not cloud.points:
            return []
        name = path[0].name
        refs = geometry.instance_references()
        index = cloud.attributes.get(".reference_index")
        transform = cloud.attributes.get("instance_transform")
        if not index or not transform:
            raise ValueError(f"{name} has unreadable instance transforms. Add Realize Instances")
        # The Array asset uses instance_index/random for its procedural
        # controls. UVs transferred to points are not face-corner UV maps.
        internal = {"instance_transform", "position", "id", "instance_random", "instance_index"}
        uv_names = set(getattr(path[0].data, "uv_layers", {}).keys())
        extra = [a for a in cloud.attributes if not a.name.startswith(".") and a.name not in internal
                 and not (a.name in uv_names and a.data_type == "FLOAT2")]
        templates = {}
        pieces = []
        for i, item in enumerate(index.data):
            key = item.value
            if key not in templates:
                if not 0 <= key < len(refs):
                    raise ValueError(f"{name} has an invalid instance reference")
                templates[key] = self.prototype(refs[key], path)
                for attr in extra:
                    if not all(attr.name in piece.mesh.attributes for piece in templates[key]):
                        raise ValueError(f"{name} uses instance attribute '{attr.name}'. Add Realize Instances in the graph")
            matrix = checked(transform.data[i].value.copy(), name)
            for piece in templates[key]:
                pieces.append(Piece(piece.mesh, piece.family, matrix @ piece.transform))
        return pieces

    def prototype(self, ref, path):
        name = path[0].name
        if len(path) >= 64 or ref is None:
            raise ValueError(f"{name} has a missing or too deeply nested instance")
        if isinstance(ref, bpy.types.Collection):
            pieces = []
            offset = Matrix.Translation(-ref.instance_offset)
            for child in ref.all_objects:
                obj = child.original.evaluated_get(self.graph)
                for piece in self.prototype(obj, path + (ref,)):
                    pieces.append(Piece(piece.mesh, piece.family, offset @ obj.matrix_world @ piece.transform))
            if not pieces:
                raise ValueError(f"{name} instantiates an empty collection")
            return pieces
        obj = None
        if isinstance(ref, bpy.types.Object):
            obj = ref.original
            if obj in path or obj.type != "MESH" or obj.instance_type != "NONE":
                raise ValueError(f"{name} has an unsupported nested reference to {obj.name}. Add Realize Instances")
            evaluated = obj.evaluated_get(self.graph)
            check_stack(evaluated)
            geometry = evaluated.evaluated_geometry()
        elif isinstance(ref, bpy.types.GeometrySet):
            geometry = ref
        else:
            raise ValueError(f"{name} has an unsupported instance. Add Realize Instances")
        check_components(geometry, name)
        pieces = self.instances(geometry, path + (obj or ref,))
        if geometry.mesh and geometry.mesh.vertices:
            mesh = self.own(geometry.mesh.copy())
            if obj:
                material_overrides(mesh, obj)
                family = (obj.data.as_pointer(), obj.data.name)
            else:
                # Anonymous geometry has no reliable source ID. Only the same
                # evaluated reference may share, never a matching display name.
                family = (mesh.as_pointer(), geometry.name or geometry.mesh.name)
            pieces.insert(0, Piece(mesh, family, Matrix.Identity(4)))
        if not pieces:
            raise ValueError(f"{name} has an empty instance reference")
        return pieces


def clear_root_rotations(batch, snapshots, graph):
    """Rebuild world transforms from unrotated roots and unchanged child locals.

    Work on evaluated snapshots only. In Individual mode even a parented
    selection is a standalone world-space root. Join consumes these same
    world matrices, so its result matches the separate-object path.
    """
    members = set(batch.members)
    done = set()

    def visit(source):
        snap = snapshots[source]
        if source not in done:
            if source.parent in members:
                snap.world = visit(source.parent) @ snap.local
            else:
                if source.parent:
                    # External parents aren't exported. Use the flattened world scale.
                    scale = snap.world.decompose()[2]
                else:
                    # Matrix.decompose alone loses which individual axes were mirrored.
                    obj = source.evaluated_get(graph)
                    scale = obj.scale * obj.delta_scale
                snap.world = Matrix.LocRotScale(snap.world.translation, None, scale)
                snap.local = snap.world.copy()
            done.add(source)
        return snap.world

    for source in batch.members:
        visit(source)


def capture(context, batches, own, share):
    reader = Reader(context, own, share)
    snapshots = {obj: reader.read(obj) for batch in batches for obj in batch.members}
    if context.scene.act.object_rotation == "CLEAR":
        for batch in batches:
            clear_root_rotations(batch, snapshots, reader.graph)
    return snapshots
