"""Persistent, non-modal Data-block Finder panel in ACT.

Outliner commands only build a snapshot and show a normal View3D sidebar.
No modal operator, draw handler, depsgraph handler, or periodic scanning.
"""
import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty, PointerProperty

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


def _reset_page(self, _context):
    self.page = 0


def _change_type(self, _context):
    self.resource_name = ""


class ACTDataUsersSettings(bpy.types.PropertyGroup):
    resource_type: EnumProperty(name="Data Type", items=PICKER_TYPES, default="materials",
                                update=_change_type, options={"SKIP_SAVE"})
    resource_name: StringProperty(name="Data-block", options={"SKIP_SAVE"})
    view: EnumProperty(name="Results", items=(
        ("OBJECTS", "Objects", "Referencing objects"),
        ("DIRECT", "Direct", "Direct ID users"),
        ("ALL", "All", "Direct and indirect ID users"),
        ("LOCATIONS", "Places", "Collections and scenes"),
    ), default="OBJECTS", update=_reset_page, options={"SKIP_SAVE"})
    scope: EnumProperty(name="Object Scope", items=(
        ("FILE", "Entire File", "Objects in all loaded scenes and data"),
        ("SCENE", "Current Scene", "Objects belonging to the active scene"),
        ("SELECTED", "Only Selected", "Filter results by current object selection"),
    ), default="FILE", update=_reset_page, options={"SKIP_SAVE"})
    query: StringProperty(name="Filter", update=_reset_page, options={"SKIP_SAVE"})
    page: IntProperty(default=0, min=0, options={"SKIP_SAVE"})
    detail_key: StringProperty(options={"SKIP_SAVE"})
    show_details: BoolProperty(name="Show Paths", default=True, options={"SKIP_SAVE"})


def _root_keys(report):
    return tuple(root["key"] for root in report["roots"])


def _set_result(context, roots, remember=True, preserve_filters=False):
    global _result
    report = inspector.inspect_users(roots, context)
    if remember and _result is not None and _root_keys(_result) != _root_keys(report):
        _history.append(_root_keys(_result))
        del _history[:-20]
    _result = report
    settings = _settings(context)
    if not preserve_filters:
        settings.view = "OBJECTS" if report["object_count"] else "ALL"
        settings.page = 0
        settings.query = ""
        settings.detail_key = ""
    elif not any(row["key"] == settings.detail_key for row in report["rows"]):
        settings.detail_key = ""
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


def _filtered_rows(context, object_only=False):
    if _result is None:
        return []
    settings = _settings(context)
    scene_key = inspector.id_key(context.scene) if context.scene else ""
    selected = _selected_keys(context) if settings.scope == "SELECTED" else set()
    query = settings.query.casefold().strip()
    rows = []
    for row in _result["rows"]:
        if object_only or settings.view == "OBJECTS":
            if not row["object"]:
                continue
        elif settings.view == "DIRECT" and not row["direct"]:
            continue
        elif settings.view == "LOCATIONS" and not row["location"]:
            continue
        if row["object"]:
            if settings.scope == "SCENE" and not any(key == scene_key for key, _ in row["scenes"]):
                continue
            if settings.scope == "SELECTED" and row["key"] not in selected:
                continue
        haystack = " ".join([row["name"], row["kind"], row["status"], row["library"],
                             *row["collections"], *(name for _, name in row["scenes"]),
                             *row["flags"]]).casefold()
        if query and query not in haystack:
            continue
        rows.append(row)
    return rows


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
            "COPY": "Copy the full report and representative paths to the clipboard",
            "REFRESH": "Rebuild the report using the original search roots",
            "CLEAR": "Clear the result and search history",
        }.get(properties.action, "Inspect stored data-block relationships")

    def execute(self, context):
        global _result
        settings = _settings(context)
        try:
            if self.action == "PICK":
                report = _search_picker(context)
                self.report({"INFO"}, f"Found {report['object_count']} objects")
            elif self.action == "CLEAR":
                _result = None
                _history.clear()
                settings.detail_key = ""
                settings.page = 0
            elif self.action == "REFRESH":
                if _result is not None:
                    _scan_keys(context, _root_keys(_result), preserve_filters=True)
            elif self.action == "BACK":
                if _history:
                    _scan_keys(context, _history[-1])
                    _history.pop()
            elif self.action == "INSPECT":
                _scan_keys(context, (self.key,), remember=True)
            elif self.action == "DETAIL":
                settings.detail_key = "" if settings.detail_key == self.key else self.key
                settings.show_details = True
            elif self.action == "PAGE":
                settings.page = max(0, settings.page + self.delta)
            elif self.action in {"SELECT", "SELECT_ONE"}:
                keys = [self.key] if self.action == "SELECT_ONE" else [
                    row["key"] for row in _filtered_rows(context, object_only=True)]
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
    op.key = key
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
        rows = _filtered_rows(context)
        total_pages = max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE)
        page = min(settings.page, total_pages - 1)
        listed = rows[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
        box = layout.box()
        nav = box.row(align=True)
        prev = nav.row(align=True)
        prev.enabled = page > 0
        _button(prev, "PAGE", icon="TRIA_LEFT", delta=page - settings.page - 1)
        nav.label(text=f"{page + 1}/{total_pages} ({len(rows)})")
        nxt = nav.row(align=True)
        nxt.enabled = page + 1 < total_pages
        _button(nxt, "PAGE", icon="TRIA_RIGHT", delta=page - settings.page + 1)
        for row in listed:
            line = box.row(align=True)
            _button(line, "DETAIL", text=row["name"], icon=row["icon"], key=row["key"])
            if row["object"]:
                _button(line, "SELECT_ONE", icon="RESTRICT_SELECT_OFF", key=row["key"])
            _button(line, "INSPECT", icon="VIEWZOOM", key=row["key"])
            if row["status"] and row["status"] != "Visible":
                box.label(text=row["status"], icon="INFO")
        if not listed:
            box.label(text="No matching results")
        actions = layout.row(align=True)
        _button(actions, "SELECT", text="Select Objects")
        _button(actions, "FRAME", icon="ZOOM_SELECTED")
        layout.prop(settings, "show_details")
        if settings.show_details:
            detail = next((row for row in report["rows"] if row["key"] == settings.detail_key), None)
            if detail is not None:
                _draw_paths(layout, detail)
            else:
                layout.label(text="Click a result to inspect its path.")
        layout.label(text="Stored references; Refresh after edits.", icon="INFO")


def draw_outliner_find_users(self, context):
    if _finder_enabled(context) and _outliner_ids(context):
        self.layout.separator()
        self.layout.operator(OUTLINER_OT_act_find_users.bl_idname, icon="VIEWZOOM")


@persistent
def invalidate_report(*_args):
    global _result, _generation
    _result = None
    _history.clear()
    _generation += 1


classes = (ACTDataUsersSettings, OUTLINER_OT_act_find_users,
           WM_OT_act_data_users_open, WM_OT_act_data_users_action,
           VIEW3D_PT_act_data_block_finder_panel)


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
