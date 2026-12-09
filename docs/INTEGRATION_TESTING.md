# Personal ACT working build

## Approved scope (2026-12-09)

Only two independent additions to original ACT remain in this integration branch:
- Collection Instance Offset (feature/collection-instance-offset at 179a3109592629ecbd202cf8c9bb26e8554c1bab).
- Preserve Shared Meshes (feature/fbx-shared-mesh-materials at 9a0aae962482c3fafdd7ec807bfa8570449aa9d5).

Both default to off. One-to-One hides Preserve Shared Meshes; Combine disables it. The FBX operator returns its actual status separately from optional mesh optimization reports. The collection offset helper restores temporary translations. The integration report variable is initialized even when optimization is disabled.

FBX Texture Export and Reset Location are withdrawn from this working build: UI, properties, defaults, helper code, feature-only tests and feature-only documentation are removed. The original FBX texture path behavior and Apply logic are retained. The independent feature/fbx-texture-export and feature/export-reset-transforms branches and their history remain available as frozen experiments. Older saved JSON keys are ignored by the existing preferences loader. The master and all independent feature branches are unchanged.

## Confirmed workflow

- Marmoset baking: By Collection with Collection Instance Offset.
- Individual Unity modules: One-to-One and native ACT Apply options.
- Unity floor/assembly layout: By Collection, Unity target (not Pre-Rotated), Apply Rotation and Scale off, Collection Instance Offset and Preserve Shared Meshes on, Combine off; Unity Model Importer Bake Axis Conversion on. Owner reported successful linked-object export. Preserve pivot/orientation correspondence when replacing layout nodes with final prefabs.
- Textures and final Unity materials are managed separately from FBX.
- On Unity 6.3 LTS, some imported model sub-object thumbnails were blank; standalone prefabs created after unpacking had normal previews.
- Collection Instances: geometry and hierarchy imported, but some repeated instances lacked assigned materials. Switching Preserve Shared Meshes and Bake Axis Conversion off did not help; Standard (Legacy) produced No Name material. Exact FBX connections have not yet been inspected; no collection-instance material fix is included.

## Validation and remaining checks

Earlier tests in Blender 5.3.1 / Unity 6.3 LTS showed shared geometry and individual materials on cubes and real wall modules (seven geometry records reduced to one). Populated unused material slots can lead to different Blender importer behavior. The full runtime matrix is not certified. Verify ordinary FBX exports with both options off, each option independently, both together, Unity axis conversion, OBJ/glTF collection offset, scene restoration and the separate module/prefab orientation match.

The experimental Normal Map TextureTypeUse hook was already reverted before this cleanup; Unity did not change the extracted normal PNG's Texture Type. See the frozen texture feature branch for its test history.
