# ACT private FBX writer

Modified in the OleksGubanov ACT fork, 2026-12-11. This is a private, unofficial adaptation, not a separate Blender Foundation release or endorsement. Original attribution is preserved.

Source: Blender Foundation, Blender 5.3 release branch.
Pinned upstream commit: 6dba84d904e6d8ed72ba6c96396bd0417bf821b5
Source directory: https://github.com/blender/blender/tree/6dba84d904e6d8ed72ba6c96396bd0417bf821b5/scripts/addons_core/io_scene_fbx/

The five writer modules retain their original copyright and SPDX GPL-2.0-or-later notices.
The combined fork is distributed under GPL-3.0-or-later; see the repository and package LICENSE and bundled COPYING.txt (GPLv3). The original upstream GPLv2 text is also included as COPYING.GPL-2.0.txt. The upstream SPDX notices and their original or-later permissions remain intact.

Local modifications:
- 2026.2.5 adjusts the material slot warning in export_fbx_bin.py. Repeated registrations of the same material at the same index are valid for shared instances.
- fbx_utils.py: replace recursive parent-basis compensation in ObjectWrapper.fbx_object_matrix with direct global_matrix multiplication.
- __init__.py: retain only upstream bl_info and copyright/license notices. No Blender operator registration.
- export_fbx_bin.py and fbx_utils.py: optional static Model local TRS cleanup, in double precision immediately before serialization.
- clean_transforms.py: independent ACT numerical cleanup helper; no mesh edits.
- hierarchy_precision.py: recover static object local transforms from parent inverse and basis using float64; validated world-space consistency, separate instance fallback. export_fbx_bin.py preserves float64 translation through serialization and optionally logs written TRS.

Original upstream Git blob IDs:
- fbx_utils.py: 3880bc7f9f9acfe8e4113713e4322743f2462bac
- export_fbx_bin.py: 0a496ca09c92e61e8c20b5d04e0ffdf9ec7d9e49
- encode_bin.py: f15fd9f3fa592e85a8f727b37d5745aeec51bada
- data_types.py: 328ba3a9c27f3f7fb2ab7b12e88cc7ee10505c61
- fbx_utils_threading.py: e4bc1ed6e6bb58eb80590f90131404af30224d71
- __init__.py: 7c6633e2e97609e39602b8e63070e4d5d44aa75d

No installed Blender files are modified.
