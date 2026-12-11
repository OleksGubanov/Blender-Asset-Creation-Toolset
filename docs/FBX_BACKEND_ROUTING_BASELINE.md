# FBX backend routing and door hierarchy baseline

## 2026-12-11 video baseline (67.6 s)
The video is a control observation, not a confirmed ACT precision test. Unity 6.3 LTS is visible in the first 24 seconds; Blender 5.3.1 in the remaining segment. At 00:26 the ACT panel shows:
- Export Mode: By Collection; File Format: FBX; Target Engine: Unity (Pre-Rotated).
- Apply Rotation and Scale ON; Collection Instance Offset ON; offset (-40, 30, 0) m.
- Preserve Shared Meshes ON; combine and triangulate OFF.
- Custom Export Options ON; Smoothing Edge; custom properties ON; custom axes and scale OFF.
- The pasted export log lacks the mandatory bundled writer markers. In dc02780, ACT backend is selected only for UNITY, never for UNITY_PRE_ROTATED. The observed configuration plus log explain why the native writer/legacy preparation was probably used. The video does not show a complete new export with its console log.

### Imported Unity Transform.Position (local; as displayed)
Object suffixes are abbreviated. Approximate timestamps refer to sampled frames. Unity Rotation is (0,0,0) and Scale (1,1,1) in the sampled Inspector frames.
| Video time | Object | X | Y | Z |
|---|---|---:|---:|---:|
| 0.4 | Door_01_V1_01 | -0.6199989 | 0.03000069 | 5.995204e-15 |
| 2.4 | Door_01_V1 | 0 | 0 | 0 |
| 4.4 | Door_01_V1_Handle_01 | 0.1496429 | 1.09437 | 0.0349998 |
| 5.4 | Door_01_V1_Handle_02 | 0.1496429 | 1.09437 | -0.0349999 |
| 6.4 | Door_01_V2 | 0 | 0 | -5 |
| 7.4 | Door_01_V2_02 | -0.6199989 | 0.02999878 | 0 |
| 8.4 | Door_01_V2_Handle_01 | 0.1496429 | 1.094372 | 0.03499985 |
| 9.4 | Door_01_V2_Handle_02 | 0.1496429 | 1.094372 | -0.03499985 |
| 10.4 | Door_02_V1_01_L | 0 | 0.03000069 | 5.995204e-15 |
| 12.4 | Door_02_V1_Handle_02_L | 0.1496429 | 1.09437 | -0.0349999 |
| 13.4 | Door_02_V1_01_R | 0 | 0.03000069 | 5.995204e-15 |
| 14.4 | Door_02_V1_Handle_02_R | -0.1496429 | 1.09437 | -0.0349999 |
| 15.4 | Door_02_V2 | -5 | 0 | -5 |
| 16.4 | Door_02_V2_02_L | 0 | 0.02999878 | 0 |
| 17.4 | Door_02_V2_Handle_01_L | 0.1496429 | 1.094372 | 0.03499985 |
| 18.4 | Door_02_V2_02_R | 0 | 0.02999878 | 0 |
| 19.4 | Door_02_V2_Handle_01_R | -0.1496429 | 1.094368 | 0.03499985 |
| 20.4 | Door_02_V2_Handle_02_R | -0.1496429 | 1.094368 | -0.03499985 |
| 21.4 | Door_Slab_03.001 | 0 | 2.470001 | 7.105427e-14 |

### Original Blender Location (visible N-panel, not the effective export local matrix)
| Video time | Object/selection | X | Y | Z |
|---|---|---:|---:|---:|
| 40.35 | Door_01_V1 root | -40 | 30 | 0 |
| 41.35-42.35 | Door_01_V1_01 | -19.38 | 0 | 0.03 |
| 43.35 | Door_01_V1_Handle_01 | -19.53 | -0.035 | 1.1244 |
| 44.35-45.35 | Door_01_V1_Handle_02 | -19.53 | 0.035 | 1.1244 |
| 46.35 | Door_01_V2_02 | -19.38 | 5 | 0.03 |
| 47.35 | Door_01_V2_Handle_01 | -19.53 | 4.965 | 1.1244 |
| 48.35-49.35 | Door_01_V2_Handle_02 | -19.53 | 5.035 | 1.1244 |
| 50.35 | Door_02_V1 root | -35 | 30 | 0 |
| 51.35 | Door_02_V1_01_L | -15 | 0 | 0.03 |
| 52.35 | Door_02_V1_Handle_01_L | -15.15 | -0.035 | 1.1244 |
| 53.35-54.35 | Door_02_V1_Handle_02_L | -15.15 | 0.035 | 1.1244 |
| 55.35 | Door_02_V1_Handle_01_R | -14.85 | -0.035 | 1.1244 |
| 56.35 | Door_02_V1_Handle_02_R | -14.85 | 0.035 | 1.1244 |
| 57.35 | Door_02_V2 root | -35 | 35 | 0 |
| 58.35 | Door_02_V2_02_L | -15 | 5 | 0.03 |
| 59.35 | Door_02_V2_Handle_01_L | -15.15 | 4.965 | 1.1244 |
| 60.35-61.35 | Door_02_V2_Handle_02_L | -15.15 | 5.035 | 1.1244 |
| 62.35-63.35 | Door_02_V2_02_R | -15 | 5 | 0.03 |
| 64.35-65.35 | Door_02_V2_Handle_02_R | -14.85 | 5.035 | 1.1244 |
| 66.35-67.35 | Door_Slab_03.001 | -10 | 0 | 2.47 |

At 62-63 s the source right slab has Rotation X=180 degrees; at 64-65 s the source handle shows a tiny X rotation about 0.000009 degrees. Do not assume all source rotations are zero or demand zero Unity rotations with Apply Rotation OFF.
The original Blender UI rounds its displays and shows location channels, not matrix_parent_inverse @ matrix_basis. Thus the shown -19.53 versus -19.38 is not proof that the true FBX local X should be 0.15; do not arbitrarily force 0.1496429 to 0.15. A tentative expectation for the repeated handle height is 1.0944 (1.1244 - 0.03), to be confirmed from effective matrices and trace. Local Y values 0.03 and 2.47 and zero axes are useful specific regression targets. Repeated handles have small differences at identical displayed source Z, consistent with accumulated transform precision errors, but the stage is not yet established.
Pasted control log: 0.0659 s FBX export, 24 -> 11 Geometry records, 13 merged, 2 renamed, 3 source groups still split. Not a benchmark of the ACT writer. Do not equate same mesh names with same geometry identity.

## Routing fix
Base dc02780, separate feature/fbx-backend-routing. Both Unity presets now resolve to ACT/UNITY when ACT is selected; native presets keep their prior routing. The actual route determines preparation, shared mesh eligibility, writer selection, and material-repair eligibility. Legacy scene pre-rotation is skipped on ACT. Apply Rotation/Scale still do what the existing ordinary Unity preparation does (multi-user meshes are protected). The writer uses standard unit-scale mode. Unreal with ACT is explicitly blocked; select Blender for Unreal. No fallback to the native writer on ACT errors. OBJ/GLTF unchanged. The UI shows actual backend and cleanup settings even if axis hints are disabled; logs include a build marker, requested/effective preset and backend.
## Repeat test
1. Use the same collection and offset, same custom options, preserve shared meshes ON. Select ACT and Clean Transforms ON, Log FBX Transforms ON. Unity or Unity (Pre-Rotated) both use the ACT path.
2. First isolate precision with Apply Rotation and Scale OFF; compare positions and geometry, not necessarily zero Euler rotations. Then repeat with Apply Rotation/Scale ON for the original workflow.
3. In Unity use Bake Axis Conversion OFF, reimport the new file and instantiate a fresh model rather than inspecting stale prefab overrides.
4. Capture the new [ACT FBX ROUTE] and [ACT FBX TRS] lines. Compare raw/written local TRS to Unity. If the file is clean but Unity still changes it, inspect import conversion rather than blindly altering export tolerance.
5. Keep this video baseline separate from the new measurement. Pure routing tests cover 6 cases; real Blender/Unity integration still needs retesting.
