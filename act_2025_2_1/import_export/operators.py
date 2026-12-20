import bpy
import os
import subprocess
import traceback
import sys
from datetime import datetime

from ..common import utils as common_utils
from . import utils, export_files, export_plan, export_scene, snapshot

# FBX/OBJ/GLTF export
class ACTExport(bpy.types.Operator):
	"""Export FBXs/OBJs/GLTFs to Unity/UE/Godot"""
	bl_idname = "object.act_export"
	bl_label = "Export FBXs/OBJs/GLTFs"
	bl_options = {"REGISTER"}
	_busy = False

	def execute(self, context):
		if ACTExport._busy:
			self.report({"ERROR"}, "An ACT export is already in progress")
			return {"CANCELLED"}
		ACTExport._busy = True
		try:
			return self.export(context)
		except Exception as exc:
			if not isinstance(exc, (ValueError, RuntimeError)):
				traceback.print_exc()
			self.report({"ERROR"}, f"ACT export cancelled — {exc}")
			return {"CANCELLED"}
		finally:
			ACTExport._busy = False

	def export(self, context):
		start_time = datetime.now()
		directory, batches, options, native = export_plan.plan(context)
		act = context.scene.act
		reports = []
		with export_files.output_batch(directory) as reserve, export_scene.temporary_ids() as own:
			snapshots = {} if native else snapshot.capture(context, batches, own, options.share)
			for batch in batches:
				stem, path, destination = reserve(batch.name, act.export_format)
				if native:
					status = utils.export_model(str(directory) + os.sep, stem)
					names = {}
				else:
					with export_scene.isolated_scene(context) as own_stage:
						builder = export_scene.Builder(context, own_stage, snapshots, batch, options)
						builder.build()
						names = builder.names
						names[context.scene.name] = act.id_data.name
						status = utils.export_model(str(directory) + os.sep, stem, builder.families,
						                            reports, static=True)
				if "FINISHED" not in status:
					raise RuntimeError(f"Writer cancelled for {batch.name}")
				if reports and "error" in reports[-1]:
					raise RuntimeError(reports[-1]["error"])
				export_files.finish(path, names, destination)
		act.export_dir = str(directory) + os.sep
		split = sum(r.get("split_groups", 0) for r in reports)
		repaired = sum(r.get("added_material_links", 0) for r in reports)
		message = f"ACT exported {len(batches)} file(s)"
		if repaired:
			message += f", restored {repaired} material links"
		if split:
			message += f", kept {split} incompatible mesh group(s) separate"
		self.report({"WARNING"} if split else {"INFO"}, message)
		common_utils.print_execution_time("FBX/OBJ/GLTF Export", start_time)
		return {"FINISHED"}


# Open Export Directory
class OpenExportDir(bpy.types.Operator):
	"""Open Export Directory in OS"""
	bl_idname = "object.act_open_export_dir"
	bl_label = "Open Export Directory"
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context):
		start_time = datetime.now()
		act = context.scene.act

		if not os.path.exists(os.path.realpath(bpy.path.abspath(act.export_dir))):
			act.export_dir = ""
			common_utils.show_message_box("Directory not exist",
								   "Wrong Path",
								   "ERROR")

			return {"CANCELLED"}

		# Try open export dir in OS
		if len(act.export_dir) > 0:
			try:
				if sys.platform.startswith("win"):
					os.startfile(act.export_dir)
				elif sys.platform.startswith("linux"):
					subprocess.Popen(["xdg-open", act.export_dir])
				elif sys.platform.startswith("darwin"):  # macOS
					subprocess.Popen(["open", act.export_dir])
			except Exception as e:
				print(f"Can't open folder: {e}")
		else:
			common_utils.show_message_box("Export FBX's before",
								   "Info")
			return {"FINISHED"}

		common_utils.print_execution_time("Open Export Directory", start_time)
		return {"FINISHED"}


classes = (
	ACTExport,
	OpenExportDir,
)


def register():
	for cls in classes:
		bpy.utils.register_class(cls)


def unregister():
	for cls in reversed(classes):
		bpy.utils.unregister_class(cls)