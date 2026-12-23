"""
screen_clicker.py
Autonomous Multimodal Screen Grounding & Neural Auto-Clicker Core for JARVIS (Episode 27)
Locates any button, icon, link, tab, or UI element spoken by the user and executes autonomous mouse clicks.
Built by Yash | YashCoder2014.
"""

from __future__ import annotations

import ctypes
import io
import json
import os
import re
import sys
import threading
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image, ImageGrab
import pyautogui
from rich.console import Console
import winsound

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

load_dotenv()
console = Console()
pyautogui.FAILSAFE = False


def _safe_log(text: str, style: str = "") -> None:
    try:
        if style:
            console.print(f"[{style}]{text}[/{style}]")
        else:
            console.print(text)
    except Exception:
        clean_text = text.encode("ascii", "replace").decode("ascii")
        print(clean_text)


_CLIENT: genai.Client | None = None


def _resolve_api_key() -> str:
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        env_key = (os.getenv(env_name) or "").strip()
        if env_key:
            return env_key

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg_dir = os.path.join(base_dir, "config")
    for fname in ("api-keys.json", "api_keys.json"):
        cfg_path = os.path.join(cfg_dir, fname)
        if not os.path.isfile(cfg_path):
            continue
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for key_name in ("gemini_api_key", "api_key", "google_api_key"):
                    val = str(data.get(key_name) or "").strip()
                    if val:
                        return val
        except Exception:
            pass

    try:
        from setup import get_or_prompt_api_key

        key = (get_or_prompt_api_key() or "").strip()
        if key:
            return key
    except Exception:
        pass
    return ""


def _get_client() -> genai.Client:
    global _CLIENT
    if _CLIENT is None:
        api_key = _resolve_api_key()
        if not api_key:
            raise ValueError(
                "No API key found in environment or config/api-keys.json (or config/api_keys.json)."
            )
        _CLIENT = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    return _CLIENT


def _capture_worker(container: list[Image.Image]) -> None:
    if sys.platform == "win32":
        try:
            user32 = ctypes.windll.user32
            user32.OpenInputDesktop.restype = ctypes.c_void_p
            user32.SetThreadDesktop.argtypes = [ctypes.c_void_p]
            hdesk = user32.OpenInputDesktop(0, False, 0x01FF)
            if hdesk:
                user32.SetThreadDesktop(hdesk)
        except Exception:
            pass

    try:
        im = ImageGrab.grab()
        if im is not None:
            container.append(im)
            return
    except Exception:
        pass

    try:
        import mss

        with mss.mss() as sct:
            monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            sct_img = sct.grab(monitor)
            im = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
            container.append(im)
            return
    except Exception:
        pass

    try:
        container.append(pyautogui.screenshot())
    except Exception:
        pass


def _play_click_sfx() -> None:
    try:
        winsound.Beep(1400, 35)
        winsound.Beep(1900, 45)
    except Exception:
        pass


def capture_screen_image() -> Image.Image:
    """Captures active desktop display via an isolated thread bound cleanly to the input desktop."""
    container: list[Image.Image] = []
    thread = threading.Thread(target=_capture_worker, args=(container,), daemon=True)
    thread.start()
    thread.join(timeout=3.0)
    if container and container[0] is not None:
        return container[0]
    return pyautogui.screenshot()


def _parse_grounding_payload(raw_text: str) -> dict[str, Any] | None:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    m_point = re.search(r'"point"\s*:\s*\[\s*(\d+)\s*,\s*(\d+)\s*\]', cleaned)
    if m_point:
        return {"found": True, "point": [int(m_point.group(1)), int(m_point.group(2))]}

    m_box = re.search(
        r'"box_2d"\s*:\s*\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]',
        cleaned,
    )
    if m_box:
        ymin, xmin, ymax, xmax = (
            int(m_box.group(1)),
            int(m_box.group(2)),
            int(m_box.group(3)),
            int(m_box.group(4)),
        )
        return {"found": True, "point": [(ymin + ymax) // 2, (xmin + xmax) // 2]}

    return None


def locate_element_coordinates(target_description: str) -> tuple[int, int, str]:
    """
    Captures the desktop screen and uses Gemini multimodal vision to locate
    the exact physical pixel coordinates (x, y) of the requested element.
    Returns (target_x, target_y, element_name). If not found, returns (-1, -1, "").
    """
    img = capture_screen_image()
    screen_w, screen_h = img.size
    if screen_w <= 0 or screen_h <= 0:
        return -1, -1, target_description

    max_w = 1600
    if screen_w > max_w:
        scale = max_w / float(screen_w)
        prep_img = img.resize(
            (int(screen_w * scale), int(screen_h * scale)),
            Image.Resampling.LANCZOS,
        )
    else:
        prep_img = img

    if prep_img.mode != "RGB":
        prep_img = prep_img.convert("RGB")

    buf = io.BytesIO()
    prep_img.save(buf, format="JPEG", quality=82, optimize=True)
    jpeg_bytes = buf.getvalue()

    prompt = f"""
You are an expert GUI grounding and autonomous computer-use agent.
Target to locate: "{target_description}"
Analyze the provided desktop screenshot and locate the clickable center of "{target_description}".
Return ONLY a valid JSON object formatted exactly as:
{{
  "found": true,
  "element_name": "{target_description}",
  "point": [y, x],
  "box_2d": [ymin, xmin, ymax, xmax]
}}
Where point [y, x] and box_2d are integers normalized from 0 to 1000 (0,0 is top-left).
If not visible, return {{"found": false, "element_name": "{target_description}"}}.
Do NOT output markdown backticks or any conversational text.
""".strip()

    models_to_try = (
        "gemini-3.5-flash-lite",
        "gemini-3.6-flash",
        "gemini-2.5-computer-use-preview-10-2025",
    )
    image_part = types.Part.from_bytes(data=jpeg_bytes, mime_type="image/jpeg")

    for model_name in models_to_try:
        try:
            response = _get_client().models.generate_content(
                model=model_name,
                contents=[image_part, prompt],
            )
            if not response or not response.text:
                continue
            data = _parse_grounding_payload(response.text)
            if not data:
                continue
            if data.get("found") is False:
                return -1, -1, target_description
            if data.get("found"):
                point = data.get("point")
                if not point and "box_2d" in data:
                    box = data["box_2d"]
                    if isinstance(box, list) and len(box) >= 4:
                        point = [(box[0] + box[2]) // 2, (box[1] + box[3]) // 2]
                if isinstance(point, list) and len(point) >= 2:
                    norm_y, norm_x = float(point[0]), float(point[1])
                    pixel_x = max(15, min(screen_w - 15, int((norm_x / 1000.0) * screen_w)))
                    pixel_y = max(15, min(screen_h - 15, int((norm_y / 1000.0) * screen_h)))
                    elem_label = str(data.get("element_name") or target_description)
                    return pixel_x, pixel_y, elem_label
        except Exception as e:
            _safe_log(f"[GROUNDING] Model {model_name} failed: {e}", "dim yellow")
            continue

    # Fallback to local Ollama Qwen2.5-VL if cloud models are busy/unreachable
    try:
        import ollama

        ol_prompt = (
            f"Locate '{target_description}' on screen. "
            "Output coordinates as <|box_start|>(ymin,xmin),(ymax,xmax)<|box_end|>"
        )
        ol_res = ollama.chat(
            model="qwen2.5vl:7b",
            messages=[{"role": "user", "content": ol_prompt, "images": [jpeg_bytes]}],
            options={"temperature": 0.0, "num_predict": 40},
        )
        msg = getattr(ol_res, "message", None)
        ol_text = getattr(msg, "content", None)
        if ol_text is None and isinstance(ol_res, dict):
            ol_text = (ol_res.get("message") or {}).get("content", "")
        coords = re.findall(r"\d+", str(ol_text or ""))
        if len(coords) >= 4:
            ymin, xmin, ymax, xmax = map(int, coords[:4])
            norm_x = (xmin + xmax) / 2.0
            norm_y = (ymin + ymax) / 2.0
            pixel_x = max(15, min(screen_w - 15, int((norm_x / 1000.0) * screen_w)))
            pixel_y = max(15, min(screen_h - 15, int((norm_y / 1000.0) * screen_h)))
            return pixel_x, pixel_y, target_description
    except Exception:
        pass

    return -1, -1, target_description


def click_on_screen(target_description: str, click_type: str = "single") -> str:
    """
    Locates any requested button, icon, link, window element, or text on the display
    and autonomously clicks it.
    """
    _safe_log(f"[SCREEN CLICKER] Locating '{target_description}' on display...", "bold cyan")
    x, y, elem = locate_element_coordinates(target_description)
    if x < 0 or y < 0:
        _safe_log(f"[SCREEN CLICKER] Element '{target_description}' not found on screen.", "bold red")
        return (
            f"I inspected the entire display, sir, but could not locate '{target_description}'. "
            "Please ensure the target window is visible and not minimized."
        )

    _safe_log(f"[SCREEN CLICKER] Target locked at ({x}, {y}). Moving cursor...", "bold green")
    pyautogui.moveTo(x, y, duration=0.25)
    _play_click_sfx()

    click_str = (click_type or "single").lower().strip()
    if click_str == "double":
        pyautogui.doubleClick(x, y)
        action_verb = "Double-clicked"
    elif click_str == "right":
        pyautogui.rightClick(x, y)
        action_verb = "Right-clicked"
    elif click_str == "middle":
        pyautogui.middleClick(x, y)
        action_verb = "Middle-clicked"
    else:
        pyautogui.click(x, y)
        action_verb = "Clicked"

    _safe_log(f"[SCREEN CLICKER] {action_verb} '{elem}' at ({x}, {y}).", "bold green")
    return f"{action_verb} on '{elem}' at coordinates ({x}, {y}), sir."


def double_click_on_screen(target_description: str) -> str:
    """Convenience tool to double click on a desktop icon, file, or item on screen."""
    return click_on_screen(target_description, click_type="double")


def right_click_on_screen(target_description: str) -> str:
    """Convenience tool to right click on any element to open its context menu."""
    return click_on_screen(target_description, click_type="right")


def move_cursor_to_element(target_description: str) -> str:
    """Moves the cursor smoothly to hover over an element on screen without clicking."""
    _safe_log(f"[SCREEN CLICKER] Hovering over '{target_description}'...", "bold cyan")
    x, y, elem = locate_element_coordinates(target_description)
    if x < 0 or y < 0:
        return f"Could not locate '{target_description}' on the screen, sir."
    pyautogui.moveTo(x, y, duration=0.3)
    return f"Moved cursor to '{elem}' at coordinates ({x}, {y}), sir."
