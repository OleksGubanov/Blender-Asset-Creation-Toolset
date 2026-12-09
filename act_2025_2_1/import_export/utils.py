import bpy


def fbx_texture_options(mode):
	"""Map ACT texture policy to the stock FBX operator; no custom file copying."""
	return {
		"REFERENCE": {"path_mode": "AUTO", "embed_textures": False},
		"COPY": {"path_mode": "COPY", "embed_textures": False},
		"EMBED": {"path_mode": "COPY", "embed_textures": True},
	}[mode]


def export_model_with_offset(context, path, name, offset, shared_mesh_groups=None, shared_mesh_reports=None):
	"""Translate selected objects in world space only for this export."""
	objects = list(context.selected_objects)
	selected = set(objects)

	def has_selected_ancestor(obj):
		parent = obj.parent
		while parent is not None:
			if parent in selected:
				return True
			parent = parent.parent
		return False

	# Moving a selected ancestor also moves its descendants, even through
	# unselected intermediate parents. Translate only the selected roots.
	context.view_layer.update()
	world_matrices = {obj: obj.matrix_world.copy() for obj in objects}
	roots = [obj for obj in objects if not has_selected_ancestor(obj)]
	locations = {obj: obj.location.copy() for obj in roots}
	try:
		for obj in roots:
			delta = -offset
			if obj.parent is not None:
				if obj.parent_type == "OBJECT":
					parent_matrix = obj.parent.matrix_world @ obj.matrix_parent_inverse
				else:
					# Effective parent space for bone and vertex parenting.
					parent_matrix = world_matrices[obj] @ obj.matrix_basis.inverted()
				delta = parent_matrix.to_3x3().inverted() @ delta
			obj.location = locations[obj] + delta
		context.view_layer.update()

		# Constraints or drivers can prevent the requested translation.
		# Do not silently export an incorrectly positioned asset.
		for obj, original in world_matrices.items():
			expected = original.copy()
			expected.translation = original.translation - offset
			if any(abs(obj.matrix_world[i][j] - expected[i][j]) > 1e-4
			       for i in range(4) for j in range(4)):
				raise RuntimeError(f"Cannot apply Collection Instance Offset to {obj.name}")
		status = export_model(path, name, shared_mesh_groups, shared_mesh_reports)
		if "FINISHED" not in status:
			raise RuntimeError(f"Exporter cancelled for {name}")
		return status
	finally:
		for obj, location in locations.items():
			obj.location = location
		context.view_layer.update()

def export_fbx_with_texture_metadata(operator, params):
	"""Mark NormalMap textures before serialization, without rewriting the FBX.

	The legacy exporter exposes no public per-texture metadata API. Scope the
	internal writer override to this synchronous operator call and restore it
	even if the export fails. Unsupported exporter layouts keep stock behavior.
	"""
	if params.get("path_mode") != "COPY":
		return operator(**params)

	from importlib import import_module
	from struct import pack

	try:
		writer_module = import_module("io_scene_fbx.export_fbx_bin")
		original = writer_module.fbx_data_texture_file_elements
		set_property = writer_module.elem_props_set
		if not callable(original) or not callable(set_property):
			raise TypeError("Unsupported FBX writer")
	except Exception as exc:
		print("[ACT FBX Texture Metadata] Stock export; writer unavailable:", exc)
		return operator(**params)

	name = b"TextureTypeUse"
	encoded_name = pack("<I", len(name)) + name
	encoded_enum = pack("<I", 4) + b"enum"
	normal_value = pack("<i", 5)
	stats = {"marked": 0, "already_marked": 0, "skipped": 0}

	def write_texture(root, blender_tex_key, scene_data):
		start = len(root.elems)
		result = original(root, blender_tex_key, scene_data)
		# Use the actual FBX material property, not an image filename.
		# Bump maps are not necessarily tangent-space normal maps.
		try:
			if scene_data.data_textures[blender_tex_key][1] != b"NormalMap":
				return result
			new_elements = root.elems[start:]
			textures = [e for e in new_elements if e.id == b"Texture"]
			if len(textures) != 1:
				raise ValueError("Unexpected Texture record layout")
			properties = [e for e in textures[0].elems if e.id == b"Properties70"]
			if len(properties) != 1:
				raise ValueError("Unexpected Texture Properties70 layout")
			props = properties[0]
			existing = [e for e in props.elems
			            if e.id == b"P" and e.props and e.props[0] == encoded_name]
			if not existing:
				# Explicit per-texture override of the Standard template value.
				set_property(props, "p_enum", name, 5)
			elif len(existing) == 1:
				prop = existing[0]
				if (len(prop.props) != 5 or prop.props[1] != encoded_enum
				        or prop.props_type[4] != ord("I")):
					raise ValueError("Unexpected TextureTypeUse encoding")
				if prop.props[4] == normal_value:
					stats["already_marked"] += 1
					return result
				if prop.props[4] != pack("<i", 0):
					raise ValueError("Non-standard existing TextureTypeUse; left unchanged")
				prop.props[4] = normal_value
			else:
				raise ValueError("Duplicate TextureTypeUse properties")
			stats["marked"] += 1
		except Exception as exc:
			stats["skipped"] += 1
			if stats["skipped"] == 1:
				print("[ACT FBX Texture Metadata] Skipped unsupported texture:", exc)
		return result

	writer_module.fbx_data_texture_file_elements = write_texture
	try:
		return operator(**params)
	finally:
		writer_module.fbx_data_texture_file_elements = original
		print("[ACT FBX Texture Metadata] NormalMap:", stats)


# Export Model
def export_model(path, name, shared_mesh_groups=None, shared_mesh_reports=None):
	act = bpy.context.scene.act

	if act.export_format == "FBX":
		return export_fbx(path, name, shared_mesh_groups, shared_mesh_reports)

	if act.export_format == "OBJ":
		return export_obj(path, name)

	if act.export_format == "GLTF":
		return export_gltf(path, name)


def export_fbx(path, name, shared_mesh_groups=None, shared_mesh_reports=None):
	act = bpy.context.scene.act

	# Defaults for UNITY_PRE_ROTATED
	export_fbx_params = dict(filepath=str(path + name + ".fbx"),
							 use_selection=True,
							 apply_scale_options="FBX_SCALE_ALL",
							 add_leaf_bones=False,
							 colors_type="LINEAR",
							 use_custom_props=True,
							 use_mesh_modifiers=True,
							 mesh_smooth_type="OFF",
							 use_mesh_edges=False,
							 use_tspace=False,
							 use_armature_deform_only=True,
							 global_scale=1.0,
							 axis_forward="-Z",
							 axis_up="Y",
							 use_space_transform=True)

	if act.export_target_engine == "UNITY":
		export_fbx_params["apply_scale_options"] = "FBX_SCALE_UNITS"
		export_fbx_params["axis_forward"] = "-Y"
		export_fbx_params["axis_up"] = "Z"
		export_fbx_params["use_space_transform"] = False
	elif act.export_target_engine == "UNREAL":
		export_fbx_params["apply_scale_options"] = "FBX_SCALE_NONE"

	if act.export_custom_options:
		# Custom Scale Option
		if act.use_custom_export_scale:
			export_fbx_params["apply_scale_options"] = "FBX_SCALE_CUSTOM"
			export_fbx_params["global_scale"] = act.custom_export_scale_value

		# Custom Axes Option
		if act.use_custom_export_axes:
			export_fbx_params["axis_forward"] = act.custom_export_forward_axis
			export_fbx_params["axis_up"] = act.custom_export_up_axis
			export_fbx_params["use_space_transform"] = False

		# Other Custom Options
		export_fbx_params["use_mesh_edges"] = act.export_loose_edges
		export_fbx_params["use_tspace"] = act.export_tangent_space
		export_fbx_params["mesh_smooth_type"] = act.export_smoothing
		export_fbx_params["use_custom_props"] = act.export_custom_props
		export_fbx_params["add_leaf_bones"] = act.export_add_leaf_bones
		export_fbx_params["use_armature_deform_only"] = act.export_only_deform_bones
		export_fbx_params["colors_type"] = act.export_vc_color_space
		export_fbx_params.update(fbx_texture_options(act.fbx_texture_mode))

	allowed_args = bpy.ops.export_scene.fbx.get_rna_type().properties.keys()
	export_params = {k: v for k, v in export_fbx_params.items() if k in allowed_args}
	status = export_fbx_with_texture_metadata(bpy.ops.export_scene.fbx, export_params)

	# Keep Blender's operator status separate from the optional optimization report.
	# Collection Instance Offset uses the status to detect export cancellation.
	if shared_mesh_groups is not None:
		filename = export_params["filepath"]
		result = None
		if "FINISHED" not in status:
			result = {"file": filename, "error": "FBX exporter did not finish"}
		elif shared_mesh_groups:
			try:
				from .fbx_shared_meshes import optimize_file
				result = optimize_file(filename, shared_mesh_groups)
				result["file"] = filename
				print("[ACT Preserve Shared Meshes]", result)
			except Exception as exc:
				print("[ACT Preserve Shared Meshes] Original FBX kept:", filename, exc)
				result = {"file": filename, "error": str(exc)}
		if result is not None and shared_mesh_reports is not None:
			shared_mesh_reports.append(result)
	return status


def export_obj(path, name):
	version = bpy.app.version
	act = bpy.context.scene.act

	if version >= (4, 0, 0):
		export_obj_params = dict(filepath=str(path + name + ".obj"),
								 export_selected_objects=True,
								 apply_modifiers=True,
								 export_smooth_groups=True,
								 export_normals=True,
								 export_uv=True,
								 export_materials=True,
								 export_triangulated_mesh=act.triangulate_before_export,
								 export_object_groups=True,
								 export_material_groups=True,
								 global_scale=1.0,
								 path_mode="AUTO",
								 forward_axis="NEGATIVE_Z",
								 up_axis="Y")
	else:
		export_obj_params = dict(filepath=str(path + name + ".obj"),
								use_selection=True,
								use_mesh_modifiers=True,
								use_edges=True,
								use_smooth_groups=True,
								use_normals=True,
								use_uvs=True,
								use_materials=True,
								use_triangles=act.triangulate_before_export,
								group_by_object=True,
								group_by_material=True,
								keep_vertex_order=True,
								global_scale=1,
								path_mode="AUTO",
								axis_forward="-Z",
								axis_up="Y")

	if act.export_custom_options:
		# Custom Scale Option
		if act.use_custom_export_scale:
			export_obj_params["global_scale"] = act.custom_export_scale_value

		# Custom Axes Option
		if act.use_custom_export_axes:
			forward_axis = act.custom_export_forward_axis
			up_axis = act.custom_export_up_axis

			if version >= (4, 0, 0):
				export_obj_params["forward_axis"] = forward_axis.replace("-", "NEGATIVE_")
				export_obj_params["up_axis"] = up_axis.replace("-", "NEGATIVE_")
			else:
				export_obj_params["axis_forward"] = forward_axis
				export_obj_params["axis_up"] = up_axis

		# Other Custom Options
		if version >= (4, 0, 0):
			export_obj_params["export_smooth_groups"] = act.obj_export_smooth_groups
			export_obj_params["export_material_groups"] = act.obj_separate_by_materials
		else:
			export_obj_params["use_smooth_groups"] = act.obj_export_smooth_groups
			export_obj_params["group_by_material"] = act.obj_separate_by_materials

	if version >= (4, 0, 0):
		allowed_args = bpy.ops.wm.obj_export.get_rna_type().properties.keys()
		export_params = {k: v for k, v in export_obj_params.items() if k in allowed_args}
		return bpy.ops.wm.obj_export(**export_params)
	else:
		allowed_args = bpy.ops.export_scene.obj.get_rna_type().properties.keys()
		export_params = {k: v for k, v in export_obj_params.items() if k in allowed_args}
		return bpy.ops.export_scene.obj(**export_params)


def export_gltf(path, name):
	act = bpy.context.scene.act

	export_gltf_params = dict(filepath=str(path + name + ".glb"),
							  check_existing=False,
							  export_image_format="AUTO",
							  export_tangents=False,
							  export_attributes=False,
							  use_selection=True,
							  export_extras=True,
							  export_def_bones=False)

	if act.export_custom_options:
		# Other Custom Options
		export_gltf_params["export_image_format"] = act.gltf_export_image_format
		export_gltf_params["export_tangents"] = act.export_tangent_space
		export_gltf_params["export_attributes"] = act.gltf_export_attributes
		export_gltf_params["export_extras"] = act.export_custom_props
		export_gltf_params["export_def_bones"] = act.export_only_deform_bones

	allowed_args = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
	export_params = {k: v for k, v in export_gltf_params.items() if k in allowed_args}
	return bpy.ops.export_scene.gltf(**export_params)