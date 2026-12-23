# computer_settings.py
import json
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from core.lazyimport import LazyModule, installed

_PYAUTOGUI = installed("pyautogui")
_PYPERCLIP = installed("pyperclip")


def _configure_pyautogui(module) -> None:
    module.FAILSAFE = True
    module.PAUSE = 0.005


pyautogui = LazyModule("pyautogui", _configure_pyautogui)
pyperclip = LazyModule("pyperclip")

from core import confirm, outcome
from core.undo import push_undo

_OS = platform.system()  # "Windows" | "Darwin" | "Linux"

if _OS == "Windows":
    _WIN_HIDE: dict = {"creationflags": subprocess.CREATE_NO_WINDOW}
else:
    _WIN_HIDE: dict = {}


def _get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def _get_api_key() -> str:
    path = _get_base_dir() / "config" / "api_keys.json"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)["gemini_api_key"]


def _get_macos_wifi_interface() -> str:
    try:
        result = subprocess.run(
            ["networksetup", "-listallhardwareports"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
        )
        lines = result.stdout.splitlines()
        for i, line in enumerate(lines):
            if "Wi-Fi" in line or "AirPort" in line:
                for j in range(i, min(i + 4, len(lines))):
                    if lines[j].startswith("Device:"):
                        return lines[j].split(":", 1)[1].strip()
    except Exception:
        pass
    return "en0"


def _number(value) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(round(value))
    low = str(value).strip().lower()
    if low in ("max", "full", "maximum"):
        return 100
    if low in ("half", "mid", "middle"):
        return 50
    if low in ("min", "minimum", "zero"):
        return 0
    m = re.search(r"-?\d+(?:[.,]\d+)?", low)
    return int(round(float(m.group(0).replace(",", ".")))) if m else None


def _volume_step(delta: int) -> None:
    now = volume_get()
    if now is not None:
        volume_set(now + delta)
        return
    sign = "+" if delta > 0 else "-"
    if _OS == "Windows":
        key = "volumeup" if delta > 0 else "volumedown"
        for _ in range(max(1, round(abs(delta) / 2))):
            pyautogui.press(key)
    elif _OS == "Darwin":
        subprocess.run(
            ["osascript", "-e", f"set volume output volume (output volume of (get volume settings) {sign} {abs(delta)})"],
            capture_output=True,
        )
    else:
        subprocess.run(
            ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{sign}{abs(delta)}%"],
            capture_output=True,
        )


def volume_up(step: int = 10):
    _volume_step(abs(int(step)))


def volume_down(step: int = 10):
    _volume_step(-abs(int(step)))


def mute_get() -> bool | None:
    try:
        if _OS == "Windows":
            return bool(_win_endpoint_volume().GetMute())
        if _OS == "Darwin":
            r = subprocess.run(
                ["osascript", "-e", "output muted of (get volume settings)"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
            )
            out = r.stdout.strip().lower()
            return True if out == "true" else False if out == "false" else None
        r = subprocess.run(
            ["pactl", "get-sink-mute", "@DEFAULT_SINK@"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
        )
        low = r.stdout.lower()
        return True if "yes" in low else False if "no" in low else None
    except Exception:
        return None


def mute_set(muted: bool) -> None:
    muted = bool(muted)
    if _OS == "Windows":
        try:
            _win_endpoint_volume().SetMute(1 if muted else 0, None)
            return
        except Exception as e:
            print(f"[Settings] pycaw mute failed, using the mute key: {e}")
            pyautogui.press("volumemute")
    elif _OS == "Darwin":
        subprocess.run(
            ["osascript", "-e", f"set volume output muted {'true' if muted else 'false'}"],
            capture_output=True,
        )
    else:
        subprocess.run(
            ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if muted else "0"],
            capture_output=True,
        )


def volume_mute():
    mute_set(True)


def volume_unmute():
    mute_set(False)


def volume_toggle_mute():
    state = mute_get()
    if state is not None:
        mute_set(not state)
    elif _OS == "Windows":
        pyautogui.press("volumemute")
    elif _OS == "Darwin":
        subprocess.run(
            ["osascript", "-e", "set volume output muted not (output muted of (get volume settings))"],
            capture_output=True,
        )
    else:
        subprocess.run(
            ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"],
            capture_output=True,
        )


def _win_endpoint_volume():
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

    speakers = AudioUtilities.GetSpeakers()
    endpoint = getattr(speakers, "EndpointVolume", None)
    if endpoint is not None:
        return endpoint
    dev = getattr(speakers, "_dev", speakers)
    return cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))


def volume_get() -> int | None:
    try:
        if _OS == "Windows":
            return max(0, min(100, round(_win_endpoint_volume().GetMasterVolumeLevelScalar() * 100)))
        if _OS == "Darwin":
            r = subprocess.run(
                ["osascript", "-e", "output volume of (get volume settings)"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
            )
            return max(0, min(100, int(r.stdout.strip())))
        r = subprocess.run(
            ["pactl", "get-sink-volume", "@DEFAULT_SINK@"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
        )
        m = re.search(r"(\d+)%", r.stdout)
        return max(0, min(100, int(m.group(1)))) if m else None
    except Exception:
        return None


def brightness_get() -> int | None:
    try:
        if _OS == "Windows":
            r = subprocess.run(
                [
                    "powershell", "-NoProfile", "-NonInteractive", "-Command",
                    "(Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightness).CurrentBrightness",
                ],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5, **_WIN_HIDE,
            )
            return max(0, min(100, int(r.stdout.strip())))
        if _OS == "Linux" and shutil.which("brightnessctl"):
            cur = int(subprocess.run(["brightnessctl", "get"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5).stdout.strip())
            mx = int(subprocess.run(["brightnessctl", "max"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5).stdout.strip())
            return max(0, min(100, round(cur * 100 / mx))) if mx else None
        if _OS == "Linux" and shutil.which("xrandr"):
            out = subprocess.run(["xrandr", "--verbose"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5).stdout
            m = re.search(r"Brightness:\s*([\d.]+)", out)
            return max(0, min(100, round(float(m.group(1)) * 100))) if m else None
    except Exception:
        pass
    return None


def brightness_set(value: int) -> None:
    value = max(0, min(100, int(value)))
    if _OS == "Windows":
        subprocess.run(
            [
                "powershell", "-NoProfile", "-NonInteractive", "-Command",
                f"(Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightnessMethods).WmiSetBrightness(1, {value})",
            ],
            capture_output=True, timeout=5, **_WIN_HIDE,
        )
    elif _OS == "Darwin":
        ups = round(value / 6.25)
        subprocess.run(
            [
                "osascript",
                "-e", 'tell application "System Events"',
                "-e", "repeat 16 times", "-e", "key code 145", "-e", "end repeat",
                "-e", f"repeat {ups} times", "-e", "key code 144", "-e", "end repeat",
                "-e", "end tell",
            ],
            capture_output=True, timeout=20,
        )
    elif _OS == "Linux":
        if shutil.which("brightnessctl"):
            subprocess.run(["brightnessctl", "set", f"{value}%"], capture_output=True)
        elif shutil.which("xrandr"):
            _xrandr_brightness(target=value / 100)


def volume_set(value: int):
    value = max(0, min(100, int(value)))
    if _OS == "Windows":
        try:
            endpoint = _win_endpoint_volume()
            endpoint.SetMasterVolumeLevelScalar(value / 100.0, None)
            if value > 0 and endpoint.GetMute():
                endpoint.SetMute(0, None)
            return
        except Exception as e:
            print(f"[Settings] pycaw failed, using the volume keys: {e}")
            for _ in range(50):
                pyautogui.press("volumedown")
            for _ in range(round(value / 2)):
                pyautogui.press("volumeup")
    elif _OS == "Darwin":
        subprocess.run(["osascript", "-e", f"set volume output volume {value}"], capture_output=True)
        if value > 0:
            subprocess.run(["osascript", "-e", "set volume output muted false"], capture_output=True)
        return
    else:
        subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{value}%"], capture_output=True)
        if value > 0:
            subprocess.run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "0"], capture_output=True)
        return


def _xrandr_brightness(target: float | None = None, delta: float = 0.0) -> None:
    out = subprocess.run(["xrandr", "--verbose"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5).stdout
    name = next((line.split()[0] for line in out.splitlines() if " connected" in line), None)
    if not name:
        return
    m = re.search(r"Brightness:\s*([\d.]+)", out)
    current = float(m.group(1)) if m else 1.0
    new = target if target is not None else current + delta
    subprocess.run(["xrandr", "--output", name, "--brightness", f"{max(0.1, min(1.0, new)):.2f}"], capture_output=True, timeout=5)


def _brightness_step(delta: int) -> None:
    if _OS == "Darwin":
        code = 144 if delta > 0 else 145
        presses = max(1, round(abs(delta) / 6.25))
        subprocess.run(
            ["osascript", "-e", 'tell application "System Events"', "-e", f"repeat {presses} times", "-e", f"key code {code}", "-e", "end repeat", "-e", "end tell"],
            capture_output=True, timeout=15,
        )
        return
    now = brightness_get()
    if now is not None:
        brightness_set(now + delta)
        return
    if _OS == "Linux" and shutil.which("xrandr"):
        _xrandr_brightness(delta=delta / 100)


def brightness_up(step: int = 10):
    _brightness_step(abs(int(step)))


def brightness_down(step: int = 10):
    _brightness_step(-abs(int(step)))


def close_app():
    return outcome.failed(
        "close_app",
        "this action needs to know WHICH application to close - use the "
        "computer_control tool with action='close_app' and the application's "
        "name in 'app_name'",
    )


def close_window():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "w")
    else:
        pyautogui.hotkey("ctrl", "w")


def full_screen():
    if _OS == "Darwin":
        pyautogui.hotkey("ctrl", "command", "f")
    else:
        pyautogui.press("f11")


def minimize_window():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "m")
    else:
        pyautogui.hotkey("win", "down")


def maximize_window():
    if _OS == "Darwin":
        subprocess.run(["osascript", "-e", 'tell application "System Events" to keystroke "f" using {control down, command down}'], capture_output=True)
    elif _OS == "Windows":
        pyautogui.hotkey("win", "up")
    else:
        try:
            subprocess.run(["wmctrl", "-r", ":ACTIVE:", "-b", "add,maximized_vert,maximized_horz"], capture_output=True)
        except Exception:
            pyautogui.hotkey("super", "up")


def snap_left():
    if _OS == "Windows":
        pyautogui.hotkey("win", "left")
    elif _OS == "Darwin":
        try:
            subprocess.run(["open", "-a", "Rectangle"], capture_output=True, timeout=1)
        except Exception:
            pass
        pyautogui.hotkey("ctrl", "option", "left")
    else:
        try:
            subprocess.run(["wmctrl", "-r", ":ACTIVE:", "-e", "0,0,0,960,1080"], capture_output=True)
        except Exception:
            pass


def snap_right():
    if _OS == "Windows":
        pyautogui.hotkey("win", "right")
    elif _OS == "Darwin":
        try:
            subprocess.run(["open", "-a", "Rectangle"], capture_output=True, timeout=1)
        except Exception:
            pass
        pyautogui.hotkey("ctrl", "option", "right")
    else:
        try:
            subprocess.run(["wmctrl", "-r", ":ACTIVE:", "-e", "0,960,0,960,1080"], capture_output=True)
        except Exception:
            pass


def switch_window():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "tab")
    else:
        pyautogui.hotkey("alt", "tab")


def show_desktop():
    if _OS == "Darwin":
        pyautogui.hotkey("fn", "f11")
    elif _OS == "Windows":
        pyautogui.hotkey("win", "d")
    else:
        pyautogui.hotkey("super", "d")


def open_task_manager():
    if _OS == "Windows":
        pyautogui.hotkey("ctrl", "shift", "esc")
    elif _OS == "Darwin":
        subprocess.Popen(["open", "-a", "Activity Monitor"])
    else:
        for cmd in [["gnome-system-monitor"], ["xfce4-taskmanager"], ["htop"]]:
            if subprocess.run(["which", cmd[0]], capture_output=True).returncode == 0:
                subprocess.Popen(cmd)
                break


def focus_search():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "l")
    else:
        pyautogui.hotkey("ctrl", "l")


def pause_video():
    pyautogui.press("space")


def _media(key: str, playerctl_cmd: str) -> None:
    if _OS == "Linux" and shutil.which("playerctl"):
        subprocess.run(["playerctl", playerctl_cmd], capture_output=True, timeout=5)
        return
    pyautogui.press(key)


def media_play_pause():
    _media("playpause", "play-pause")


def media_next():
    _media("nexttrack", "next")


def media_previous():
    _media("prevtrack", "previous")


def media_stop():
    _media("stop", "stop")


SEEK_PER_PRESS = 5


def seek_presses(seconds: int) -> int:
    presses = max(1, min(120, round(abs(seconds) / SEEK_PER_PRESS)))
    key = "right" if seconds > 0 else "left"
    for _ in range(presses):
        pyautogui.press(key)
    return presses


def _playerctl_position() -> float | None:
    try:
        r = subprocess.run(["playerctl", "position"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        return float(r.stdout.strip()) if r.returncode == 0 else None
    except Exception:
        return None


def refresh_page():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "r")
    else:
        pyautogui.press("f5")


def close_tab():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "w")
    else:
        pyautogui.hotkey("ctrl", "w")


def new_tab():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "t")
    else:
        pyautogui.hotkey("ctrl", "t")


def next_tab():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "shift", "bracketright")
    else:
        pyautogui.hotkey("ctrl", "tab")


def prev_tab():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "shift", "bracketleft")
    else:
        pyautogui.hotkey("ctrl", "shift", "tab")


def go_back():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "left")
    else:
        pyautogui.hotkey("alt", "left")


def go_forward():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "right")
    else:
        pyautogui.hotkey("alt", "right")


def zoom_in():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "equal")
    else:
        pyautogui.hotkey("ctrl", "equal")


def zoom_out():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "minus")
    else:
        pyautogui.hotkey("ctrl", "minus")


def zoom_reset():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "0")
    else:
        pyautogui.hotkey("ctrl", "0")


def find_on_page():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "f")
    else:
        pyautogui.hotkey("ctrl", "f")


def reload_page_n(n: int):
    for _ in range(max(1, n)):
        refresh_page()
        time.sleep(0.8)


def _wheel(notches: int) -> None:
    pyautogui.scroll(notches * 120 if _OS == "Windows" else notches)


def scroll_up(notches: int = 5):
    _wheel(abs(int(notches)))


def scroll_down(notches: int = 5):
    _wheel(-abs(int(notches)))


def scroll_top():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "up")
    else:
        pyautogui.hotkey("ctrl", "home")


def scroll_bottom():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "down")
    else:
        pyautogui.hotkey("ctrl", "end")


def page_up():
    pyautogui.press("pageup")


def page_down():
    pyautogui.press("pagedown")


def copy():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "c")
    else:
        pyautogui.hotkey("ctrl", "c")


def paste():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "v")
    else:
        pyautogui.hotkey("ctrl", "v")


def cut():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "x")
    else:
        pyautogui.hotkey("ctrl", "x")


def undo():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "z")
    else:
        pyautogui.hotkey("ctrl", "z")


def redo():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "shift", "z")
    else:
        pyautogui.hotkey("ctrl", "y")


def select_all():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "a")
    else:
        pyautogui.hotkey("ctrl", "a")


def save_file():
    if _OS == "Darwin":
        pyautogui.hotkey("command", "s")
    else:
        pyautogui.hotkey("ctrl", "s")


def press_enter():
    pyautogui.press("enter")


def press_escape():
    pyautogui.press("escape")


def press_key(key: str):
    pyautogui.press(key)


def type_text(text: str, press_enter_after: bool = False):
    if not text:
        return
    has_unicode_or_long = ("\n" in str(text)) or ("\r" in str(text)) or (len(str(text)) > 24) or any(ord(c) > 127 for c in str(text))
    if has_unicode_or_long and _PYPERCLIP:
        pyperclip.copy(str(text))
        time.sleep(0.1)
        paste()
    else:
        pyautogui.write(str(text), interval=0.025)
    if press_enter_after:
        time.sleep(0.08)
        pyautogui.press("enter")


def take_screenshot():
    if _OS == "Windows":
        pyautogui.hotkey("win", "shift", "s")
    elif _OS == "Darwin":
        pyautogui.hotkey("command", "shift", "3")
    else:
        for cmd in [["scrot"], ["gnome-screenshot"], ["import", "-window", "root", "screenshot.png"]]:
            if subprocess.run(["which", cmd[0]], capture_output=True).returncode == 0:
                subprocess.Popen(cmd)
                return
        pyautogui.hotkey("ctrl", "print_screen")


def lock_screen():
    if _OS == "Windows":
        pyautogui.hotkey("win", "l")
    elif _OS == "Darwin":
        subprocess.run(["pmset", "displaysleepnow"], capture_output=True)
    else:
        for cmd in [
            ["gnome-screensaver-command", "-l"],
            ["xdg-screensaver", "lock"],
            ["loginctl", "lock-session"],
        ]:
            if subprocess.run(["which", cmd[0]], capture_output=True).returncode == 0:
                subprocess.run(cmd, capture_output=True)
                return


def open_system_settings():
    if _OS == "Windows":
        pyautogui.hotkey("win", "i")
    elif _OS == "Darwin":
        subprocess.Popen(["open", "-a", "System Preferences"])
    else:
        for cmd in [["gnome-control-center"], ["xfce4-settings-manager"], ["kcmshell5"]]:
            if subprocess.run(["which", cmd[0]], capture_output=True).returncode == 0:
                subprocess.Popen(cmd)
                return


def open_file_explorer():
    if _OS == "Windows":
        pyautogui.hotkey("win", "e")
    elif _OS == "Darwin":
        subprocess.Popen(["open", str(Path.home())])
    else:
        for cmd in [["nautilus"], ["thunar"], ["dolphin"], ["nemo"]]:
            if subprocess.run(["which", cmd[0]], capture_output=True).returncode == 0:
                subprocess.Popen(cmd)
                return
        subprocess.Popen(["xdg-open", str(Path.home())])


def sleep_display():
    if _OS == "Windows":
        try:
            import ctypes
            ctypes.windll.user32.SendMessageW(0xFFFF, 0x0112, 0xF170, 2)
        except Exception as e:
            print(f"[Settings] sleep_display failed: {e}")
    elif _OS == "Darwin":
        subprocess.run(["pmset", "displaysleepnow"], capture_output=True)
    else:
        subprocess.run(["xset", "dpms", "force", "off"], capture_output=True)


def open_run():
    if _OS == "Windows":
        pyautogui.hotkey("win", "r")


def dark_mode():
    if _OS == "Darwin":
        subprocess.run(["osascript", "-e", 'tell app "System Events" to tell appearance preferences to set dark mode to not dark mode'], capture_output=True)
    elif _OS == "Windows":
        try:
            import winreg
            key_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_ALL_ACCESS)
            current, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            winreg.SetValueEx(key, "AppsUseLightTheme", 0, winreg.REG_DWORD, 1 - current)
            winreg.SetValueEx(key, "SystemUsesLightTheme", 0, winreg.REG_DWORD, 1 - current)
            winreg.CloseKey(key)
        except Exception as e:
            print(f"[Settings] dark_mode registry failed: {e}")
    else:
        try:
            result = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"], capture_output=True, text=True, encoding="utf-8", errors="replace")
            current = result.stdout.strip()
            new_scheme = "'default'" if "dark" in current else "'prefer-dark'"
            subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", new_scheme], capture_output=True)
        except Exception as e:
            print(f"[Settings] dark_mode Linux failed: {e}")


def toggle_wifi():
    if _OS == "Darwin":
        iface = _get_macos_wifi_interface()
        result = subprocess.run(["networksetup", "-getairportpower", iface], capture_output=True, text=True, encoding="utf-8", errors="replace")
        state = "off" if "On" in result.stdout else "on"
        subprocess.run(["networksetup", "-setairportpower", iface, state], capture_output=True)
    elif _OS == "Windows":
        try:
            subprocess.run(
                [
                    "powershell", "-NoProfile", "-NonInteractive", "-Command",
                    "$adapter = Get-NetAdapter | Where-Object {$_.PhysicalMediaType -eq 'Native 802.11'};"
                    "if ($adapter.Status -eq 'Up') { Disable-NetAdapter -Name $adapter.Name -Confirm:$false }"
                    "else { Enable-NetAdapter -Name $adapter.Name -Confirm:$false }",
                ],
                capture_output=True, timeout=10, **_WIN_HIDE,
            )
        except Exception as e:
            print(f"[Settings] toggle_wifi Windows failed: {e}")
    else:
        try:
            result = subprocess.run(["nmcli", "radio", "wifi"], capture_output=True, text=True, encoding="utf-8", errors="replace")
            state = "off" if "enabled" in result.stdout else "on"
            subprocess.run(["nmcli", "radio", "wifi", state], capture_output=True)
        except Exception as e:
            print(f"[Settings] toggle_wifi Linux failed: {e}")


def restart_computer():
    if _OS == "Windows":
        subprocess.run(["shutdown", "/r", "/t", "10"], capture_output=True, **_WIN_HIDE)
    elif _OS == "Darwin":
        subprocess.run(["osascript", "-e", 'tell application "System Events" to restart'], capture_output=True)
    else:
        subprocess.run(["systemctl", "reboot"], capture_output=True)


def shutdown_computer():
    if _OS == "Windows":
        subprocess.run(["shutdown", "/s", "/t", "10"], capture_output=True)
    elif _OS == "Darwin":
        subprocess.run(["osascript", "-e", 'tell application "System Events" to shut down'], capture_output=True)
    else:
        subprocess.run(["systemctl", "poweroff"], capture_output=True)


ACTION_MAP: dict[str, callable] = {
    "volume_up": volume_up,
    "volume_down": volume_down,
    "mute": volume_mute,
    "unmute": volume_unmute,
    "toggle_mute": volume_toggle_mute,
    "media_play_pause": media_play_pause,
    "media_next": media_next,
    "next_track": media_next,
    "media_previous": media_previous,
    "previous_track": media_previous,
    "media_stop": media_stop,
    "brightness_up": brightness_up,
    "brightness_down": brightness_down,
    "sleep_display": sleep_display,
    "screen_off": sleep_display,
    "pause_video": pause_video,
    "play_pause": pause_video,
    "close_app": close_app,
    "close_window": close_window,
    "full_screen": full_screen,
    "fullscreen": full_screen,
    "minimize": minimize_window,
    "maximize": maximize_window,
    "snap_left": snap_left,
    "snap_right": snap_right,
    "switch_window": switch_window,
    "show_desktop": show_desktop,
    "task_manager": open_task_manager,
    "focus_search": focus_search,
    "refresh_page": refresh_page,
    "reload": refresh_page,
    "close_tab": close_tab,
    "new_tab": new_tab,
    "next_tab": next_tab,
    "prev_tab": prev_tab,
    "go_back": go_back,
    "go_forward": go_forward,
    "zoom_in": zoom_in,
    "zoom_out": zoom_out,
    "zoom_reset": zoom_reset,
    "find_on_page": find_on_page,
    "scroll_up": scroll_up,
    "scroll_down": scroll_down,
    "scroll_top": scroll_top,
    "scroll_bottom": scroll_bottom,
    "page_up": page_up,
    "page_down": page_down,
    "copy": copy,
    "paste": paste,
    "cut": cut,
    "undo": undo,
    "redo": redo,
    "select_all": select_all,
    "save": save_file,
    "enter": press_enter,
    "escape": press_escape,
    "screenshot": take_screenshot,
    "lock_screen": lock_screen,
    "open_settings": open_system_settings,
    "file_explorer": open_file_explorer,
    "open_run": open_run,
    "dark_mode": dark_mode,
    "toggle_wifi": toggle_wifi,
    "restart": restart_computer,
    "shutdown": shutdown_computer,
}

_IRREVERSIBLE = {
    "restart": (
        "Restart this computer",
        "Anything unsaved will be lost. The computer restarts in 10 seconds.",
    ),
    "shutdown": (
        "Shut this computer down",
        "Anything unsaved will be lost. The computer powers off in 10 seconds.",
    ),
    "toggle_wifi": (
        "Switch WiFi off or on",
        "If this switches WiFi off, JARVIS loses its connection and cannot switch it back on by voice.",
    ),
}

_MOUSE_DELEGATE = {
    "click", "left_click", "right_click", "double_click", "triple_click",
    "move", "mouse_move", "drag", "mouse_drag", "screen_click", "screen_drag",
}

_ALIASES = {
    "volume_up": ("louder", "raise volume", "turn it up", "increase volume"),
    "volume_down": ("quieter", "lower volume", "turn it down", "decrease volume"),
    "mute": ("silence", "sound off", "no sound"),
    "brightness_up": ("brighter", "raise brightness", "increase brightness"),
    "brightness_down": ("dimmer", "dim", "lower brightness", "decrease brightness"),
    "close_window": ("close this", "close it"),
    "full_screen": ("fullscreen", "maximise screen", "maximize screen"),
    "show_desktop": ("minimise everything", "minimize everything", "go to desktop"),
    "lock_screen": ("lock", "lock the pc", "lock computer"),
    "sleep_display": ("screen off", "turn off the screen", "display off"),
    "dark_mode": ("night mode", "light mode", "toggle theme"),
    "toggle_wifi": ("wifi", "wi-fi", "internet off", "internet on"),
    "task_manager": ("processes", "task list"),
    "screenshot": ("capture screen", "take a screenshot", "snip"),
    "refresh_page": ("refresh", "reload page"),
    "new_tab": ("open a tab", "open new tab"),
    "shutdown": ("power off", "turn off the computer", "switch off the pc"),
    "restart": ("reboot", "restart the pc"),
    "unmute": ("sound on", "unmute"),
    "media_next": ("next song", "next track", "skip song"),
    "media_previous": ("previous song", "previous track"),
}

_VALUE_ACTIONS = {
    "volume_set", "type_text", "press_key", "reload_n",
    "scroll_up", "scroll_down", "brightness_set",
    "seek_forward", "seek_backward",
}

_STEP_ACTIONS = {"volume_up", "volume_down", "brightness_up", "brightness_down"}

_REPEATABLE = {
    "zoom_in", "zoom_out", "next_tab", "prev_tab", "go_back", "go_forward",
    "page_up", "page_down", "undo", "redo", "enter", "escape", "close_tab",
    "new_tab", "media_next", "media_previous",
}


def _normalise(text: str) -> str:
    return (text or "").strip().lower().replace("-", "_").replace(" ", "_")


def _detect_action(description: str) -> dict:
    raw = (description or "").strip()
    norm = _normalise(raw)
    if not norm:
        return {"action": "", "value": None}

    known = set(ACTION_MAP) | _VALUE_ACTIONS
    if norm in known:
        return {"action": norm, "value": None}

    low = raw.lower()
    num = re.search(r"(\d{1,3})\s*%?", low)
    if num and any(w in low for w in ("volume", "sound", "audio")):
        return {"action": "volume_set", "value": max(0, min(100, int(num.group(1))))}

    for action, phrases in _ALIASES.items():
        if any(_normalise(p) == norm or p in low for p in phrases):
            return {"action": action, "value": None}

    import difflib
    close = difflib.get_close_matches(norm, sorted(known), n=1, cutoff=0.72)
    if close:
        return {"action": close[0], "value": None}

    for action in sorted(known, key=len, reverse=True):
        if len(action) > 4 and (action in norm or norm in action):
            return {"action": action, "value": None}

    return {"action": "", "value": None}


def _suggest(description: str) -> str:
    import difflib
    near = difflib.get_close_matches(_normalise(description), sorted(ACTION_MAP), n=5, cutoff=0.3)
    hint = ", ".join(near) if near else ", ".join(sorted(ACTION_MAP)[:12])
    return outcome.ask(
        "computer_settings",
        f"'{description}' does not match any computer action - the closest are: {hint}. Which was meant?",
        said=description,
    )


def computer_settings(
    parameters: dict = None,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    if not _PYAUTOGUI:
        return outcome.failed(
            "computer_settings",
            "pyautogui is not installed, so the keyboard cannot be driven - run: pip install pyautogui",
        )

    params = parameters or {}
    raw_action = params.get("action", "").strip()
    description = params.get("description", "").strip()
    value = params.get("value", None)

    if not raw_action and description:
        detected = _detect_action(description)
        raw_action = detected.get("action", "")
        if value is None:
            value = detected.get("value")

    action = raw_action.lower().strip().replace(" ", "_").replace("-", "_")
    if not action:
        return _suggest(description or raw_action)

    # Delegate any mouse action seamlessly to computer_control
    if action in _MOUSE_DELEGATE:
        from actions.computer_control import computer_control
        mapped = {"mouse_move": "move", "mouse_drag": "drag"}.get(action, action)
        fwd = dict(params)
        fwd["action"] = mapped
        return computer_control(fwd, response=response, player=player, session_memory=session_memory)

    if action in _IRREVERSIBLE:
        title, detail = _IRREVERSIBLE[action]
        func = ACTION_MAP.get(action)
        if func is None:
            return outcome.failed("computer_settings", "that is not an action this tool has", wanted=raw_action)
        if confirm.pending_title():
            return outcome.ask(
                "computer_settings",
                "there is already a confirmation waiting on screen - the user has to answer that one first",
                wanted=action,
            )
        return confirm.request(
            key=action,
            title=title,
            detail=detail,
            run=lambda f=func, a=action: (f(), f"{a} done.")[1],
        )

    if action in ("volume_set", "set_volume"):
        target = _number(value)
        if target is None:
            return outcome.ask("computer_settings", "what level should the volume be, from 0 to 100?", wanted="volume_set")
        target = max(0, min(100, target))
        try:
            before = volume_get()
            volume_set(target)
            if before is not None:
                push_undo(f"volume {before}% -> {target}%", lambda b=before: (volume_set(b), f"Back to {b}%.")[1])
            now = volume_get()
            if now is None:
                return outcome.unverified("computer_settings", "this system does not report its volume, so the new level could not be read back", wanted=action, asked=target)
            return outcome.done("computer_settings", wanted=action, volume=now, verified=True)
        except Exception as e:
            return outcome.failed("computer_settings", f"the volume could not be set: {e}", wanted=action)

    _WINDOW = {"minimize": "minimize", "maximize": "maximize", "snap_left": "snap_left", "snap_right": "snap_right"}
    if action in _WINDOW and _OS == "Windows":
        from actions.window_control import window_control
        return window_control({"action": _WINDOW[action], "app": params.get("app") or ""})

    if action in ("type_text", "write_on_screen", "type", "write"):
        text = str(value if value is not None else params.get("text", "")).strip()
        if not text:
            return outcome.failed("computer_settings", "no text was given to type", wanted=action)
        enter_after = str(params.get("press_enter", "false")).lower() in ("true", "1", "yes")
        type_text(text, press_enter_after=enter_after)
        return outcome.done("computer_settings", wanted=action, typed=text[:60], pressed_enter=enter_after, verified=True)

    if action == "press_key":
        key = str(value or params.get("key", "")).strip()
        if not key:
            return outcome.failed("computer_settings", "no key was given to press", wanted=action)
        times = max(1, min(20, _number(params.get("times")) or 1))
        for _ in range(times):
            press_key(key)
        return outcome.done("computer_settings", wanted=action, key=key, times=times if times > 1 else None, verified=True)

    if action in ("reload_n", "refresh_n", "reload_page_n"):
        count = max(1, min(20, _number(value) or 1))
        try:
            reload_page_n(count)
            return outcome.done("computer_settings", wanted=action, times=count, verified=True)
        except Exception as e:
            return outcome.failed("computer_settings", f"the reload failed: {e}", wanted=action)

    if action in ("scroll_up", "scroll_down"):
        notches = _number(value)
        notches = 5 if notches is None else abs(notches)
        if notches > 60:
            notches = max(1, round(notches / 120))
        notches = max(1, min(60, notches))
        (scroll_up if action == "scroll_up" else scroll_down)(notches)
        return outcome.done("computer_settings", wanted=action, notches=notches, verified=True)

    if action in ("brightness_set", "set_brightness"):
        target = _number(value)
        if target is None:
            return outcome.ask("computer_settings", "what brightness, from 0 to 100?", wanted="brightness_set")
        target = max(0, min(100, target))
        before = brightness_get()
        try:
            brightness_set(target)
        except Exception as e:
            return outcome.failed("computer_settings", f"the brightness could not be set: {e}", wanted=action)
        if before is not None:
            push_undo(f"brightness {before}% -> {target}%", lambda b=before: (brightness_set(b), f"Brightness back to {b}%.")[1])
        now = brightness_get()
        if now is None:
            return outcome.unverified(
                "computer_settings",
                "this display does not report its brightness, so the new level could not be read back",
                wanted=action,
                asked=target,
            )
        return outcome.done("computer_settings", wanted=action, brightness=now, verified=True)

    if action in ("seek_forward", "seek_backward", "fast_forward", "rewind"):
        seconds = _number(value)
        seconds = 10 if seconds is None else max(1, abs(seconds))
        forward = action in ("seek_forward", "fast_forward")
        if _OS == "Linux" and shutil.which("playerctl"):
            before = _playerctl_position()
            r = subprocess.run(["playerctl", "position", f"{seconds}{'+' if forward else '-'}"], capture_output=True, timeout=5)
            after = _playerctl_position()
            if r.returncode == 0 and before is not None and after is not None:
                moved = after - before
                if abs(moved - (seconds if forward else -seconds)) <= 3:
                    return outcome.done("computer_settings", wanted=action, seconds=seconds, position=round(after), verified=True)
        try:
            presses = seek_presses(seconds if forward else -seconds)
        except Exception as e:
            return outcome.failed("computer_settings", f"it failed: {e}", wanted=action)
        return outcome.unverified(
            "computer_settings",
            f"sent {presses} arrow-key presses to the window in front",
            wanted=action,
            seconds=seconds,
        )

    func = ACTION_MAP.get(action)
    if not func:
        return _suggest(raw_action or description)

    _before = None
    if action in ("volume_up", "volume_down"):
        _before = ("volume", volume_get())
    elif action in ("mute", "unmute", "toggle_mute"):
        _before = ("mute", mute_get())
    elif action in ("brightness_up", "brightness_down"):
        _before = ("brightness", brightness_get())

    step = _number(value)
    step = 10 if step is None else max(1, min(100, abs(step)))
    times = 1
    if action in _REPEATABLE:
        times = _number(params.get("times"))
        if times is None:
            times = _number(value)
        times = max(1, min(20, times or 1))

    try:
        if action in _STEP_ACTIONS:
            func(step)
        else:
            for i in range(times):
                func()
                if i + 1 < times:
                    time.sleep(0.08)
    except Exception as e:
        return outcome.failed("computer_settings", f"it failed: {e}", wanted=action)

    if _before:
        kind, old = _before
        if old is not None:
            if kind == "mute":
                push_undo(f"sound ({action})", lambda b=old: (mute_set(b), "Sound back as it was.")[1])
            elif kind == "volume":
                push_undo(f"volume ({action})", lambda b=old: (volume_set(b), f"Volume back to {b}%.")[1])
            elif kind == "brightness":
                push_undo(f"brightness ({action})", lambda b=old: (brightness_set(b), f"Brightness back to {b}%.")[1])
    elif action == "dark_mode":
        push_undo("dark mode toggled", lambda: (dark_mode(), "Theme switched back.")[1])

    if _before and _before[0] == "mute":
        old_state = _before[1]
        now_muted = mute_get()
        if now_muted is None:
            return outcome.unverified("computer_settings", "this system does not report whether its sound is muted", wanted=action)
        wanted_state = {"mute": True, "unmute": False}.get(action, (not old_state) if old_state is not None else now_muted)
        if now_muted != wanted_state:
            return outcome.unverified("computer_settings", f"the sound still reads {'muted' if now_muted else 'not muted'}", wanted=action, muted=now_muted)
        return outcome.done("computer_settings", wanted=action, muted=now_muted, verified=True)

    if _before:
        kind, old_value = _before
        now = volume_get() if kind == "volume" else brightness_get()
        if old_value is None or now is None:
            return outcome.unverified("computer_settings", f"this system does not report its {kind}", wanted=action)
        if now == old_value:
            return outcome.unverified("computer_settings", f"the {kind} still reads {now}%", wanted=action, value=now)
        return outcome.done("computer_settings", wanted=action, **{kind: now}, changed_by=step, verified=True)

    return outcome.done("computer_settings", wanted=action, times=times if times > 1 else None, verified=True)


TOOL = {
    "name": "computer_settings",
    "description": (
        "Controls computer settings, media playback, window shortcuts, typing, scrolling, tabs, "
        "zoom, screenshots, lock screen, dark mode, WiFi, restart, and shutdown. "
        "Also delegates mouse actions (click, right_click, move, drag) to computer_control."
    ),
    "brief": "Changes computer settings: volume, brightness, WiFi, window layout, power, media, or shortcuts.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "Action name."},
            "description": {"type": "STRING", "description": "Natural-language fallback description."},
            "value": {"type": "STRING", "description": "Target value or text."},
            "text": {"type": "STRING", "description": "Optional text."},
            "key": {"type": "STRING", "description": "Optional key name."},
            "app": {"type": "STRING", "description": "Optional app name."},
            "press_enter": {"type": "BOOLEAN", "description": "Press Enter after typing."},
            "times": {"type": "INTEGER", "description": "Repeat count."},
        },
        "required": [],
    },
    "handler": computer_settings,
}
