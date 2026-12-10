"""Persistent, non-modal Data-block Finder panel in ACT.

Outliner commands only build a snapshot and show a normal View3D sidebar.
No modal operator, draw handler, depsgraph handler, or periodic scanning.
"""
from time import perf_counter

import bpy
from bpy.app.handlers import persistent
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty,
                       IntProperty, StringProperty, PointerProperty)

from ..common import data_block_inspector as inspector
from ..common import utils as common_utils

CATEGORY = "ACT"
package_name = common_utils.get_package_name()
PAGE_SIZE = 12
PICKER_TYPES = (
    ("materials", "Materials", ""), ("node_groups", "Node Groups", ""),
    ("images", "Images", ""), ("textures", "Textures", ""),
    ("meshes", "Meshes", ""), ("objects", "Objects", ""),
    ("collections", "Collections", ""), ("curves", "Curves", ""),
    ("armatures", "Armatures", ""), ("actions", "Actions", ""),
    ("worlds", "Worlds", ""), ("scenes", "Scenes", ""),
    ("libraries", "Libraries", ""), ("lights", "Lights", ""),
    ("cameras", "Cameras", ""), ("shape_keys", "Shape Keys", ""),
    ("volumes", "Volumes", ""), ("pointclouds", "Point Clouds", ""),
    ("grease_pencils", "Grease Pencils", ""),
)
MENU_NAMES = ("OUTLINER_MT_id_data", "OUTLINER_MT_object",
              "OUTLINER_MT_collection", "OUTLINER_MT_context_menu")
_result = None
_history = []
_menus = []
_registered = False
_generation = 0
_panel_timers = set()
_indexed_rows = ()
_row_lookup = {}
_display_rows = ()
_object_rows = ()
_updating_display = False
_profile_enabled = False
_profile_first = False
_profile_start = 0.0
_profile_count = 0
_profile_total = 0.0
_profile_max = 0.0
_last_slow_log = 0.0


def _finder_enabled(context):
    addon = context.preferences.addons.get(package_name)
    return bool(addon and addon.preferences.data_block_finder_enable)


def _finder_category():
    # Preferences re-register the panel with the user-defined category.
    # Use the registered class, including when invoked from the Outliner.
    return VIEW3D_PT_act_data_block_finder_panel.bl_category


def _settings(context):
    return context.window_manager.act_data_users


def _redraw(context=None):
    wm = getattr(context, "window_manager", None) if context else None
    wm = wm or bpy.context.window_manager
    if wm is None:
        return
    for window in wm.windows:
        for area in window.screen.areas:
            if area.type in {"VIEW_3D", "OUTLINER"}:
                area.tag_redraw()


def _viewport(context):
    area = context.area
    if area is not None and area.type == "VIEW_3D":
        return area
    screen = context.screen
    if screen is None:
        return None
    views = [area for area in screen.areas if area.type == "VIEW_3D"]
    return max(views, key=lambda area: area.width * area.height, default=None)


def _activate_category(area):
    region = next((region for region in area.regions if region.type == "UI"), None)
    if region is None:
        return False
    try:
        if not hasattr(region, "active_panel_category"):
            return False
        category = _finder_category()
        region.active_panel_category = category
        return region.active_panel_category == category
    except (TypeError, ValueError, RuntimeError, AttributeError):
        return False


def show_panel(context):
    if not _finder_enabled(context):
        return False
    area = _viewport(context)
    if area is None:
        return False
    area.spaces.active.show_region_ui = True
    area.tag_redraw()
    if _activate_category(area):
        return True
    # The category list can be empty before the first draw of a reopened
    # sidebar. One short, bounded retry; no recurring timer or modal operator.
    if context.window is not None:
        window_key = context.window.as_pointer()
        area_key = area.as_pointer()
        generation = _generation

        def activate_once():
            _panel_timers.discard(activate_once)
            if _registered and generation == _generation:
                wm = bpy.context.window_manager
                if wm is not None:
                    for window in wm.windows:
                        if window.as_pointer() != window_key:
                            continue
                        for target in window.screen.areas:
                            if target.as_pointer() == area_key and target.type == "VIEW_3D":
                                _activate_category(target)
                                target.tag_redraw()
            return None

        _panel_timers.add(activate_once)
        bpy.app.timers.register(activate_once, first_interval=0.12)
    return True


def _search_text(row):
    return " ".join([row["name"], row["kind"], row["status"], row["library"],
                     *row["collections"], *(name for _, name in row["scenes"]),
                     *row["flags"]]).casefold()


def _filter_indexed_rows(indexed, view, scope, scene_key, selected, query):
    """Pure Python filtering; called only after an explicit UI change."""
    query = query.casefold().strip()
    displayed = []
    objects = []
    for row, text in indexed:
        if query and query not in text:
            continue
        if row["object"]:
            if scope == "SCENE" and not any(key == scene_key for key, _ in row["scenes"]):
                continue
            if scope == "SELECTED" and row["key"] not in selected:
                continue
            objects.append(row)
        if view == "OBJECTS" and not row["object"]:
            continue
        if view == "DIRECT" and not row["direct"]:
            continue
        if view == "LOCATIONS" and not row["location"]:
            continue
        displayed.append(row)
    return tuple(displayed), tuple(objects)


def _page_count():
    return max(1, (len(_display_rows) + PAGE_SIZE - 1) // PAGE_SIZE)


def _fill_page(settings, preferred_key=""):
    """Populate at most PAGE_SIZE UIList items, never during draw()."""
    settings.page = min(max(0, settings.page), _page_count() - 1)
    start = settings.page * PAGE_SIZE
    settings.display_rows.clear()
    active = -1
    for index, row in enumerate(_display_rows[start:start + PAGE_SIZE]):
        item = settings.display_rows.add()
        item.name = row["name"]
        item.key = row["key"]
        item.icon_name = row["icon"]
        item.status = row["status"]
        if row["key"] == preferred_key:
            active = index
    settings.active_index = active


def _active_key(settings):
    index = settings.active_index
    if 0 <= index < len(settings.display_rows):
        return settings.display_rows[index].key
    return ""


def _rebuild_display(context, reset_page=False, preferred_key=""):
    global _display_rows, _object_rows
    settings = _settings(context)
    if reset_page:
        settings.page = 0
    if _result is None:
        _display_rows = ()
        _object_rows = ()
    else:
        # Context-dependent scopes are snapshots, refreshed on filter changes
        # or Refresh, not by querying the scene on every UI redraw.
        scope = settings.scope
        scene_key = inspector.id_key(context.scene) if scope == "SCENE" and context.scene else ""
        selected = _selected_keys(context) if scope == "SELECTED" else set()
        _display_rows, _object_rows = _filter_indexed_rows(
            _indexed_rows, settings.view, scope, scene_key, selected, settings.query)
    _fill_page(settings, preferred_key)


def _filter_changed(self, context):
    if _updating_display or _result is None:
        return
    _rebuild_display(context, reset_page=True)


def _change_type(self, _context):
    self.resource_name = ""


class ACTDataUsersListItem(bpy.types.PropertyGroup):
    key: StringProperty(options={"SKIP_SAVE"})
    icon_name: StringProperty(default="DOT", options={"SKIP_SAVE"})
    status: StringProperty(options={"SKIP_SAVE"})


class ACTDataUsersSettings(bpy.types.PropertyGroup):
    resource_type: EnumProperty(name="Data Type", items=PICKER_TYPES, default="materials",
                                update=_change_type, options={"SKIP_SAVE"})
    resource_name: StringProperty(name="Data-block", options={"SKIP_SAVE"})
    view: EnumProperty(name="Results", items=(
        ("OBJECTS", "Objects", "Referencing objects"),
        ("DIRECT", "Direct", "Direct ID users"),
        ("ALL", "All", "Direct and indirect ID users"),
        ("LOCATIONS", "Places", "Collections and scenes"),
    ), default="OBJECTS", update=_filter_changed, options={"SKIP_SAVE"})
    scope: EnumProperty(name="Object Scope", items=(
        ("FILE", "Entire File", "Objects in all loaded scenes and data"),
        ("SCENE", "Current Scene", "Objects in the active scene when the filter is applied or refreshed"),
        ("SELECTED", "Only Selected", "Objects selected when the filter is applied or refreshed"),
    ), default="FILE", update=_filter_changed, options={"SKIP_SAVE"})
    query: StringProperty(name="Filter", update=_filter_changed, options={"SKIP_SAVE"})
    page: IntProperty(default=0, min=0, options={"SKIP_SAVE"})
    detail_key: StringProperty(options={"SKIP_SAVE"})
    show_details: BoolProperty(name="Show Paths", default=True, options={"SKIP_SAVE"})
    display_rows: CollectionProperty(type=ACTDataUsersListItem, options={"SKIP_SAVE"})
    active_index: IntProperty(default=-1, min=-1, options={"SKIP_SAVE"})


def _start_ui_profile(context):
    global _profile_enabled, _profile_first, _profile_start
    global _profile_count, _profile_total, _profile_max, _last_slow_log
    act = getattr(context.scene, "act", None)
    _profile_enabled = bool(getattr(act, "debug", False))
    _profile_first = True
    _profile_start = perf_counter()
    _profile_count = 0
    _profile_total = _profile_max = _last_slow_log = 0.0


def _record_draw(elapsed):
    """Measure Python layout time only; no timer and no per-frame logging."""
    global _profile_first, _profile_start, _profile_count, _profile_total
    global _profile_max, _last_slow_log
    if _result is None:
        return
    now = perf_counter()
    if _profile_first:
        _profile_first = False
        print(f"[ACT] Finder UI first draw: {elapsed * 1000:.3f} ms", flush=True)
    if elapsed >= 0.020 and now - _last_slow_log >= 5.0:
        _last_slow_log = now
        print(f"[ACT] Finder UI slow Python draw: {elapsed * 1000:.3f} ms", flush=True)
    if _profile_enabled:
        _profile_count += 1
        _profile_total += elapsed
        _profile_max = max(_profile_max, elapsed)
        if now - _profile_start >= 5.0:
            print(f"[ACT] Finder UI profile: draws={_profile_count}, "
                  f"avg={1000 * _profile_total / _profile_count:.3f} ms, "
                  f"max={1000 * _profile_max:.3f} ms", flush=True)
            _profile_start = now
            _profile_count = 0
            _profile_total = _profile_max = 0.0


def _root_keys(report):
    return tuple(root["key"] for root in report["roots"])


def _set_result(context, roots, remember=True, preserve_filters=False):
    global _result, _indexed_rows, _row_lookup, _updating_display
    report = inspector.inspect_users(roots, context)
    if remember and _result is not None and _root_keys(_result) != _root_keys(report):
        _history.append(_root_keys(_result))
        del _history[:-20]
    settings = _settings(context)
    previous_key = _active_key(settings) if preserve_filters else ""
    _result = report
    _indexed_rows = tuple((row, _search_text(row)) for row in report["rows"])
    _row_lookup = {row["key"]: row for row in report["rows"]}
    _updating_display = True
    try:
        if not preserve_filters:
            settings.view = "OBJECTS" if report["object_count"] else "ALL"
            settings.page = 0
            settings.query = ""
            settings.detail_key = ""
        _rebuild_display(context, preferred_key=previous_key)
    finally:
        _updating_display = False
    _start_ui_profile(context)
    _redraw(context)
    print(f"[ACT] Find Users: {len(report['roots'])} roots; "
          f"direct={report['direct_count']}, objects={report['object_count']}, "
          f"all={len(report['rows'])}, time={report['elapsed']:.3f}s", flush=True)
    return report


def _scan_keys(context, keys, remember=False, preserve_filters=False):
    resolved = inspector.resolve_keys(keys)
    if not keys or len(resolved) != len(set(keys)):
        raise ValueError("One or more data-blocks no longer exist. Choose them again.")
    return _set_result(context, [resolved[key] for key in keys], remember=remember,
                       preserve_filters=preserve_filters)


def _outliner_ids(context):
    if context.area is None or context.area.type != "OUTLINER":
        return []
    return [item for item in (getattr(context, "selected_ids", None) or ())
            if isinstance(item, bpy.types.ID)]


def _search_picker(context):
    settings = _settings(context)
    collection = getattr(bpy.data, settings.resource_type, None)
    if collection is None:
        raise ValueError("This data type is unavailable in this Blender version")
    name = settings.resource_name.strip()
    matches = [item for item in collection if item.name == name or item.name_full == name]
    if not matches:
        raise ValueError("Choose a data-block in the search field")
    if len(matches) > 1:
        raise ValueError("Name is ambiguous across libraries; select the exact ID in Outliner")
    return _set_result(context, matches)


def _selected_keys(context):
    return {inspector.id_key(obj) for obj in (getattr(context, "selected_objects", None) or ())}


def _select_objects(context, keys):
    if context.mode != "OBJECT":
        raise ValueError("Switch to Object Mode to select users")
    if not keys:
        raise ValueError("No objects in the current result filter")
    layer = context.view_layer
    if layer is None:
        raise ValueError("No active View Layer")
    resolved = inspector.resolve_keys(keys, objects_only=True)
    in_layer = set(layer.objects)
    selectable = getattr(context, "selectable_objects", None)
    selectable = set(selectable) if selectable is not None else in_layer
    area = _viewport(context)
    space = area.spaces.active if area else None
    available = []
    for key in keys:
        obj = resolved.get(key)
        if (obj is not None and obj in in_layer and obj in selectable
                and not obj.hide_select and obj.visible_get(view_layer=layer, viewport=space)):
            available.append(obj)
    if not available:
        return 0, len(keys)
    previous_selection = tuple(getattr(context, "selected_objects", ()) or ())
    chosen = []
    for obj in available:
        try:
            obj.select_set(True, view_layer=layer)
            if obj.select_get(view_layer=layer):
                chosen.append(obj)
        except RuntimeError:
            continue
    if chosen:
        wanted = set(chosen)
        for obj in previous_selection:
            if obj in in_layer and obj not in wanted:
                try:
                    obj.select_set(False, view_layer=layer)
                except RuntimeError:
                    pass
        layer.objects.active = chosen[0]
    _redraw(context)
    return len(chosen), len(keys) - len(chosen)


def _frame_selected(context):
    area = _viewport(context)
    if area is None:
        raise ValueError("No 3D Viewport available")
    region = next((region for region in area.regions if region.type == "WINDOW"), None)
    if region is None:
        raise ValueError("No Viewport region available")
    with context.temp_override(area=area, region=region):
        if not bpy.ops.view3d.view_selected.poll():
            raise ValueError("Frame Selected is unavailable in this context")
        bpy.ops.view3d.view_selected(use_all_regions=False)


def _report_text(report):
    lines = ["ACT Data-block Users — stored ID references",
             f"Direct IDs: {report['direct_count']} | Objects: {report['object_count']} | "
             f"All IDs: {len(report['rows'])} | Scan: {report['elapsed']:.3f}s", ""]
    for root in report["roots"]:
        lines.append(f"ROOT: {root['name']} [{root['kind']}] | Blender users: {root['users']}")
        if root["flags"]:
            lines.append("  " + ", ".join(root["flags"]))
        if root["library"] or root["filepath"]:
            lines.append("  " + (root["library"] or root["filepath"]))
    lines.append("")
    for row in report["rows"]:
        lines.append(f"{'Direct' if row['direct'] else 'Indirect'}: {row['name']} [{row['kind']}]")
        if row["status"]:
            lines.append("  " + row["status"])
        if row["scenes"]:
            lines.append("  Scenes: " + ", ".join(name for _, name in row["scenes"]))
        if row["collections"]:
            lines.append("  Collections: " + ", ".join(row["collections"]))
        if row["library"]:
            lines.append("  Library: " + row["library"])
        for path in row["paths"]:
            lines.append("  Path:")
            for _, name, kind, edge in path:
                lines.append(f"    {edge + ' -> ' if edge else ''}{name} [{kind}]")
        if row["root_count"] > len(row["paths"]):
            lines.append(f"  +{row['root_count'] - len(row['paths'])} additional root paths")
    return "\n".join(lines)


class OUTLINER_OT_act_find_users(bpy.types.Operator):
    bl_idname = "outliner.act_find_users"
    bl_label = "Find Users"
    bl_description = "Find direct and indirect users of selected Outliner data-blocks; keep results in the Data-block Finder panel"

    @classmethod
    def poll(cls, context):
        return _finder_enabled(context) and bool(_outliner_ids(context))

    def execute(self, context):
        try:
            report = _set_result(context, _outliner_ids(context))
            opened = show_panel(context)
            location = f"{_finder_category()} > Data-block Finder"
            suffix = f"; {location}" if opened else f"; open {location} in a 3D Viewport"
            self.report({"INFO"}, f"Found {report['object_count']} objects, "
                        f"{len(report['rows'])} user IDs{suffix}")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class WM_OT_act_data_users_open(bpy.types.Operator):
    bl_idname = "wm.act_data_users_open"
    bl_label = "Find Data-block Users"
    bl_description = "Open the configured sidebar with the Data-block Finder section"

    @classmethod
    def poll(cls, context):
        return _finder_enabled(context)

    def execute(self, context):
        if not show_panel(context):
            self.report({"WARNING"}, f"Open a 3D Viewport and select {_finder_category()} > Data-block Finder")
            return {"CANCELLED"}
        return {"FINISHED"}


class WM_OT_act_data_users_action(bpy.types.Operator):
    bl_idname = "wm.act_data_users_action"
    bl_label = "Data-block Users"
    bl_options = {"INTERNAL"}

    action: EnumProperty(items=(
        ("PICK", "Find Users", ""), ("REFRESH", "Refresh", ""),
        ("BACK", "Back", ""), ("CLEAR", "Clear", ""),
        ("INSPECT", "Find Users of This ID", ""), ("DETAIL", "Show Path", ""),
        ("INSPECT_ACTIVE", "Find Users of Active Row", ""),
        ("SELECT_ACTIVE", "Select Active Row", ""),
        ("SELECT", "Select Objects", ""), ("SELECT_ONE", "Select Object", ""),
        ("FRAME", "Frame Selected", ""), ("COPY", "Copy Report", ""),
        ("PAGE", "Change Page", ""),
    ), options={"SKIP_SAVE"})
    key: StringProperty(options={"SKIP_SAVE"})
    delta: IntProperty(default=0, options={"SKIP_SAVE"})

    @classmethod
    def description(cls, _context, properties):
        return {
            "SELECT": "Select matching objects in the active View Layer; do not reveal hidden data",
            "SELECT_ONE": "Select this object in the active View Layer if selectable",
            "INSPECT": "Use this data-block as a new search root; Back restores the previous root",
            "INSPECT_ACTIVE": "Find users of the active list row",
            "SELECT_ACTIVE": "Select the active list object in the current View Layer",
            "COPY": "Copy the full report and representative paths to the clipboard",
            "REFRESH": "Rebuild the report using the original search roots",
            "CLEAR": "Clear the result and search history",
        }.get(properties.action, "Inspect stored data-block relationships")

    def execute(self, context):
        global _result, _indexed_rows, _row_lookup
        settings = _settings(context)
        try:
            if self.action == "PICK":
                report = _search_picker(context)
                self.report({"INFO"}, f"Found {report['object_count']} objects")
            elif self.action == "CLEAR":
                _result = None
                _indexed_rows = ()
                _row_lookup = {}
                _history.clear()
                settings.detail_key = ""
                settings.page = 0
                _rebuild_display(context)
            elif self.action == "REFRESH":
                if _result is not None:
                    _scan_keys(context, _root_keys(_result), preserve_filters=True)
            elif self.action == "BACK":
                if _history:
                    _scan_keys(context, _history[-1])
                    _history.pop()
            elif self.action == "INSPECT":
                _scan_keys(context, (self.key,), remember=True)
            elif self.action == "INSPECT_ACTIVE":
                key = _active_key(settings)
                if key:
                    _scan_keys(context, (key,), remember=True)
            elif self.action == "DETAIL":
                for index, item in enumerate(settings.display_rows):
                    if item.key == self.key:
                        settings.active_index = index
                        break
                settings.show_details = True
            elif self.action == "PAGE":
                settings.page = min(max(0, settings.page + self.delta), _page_count() - 1)
                _fill_page(settings)
            elif self.action in {"SELECT", "SELECT_ONE", "SELECT_ACTIVE"}:
                if self.action == "SELECT_ACTIVE":
                    key = _active_key(settings)
                    row = _row_lookup.get(key)
                    keys = [key] if row is not None and row["object"] else []
                elif self.action == "SELECT_ONE":
                    keys = [self.key]
                else:
                    keys = [row["key"] for row in _object_rows]
                count, skipped = _select_objects(context, keys)
                self.report({"INFO"} if count else {"WARNING"},
                            f"Selected {count} objects; {skipped} unavailable in this View Layer")
            elif self.action == "FRAME":
                _frame_selected(context)
            elif self.action == "COPY" and _result is not None:
                context.window_manager.clipboard = _report_text(_result)
                self.report({"INFO"}, "Data-block user report copied")
            _redraw(context)
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


def _button(layout, action, text="", icon="NONE", key="", delta=0):
    op = layout.operator(WM_OT_act_data_users_action.bl_idname, text=text, icon=icon)
    op.action = action
    if key:
        op.key = key
    if delta:
        op.delta = delta
    return op


def _draw_paths(layout, row):
    box = layout.box()
    head = box.row()
    head.label(text=row["name"], icon=row["icon"])
    _button(head, "INSPECT", icon="VIEWZOOM", key=row["key"])
    box.label(text=f"{row['kind']} | {'Direct' if row['direct'] else 'Indirect'}")
    if row["status"]:
        box.label(text=row["status"])
    if row["flags"]:
        box.label(text=", ".join(row["flags"]), icon="INFO")
    if row["library"]:
        box.label(text=row["library"], icon="LIBRARY_DATA_DIRECT")
    if row["scenes"]:
        box.label(text="Scenes:")
        for _, name in row["scenes"][:8]:
            box.label(text=name, icon="SCENE_DATA")
    if row["collections"]:
        box.label(text="Collections:")
        for name in row["collections"][:8]:
            box.label(text=name, icon="OUTLINER_COLLECTION")
    for path in row["paths"]:
        col = box.column(align=True)
        col.separator()
        for key, name, kind, edge in path:
            if edge and edge != "Root":
                col.label(text=edge)
            if key:
                _button(col, "INSPECT", text=name, key=key)
            else:
                col.label(text=name)
    if row["root_count"] > len(row["paths"]):
        box.label(text=f"+{row['root_count'] - len(row['paths'])} other root paths")
    box.label(text="One shortest path per root.", icon="INFO")


class ACT_UL_data_users(bpy.types.UIList):
    """Native list selection; no operator construction or scene scans per row."""

    def draw_item(self, context, layout, data, item, icon,
                  active_data, active_propname, index=0, flt_flag=0):
        row = layout.row(align=True)
        row.label(text=item.name, icon=item.icon_name)
        if item.status and item.status != "Visible":
            row.label(text="", icon="INFO")

    def draw_filter(self, context, layout):
        # The Finder already has a filter above the paginated list.
        pass


class VIEW3D_PT_act_data_block_finder_panel(bpy.types.Panel):
    bl_label = "Data-block Finder"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = CATEGORY
    # New panel ID intentionally ignores the previous experimental layout's
    # saved sort position. Register after the existing ACT panels.
    bl_order = 100

    @classmethod
    def poll(cls, context):
        return _finder_enabled(context)

    def draw(self, context):
        started = perf_counter()
        try:
            self.draw_content(context)
        finally:
            _record_draw(perf_counter() - started)

    def draw_content(self, context):
        layout = self.layout
        settings = _settings(context)
        pick = layout.box()
        pick.prop(settings, "resource_type", text="Type")
        if hasattr(bpy.data, settings.resource_type):
            pick.prop_search(settings, "resource_name", bpy.data, settings.resource_type, text="")
        else:
            pick.label(text="Data type unavailable")
        _button(pick, "PICK", text="Find Users", icon="VIEWZOOM")

        report = _result
        if report is None:
            layout.label(text="Or right-click an ID in Outliner.")
            layout.label(text="Find Users keeps results here.")
            return
        header = layout.row(align=True)
        back = header.row(align=True)
        back.enabled = bool(_history)
        _button(back, "BACK", icon="LOOP_BACK")
        _button(header, "REFRESH", icon="FILE_REFRESH")
        _button(header, "COPY", icon="COPYDOWN")
        _button(header, "CLEAR", icon="X")
        roots = layout.box()
        for root in report["roots"][:4]:
            roots.label(text=root["name"], icon=root["icon"])
            roots.label(text=f"{root['kind']} | ID users: {root['users']}")
            if root["flags"]:
                roots.label(text=", ".join(root["flags"]), icon="INFO")
            if root["library"] or root["filepath"]:
                roots.label(text=root["library"] or root["filepath"])
            if root["packed"]:
                roots.label(text="Packed image")
        if len(report["roots"]) > 4:
            roots.label(text=f"+{len(report['roots']) - 4} more roots")
        roots.label(text=f"Direct: {report['direct_count']} | Objects: {report['object_count']}")
        roots.label(text=f"All IDs: {len(report['rows'])} | {report['elapsed']:.3f}s")
        if not report["rows"]:
            layout.label(text="No stored user IDs found.")
            layout.label(text="Check Fake User / Asset flags above.")
        elif not report["object_count"]:
            layout.label(text="No referencing objects; inspect ID users.")
        layout.prop(settings, "view", expand=True)
        layout.prop(settings, "scope", text="Objects")
        layout.prop(settings, "query", text="", icon="VIEWZOOM")
        total_pages = _page_count()
        page = min(settings.page, total_pages - 1)
        box = layout.box()
        nav = box.row(align=True)
        prev = nav.row(align=True)
        prev.enabled = page > 0
        _button(prev, "PAGE", icon="TRIA_LEFT", delta=-1)
        nav.label(text=f"{page + 1}/{total_pages} ({len(_display_rows)})")
        nxt = nav.row(align=True)
        nxt.enabled = page + 1 < total_pages
        _button(nxt, "PAGE", icon="TRIA_RIGHT", delta=1)
        if _display_rows:
            visible = max(3, min(PAGE_SIZE, len(settings.display_rows)))
            box.template_list("ACT_UL_data_users", "results", settings, "display_rows",
                              settings, "active_index", rows=visible, maxrows=PAGE_SIZE)
        else:
            box.label(text="No matching results")

        detail = _row_lookup.get(_active_key(settings))
        row_actions = box.row(align=True)
        select_one = row_actions.row(align=True)
        select_one.enabled = bool(detail and detail["object"])
        _button(select_one, "SELECT_ACTIVE", text="Select", icon="RESTRICT_SELECT_OFF")
        inspect_one = row_actions.row(align=True)
        inspect_one.enabled = detail is not None
        _button(inspect_one, "INSPECT_ACTIVE", text="Find Users", icon="VIEWZOOM")

        actions = layout.row(align=True)
        select_all = actions.row(align=True)
        select_all.enabled = bool(_object_rows)
        _button(select_all, "SELECT", text="Select Objects")
        _button(actions, "FRAME", icon="ZOOM_SELECTED")
        layout.prop(settings, "show_details")
        if settings.show_details:
            if detail is not None:
                _draw_paths(layout, detail)
            else:
                layout.label(text="Click a result to inspect its path.")
        if settings.scope != "FILE":
            layout.label(text="Refresh to update object scope.", icon="INFO")
        layout.label(text="Stored references; Refresh after edits.", icon="INFO")


def draw_outliner_find_users(self, context):
    if _finder_enabled(context) and _outliner_ids(context):
        self.layout.separator()
        self.layout.operator(OUTLINER_OT_act_find_users.bl_idname, icon="VIEWZOOM")


@persistent
def invalidate_report(*_args):
    global _result, _generation, _indexed_rows, _row_lookup, _display_rows, _object_rows
    global _profile_enabled, _profile_first
    _result = None
    _indexed_rows = _display_rows = _object_rows = ()
    _row_lookup = {}
    _profile_enabled = _profile_first = False
    _history.clear()
    _generation += 1


classes = (ACTDataUsersListItem, ACTDataUsersSettings, OUTLINER_OT_act_find_users,
           WM_OT_act_data_users_open, WM_OT_act_data_users_action,
           ACT_UL_data_users, VIEW3D_PT_act_data_block_finder_panel)


def register():
    global _registered
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.act_data_users = PointerProperty(type=ACTDataUsersSettings)
    for name in MENU_NAMES:
        menu = getattr(bpy.types, name, None)
        if menu is not None:
            menu.append(draw_outliner_find_users)
            _menus.append(menu)
    for handlers in (bpy.app.handlers.load_post, bpy.app.handlers.undo_post,
                     bpy.app.handlers.redo_post):
        if invalidate_report not in handlers:
            handlers.append(invalidate_report)
    _registered = True


def unregister():
    global _registered
    _registered = False
    invalidate_report()
    for callback in tuple(_panel_timers):
        if bpy.app.timers.is_registered(callback):
            bpy.app.timers.unregister(callback)
    _panel_timers.clear()
    for handlers in (bpy.app.handlers.load_post, bpy.app.handlers.undo_post,
                     bpy.app.handlers.redo_post):
        if invalidate_report in handlers:
            handlers.remove(invalidate_report)
    for menu in reversed(_menus):
        menu.remove(draw_outliner_find_users)
    _menus.clear()
    if hasattr(bpy.types.WindowManager, "act_data_users"):
        del bpy.types.WindowManager.act_data_users
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
