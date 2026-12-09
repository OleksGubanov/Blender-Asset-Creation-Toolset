# ACT - Preserve Shared Meshes (experimental)

## Goal and evidence

A level artist assembles floors of 200+ objects. Different texture/material variants such as `Wall_01_T1`, `Wall_01_T2` share a Blender Mesh ID. The client needs a fully visible FBX with separate named objects, transforms, geometry and effective materials, and intends to replace objects with Unity prefabs later. Empty-only exports, dropping visual variants, or generating separate geometry just for each material set are not acceptable. Do not alter the working scene or require different naming for material slots. Existing ACT scale, axes, naming, grouping and engine presets must remain intact.

Owner experiment in Blender 5.3.1 with FBX + Layers: four linked cubes (Data/Data, Object/Object, Object/Data, Data/Object) round-tripped to one mesh after removal of an additional unused slot. Before removal, the round trip showed two meshes. This is a user observation, not a measured count of Geometry records in the original FBX. The third slot was not referenced by polygons.

References:
- [FBX + Layers exporter](https://github.com/VinXR/Blender-FBX-Importer-Exporter-with-layers/blob/main/io_scene_fbx_layers/export_fbx_bin.py#L2683-L2724) compares slot equality signatures including unused/empty slots. The alternative exporter is a useful reference, not a runtime dependency.
- [Autodesk FbxLayerElementMaterial](https://help.autodesk.com/cloudhelp/2018/ENU/FBX-Developer-Help/cpp_ref/class_fbx_layer_element_material.html): material layer indices address materials on Model nodes.
- ACT 2025.2.1 master at `953646343fa81614f8c222f3fdf86527b6d2eeff`: all modes call `import_export/utils.py:export_fbx`. ACT's existing preparation may convert meshes, bake transforms, apply modifiers or join objects before that call. The older collection-instance-offset branch is separate.

## Chosen first implementation

Opt-in `Preserve Shared Meshes` checkbox for FBX. Default OFF while experimental. No dependency on the Layers add-on, no monkey-patching Blender modules, no Unity-specific import script required for the FBX itself. All, Parent and Collection use the same per-file post-export pass. Individual (One-to-One) exports have no shared geometry across files, so the option is hidden in that mode; Combine All Meshes intentionally changes the object/geometry structure and takes priority. OBJ/GLTF are unchanged.

1. Snapshot source object name -> (Mesh ID identity, exact original Mesh ID name) before ACT's temporary export preparation. Only originally shared mesh IDs are eligible. Names must map uniquely to actual exported Model nodes. Unmatched/ambiguous nodes (including some generated instances) are not guessed. Do not merge distinct original mesh IDs merely because geometry is identical.
2. For Unity's existing multi-user path, avoid converting an already prepared static shared mesh that has no modifiers/shape keys. Keep the existing rule not to bake rotation/scale on multi-user geometry. Other preparation paths retain ACT's existing settings.
3. Run the normal FBX exporter with the same arguments. Optimize the actual emitted binary FBX rather than guessing evaluated geometry equality from Blender's source ID.
4. Read only stock Blender binary FBX 7400/7500 with known footer. Keep raw property bytes; do not regenerate UVs/normals/tangents or reserialize arrays. Group static Geometry records by source identity and SHA-256 of full exported geometry contents (except Geometry ID/name). For standard material mapping, compare per-face index array or equivalent constant AllSame mapping. Do not compare material names or the unused tail of each Model's material connections. Different actual topology, positions, UVs, normals, attributes, material partitions, unsupported structures, deformers or other Geometry dependencies cannot be merged. Validate each Model's actual material connections and indices before sharing.
5. Keep one existing Geometry record per compatible group. Redirect only Geometry -> Model OO edges to it. Preserve all Model properties, transforms and ordered Material -> Model edges, including unused connected materials; do not deduplicate, remap or rename materials. Adjust Definitions counts. For a source group fully collapsed by an actual merge, restore the exact original Geometry name if it does not collide with another surviving Geometry; preserve intentional numeric suffixes. Split groups retain their emitted names. Preserve all other records. Rewrite offsets, sentinel and stock footer alignment to a sibling temporary file; parse and verify the rewritten tree before atomically replacing the exported file. On failure keep original FBX and report warning. The optimization itself never mutates bpy data; the surrounding legacy ACT export still uses its existing undo-based preparation.
6. Print a per-file report with geometry counts and skipped reasons, warn if recognized source groups still split. A successful no-op is not a guarantee of one mesh per source; an unmatched name may be skipped. No background handlers, scene storage, network requests or paid CI.

## Edge cases and expected behavior

| Case | First-pass expected result |
|---|---|
| All Data, all Object, mixed Data/Object; same used indices | One Geometry per source group, all materials unchanged |
| Empty unused third slot | Same geometry if native exporter emitted compatible material indices |
| Populated unused third slot | Same geometry if emitted per-face indices agree; keep the existing unused material connection |
| AllSame versus constant ByPolygon indices | Merge if all other Geometry bytes agree |
| Unused gap shifts exported used indices | Keep separate if index vectors differ; explicit later remapping design |
| Repeated material in one object collapses two used slots | Keep separate if per-face partitions differ, report split; cannot silently change visual assignments |
| Used slot has no material | Native exporter's existing fallback is preserved; no new material is invented; compare emitted data, not promise faithful Blender-to-FBX material conversion |
| All objects have no materials | Merge only if equal geometry and no material connections |
| Different evaluated modifiers, baked rotation/scale, vertex attributes | Keep different geometry; never override requested transforms or modifiers |
| Shape keys, skin/deformer, extra Geometry links | Skip dependent geometry; no graph surgery on animation/rig data |
| Individual / separate Parent or Collection files | No shared FBX record across files |
| Combine | Existing ACT behavior; no optimization |
| Unknown format/footer, failed verification, IO error | Original file preserved, warning |

This approach fixes unnecessary duplication **after** export; it does not prevent the native exporter from generating temporary duplicate buffers or the first large file, and reads the FBX into memory (twice during validation). It is a conservative prototype, not a promise of zero extra Geometry in every conceivable scene. It also does not deduplicate compressed arrays of different encodings outside the recognized material layer, even if their decoded values are equal. If the stock exporter already lost a material assignment, the postprocessor cannot reconstruct it. Future optimization could directly patch the upstream exporter to allocate per-Model material slots with a common canonical index map; this would be more efficient and could deal with more layouts, but requires careful handling of repeated material connections/importer collapsing, dependency graphs and version maintenance. A material alias approach requires explicit client approval and actual Unity testing. Do not silently create extra materials or geometry solely to report success.

## Validation before release

- Python unit fixtures (7400/7500) include four assignments, empty/filled unused slots, AllSame, repeated partition, distinct geometry, distinct original source, unknown Model, dependency, invalid index, no materials, atomic failure, no-op/idempotence, original source capture. The initial 15 unit tests passed locally; three additional naming tests cover exact UTF-8 names with intentional suffixes, conflicts and split groups. Re-run the expanded suite before release. These are synthetic binary files, not actual exported scenes or SDK conformance evidence.
- Real Blender 5.3.1, 5.2 and chosen supported LTS: run `tests/blender_smoke_fbx_shared_meshes.py` from repository root using Blender in background with `--factory-startup --python-exit-code 1 --python ...`. Then exercise ACT UI (All/Parent/Collection/Individual, Unity/Unreal, combine, material removal, triangulation, rotations and nonuniform/negative scale). Verify original scene data, selection, materials and transforms after ACT undo. Compare with the option off. Confirm legacy offset branch remains untouched.
- Unity project: import original and optimized FBX, compare GameObject names, hierarchy, transforms, mesh topology/UVs/normals/submesh mapping, MeshFilter.sharedMesh reference identity, MeshRenderer.sharedMaterials order and visual result. Test both material import/remap workflows and repeated FBX reimports. Do not claim Unity preservation from Blender round-trip alone.
- Test 240 floor modules with 20 source meshes and multiple material variants; measure actual file size, record counts, export/optimization time and peak RAM. Assess whether direct upstream integration is justified.
- No real Blender or Unity runtime was available for this implementation. Keep default off and do not merge/release until real tests pass.

## Naming and first manual test

Owner reported a successful All-to-One export in Blender 5.3.1: ACT removed three duplicate mesh records and the four reimported objects displayed one shared Mesh ID and distinct effective materials. The imported Mesh ID appeared with a .001 suffix. The screenshots do not establish whether the suffix was stored in the FBX or introduced by the importer due to an existing datablock. The naming fix preserves the exact source name in the FBX when a complete merge occurs without a surviving-name collision. Import into a clean file with no existing Mesh ID of that name to verify; ACT must not purge or rename existing data in the working scene. The remaining runtime and Unity validation is still required.
