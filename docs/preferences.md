[<< Return to README](../README.md#documentation)

# Addon Preferences

ACT preferences window with following options:
* Show Export Axes Tooltip
* Default Settings

## Show Export Axes Tooltip

<img src="./images/ui/prefs_tooltip.png" width="850">

Show or Hide Tooltip about axes in Export Tools panel.

## Default Settings

Default settings for ACT, which will be applied to all new scenes.

<img src="./images/ui/prefs_defaults.png" width="650">

### Copy Default Settings To Current Session

Copy default settings to current Blender session.

## Reset Preferences

Reset all preferences to default values.

## Fork FBX options

In **Default Settings > Export Tools**, set the default FBX Exporter (Blender FBX by default) and Clean Transforms (off by default). The export panel edits the current scene values, saved in the blend file; Copy Default Settings To Current Session updates them from preferences. Existing initialized scenes receive only missing fields when upgrading. Reset Preferences restores the defaults and does not silently replace scene-specific settings.

**Common Settings > Log FBX Transforms** is a global diagnostic option, off by default. Enable only for troubleshooting, then disable it again. Previously saved explicit choices are retained on update, so a tester who enabled it before the release should turn it off once in Preferences. Routine export summaries and actual warnings remain visible.
