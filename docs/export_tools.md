[<< Return to README](../README.md#documentation)

# Export Tools

Batch Export Selected Objects to OBJ/FBX/GLTF for Unity, UE or Godot. 

<img src="./images/ui/export_tools_panel.png" width="300">

## Export Mode

<img src="./images/ui/export_tools_mode.png" width="300">

* **By Parent** - Batch Objects by Parent (Each parent with children -> separate files)
* **All-to-One** - Export All Selected Object into One file
* **One-to-One** - Export Each Object into Individual file
* **By Collection** groups the selection by collection. Each selected object must belong to one collection in the scene.

## Geometry Nodes and linked meshes

**Combine Instances** is enabled by default. Turn it off to export remaining Geometry Nodes instances as separate objects. **Preserve Shared Meshes** lets compatible copies use one FBX geometry record, including copies inside one **One-to-One** file. **Combine All Meshes** forces a joined group and temporarily disables both choices. The saved choices return when you turn it off.

See the [option table and supported configurations](RELEASE_OLEKS_2026_2_5.md).

### Use Collection Instance Offset

Available only in **By Collection** export mode (FBX, OBJ and glTF). Disabled by default to preserve existing ACT behavior.

1. Set the collection's reference point in **Collection Properties > Instancing > Instance Offset** (X, Y, Z).
2. Select the objects to export.
3. In ACT Export Tools, choose **By Collection** and enable **Use Collection Instance Offset**.
4. Export using your usual format and target engine settings.

Each export batch is translated by the negative of its collection's Instance Offset in Blender world space, before export axis and scale conversion. For example, an object at (10, 2, 0) in a collection with offset (10, 0, 0) is exported at (0, 2, 0), in Blender coordinates before format conversion.

* **Combine All Meshes off:** individual object origins and relative positions are retained.
* **Combine All Meshes on:** the joined mesh's origin is set to the collection reference point and translated to the export origin.
* A zero offset or a disabled option uses the original positioning behavior.
* ACT applies the offset to the temporary export group once. Source objects keep their original transforms.

The default value can be set in **Preferences > Add-ons > ACT > Default Settings > Export Tools** (choose By Collection). Use **Copy Default Settings To Current Session** to apply it to the current scene. **Reset Preferences** restores the default value (off).


## Target Engine (for FBX)

You can export FBX for Unity or Unreal Engine.

<img src="./images/ui/export_tools_target.png" width="300">

### Export Algorithms for Unity

ACT has two different algorithms for export FBXs to Unity: ***"Unity"*** and ***"Unity (Pre-Rotated)"***.
s
#### "Unity" Export Profile

This profile supports Objects with Linked Data, more accurate for rigs, animations, angles and axis. ***But this export profile requires additional steps with models in Unity.*** You have to enable in model import settings option "Bake Axis Conversion".

<img src="./images/ui/export_tools_unity_bake_axis.png" width="450">

#### "Unity (Pre-Rotated)" Export Profile

With Apply Rotation enabled, ACT pre-rotates static geometry for Unity. Compatible linked meshes can still share geometry. See the table below for the importer setting.

### FBX Exporter (Oleks fork)

The new dropdown selects **Blender FBX** (original writer, default) or **ACT FBX** (private experimental writer). The original presets retain their separate preparation rules. ACT FBX supports Blender 5.3 static Mesh/Empty Unity export only; choose Blender FBX for Unreal, rigs/animation or custom axes/scale.

| Writer | Unity preset | Unity Model Importer: Bake Axis Conversion |
|---|---|---|
| Blender FBX | Unity | On |
| Blender FBX | Unity (Pre-Rotated) | Off (legacy preparation) |
| ACT FBX | Unity | Off (writer bakes axis basis) |
| ACT FBX | Unity (Pre-Rotated) | Off (legacy preparation; writer does not bake again) |

With ACT FBX selected, **Clean Transforms** optionally reconstructs eligible local transforms in float64 and removes small deviations near the position/rotation/scale grids. It does not modify source mesh data or force arbitrary coordinates to a grid. The tolerance is not a promise of exact floating-point arithmetic after import. Preserve Shared Meshes and Collection Instance Offset remain separate opt-in options. See the [2026.2.5 release notes](RELEASE_OLEKS_2026_2_5.md).
