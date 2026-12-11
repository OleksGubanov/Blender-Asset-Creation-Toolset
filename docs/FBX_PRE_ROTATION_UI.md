# ACT FBX - compact UI and restored Pre-Rotated
Base: feature/fbx-backend-routing (0c9c3ee4126e47c40200b4d6c3a76d5dd1d50742).

## Confirmed user test, 2026-12-11
Previous branch, ACT writer, requested UNITY_PRE_ROTATED mapped to UNITY, Clean ON, Apply Rotation/Scale ON, By Collection, Offset ON. User confirms slab positions are correct. Trace: 0.03000001236796379 -> 0.03, 0.6199989318847656 -> 0.62, 2.4700000286102295 -> 2.47. Handle depth +/-0.034999847412109375 -> +/-0.035. Off-grid handle X/Y remain intentional source-derived values; no further rounding requested. FBX write 0.0490 s, 7 -> 7 geometries. Log also contains native material-slot index warnings for several linked meshes. Correct coordinate output does not prove material assignments; check separately.

## Changes
- In Export Tools, align the four dropdowns at the same 50% split, short Blender FBX/ACT FBX labels. Under ACT show only a Clean Transforms checkbox; no transform-log checkbox or status paragraphs. Keep original native axis hints controlled by existing preference. Unsupported ACT/Unreal is explicitly marked and blocked.
- Restore original independent Unity and Unity (Pre-Rotated) presets. ACT + Unity retains the proven axis bake, float64 local reconstruction and cleanup. ACT + Pre-Rotated runs original ACT pre-rotation preparation when Apply Rotation is enabled and uses native-style -Z/Y axes, FBX_SCALE_ALL, without writer axis bake (avoids double conversion). Apply for Rotated Objects is visible again in Parent mode. Original Blender writer paths and original preparation rules remain intact. Both ACT modes can use Clean Transforms.
- Add scene-local backend and cleanup fields and corresponding persisted defaults in Preferences > Default Settings > Export Tools. Copy Default Settings To Current Session and Reset Preferences use existing ACT mechanisms. Existing initialized .blend files get only missing fields initialized from the old persisted preferences; saved scene values are not overwritten. Log FBX Transforms remains a global Common Settings preference.
- Preserve Shared Meshes, material repair, offset and the precision helper are not rewritten. Pre-Rotated restores original single-user preparation/dedup behavior; geometry/material outcome and final transform precision need rechecking.

## Test
1. Install this branch. Open the same blend. Set Unity + ACT FBX + Clean ON; the previous successful test now corresponds to this combination. Confirm clean slab transforms and correct materials in a fresh Unity import with Bake Axis Conversion OFF.
2. Choose Unity (Pre-Rotated) + ACT FBX and Apply Rotation/Scale as usual. Verify the actual route log requested/effective=UNITY_PRE_ROTATED and axis_bake=False. Check expected baked rotations, reflected parts, local positions, shared meshes and materials. Compare to native Blender + Pre-Rotated. The original legacy preparation can itself introduce numerical noise before export.
3. Save/reopen the .blend, check scene-local selection. Change default preferences, apply Copy Default Settings To Current Session and check scene values. Open an older .blend and confirm migration from existing defaults. Check Log FBX Transforms is only in preferences.
4. Check original Blender Unity/Pre-Rotated/Unreal and OBJ/GLTF behavior; ACT remains an experimental static Unity writer. Do not assume runtime tests passed before running them.
