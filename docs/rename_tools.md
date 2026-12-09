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

## Sync Instance Names (All File)

In Object Mode, open 3D View > N > ACT > Renaming Tools and press **Sync Instance Names**, or search for that action with F3. No selection is required. The action uses the name of each local Collection Instance's actual source collection, not its previous object name. It scans all object datablocks in the current blend file (including hidden and other-scene objects), not external blend files. Already matching names and their existing numeric suffixes are preserved. Incorrect names receive the first available collection name or .001, .002, etc., accounting for names of all objects. The two-phase rename also handles swapped names. Linked objects and library overrides are skipped. Only instance object names are changed; collections, meshes, materials and transforms are not edited. Undo is supported via the registered operator; external references to old object names (such as Unity prefab mappings) are not automatically updated. If Blender refuses an exact name, the helper attempts to restore the original names and reports an error.

The six pure-Python tests in tests/test_instance_names.py cover global collisions, unchanged names, idempotence, swapped names, linked/override exclusions, literal collection names, suffixes above .999 and rollback on name truncation. The Blender UI/undo still requires a runtime smoke test. This tool is independent of export and does not run automatically.
