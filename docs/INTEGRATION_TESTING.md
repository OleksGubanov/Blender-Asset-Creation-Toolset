# Personal ACT integration test branch

Combined experimental features, each independently toggleable:
- Collection Instance Offset (feature/collection-instance-offset at 179a3109592629ecbd202cf8c9bb26e8554c1bab)
- Preserve Shared Meshes (feature/fbx-shared-mesh-materials at 9a0aae962482c3fafdd7ec807bfa8570449aa9d5)
- FBX Texture Mode (feature/fbx-texture-export at 30a293f9f25f17ce4058320e9a5433825cc43b72)

The FBX export call returns its actual operator status; optional shared-mesh statistics travel separately. This avoids interpreting a statistics dictionary as a Blender operator status when exporting with Collection Instance Offset. The offset helper runs the same export path and always restores temporary translations. Both options are off by default; the texture mode defaults to Reference Only. One-to-One hides Preserve Shared Meshes in both the panel and preferences, and Combine disables it.

Test matrix: All-to-One, By Parent, By Collection, One-to-One; each texture mode; Shared Meshes off/on when available; By Collection with zero and nonzero instance offset, with and without Combine. Confirm original scene data and transforms restored. Check real FBX Geometry and material assignments and verify embedded Video Content and external Texture/Video references unchanged by postprocessing. Embedded data increases postprocessor peak RAM. Test Unity import with standalone textures and embedded images. Test OBJ/glTF offset and baseline behavior. The individual feature branches and master remain independent. This branch is for integration testing, not a release.

Prior owner tests in Blender 5.3.1 and Unity 6.3 LTS: shared meshes and independent source IDs worked on cube variants and real wall modules; additional populated unused slots caused a Blender C++ importer material override loss while Unity retained the used material and the Python importer expanded the shared mesh's slots. No automatic claim of full acceptance. The full integration matrix has not been run in Blender or Unity.

## Closed Normal Map metadata experiment

The owner validated embedded image extraction on real wall modules in Blender 5.3.1 and Unity 6.3 LTS. Marking six normal textures with TextureTypeUse=5 did not change Unity's observed Texture Type (Default, sRGB enabled). ACT also reported seven geometry records reduced to one with no split groups. The temporary writer override has been removed; the prior implementation of all three features is restored. See FBX_TEXTURE_MODE.md for the manual results and remaining limitations.

## Object transform reset

Fourth independent feature (feature/export-reset-transforms at 0f5bbeb25bc9d5c712fb57392cd4f011f92a55de). Reset is available only in All-to-One and By Parent; Combine disables it. Default off; per-channel root reset before preparation, retaining engine-axis correction. Collection Instance Offset and One-to-One are unaffected. Seven mock unit tests of the shared helper passed; the full Blender/Unity integration remains to be checked. See EXPORT_RESET.md.
