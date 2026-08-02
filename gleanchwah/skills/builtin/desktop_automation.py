skill_meta = {
    "name": "desktop_automation",
    "description": "桌面操控——截图、点击、输入、快捷键、窗口管理。三层策略：UIA(精准) → pyautogui(通用) → 视觉(兜底)，操作前经 SafetyGate 审批。",
    "category": "system",
    "version": "1.0.0",
}


def _do_screenshot(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    if not backend.available:
        return "[desktop_automation] pyautogui 未安装"
    img = backend.screenshot()
    return f"data:image/png;base64,{img}" if img else "截图失败"


def _do_region_screenshot(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    region = args.get("region")
    if region and len(region) == 4:
        img = backend.screenshot(region=tuple(region))
    else:
        img = backend.screenshot()
    return f"data:image/png;base64,{img}" if img else "截图失败"


def _do_click(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    if not backend.available:
        return "[desktop_automation] pyautogui 未安装"
    if "x" in args and "y" in args:
        ok = backend.click_at(args["x"], args["y"], button=args.get("button", "left"))
        return f"已点击坐标 ({args['x']},{args['y']})" if ok else "点击失败"
    if args.get("image_path"):
        pos = backend.find_on_screen(args["image_path"], confidence=args.get("confidence", 0.9))
        if pos:
            ok = backend.click_at(pos[0], pos[1])
            return f"已点击模板匹配位置 ({pos[0]},{pos[1]})" if ok else "点击失败"
        return f"未找到模板: {args['image_path']}"
    return "click 需要 x,y 坐标或 image_path 模板路径"


def _do_coord_action(args: dict, target: str, action_name: str, fn_name: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    if "x" in args and "y" in args:
        fn = getattr(backend, fn_name)
        ok = fn(args["x"], args["y"])
        return f"已{action_name} ({args['x']},{args['y']})" if ok else f"{action_name}失败"
    return f"{action_name} 需要 x,y 坐标"


def _do_move(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    if "x" in args and "y" in args:
        ok = backend.move_to(args["x"], args["y"], duration=args.get("duration", 0.5))
        return f"已移动鼠标到 ({args['x']},{args['y']})" if ok else "移动失败"
    return "move 需要 x,y 坐标"


def _do_drag(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    if "x" in args and "y" in args:
        ok = backend.drag_to(args["x"], args["y"], duration=args.get("duration", 0.5))
        return f"已拖拽到 ({args['x']},{args['y']})" if ok else "拖拽失败"
    return "drag 需要 x,y 坐标"


def _do_type(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    text = args.get("text", target)
    if not text:
        return "type 需要 text 参数"
    ok = backend.type_text(text, interval=args.get("interval", 0.02))
    return f"已输入 {len(text)} 个字符" if ok else "输入失败"


def _do_press_key(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    key = args.get("key", target)
    if not key:
        return "press_key 需要 key 参数"
    ok = backend.press_key(key)
    return f"已按下 {key}" if ok else "按键失败"


def _do_hotkey(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    keys = args.get("keys", [])
    if isinstance(keys, str):
        keys = keys.split("+")
    if not keys:
        return "hotkey 需要 keys 参数（如 ctrl+c）"
    ok = backend.hotkey(*keys)
    combo = "+".join(keys)
    return f"已执行快捷键 {combo}" if ok else f"快捷键 {combo} 失败"


def _do_scroll(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    direction = args.get("direction", "up")
    amount = args.get("amount", 3)
    ok = backend.scroll_down(amount) if direction == "down" else backend.scroll(amount)  # noqa: SIM108
    return f"已向{direction}滚动 {amount} 格" if ok else "滚动失败"


def _do_get_position(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    pos = backend.get_position()
    return f"当前鼠标位置: ({pos[0]},{pos[1]})" if pos else "无法获取鼠标位置"


def _do_get_screen_size(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    size = backend.screen_size
    return f"屏幕尺寸: {size[0]}x{size[1]}" if size else "无法获取屏幕尺寸"


def _do_find_window(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    if not backend.available:
        return "[desktop_automation] pyautogui 未安装"
    titles = backend.get_all_window_titles()
    query = args.get("query", target).lower() if target or args.get("query") else ""
    if query:
        matches = [t for t in titles if query in t.lower()]
        if matches:
            return f"找到 {len(matches)} 个匹配窗口:\n" + "\n".join(
                f"  - {t}" for t in matches[:10]
            )
        return f"未找到包含 '{query}' 的窗口"
    return f"共 {len(titles)} 个窗口:\n" + "\n".join(f"  - {t}" for t in titles[:20])


def _do_find_on_screen(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    image_path = args.get("image_path", target)
    if not image_path:
        return "find_on_screen 需要 image_path 参数"
    pos = backend.find_on_screen(
        image_path,
        confidence=args.get("confidence", 0.9),
        grayscale=args.get("grayscale", False),
    )
    if pos:
        return f"找到模板: ({pos[0]},{pos[1]})"
    all_pos = backend.find_all_on_screen(image_path, confidence=args.get("confidence", 0.9))
    if all_pos:
        return f"找到 {len(all_pos)} 个匹配:\n" + "\n".join(
            f"  - ({x},{y})" for x, y in all_pos[:10]
        )
    return f"未找到模板: {image_path}"


def _do_alert(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    text = args.get("text", target)
    ok = backend.alert(text or "GleanChwah 桌面操控")
    return "已显示弹窗" if ok else "弹窗失败"


def _do_confirm(args: dict, target: str) -> str:
    from gleanchwah.core.uia.pyautogui_backend import PyAutoGuiBackend

    backend = PyAutoGuiBackend()
    text = args.get("text", target)
    ok = backend.confirm(text or "确认操作？")
    return "用户确认" if ok else "用户取消"


_ACTION_HANDLERS: dict[str, object] = {
    "screenshot": _do_screenshot,
    "region_screenshot": _do_region_screenshot,
    "click": _do_click,
    "double_click": lambda a, t: _do_coord_action(a, t, "双击", "double_click_at"),
    "right_click": lambda a, t: _do_coord_action(a, t, "右键", "right_click_at"),
    "move": _do_move,
    "drag": _do_drag,
    "type": _do_type,
    "press_key": _do_press_key,
    "hotkey": _do_hotkey,
    "scroll": _do_scroll,
    "get_position": _do_get_position,
    "get_screen_size": _do_get_screen_size,
    "find_window": _do_find_window,
    "find_on_screen": _do_find_on_screen,
    "alert": _do_alert,
    "confirm": _do_confirm,
}

_SUPPORTED_ACTIONS = "screenshot/click/type/hotkey/scroll/find_window/find_on_screen/alert/confirm/get_position/get_screen_size/move/drag/double_click/right_click/press_key/region_screenshot"


async def execute(args: dict, context: dict) -> str:
    """桌面操控技能入口。

    支持的操作：screenshot, click, type, hotkey, scroll, find_window,
    find_on_screen, alert, confirm, get_position, get_screen_size,
    move, drag, double_click, right_click, press_key, region_screenshot
    """
    action = args.get("action", "screenshot")
    target = args.get("target", "")

    from gleanchwah.core.permissions_v2 import PermissionMode
    from gleanchwah.core.uia.safety_gate import SafetyGate

    gate = SafetyGate(mode=PermissionMode.INTERACTIVE)
    decision = await gate.request_permission(
        action=action,
        target=target,
        app_name=args.get("app_name", ""),
    )
    if decision.decision != "allow":
        return f"操作被拒绝：{decision.reason}"

    handler = _ACTION_HANDLERS.get(action)
    if handler is None:
        return f"[desktop_automation] 未知操作: {action!r}。支持: {_SUPPORTED_ACTIONS}"
    return handler(args, target)  # type: ignore[no-any-return]
