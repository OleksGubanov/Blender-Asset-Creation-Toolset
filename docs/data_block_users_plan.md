# Find Data-block Users — implementation plan

Status: first experimental Find Users implementation; Blender UI verification pending.
Base: test/oleks-all-features @ 03c3eacddcd324d8af2fc69dd08ef972a5ee6784.
Branch: feature/data-block-users.
Target: Blender 5.3.1; keep the add-on's existing 4.2+ compatibility where practical.

## Goal

Locate direct users and transitive consumers of any supported Blender ID in the
current blend file. Start with an arbitrary selected datablock in the Outliner,
including unused materials, nested shader/geometry groups and images. Explain
why a resource is retained and allow navigation/selection without changing data
or visibility. This is a diagnostic tool, not another cleanup or export tool.

## First release UX

- Outliner datablock context menu: Find Users, adjacent to Select Linked where
  the Blender menu extension API permits. Guard menu registration by available
  RNA types; test actual 5.3.1 Outliner menus. Read context.selected_ids there,
  not viewport selected_objects. Support multi-ID selection, initially a union
  of results with each root labelled. F3 fallback in Outliner.
- ACT > Data-block Finder: a persistent, searchable type + datablock picker
  and results. Useful for resources not easily found in the Outliner.
- Default scope: whole blend file. Filters: current scene, only selected
  objects; scope filters must not truncate the dependency traversal.
- Results: root name/type/library, direct user IDs, unique affected objects,
  collections/scenes, hidden/excluded/not-selectable objects, fake user, asset,
  linked/read-only status. Distinguish ID.users from unique user IDs, slots and
  terminal object count; these numbers are not interchangeable.
- Display readable paths (resource -> owner -> object), grouped by type, with
  counts and expandable details. Deduplicate identical ID paths; indicate when
  depth/path caps truncate display. Report orphan chains separately from objects
  actually found. Keep selection and visibility unchanged until explicit action.
- Actions: Select Objects, select one object, Frame Selected (when a suitable
  View3D context exists), Copy Report, Refresh, inspect another listed datablock.
  Report objects not selectable in current view layer; do not automatically
  switch scenes or reveal hidden/excluded collections. Show location information
  so the user can navigate manually. No data deletion or remapping in MVP.
- Avoid a large new always-visible resource panel. Add a dedicated persistent
  resource browser only if testing shows the popup/navigation is insufficient.

## Data model and traversal

Build one on-demand reverse graph via bpy.data.user_map(). Its keys are target
IDs and values are sets of direct user IDs. Reverse edges for an optional
Uses/Find Dependencies mode. Use ID identity / session_uid where available,
not name matching; distinguish linked IDs from different libraries.
A resource can have direct users, indirect users, and multiple paths to the
same object. Traverse with visited sets, path-local cycle guards and bounded
path enumeration; collect unique object results independently of display caps.
Stop object-search propagation at object/collection membership boundaries:
do not traverse scene -> sibling objects and falsely mark the entire scene.
Keep membership location and object-to-object dependency (e.g. Boolean target)
separate. Include all scenes, hidden objects, and objects absent from the active
view layer; distinguish instancer objects from actual source objects.

The graph shows stored ID references, not evaluated rendering contribution.
Use semantic inspectors to label the exact location (material slot, modifier,
node, socket, constraint, action, etc.). A raw ID edge without an identified
property remains visible as "ID reference (location unknown)"; never fabricate
an edge or claim a complete runtime dependency inventory. Handle embedded node
trees as owned by materials, worlds, scenes, etc. Validate the actual
user_map representation for these in Blender tests before assuming it.

### Type-specific inspectors

| Source | Direct/indirect relationships to inspect |
| --- | --- |
| Mesh, Curve, Curves, Point Cloud, Armature, Light, Camera, Volume, Grease Pencil | Object.data; shared object data; list all object owners; distinguish source vs evaluated geometry |
| Material | Mesh/curve material arrays; OBJECT vs DATA material slots; GN material inputs and Set Material nodes; other ID references. Inspect effective per-object material slots so a DATA slot overridden by OBJECT is not presented as a definite current material assignment. Distinguish assigned slot from polygon use; optional polygon check only on demand. |
| Node group (any supported tree type) | Geometry Nodes modifiers; nested group nodes; material/world/light shader trees; compositor node trees; interface defaults, ID sockets and GN modifier settings (4.x/5.2+ API differences); distinguish actual modifier owners and nested paths |
| Image / Texture | Image/texture nodes, nested groups, compositor, image empties, brushes and legacy texture/modifier references; image used by file path only is not assumed identical; show packed, external, missing and library origin separately |
| Object | Boolean, Mirror, Array, constraints, parents, driver targets, GN object references, instances; distinguish reference relationship from collection membership |
| Collection | Collection instances, GN collection references, parent collection/scene membership; do not treat all scene members as users |
| Action / Shape Key / World | Animation data, NLA, drivers, shape key owners, scenes; optional semantic inspectors in later phase |
| Other IDs | Generic raw direct and transitive users; label unresolved reference locations explicitly |

File paths are resource metadata, not Blender IDs. Use file_path_map or
type-specific image/library filepath and resolve paths with the library context.
No reading unrelated external blend files; unloaded users in other files cannot
be discovered from current bpy.data. Packed/generated/UDIM images need separate
status handling. Fake user/asset flags are retention reasons, not objects.

## Implementation boundaries

Suggested modules: common/data_block_graph.py (pure traversal and data model,
Blender adapter), other/data_block_users.py (operator and result/navigation
helpers), other/ui.py or dedicated outliner UI registration. Reuse ACT register
and unregister patterns. Keep this feature separate from duplicate_cleanup,
duplicate_verifier, and FBX exporters. No persistent handlers, no polling
database on every UI draw. Build graph when invoked/refresh requested, reuse
within the operation. Discard/rebuild after file load, undo or stale ID
references; do not persist pointer identities across sessions. Measure scan
and traversal times on the user's large project. Paginate results and cap
paths; no automatic depsgraph evaluation or highpoly geometry scan.

## Development commits

1. Reverse ID graph + cycle-safe traversal + pure tests and Blender fixture.
2. Outliner Find Users + simple results + Select Objects + console report.
3. Semantic details for Mesh Data, Materials, Node Groups, Images; nested group
   paths, material override handling, collection/scene location and visibility.
4. Other Tools picker, result filters, multi-root results, refresh/copy/frame.
5. Optional forward Find Dependencies, resource audit and separate explicitly
   confirmed management actions (only after user validation). No automatic
   orphan purge or destructive remap in the search feature.

## Acceptance tests

- Two objects share a Mesh Data; return two objects and one mesh ID.
- DATA and OBJECT materials including overrides, and a material assigned to a
  slot with no polygons: distinguish stored and effective usage.
- Image -> nested shader groups -> material -> objects; GN group nested several
  levels and GN modifier referencing it. Same object reached through two
  different paths: count once, show both paths if within cap.
- Material referenced by GN, images in compositor and world; resources with no
  terminal object still show direct user/scene and retention reason.
- Hidden/excluded/unselectable objects, different view layers/scenes, collection
  instance source vs instancer; no automatic reveal. Selection action should
  not select unrelated siblings through collection/scene membership.
- Same name in distinct linked libraries, linked/overridden users, asset/fake
  user, orphan and orphan chain. Read-only search does not mutate any of them.
- Object-to-object references and cyclic graph fixtures; bounded paths and
  complete unique counts within supported graph scope.
- No active object; multiple selected datablocks; no selection; rename/delete/
  undo after report; register/unregister repeated.
- Run Blender background tests for graph and inspectors on 5.3.1, plus manual
  Outliner/viewport UI tests. Existing cleanup and FBX regression tests stay
  unchanged.

## API references

- https://docs.blender.org/api/current/bpy.types.BlendData.html (user_map, file_path_map)
- https://docs.blender.org/api/4.2/bpy.types.BlendData.html (minimum-version user_map)
- https://projects.blender.org/blender/blender/commit/af008f553293 (Outliner selected_ids context)
- https://projects.blender.org/blender/blender/pulls/162172 (OUTLINER_MT_id_data menu)
- https://docs.blender.org/manual/en/5.3/editors/outliner/selecting.html (selection)
- https://docs.blender.org/api/current/bpy.types.Object.html (view-layer selection/visibility)

## Implemented first build

The results use a persistent **Data-block Finder** section at the bottom of the
existing **ACT** View3D sidebar, not a separate tab or modal popup. The Outliner
command executes once, opens the ACT sidebar and leaves the search root pinned
until the next explicit search, Refresh or Clear. If automatic tab activation
is unavailable, open the Viewport sidebar with N, click ACT and scroll to the
Data-block Finder section. There is no redundant button in Other Tools. Blender
may retain the previous sidebar scroll position or collapsed panel state. This
avoids blocking the Outliner or Viewport; the scan itself is synchronous.

The panel supports an ID picker, up to 32 roots from the Outliner, direct/all/
object/location views, name/type/location filtering, object scope, pagination,
representative paths, inspect/back, refresh, copy report, select objects and
frame selection. A full file-wide stored ID graph is built on demand, with
semantic labels for object data, material slots, modifier and node pointers,
nested node trees, collection membership and common animation references.
Results show one shortest path per root, at most six root paths per row, with
a path display cap. Counts do not depend on UI pagination. Stored references
are not proof of evaluated output usage. Hidden or excluded objects are listed
but not automatically revealed. The panel snapshot is discarded on file
load/undo/redo and is refreshed explicitly after other changes.

No continuous scans, modal operators or custom draw handlers. A single bounded
timer may retry activating the sidebar category after opening it. Forward
Find Dependencies, destructive resource management, exhaustive alternate paths
and floating tool windows are intentionally deferred. Four pure graph tests
are included and passed on a local Python copy; Blender background smoke tests
are provided but not executed in this environment. Verify the actual menu,
RNA traversal, linked resources and selection in Blender 5.3.1 before merging.

## First UI feedback

The user approved the existing panel layout in Blender 5.3.1 and requested
moving it into the main ACT tab, removing the Other Tools shortcut, and fixing
the missing `add` callback in both modifier and constraint pointer traversal.
The fix includes a static AST regression test and an extended Blender smoke
test. The revised Blender UI and runtime traversal still need user testing.

## Panel preferences integration

Data-block Finder is a normal ACT panel configurable under Preferences >
Visibility and Category for Panels. It is enabled by default, with category
ACT. Both settings use ACT's existing JSON preferences persistence and reset
defaults. Its panel registration is last in the category update map, after
Geometry Tools, and retains bl_order = 100. The panel type was renamed once
to avoid restoring the incorrectly saved position from the experimental build.
The Outliner command follows the configured category and is hidden when the
Finder is disabled. No graph or search behavior is changed. Blender can still
preserve user-defined panel order and collapse state after this migration;
verify the default layout and preference reload in Blender.

## UI performance follow-up

The first real project scan found one direct user and 95 object users in
0.874 seconds, but the user reported persistent viewport/UI freezes after
results appeared. The cause has not been established by runtime profiling.
Result search strings, filtered rows and the current page are now prepared
outside panel draw. A native UIList displays at most 12 cached entries, with
select/inspect actions for its active row instead of three operators per row.
Only Selected and Current Scene filters use a snapshot when filters change or
Refresh is pressed. Python panel layout timings are logged on first draw and
rate-limited for slow draws; ACT Debug enables a five-second aggregate during
redraws. These timings exclude native GPU and Blender UI drawing. No repeated
scans or periodic profiling timer are introduced. Compare the same project with
results shown, collapsed, cleared, and the Finder disabled to isolate any
remaining problem. Blender runtime tests are still required.
