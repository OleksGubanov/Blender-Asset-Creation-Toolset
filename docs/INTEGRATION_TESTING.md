> Historical test notes. The [2026.2.5 export guide](RELEASE_OLEKS_2026_2_5.md) describes current behavior and limits.

# Personal ACT working build

> **Latest checkpoint (2026-12-09): [WORKING_BUILD_CHECKPOINT.md](WORKING_BUILD_CHECKPOINT.md).** The tested personal build now includes three scoped Sync Instance Names operators in addition to the two export options. The owner verified the integrated Repair path and Selected/Scene renaming with 37 objects and four final Geometry records. The sections below preserve earlier integration history; use the checkpoint for current status and future upstream PR preparation.

## Approved scope (2026-12-09)

Only two independent additions to original ACT remain in this integration branch:
- Collection Instance Offset (feature/collection-instance-offset at 179a3109592629ecbd202cf8c9bb26e8554c1bab).
- Preserve Shared Meshes (feature/fbx-shared-mesh-materials at 24af0f58c47649876f675da671d30913e0f12584).

Both default to off. One-to-One hides Preserve Shared Meshes; Combine disables it. The FBX operator returns its actual status separately from optional mesh optimization reports. The collection offset helper restores temporary translations. The integration report variable is initialized even when optimization is disabled.

FBX Texture Export and Reset Location are withdrawn from this working build: UI, properties, defaults, helper code, feature-only tests and feature-only documentation are removed. The original FBX texture path behavior and Apply logic are retained. The independent feature/fbx-texture-export and feature/export-reset-transforms branches and their history remain available as frozen experiments. Older saved JSON keys are ignored by the existing preferences loader. Master, Collection Instance Offset and the frozen texture/reset feature branches are unchanged.

## Confirmed workflow

- Marmoset baking: By Collection with Collection Instance Offset.
- Individual Unity modules: One-to-One and native ACT Apply options.
- Unity floor/assembly layout: By Collection, Unity target (not Pre-Rotated), Apply Rotation and Scale off, Collection Instance Offset and Preserve Shared Meshes on, Combine off; Unity Model Importer Bake Axis Conversion on. Owner reported successful linked-object export. Preserve pivot/orientation correspondence when replacing layout nodes with final prefabs.
- Textures and final Unity materials are managed separately from FBX.
- On Unity 6.3 LTS, some imported model sub-object thumbnails were blank; standalone prefabs created after unpacking had normal previews.
- Collection Instances: direct FBX Material -> Model repair is now integrated under Preserve Shared Meshes for the tested static Unity / By Collection configuration. The owner confirmed 37 correct material assignments and 4 final meshes after revising the source asset pipeline. See FBX_SHARED_MESHES.md for scope and safeguards.

## Validation and remaining checks

Earlier tests in Blender 5.3.1 / Unity 6.3 LTS showed shared geometry and individual materials on cubes and real wall modules (seven geometry records reduced to one). Populated unused material slots can lead to different Blender importer behavior. The full runtime matrix is not certified. Verify ordinary FBX exports with both options off, each option independently, both together, Unity axis conversion, OBJ/glTF collection offset, scene restoration and the separate module/prefab orientation match.

The experimental Normal Map TextureTypeUse hook was already reverted before this cleanup; Unity did not change the extracted normal PNG's Texture Type. See the frozen texture feature branch for its test history.

## Final working build: integrated Repair

The previously tested direct material repair replaces the experimental Realize approach. There are still only two added UI options: Collection Instance Offset and Preserve Shared Meshes. Repair is an internal step of Preserve, not a new checkbox. With Preserve off no material snapshot or post-pass runs. The original strict optimizer, Apply, axis handling, offset and other engine/format behavior are unchanged. The separate shared-mesh feature branch receives the same repair modules without a dependency on Offset. The experimental branch remains frozen at 72ead626970f6e4237f19b05077eb8eac70aae43. Master and the abandoned texture/reset branches are untouched. Fourteen automated tests passed on the new repair modules with the full unchanged FBX parser; owner runtime verification of this exact integrated commit remains pending. See FBX_SHARED_MESHES.md for tested scope and failure behavior.
