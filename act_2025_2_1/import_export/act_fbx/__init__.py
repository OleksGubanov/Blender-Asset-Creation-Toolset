# SPDX-FileCopyrightText: 2011-2023 Blender Foundation
# SPDX-License-Identifier: GPL-2.0-or-later
# Modified in the OleksGubanov ACT fork, 2026-12-11; see UPSTREAM.md for changes.
"""Private FBX writer bundled with ACT; no operator registration."""
bl_info = {
    "name": "FBX format",
    # This is now displayed as the maintainer, so show the foundation.
    # "author": "Campbell Barton, Bastien Montagne, Jens Restemeier, @Mysteryem", # Original Authors
    "author": "Blender Foundation",
    "version": (5, 15, 0),
    "blender": (5, 0, 0),
    "location": "File > Import-Export",
    "description": "FBX IO meshes, UVs, vertex colors, materials, textures, cameras, lamps and actions",
    "warning": "",
    "doc_url": "{BLENDER_MANUAL_URL}/addons/import_export/scene_fbx.html",
    "support": 'OFFICIAL',
    "category": "Import-Export",
}
