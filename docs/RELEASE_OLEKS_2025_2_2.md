# Oleks ACT fork 2025.2.2 — 2026-12-11

Unofficial integrated fork based on ACT 2025.2.1. User-validated feature baseline: 9088258169bb7cde30d6b3c15bb2992cc1aa1889 (feature/fbx-pre-rotation-ui). Release packaging adds version metadata, fork identification, licensing notices and documentation; the validated FBX algorithm is not changed.

## Install
Download just the [act_2025_2_1 folder](https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/tree/release/oleks-act-2025.2.2/act_2025_2_1) as a ZIP (e.g. https://githubfolder.com/). Blender > Edit > Preferences > Add-ons > Install from Disk. No build, no extra dependencies beyond the supported Blender installation. Keep the shared extension ID for upgrade compatibility. This release is not intended to coexist with official ACT in the same installation.

## Included features
- By Collection: optional Use Collection Instance Offset.
- Preserve Shared Meshes: strict compatible geometry deduplication, preserving model transforms and material links. Collection Instance Material Repair in its documented static Unity scope.
- Sync Instance Names: Selected / Scene / All File.
- Optional ACT FBX writer, isolated from Blender's installed exporter, with corrected baked-axis hierarchy compensation.
- Clean Transforms: float64 local reconstruction for eligible static objects and tolerance-based rounding, with off-grid coordinates preserved.
- Independent Unity and Unity (Pre-Rotated) presets, compact selector and scene-local options plus persistent ACT preferences.
- Existing file-wide duplicate material and node-group cleanup improvements from the integrated base. These are inherited, not newly validated by the door-export test.

The experimental texture export, reset transforms and Data Block Users branches are not included.

## Defaults and workflow
Default writer: Blender FBX. Clean Transforms: off. Log FBX Transforms: off (both RNA and JSON defaults). Existing explicit preferences are retained; testers who enabled logging earlier should disable it once in Common Settings. Normal exporter summaries and warnings remain. Set preferred scene defaults in Default Settings > Export Tools. Existing .blend settings remain scene-local.
For the private ACT writer use Blender 5.3.x, static Mesh/Empty, Unity or Unity (Pre-Rotated), standard scale/axes; Unity Bake Axis Conversion OFF. Native Blender FBX Unity preset retains its usual Bake Axis Conversion ON workflow. For other targets, rigs and animation, select Blender FBX.

## User validation: Blender 5.3.1 / Unity 6.3 LTS
2026-12-11, same door assembly with restored Pre-Rotated, Apply Rotation/Scale, collection offset and Preserve Shared Meshes. ACT output and standard output were compared by the owner. The log confirmed the private writer with requested/effective UNITY_PRE_ROTATED and axis_bake=False; no double bake.
| Measurement | Blender FBX | ACT FBX |
|---|---:|---:|
| FBX write time (single observed run) | 0.0722 s | 0.0761 s |
| Geometry records before dedup | 24 | 24 |
| Geometry records after dedup | 11 | 11 |
| Duplicate records removed | 13 | 13 |
| Split source groups | 3 | 3 |

Actual ACT trace examples (FBX local coordinates before Unity handedness conversion):
- 0.6199989318847656 -> 0.62
- 0.029998779296875 -> 0.03
- 2.470001220703125 -> 2.47
- 0.03499979826430888 -> 0.035
- -0.1496429443359375 -> unchanged
- 1.0943698897960925 -> unchanged
- tiny Euler errors near 0 -> 0

Owner confirmed clean intended positions, preservation of non-grid source coordinates and acceptable assembly appearance. The earlier ordinary Unity private-writer workflow was also tested by the owner. This is not a comprehensive performance benchmark or certification of all features. Three split groups remain expected for this comparison; material slot warnings in earlier tests require separate verification of actual materials. No claim that downstream float32 arithmetic is exact. Full runtime regression, nested instances, other Blender versions and cleanup tools should be tested separately. Existing synthetic tests are in tests/; they were not rerun during release packaging. 
## Maintenance
[Upstream contribution plan](UPSTREAM_CONTRIBUTIONS.md). [Earlier checkpoint](WORKING_BUILD_CHECKPOINT.md). [FBX UI and preset notes](FBX_PRE_ROTATION_UI.md). [Bundled code provenance](../act_2025_2_1/import_export/act_fbx/UPSTREAM.md). [License notices](../act_2025_2_1/NOTICE.md).
