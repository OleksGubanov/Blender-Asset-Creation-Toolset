# ACT Oleks Fork 2025.2.4

## Fixed

When a mesh used a second selected mesh as its **Mirror Object**, exporting that reference first could turn a sideways reflection into a vertical one. This affected **Unity (Pre-Rotated)** with **Apply Rotation** enabled, even when **Combine All Meshes** was off.

ACT now applies modifiers across the selection before applying export transforms. Meshes are joined afterwards if requested. You can keep your export settings and leave the original modifier stack in place.

## Installation

Download [Oleks_ACT_2025.2.4.zip](https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/raw/refs/tags/oleks-act-2025.2.4/release/Oleks_ACT_2025.2.4.zip). In Blender, open **Edit > Preferences > Add-ons > Install from Disk** and select the ZIP. The extension ID, preferences and default exporter are unchanged from [2025.2.3](https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/releases/tag/oleks-act-2025.2.3).

## Verification

The [Blender regression test](../tests/blender_smoke_mirror_export.py) exports a mesh with Array and Mirror using ACT FBX, reimports the FBX and compares world-space vertex positions. It reproduced the error on 2025.2.3 and passed on 2025.2.4 in Blender 5.3.1 with both object orders and both settings for Combine All Meshes. Unity was not tested for this patch.

The existing material comparison test in `test_duplicate_verifier.py` fails on both versions under the Blender 5.3.1 Python module. This patch leaves duplicate detection unchanged.
