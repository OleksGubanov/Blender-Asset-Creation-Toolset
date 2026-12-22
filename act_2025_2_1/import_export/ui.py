import bpy

from . import operators, fbx_backend, export_plan
from ..common.export_options import draw_mesh_options, draw_rotation_options
from ..common import utils as common_utils

package_name = common_utils.get_package_name()

class VIEW3D_PT_act_import_export_tools_panel(bpy.types.Panel):
	bl_label = "Export Tools"
	bl_space_type = "VIEW_3D"
	bl_region_type = "UI"
	bl_category = "ACT"

	@classmethod
	def poll(cls, context):
		# If this panel not hidden in preferences
		prefs = context.preferences.addons[package_name].preferences
		return (context.object is not None and context.active_object is not None
		        and context.mode == "OBJECT" and prefs.export_import_enable)

	def draw(self, context):
		act = context.scene.act
		prefs = context.preferences.addons[package_name].preferences

		layout = self.layout
		route = fbx_backend.route_for_context(context)

		# Keep all four export dropdowns aligned to the same column.
		row = layout.split(factor=0.5, align=True)
		row.label(text="Export Mode:")
		row.prop(act, "export_mode", text="", expand=False)

		row = layout.split(factor=0.5, align=True)
		row.label(text="File Format:")
		row.prop(act, "export_format", text="", expand=False)

		if act.export_format == "FBX":
			row = layout.split(factor=0.5, align=True)
			row.label(text="Target Engine:")
			row.prop(act, "export_target_engine", text="", expand=False)

			row = layout.split(factor=0.5, align=True)
			row.label(text="FBX Exporter:")
			row.prop(act, "fbx_backend", text="", expand=False)

			if route.backend == "ACT" and not route.error:
				layout.box().prop(act, "fbx_clean_transforms")
			elif route.target == "UNITY" and act.convert_axes and prefs.show_export_axis_tooltip:
				box = layout.box()
				box.label(text='Set "Bake Axis Conversion"', icon="INFO")
				box.label(text="options in Unity to correct axes")

			if route.target == "UNREAL" and act.convert_axes and prefs.show_export_axis_tooltip and not route.error:
				box = layout.box()
				row = box.row()
				row.label(text='Set "Force Front X Axis"', icon="INFO")
				row = box.row()
				row.label(text="options in UE to correct axes")

		draw_rotation_options(layout, act)
		if not (act.export_format == "OBJ" and act.export_mode in {"ALL", "COLLECTION"}):
			# Apply Transforms
			box = layout.box()
			row = box.row()
			row.label(text="Apply:")

			row = box.row(align=True)
			if act.export_format in {"FBX", "GLTF"}:
				if act.apply_scale:
					row.prop(act, "apply_scale", text="Scale", icon="CHECKBOX_HLT")
				else:
					row.prop(act, "apply_scale", text="Scale", icon="CHECKBOX_DEHLT")

			if act.export_mode in {"INDIVIDUAL", "PARENT"}:
				if act.apply_loc:
					row.prop(act, "apply_loc", text="Location", icon="CHECKBOX_HLT")
				else:
					row.prop(act, "apply_loc", text="Location", icon="CHECKBOX_DEHLT")

			if act.export_format == "FBX":
				if act.convert_axes and act.object_rotation == "APPLY" and act.export_mode == "PARENT" and route.target != "UNITY":
					row = box.row()
					row.prop(act, "apply_rot_rotated", text="Apply for Rotated Objects")

		if act.export_mode == "COLLECTION":
			row = layout.row()
			row.prop(act, "use_collection_instance_offset")

		draw_mesh_options(layout, act)

		if act.export_mode == "ALL":
			box = layout.box()
			row = box.row()
			row.prop(act, "set_custom_fbx_name", text="Custom Name for File")
			if act.set_custom_fbx_name:
				row = box.row(align=True)
				row.label(text="File Name:")
				row.prop(act, "custom_fbx_name")

		# Custom Export Options
		box = layout.box()
		row = box.row()
		row.prop(act, "export_custom_options", text="Custom Export Options")
		if act.export_custom_options:
			if act.export_format == "FBX":
				row = box.row(align=True)
				row.label(text=" Smoothing")
				row.prop(act, "export_smoothing", expand=False)

				row = box.row(align=True)
				row.label(text=" Loose Edges")
				row.prop(act, "export_loose_edges")

				row = box.row(align=True)
				row.label(text=" Tangent Space")
				row.prop(act, "export_tangent_space")

				row = box.row(align=True)
				row.label(text=" Only Deform Bones")
				row.prop(act, "export_only_deform_bones")

				row = box.row(align=True)
				row.label(text=" Add Leaf Bones")
				row.prop(act, "export_add_leaf_bones")

				row = box.row(align=True)
				row.label(text=" VC color space")
				row.prop(act, "export_vc_color_space", expand=False)

				row = box.row(align=True)
				row.label(text=" Custom Properties")
				row.prop(act, "export_custom_props")

			if act.export_format == "OBJ":
				row = box.row(align=True)
				row.label(text=" Separate By Mats")
				row.prop(act, "obj_separate_by_materials")

				row = box.row(align=True)
				row.label(text=" Smooth Groups")
				row.prop(act, "obj_export_smooth_groups")

			if act.export_format in {"FBX", "OBJ"}:
				row = box.row(align=True)
				row.label(text="Use Custom Scale")
				row.prop(act, "use_custom_export_scale")
				if act.use_custom_export_scale:
					row = box.row(align=True)
					row.prop(act, "custom_export_scale_value", text="Scale")
				row = box.row(align=True)
				row.enabled = act.convert_axes
				row.label(text="Use Custom Axes")
				row.prop(act, "use_custom_export_axes")
				if act.convert_axes and act.use_custom_export_axes:
					row = box.row(align=True)
					row.label(text=" Forward")
					row.prop(act, "custom_export_forward_axis", expand=False)
					row = box.row(align=True)
					row.label(text=" Up")
					row.prop(act, "custom_export_up_axis", expand=False)


			if act.export_format == "GLTF":
				row = box.row(align=True)
				row.label(text=" Pack Images")
				row.prop(act, "gltf_export_image_format")

				row = box.row(align=True)
				row.label(text=" Deform Bones Only")
				row.prop(act, "export_only_deform_bones")

				row = box.row(align=True)
				row.label(text=" Custom Properties")
				row.prop(act, "export_custom_props")

				row = box.row(align=True)
				row.label(text=" Tangents")
				row.prop(act, "export_tangent_space")

				row = box.row(align=True)
				row.label(text=" Attributes")
				row.prop(act, "gltf_export_attributes")

		box = layout.box()
		row = box.row()
		row.prop(act, "custom_export_path", text="Custom Export Path")
		if act.custom_export_path:
			row = box.row(align=True)
			row.label(text="Export Path:")
			row.prop(act, "export_path")

		error = export_plan.settings_error(context, route)
		if error:
			import textwrap
			for line in textwrap.wrap(error, 34):
				layout.label(text=line, icon="ERROR")
		row = layout.row()
		row.enabled = not error
		if act.export_format == "FBX":
			if route.target in {"UNITY_PRE_ROTATED", "UNITY"}:
				row.operator(operators.ACTExport.bl_idname, text="Export FBX to Unity")
			else:
				row.operator(operators.ACTExport.bl_idname, text="Export FBX to Unreal")
		if act.export_format in {"OBJ", "GLTF"}:
			row.operator(operators.ACTExport.bl_idname, text=f"Export {act.export_format}")

		if len(act.export_dir) > 0:
			row = layout.row()
			row.operator(operators.OpenExportDir.bl_idname)


classes = (
	VIEW3D_PT_act_import_export_tools_panel,
)


def register():
	for cls in classes:
		bpy.utils.register_class(cls)


def unregister():
	for cls in reversed(classes):
		bpy.utils.unregister_class(cls)