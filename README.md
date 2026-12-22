# Blender Addon: ACT: Game Asset Creation Toolset

> **Unofficial OleksGubanov fork — 2026.2.5 (2026-12-20).** Based on ACT 2025.2.1 by Ivan Vostrikov and contributors. Not an official ACT or Blender Foundation release. The original project remains [mrven/Blender-Asset-Creation-Toolset](https://github.com/mrven/Blender-Asset-Creation-Toolset).

## Rotation and axis conversion test branch

[Install the experimental ZIP](release/test/Oleks_ACT_2026.2.6-test.1.zip) via **Preferences → Add-ons → Install from Disk**.

For a wall facing backwards in the working scene, choose **One-to-One**, **FBX**, **Unity**, **ACT**, **Object Rotation → Clear** and enable **Axis Conversion**. Enable **Apply Location** to export at the origin. With this ACT Unity preset leave Bake Axis Conversion off in Unity.

| Object Rotation | Static export behavior |
| --- | --- |
| Keep | Preserve rotation on the exported transform when the format supports it. |
| Apply | Bake rotation into geometry. This matches the previous Apply Rotation option. |
| Clear | Discard each export root's rotation around its own origin before axis conversion. Descendants keep their local arrangement. |

**Axis Conversion** is independent of Object Rotation. Leave it on to use the engine preset, supported custom axes or glTF Y-up. Turning it off keeps Blender axes (+Y forward, Z up) and keeps the format's unit settings. A Z-up GLB can appear tilted in a viewer expecting glTF Y-up. OBJ stores final vertex positions for both Keep and Apply.

One-to-One treats each selected object as a root. By Parent resets the assembly root. By Collection and All-to-One clear each top-level member separately, including when combining meshes. Geometry Nodes instances retain their internal transforms. Modifiers are evaluated in the working scene before the reset. For rigs, animation, constraints and shape keys use the supported native route with Keep. Existing scenes retain their previous Apply or Keep setting and default to axis conversion on.

Run the regression with `blender -b --factory-startup --python-exit-code 1 -P tests/blender_smoke_rotation_axes.py`. The test extension replaces the stable extension under the same ID. The download below is the stable build.

## Fork release

- [Download Oleks_ACT_2026.2.5.zip](https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/releases/download/oleks-act-2026.2.5/Oleks_ACT_2026.2.5.zip) and select it in Blender under **Edit > Preferences > Add-ons > Install from Disk**.
- **Combine Instances** bakes Geometry Nodes instances per object by default. Turn it off for separate objects and enable **Preserve Shared Meshes** for compatible FBX geometry. **Combine All Meshes** takes priority.
- Static export uses isolated copies and works with Global Undo disabled. **By Parent** now includes unselected descendants in modifier evaluation.
- [Release notes, option table and limitations](docs/RELEASE_OLEKS_2026_2_5.md) · [Export Tools](docs/export_tools.md) · [Previous mirror fix](docs/RELEASE_OLEKS_2025_2_4.md).
- [License and attribution notices](act_2025_2_1/NOTICE.md) · [GPL license](LICENSE) · [Bundled FBX provenance](act_2025_2_1/import_export/act_fbx/UPSTREAM.md).
- FBX, GLB and OBJ export and reimport were tested in Blender 5.3.1. Blender FBX remains the default. ACT FBX and Clean Transforms are opt-in. Per-object transform logging is off by default.

Report fork-specific bugs in this fork. The original project links, credits and documentation below are retained for attribution and upstream reference.

![Header](./docs/images/promo/cover.png)

**ACT** is Many Tools for Game Asset Creation (Batch Export FBXs/GLTF for Unity/UE/Godot, Origin Aligment Tool, Renaming, UV Tools, Low-Poly Art workflow tools, etc.) for Blender.

## Original ACT downloads (upstream, not this fork)
* ***[(2025.2) Blender 4.2+ (from Blender Extensions)](https://extensions.blender.org/add-ons/act-game-asset-creation-toolset/)***
* ***[(2025.2) Blender 3.0++ (even 5.0+)](https://github.com/mrven/Blender-Asset-Creation-Toolset/raw/master/release/act_2025_2_1.zip)***
* ***[(3.1.5) Blender 2.9+](https://github.com/mrven/Blender-Asset-Creation-Toolset/raw/master/release/Asset_Creation_Toolset_3_1_5_290.zip)***
* ***[(3.1.2) Blender 2.83+](https://github.com/mrven/Blender-Asset-Creation-Toolset/raw/master/release/Asset_Creation_Toolset_3_1_2_283.zip)***
* ***[(2.4.1) Blender 2.79](https://github.com/mrven/Blender-Asset-Creation-Toolset/raw/master/release/Asset_Creation_Toolset_2_4_1_279.zip)***

To support the original ACT author:
* ***[Superhive](https://superhivemarket.com/products/act)***
* ***[Gumroad](https://mrven.gumroad.com/l/hPXIh)***

## What's new in ACT 2025?

#### New

* Unified Zip for Blender 3.0 - 5.0 and higher
* Default Settings in Preferences for addon properties
* Added Export Axes Tooltips for Unity/Unreal Target Engine
* Added Support panel
* Add/Remove LOD to Name
* Assign Seams from UV
* Export Tool: Custom Scale and Axes for FBX/OBJs
* Cleanup Duplicated Materials
* Select Objects with Negative Scale
* Cleanup Empties
* Dissolve Checker Loops
* Collapse Checker Edges

#### Changed

* Export Tools: Scale for models in Unity is 1 for Unity FBX
* Export Tools: Rename Unity (Legacy) Target to Unity (Pre-Rotated)
* Export Tools: Export modes is reordered
* Rename UV: Set Default name for UV when "Name" Field is empty

#### Fix

* Palette Bake: Error for Palette baking
* Export Tools: "Open Folder" button on MacOS 
* Weight Paint: Brush invert for Mix blend
* Preferences: Geometry panel category change is not working
* Addon error for Cycles panel register/unregister
* Clear Custom Normals apply on meshes with custom normal data only

[See full CHANGELOG](CHANGELOG.md#act-202520)

## Documentation

[Install Addon](./docs/install_addon.md)

[Support Panel](./docs/support_panel.md)

[Export Tools](./docs/export_tools.md)

[Origin Tools](./docs/origin_tools.md)

[Renaming Tools](./docs/rename_tools.md)

[UV Tools](./docs/uv_tools.md)

[Material/Texture Tools](./docs/material_tools.md)

[Geometry Tools](./docs/geometry_tools.md)

[Other Tools](./docs/other_tools.md)

[Addon Preferences](./docs/preferences.md)

[How to report a bug?](./docs/bug_report.md)

## Features Overview

![Export](./docs/images/promo/export_tools.png)

![Origin](./docs/images/promo/origin_tools.png)

![Rename](./docs/images/promo/renaming_tools.png)

![UV](./docs/images/promo/uv_tools.png)

![Material](./docs/images/promo/material_tools.png)

![Geometry](./docs/images/promo/geometry_tools.png)

![Other](./docs/images/promo/other_tools.png)