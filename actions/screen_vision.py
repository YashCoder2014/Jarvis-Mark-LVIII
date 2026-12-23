"""
screen_vision.py
Gemini-First Vision Grounding Engine for JARVIS (Episode 15+)
Built by Yash | YashCoder2014.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import re
import sys
import time
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image

try:
    import mss
except ImportError:
    mss = None

try:
    import aiohttp
except ImportError:
    aiohttp = None

try:
    import pyautogui
except ImportError:
    pyautogui = None

try:
    import win32gui
except ImportError:
    win32gui = None

load_dotenv()

VISION_BACKEND = os.getenv("JARVIS_VISION_BACKEND", "gemini").strip().lower()
GEMINI_VISION_MODEL = os.getenv("JARVIS_GEMINI_VISION_MODEL", "gemini-3.5-flash-lite")
GEMINI_VISION_MODELS = tuple(
    dict.fromkeys(
        m.strip()
        for m in [
            GEMINI_VISION_MODEL,
            os.getenv("JARVIS_GEMINI_VISION_FALLBACK", "gemini-3.6-flash"),
            "gemini-3-flash-preview",
        ]
        if m and m.strip()
    )
)

OLLAMA_URL = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("JARVIS_VISION_MODEL", "qwen2.5vl")
VISION_TIMEOUT = float(os.getenv("JARVIS_VISION_TIMEOUT", "25.0"))
MAX_CAPTURE_WIDTH = int(os.getenv("JARVIS_VISION_MAX_WIDTH", "1280"))
CACHE_TTL_SEC = float(os.getenv("JARVIS_VISION_CACHE_TTL", "2.0"))

_LAST_CAPTURE: dict[str, Any] = {
    "ts": 0.0,
    "jpeg_b64": "",
    "jpeg_bytes": b"",
    "orig_width": 0,
    "orig_height": 0,
    "sent_width": 0,
    "sent_height": 0,
    "offset_x": 0,
    "offset_y": 0,
}

_GEMINI_CLIENT: genai.Client | None = None


def _get_gemini_client() -> genai.Client:
    global _GEMINI_CLIENT
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY is not set in environment or .env")
    if _GEMINI_CLIENT is None:
        _GEMINI_CLIENT = genai.Client(api_key=api_key)
    return _GEMINI_CLIENT


def _get_active_window_rect() -> tuple[int, int, int, int] | None:
    if sys.platform != "win32" or win32gui is None:
        return None
    try:
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return None
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        if right - left < 120 or bottom - top < 120:
            return None
        return left, top, right, bottom
    except Exception:
        return None


def _capture_screen_sync(
    *,
    monitor_index: int = 1,
    active_window_only: bool = False,
    force_refresh: bool = False,
) -> dict[str, Any]:
    now = time.monotonic()
    if (
        not force_refresh
        and _LAST_CAPTURE["jpeg_b64"]
        and (now - _LAST_CAPTURE["ts"]) <= CACHE_TTL_SEC
    ):
        return _LAST_CAPTURE

    if mss is not None:
        with mss.mss() as sct:
            monitors = sct.monitors
            idx = monitor_index if 0 < monitor_index < len(monitors) else 1
            mon = monitors[idx]

            region = {
                "left": mon["left"],
                "top": mon["top"],
                "width": mon["width"],
                "height": mon["height"],
            }
            if active_window_only:
                rect = _get_active_window_rect()
                if rect:
                    left, top, right, bottom = rect
                    region = {
                        "left": left,
                        "top": top,
                        "width": right - left,
                        "height": bottom - top,
                    }

            shot = sct.grab(region)
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
            offset_x, offset_y = region["left"], region["top"]
    elif pyautogui is not None:
        img = pyautogui.screenshot().convert("RGB")
        offset_x, offset_y = 0, 0
    else:
        raise RuntimeError("Install 'mss' or 'pyautogui' to capture screenshots.")

    orig_w, orig_h = img.size
    if orig_w > MAX_CAPTURE_WIDTH:
        scale = MAX_CAPTURE_WIDTH / float(orig_w)
        img = img.resize(
            (MAX_CAPTURE_WIDTH, max(1, int(orig_h * scale))),
            Image.Resampling.LANCZOS,
        )
    sent_w, sent_h = img.size

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=82, optimize=True)
    jpeg_bytes = buf.getvalue()
    jpeg_b64 = base64.b64encode(jpeg_bytes).decode("ascii")

    _LAST_CAPTURE.update(
        {
            "ts": now,
            "jpeg_b64": jpeg_b64,
            "jpeg_bytes": jpeg_bytes,
            "orig_width": orig_w,
            "orig_height": orig_h,
            "sent_width": sent_w,
            "sent_height": sent_h,
            "offset_x": offset_x,
            "offset_y": offset_y,
        }
    )
    return _LAST_CAPTURE


async def _query_gemini_vision(prompt: str, jpeg_bytes: bytes) -> str:
    client = _get_gemini_client()
    last_err: Exception | None = None

    for model_name in GEMINI_VISION_MODELS:
        def _call(m: str = model_name) -> str:
            resp = client.models.generate_content(
                model=m,
                contents=[
                    types.Part.from_bytes(data=jpeg_bytes, mime_type="image/jpeg"),
                    prompt,
                ],
                config=types.GenerateContentConfig(temperature=0.1),
            )
            return (resp.text or "").strip()

        try:
            text = await asyncio.to_thread(_call)
            if text:
                return text
        except Exception as err:
            last_err = err
            continue

    if last_err is not None:
        raise last_err
    return ""


def _post_ollama_sync(payload: dict[str, Any]) -> dict[str, Any]:
    import urllib.request

    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=VISION_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


async def _query_ollama_vision(prompt: str, jpeg_b64: str) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "images": [jpeg_b64],
        "stream": False,
        "options": {"temperature": 0.1},
    }
    if aiohttp is not None:
        timeout = aiohttp.ClientTimeout(total=VISION_TIMEOUT)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(f"{OLLAMA_URL}/api/generate", json=payload) as resp:
                resp.raise_for_status()
                data = await resp.json()
                return str(data.get("response", "")).strip()
    data = await asyncio.to_thread(_post_ollama_sync, payload)
    return str(data.get("response", "")).strip()


async def _query_vision(prompt: str, capture: dict[str, Any]) -> str:
    if VISION_BACKEND == "ollama":
        try:
            text = await _query_ollama_vision(prompt, capture["jpeg_b64"])
            if text:
                return text
        except Exception:
            pass
    return await _query_gemini_vision(prompt, capture["jpeg_bytes"])


def _parse_bbox_json(
    raw_text: str,
    orig_width: int,
    orig_height: int,
    offset_x: int,
    offset_y: int,
) -> dict[str, Any] | None:
    match = re.search(r"\{[\s\S]*\}", raw_text)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None

    if not parsed.get("found", False):
        return None

    box = parsed.get("box_1000") or parsed.get("bbox")
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return None

    try:
        y1, x1, y2, x2 = [float(v) for v in box]
    except (TypeError, ValueError):
        return None

    if max(x1, y1, x2, y2) <= 1000.0:
        px1 = offset_x + (x1 / 1000.0) * orig_width
        py1 = offset_y + (y1 / 1000.0) * orig_height
        px2 = offset_x + (x2 / 1000.0) * orig_width
        py2 = offset_y + (y2 / 1000.0) * orig_height
    else:
        px1, py1, px2, py2 = (
            offset_x + x1,
            offset_y + y1,
            offset_x + x2,
            offset_y + y2,
        )

    cx = int(round((px1 + px2) / 2.0))
    cy = int(round((py1 + py2) / 2.0))
    return {
        "label": str(parsed.get("label", "")),
        "confidence": float(parsed.get("confidence", 0.0)),
        "x": cx,
        "y": cy,
        "rect": [int(px1), int(py1), int(px2), int(py2)],
    }


async def analyze_screen(
    prompt: str = "Analyze what is visible on my screen.",
    active_window_only: bool = False,
    monitor_index: int = 1,
) -> str:
    """Captures the screen and inspects it using Gemini Vision."""
    try:
        capture = await asyncio.to_thread(
            _capture_screen_sync,
            monitor_index=monitor_index,
            active_window_only=active_window_only,
            force_refresh=True,
        )
        system_prompt = (
            "You are JARVIS Vision Core built by YashCoder2014. "
            "Be concise, factual, and direct. Read errors, UI state, or code accurately. "
            f"User request: {prompt}"
        )
        answer = await _query_vision(system_prompt, capture)
        return answer or "Screen captured, but no visual summary was returned, sir."
    except Exception as e:
        return f"Vision analysis unavailable ({GEMINI_VISION_MODELS[0]}): {e}"


async def find_ui_element(
    element_name: str,
    active_window_only: bool = False,
    monitor_index: int = 1,
) -> str:
    """Locates a UI element, button, or icon on screen and returns coordinates."""
    target = (element_name or "").strip()
    if not target:
        return "No UI element name specified, sir."

    try:
        capture = await asyncio.to_thread(
            _capture_screen_sync,
            monitor_index=monitor_index,
            active_window_only=active_window_only,
            force_refresh=True,
        )
        grounding_prompt = (
            f"Locate the UI element '{target}' on this screenshot. "
            "Return ONLY valid JSON in this exact format: "
            '{"found": true, "label": "...", "confidence": 0.9, "box_1000": [ymin, xmin, ymax, xmax]} '
            "using a 0-1000 normalized bounding box. If not visible, return "
            '{"found": false, "label": "", "confidence": 0.0, "box_1000": [0, 0, 0, 0]}.'
        )
        raw = await _query_vision(grounding_prompt, capture)
        coords = _parse_bbox_json(
            raw,
            orig_width=capture["orig_width"],
            orig_height=capture["orig_height"],
            offset_x=capture["offset_x"],
            offset_y=capture["offset_y"],
        )
        if not coords:
            return f"Could not reliably locate '{target}' on screen, sir."

        return (
            f"Located '{target}' at X={coords['x']}, Y={coords['y']} "
            f"(confidence {coords['confidence']:.2f}), sir."
        )
    except Exception as e:
        return f"UI grounding failed for '{target}': {e}"


async def click_ui_element(
    element_name: str,
    double_click: bool = False,
    active_window_only: bool = False,
    monitor_index: int = 1,
) -> str:
    """Locates a UI element via vision grounding and clicks it if found."""
    if pyautogui is None:
        return "pyautogui is not installed, sir."

    target = (element_name or "").strip()
    if not target:
        return "No UI element name specified, sir."

    try:
        capture = await asyncio.to_thread(
            _capture_screen_sync,
            monitor_index=monitor_index,
            active_window_only=active_window_only,
            force_refresh=True,
        )
        grounding_prompt = (
            f"Locate the clickable UI element '{target}'. "
            "Return ONLY JSON: "
            '{"found": true, "label": "...", "confidence": 0.9, "box_1000": [ymin, xmin, ymax, xmax]}'
        )
        raw = await _query_vision(grounding_prompt, capture)
        coords = _parse_bbox_json(
            raw,
            orig_width=capture["orig_width"],
            orig_height=capture["orig_height"],
            offset_x=capture["offset_x"],
            offset_y=capture["offset_y"],
        )
        if not coords or coords["confidence"] < 0.45:
            return f"Aborted click: '{target}' was not found with sufficient confidence, sir."

        x, y = coords["x"], coords["y"]
        if double_click:
            await asyncio.to_thread(pyautogui.doubleClick, x, y)
        else:
            await asyncio.to_thread(pyautogui.click, x, y)
        return f"Clicked '{target}' at ({x}, {y}), sir."
    except Exception as e:
        return f"Failed to click '{target}': {e}"


async def skip_youtube_ad(monitor_index: int = 1) -> str:
    """Attempts to locate and click the YouTube 'Skip Ad' / 'Skip ads' button on screen."""
    if pyautogui is None:
        return "pyautogui is not installed, sir."

    candidates = ("Skip ad", "Skip ads", "Skip")
    try:
        capture = await asyncio.to_thread(
            _capture_screen_sync,
            monitor_index=monitor_index,
            active_window_only=False,
            force_refresh=True,
        )
    except Exception as e:
        return f"Failed to capture screen for ad skip: {e}"

    for label in candidates:
        try:
            grounding_prompt = (
                f"Locate the YouTube '{label}' button on this screenshot. "
                "Return ONLY JSON: "
                '{"found": true, "label": "...", "confidence": 0.9, "box_1000": [ymin, xmin, ymax, xmax]}'
            )
            raw = await _query_vision(grounding_prompt, capture)
            coords = _parse_bbox_json(
                raw,
                orig_width=capture["orig_width"],
                orig_height=capture["orig_height"],
                offset_x=capture["offset_x"],
                offset_y=capture["offset_y"],
            )
            if coords and coords["confidence"] >= 0.45:
                x, y = coords["x"], coords["y"]
                await asyncio.to_thread(pyautogui.click, x, y)
                return f"Skipped ad by clicking '{label}' at ({x}, {y}), sir."
        except Exception:
            continue

    return "No skippable ad button was detected on screen, sir."
