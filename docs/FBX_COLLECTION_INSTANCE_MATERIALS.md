# Collection Instance material-loss experiment

Based on the approved two-feature personal ACT build (948778e). This isolated test branch is not merged into the working build or master.

## Observed issue

Blender 5.3.1 Collection Instances export shared geometry and parent nodes. In Unity 6000.3.12f1 and 6000.3.30f1 the owner observed that only some repeated instances display the intended material, with others using Lit (or No Name under Standard Legacy). Turning off Preserve Shared Meshes or Bake Axis Conversion did not resolve it. The final binary FBX from those tests was not supplied, so exporter versus importer causation is not established.

Blender's Python exporter caches geometry by source object for duplis, and independently emits material-to-model connections. The experiment bypasses the dupli path and uses the already tested ordinary linked-object workflow instead.

## UI and scope

Realize Collection Instances (default off) appears only for FBX, By Collection, ordinary Unity target. It is disabled when Apply Rotation, Apply Scale, Combine, Delete All Materials, or Triangulate are enabled. These limits make the first experiment match the known working floor pipeline. It supports static collection instancers of finished mesh objects and ordinary empties. Nested instancers, source shape keys, animated/constrained objects, non-editable instancers, non-decomposable matrices, and empty evaluated selections are rejected. Active viewport modifiers are supported experimentally as static evaluated geometry (not as editable modifiers or animated deformation). Global Undo is required when actually realizing an instance. Source inner hierarchy is flattened under its original instance root, as in the stock dupli exporter; roots and world transforms are retained. Child names are normal Blender copy names, not Dupli names.

At the final native FBX export call (after Collection Instance Offset), snapshot evaluated instance world matrices, temporarily disable the original instancers, create local copies sharing their source Mesh Data, and explicitly set the effective material slots to Object linkage on copies only. No texture duplication or original mesh data edits are performed by the realization helper. Sources with active viewport modifiers are converted once per original source object using bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph) before the instancers are disabled. Evaluated material slots retain original Object overrides in the same order as the native FBX exporter. Disabled viewport modifiers are not evaluated. Temporary copies have their modifiers cleared to avoid a second evaluation, and temporary evaluated meshes are removed after the copies. Geometry Nodes with unrealized instances, nested instancing and animation are outside this static test scope. The optimizer still uses original source Mesh IDs and full exported geometry signatures, so different modifier results must stay separate. Native FBX can create per-object temporary geometry because of the object-linked slots. Preserve Shared Meshes, if enabled, receives the exact temporary object name -> source Mesh ID map and can consolidate compatible geometry as usual. With optimization off, duplicated geometry is an intentional diagnostic control, not the production solution. In all cases temporary objects are removed and instancers restored; ACT retains its existing undo recovery.

## Test

Use the same collection with repeated wall modules and a second source geometry. Unity profile, Apply Rotation/Scale off, Collection Instance Offset on, Combine off. Export under distinct file names (or move files after exporting):

A. Realize off, Preserve Shared Meshes off: native baseline.
B. Realize on, Preserve Shared Meshes off: material assignment control, possible geometry duplication.
C. Realize on, Preserve Shared Meshes on: desired shared geometry plus correct materials.

The branch prints read-only [ACT Collection Instance Audit] diagnostics for native instances or the realized mesh objects. Check mesh_models, unique_geometry, material_assignments, without_material_links, missing_models and material_mismatches; a material-less source can legitimately have no links. The audit reads connections and does not establish Unity's interpretation or validate all polygon material indices. If A already has all material links, investigate Unity's interpretation; if B works but C fails, sharing/Unity instancing is implicated. If C works, inspect transform equivalence, parent roots, material variants and FBX size. Test importing each in a clean Unity folder with Bake Axis Conversion. Confirm original Blender scene restored and ordinary objects unchanged. For baseline the audit uses the stock Dupli name convention.

Pure Python tests cover graph audit, material ordering, mode gating and matrix comparisons. Blender runtime and Unity acceptance are not yet verified.

## Modifier support regression

Check a shared wall with a disabled modifier and a shared wall with an active Bevel, Weighted Normal or Triangulate modifier. Compare the visible geometry, UVs, normals, ordered materials and source geometry counts with the original export. Confirm the console reports evaluated source meshes only for active viewport modifiers; repeated instances of one source use a single temporary evaluated mesh. Check that the original modifier stacks and mesh links are unchanged after export. Repeat with optimization off/on. Shape Keys remain unsupported and now produce a specific error. The static export takes the viewport-evaluated state, not a separate render-time evaluation. Runtime Blender/Unity testing is still required.
