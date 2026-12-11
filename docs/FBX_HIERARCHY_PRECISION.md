# FBX hierarchy precision

This experimental branch extends feature/fbx-clean-transforms at 2dd299f35a80660fdf31294eb2ee0b4ebc9bbadc. Previous branches remain untouched.

## Why
A child local matrix can be reconstructed in float32 from its parent's world matrix and its own world matrix. At large world positions, subtracting nearly equal numbers loses precision. For example float32(200 + 0.03) - float32(200) is about 0.02999878. This is one possible source of the reported Unity values, not proof that Unity's importer is free of additional error.

## Implementation
For ordinary static Mesh/Empty objects with exported parents, compute local = matrix_parent_inverse @ matrix_basis in float64. Check the result against evaluated world placement with a float32 multiplication tolerance. Convert the local basis directly using the existing C @ local @ C^-1 rule. If the exported parent is absent, use the world matrix directly. Collection instances use a separate float64 solve of the evaluated world matrices; already lost source precision cannot be restored. Unverified or singular cases fall back to the existing matrix path. Preserve the double-precision translation separately from the native float32 rotation/scale decomposition. Apply existing conservative Clean Transforms rounding only at FBX serialization. No new mesh copies, hierarchy edits or scene mutations.

## Test in Blender 5.3 / Unity 6.3
Preferences > ACT > Common Settings: ACT FBX Exporter (Experimental), Clean Transforms ON. Use Unity preset, Apply Rotation and Scale OFF, same export mode and offset as the earlier verified case. In Unity, Bake Axis Conversion OFF. Optional Log FBX Transforms prints a line per Model with source, raw TRS, written TRS and FBX unit scale. Compare written values with a fresh import (not overrides on an existing prefab). If the written translation is already 0.03/0 while Unity shows 0.02999878/7e-14, the remaining change occurs downstream of the FBX write. Off-grid values are intentionally not forced to a grid.

## Verification
Eight synthetic NumPy cases cover the observed cancellation, depth 11, rotated/scaled parents, nonidentity parent inverse, partial selection, mismatch fallback, instances and singular cases, off-grid positions. Run python -m unittest discover -s tests -p test_fbx_hierarchy_precision.py. Real Blender/Unity reimport remains to be tested. Clean Transforms OFF retains the previous path. The standard Blender exporter, Preserve Shared Meshes, material repair and collection offset are not modified by this feature.
