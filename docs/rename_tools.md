[<< Return to README](../README.md#documentation)

# Renaming Tools

<img src="./images/ui/rename_tools_panel_1.png" width="300">

## Numbering Objects

Delete Blender's default numbering and add new numbering by Axis/Outliner order with pattern:
* xxx_1, xxx_10, xxx_100
* xxx_01, xxx_10, xxx_100
* xxx_001, xxx_010, xxx_100

## Add/Remove LOD to Name

Add/replace/remove postfix \_LOD\* with a selected LOD level.

## Add .L or .R suffix to Bones

<img src="./images/ui/rename_tools_panel_2.png" width="300">

Quick add suffix .L or .R to Selected Bones.

## Collection Instance Names

In Object Mode, open 3D View > N > ACT > Renaming Tools. The three separate operators are available via F3, and each can be added to Quick Favorites by right-clicking its button. Q opens Quick Favorites.

- **Sync Instances: Selected**: only selected local Collection Instances; disabled if none are selected. Never falls back to a wider scope.
- **Sync Instances: Scene**: all local Collection Instances belonging to the current scene, including hidden objects and objects excluded from the current View Layer.
- **Sync Instances: All File**: all local Collection Instances in the current blend file, including other scenes and objects outside scenes. The interactive command requests confirmation. Retains the previous global operator ID for existing shortcuts and Quick Favorites.

All three commands use the actual source collection name and reserve existing object names across the entire blend file, regardless of rename scope. Correct names and existing numeric suffixes are preserved. Incorrect names receive the first free collection name or .001, .002, etc. Names outside the chosen scope are not freed or changed. Shared objects that belong to multiple scenes are the same datablock; renaming one is visible in all those scenes. Linked objects and library overrides are skipped. Only the instance object names are changed; collections, geometry, materials and transforms are not edited. Undo is supported via the registered operators. External references to old names are not automatically updated. If Blender refuses an exact name, the helper attempts to restore the original names and reports an error.

Nine pure-Python tests in tests/test_instance_names.py passed, including selected/scene scope isolation, global collisions, empty selection, existing naming behavior and rollback. Real Blender UI, Quick Favorites and Undo require runtime verification. The tool does not run automatically and is independent of export.
