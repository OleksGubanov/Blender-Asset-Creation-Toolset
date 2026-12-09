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

## Experimental Normal Map metadata (update 2)

The owner confirmed Embed Textures with Preserve Shared Meshes on real wall modules in Unity 6.3: extracting the textures restored the color maps, but Normal map Texture Type needed manual correction. This experiment targets that remaining step.

For Copy Textures and Embed Textures only, ACT now writes the standard Autodesk FBX TextureTypeUse enum value 5 (Bump / Normal Map) on each Texture whose actual FBX material connection is NormalMap. The stock Blender 5.3 exporter supplies a Standard (0) texture template and does not override it for normals. ACT uses a scoped in-memory hook around the legacy texture writer before serialization; no second FBX read/write, no filename heuristics, no changes to pixel bytes, video, material connections or geometry. An existing 0 is replaced, 5 is left unchanged; other explicit types or unexpected layouts are skipped. The original writer is restored even on export errors. If the legacy writer cannot be found, standard export continues with a console diagnostic. Reference Only, Custom Export Options off, OBJ and glTF retain their previous behavior.

This metadata is not a Unity .meta file. Unity may ignore it when choosing TextureImporter.textureType; it is an experiment, not a confirmed Unity fix. Compare pre-update and updated exports for Copy and Embed in fresh directories without old image .meta files. For Embed, first extract the images; then check Texture Type and material Normal Map assignment without clicking Fix Now or changing the texture manually. Check the Blender console for [ACT FBX Texture Metadata] NormalMap: marked/already_marked/skipped. Re-test the other maps and shared geometry. If Unity still chooses Default, investigate the Unity importer rather than adding speculative flags.

Tests in tests/test_fbx_texture_modes.py include mocked encoder records, connection-based detection, no duplicate property, fallback, restoration on failure and unchanged reference/default mode. They do not establish Unity runtime behavior.
