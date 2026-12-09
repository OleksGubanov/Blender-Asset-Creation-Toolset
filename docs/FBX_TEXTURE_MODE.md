# FBX Texture Mode

FBX only, under Export Tools > Custom Export Options (also available in ACT's default preferences).
This is an export feature, not a Unity importer or a shader conversion system.

| Mode | Blender FBX parameters | Result |
| --- | --- | --- |
| Reference Only (default) | path_mode=AUTO, embed_textures=False | Existing behavior; references original images |
| Copy Textures | path_mode=COPY, embed_textures=False | External image files in the stock exporter media folder, usually <name>.fbm |
| Embed Textures | path_mode=COPY, embed_textures=True | Recognized image files stored inside the FBX |

When Custom Export Options is off, ACT does not pass either argument and retains the original Blender defaults. The setting applies per file to all four export modes and all FBX target engine presets. OBJ and glTF are unchanged. Existing preferences missing the new setting use Reference Only. No external dependencies or custom copying.

Only images recognized and supported by the native exporter can be copied/embedded. Missing source files, unsaved/generated images, packed-image limitations and unsupported shader graphs remain subject to Blender behavior. ACT does not bake nodes, repack PBR maps, or guarantee Unity URP material reconstruction. Copy may duplicate textures across individual FBX media folders; embed increases file size. Shared image paths are preferable in production for reusable atlas materials.

## Validation

Run `python tests/test_fbx_texture_modes.py` for mocked operator argument tests. These do not verify actual FBX payloads. For Blender 5.3.1: use a saved PNG connected directly to Principled Base Color and an ordinary Normal Map; export the same scene in each mode, inspect paths/media folder/embedded content, move the FBX to a clean destination (including media folder for Copy), import in Unity and Blender and compare material assignments. For the integrated branch also test Preserve Shared Meshes on/off and nonzero Collection Instance Offset. Verify references with Custom Export Options off and unchanged OBJ/glTF exports. No Blender or Unity runtime validation has been performed for this feature.
