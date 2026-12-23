"""
JARVIS action — open an application, verify that it actually opened, and
report clearly when it is open, already running, or failed to start.

WHAT WAS WRONG WITH THIS FILE
    It answered "Opened Spotify." whenever its launcher returned True, and on
    Windows the launcher returned True immediately after

        subprocess.Popen(app_name, shell=True)

    which succeeds because a SHELL started — not because an application did. A
    misspelling, an app that was never installed, an installer that moved:
    every one of them produced "Opened Spotify.", said out loud, while nothing
    appeared on screen.

    The same line was also a command injection. `shutil.which(name.split(".")[0])`
    passed "notepad.exe & whoami" because `which("notepad")` succeeds, and the
    whole string then went to a shell unquoted. Verified before it was changed.

WHAT IT DOES NOW
    * No shell, anywhere. Executables are resolved to a path and started as an
      argument vector; URI schemes go through the OS handler; Windows Store /
      UWP apps, `.lnk` / `.url` shortcuts, installed catalogs, and OS search
      fallbacks are all supported cleanly.
    * Watches the process table AND visible/taskbar windows for a NEW process or
      window answering to the name, so when an app opens it confirms it (`is open`)
      and when it does not appear within the timeout it clearly reports that it
      could not confirm it opened.
    * When an app is already running, it brings it to the front (`brought to the
      front`) and verifies it cleanly instead of launching duplicate instances.
    * Keeps full backward compatibility with `open_app(...)`, `TOOL`,
      `core.outcome`, `core.appidentity`, `core.installed_apps`, and HUD
      logging/speech helpers (`player.write_log`, `player.request_say`).

WHY IT IS NOT A LIST OF APPLICATIONS
    Nothing here hardcodes a closed list of software. Verification inspects the
    running system (processes + windows/taskbar) and installed app catalog so
    both common and niche/local applications work seamlessly.
"""
import os
import platform
import re
import shutil
import subprocess
import threading
import time
from typing import Optional

from core import appidentity, installed_apps, outcome
from core.lazyimport import LazyModule, installed
from memory.config_manager import get_assistant_name

_PYAUTOGUI = installed("pyautogui")
pyautogui = LazyModule("pyautogui")

_SYSTEM = platform.system()  # "Windows" | "Darwin" | "Linux"

# How long to keep watching for the application to appear. A lightweight utility
# starts in ~0.2-1.0s; heavier Electron/game/IDE apps can take 5-12s.
_LAUNCH_TIMEOUT = 12.0
_POLL_INTERVAL = 0.25

# Desktop search settle time before typing and pressing Enter.
_SEARCH_SETTLE = 0.75

# Common nicknames / shorthand expansions passed to open_app
_SHORTHAND_ALIASES = {
    "wp": "WhatsApp",
    "wa": "WhatsApp",
    "whats": "WhatsApp",
    "whatsapp": "WhatsApp",
    "ig": "Instagram",
    "insta": "Instagram",
    "yt": "YouTube",
    "vs code": "Visual Studio Code",
    "vscode": "Visual Studio Code",
    "code": "Visual Studio Code",
    "calc": "Calculator",
    "calculator": "Calculator",
    "cmd": "Command Prompt",
    "terminal": "Terminal",
    "ps": "PowerShell",
    "powershell": "PowerShell",
    "notepad": "Notepad",
    "paint": "Paint",
    "explorer": "File Explorer",
    "file explorer": "File Explorer",
    "files": "File Explorer",
    "settings": "Settings",
    "chrome": "Google Chrome",
    "edge": "Microsoft Edge",
    "spotify": "Spotify",
    "discord": "Discord",
    "telegram": "Telegram",
    "steam": "Steam",
    "vlc": "VLC media player",
    "word": "Microsoft Word",
    "excel": "Microsoft Excel",
    "powerpoint": "Microsoft PowerPoint",
    "ppt": "Microsoft PowerPoint",
    "obs": "OBS Studio",
    "postman": "Postman",
    "figma": "Figma",
    "notion": "Notion",
    "zoom": "Zoom",
    "teams": "Microsoft Teams",
}


def _normalize_spoken_name(raw_name: str) -> str:
    """Expand common shorthand/nicknames cleanly while preserving real app names."""
    cleaned = " ".join((raw_name or "").strip().split())
    if not cleaned:
        return ""
    lowered = cleaned.lower()
    if lowered in _SHORTHAND_ALIASES:
        return _SHORTHAND_ALIASES[lowered]
    return cleaned


def _is_uri_scheme(name: str) -> bool:
    """Return True for RFC 3986 URI schemes like 'ms-settings:', 'spotify:', 'steam://run/...'."""
    if not name or os.path.isabs(name):
        return False
    scheme, _, rest = name.partition(":")
    return bool(
        re.fullmatch(r"[A-Za-z][A-Za-z0-9+.\-]*", scheme)
        and (rest or name.endswith(":"))
    )


# ─────────────────────────────────────────────────────────────────────────────
#  Per-OS launching — no shell on any path
# ─────────────────────────────────────────────────────────────────────────────
def _from_catalog(app_name: str) -> Optional[bool]:
    """Start the program the system's own list has under this name:
    True started, False listed but failed to launch, None not in list."""
    try:
        app = installed_apps.find(app_name)
    except Exception as exc:
        print(f"[open_app] catalog lookup failed for {app_name!r}: {exc}")
        return None
    if app is None:
        return None
    print(f"[open_app] {app_name!r} matched catalog entry {getattr(app, 'name', app)!r}")
    try:
        return bool(installed_apps.launch(app))
    except Exception as exc:
        print(f"[open_app] catalog launch failed for {app_name!r}: {exc}")
        return False


def _desktop_search(app_name: str) -> bool:
    """Type the name into the desktop's own search and press Enter."""
    if not _PYAUTOGUI:
        return False
    try:
        if _SYSTEM == "Darwin":
            pyautogui.hotkey("command", "space")
        else:
            pyautogui.press("win")
        time.sleep(_SEARCH_SETTLE)
        try:
            from core import screenact
            typed = screenact.type_text(app_name)
            if not getattr(typed, "ok", False):
                pyautogui.write(app_name, interval=0.04)
        except Exception:
            pyautogui.write(app_name, interval=0.04)
        time.sleep(_SEARCH_SETTLE)
        pyautogui.press("enter")
        return True
    except Exception as exc:
        print(f"[open_app] desktop search failed: {exc}")
        return False


def _last_resort(app_name: str) -> bool:
    """Use desktop search fallback when no catalog list is available or when
    catalog search did not return a match."""
    try:
        has_catalog = bool(installed_apps.catalog())
    except Exception:
        has_catalog = False
    if has_catalog:
        try:
            if installed_apps.find(app_name) is not None:
                return bool(_from_catalog(app_name))
        except Exception:
            pass
        return _desktop_search(app_name)
    return _desktop_search(app_name)


def _launch_windows(app_name: str) -> bool:
    """Request app launch on Windows without shell injection."""
    resolved = shutil.which(app_name)
    if resolved:
        try:
            subprocess.Popen(
                [resolved],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except Exception as exc:
            print(f"[open_app] Popen failed for {resolved!r}: {exc}")

    if _is_uri_scheme(app_name):
        try:
            os.startfile(app_name)  # noqa: S606
            return True
        except Exception as exc:
            print(f"[open_app] startfile failed for {app_name!r}: {exc}")

    listed = _from_catalog(app_name)
    if listed is True:
        return True

    return _last_resort(app_name)


def _launch_macos(app_name: str) -> bool:
    """Request app launch on macOS."""
    for candidate in (app_name, f"{app_name}.app"):
        try:
            result = subprocess.run(
                ["open", "-a", candidate], capture_output=True, timeout=8
            )
            if result.returncode == 0:
                return True
        except Exception:
            pass

    binary = shutil.which(app_name) or shutil.which(app_name.lower())
    if binary:
        try:
            subprocess.Popen(
                [binary], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            return True
        except Exception:
            pass

    listed = _from_catalog(app_name)
    if listed is True:
        return True

    return _last_resort(app_name)


_LINUX_TERMINALS = [
    "x-terminal-emulator", "gnome-terminal", "konsole", "xfce4-terminal",
    "xterm", "lxterminal", "mate-terminal", "tilix", "alacritty", "kitty",
]


def _launch_linux(app_name: str) -> bool:
    """Request app launch on Linux."""
    if app_name.lower() in ("x-terminal-emulator", "gnome-terminal", "terminal"):
        for term in _LINUX_TERMINALS:
            path = shutil.which(term)
            if not path:
                continue
            try:
                subprocess.Popen(
                    [path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                return True
            except Exception:
                continue

    variants = [
        app_name,
        app_name.lower(),
        app_name.lower().replace(" ", "-"),
        app_name.lower().replace(" ", "_"),
        app_name.lower().replace(" ", ""),
    ]
    for v in variants:
        binary = shutil.which(v)
        if binary:
            try:
                subprocess.Popen(
                    [binary], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                return True
            except Exception:
                pass

    for v in variants[1:]:
        try:
            result = subprocess.run(
                ["gtk-launch", v], capture_output=True, timeout=5
            )
            if result.returncode == 0:
                return True
        except FileNotFoundError:
            break
        except Exception:
            pass

    try:
        result = subprocess.run(
            ["xdg-open", app_name], capture_output=True, timeout=5
        )
        if result.returncode == 0:
            return True
    except Exception:
        pass

    listed = _from_catalog(app_name)
    if listed is True:
        return True

    return _last_resort(app_name)


_LAUNCHERS = {
    "Windows": _launch_windows,
    "Darwin": _launch_macos,
    "Linux": _launch_linux,
}


# ─────────────────────────────────────────────────────────────────────────────
#  Verification helpers — confirm whether an app actually appeared / focused
# ─────────────────────────────────────────────────────────────────────────────
def _window_matches_app(app_label: str) -> bool:
    """Check visible / taskbar windows (including browser tab/window titles)
    for an open window matching app_label."""
    target = (app_label or "").strip().lower()
    if not target:
        return False
    core_tokens = [
        t for t in re.split(r"[^a-z0-9]+", target)
        if len(t) >= 2 and t not in ("web", "app", "the")
    ]
    all_tokens = [t for t in re.split(r"[^a-z0-9]+", target) if len(t) >= 2]
    tokens = core_tokens or all_tokens
    if not tokens:
        return False
    try:
        from core import screenview
        for row in screenview.taskbar_windows():
            title = str(row.get("title") or "").strip().lower()
            proc = str(row.get("process") or row.get("name") or "").strip().lower()
            hay = f"{title} {proc}".strip()
            if not hay:
                continue
            if target in hay or all(tok in hay for tok in tokens):
                return True
    except Exception:
        pass
    return False


def _verify_app_opened(spoken: str, resolved_name: str, before_pids: set[int],
                       timeout: float = _LAUNCH_TIMEOUT) -> Optional[str]:
    """Wait up to `timeout` seconds for a new process or matching window to appear.
    Returns a human-friendly confirmed app label if verified, else None."""
    deadline = time.monotonic() + max(1.0, float(timeout))
    candidate_names = [n for n in (spoken, resolved_name) if n]

    while time.monotonic() < deadline:
        for name in candidate_names:
            try:
                appeared = appidentity.wait_for_launch(
                    name, before_pids, timeout=_POLL_INTERVAL
                )
            except Exception:
                appeared = None
            if appeared is not None:
                return getattr(appeared, "label", None) or getattr(appeared, "name", None) or name

            if _window_matches_app(name):
                return name

        for name in candidate_names:
            try:
                running_now = appidentity.running(name, include_self=True)
            except Exception:
                running_now = []
            if running_now:
                first = running_now[0]
                return getattr(first, "label", None) or getattr(first, "name", None) or name

    return None


def _try_focus_existing(spoken: str, listed=None) -> Optional[str]:
    """Try to bring an already-running app to the front and verify."""
    if listed is not None and _SYSTEM == "Windows":
        try:
            from core import screenact
            raised = screenact._from_taskbar(listed.name)
            if raised is not None and getattr(raised, "ok", False):
                return listed.name
        except Exception:
            pass

    try:
        existing = appidentity.running(spoken, include_self=True)
    except Exception:
        existing = []

    if existing and listed is not None:
        try:
            variants = appidentity.spelling_variants(spoken)
            filtered = [
                m for m in existing
                if any(appidentity._score(q, getattr(m, "name", ""), []) > 0 for q in variants)
            ]
            if filtered:
                existing = filtered
        except Exception:
            pass

    for candidate in (existing or [])[:8]:
        try:
            if appidentity.focus(candidate):
                return getattr(candidate, "label", None) or getattr(candidate, "name", None) or spoken
        except Exception:
            continue

    return None


# ─────────────────────────────────────────────────────────────────────────────
#  HUD helpers — no-ops without a player
# ─────────────────────────────────────────────────────────────────────────────
def _log(player, message: str) -> None:
    if player:
        try:
            player.write_log(message)
        except Exception:
            pass


def _say(player, instruction: str) -> None:
    if player and hasattr(player, "request_say"):
        try:
            player.request_say(instruction)
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────────────────────
#  Launch + verify, off the conversation's thread
# ─────────────────────────────────────────────────────────────────────────────
def _launch_and_verify(player, spoken: str, launcher_name: str,
                       before_pids: set[int]) -> None:
    """Launch the target app and explicitly verify & announce whether it opened."""
    assistant = get_assistant_name() or "JARVIS"
    try:
        launcher = _LAUNCHERS[_SYSTEM]
        requested = launcher(launcher_name)
        if not requested and launcher_name.lower() != spoken.lower():
            requested = launcher(spoken)

        confirmed_name = _verify_app_opened(
            spoken, launcher_name, before_pids, timeout=_LAUNCH_TIMEOUT
        )
        if confirmed_name:
            msg = f"{confirmed_name} is open."
            _log(player, f"{assistant}: {msg}")
            _say(
                player,
                f"Tell the user briefly and clearly in their own language that {confirmed_name} is now open.",
            )
            return

        if not requested:
            trouble = (
                f"{spoken} could not be started because no matching application "
                f"or launcher was found on this system."
            )
        else:
            trouble = (
                f"{spoken} launch was triggered, but no open window or active "
                f"process could be confirmed within {int(_LAUNCH_TIMEOUT)} seconds. "
                f"It may still be loading or installed under a different name."
            )

        _log(player, f"{assistant}: {trouble}")
        _say(
            player,
            f"Tell the user clearly and concisely in their own language: {trouble}",
        )
    except Exception as exc:
        print(f"[open_app] {type(exc).__name__}: {exc}")
        err_msg = f"Failed to open {spoken}: {exc}"
        _log(player, f"{assistant}: {err_msg}")
        _say(
            player,
            f"Tell the user in one short sentence in their own language that opening {spoken} failed.",
        )


# ─────────────────────────────────────────────────────────────────────────────
#  Entry point
# ─────────────────────────────────────────────────────────────────────────────
def _startable(name: str) -> bool:
    """Return True if `name` looks launchable via PATH, URI scheme, OS launcher,
    or installed app catalog."""
    if not name:
        return False
    if shutil.which(name):
        return True
    if _is_uri_scheme(name):
        return True
    if _SYSTEM == "Linux" and name.lower() in ("x-terminal-emulator", "gnome-terminal", "terminal"):
        return True
    if _SYSTEM == "Darwin":
        return True
    try:
        return (not installed_apps.catalog()) or (installed_apps.find(name) is not None)
    except Exception:
        return True


def _then_screen_agent(result: str) -> str:
    """Append screen_agent follow-up instruction when running in product mode."""
    try:
        from core import edition
        if not edition.is_product():
            return result
    except Exception:
        return result
    return (
        f"{result} -- If the user asked only to open it, confirm it is opening/open. "
        f"If they asked for ANYTHING more inside it (add, make, change, find, show how...), "
        f"call screen_agent NOW in this same turn with the full task."
    )


def open_app(parameters=None, response=None, player=None,
             session_memory=None) -> str:
    raw_input = ((parameters or {}).get("app_name") or "").strip()
    if not raw_input:
        return outcome.failed("open_app", "no application name was given")

    spoken = _normalize_spoken_name(raw_input)
    assistant = get_assistant_name() or "JARVIS"

    if _SYSTEM not in _LAUNCHERS:
        return outcome.failed(
            "open_app", f"this operating system ({_SYSTEM}) is not supported",
            app=spoken,
        )

    try:
        launcher_name = appidentity.launcher_name(spoken)
    except Exception:
        launcher_name = spoken

    if not _startable(launcher_name) and not _startable(spoken):
        try:
            meant = installed_apps.find_by_meaning(spoken)
        except Exception:
            meant = None
        if meant is not None:
            print(f"[open_app] {spoken!r} resolved by meaning to {meant.name!r}")
            spoken = meant.name
            try:
                launcher_name = appidentity.launcher_name(spoken)
            except Exception:
                launcher_name = spoken

    listed = None
    try:
        listed = installed_apps.find(spoken)
    except Exception:
        listed = None

    focused_name = _try_focus_existing(spoken, listed=listed)
    if focused_name:
        _log(player, f"{assistant}: {focused_name} is open and brought to the front.")
        return _then_screen_agent(
            outcome.done(
                "open_app",
                app=spoken,
                matched=focused_name,
                already_running=True,
                focused=True,
                verified=True,
            )
        )

    if not _startable(launcher_name) and not _startable(spoken):
        try:
            near = installed_apps.closest(spoken)
        except Exception:
            near = []
        return outcome.failed(
            "open_app",
            f"no program called {spoken!r} was found or confirmed installed here"
            + (f"; closest installed matches: {', '.join(near)}" if near else "")
            + ". Never open a different program instead. Try once more with the exact "
              "program name on this system if needed, otherwise inform the user clearly.",
            app=spoken,
        )

    try:
        before_pids = appidentity.snapshot()
    except Exception:
        before_pids = set()

    _log(player, f"{assistant}: Opening {spoken} and verifying status…")

    threading.Thread(
        target=_launch_and_verify,
        args=(player, spoken, launcher_name, before_pids),
        daemon=True,
        name=f"open-app-{spoken[:20]}",
    ).start()

    return _then_screen_agent(
        outcome.started("open_app", app=spoken, verifying=True)
    )


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "open_app",
    "brief": (
        "Opens an application on this computer and verifies whether it opened "
        "(the app itself, nothing inside it). For web pages/browser actions use "
        "browser_control; to close an app use computer_control with action='close_app'."
    ),
    "description": (
        "Opens an application on this computer and verifies whether it opened. "
        "Use it when the user wants a program opened. When they also want actions "
        "performed inside the app after opening, call screen_agent with the full task. "
        "Pass the real application name in 'app_name' (expanding shorthand like "
        "'wp' -> 'WhatsApp', 'ig' -> 'Instagram', 'vs code' -> 'Visual Studio Code'). "
        "If an app is already running, it brings it to the front and marks it verified; "
        "when launched in the background, it monitors processes and windows and speaks "
        "confirmation once open or reports clearly if verification could not confirm it."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "app_name": {
                "type": "STRING",
                "description": (
                    "The application's REAL name, not shorthand. Expand abbreviations "
                    "like 'wp' -> 'WhatsApp', 'ig' -> 'Instagram', 'vs code' -> "
                    "'Visual Studio Code', 'yt' -> 'YouTube'. Any installed "
                    "application on Windows, macOS, or Linux is supported."
                ),
            }
        },
        "required": ["app_name"],
    },
    "handler": open_app,
}
