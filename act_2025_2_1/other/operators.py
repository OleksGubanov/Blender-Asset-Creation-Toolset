import bpy
import math
from datetime import datetime
from collections import defaultdict

from ..common import utils as common_utils
from ..common import duplicate_verifier, duplicate_cleanup
from . import utils

# Clear custom split normals
class ClearNormals(bpy.types.Operator):
	"""Clear Custom Split Normals"""
	bl_idname = "object.act_clear_normals"
	bl_label = "Clear Custom Normals"
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context):
		start_time = datetime.now()
		selected_obj = context.selected_objects
		active_obj = context.active_object
		version = bpy.app.version

		for x in selected_obj:
			bpy.ops.object.select_all(action="DESELECT")
			x.select_set(True)
			if x.type == "MESH" and x.data.has_custom_normals:
				context.view_layer.objects.active = x
				bpy.ops.mesh.customdata_custom_splitnormals_clear()
				# Enable Auto Smooth with angle 180 degrees
				if version < (4, 2, 0):
					context.object.data.auto_smooth_angle = math.pi
					context.object.data.use_auto_smooth = True
				else:
					bpy.ops.object.shade_smooth_by_angle(angle=3.14159, keep_sharp_edges=True)

		# Select again objects
		for j in selected_obj:
			j.select_set(True)

		context.view_layer.objects.active = active_obj

		common_utils.print_execution_time("Clear Custom Normals", start_time)
		return {"FINISHED"}


# Recalculate normals
class CalcNormals(bpy.types.Operator):
	"""Recalculate Normals"""
	bl_idname = "object.act_calc_normals"
	bl_label = "Flip/Calculate Normals"
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context):
		start_time = datetime.now()
		act = context.scene.act
		selected_obj = context.selected_objects
		active_obj = context.active_object

		for x in selected_obj:
			bpy.ops.object.select_all(action="DESELECT")
			x.select_set(True)

			if x.type == "MESH":
				context.view_layer.objects.active = x
				bpy.ops.object.mode_set(mode="EDIT")
				bpy.ops.mesh.reveal()
				bpy.ops.mesh.select_all(action="SELECT")
				if not act.calc_normals_en:
					bpy.ops.mesh.flip_normals()
				else:
					bpy.ops.mesh.normals_make_consistent(inside=act.normals_inside)
				bpy.ops.mesh.select_all(action="DESELECT")
				bpy.ops.object.mode_set(mode="OBJECT")

		# Select again objects
		for j in selected_obj:
			j.select_set(True)

		context.view_layer.objects.active = active_obj

		common_utils.print_execution_time("Calculate Normals", start_time)
		return {"FINISHED"}


class ObjNameToMeshName(bpy.types.Operator):
	"""Obj Name to Data Name"""
	bl_idname = "object.act_obj_name_to_mesh_name"
	bl_label = "Obj Name -> Data Name"
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context):
		start_time = datetime.now()
		utils.obj_name_to_data_name()

		common_utils.print_execution_time("Object Name to Mesh Name", start_time)

		return {"FINISHED"}


# Collection Name to Object Name
class CollectionNameToObjName(bpy.types.Operator):
	"""Col Name to Obj Name"""
	bl_idname = "object.act_collection_name_to_obj_name"
	bl_label = "Collection Name -> Obj Name"
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context):
		start_time = datetime.now()
		act = context.scene.act
		collect_dict = defaultdict(list)

		for i in context.selected_objects:
			collect_dict[i.users_collection].append(i)

		for collect, bpy_obj in collect_dict.items():
			obj_count_len = len(str(len(collect[0].objects)))
			if obj_count_len == 1:
				obj_count_len = 2

			# Subdivision collections by object types
			obj_types = {x.type for x in bpy_obj}

			for object_type in obj_types:
				add_digit = 0
				# Get list by selected obj and obj types in current collection
				cur_collect_obj_list = [x for x in collect_dict[collect] if
										x.type == object_type and x.select_get()]

				if act.col_to_obj_name_method == "ADD":
					col_name = collect[0].name
				else:
					if act.col_name_type_style == "CAPITAL":
						col_name = collect[0].name + "_" + object_type
					else:
						col_name = collect[0].name + "_" + object_type.title()

				# List for skip rename and overwrite name
				all_obj_list = [i.name for i in bpy.data.objects if i.type == object_type and col_name in i.name]

				for obj in cur_collect_obj_list:
					if act.col_to_obj_name_method == "REPLACE":
						zeros = "0" * (obj_count_len + 1 - len(str(add_digit + 1)))
						name = f"{col_name}_{zeros}{1 + add_digit}"

						while True:
							if name == obj.name:
								all_obj_list.append(name)
								break
							elif name in all_obj_list:
								add_digit += 1
								zeros = "0" * (obj_count_len + 1 - len(str(add_digit + 1)))
								name = f"{col_name}_{zeros}{1 + add_digit}"
							else:
								obj.name = name
								all_obj_list.append(name)
								break
					else:
						if act.col_name_position == "START":
							obj.name = col_name + "_" + obj.name
						else:
							obj.name = obj.name + "_" + col_name

		utils.obj_name_to_data_name()

		common_utils.print_execution_time("Collection Name to Object Name", start_time)

		return {"FINISHED"}


# Merge bones
class MergeBones(bpy.types.Operator):
	"""Merge Selected Bones to Active"""
	bl_idname = "object.act_merge_bones"
	bl_label = "Merge Bones"
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context):
		start_time = datetime.now()
		act = context.scene.act
		version = bpy.app.version

		# Active Bone not updating if switch MODE from POSE to EDIT
		bpy.ops.object.mode_set(mode="OBJECT")
		bpy.ops.object.mode_set(mode="EDIT")

		armature = context.active_object
		selected_bones = []
		meshes = []

		if version < (5, 0, 0):
			active_bone = armature.data.bones.active
			bpy.ops.object.mode_set(mode="OBJECT")
			bones = armature.data.bones
		else:
			bones = armature.data.edit_bones
			active_bone = bones.active

		# Collect selected bones, but not active
		for bone in bones:
			if bone.select and bone != active_bone:
				selected_bones.append(bone)

		bpy.ops.object.mode_set(mode="OBJECT")

		# Cancel if select only one bone
		if len(selected_bones) == 0:
			common_utils.show_message_box("Select more than one bone",
								   "Wrong Selection",
									   "ERROR")
			bpy.ops.object.mode_set(mode="EDIT")
			return {"CANCELLED"}

		# Find mesh deformed with this armature
		for m in context.scene.objects:
			if m.type == "MESH":
				if len(m.modifiers) > 0:
					for n in m.modifiers:
						if n.type == "ARMATURE" and n.object.name_full == armature.name_full:
							meshes.append(m)

		if len(meshes) == 0:
			common_utils.show_message_box("Armature has no mesh",
								   "Mesh Error",
								   "ERROR")
			bpy.ops.object.mode_set(mode="EDIT")
			return {"CANCELLED"}

		for mesh in meshes:
			bpy.ops.object.select_all(action="DESELECT")
			mesh.select_set(True)
			context.view_layer.objects.active = mesh

			# Check mesh has needed vertex groups
			has_active_bone_group = False
			for group in mesh.vertex_groups:
				if group.name == active_bone.name:
					has_active_bone_group = True

			# Transfer weights from selected bones to active with modifier and clean up vertex groups
			for bone in selected_bones:
				# Check mesh has needed vertex groups
				has_dissolve_bone_group = False
				for group in mesh.vertex_groups:
					if group.name == bone.name:
						has_dissolve_bone_group = True

				if not has_dissolve_bone_group:
					continue

				# Case if mesh has group for dissolve bone, but do not have group for active
				# Add group for active bone
				if not has_active_bone_group:
					bpy.ops.object.vertex_group_add()
					mesh.vertex_groups.active.name = active_bone.name

				mesh.vertex_groups.active_index = mesh.vertex_groups[bone.name].index

				bpy.ops.object.modifier_add(type="VERTEX_WEIGHT_MIX")
				mesh.modifiers["VertexWeightMix"].vertex_group_a = active_bone.name
				mesh.modifiers["VertexWeightMix"].vertex_group_b = bone.name
				mesh.modifiers["VertexWeightMix"].mix_mode = "ADD"
				mesh.modifiers["VertexWeightMix"].mix_set = "ALL"
				bpy.ops.object.modifier_apply(modifier="VertexWeightMix")
				bpy.ops.object.vertex_group_remove()

		bpy.ops.object.select_all(action="DESELECT")
		armature.select_set(True)
		context.view_layer.objects.active = armature
		bpy.ops.object.mode_set(mode="EDIT")
		bpy.ops.armature.select_all(action="DESELECT")
		bpy.ops.object.mode_set(mode="OBJECT")

		if version >= (5, 0, 0):
			bpy.ops.object.mode_set(mode="EDIT")

		# Delete selected bones
		for bone in selected_bones:
			try:
				if version < (5, 0, 0):
					bpy.ops.object.mode_set(mode="OBJECT")
					bone.select = True
					bpy.ops.object.mode_set(mode="EDIT")
				else:
					bone.select = True
			except:
				continue

			if act.merge_bones_method == "DELETE":
				bpy.ops.armature.delete()
			elif act.merge_bones_method == "DISSOLVE":
				if version >= (5, 0, 0):
					armature.data.edit_bones.active = bone
					bpy.ops.object.mode_set(mode="OBJECT")
					bpy.ops.object.mode_set(mode="EDIT")
				bpy.ops.armature.dissolve()

		if act.merge_bones_method == "DELETE":
			if version < (5, 0, 0):
				bpy.ops.object.mode_set(mode="OBJECT")
				active_bone.select = True
				bpy.ops.object.mode_set(mode="EDIT")
			else:
				active_bone.select = True
				armature.data.edit_bones.active = active_bone
				bpy.ops.object.mode_set(mode="OBJECT")
				bpy.ops.object.mode_set(mode="EDIT")

		common_utils.print_execution_time("Merge Bones", start_time)
		return {"FINISHED"}


# Weight paint brush mode invert
class InvertWeightPaintBrush(bpy.types.Operator):
	"""Weight Paint Brush Subtract Mode"""
	bl_idname = "object.act_weight_paint_brush_invert"
	bl_label = "Invert Brush"
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context):
		version = bpy.app.version
		current_brush = context.scene.tool_settings.weight_paint.brush

		if current_brush.blend == "ADD":
			current_brush.blend = "SUB"
		elif current_brush.blend == "SUB":
			current_brush.blend = "ADD"
		else:
			if version < (4, 5, 0):
				weight = context.scene.tool_settings.unified_paint_settings.weight
				context.scene.tool_settings.unified_paint_settings.weight = 1 - weight
			else:
				weight = current_brush.weight
				current_brush.weight = 1 - weight

		return {"FINISHED"}


# Select Objects with Negative Scale
class SelectNegativeScaledObjects(bpy.types.Operator):
	"""Select Objects with Negative Scale"""
	bl_idname = "object.act_select_negative_scaled_objects"
	bl_label = "Select Negative Scaled Objs"
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context):
		start_time = datetime.now()
		negative_scaled_obj = []

		for obj in bpy.data.objects:
			if min(obj.scale.x, min(obj.scale.y, obj.scale.z)) < 0:
				negative_scaled_obj.append(obj)

		if len(negative_scaled_obj) > 0:
			bpy.ops.object.select_all(action="DESELECT")

			for obj in negative_scaled_obj:
				obj.select_set(True)

			context.view_layer.objects.active = negative_scaled_obj[0]
			common_utils.show_message_box("Selected " + str(len(negative_scaled_obj)) + " objects", "Negative Scaled Objects")
		else:
			common_utils.show_message_box("No objects with negative scale found", "Negative Scaled Objects")
		common_utils.print_execution_time("Select Objects with Negative Scale", start_time)
		return {"FINISHED"}


class CleanupEmpties(bpy.types.Operator):
	"""Delete empties without any child"""
	bl_idname = "object.act_cleanup_empties"
	bl_label = "Cleanup Empties"
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context):
		start_time = datetime.now()
		act = context.scene.act
		version = bpy.app.version
		selected_objects = context.selected_objects
		active_object = context.active_object
		is_active_object_deleted = False
		bpy.ops.object.select_all(action="DESELECT")

		for obj in reversed(selected_objects):
			if obj.type == "EMPTY" \
					or (act.delete_empty_meshes and obj.type == "MESH" and len(obj.data.vertices) == 0):
				empty_branch = True

				if version < (3, 3, 0):
					children = utils.get_children_recursive(obj)
				else:
					children = obj.children_recursive

				for child in children:
					if not (child.type == "EMPTY" or
							(act.delete_empty_meshes and child.type == "MESH" and len(child.data.vertices) == 0)):
						empty_branch = False

				if empty_branch or len(obj.children) == 0:
					selected_objects.remove(obj)
					obj.select_set(True)
					if obj == active_object:
						is_active_object_deleted = True

		bpy.ops.object.delete()

		for obj in selected_objects:
			obj.select_set(True)

		if is_active_object_deleted:
			context.view_layer.objects.active = selected_objects[0]
		else:
			context.view_layer.objects.active = active_object

		common_utils.print_execution_time("Cleanup Empties", start_time)
		return {"FINISHED"}


# Geometry Nodes: merge duplicate modifier groups by their Blender name suffix.
def _gn_interface_signature(group):
	# The identifier is also used in modifier settings and animation paths.
	return tuple(
		(item.identifier, item.name, item.in_out, item.bl_socket_idname,
		 getattr(item, "hide_in_modifier", False), getattr(item, "hide_value", False),
		 getattr(item, "default_input", None), getattr(item, "structure_type", None),
		 getattr(item, "force_non_field", None), getattr(item, "attribute_domain", None),
		 getattr(item, "layer_selection_field", None), getattr(item, "is_panel_toggle", None))
		for item in group.interface.items_tree if item.item_type == "SOCKET"
	)


def _gn_copy_value(value):
	# Copy arrays before switching the tree; RNA wrappers can become invalid.
	if value is None or isinstance(value, (bool, int, float, str, bytes, bpy.types.ID)):
		return value
	if hasattr(value, "to_list"):
		return tuple(value.to_list())
	if type(value).__module__ == "mathutils":
		return value.copy()
	return tuple(value)


def _gn_rna_properties(modifier):
	# Blender 5.2+ exposes GN settings as dynamic RNA rather than ID properties.
	root = modifier.properties
	if root is None:
		return {}
	result = {}
	for item in modifier.node_group.interface.items_tree:
		if item.item_type != "SOCKET":
			continue
		direction = "inputs" if item.in_out == "INPUT" else "outputs"
		container = getattr(root, direction, None)
		settings = getattr(container, item.identifier, None)
		if settings is None:
			continue
		for attr in ("type", "value", "attribute_name"):
			prop = settings.bl_rna.properties.get(attr)
			if prop is not None and not prop.is_readonly:
				result[(direction, item.identifier, attr)] = (settings, attr)
	return result


def _gn_snapshot(modifier):
	if bpy.app.version >= (5, 2, 0):
		return {key: _gn_copy_value(getattr(owner, attr))
		        for key, (owner, attr) in _gn_rna_properties(modifier).items()}
	keys = set()
	for item in modifier.node_group.interface.items_tree:
		if item.item_type == "SOCKET":
			keys.update((item.identifier, item.identifier + "_use_attribute",
			             item.identifier + "_attribute_name"))
	return {key: _gn_copy_value(modifier[key]) for key in modifier.keys() if key in keys}


def _gn_restore(modifier, snapshot):
	current = _gn_snapshot(modifier)
	if current.keys() != snapshot.keys():
		raise ValueError("modifier input/output properties differ")
	if bpy.app.version >= (5, 2, 0):
		for key, value in snapshot.items():
			# Look up the RNA wrapper again after each write.
			owner, attr = _gn_rna_properties(modifier)[key]
			if _gn_copy_value(getattr(owner, attr)) != value:
				setattr(owner, attr, value)
	else:
		for key, value in snapshot.items():
			if _gn_copy_value(modifier[key]) != value:
				if isinstance(value, tuple):
					array = modifier[key]
					if len(array) != len(value):
						raise ValueError("modifier array length differs")
					for index, component in enumerate(value):
						array[index] = component
				else:
					modifier[key] = value
	if _gn_snapshot(modifier) != snapshot:
		raise ValueError("could not preserve modifier input/output values")


class CleanupDuplicatedGeometryNodes(bpy.types.Operator):
	"""Replace numbered Geometry Nodes groups on selected objects with compatible originals"""
	bl_idname = "object.act_cleanup_duplicated_geometry_nodes"
	bl_label = "Cleanup Duplicated Geometry Nodes"
	bl_description = ("Replace .001/.002 Geometry Nodes modifier groups on selected objects by name, "
	                  "preserve compatible modifier inputs, and remove groups with no remaining users. "
	                  "Node graph contents are not compared")
	bl_options = {"REGISTER", "UNDO", "INTERNAL"}

	@classmethod
	def poll(cls, context):
		return context.mode == "OBJECT" and bool(context.selected_objects)

	def invoke(self, context, event):
		return context.window_manager.invoke_confirm(self, event)

	def execute(self, context):
		return _cleanup_duplicated_geometry_nodes(self, context, verified=False)


class CleanupVerifiedGeometryNodes(bpy.types.Operator):
	"""Replace numbered Geometry Nodes groups only if interface, node graph and settings match"""
	bl_idname = "object.act_cleanup_verified_geometry_nodes"
	bl_label = "Cleanup Geo Nodes (Verified)"
	bl_description = ("Compare numbered group names, interfaces, nodes, socket values, links and "
	                  "referenced datablocks before replacement. Preserve modifier inputs")
	bl_options = {"REGISTER", "UNDO", "INTERNAL"}

	@classmethod
	def poll(cls, context):
		return context.mode == "OBJECT" and bool(context.selected_objects)

	def execute(self, context):
		return _cleanup_duplicated_geometry_nodes(self, context, verified=True)


def _cleanup_duplicated_geometry_nodes(self, context, verified=False):
	start_time = datetime.now()
	selected = list(context.selected_objects)
	checked = replaced = skipped = deleted = retained = rollback_failed = 0
	cleanup = {}
	signatures = {}
	verifier = duplicate_verifier.DuplicateVerifier() if verified else None
	label = "Verified Geometry Nodes" if verified else "Cleanup Duplicated Geometry Nodes"
	print(f"[ACT] {label}: start ({len(selected)} selected objects)", flush=True)
	originals, promoted = duplicate_verifier.resolve_duplicate_originals(
		bpy.data.node_groups,
		(modifier.node_group for obj in selected for modifier in obj.modifiers
		 if modifier.type == "NODES" and modifier.node_group is not None),
		tree_type="GeometryNodeTree",
	)

	for obj in selected:
		for modifier in obj.modifiers:
			if modifier.type != "NODES" or modifier.node_group is None:
				continue
			checked += 1
			old = modifier.node_group
			old_name = old.name
			base_name = duplicate_verifier.duplicate_base_name(old_name)
			if base_name is None:
				continue
			original = originals.get(base_name)
			reason = None
			if not getattr(obj, "is_editable", True) or obj.library or obj.override_library:
				reason = "linked or overridden object"
			elif old.library or old.override_library:
				reason = "linked or overridden duplicate group"
			elif original is None or original.bl_idname != "GeometryNodeTree":
				reason = "no matching Geometry Nodes original"
			elif original.library or original.override_library:
				reason = "linked or overridden original group"
			elif len(getattr(modifier, "bakes", ())):
				reason = "modifier has bake/simulation entries"
			else:
				for group in (old, original):
					if group not in signatures:
						signatures[group] = _gn_interface_signature(group)
				if signatures[old] != signatures[original]:
					reason = "incompatible socket interface"
			if verified and reason is None:
				if old.asset_data is not None:
					reason = "duplicate is a marked asset"
				else:
					match, detail = verifier.compare(original, old)
					if not match:
						reason = detail
			if reason:
				skipped += 1
				print(f"[ACT] Skipped {obj.name}/{modifier.name}: {old_name} ({reason})", flush=True)
				continue

			try:
				snapshot = _gn_snapshot(modifier)
			except Exception as exc:
				skipped += 1
				print(f"[ACT] Skipped {obj.name}/{modifier.name}: cannot read settings: {exc}", flush=True)
				continue
			try:
				modifier.node_group = original
				_gn_restore(modifier, snapshot)
			except Exception as exc:
				skipped += 1
				try:
					if modifier.node_group != old:
						modifier.node_group = old
					_gn_restore(modifier, snapshot)
				except Exception as rollback_exc:
					rollback_failed += 1
					print(f"[ACT] ROLLBACK FAILED {obj.name}/{modifier.name}: {rollback_exc}. Use Undo.", flush=True)
				print(f"[ACT] Skipped {obj.name}/{modifier.name}: {old_name} ({exc})", flush=True)
				continue
			replaced += 1
			cleanup[old] = old_name
			print(f"[ACT] Replaced {obj.name}/{modifier.name}: {old_name} -> {original.name}", flush=True)

	# Never unlink other users, remove assets/fake users, or purge unrelated data.
	for group, name in cleanup.items():
		if group.users == 0 and not group.use_fake_user and group.asset_data is None:
			try:
				bpy.data.node_groups.remove(group, do_unlink=False)
				deleted += 1
				print(f"[ACT] Removed unused node group: {name}", flush=True)
			except RuntimeError as exc:
				retained += 1
				print(f"[ACT] Kept {name}: {exc}", flush=True)
		else:
			retained += 1
			print(f"[ACT] Kept {name}: users={group.users}, fake_user={group.use_fake_user}, asset={group.asset_data is not None}", flush=True)

	elapsed = (datetime.now() - start_time).total_seconds()
	print(f"[ACT] {label}: checked={checked}, "
	      f"replaced={replaced}, deleted_groups={deleted}, retained_groups={retained}, restored_originals={promoted}, "
	      f"skipped={skipped}, rollback_failed={rollback_failed}, time={elapsed:.3f}s", flush=True)
	if rollback_failed:
		self.report({"WARNING"}, "Some settings could not be restored. Use Undo and check the console.")
	else:
		self.report({"INFO"}, f"Replaced {replaced} modifiers; removed {deleted} groups; restored {promoted} originals; skipped {skipped}")
	return {"FINISHED"}


class CleanupFileNodeGroups(bpy.types.Operator):
	"""Clean numbered duplicate node groups of every type in the blend file or selected objects"""
	bl_idname = "object.act_cleanup_file_node_groups"
	bl_label = "Cleanup Duplicated Node Groups"
	bl_description = "Cleanup numbered Geometry, Shader, Compositor and other same-type node groups across the file or only selected objects"
	bl_options = {"REGISTER", "UNDO"}

	only_selected: bpy.props.BoolProperty(name="Only Selected", default=False)
	verify: bpy.props.BoolProperty(name="Verify Contents", default=True)
	keep_protected: bpy.props.BoolProperty(name="Keep Assets / Fake Users", default=True)

	@classmethod
	def poll(cls, context):
		return context.mode == "OBJECT"

	def invoke(self, context, event):
		return context.window_manager.invoke_confirm(self, event)

	def execute(self, context):
		return duplicate_cleanup.run_cleanup(
			self, context, "node_groups", self.verify, self.keep_protected,
			modifier_snapshot=_gn_snapshot, modifier_restore=_gn_restore,
			only_selected=self.only_selected,
		)


classes = (
	ClearNormals,
	CalcNormals,
	ObjNameToMeshName,
	CollectionNameToObjName,
	MergeBones,
	InvertWeightPaintBrush,
	SelectNegativeScaledObjects,
	CleanupEmpties,
	CleanupDuplicatedGeometryNodes,
	CleanupVerifiedGeometryNodes,
	CleanupFileNodeGroups,
)


def register():
	for cls in classes:
		bpy.utils.register_class(cls)


def unregister():
	for cls in reversed(classes):
		bpy.utils.unregister_class(cls)
