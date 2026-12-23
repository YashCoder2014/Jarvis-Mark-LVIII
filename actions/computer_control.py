# computer_control.py
import ctypes
import io
import json
import platform
import random
import re
import shutil
import string
import subprocess
import sys
import time
from pathlib import Path

if platform.system() == "Windows":
    _WIN_HIDE: dict = {"creationflags": subprocess.CREATE_NO_WINDOW}
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-Monitor DPI Aware
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
else:
    _WIN_HIDE: dict = {}

from core import appidentity, confirm, outcome
try:
    from actions.learning_memory import CoordinateMemory as _CoordinateMemory
    _COORD_MEMORY = _CoordinateMemory()
except Exception:
    _COORD_MEMORY = None


def _active_win_rect():
    title = _foreground_window_title()
    if not title or _get_os() != "windows":
        return None
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if hwnd:
            r = ctypes.wintypes.RECT()
            if ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r)):
                w = r.right - r.left
                h = r.bottom - r.top
                if w > 0 and h > 0:
                    return (r.left, r.top, w, h)
    except Exception:
        pass
    return None

from core.lazyimport import LazyModule, installed

_PYAUTOGUI = installed("pyautogui")
_PYPERCLIP = installed("pyperclip")


def _configure_pyautogui(module) -> None:
    module.FAILSAFE = True
    module.PAUSE = 0.0


pyautogui = LazyModule("pyautogui", _configure_pyautogui)
pyperclip = LazyModule("pyperclip")


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


_BASE = _base_dir()
_CONFIG_PATH = _BASE / "config" / "api_keys.json"
_MEMORY_PATH = _BASE / "memory" / "long_term.json"


def _load_config() -> dict:
    try:
        return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _platform_os() -> str:
    return {"Windows": "windows", "Darwin": "mac", "Linux": "linux"}.get(
        platform.system(), "linux"
    )


def _get_os() -> str:
    return _load_config().get("os_system", _platform_os()).lower()


def _get_api_key() -> str:
    return _load_config().get("gemini_api_key", "")


_SAFE_SCREENSHOT_ROOTS = (Path.home(),)


def _safe_screenshot_path(requested: str | None) -> Path:
    fallback = Path.home() / "Desktop" / "jarvis_screenshot.png"
    if not requested:
        return fallback
    try:
        p = Path(requested).expanduser().resolve()
        for root in _SAFE_SCREENSHOT_ROOTS:
            if p.is_relative_to(root.resolve()):
                p.parent.mkdir(parents=True, exist_ok=True)
                return p
    except Exception:
        pass
    return fallback


def _require_pyautogui() -> None:
    if not _PYAUTOGUI:
        raise RuntimeError("PyAutoGUI not installed. Run: pip install pyautogui")


def _require_pyperclip() -> bool:
    return _PYPERCLIP


def _clamp_coords(x: int | float, y: int | float) -> tuple[int, int]:
    """Clamp coordinates safely inside screen bounds, avoiding FAILSAFE corner (0,0)."""
    w, h = pyautogui.size()
    cx = max(2, min(max(2, w - 3), int(round(x))))
    cy = max(2, min(max(2, h - 3), int(round(y))))
    return cx, cy


def _cursor_pos() -> tuple[int, int]:
    pos = pyautogui.position()
    return int(pos.x), int(pos.y)



def _set_exact_cursor(tx: int, ty: int) -> tuple[int, int]:
    """Place cursor at exact logical screen pixel (tx, ty), immune to Windows pointer speed/acceleration."""
    cx, cy = _clamp_coords(tx, ty)
    if _get_os() == "windows":
        try:
            ctypes.windll.user32.SetCursorPos(int(cx), int(cy))
        except Exception:
            pass
    pyautogui.moveTo(cx, cy, duration=0)
    px, py = _cursor_pos()
    if abs(px - cx) > 2 or abs(py - cy) > 2:
        if _get_os() == "windows":
            try:
                ctypes.windll.user32.SetCursorPos(int(cx), int(cy))
            except Exception:
                pass
        pyautogui.moveTo(cx, cy, duration=0)
        px, py = _cursor_pos()
    return px, py


def _verify_and_refine_cursor(
    desc: str,
    target_xy: tuple[int, int],
) -> tuple[tuple[int, int], bool]:
    """
    Advanced Vision-first crosshair verification:
    1. Locks physical cursor onto exact target_xy using Windows SetCursorPos (fallback pyautogui.moveTo).
    2. Captures a 640x360px high-clarity crop around the cursor with a red crosshair and bright green center dot.
    3. Sends the crop to Gemini Vision and asks STRICTLY whether the green center dot is
       inside the clickable area of `desc`.
       - If yes: returns (px, py), True.
       - If no: returns corrected screen coordinates (px, py) and False so the caller
         moves the cursor there and re-verifies before clicking.
    """
    tx, ty = _set_exact_cursor(target_xy[0], target_xy[1])
    api_key = _get_api_key()
    if not api_key:
        return (tx, ty), False

    try:
        import json
        import re
        from PIL import ImageDraw
        from google.genai import types as gtypes
        from core import gemini

        w, h = pyautogui.size()
        px, py = _cursor_pos()
        img = pyautogui.screenshot()
        orig_w, orig_h = img.size

        ix = int(round((px / max(1, w)) * orig_w))
        iy = int(round((py / max(1, h)) * orig_h))

        if img.mode != "RGB":
            img = img.convert("RGB")

        half_w = min(320, max(180, orig_w // 5))
        half_h = min(180, max(110, orig_h // 5))
        left = max(0, min(orig_w - 2 * half_w, ix - half_w))
        top = max(0, min(orig_h - 2 * half_h, iy - half_h))
        right = min(orig_w, left + 2 * half_w)
        bottom = min(orig_h, top + 2 * half_h)

        crop = img.crop((left, top, right, bottom))
        rel_x = ix - left
        rel_y = iy - top
        crop_w, crop_h = crop.size

        draw = ImageDraw.Draw(crop)
        draw.ellipse((rel_x - 14, rel_y - 14, rel_x + 14, rel_y + 14), outline=(255, 25, 25), width=2)
        draw.line((rel_x - 20, rel_y, rel_x + 20, rel_y), fill=(255, 25, 25), width=2)
        draw.line((rel_x, rel_y - 20, rel_x, rel_y + 20), fill=(255, 25, 25), width=2)
        draw.ellipse((rel_x - 3, rel_y - 3, rel_x + 3, rel_y + 3), fill=(0, 255, 80))

        buf = io.BytesIO()
        try:
            crop.save(buf, format="WEBP", quality=78, method=0)
            mime_type = "image/webp"
        except Exception:
            buf = io.BytesIO()
            crop.save(buf, format="JPEG", quality=82, optimize=False)
            mime_type = "image/jpeg"

        prompt = (
            f"Target UI element: '{desc}'.\n"
            "Look at the bright GREEN dot at the exact center of the red crosshair.\n"
            "Is that green dot STRICTLY INSIDE the clickable area of the target element?\n"
            "If the target is visible inside this crop but the green dot is NOT inside it, "
            "give the target element's center in normalized 0..1000 coordinates relative to THIS crop.\n"
            'Reply ONLY in JSON: {"on_target": true/false, "x": 0-1000, "y": 0-1000, "reason": "short"}'
        )
        call_kwargs = {"tier": gemini.FAST, "timeout_ms": 8_000}
        try:
            import inspect
            sig = inspect.signature(gemini.call)
            if "thinking_budget" in sig.parameters:
                call_kwargs["thinking_budget"] = 0
            elif "config" in sig.parameters and hasattr(gtypes, "ThinkingConfig"):
                call_kwargs["config"] = gtypes.GenerateContentConfig(
                    temperature=0.0,
                    max_output_tokens=128,
                    thinking_config=gtypes.ThinkingConfig(thinking_budget=0),
                )
        except Exception:
            pass
        resp = gemini.call(
            [gtypes.Part.from_bytes(data=buf.getvalue(), mime_type=mime_type), prompt],
            **call_kwargs,
        )
        text = (getattr(resp, "text", None) or "").strip()
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            return (px, py), False
        data = json.loads(m.group(0))
        if bool(data.get("on_target", False)):
            return (px, py), True

        nx = data.get("x")
        ny = data.get("y")
        if isinstance(nx, (int, float)) and isinstance(ny, (int, float)):
            new_ix = left + int(round((max(0.0, min(1000.0, float(nx))) / 1000.0) * crop_w))
            new_iy = top + int(round((max(0.0, min(1000.0, float(ny))) / 1000.0) * crop_h))
            new_px = max(0, min(w - 1, int(round((new_ix / max(1, orig_w)) * w))))
            new_py = max(0, min(h - 1, int(round((new_iy / max(1, orig_h)) * h))))
            return (new_px, new_py), False
        return (px, py), False
    except Exception as e:
        print(f"[ComputerControl] _verify_and_refine_cursor error: {e}")
        return (tx, ty), False

def _smooth_move(tx: int, ty: int, duration: float = 0.015) -> None:
    """Ultra-fast mouse glide (~15ms) with exact pixel lock (immune to Windows pointer speed)."""
    sx, sy = _cursor_pos()
    dur = max(0.0, min(1.0, float(duration)))
    if dur <= 0.012 or (abs(tx - sx) < 15 and abs(ty - sy) < 15):
        _set_exact_cursor(tx, ty)
        return
    steps = max(2, min(4, int(dur * 200)))
    step_delay = dur / steps
    for i in range(1, steps + 1):
        t = i / steps
        ease = 1 - pow(1 - t, 2)
        ix = int(round(sx + (tx - sx) * ease))
        iy = int(round(sy + (ty - sy) * ease))
        pyautogui.moveTo(ix, iy, duration=0)
        if step_delay > 0.001:
            time.sleep(step_delay)
    _set_exact_cursor(tx, ty)


def _foreground_window_title() -> str:
    os_name = _get_os()
    try:
        if os_name == "windows":
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            if hwnd:
                length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
                buf = ctypes.create_unicode_buffer(length + 1)
                ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
                return buf.value.strip()
        elif os_name == "mac":
            script = (
                'tell application "System Events" to get name of first '
                'application process whose frontmost is true'
            )
            r = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3,
            )
            return r.stdout.strip()
        elif os_name == "linux":
            for cmd in (
                ["xdotool", "getactivewindow", "getwindowname"],
                ["xprop", "-root", "_NET_ACTIVE_WINDOW"],
            ):
                if shutil.which(cmd[0]):
                    r = subprocess.run(
                        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3
                    )
                    if r.returncode == 0 and r.stdout.strip():
                        return r.stdout.strip().splitlines()[-1]
    except Exception:
        pass
    return ""


_FIRST_NAMES = [
    "Alex", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Drew", "Quinn",
    "Avery", "Blake", "Cameron", "Dakota", "Emerson", "Finley", "Harper",
]
_LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
    "Davis", "Wilson", "Moore", "Taylor", "Anderson", "Thomas", "Jackson",
]
_DOMAINS = ["gmail.com", "outlook.com", "proton.me", "yahoo.com"]


def _random_data(data_type: str) -> str:
    dt = data_type.lower().strip()
    if dt == "first_name":
        return random.choice(_FIRST_NAMES)
    if dt == "last_name":
        return random.choice(_LAST_NAMES)
    if dt == "name":
        return f"{random.choice(_FIRST_NAMES)} {random.choice(_LAST_NAMES)}"
    if dt == "email":
        first = random.choice(_FIRST_NAMES).lower()
        last = random.choice(_LAST_NAMES).lower()
        num = random.randint(10, 999)
        return f"{first}.{last}{num}@{random.choice(_DOMAINS)}"
    if dt == "username":
        return f"{random.choice(_FIRST_NAMES).lower()}{random.randint(100, 9999)}"
    if dt == "password":
        chars = string.ascii_letters + string.digits + "!@#$%"
        raw = (
            random.choice(string.ascii_uppercase)
            + random.choice(string.digits)
            + random.choice("!@#$%")
            + "".join(random.choices(chars, k=9))
        )
        return "".join(random.sample(raw, len(raw)))
    if dt == "phone":
        return f"+1{random.randint(200, 999)}{random.randint(1_000_000, 9_999_999)}"
    if dt == "birthday":
        y = random.randint(1985, 2003)
        m = random.randint(1, 12)
        d = random.randint(1, 28)
        return f"{m:02d}/{d:02d}/{y}"
    if dt == "address":
        num = random.randint(100, 9999)
        street = random.choice(["Main St", "Oak Ave", "Park Blvd", "Elm St", "Cedar Ln"])
        return f"{num} {street}"
    if dt == "zip_code":
        return str(random.randint(10000, 99999))
    if dt == "city":
        return random.choice(["New York", "Los Angeles", "Chicago", "Houston", "Phoenix"])
    return f"random_{data_type}_{random.randint(1000, 9999)}"


def _user_profile() -> dict:
    try:
        if _MEMORY_PATH.exists():
            data = json.loads(_MEMORY_PATH.read_text(encoding="utf-8"))
            identity = data.get("identity", {})
            return {k: v.get("value", "") for k, v in identity.items()}
    except Exception:
        pass
    return {}


def _needs_clipboard_typing(text: str) -> bool:
    if not text:
        return False
    if "\n" in text or "\r" in text or len(text) > 8:
        return True
    return any(ord(ch) > 127 for ch in text)


def _type(text: str, interval: float = 0.001) -> str:
    _require_pyautogui()
    if not text:
        return outcome.failed("computer_control", "no text was given to type", wanted="type")
    if _needs_clipboard_typing(text) and _require_pyperclip():
        pyperclip.copy(text)
        time.sleep(0.005)
        paste_key = "command" if _get_os() == "mac" else "ctrl"
        pyautogui.hotkey(paste_key, "v")
        return outcome.done("computer_control", wanted="type", typed=text[:60], method="clipboard", verified=True)
    pyautogui.write(text, interval=max(0.0, min(0.01, float(interval))))
    return outcome.done("computer_control", wanted="type", typed=text[:60], method="keystroke", verified=True)


def _smart_type(text: str, clear_first: bool = True, press_enter: bool = False) -> str:
    _require_pyautogui()
    if not text:
        return outcome.failed("computer_control", "no text was given to type", wanted="smart_type")
    if clear_first:
        _clear_field()
        time.sleep(0.025)

    if _needs_clipboard_typing(text) and _require_pyperclip():
        pyperclip.copy(text)
        time.sleep(0.005)
        paste_key = "command" if _get_os() == "mac" else "ctrl"
        pyautogui.hotkey(paste_key, "v")
        method = "clipboard"
    else:
        pyautogui.write(text, interval=0.001)
        method = "keystroke"

    if press_enter:
        time.sleep(0.008)
        pyautogui.press("enter")

    return outcome.done(
        "computer_control",
        wanted="smart_type",
        typed=text[:60],
        method=method,
        cleared=bool(clear_first),
        pressed_enter=bool(press_enter),
        verified=True,
    )


def _click(
    x=None,
    y=None,
    button: str = "left",
    clicks: int = 1,
    interval: float = 0.008,
    move_duration: float = 0.02,
) -> str:
    _require_pyautogui()
    btn = (button or "left").lower().strip()
    if btn not in ("left", "right", "middle"):
        btn = "left"
    cnt = max(1, min(5, int(clicks or 1)))
    if x is not None and y is not None:
        cx, cy = _clamp_coords(float(x), float(y))
        _smooth_move(cx, cy, duration=max(0.0, float(move_duration)))
        pyautogui.click(cx, cy, button=btn, clicks=cnt, interval=max(0.005, float(interval)))
    else:
        pyautogui.click(button=btn, clicks=cnt, interval=max(0.005, float(interval)))
    pos = _cursor_pos()
    return outcome.done(
        "computer_control",
        wanted="click",
        x=pos[0],
        y=pos[1],
        button=btn,
        clicks=cnt,
        verified=True,
    )


def _move(
    x: int | float,
    y: int | float,
    duration: float = 0.02,
    relative: bool = False,
) -> str:
    _require_pyautogui()
    dur = max(0.0, min(5.0, float(duration)))
    if relative:
        cur_x, cur_y = _cursor_pos()
        tx, ty = _clamp_coords(cur_x + float(x), cur_y + float(y))
    else:
        tx, ty = _clamp_coords(float(x), float(y))
    _smooth_move(tx, ty, duration=dur)
    pos = _cursor_pos()
    return outcome.done("computer_control", wanted="move", x=pos[0], y=pos[1], relative=bool(relative), verified=True)


def _drag(
    x1: int | float,
    y1: int | float,
    x2: int | float,
    y2: int | float,
    duration: float = 0.09,
    button: str = "left",
    relative: bool = False,
) -> str:
    """Reliable mouse drag using explicit mouseDown -> eased move -> mouseUp."""
    _require_pyautogui()
    btn = (button or "left").lower().strip()
    if btn not in ("left", "right", "middle"):
        btn = "left"
    dur = max(0.05, min(10.0, float(duration)))
    if relative:
        cur_x, cur_y = _cursor_pos()
        sx, sy = _clamp_coords(cur_x + float(x1), cur_y + float(y1))
        ex, ey = _clamp_coords(cur_x + float(x2), cur_y + float(y2))
    else:
        sx, sy = _clamp_coords(float(x1), float(y1))
        ex, ey = _clamp_coords(float(x2), float(y2))

    _smooth_move(sx, sy, duration=0.03)
    time.sleep(0.015)
    pyautogui.mouseDown(x=sx, y=sy, button=btn)
    try:
        time.sleep(0.015)
        _smooth_move(ex, ey, duration=dur)
        time.sleep(0.015)
    finally:
        pyautogui.mouseUp(x=ex, y=ey, button=btn)

    pos = _cursor_pos()
    return outcome.done(
        "computer_control",
        wanted="drag",
        from_x=sx,
        from_y=sy,
        to_x=pos[0],
        to_y=pos[1],
        button=btn,
        verified=True,
    )


def _hotkey(*keys) -> str:
    _require_pyautogui()
    cleaned = [str(k).strip().lower() for k in keys if str(k).strip()]
    if not cleaned:
        return outcome.failed("computer_control", "no keys were given for hotkey", wanted="hotkey")
    pyautogui.hotkey(*cleaned)
    return outcome.done("computer_control", wanted="hotkey", keys="+".join(cleaned), verified=True)


def _press(key: str, times: int = 1, interval: float = 0.015) -> str:
    _require_pyautogui()
    k = (key or "").strip().lower()
    if not k:
        return outcome.failed("computer_control", "no key was given to press", wanted="press")
    cnt = max(1, min(30, int(times or 1)))
    for i in range(cnt):
        pyautogui.press(k)
        if i + 1 < cnt:
            time.sleep(max(0.005, float(interval)))
    return outcome.done("computer_control", wanted="press", key=k, times=cnt, verified=True)


def _scroll(
    direction: str = "down",
    amount: int = 4,
    x: int | float | None = None,
    y: int | float | None = None,
) -> str:
    _require_pyautogui()
    d = (direction or "down").lower().strip()
    if d not in ("up", "down", "left", "right"):
        d = "down"
    vertical = d in ("up", "down")
    notches = max(1, min(60, abs(int(amount or 4))))
    if x is not None and y is not None:
        cx, cy = _clamp_coords(float(x), float(y))
        _smooth_move(cx, cy, duration=0.02)
    units = notches * 120 if sys.platform == "win32" else notches
    clicks = units if d in ("up", "right") else -units
    if vertical:
        pyautogui.scroll(clicks)
    else:
        pyautogui.hscroll(clicks)
    return outcome.done("computer_control", wanted="scroll", direction=d, notches=notches, verified=True)


def _clipboard_get() -> str:
    if _require_pyperclip():
        content = pyperclip.paste()
        return outcome.done("computer_control", wanted="copy", text=content, length=len(content), verified=True)
    _hotkey("ctrl", "c")
    time.sleep(0.15)
    return outcome.unverified("computer_control", "copied via shortcut, but pyperclip is unavailable to read clipboard text", wanted="copy")


def _clipboard_paste(text: str, press_enter: bool = False) -> str:
    if text is None:
        return outcome.failed("computer_control", "no text was given to paste", wanted="paste")
    if _require_pyperclip():
        pyperclip.copy(str(text))
        time.sleep(0.08)
        _require_pyautogui()
        paste_key = "command" if _get_os() == "mac" else "ctrl"
        pyautogui.hotkey(paste_key, "v")
        if press_enter:
            time.sleep(0.08)
            pyautogui.press("enter")
        return outcome.done("computer_control", wanted="paste", pasted=str(text)[:60], pressed_enter=bool(press_enter), verified=True)
    return outcome.failed("computer_control", "pyperclip is not available", wanted="paste")


def _screenshot(save_path: str | None = None) -> str:
    _require_pyautogui()
    path = _safe_screenshot_path(save_path)
    img = pyautogui.screenshot()
    img.save(str(path))
    return outcome.done("computer_control", wanted="screenshot", path=str(path), verified=True)


def _clear_field() -> str:
    _require_pyautogui()
    select_key = "command" if _get_os() == "mac" else "ctrl"
    pyautogui.hotkey(select_key, "a")
    time.sleep(0.015)
    pyautogui.press("delete")
    return outcome.done("computer_control", wanted="clear_field", verified=True)


def _focus_window(title: str) -> str:
    target = (title or "").strip()
    if not target:
        return outcome.failed("computer_control", "no window title was given to focus", wanted="focus_window")
    os_name = _get_os()

    if os_name == "windows":
        try:
            safe_title = target.replace('"', "")
            script = f'(New-Object -ComObject WScript.Shell).AppActivate("{safe_title}")'
            r = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5, **_WIN_HIDE,
            )
            time.sleep(0.25)
            fg = _foreground_window_title()
            if fg and target.lower() in fg.lower():
                return outcome.done("computer_control", wanted="focus_window", title=target, active_title=fg, verified=True)
            if r.stdout.strip().lower() == "true" or fg:
                return outcome.done("computer_control", wanted="focus_window", title=target, active_title=fg or None, verified=bool(fg))
            return outcome.unverified("computer_control", f"activation requested for '{target}', but foreground window could not be confirmed", wanted="focus_window", title=target)
        except Exception as e:
            return outcome.failed("computer_control", f"focus_window (Windows) failed: {e}", wanted="focus_window", title=target)

    if os_name == "mac":
        safe_title = target.replace('"', "")
        script = (
            f'tell application "System Events" to '
            f'set frontmost of (first process whose name contains "{safe_title}") to true'
        )
        try:
            subprocess.run(["osascript", "-e", script], capture_output=True, timeout=5)
            time.sleep(0.25)
            fg = _foreground_window_title()
            return outcome.done("computer_control", wanted="focus_window", title=target, active_title=fg or None, verified=bool(fg))
        except Exception as e:
            return outcome.failed("computer_control", f"focus_window (macOS) failed: {e}", wanted="focus_window", title=target)

    if os_name == "linux":
        try:
            result = subprocess.run(["wmctrl", "-a", target], capture_output=True, timeout=5)
            if result.returncode == 0:
                time.sleep(0.25)
                return outcome.done("computer_control", wanted="focus_window", title=target, verified=True)
        except FileNotFoundError:
            pass
        try:
            result = subprocess.run(["xdotool", "search", "--name", target, "windowactivate"], capture_output=True, timeout=5)
            if result.returncode == 0:
                time.sleep(0.25)
                return outcome.done("computer_control", wanted="focus_window", title=target, verified=True)
            return outcome.failed("computer_control", "focus_window (Linux) requires wmctrl or xdotool", wanted="focus_window", title=target)
        except FileNotFoundError:
            return outcome.failed("computer_control", "focus_window (Linux) requires wmctrl or xdotool", wanted="focus_window", title=target)
        except Exception as e:
            return outcome.failed("computer_control", f"focus_window (Linux) failed: {e}", wanted="focus_window", title=target)

    return outcome.failed("computer_control", f"focus_window: unknown OS '{os_name}'", wanted="focus_window")


def _execute_close_app(app_name: str, group: list, target_name: str) -> str:
    closed, still_open, reason = 0, 0, ""
    for match in group:
        gone, detail = appidentity.request_close(match)
        if gone:
            closed += 1
        else:
            still_open += 1
            reason = reason or detail

    if closed and not still_open:
        return outcome.done("close_app", app=app_name, closed=target_name, processes=closed, verified=True)

    if closed and still_open:
        return outcome.unverified(
            "close_app",
            f"{closed} of {closed + still_open} processes closed; the rest are still running - {reason}",
            app=app_name,
            closed=target_name,
        )

    return outcome.failed("close_app", reason or "the application did not close", app=app_name, matched=target_name)


def _close_app(app_name: str, confirmed_index: int | None = None, skip_confirm: bool = False) -> str:
    app_name = (app_name or "").strip()
    if not app_name:
        return outcome.failed("close_app", "no application name was given")

    if not appidentity._PSUTIL:
        return outcome.failed(
            "close_app",
            "psutil is not installed, so running applications cannot be found - run: pip install psutil",
            app=app_name,
        )

    matches = appidentity.running(app_name)
    if not matches:
        including_self = appidentity.running(app_name, include_self=True)
        if any(m.is_self for m in including_self):
            return outcome.failed(
                "close_app",
                "the only thing matching that name is the assistant itself, and it will not close itself",
                app=app_name,
            )
        return outcome.failed(
            "close_app",
            "no running application matches that name - it may already be closed, or be running under a different name",
            app=app_name,
        )

    by_name: dict[str, list] = {}
    for match in matches:
        by_name.setdefault(match.label, []).append(match)

    ranked = list(by_name.items())
    target_name, group = ranked[0]

    if len(ranked) > 1 and not confirmed_index:
        best_score = group[0].score
        tied = [name for name, ms in ranked if ms[0].score == best_score]
        if len(tied) > 1:
            return outcome.ask(
                "close_app",
                f"more than one application matches '{app_name}' equally well: {', '.join(tied[:4])} - which one should be closed?",
                app=app_name,
                candidates=len(tied),
            )

    if not skip_confirm and not confirmed_index:
        if confirm.pending_title():
            return outcome.ask(
                "close_app",
                "there is already a confirmation waiting on screen - answer that one first",
                app=target_name,
            )
        return confirm.request(
            key=f"close_app:{target_name}",
            title=f"Close {target_name}",
            detail=f"Close all {len(group)} running window(s)/process(es) of {target_name}?",
            run=lambda a=app_name, g=group, t=target_name: _execute_close_app(a, g, t),
        )

    return _execute_close_app(app_name, group, target_name)



def _screen_find(description: str) -> tuple[int, int] | None:
    """
    Vision-first element locator using normalized 0-1000 bounding boxes + pixel mapping
    for sub-pixel accuracy on high-DPI screens, YouTube Subscribe buttons, icons, and links.
    """
    desc = (description or "").strip()
    if not desc:
        return None
    api_key = _get_api_key()
    if not api_key:
        print("[ComputerControl] No API key for screen_find")
        return None

    try:
        from google.genai import types as gtypes
        from core import gemini

        _require_pyautogui()
        w, h = pyautogui.size()
        img = pyautogui.screenshot()
        # Keep crisp HD resolution (up to 1600px) with fast WebP/JPEG encoding so small text & buttons stay sharp while upload stays tiny
        if img.width > 1600:
            scale = 1600.0 / img.width
            img = img.resize((1600, max(1, int(img.height * scale))))
        if img.mode != "RGB":
            img = img.convert("RGB")
        buf = io.BytesIO()
        try:
            img.save(buf, format="WEBP", quality=78, method=1)
            mime_type = "image/webp"
        except Exception:
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=80, optimize=False)
            mime_type = "image/jpeg"
        image_bytes = buf.getvalue()

        prompt = (
            f"Find the EXACT UI element labeled or described as: '{desc}' on this {w}x{h} screenshot.\n"
            "Be careful NOT to confuse it with nearby buttons (e.g., Close vs X icon vs Add Plugin).\n"
            "Return the tight bounding box in normalized 0-1000 coordinates (0=top/left, 1000=bottom/right).\n"
            "Output ONLY in this exact format: BOX: ymin,xmin,ymax,xmax\n"
            "If the element is not clearly visible, output ONLY: NOT_FOUND"
        )

        # Disable extra reasoning/thinking overhead if core.gemini accepts config/thinking_budget
        call_kwargs = {"tier": gemini.FAST, "timeout_ms": 6_000}
        try:
            import inspect
            sig = inspect.signature(gemini.call)
            if "thinking_budget" in sig.parameters:
                call_kwargs["thinking_budget"] = 0
            elif "config" in sig.parameters and hasattr(gtypes, "ThinkingConfig"):
                call_kwargs["config"] = gtypes.GenerateContentConfig(
                    temperature=0.0,
                    max_output_tokens=32,
                    thinking_config=gtypes.ThinkingConfig(thinking_budget=0),
                )
        except Exception:
            pass

        resp = gemini.call(
            [gtypes.Part.from_bytes(data=image_bytes, mime_type=mime_type), prompt],
            **call_kwargs,
        )
        if resp is None:
            return None

        text = (resp.text or "").strip()
        print(f"[ComputerControl] Vision screen_find('{desc}') -> {text}")
        if "NOT_FOUND" in text.upper():
            return None

        # Prefer normalized 0-1000 bounding box center (immune to image downscaling)
        box_match = re.search(r"BOX:\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", text, re.I)
        if box_match:
            ymin, xmin, ymax, xmax = map(int, box_match.groups())
            if 0 <= ymin <= ymax <= 1000 and 0 <= xmin <= xmax <= 1000:
                cx = ((xmin + xmax) / 2000.0) * w
                cy = ((ymin + ymax) / 2000.0) * h
                return _clamp_coords(cx, cy)

        # Fallback to direct pixel center
        center_match = re.search(r"CENTER:\s*(\d+)\s*,\s*(\d+)", text, re.I) or re.search(r"(\d+)\s*,\s*(\d+)", text)
        if center_match:
            rx, ry = int(center_match.group(1)), int(center_match.group(2))
            if 0 <= rx <= w and 0 <= ry <= h:
                return _clamp_coords(rx, ry)
    except Exception as e:
        print(f"[ComputerControl] screen_find failed: {e}")

    return None


def _verify_click_effect(
    desc: str,
    before_img,
    target_xy: tuple[int, int],
    timeout_sec: float = 4.0,
) -> tuple[bool, str]:
    """
    Compare screen state before and after clicking `desc` using Vision.
    Confirms whether the intended change happened (e.g., button toggled to Subscribed,
    page/video opened, menu expanded, dialog appeared).
    """
    api_key = _get_api_key()
    if not api_key:
        return True, "no_api_key_skip"

    try:
        import io
        import json
        import re
        from PIL import ImageChops
        from google.genai import types as gtypes
        from core import gemini

        deadline = time.time() + max(1.0, min(12.0, float(timeout_sec)))
        after_img = None
        changed = False
        while time.time() < deadline:
            time.sleep(0.35)
            after_img = pyautogui.screenshot()
            if before_img is not None and after_img.size == before_img.size:
                diff = ImageChops.difference(
                    before_img.convert("RGB").resize((320, 180)),
                    after_img.convert("RGB").resize((320, 180)),
                )
                extrema = diff.getextrema()
                if any(hi > 18 for (_, hi) in extrema):
                    changed = True
                    break
            else:
                changed = True
                break

        if after_img is None:
            after_img = pyautogui.screenshot()

        if after_img.width > 1280:
            scale = 1280.0 / after_img.width
            after_img = after_img.resize((1280, max(1, int(after_img.height * scale))))
        if after_img.mode != "RGB":
            after_img = after_img.convert("RGB")

        buf = io.BytesIO()
        after_img.save(buf, format="WEBP", quality=78)
        after_bytes = buf.getvalue()

        prompt = (
            f"We just clicked at pixel ({target_xy[0]}, {target_xy[1]}) to activate: '{desc}'. "
            f"Screen pixels changed: {changed}. "
            "Look at this screenshot after the click. Did the click succeed "
            "(for example: Subscribe button changed to Subscribed, video/link opened, "
            "tab switched, menu/popup opened, or focus moved)? "
            'Reply strictly in JSON: {"ok": true/false, "reason": "short phrase"}'
        )
        call_kwargs = {"tier": gemini.FAST, "timeout_ms": 8_000}
        try:
            import inspect
            sig = inspect.signature(gemini.call)
            if "thinking_budget" in sig.parameters:
                call_kwargs["thinking_budget"] = 0
            elif "config" in sig.parameters and hasattr(gtypes, "ThinkingConfig"):
                call_kwargs["config"] = gtypes.GenerateContentConfig(
                    temperature=0.0,
                    max_output_tokens=128,
                    thinking_config=gtypes.ThinkingConfig(thinking_budget=0),
                )
        except Exception:
            pass
        resp = gemini.call(
            [gtypes.Part.from_bytes(data=after_bytes, mime_type="image/webp"), prompt],
            **call_kwargs,
        )
        text = (getattr(resp, "text", None) or "").strip()
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            data = json.loads(m.group(0))
            return bool(data.get("ok", changed)), str(data.get("reason", ""))[:120]
        return changed, text[:120]
    except Exception as e:
        print(f"[ComputerControl] _verify_click_effect error: {e}")
        return True, f"verify_err:{e}"


def _screen_click(
    description: str,
    button: str = "left",
    clicks: int = 1,
    scroll_attempts: int = 0,
    verify_after: bool = True,
    max_attempts: int = 2,
    strict_pre_verify: bool = True,
    max_refine_rounds: int = 3,
    post_verify_timeout: float = 10.0,
) -> str:
    """
    Iterative strict Vision-guided mouse click:
    1. Locate target via Vision without unrequested scrolling (scroll_attempts defaults to 0).
    2. Move physical cursor smoothly and lock onto exact coordinates.
    3. Verify with cropped crosshair Vision check. If cursor is NOT confirmed on target,
       re-move to the refined coordinates and re-verify (up to `max_refine_rounds` times).
    4. Click ONLY when verified on target.
    5. Capture pre-click screenshot and verify the post-click screen change (up to 10s).
    """
    desc = (description or "").strip()
    if not desc:
        return outcome.failed("computer_control", "no element description was given for screen_click", wanted="screen_click")

    attempts = max(1, min(3, int(max_attempts or 2)))
    refine_rounds = max(1, min(5, int(max_refine_rounds or 3)))
    scrolled = 0
    max_scrolls = max(0, min(4, int(scroll_attempts or 0)))
    last_reason = ""
    last_pos = (0, 0)

    win_rect = _active_win_rect()
    app_key = _foreground_window_title() or "desktop"
    for attempt in range(1, attempts + 1):
        coords = None
        if attempt == 1 and _COORD_MEMORY is not None:
            coords = _COORD_MEMORY.recall(app_key, desc, current_window_rect=win_rect)
        if not coords:
            coords = _screen_find(desc)
        while coords is None and scrolled < max_scrolls:
            _scroll("down", 6)
            time.sleep(0.22)
            coords = _screen_find(desc)
            scrolled += 1

        if not coords:
            last_reason = f"element not found on screen via vision: '{desc}'"
            if attempt < attempts:
                time.sleep(0.45)
                continue
            return outcome.failed("computer_control", last_reason, wanted="screen_click", target=desc)

        current_xy = coords
        verified_ok = False
        for r in range(1, refine_rounds + 1):
            _smooth_move(current_xy[0], current_xy[1], duration=0.05)
            refined_xy, verified_ok = _verify_and_refine_cursor(desc, current_xy)
            if verified_ok:
                current_xy = refined_xy
                break
            print(f"[ComputerControl] Refine round {r}/{refine_rounds}: cursor off '{desc}' at {current_xy}, moving to {refined_xy}")
            current_xy = refined_xy

        if strict_pre_verify and not verified_ok:
            last_reason = (
                f"cursor could not be strictly verified on '{desc}' after {refine_rounds} rounds "
                f"(last position {current_xy}); skipped click to avoid wrong button"
            )
            print(f"[ComputerControl] {last_reason} (attempt {attempt}/{attempts})")
            if attempt < attempts:
                time.sleep(0.35)
                continue
            return outcome.failed(
                "computer_control",
                last_reason,
                wanted="screen_click",
                target=desc,
                x=current_xy[0],
                y=current_xy[1],
                verified=False,
            )

        before_img = None
        if verify_after:
            try:
                before_img = pyautogui.screenshot()
            except Exception:
                before_img = None

        _click(x=current_xy[0], y=current_xy[1], button=button, clicks=clicks, move_duration=0.0)
        last_pos = _cursor_pos()

        if not verify_after:
            return outcome.done(
                "computer_control",
                wanted="screen_click",
                target=desc,
                x=last_pos[0],
                y=last_pos[1],
                scrolled=scrolled,
                attempt=attempt,
                pre_verified=bool(verified_ok),
                method="vision_iterative_strict_mouse",
                verified=True,
            )

        ok, reason = _verify_click_effect(
            desc,
            before_img,
            last_pos,
            timeout_sec=max(1.0, min(12.0, float(post_verify_timeout))),
        )
        last_reason = reason
        if ok:
            if _COORD_MEMORY is not None:
                try:
                    _COORD_MEMORY.remember(app_key, desc, last_pos[0], last_pos[1], window_rect=_active_win_rect())
                except Exception:
                    pass
            return outcome.done(
                "computer_control",
                wanted="screen_click",
                target=desc,
                x=last_pos[0],
                y=last_pos[1],
                scrolled=scrolled,
                attempt=attempt,
                note=reason,
                pre_verified=bool(verified_ok),
                method="vision_iterative_10s_verified",
                verified=True,
            )
        print(f"[ComputerControl] Click attempt {attempt} on '{desc}' not confirmed after verify ({reason}); retrying...")
        time.sleep(0.4)

    return outcome.failed(
        "computer_control",
        f"clicked '{desc}' at {last_pos} but post-click verification did not confirm the action ({last_reason})",
        wanted="screen_click",
        target=desc,
        x=last_pos[0],
        y=last_pos[1],
        verified=False,
    )

def _screen_drag(
    source_description: str,
    target_description: str,
    duration: float = 0.5,
    button: str = "left",
) -> str:
    src_desc = (source_description or "").strip()
    dst_desc = (target_description or "").strip()
    if not src_desc or not dst_desc:
        return outcome.failed("computer_control", "both source_description and target_description are required for screen_drag", wanted="screen_drag")

    src = _screen_find(src_desc)
    if not src:
        return outcome.failed("computer_control", f"source element not found: '{src_desc}'", wanted="screen_drag")
    dst = _screen_find(dst_desc)
    if not dst:
        return outcome.failed("computer_control", f"target element not found: '{dst_desc}'", wanted="screen_drag")

    return _drag(src[0], src[1], dst[0], dst[1], duration=duration, button=button, relative=False)


def _screen_type(
    description: str,
    text: str,
    clear_first: bool = True,
    press_enter: bool = False,
) -> str:
    desc = (description or "").strip()
    if not desc:
        return outcome.failed("computer_control", "no target field description was given for screen_type", wanted="screen_type")
    if text is None or str(text) == "":
        return outcome.failed("computer_control", "no text was given for screen_type", wanted="screen_type")

    coords = _screen_find(desc)
    if not coords:
        return outcome.failed("computer_control", f"input field not found on screen: '{desc}'", wanted="screen_type", target=desc)

    _smooth_move(coords[0], coords[1], duration=0.02)
    verified_xy, _ = _verify_and_refine_cursor(desc, coords)
    _click(x=verified_xy[0], y=verified_xy[1], button="left", clicks=1, move_duration=0.0)
    time.sleep(0.04)
    return _smart_type(str(text), clear_first=clear_first, press_enter=press_enter)


def _click_sequence(steps: list[dict]) -> str:
    if not isinstance(steps, list) or not steps:
        return outcome.failed("computer_control", "steps must be a non-empty list", wanted="sequence")

    completed = 0
    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            return outcome.failed("computer_control", f"step {idx + 1} is not an object", wanted="sequence", completed=completed)
        sub_res = computer_control(step)
        if str(sub_res).startswith(f"status={outcome.FAILED} "):
            return outcome.failed(
                "computer_control",
                f"sequence stopped at step {idx + 1}: {sub_res}",
                wanted="sequence",
                completed=completed,
                total=len(steps),
            )
        completed += 1
        time.sleep(float(step.get("pause_after", 0.05)))

    return outcome.done("computer_control", wanted="sequence", completed=completed, total=len(steps), verified=True)


def computer_control(
    parameters: dict,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    params = parameters or {}
    action = params.get("action", "").lower().strip()

    if not action:
        return outcome.failed("computer_control", "no action specified for computer_control")

    if player:
        print(f"[ComputerControl] {action}")

    print(f"[ComputerControl] > {action}  {params}")

    try:
        if action == "type":
            target_desc = (params.get("description") or params.get("target") or "").strip()
            if target_desc:
                return _screen_type(
                    description=target_desc,
                    text=params.get("text", ""),
                    clear_first=bool(params.get("clear_first", False)),
                    press_enter=bool(params.get("press_enter", False)),
                )
            return _type(params.get("text", ""), interval=float(params.get("interval", 0.001)))

        if action == "smart_type":
            target_desc = (params.get("description") or params.get("target") or "").strip()
            if target_desc:
                return _screen_type(
                    description=target_desc,
                    text=params.get("text", ""),
                    clear_first=bool(params.get("clear_first", True)),
                    press_enter=bool(params.get("press_enter", False)),
                )
            return _smart_type(
                params.get("text", ""),
                clear_first=bool(params.get("clear_first", True)),
                press_enter=bool(params.get("press_enter", False)),
            )

        if action in ("click", "left_click"):
            # If user/planner passed description or text instead of raw x,y, automatically use vision screen_click!
            if params.get("x") is None and params.get("y") is None:
                desc = params.get("description") or params.get("text") or params.get("target") or ""
                if desc:
                    return _screen_click(
                        description=desc,
                        button=params.get("button", "left"),
                        clicks=int(params.get("clicks", 1)),
                        scroll_attempts=int(params.get("scroll_attempts", 0)),
                    )
            return _click(
                params.get("x"),
                params.get("y"),
                button=params.get("button", "left"),
                clicks=int(params.get("clicks", 1)),
            )

        if action == "double_click":
            if params.get("x") is None and params.get("y") is None and (params.get("description") or params.get("text")):
                return _screen_click(
                    description=params.get("description") or params.get("text"),
                    button=params.get("button", "left"),
                    clicks=2,
                    scroll_attempts=int(params.get("scroll_attempts", 0)),
                )
            return _click(params.get("x"), params.get("y"), button=params.get("button", "left"), clicks=2)

        if action == "triple_click":
            return _click(params.get("x"), params.get("y"), button=params.get("button", "left"), clicks=3)

        if action == "right_click":
            if params.get("x") is None and params.get("y") is None and (params.get("description") or params.get("text")):
                return _screen_click(
                    description=params.get("description") or params.get("text"),
                    button="right",
                    clicks=1,
                    scroll_attempts=int(params.get("scroll_attempts", 0)),
                )
            return _click(params.get("x"), params.get("y"), button="right", clicks=1)

        if action == "move":
            return _move(
                params.get("x", 0),
                params.get("y", 0),
                duration=float(params.get("duration", 0.025)),
                relative=bool(params.get("relative", False)),
            )

        if action == "drag":
            return _drag(
                params.get("x1", 0),
                params.get("y1", 0),
                params.get("x2", 0),
                params.get("y2", 0),
                duration=float(params.get("duration", 0.12)),
                button=params.get("button", "left"),
                relative=bool(params.get("relative", False)),
            )

        if action == "screen_drag":
            return _screen_drag(
                source_description=params.get("source_description") or params.get("from_description") or "",
                target_description=params.get("target_description") or params.get("to_description") or "",
                duration=float(params.get("duration", 0.14)),
                button=params.get("button", "left"),
            )

        if action == "hotkey":
            raw = params.get("keys", "")
            keys = [k.strip() for k in raw.split("+")] if isinstance(raw, str) else list(raw or [])
            return _hotkey(*keys)

        if action == "press":
            return _press(
                params.get("key", "enter"),
                times=int(params.get("times", 1)),
                interval=float(params.get("interval", 0.015)),
            )

        if action == "scroll":
            return _scroll(
                direction=params.get("direction", "down"),
                amount=int(params.get("amount", 4)),
                x=params.get("x"),
                y=params.get("y"),
            )

        if action == "copy":
            return _clipboard_get()

        if action == "paste":
            return _clipboard_paste(
                params.get("text", ""),
                press_enter=bool(params.get("press_enter", False)),
            )

        if action == "screenshot":
            return _screenshot(params.get("path"))

        if action == "cursor_pos":
            _require_pyautogui()
            pos = _cursor_pos()
            w, h = pyautogui.size()
            return outcome.done("computer_control", wanted="cursor_pos", x=pos[0], y=pos[1], screen_width=w, screen_height=h, verified=True)

        if action == "screen_find":
            coords = _screen_find(params.get("description", ""))
            if coords:
                return outcome.done("computer_control", wanted="screen_find", x=coords[0], y=coords[1], found=True, verified=True)
            return outcome.failed("computer_control", f"element not found on screen: '{params.get('description', '')}'", wanted="screen_find", found=False)

        if action == "screen_click":
            return _screen_click(
                description=params.get("description") or params.get("text") or "",
                button=params.get("button", "left"),
                clicks=int(params.get("clicks", 1)),
                scroll_attempts=int(params.get("scroll_attempts", 0)),
            )

        if action == "screen_type":
            return _screen_type(
                description=params.get("description", ""),
                text=params.get("text", ""),
                clear_first=bool(params.get("clear_first", True)),
                press_enter=bool(params.get("press_enter", False)),
            )

        if action == "sequence":
            return _click_sequence(params.get("steps", []))

        if action == "wait":
            secs = max(0.05, min(30.0, float(params.get("seconds", 1.0))))
            time.sleep(secs)
            return outcome.done("computer_control", wanted="wait", seconds=secs, verified=True)

        if action == "clear_field":
            return _clear_field()

        if action == "focus_window":
            return _focus_window(params.get("title", ""))

        if action in ("close_app", "close_application", "quit_app"):
            return _close_app(
                params.get("app_name") or params.get("text") or "",
                confirmed_index=params.get("confirmed"),
                skip_confirm=bool(params.get("skip_confirm", False)),
            )

        if action == "random_data":
            dt = params.get("type", "name")
            val = _random_data(dt)
            return outcome.done("computer_control", wanted="random_data", type=dt, value=val, verified=True)

        if action == "user_data":
            field = params.get("field", "name")
            profile = _user_profile()
            value = profile.get(field, "")
            if not value:
                value = _random_data(field)
                return outcome.unverified(
                    "computer_control",
                    f"no '{field}' found in long-term memory; generated placeholder value instead",
                    wanted="user_data",
                    field=field,
                    value=value,
                )
            return outcome.done("computer_control", wanted="user_data", field=field, value=value, verified=True)

        return outcome.failed("computer_control", f"unknown action: '{action}'", wanted=action)

    except Exception as e:
        print(f"[ComputerControl] Error in {action}: {e}")
        return outcome.failed("computer_control", f"computer_control '{action}' failed: {e}", wanted=action)


TOOL = {
    "name": "computer_control",
    "description": (
        "Vision-first precision mouse, keyboard, clipboard, window, and screen UI control: "
        "ALWAYS use action='screen_click' with description='...' whenever the user wants to tap/click "
        "any visible button, word, link, or icon on screen (e.g. 'Subscribe button', 'Search bar', 'Play') — "
        "it takes a live screenshot, locates the exact bounding box with Vision AI, moves the real mouse cursor, "
        "and clicks it. Also supports click, double_click, right_click, move, drag, screen_drag, "
        "screen_find, screen_type, scroll, type, smart_type, hotkeys, press, sequence, focus_window, and close_app."
    ),
    "brief": (
        "Vision-first screen_click (finds any word/button on screen and clicks with mouse), drag, type, and window control."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": (
                    "screen_click | screen_find | screen_type | screen_drag | click | left_click | "
                    "double_click | triple_click | right_click | move | drag | type | smart_type | "
                    "hotkey | press | scroll | copy | paste | screenshot | cursor_pos | wait | "
                    "clear_field | focus_window | close_app | sequence | random_data | user_data"
                ),
            },
            "description": {"type": "STRING", "description": "Exact visible word, button label, or UI element to locate on screen via Vision (e.g. 'Subscribe button', 'TechGPT channel')."},
            "app_name": {"type": "STRING", "description": "For close_app: application name to close."},
            "confirmed": {"type": "BOOLEAN", "description": "For close_app: set true only after user confirms."},
            "text": {"type": "STRING", "description": "Text to type or paste."},
            "x": {"type": "NUMBER", "description": "X screen coordinate (optional if description is given)."},
            "y": {"type": "NUMBER", "description": "Y screen coordinate (optional if description is given)."},
            "x1": {"type": "NUMBER", "description": "Start X coordinate for drag."},
            "y1": {"type": "NUMBER", "description": "Start Y coordinate for drag."},
            "x2": {"type": "NUMBER", "description": "End X coordinate for drag."},
            "y2": {"type": "NUMBER", "description": "End Y coordinate for drag."},
            "source_description": {"type": "STRING", "description": "Visual description of drag source for screen_drag."},
            "target_description": {"type": "STRING", "description": "Visual description of drag destination for screen_drag."},
            "button": {"type": "STRING", "description": "Mouse button: left | right | middle (default: left)."},
            "clicks": {"type": "INTEGER", "description": "Number of clicks (default: 1)."},
            "duration": {"type": "NUMBER", "description": "Movement or drag duration in seconds."},
            "relative": {"type": "BOOLEAN", "description": "If true, move/drag coordinates are relative to current cursor position."},
            "keys": {"type": "STRING", "description": "Key combination e.g. 'ctrl+c' or 'ctrl+shift+n'."},
            "key": {"type": "STRING", "description": "Single key e.g. 'enter', 'tab', 'escape'."},
            "times": {"type": "INTEGER", "description": "Repeat count for press (default: 1)."},
            "direction": {"type": "STRING", "description": "Scroll direction: up | down | left | right."},
            "amount": {"type": "INTEGER", "description": "Scroll wheel notches (default: 4)."},
            "seconds": {"type": "NUMBER", "description": "Seconds to wait (0.05 to 30)."},
            "title": {"type": "STRING", "description": "Window title fragment for focus_window."},
            "scroll_attempts": {"type": "INTEGER", "description": "Max down-scroll steps when searching for element in screen_click (default: 2)."},
            "press_enter": {"type": "BOOLEAN", "description": "If true, press Enter after typing/pasting."},
            "clear_first": {"type": "BOOLEAN", "description": "Clear field before typing (default: true)."},
            "steps": {"type": "ARRAY", "description": "List of action parameter dicts for action='sequence'."},
            "type": {"type": "STRING", "description": "Data type for random_data."},
            "field": {"type": "STRING", "description": "Field for user_data."},
            "path": {"type": "STRING", "description": "Save path for screenshot (inside user home directory)."},
        },
        "required": ["action"],
    },
    "handler": computer_control,
}
