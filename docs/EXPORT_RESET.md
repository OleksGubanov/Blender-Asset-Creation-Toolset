# Reset transforms on export

## Scope

A Reset block with Rotation, Scale and Location buttons, matching the Apply block, is shown only for All-to-One and By Parent. All switches default to off. They are also available in ACT preferences and saved with the existing settings system. One-to-One and By Collection ignore saved Reset switches, including Collection Instance Offset in the personal integration branch.

Reset is disabled when Combine All Meshes is enabled. The initial implementation targets static objects/assemblies, not animated or constrained roots. Incomplete parent selections are rejected rather than flattening a hierarchy. In By Parent, select the root; the existing ACT export selection logic still determines which descendants are included.

## Semantics

Reset acts on object transform channels (including corresponding Delta Transforms) before ACT's normal preparation/evaluation and baking. All-to-One resets every selected independent root. By Parent resets each selected top-level parent while preserving its children's relative arrangement. Location -> (0,0,0); Rotation -> identity in the object's rotation mode; Scale -> (1,1,1).

A Reset component takes precedence over applying the original root component; the corresponding Apply control is disabled while Reset is active, without changing its stored setting. Existing Apply behavior for child objects and existing FBX engine-axis correction are retained. In particular the existing pre-rotation correction still follows the stored Apply Rotation setting, so changing the coordinate convention is not part of Reset. FBX/GLTF transforms as displayed by an importer depend on the target coordinate conversion. OBJ stores transformed vertex positions rather than separate object transforms.

Reset does not itself copy, write or transform Mesh Data. Existing ACT preprocessing and the native exporter can still create temporary meshes or split geometry (modifiers, axis conversion, material-slot layouts and unreset Apply components). In the integrated branch, Preserve Shared Meshes remains the mechanism that recovers compatible shared geometry. Transform-dependent modifiers/constraints may evaluate differently once roots are reset. Root animation/active constraints and non-editable linked roots are rejected; more complex child constraints need runtime testing.

The scene is restored using ACT's existing undo workflow. Reset requires Global Undo; a reset-enabled export error/cancellation takes the undo recovery path. Exports already written before a later failure are not removed.

## Validation

Seven pure Python unit tests cover effective mode flags, linked data identity, rotation representations and delta transforms, partial resets, parent/child behavior, no-op and rejection of unsupported roots. They use mock objects, not Blender.

Runtime acceptance matrix:
- All-to-One: several linked mesh variants with different positions, rotations, scales and object materials. Export with all resets; compare names, materials, meshes, geometry and transforms. Reimport into a clean file and Unity. In the integrated branch, test Preserve Shared Meshes ON and OFF.
- Check each reset separately, all switches off, and the existing Apply settings/engine presets (Unity, Unity Pre-Rotated and Unreal).
- By Parent: root mesh and Empty with rotated/scaled/translated children; preserve assembly arrangement and local geometry; test several roots exported separately.
- Verify source object transforms, deltas, data links and selections after export and after intentional failure.
- Verify One-to-One, By Collection, Combine All Meshes and Collection Instance Offset behave as before even with stored Reset switches enabled.
- Verify preferences persistence and defaults, FBX texture modes, OBJ/glTF as applicable.
