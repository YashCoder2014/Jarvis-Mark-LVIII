"""
screen_clicker_brige.py
Bridge module integrating Jarvis 2.0 screen_clicker and screen_vision
into JARVIS Mark LVIII's actions/ folder with confirmation gates and learning memory.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
from typing import Any

# Support both plain names and _2 suffix names if files were renamed
try:
    from actions import screen_clicker as _sc
    from actions import screen_vision as _sv

    from actions import learning_memory as _lm
except Exception:
    _lm = None

try:
    from core import confirm as _confirm
except Exception:
    _confirm = None

RISKY_WORDS = (
    "delete",
    "remove",
    "send",
    "publish",
    "format",
    "shutdown",
    "restart",
    "uninstall",
)


def _run_coro(coro: Any) -> Any:
    """Safely executes an async coroutine from a sync context."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            return ex.submit(asyncio.run, coro).result()
    return asyncio.run(coro)


def _record_learning(target: str, x: int, y: int, ok: bool) -> None:
    """Records click outcome in Mark LVIII learning memory if available."""
    if _lm is None or not target:
        return
    for fn_name in ("record_playbook_result", "save_coordinate", "log_outcome"):
        fn = getattr(_lm, fn_name, None)
        if callable(fn):
            try:
                fn(target=target, x=x, y=y, success=ok)
                return
            except Exception:
                pass


def vision_click(target: str, click_type: str = "single") -> dict[str, Any]:
    """
    Locates a UI element using Jarvis 2.0 screen_clicker and clicks it.
    Enforces Mark LVIII confirmation gate on risky targets and logs outcome.
    """
    clean_target = (target or "").strip()
    kind = (click_type or "single").strip().lower()
    if not clean_target:
        return {"status": "failed", "error": "Missing target"}

    if any(w in clean_target.lower() for w in RISKY_WORDS):
        if _confirm is not None and callable(getattr(_confirm, "request_confirmation", None)):
            return {"status": "ask", "action": kind, "target": clean_target}

    x, y, label = _sc.locate_element_coordinates(clean_target)
    if x < 0 or y < 0:
        _record_learning(clean_target, -1, -1, False)
        return {"status": "failed", "error": f"Target not found: {clean_target}"}

    if kind == "double":
        detail = _sc.double_click_on_screen(clean_target)
    elif kind == "right":
        detail = _sc.right_click_on_screen(clean_target)
    else:
        detail = _sc.click_on_screen(clean_target, click_type="single")

    _record_learning(clean_target, x, y, True)
    return {
        "status": "done",
        "target": label or clean_target,
        "coords": [x, y],
        "detail": detail,
    }


def hover_element(target: str) -> dict[str, Any]:
    """Moves the cursor to hover over a UI element without clicking."""
    clean_target = (target or "").strip()
    if not clean_target:
        return {"status": "failed", "error": "Missing target"}
    detail = _sc.move_cursor_to_element(clean_target)
    return {"status": "done", "target": clean_target, "detail": detail}


def analyze_and_find(element_name: str, active_window_only: bool = False) -> str:
    """Uses Jarvis 2.0 screen_vision to locate an element and return its coordinates."""
    return _run_coro(
        _sv.find_ui_element(element_name, active_window_only=active_window_only)
    )
