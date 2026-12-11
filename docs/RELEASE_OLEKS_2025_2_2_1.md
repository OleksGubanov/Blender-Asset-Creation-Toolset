# ACT Oleks Fork 2025.2.2.1 — UI hotfix

Based on [2025.2.2](https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/releases/tag/oleks-act-2025.2.2), with all its improvements retained.

## Fixed
- The export button now keeps its original label, **Export FBX to Unity**, regardless of whether Blender FBX or ACT FBX is selected.
- The selected backend remains visible in the FBX Exporter dropdown.

## Compatibility
- GitHub release tag: oleks-act-2025.2.2.1.
- Blender extension version: 2025.2.3, because the manifest uses a three-component semantic version.
- Installation ID, preferences, FBX algorithms, Clean Transforms, default logging and license terms are unchanged.
- Per-object transform logging is off by default; previously saved user settings remain intact.

## Installation
Download only the [add-on folder](https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/tree/release/oleks-act-2025.2.2.1/act_2025_2_1) as a ZIP (e.g. via https://githubfolder.com/), or the installable ZIP attached to the published GitHub release. In Blender, select Preferences > Add-ons > Install from Disk.

The code diff relative to 2025.2.2 is limited to one UI label plus version and documentation updates. No new Blender/Unity runtime testing was performed. Prior validation and known limitations: [2025.2.2 release notes](RELEASE_OLEKS_2025_2_2.md).
