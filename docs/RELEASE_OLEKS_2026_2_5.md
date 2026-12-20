# ACT Oleks Fork 2026.2.5

[Download the Blender installer](https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/releases/download/oleks-act-2026.2.5/Oleks_ACT_2026.2.5.zip). In Blender, choose **Edit > Preferences > Add-ons > Install from Disk** and select the ZIP. The extension ID and existing preferences are preserved. The version year has changed to 2026.

## Geometry Nodes

**Combine Instances** is on by default. ACT reads the output of the whole modifier stack. You can change this setting in Export Tools or in the add-on's default settings.

| Combine All Meshes | Combine Instances | Preserve Shared Meshes | Result for a generator with eight identical instances |
|---|---|---|---|
| On | Forced on | Inactive | One mesh for the entire export group |
| Off | On | Off or on | One mesh for this generator |
| Off | Off | Off | Eight mesh objects with independent geometry |
| Off | Off | On | Eight objects sharing compatible geometry within one FBX |

- The last two rows keep an Empty at the generator's origin when it produces only instances. If the graph also outputs mesh geometry, that mesh stays on the generator. The instances become its children.
- A **Realize Instances** node in the source graph can already have converted some or all instances into mesh geometry. ACT preserves those results. It only splits instances still present at the output.
- **One-to-One** writes one file per selected source, including its generated pieces. It ignores a saved **Combine All Meshes** value. Changing modes restores the saved choices.
- **Preserve Shared Meshes** applies to FBX. Applying different transforms, modifiers or material partitions can require separate meshes. Blender objects with a shared source mesh are evaluated independently whenever modifiers could change the result.
- **By Parent** includes each selected root's descendants before evaluation. A referenced cutter, mirror target or Object Info source is exported only if it belongs to the requested group.

## Safety and compatibility

ACT evaluates static meshes in the original view layer at the current frame, then builds isolated copies for transforms, material removal, triangulation and joining. The Mirror fix from 2025.2.4 is included. The source objects keep their names, parents, mesh links and modifier stacks. Global Undo can be disabled.

File names are checked across the batch. ACT stages each output beside its destination and replaces the destination files only after all writers have finished. A rejected configuration or failed writer leaves previous exports in place.

- Use Blender 5.3 for live Geometry Nodes instances. On older Blender versions that lack the instance API, add **Realize Instances** before export.
- ACT stops on ambiguous collection membership, hidden group members, singular transforms, conflicting axes and unsupported geometry components. Match viewport and render visibility for enabled modifiers. Convert procedural non-mesh output or realize unsupported instance attributes in the graph before retrying.
- A Blender **Collection Instance** Empty follows the Unity **By Collection** material repair path. Enable Preserve Shared Meshes and disable Apply Rotation, Apply Scale, Combine All Meshes, Triangulate and Delete All Materials.
- The bundled ACT FBX writer targets static Unity assets in Blender 5.3. Use Blender FBX for Unreal or custom axes and scale. Rigs, animation, constraints and shape keys require the native Blender FBX or GLTF **All-to-One** path with Apply, Combine All, Preserve, Delete and Triangulate off. Export procedural assets separately from rigs.
- Duplicate verification now distinguishes two different RNA structures at the same address. This fixes a false recursion warning when comparing image nodes with color ramps. The comparison still checks socket availability and ramp values.

## Verification

Blender 5.3.1 background tests cover both FBX exporters, OBJ and GLB, all four grouping modes, rotated and scaled hierarchies, collection offsets, Array, Mirror, Boolean, linked meshes, materials, shape keys, failed writes and scene restoration. The [instance tests](../tests/blender_smoke_instances.py) compare reimported coordinates with Blender's own Realize Instances output for the built-in Array asset and Object Info in Original and Relative space. The [export mode tests](../tests/blender_smoke_export_modes.py) include a failed second file in a batch.

These tests use generated scenes. Unity and Unreal Editor imports and the original monorail project were outside the test environment.
