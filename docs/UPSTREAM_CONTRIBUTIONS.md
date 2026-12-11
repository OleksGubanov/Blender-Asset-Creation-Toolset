# Upstream contribution and independent fork plan

This fork remains based on mrven/Blender-Asset-Creation-Toolset, GPL-3.0-or-later. Do not submit the entire integrated branch as a single pull request. The release is a user-validated snapshot, not a proposed upstream merge.

## Keep the original contributions separable
| Proposed PR | Source / dependencies |
|---|---|
| Collection Instance Offset | feature/collection-instance-offset @ 179a3109592629ecbd202cf8c9bb26e8554c1bab. Existing upstream PR #57 was open and unmerged on 2026-12-11; update it rather than duplicate. |
| Preserve Shared Meshes | feature/fbx-shared-mesh-materials @ 24af0f58c47649876f675da671d30913e0f12584; pre-repair checkpoint 9a0aae9. Extract strict optimizer, UI, tests only. |
| Collection Instance Material Repair | Dependent on shared mesh parser/optimizer. Separate from the offset feature; use the scoped repair diff after Preserve. |
| Sync Instance Names | 4081e119e916313f872ff12bf002de69658ccb3a and a7f2bbc83c7c5dd40a5348e989c2fcfa7db5ce45. Extract rename tools only. |
| FBX hierarchy correction | feature/fbx-hierarchy-conversion @ da4d83735fef4d5191c22e12a745ee0ba3b6034c; isolate minimal Blender patch for possible upstream Blender report/PR. Discuss private writer vs upstream fix with ACT maintainer before vendoring proposal. |
| Clean Transforms | feature/fbx-clean-transforms @ 2dd299f35a80660fdf31294eb2ee0b4ebc9bbadc; pure tolerance helper and tests can be proposed separately, writer hook depends on chosen backend. |
| Hierarchy precision | feature/fbx-hierarchy-precision @ dc02780b498dfa50ddb7659809242e8609a29658; float64 reconstruction, world consistency and fallbacks, separate tests. |
| Backend integration | feature/fbx-backend-routing @ 0c9c3ee4126e47c40200b4d6c3a76d5dd1d50742 and feature/fbx-pre-rotation-ui @ 9088258169bb7cde30d6b3c15bb2992cc1aa1889; extract final distinct preset routing, scene settings, defaults and compact UI (do not reintroduce temporary preset alias). |
| Duplicate cleanup | Independently extract common/duplicate_cleanup.py, common/duplicate_verifier.py and corresponding material/other UI/operators/tests from the integrated base 03c3eacddcd324d8af2fc69dd08ef972a5ee6784. Confirm current status and actual user validation separately. |

Start each PR on current upstream/master, recheck actual diffs and dependencies, use upstream style and versioning. Do not copy fork-specific version/name/maintainer changes, private logs, full release notes, or unrelated experimental changes into PRs. Use small freely distributable reproductions, English descriptions, before/after tests and limitations. Keep original branches frozen; use new contribution branches. No PRs are submitted or merged by this release. Verify upstream contribution requirements, including any CLA/DCO, before submission; do not sign on behalf of contributors.

For a Blender upstream bug report, isolate fbx_object_matrix baked-axis compensation and supply a minimal depth-3 static scene, old/new matrix results and tests. Separate the correction from ACT-specific precision/rounding and scene preparation.

## Future standalone tool
GPL permits modifying, redistributing and selling the fork under applicable GPL conditions. Preserve original copyrights, authorship, license texts and modification notices. Make complete corresponding source available to recipients under the GPL, including modifications; do not impose restrictions inconsistent with the GPL. Keep Blender FBX original source commit and file notices, GPLv2-or-later grant and compatible GPLv3 distribution. Do not imply endorsement. For a future independently installable product, choose a distinct name/extension ID and migrate settings deliberately; do not claim ownership of original ACT/Blender code. A closed-source derivative of this GPL-covered combined code is not the proposed path. For a different licensing model, obtain necessary separate permissions or build independent code without copying GPL-covered implementation; consult qualified legal advice if needed.

## Maintenance
Release branch is a frozen snapshot. New development branches start from the confirmed release commit or later validated integration. Keep private customer assets, personal paths and production data out of new release artifacts and upstream submissions. Maintain attribution and source links inside the installable folder, not only the repository root.
