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

Run `python tests/test_fbx_texture_modes.py` for mocked operator argument tests. These do not verify actual FBX payloads. For Blender 5.3.1: use a saved PNG connected directly to Principled Base Color and an ordinary Normal Map; export the same scene in each mode, inspect paths/media folder/embedded content, move the FBX to a clean destination (including media folder for Copy), import in Unity and Blender and compare material assignments. For the integrated branch also test Preserve Shared Meshes on/off and nonzero Collection Instance Offset. Verify references with Custom Export Options off and unchanged OBJ/glTF exports. See the manual validation below; the full matrix has not been run.

## Manual validation and closed experiment (2026-12-09)

Blender 5.3.1 / Unity 6.3 LTS (6000.3.12f1), real wall modules:
- Embed Textures: FBX grew to about 9 MB, Unity Extract Textures recovered the images, and the visible wall material variants were restored. Normal map Texture Type still required manual configuration.
- Experimental TextureTypeUse=5: ACT logged marked=6, already_marked=0, skipped=0; nevertheless, Unity's extracted normal PNG was imported as Default with sRGB enabled. No independent final-FBX metadata inspection or clean-import metadata audit was performed. The change had no demonstrated benefit in this workflow.
- Preserve Shared Meshes in the integrated branch logged before=7, after=1, merged=6, renamed=1, split_groups=0. The FBX exporter's reported 0.1025 s excludes the subsequent mesh postprocessing.
- Decision: revert the temporary internal exporter hook and its experiment-specific tests, keep all three texture modes. Configure Normal Map type and linear data textures in Unity (manually or via import presets). Do not treat the experiment as a confirmed Unity fix. No changes to other feature branches.
- Reference Only remains the default. Copy Textures still needs a separate runtime acceptance test; general performance and all combined-mode permutations are not certified. Embed is optional, useful for portable/personal exports; production adoption is a separate workflow decision.
