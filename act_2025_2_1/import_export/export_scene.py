# SPDX-License-Identifier: GPL-3.0-or-later
"""Build each file from isolated data. No operators run on the source scene."""
from contextlib import contextmanager
from math import pi

import bpy
from mathutils import Matrix, Quaternion, Vector

from .snapshot import checked


@contextmanager
def temporary_ids():
    owned = []

    def own(block):
        owned.append(block)
        return block

    try:
        yield own
    finally:
        live = []
        for block in owned:
            try:
                if block.as_pointer():
                    live.append(block)
            except ReferenceError:
                pass  # Join already removed this temporary object.
        if live:
            bpy.data.batch_remove(ids=live)


@contextmanager
def isolated_scene(context):
    window = context.window
    original, layer = window.scene, window.view_layer
    with temporary_ids() as own:
        scene = own(bpy.data.scenes.new("__ACT_export"))
        scene.unit_settings.system = original.unit_settings.system
        scene.unit_settings.scale_length = original.unit_settings.scale_length
        scene.render.fps = original.render.fps
        scene.render.fps_base = original.render.fps_base
        scene.frame_current = original.frame_current
        for key in original.act.bl_rna.properties.keys():
            if key != "rna_type" and original.act.is_property_set(key):
                setattr(scene.act, key, getattr(original.act, key))
        try:
            window.scene = scene
            if context.scene != scene or context.view_layer != scene.view_layers[0]:
                raise RuntimeError("Cannot activate the isolated export scene")
            yield own
        finally:
            window.scene = original
            window.view_layer = layer


def decompose(matrix, rotate, scale, pre_rotate):
    """Return the exported TRS and a residual to bake into mesh and descendants."""
    location, rotation, factors = matrix.decompose()
    if rotate:
        rotation = Quaternion((1, 0, 0), pi / 2) if pre_rotate else Quaternion()
    if scale:
        factors = Vector((1, 1, 1))
    target = Matrix.LocRotScale(location, rotation, factors)
    if matrix == target:
        return target, Matrix.Identity(4)
    # The translation cancels exactly. Subtracting large positions loses precision.
    inverse = target.to_3x3().inverted()
    return target, (inverse @ matrix.to_3x3()).to_4x4()


def transform_mesh(mesh, matrix):
    if matrix.is_identity:
        return
    flip = matrix.to_3x3().determinant() < 0
    normals = None
    if mesh.has_custom_normals:
        normal_matrix = matrix.to_3x3().inverted().transposed()
        normals = [(normal_matrix @ n.vector).normalized() for n in mesh.corner_normals]
    mesh.transform(matrix)
    if flip:
        mesh.flip_normals()
        if normals:
            for face in mesh.polygons:
                start = face.loop_start + 1
                end = face.loop_start + face.loop_total
                normals[start:end] = normals[start:end][::-1]
    if normals:
        mesh.normals_split_custom_set(normals)
    mesh.update()


def copy_properties(source, dest):
    for name in source.keys():
        value = source[name]
        if isinstance(value, (float, int, str, bool)):
            dest[name] = value
        elif hasattr(value, "to_list"):
            dest[name] = value.to_list()


class Builder:
    def __init__(self, context, own, snapshots, batch, options):
        self.context = context
        self.own = own
        self.act = act = context.scene.act
        self.snapshots = snapshots
        self.batch = batch
        self.members = set(batch.members)
        self.options = options
        self.objects = {}
        self.shared = {}
        self.families = {} if options.share else None
        self.names = {}
        self.used_names = {}
        self.rotate = act.object_rotation == "APPLY"
        self.scale = act.export_format != "OBJ" and act.apply_scale
        self.pre = act.convert_axes and act.export_format == "FBX" and act.export_target_engine != "UNITY"
        # Clear removes the original rotation in the snapshot. Normalize each
        # root again for signed scales and the target's pre-rotation only.
        self.clear = act.object_rotation == "CLEAR"
        if self.pre and act.export_mode == "PARENT" and not act.apply_rot_rotated:
            if any(snapshots[o].local.to_quaternion().angle > 0.017 for o in batch.members):
                self.rotate = False
        self.offset = batch.offset
        if act.export_mode in {"PARENT", "INDIVIDUAL"} and act.apply_loc:
            self.offset = snapshots[batch.root].world.translation

    def record(self, block, name, category):
        candidate = name
        i = self.used_names.get((category, name), 0)
        while (category, candidate) in self.used_names:
            i += 1
            candidate = f"{name}.{i:03d}"
        self.used_names[category, name] = i
        if i:
            self.used_names[category, candidate] = 0
        self.names[block.name] = candidate

    def object(self, mesh):
        obj = self.own(bpy.data.objects.new(f"__ACT_obj_{len(self.names)}", mesh))
        self.context.scene.collection.objects.link(obj)
        return obj

    def mesh(self, piece, bake, share=False):
        key = (piece.mesh.as_pointer(), tuple(tuple(r) for r in bake))
        if share and key in self.shared:
            return self.shared[key]
        mesh = self.own(piece.mesh.copy())
        mesh.name = f"__ACT_geo_{len(self.names)}"
        if self.act.delete_mats_before_export:
            mesh.materials.clear()
        transform_mesh(mesh, bake)
        if share:
            self.shared[key] = mesh
        return mesh

    def assemble(self, parts, name, target, parent=None, source=None, unique=False):
        """All parts arrive in the same space. Join never evaluates a live stack."""
        parts = list(parts)
        single = len(parts) == 1 and not unique
        objects = [self.object(self.mesh(p, matrix, self.options.share and single)) for p, matrix in parts]
        obj = objects[0] if objects else self.object(None)
        if len(objects) > 1:
            layer = self.context.view_layer
            layer.update()
            layer.objects.active = obj
            for other in objects:
                other.select_set(True)
            with self.context.temp_override(active_object=obj, object=obj, selected_objects=objects,
                                            selected_editable_objects=objects):
                if "FINISHED" not in bpy.ops.object.join():
                    raise RuntimeError(f"Could not join temporary meshes for {name}")
            obj.select_set(False)
        self.record(obj, name, "obj")
        if obj.data:
            family = parts[0][0].family if single else (obj.data.as_pointer(), name)
            if obj.data.name not in self.names:
                self.record(obj.data, family[1], "geo")
            if self.families is not None:
                self.families[obj.name] = family
        if source is not None:
            copy_properties(source, obj)
            if source.instance_type == "COLLECTION":
                obj.instance_collection = source.instance_collection
                obj.instance_type = "COLLECTION"
        obj.parent = parent
        obj.matrix_basis = target
        return obj

    def add(self, source):
        if source in self.objects:
            return self.objects[source]
        snap = self.snapshots[source]
        parent = None
        if source.parent in self.members:
            parent, carry = self.add(source.parent)
            local = carry @ snap.local
        else:
            local = snap.world.copy()
            local.translation -= self.offset
        apply = source.type != "EMPTY"
        rotate = self.rotate or (self.clear and parent is None)
        target, bake = decompose(checked(local, source.name), apply and rotate,
                                 apply and self.scale, self.pre and parent is None)
        if source.instance_type == "COLLECTION" and not bake.is_identity:
            if any(abs(bake[i][j] - int(i == j)) > 1e-5 for i in range(3) for j in range(3)):
                raise ValueError(f"{source.name} has shear that a collection instance cannot represent")
        parts = [(snap.direct, bake)] if snap.direct else []
        if self.options.realize:
            parts.extend((p, bake @ p.transform) for p in snap.instances)
        obj = self.assemble(parts, source.name, target, parent, source,
                            unique=self.options.realize and bool(snap.instances))
        if not self.options.realize:
            for idx, piece in enumerate(snap.instances, 1):
                matrix = checked(bake @ piece.transform, source.name)
                child, residual = decompose(matrix, self.rotate, self.scale, False)
                self.assemble([(piece, residual)], f"{source.name}_Instance_{idx:03d}", child, obj)
        self.objects[source] = (obj, bake)
        return obj, bake

    def combine(self):
        root = self.batch.root
        anchor = self.snapshots[root].world.copy()
        anchor.translation -= self.offset
        name = root.name
        if self.act.export_mode == "COLLECTION":
            anchor.translation = Vector()
            name = self.batch.name
        target, _ = decompose(anchor, self.rotate or self.clear, self.scale, self.pre)
        inverse = target.to_3x3().inverted()
        parts = []
        for obj in self.batch.members:
            snap = self.snapshots[obj]
            change = (inverse @ snap.world.to_3x3()).to_4x4()
            change.translation = inverse @ (snap.world.translation - self.offset - target.translation)
            if snap.direct:
                parts.append((snap.direct, change))
            parts.extend((p, change @ p.transform) for p in snap.instances)
        if not parts:
            raise ValueError(f"{name} has no geometry to combine")
        self.assemble(parts, name, target, source=root, unique=True)

    def build(self):
        if self.options.join:
            self.combine()
        else:
            for source in self.batch.members:
                self.add(source)
        layer = self.context.view_layer
        layer.update()
        for obj in self.context.scene.objects:
            if obj.type == "MESH" and self.act.triangulate_before_export:
                mod = obj.modifiers.new("ACT Triangulate", "TRIANGULATE")
                mod.keep_custom_normals = True
            obj.select_set(True)
        layer.objects.active = next(iter(self.context.scene.objects))
        layer.update()
        if set(self.context.selected_objects) != set(self.context.scene.objects):
            raise RuntimeError("Cannot select the complete export group")
