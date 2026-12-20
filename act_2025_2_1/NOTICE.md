# Attribution and licensing

ACT: Game Asset Creation Toolset (Oleks Fork), version 2026.2.5, modified 2026-12-20.
This is an independent, unofficial fork; no endorsement by the original ACT authors or Blender Foundation is implied.

Original ACT: Ivan "mrven" Vostrikov, Felipe Torrents, mokalux, Oxicid, ani-kun, and other contributors.
Original project: https://github.com/mrven/Blender-Asset-Creation-Toolset
Original base: ACT 2025.2.1, commit 953646343fa81614f8c222f3fdf86527b6d2eeff.
Fork maintainer and repository: OleksGubanov, https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset

The combined add-on is distributed under GNU GPL-3.0-or-later. See LICENSE, included in this installable folder.
The private FBX writer in import_export/act_fbx is derived from the Blender Foundation FBX exporter, pinned to Blender commit 6dba84d904e6d8ed72ba6c96396bd0417bf821b5. Original copyright and GPL-2.0-or-later notices remain in those files. See import_export/act_fbx/UPSTREAM.md for original file IDs, authorship and modifications, and COPYING.GPL-2.0.txt for the upstream GPLv2 text.
Distribution of the combined work under GPLv3 is compatible with the upstream or-later grant. This notice does not replace or narrow the original license grants.

Fork modifications include isolated static export and Geometry Nodes instance handling before export transforms, collection instance offset, shared FBX geometry and material-link repair, scoped instance renaming, optional private FBX backend with hierarchy correction and conservative transform cleanup, UI/persistence changes, and inherited duplicate-cleanup improvements.
Full corresponding source, history, tests and documentation are available in the fork repository. For this version use https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/tree/release/oleks-act-2026.2.5 and its corresponding release tag. Preserve notices and license terms when redistributing or adapting this code. Fork-specific bug reports belong in the fork.

The shared installation ID is intentional for upgrading existing ACT installations; this package is a replacement, not a side-by-side add-on. No commercial source assets or private test files are included in the release additions.
