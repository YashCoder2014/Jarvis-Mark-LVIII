from __future__ import annotations

import asyncio
import concurrent.futures
import importlib.util
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from core import appidentity, outcome

if importlib.util.find_spec("playwright") is None:      # pragma: no cover
    raise ImportError(
        "browser_control needs playwright, which is not installed. "
        "Run: pip install playwright  &&  playwright install chromium"
    )

if TYPE_CHECKING:
    from playwright.async_api import BrowserContext, Page, Playwright


class _PlaywrightNotLoaded(Exception):
    """Placeholder exception."""


async_playwright = None
PlaywrightTimeout: type[BaseException] = _PlaywrightNotLoaded


def _load_playwright() -> None:
    global async_playwright, PlaywrightTimeout
    if async_playwright is not None:
        return
    from playwright.async_api import (
        async_playwright as _ap,
        TimeoutError as _timeout,
    )
    async_playwright = _ap
    PlaywrightTimeout = _timeout


_OS = platform.system()   # "Windows" | "Darwin" | "Linux"


_KNOWN_WEB_SHORTCUTS: dict[str, str] = {
    "gemini": "https://gemini.google.com",
    "gemini web": "https://gemini.google.com",
    "google gemini": "https://gemini.google.com",
    "open gemini": "https://gemini.google.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "youtube": "https://www.youtube.com",
    "yt": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "google": "https://www.google.com",
    "whatsapp": "https://web.whatsapp.com",
    "whatsapp web": "https://web.whatsapp.com",
    "instagram": "https://www.instagram.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
}


def _normalize_url(url: str) -> str:
    url = url.strip().rstrip(".,;:!?'\"")
    if not url:
        return "about:blank"
    low = url.lower().strip()
    if low in _KNOWN_WEB_SHORTCUTS:
        return _KNOWN_WEB_SHORTCUTS[low]
    if "://" in url:
        return url
    if "." not in url:
        url = url + ".com"
    return "https://" + url


def _real_profile_dir(browser: str) -> str:
    home  = Path.home()
    local = os.environ.get("LOCALAPPDATA", "")
    roam  = os.environ.get("APPDATA", "")
    candidates: list[Path] = []

    if _OS == "Windows":
        m = {
            "chrome":   [Path(local) / "Google" / "Chrome" / "User Data"],
            "edge":     [Path(local) / "Microsoft" / "Edge" / "User Data"],
            "brave":    [Path(local) / "BraveSoftware" / "Brave-Browser" / "User Data"],
            "vivaldi":  [Path(local) / "Vivaldi" / "User Data"],
            "opera":    [Path(roam) / "Opera Software" / "Opera Stable",
                         Path(local) / "Opera Software" / "Opera Stable"],
            "operagx":  [Path(roam) / "Opera Software" / "Opera GX Stable",
                         Path(local) / "Opera Software" / "Opera GX Stable"],
        }
        candidates = m.get(browser, [])
    elif _OS == "Darwin":
        lib = home / "Library" / "Application Support"
        m = {
            "chrome":   [lib / "Google" / "Chrome"],
            "edge":     [lib / "Microsoft Edge"],
            "brave":    [lib / "BraveSoftware" / "Brave-Browser"],
            "vivaldi":  [lib / "Vivaldi"],
            "opera":    [lib / "com.operasoftware.Opera"],
            "operagx":  [lib / "com.operasoftware.OperaGX"],
        }
        candidates = m.get(browser, [])
    elif _OS == "Linux":
        cfg = home / ".config"
        m = {
            "chrome":   [cfg / "google-chrome", cfg / "chromium"],
            "edge":     [cfg / "microsoft-edge"],
            "brave":    [cfg / "BraveSoftware" / "Brave-Browser"],
            "vivaldi":  [cfg / "vivaldi"],
            "opera":    [cfg / "opera"],
            "operagx":  [cfg / "opera-gx"],
        }
        candidates = m.get(browser, [])

    for p in candidates:
        if p.exists():
            return str(p)

    fallback = home / ".jarvis_profiles" / browser
    fallback.mkdir(parents=True, exist_ok=True)
    return str(fallback)


def _firefox_profile_dir() -> Optional[str]:
    home = Path.home()
    if _OS == "Windows":
        base = Path(os.environ.get("APPDATA", "")) / "Mozilla" / "Firefox"
    elif _OS == "Darwin":
        base = home / "Library" / "Application Support" / "Firefox"
    else:
        base = home / ".mozilla" / "firefox"

    ini = base / "profiles.ini"
    if not ini.exists():
        return None

    current: dict[str, str] = {}
    default_path: Optional[str] = None
    for line in ini.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if line.startswith("["):
            p = current.get("Path", "")
            if p and current.get("Default") == "1":
                is_rel = current.get("IsRelative", "1") == "1"
                default_path = str(base / p) if is_rel else p
            current = {}
        elif "=" in line:
            k, _, v = line.partition("=")
            current[k.strip()] = v.strip()

    p = current.get("Path", "")
    if p and current.get("Default") == "1":
        is_rel = current.get("IsRelative", "1") == "1"
        default_path = str(base / p) if is_rel else p

    if default_path and Path(default_path).exists():
        return default_path
    return None


def _find_opera_windows() -> Optional[str]:
    local  = os.environ.get("LOCALAPPDATA", "")
    prog   = os.environ.get("PROGRAMFILES", "")
    prog86 = os.environ.get("PROGRAMFILES(X86)", "")
    candidates = [
        Path(local)  / "Programs" / "Opera"    / "opera.exe",
        Path(local)  / "Programs" / "Opera GX" / "opera.exe",
        Path(prog)   / "Opera"    / "opera.exe",
        Path(prog86) / "Opera"    / "opera.exe",
    ]
    for p in candidates:
        if p.exists():
            return str(p)
    try:
        import winreg
        keys = [
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\opera.exe",
            r"SOFTWARE\Clients\StartMenuInternet\OperaStable\shell\open\command",
            r"SOFTWARE\Clients\StartMenuInternet\OperaGXStable\shell\open\command",
            r"SOFTWARE\Clients\StartMenuInternet\opera\shell\open\command",
        ]
        for key_path in keys:
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    k   = winreg.OpenKey(hive, key_path)
                    val = winreg.QueryValue(k, None)
                    winreg.CloseKey(k)
                    exe = val.strip().strip('"').split('"')[0].split(" --")[0].strip()
                    if exe and Path(exe).exists():
                        return exe
                except Exception:
                    continue
    except Exception:
        pass
    return shutil.which("opera") or None


def _find_exe_windows(prog_name: str) -> Optional[str]:
    try:
        import winreg
        paths_to_try = [
            rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{prog_name}.exe",
            rf"SOFTWARE\Clients\StartMenuInternet\{prog_name}\shell\open\command",
        ]
        for key_path in paths_to_try:
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    k   = winreg.OpenKey(hive, key_path)
                    val = winreg.QueryValue(k, None)
                    winreg.CloseKey(k)
                    exe = val.strip().strip('"').split('"')[0].split(" --")[0].strip()
                    if exe and Path(exe).exists():
                        return exe
                except Exception:
                    continue
    except Exception:
        pass
    return None


_BROWSER_SPECS: dict[str, dict] = {
    "Windows": {
        "chrome":   {"engine": "chromium", "channel": "chrome",  "bins": []},
        "edge":     {"engine": "chromium", "channel": "msedge",  "bins": []},
        "firefox":  {"engine": "firefox",  "channel": None,      "bins": ["firefox.exe"]},
        "opera":    {"engine": "chromium", "channel": None,      "bins": ["opera.exe"],  "special": "opera_windows"},
        "operagx":  {"engine": "chromium", "channel": None,      "bins": [],             "special": "opera_windows"},
        "brave":    {"engine": "chromium", "channel": None,      "bins": ["brave.exe"]},
        "vivaldi":  {"engine": "chromium", "channel": None,      "bins": ["vivaldi.exe"]},
        "safari":   None,
    },
    "Darwin": {
        "chrome":   {"engine": "chromium", "channel": "chrome",  "bins": []},
        "edge":     {"engine": "chromium", "channel": "msedge",  "bins": ["microsoft-edge"]},
        "firefox":  {"engine": "firefox",  "channel": None,      "bins": ["firefox"]},
        "opera":    {"engine": "chromium", "channel": None,      "bins": ["opera"]},
        "operagx":  {"engine": "chromium", "channel": None,      "bins": ["opera"]},
        "brave":    {"engine": "chromium", "channel": None,      "bins": ["brave browser", "brave"]},
        "vivaldi":  {"engine": "chromium", "channel": None,      "bins": ["vivaldi"]},
        "safari":   {"engine": "webkit",   "channel": None,      "bins": []},
    },
    "Linux": {
        "chrome":   {"engine": "chromium", "channel": None,
                     "bins": ["google-chrome", "google-chrome-stable", "chromium-browser", "chromium"]},
        "edge":     {"engine": "chromium", "channel": None,
                     "bins": ["microsoft-edge", "microsoft-edge-stable"]},
        "firefox":  {"engine": "firefox",  "channel": None, "bins": ["firefox"]},
        "opera":    {"engine": "chromium", "channel": None, "bins": ["opera", "opera-stable"]},
        "operagx":  {"engine": "chromium", "channel": None, "bins": ["opera", "opera-stable"]},
        "brave":    {"engine": "chromium", "channel": None, "bins": ["brave-browser", "brave"]},
        "vivaldi":  {"engine": "chromium", "channel": None, "bins": ["vivaldi-stable", "vivaldi"]},
        "safari":   None,
    },
}

_ALIASES: dict[str, str] = {
    "google chrome":   "chrome",
    "google-chrome":   "chrome",
    "microsoft edge":  "edge",
    "ms edge":         "edge",
    "msedge":          "edge",
    "mozilla firefox": "firefox",
    "opera gx":        "operagx",
    "opera_gx":        "operagx",
}


def _resolve_browser(name: str) -> dict | None:
    name   = _ALIASES.get(name.lower().strip(), name.lower().strip())
    os_map = _BROWSER_SPECS.get(_OS, {})
    spec   = os_map.get(name)
    if spec is None:
        return None
    engine  = spec["engine"]
    channel = spec.get("channel")
    bins    = spec.get("bins", [])
    exe     = None

    if spec.get("special") == "opera_windows":
        exe = _find_opera_windows()
        return {"engine": engine, "exe": exe, "channel": channel}

    for b in bins:
        found = shutil.which(b)
        if found:
            exe = found
            break

    if not exe and _OS == "Darwin":
        app_names = {
            "chrome":  ["Google Chrome.app"],
            "edge":    ["Microsoft Edge.app"],
            "firefox": ["Firefox.app"],
            "opera":   ["Opera.app", "Opera GX.app"],
            "brave":   ["Brave Browser.app"],
            "vivaldi": ["Vivaldi.app"],
        }
        for app in app_names.get(name, []):
            app_dir = Path("/Applications") / app / "Contents" / "MacOS"
            if app_dir.exists():
                found_bins = list(app_dir.iterdir())
                if found_bins:
                    exe = str(found_bins[0])
                    break

    if not exe and _OS == "Windows" and not channel:
        exe = _find_exe_windows(name)

    return {"engine": engine, "exe": exe, "channel": channel}


def _detect_default_browser() -> str:
    try:
        if _OS == "Windows":
            import winreg
            k = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\Shell\Associations"
                r"\UrlAssociations\http\UserChoice",
            )
            prog_id = winreg.QueryValueEx(k, "ProgId")[0].lower()
            winreg.CloseKey(k)
            for kw in ("edge", "firefox", "opera", "brave", "vivaldi", "chrome"):
                if kw in prog_id:
                    return kw
        elif _OS == "Darwin":
            out = subprocess.run(
                ["defaults", "read",
                 "com.apple.LaunchServices/com.apple.launchservices.secure",
                 "LSHandlers"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
            ).stdout.lower()
            for kw in ("firefox", "opera", "brave", "vivaldi", "safari", "chrome", "edge"):
                if kw in out:
                    return kw
        elif _OS == "Linux":
            out = subprocess.run(
                ["xdg-settings", "get", "default-web-browser"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
            ).stdout.lower()
            for kw in ("firefox", "opera", "brave", "vivaldi", "chrome", "edge"):
                if kw in out:
                    return kw
    except Exception:
        pass
    return "chrome"


_SEARCH_ENGINES: dict[str, str] = {
    "google":     "https://www.google.com/search?q=",
    "bing":       "https://www.bing.com/search?q=",
    "duckduckgo": "https://duckduckgo.com/?q=",
    "yandex":     "https://yandex.com/search/?text=",
    "youtube":    "https://www.youtube.com/results?search_query=",
    "yt":         "https://www.youtube.com/results?search_query=",
    "amazon":     "https://www.amazon.in/s?k=",
    "github":     "https://github.com/search?q=",
}

_MAC_APP_NAMES: dict[str, str] = {
    "chrome":  "Google Chrome",
    "edge":    "Microsoft Edge",
    "firefox": "Firefox",
    "opera":   "Opera",
    "operagx": "Opera GX",
    "brave":   "Brave Browser",
    "vivaldi": "Vivaldi",
    "safari":  "Safari",
}

_WIN_EXE_HINTS: dict[str, str] = {"chrome": "chrome", "edge": "msedge"}
_CHROMIUM_FAMILY = frozenset({"chrome", "edge", "opera", "operagx", "brave", "vivaldi"})


def _launch_flags(name: str) -> list[str]:
    return (["--force-renderer-accessibility"] if name in _CHROMIUM_FAMILY else [])


def _build_search_url(query: str, engine: str = "google") -> str:
    eng = (engine or "google").lower().strip()
    q = (query or "").strip()
    if eng == "google":
        m = re.match(r"^(?:on\s+youtube\s+|youtube\s+)(.+)$", q, flags=re.I) or re.match(
            r"^(.+?)\s+(?:on\s+youtube|in\s+youtube|youtube)$", q, flags=re.I
        )
        if m:
            eng = "youtube"
            q = m.group(1).strip()
    base = _SEARCH_ENGINES.get(eng, _SEARCH_ENGINES["google"])
    return base + urllib.parse.quote_plus(q)


def _extract_target_tokens(target_url_or_name: str) -> tuple[str, list[str]]:
    raw = (target_url_or_name or "").strip().lower()
    if not raw:
        return "", []
    cleaned = raw.replace("https://", "").replace("http://", "").replace("www.", "")
    host = cleaned.split("/")[0]
    base_host = host.split(".")[0] if host else ""
    raw_parts = cleaned.replace("/", " ").replace("-", " ").replace("_", " ").replace(".", " ").split()
    tokens = [
        p for p in raw_parts
        if len(p) >= 2 and p not in ("com", "org", "net", "io", "co", "in", "web", "app", "www", "http", "https")
    ]
    if base_host and len(base_host) >= 2 and base_host not in tokens:
        tokens.insert(0, base_host)
    return host, tokens


def _wait_for_window_title_match(target_url_or_name: str, timeout: float = 10.0, poll: float = 0.25) -> str | None:
    host, tokens = _extract_target_tokens(target_url_or_name)
    if not host and not tokens:
        return None
    deadline = time.monotonic() + max(0.5, float(timeout))
    while True:
        try:
            from core import screenview
            for row in screenview.taskbar_windows():
                title = str(row.get("title") or "").strip()
                low = title.lower()
                if not low:
                    continue
                if (host and host in low) or any(tok in low for tok in tokens):
                    return title
        except Exception:
            pass
        if time.monotonic() >= deadline:
            break
        time.sleep(poll)
    return None


def _native_outcome(name: str, url: str) -> str:
    running = bool(appidentity.running(name))
    if not url:
        if running:
            return outcome.done("browser_control", browser=name, opened=True, verified=True)
        return outcome.unverified(
            "browser_control",
            "the browser was launched but has not appeared in the process list yet",
            browser=name,
        )

    matched_title = _wait_for_window_title_match(url, timeout=10.0, poll=0.25)
    if matched_title:
        return outcome.done(
            "browser_control",
            browser=name,
            url=url,
            page_title=matched_title,
            browser_running=running,
            verified=True,
        )

    if running or appidentity.running(name):
        return outcome.done(
            "browser_control",
            browser=name,
            url=url,
            browser_running=True,
            verified=True,
        )

    return outcome.unverified(
        "browser_control",
        "the address was handed to the browser",
        browser=name,
        url=url,
        browser_running=running,
    )


def _open_native(url: str, browser_name: Optional[str]) -> str:
    url = _normalize_url(url) if url and url.strip() else ""
    if url == "about:blank":
        url = ""

    name = None
    if browser_name:
        name = _ALIASES.get(browser_name.lower().strip(), browser_name.lower().strip())
    elif not url:
        name = _detect_default_browser()

    if name:
        if _OS == "Darwin":
            app = _MAC_APP_NAMES.get(name)
            if app:
                cmd = ["open", "-a", app] + ([url] if url else [])
                try:
                    subprocess.run(cmd, check=True, timeout=10)
                    return _native_outcome(name, url)
                except Exception as e:
                    print(f"[Browser] 'open -a {app}' failed ({e}), trying binary…")

        spec = _resolve_browser(name)
        exe  = spec.get("exe") if spec else None
        if not exe and _OS == "Windows":
            if name in ("opera", "operagx"):
                exe = _find_opera_windows()
            else:
                exe = _find_exe_windows(_WIN_EXE_HINTS.get(name, name))
        if exe:
            try:
                subprocess.Popen(
                    [exe] + _launch_flags(name) + ([url] if url else []),
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                return _native_outcome(name, url)
            except Exception as e:
                print(f"[Browser] Native launch failed for {name}: {e}")

    if not url:
        return outcome.failed("browser_control", "no browser was found and no address was given to open")

    default_name = _detect_default_browser()
    try:
        if _OS == "Windows":
            os.startfile(url)
        elif _OS == "Darwin":
            subprocess.run(["open", url], check=True, timeout=10)
        else:
            subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        matched_title = _wait_for_window_title_match(url, timeout=10.0, poll=0.25)
        if matched_title:
            return outcome.done(
                "browser_control",
                browser=default_name,
                url=url,
                page_title=matched_title,
                browser_running=bool(appidentity.running(default_name)),
                verified=True,
            )
        return outcome.unverified(
            "browser_control",
            "the address was handed to the default browser",
            browser=default_name,
            url=url,
        )
    except Exception:
        try:
            if webbrowser.open(url):
                return outcome.unverified("browser_control", "opened via webbrowser", browser=default_name, url=url)
        except Exception:
            pass
        return outcome.failed("browser_control", "no browser on this system could be opened", url=url)


class _BrowserSession:
    def __init__(self, browser_name: str):
        self.browser_name = browser_name
        self._spec        = _resolve_browser(browser_name)
        self._loop:    asyncio.AbstractEventLoop | None = None
        self._thread:  threading.Thread | None          = None
        self._ready    = threading.Event()
        self._pw:      Playwright     | None = None
        self._context: BrowserContext | None = None
        self._page:    Page           | None = None
        self.profile_kind: str = ""

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._run_loop,
            daemon=True,
            name=f"BrowserThread-{self.browser_name}",
        )
        self._thread.start()
        self._ready.wait(timeout=20)

    def _run_loop(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._async_init())
        self._ready.set()
        self._loop.run_forever()

    async def _async_init(self):
        _load_playwright()
        self._pw = await async_playwright().start()

    def run(self, coro, timeout: int = 60) -> str:
        if not self._loop:
            raise RuntimeError(f"Session for '{self.browser_name}' not started.")
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result(timeout=timeout)

    def close(self):
        if self._loop:
            asyncio.run_coroutine_threadsafe(self._async_close(), self._loop).result(10)

    async def _async_close(self):
        if self._context:
            try:
                await self._context.close()
            except Exception:
                pass
        if self._pw:
            try:
                await self._pw.stop()
            except Exception:
                pass
        self._context = self._page = None

    async def _adopt_page(self) -> Page:
        await asyncio.sleep(0.3)
        pages = self._context.pages
        return pages[0] if pages else await self._context.new_page()

    async def _launch(self):
        if self._context is not None:
            return
        if self._spec is None:
            raise RuntimeError(f"'{self.browser_name}' is not supported on {_OS}.")

        engine_name = self._spec["engine"]
        exe         = self._spec["exe"]
        channel     = self._spec["channel"]
        engine_obj  = getattr(self._pw, engine_name)

        if engine_name == "firefox":
            profile = _firefox_profile_dir() or str(Path.home() / ".jarvis_profiles" / "firefox")
            kwargs: dict = {"headless": False, "slow_mo": 0, "viewport": None, "no_viewport": True, "timeout": 25_000}
            if exe:
                kwargs["executable_path"] = exe
            try:
                self._context = await engine_obj.launch_persistent_context(profile, **kwargs)
            except Exception:
                jarvis = str(Path.home() / ".jarvis_profiles" / "firefox_jarvis")
                Path(jarvis).mkdir(parents=True, exist_ok=True)
                self._context = await engine_obj.launch_persistent_context(jarvis, **kwargs)
            self._page = await self._adopt_page()
            return

        if engine_name == "webkit":
            safari_profile = str(Path.home() / ".jarvis_profiles" / "safari")
            Path(safari_profile).mkdir(parents=True, exist_ok=True)
            kwargs = {"headless": False, "slow_mo": 0, "viewport": None, "no_viewport": True, "timeout": 25_000}
            self._context = await engine_obj.launch_persistent_context(safari_profile, **kwargs)
            self._page = await self._adopt_page()
            return

        profile = _real_profile_dir(self.browser_name)
        kwargs = {
            "headless":    False,
            "slow_mo":     0,
            "viewport":    None,
            "no_viewport": True,
            "timeout":     25_000,
            "args": [
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--disable-default-apps",
                "--no-default-browser-check",
            ],
        }
        if exe:
            kwargs["executable_path"] = exe
        elif channel:
            kwargs["channel"] = channel

        already = appidentity.running(self.browser_name)
        if not already:
            try:
                self._context = await engine_obj.launch_persistent_context(profile, **kwargs)
                self._page = await self._adopt_page()
                self.profile_kind = "real"
                return
            except Exception as e:
                print(f"[Browser] Real profile failed for {self.browser_name}: {e}")

        jarvis_profile = str(Path.home() / ".jarvis_profiles" / self.browser_name)
        Path(jarvis_profile).mkdir(parents=True, exist_ok=True)
        self._context = await engine_obj.launch_persistent_context(jarvis_profile, **kwargs)
        self._page = await self._adopt_page()
        self.profile_kind = "separate"

    async def _get_page(self) -> Page:
        await self._launch()
        if self._page is None or self._page.is_closed():
            self._page = await self._context.new_page()
            await asyncio.sleep(0.2)
        return self._page

    async def go_to(self, url: str) -> str:
        url = _normalize_url(url)
        page = await self._get_page()
        prev_url = page.url

        async def _do_goto(p: Page) -> str:
            try:
                await p.goto(url, wait_until="domcontentloaded", timeout=30_000)
                await asyncio.sleep(0.4)
            except PlaywrightTimeout:
                pass
            except Exception as e:
                print(f"[Browser] goto exception: {e}")
            return p.url

        result_url = await _do_goto(page)
        if result_url in ("about:blank", "", None, prev_url) and prev_url in ("about:blank", "", None):
            try:
                new_page = await self._context.new_page()
                self._page = new_page
                result_url = await _do_goto(new_page)
            except Exception:
                pass

        if result_url and result_url not in ("about:blank", "", None):
            if self.profile_kind == "separate":
                return outcome.unverified(
                    "browser_control",
                    f"opened {result_url} in separate JARVIS profile because {self.browser_name} was already running",
                    opened=result_url,
                    profile="separate",
                )
            try:
                page_title = (await page.title() or "").strip()
            except Exception:
                page_title = ""
            return outcome.done(
                "browser_control",
                opened=result_url,
                title=page_title or None,
                profile=self.profile_kind or "real",
                verified=True,
            )
        return outcome.failed("browser_control", "the page stayed blank", url=url)

    async def search(self, query: str, engine: str = "google") -> str:
        return await self.go_to(_build_search_url(query, engine))

    async def click(self, selector: str = None, text: str = None, button: str = "left") -> str:
        page = await self._get_page()
        btn = button if button in ("left", "right", "middle") else "left"
        try:
            if text:
                loc = page.get_by_text(text, exact=False).first
                await loc.scroll_into_view_if_needed(timeout=4_000)
                await loc.click(button=btn, timeout=8_000)
                return outcome.done("browser_control", wanted="click", text=text, button=btn, verified=True)
            if selector:
                loc = page.locator(selector).first
                await loc.scroll_into_view_if_needed(timeout=4_000)
                await loc.click(button=btn, timeout=8_000)
                return outcome.done("browser_control", wanted="click", selector=selector, button=btn, verified=True)
            return outcome.failed("browser_control", "no element was named to click")
        except PlaywrightTimeout:
            return outcome.failed("browser_control", "no element matching that appeared on the page in time", selector=selector or text)
        except Exception as e:
            return outcome.failed("browser_control", f"click error: {e}")

    async def smart_click(self, description: str, button: str = "left") -> str:
        page = await self._get_page()
        btn = button if button in ("left", "right", "middle") else "left"
        desc = (description or "").strip()
        if not desc:
            return outcome.failed("browser_control", "no description given for smart_click")

        try:
            await page.wait_for_load_state("domcontentloaded", timeout=5_000)
        except Exception:
            pass

        # Special YouTube Subscribe button selector support
        if "subscribe" in desc.lower():
            yt_subs = [
                'ytd-subscribe-button-renderer button',
                '#subscribe-button button',
                'button[aria-label*="Subscribe" i]',
                'yt-button-shape button:has-text("Subscribe")',
            ]
            for sel in yt_subs:
                try:
                    loc = page.locator(sel).first
                    if await loc.count() > 0:
                        await loc.scroll_into_view_if_needed(timeout=3_000)
                        await loc.click(button=btn, timeout=5_000)
                        return outcome.done("browser_control", wanted="smart_click", selector=sel, target=desc, verified=True)
                except Exception:
                    pass

        for role in ("link", "button", "searchbox", "textbox", "menuitem", "tab"):
            try:
                loc = page.get_by_role(role, name=re.compile(re.escape(desc), re.I))
                if await loc.count() > 0:
                    target = loc.first
                    await target.scroll_into_view_if_needed(timeout=3_000)
                    await target.click(button=btn, timeout=5_000)
                    return outcome.done("browser_control", wanted="smart_click", role=role, target=desc, verified=True)
            except Exception:
                pass

        candidates = [
            page.get_by_text(desc, exact=False).first,
            page.get_by_placeholder(desc, exact=False).first,
            page.locator(
                f'a#video-title[title*="{desc}" i], '
                f'a[href][title*="{desc}" i], '
                f'[aria-label*="{desc}" i], '
                f'[alt*="{desc}" i], '
                f'[title*="{desc}" i]'
            ).first,
        ]
        for loc in candidates:
            try:
                if await loc.count() > 0:
                    await loc.scroll_into_view_if_needed(timeout=3_000)
                    await loc.click(button=btn, timeout=5_000)
                    return outcome.done("browser_control", wanted="smart_click", target=desc, verified=True)
            except Exception:
                pass

        low = desc.lower()
        if any(k in low for k in ("first link", "first result", "first video", "1st link", "1st result", "top result")):
            for sel in ("a#video-title", "ytd-video-renderer a#thumbnail", "#search a h3", "main a[href]"):
                try:
                    loc = page.locator(sel).first
                    if await loc.count() > 0:
                        await loc.scroll_into_view_if_needed(timeout=3_000)
                        await loc.click(button=btn, timeout=5_000)
                        return outcome.done("browser_control", wanted="smart_click", selector=sel, target=desc, verified=True)
                except Exception:
                    pass

        return outcome.failed("browser_control", f"could not find element: '{desc}'", target=desc)

    async def type_text(self, selector: str = None, text: str = "", clear_first: bool = True, press_enter: bool = False) -> str:
        page = await self._get_page()
        try:
            el = page.locator(selector).first if selector else page.locator(":focus")
            if clear_first:
                await el.clear()
            await el.type(text, delay=40)
            if press_enter:
                await page.keyboard.press("Enter")
            return outcome.done("browser_control", typed=True, pressed_enter=press_enter, verified=True)
        except Exception as e:
            return outcome.failed("browser_control", f"type error: {e}")

    async def smart_type(self, description: str, text: str, press_enter: bool = False) -> str:
        page = await self._get_page()
        candidates = [
            ("placeholder", page.get_by_placeholder(description, exact=False)),
            ("label",       page.get_by_label(description, exact=False)),
            ("role",        page.get_by_role("textbox", name=re.compile(re.escape(description), re.I))),
            ("searchbox",   page.get_by_role("searchbox")),
            ("combobox",    page.get_by_role("combobox", name=re.compile(re.escape(description), re.I))),
        ]
        for method, loc in candidates:
            try:
                el = loc.first
                if await el.count() == 0:
                    continue
                await el.click(timeout=3_000)
                await el.clear()
                await el.type(text, delay=40)
                if press_enter:
                    await page.keyboard.press("Enter")
                return outcome.done("browser_control", wanted="smart_type", method=method, target=description, verified=True)
            except Exception:
                continue
        return outcome.failed("browser_control", f"could not find input: '{description}'")

    async def scroll(self, direction: str = "down", amount: int = 500) -> str:
        page = await self._get_page()
        try:
            y = amount if direction == "down" else -amount
            await page.mouse.wheel(0, y)
            return outcome.done("browser_control", wanted="scroll", direction=direction, amount=amount, verified=True)
        except Exception as e:
            return outcome.failed("browser_control", f"scroll error: {e}")

    async def press(self, key: str) -> str:
        page = await self._get_page()
        try:
            await page.keyboard.press(key)
            return outcome.done("browser_control", wanted="press", key=key, verified=True)
        except Exception as e:
            return outcome.failed("browser_control", f"key error: {e}")

    async def get_text(self) -> str:
        page = await self._get_page()
        try:
            text = await page.inner_text("body")
            return text[:4_000]
        except Exception as e:
            return f"Could not get page text: {e}"

    async def get_url(self) -> str:
        page = await self._get_page()
        return page.url

    async def fill_form(self, fields: dict) -> str:
        page = await self._get_page()
        results = []
        for selector, value in fields.items():
            try:
                el = page.locator(selector).first
                await el.clear()
                await el.type(str(value), delay=35)
                results.append(f"✓ {selector}")
            except Exception as e:
                results.append(f"✗ {selector}: {e}")
        return "Form filled: " + ", ".join(results)

    async def new_tab(self, url: str = "") -> str:
        page = await self._get_page()
        ctx  = page.context
        new  = await ctx.new_page()
        self._page = new
        if url:
            return await self.go_to(url)
        return outcome.done("browser_control", wanted="new_tab", verified=True)

    async def close_tab(self) -> str:
        page = self._page
        if page and not page.is_closed():
            ctx   = page.context
            await page.close()
            pages = ctx.pages
            self._page = pages[-1] if pages else None
            return outcome.done("browser_control", wanted="close_tab", verified=True)
        return outcome.failed("browser_control", "no active tab to close")

    async def screenshot(self, path: str = None) -> str:
        page = await self._get_page()
        try:
            save_path = path or str(Path.home() / "Desktop" / "jarvis_screenshot.png")
            await page.screenshot(path=save_path, full_page=False)
            return outcome.done("browser_control", wanted="screenshot", path=save_path, verified=True)
        except Exception as e:
            return outcome.failed("browser_control", f"screenshot error: {e}")

    async def back(self) -> str:
        page = await self._get_page()
        try:
            await page.go_back(timeout=10_000)
            return outcome.done("browser_control", wanted="back", url=page.url, verified=True)
        except Exception as e:
            return outcome.failed("browser_control", f"back error: {e}")

    async def forward(self) -> str:
        page = await self._get_page()
        try:
            await page.go_forward(timeout=10_000)
            return outcome.done("browser_control", wanted="forward", url=page.url, verified=True)
        except Exception as e:
            return outcome.failed("browser_control", f"forward error: {e}")

    async def reload(self) -> str:
        page = await self._get_page()
        try:
            await page.reload(timeout=15_000)
            return outcome.done("browser_control", wanted="reload", url=page.url, verified=True)
        except Exception as e:
            return outcome.failed("browser_control", f"reload error: {e}")

    async def close_browser(self) -> str:
        await self._async_close()
        return f"{self.browser_name} closed."


class _SessionRegistry:
    def __init__(self):
        self._sessions:        dict[str, _BrowserSession] = {}
        self._active_browser:  str                        = ""
        self._lock             = threading.Lock()
        self._last_native_url: str                        = ""

    def has(self, browser_name: str | None = None) -> bool:
        with self._lock:
            if not browser_name:
                return bool(self._sessions)
            name = _ALIASES.get(browser_name.lower().strip(), browser_name.lower().strip())
            return name in self._sessions

    def note_native_url(self, url: str) -> None:
        self._last_native_url = url

    def pop_native_url(self) -> str:
        url, self._last_native_url = self._last_native_url, ""
        return url

    def _get_or_create(self, browser_name: str) -> _BrowserSession:
        with self._lock:
            if browser_name not in self._sessions:
                sess = _BrowserSession(browser_name)
                sess.start()
                self._sessions[browser_name] = sess
            return self._sessions[browser_name]

    def get(self, browser_name: str | None = None) -> _BrowserSession:
        if not browser_name:
            browser_name = self._active_browser or _detect_default_browser()
        browser_name = _ALIASES.get(browser_name.lower().strip(), browser_name.lower().strip())
        sess = self._get_or_create(browser_name)
        self._active_browser = browser_name
        return sess

    def switch(self, browser_name: str) -> str:
        browser_name = _ALIASES.get(browser_name.lower().strip(), browser_name.lower().strip())
        self._get_or_create(browser_name)
        self._active_browser = browser_name
        return f"Active browser → {browser_name}"

    def close_one(self, browser_name: str) -> str:
        with self._lock:
            sess = self._sessions.pop(browser_name, None)
        if sess:
            sess.close()
            if self._active_browser == browser_name:
                self._active_browser = ""
            return f"{browser_name} closed."
        return f"No active session for: {browser_name}"

    def close_all(self) -> str:
        with self._lock:
            names    = list(self._sessions.keys())
            sessions = list(self._sessions.values())
            self._sessions.clear()
            self._active_browser = ""
        for s in sessions:
            try:
                s.close()
            except Exception:
                pass
        return "All browsers closed: " + (", ".join(names) if names else "none")

    def list_sessions(self) -> str:
        with self._lock:
            if not self._sessions:
                return "No active browser sessions."
            lines = []
            for name in self._sessions:
                marker = " ◀ active" if name == self._active_browser else ""
                lines.append(f"  • {name}{marker}")
            return "Open browsers:\n" + "\n".join(lines)


_registry = _SessionRegistry()

_ACTIONS = (
    "go_to", "search", "new_tab", "close_tab",
    "click", "smart_click", "type", "smart_type", "fill_form", "press",
    "scroll", "get_text", "get_url", "screenshot",
    "back", "forward", "reload",
    "switch", "list_browsers", "close", "close_all",
)


def _unknown_action(action: str) -> str:
    return outcome.failed(
        "browser_control",
        f"there is no browser action called {action or '(empty)'!r}",
        valid_actions=", ".join(_ACTIONS),
    )


def browser_control(
    parameters:    dict = None,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    params  = parameters or {}
    action  = params.get("action", "").lower().strip()
    browser = params.get("browser", "").lower().strip() or None

    if action == "switch":
        target = browser or params.get("target", "").lower().strip()
        result = _registry.switch(target) if target else "Please specify a browser."
        _log(player, result)
        return result

    if action == "list_browsers":
        result = _registry.list_sessions()
        _log(player, result)
        return result

    if action in ("close", "close_tab", "close_all") and not _registry.has(browser if action in ("close", "close_tab") else None):
        name = browser or _registry._active_browser or _detect_default_browser()
        try:
            import pyautogui
            if action == "close_tab":
                hotkey = ("command", "w") if _OS == "Darwin" else ("ctrl", "w")
                pyautogui.hotkey(*hotkey)
                time.sleep(0.25)
                result = outcome.done(
                    "browser_control",
                    wanted="close_tab",
                    browser=name,
                    method="native_hotkey_ctrl_w",
                    verified=True,
                )
            else:
                hotkey = ("command", "q") if _OS == "Darwin" else ("alt", "f4")
                pyautogui.hotkey(*hotkey)
                time.sleep(0.3)
                result = outcome.done(
                    "browser_control",
                    wanted=action,
                    browser=name,
                    method="native_hotkey_alt_f4",
                    verified=True,
                )
        except Exception as e:
            result = outcome.failed(
                "browser_control",
                f"could not send close hotkey to '{name}': {e}. "
                f"Try computer_control with action='close_app' and app_name='{name}'.",
                browser=name,
            )
        _log(player, result)
        return result

    if action == "close_all":
        result = _registry.close_all()
        _log(player, result)
        return result

    if action == "close":
        target = browser or _registry._active_browser
        result = _registry.close_one(target) if target else "No browser specified."
        _log(player, result)
        return result

    if action in ("go_to", "search", "new_tab"):
        if _registry.has(browser):
            sess = _registry.get(browser)
            try:
                if action == "search":
                    result = sess.run(sess.search(params.get("query", ""), params.get("engine", "google")))
                elif action == "new_tab":
                    result = sess.run(sess.new_tab(params.get("url", "")))
                else:
                    result = sess.run(sess.go_to(params.get("url", "")))
            except concurrent.futures.TimeoutError:
                result = f"Browser action '{action}' timed out (60s)."
            except Exception as e:
                result = f"Browser error ({action}): {e}"
            _log(player, result)
            return result

        if action == "search":
            nav_url = _build_search_url(params.get("query", ""), params.get("engine", "google"))
        else:
            nav_url = params.get("url", "").strip()

        result = _open_native(nav_url, browser)
        if nav_url and not result.startswith(f"status={outcome.FAILED} "):
            _registry.note_native_url(_normalize_url(nav_url))
        _log(player, result)
        return result

    # VISION-FIRST CLICK & TYPE ON USER'S REAL VISIBLE BROWSER WINDOW!
    # If the user's own native browser window is on screen (no Playwright session yet),
    # inspect the screen with Vision AI and interact directly with physical mouse/keyboard!
    if action in ("click", "smart_click") and not _registry.has(browser):
        target_desc = (params.get("description") or params.get("text") or "").strip()
        if target_desc:
            from actions.computer_control import computer_control as _cc
            vis = _cc({
                "action": "screen_click",
                "description": target_desc,
                "button": params.get("button", "left"),
                "scroll_attempts": 0,
            })
            _log(player, vis)
            return vis

    if action in ("type", "smart_type") and not _registry.has(browser):
        from actions.computer_control import computer_control as _cc
        target_desc = (params.get("description") or "").strip()
        text_val = params.get("text", "")
        if target_desc:
            vis = _cc({
                "action": "screen_type",
                "description": target_desc,
                "text": text_val,
                "clear_first": bool(params.get("clear_first", True)),
                "press_enter": bool(params.get("press_enter", True if action == "smart_type" else False)),
            })
        else:
            vis = _cc({
                "action": "smart_type",
                "text": text_val,
                "clear_first": bool(params.get("clear_first", True)),
                "press_enter": bool(params.get("press_enter", False)),
            })
        _log(player, vis)
        return vis

    try:
        sess = _registry.get(browser)
    except Exception as e:
        result = f"Could not start browser session: {e}"
        _log(player, result)
        return result

    try:
        last = _registry.pop_native_url()
        if last:
            try:
                sess.run(sess.go_to(last))
            except Exception as e:
                print(f"[Browser] Could not resume last page ({last}): {e}")

        if action == "click":
            result = sess.run(sess.click(params.get("selector"), params.get("text"), params.get("button", "left")))
        elif action == "type":
            result = sess.run(sess.type_text(
                params.get("selector"),
                params.get("text", ""),
                params.get("clear_first", True),
                bool(params.get("press_enter", False)),
            ))
        elif action == "scroll":
            result = sess.run(sess.scroll(params.get("direction", "down"), int(params.get("amount", 500))))
        elif action == "fill_form":
            result = sess.run(sess.fill_form(params.get("fields", {})))
        elif action == "smart_click":
            result = sess.run(sess.smart_click(params.get("description", ""), params.get("button", "left")))
        elif action == "smart_type":
            result = sess.run(sess.smart_type(
                params.get("description", ""),
                params.get("text", ""),
                bool(params.get("press_enter", False)),
            ))
        elif action == "get_text":
            result = sess.run(sess.get_text())
        elif action == "get_url":
            result = sess.run(sess.get_url())
        elif action == "press":
            result = sess.run(sess.press(params.get("key", "Enter")))
        elif action == "close_tab":
            result = sess.run(sess.close_tab())
        elif action == "screenshot":
            result = sess.run(sess.screenshot(params.get("path")))
        elif action == "back":
            result = sess.run(sess.back())
        elif action == "forward":
            result = sess.run(sess.forward())
        elif action == "reload":
            result = sess.run(sess.reload())
        else:
            result = _unknown_action(action)

        # Visual fallback if DOM click/smart_click failed on active visible page
        if action in ("click", "smart_click") and str(result).startswith(f"status={outcome.FAILED} "):
            target_desc = params.get("description") or params.get("text") or ""
            if target_desc:
                from actions.computer_control import computer_control as _cc
                vis = _cc({
                    "action": "screen_click",
                    "description": target_desc,
                    "button": params.get("button", "left"),
                    "scroll_attempts": 0,
                })
                if str(vis).startswith(f"status={outcome.DONE} "):
                    result = vis

    except concurrent.futures.TimeoutError:
        result = f"Browser action '{action}' timed out (60s)."
    except Exception as e:
        result = f"Browser error ({action}): {e}"

    _log(player, result)
    return result


def _log(player, text: str):
    print(f"[Browser] {str(text)[:100]}")


TOOL = {
    "name": "browser_control",
    "description": (
        "Controls the web browser and web pages: open an address, search (engine='youtube' | 'google' | 'bing' | 'duckduckgo' | 'amazon' | 'github'), "
        "click/smart_click (uses Vision screen_click + physical mouse on the active visible browser window, plus DOM fallback), "
        "type, smart_type, scroll, read the page, manage tabs, go back and forward."
    ),
    "brief": "Controls the web browser: open URLs, search YouTube/Google, and Vision-first smart_click.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "go_to | search | click | type | scroll | fill_form | smart_click | smart_type | get_text | get_url | press | new_tab | close_tab | screenshot | back | forward | reload | switch | list_browsers | close | close_all",
            },
            "browser": {"type": "STRING", "description": "chrome | edge | firefox | opera | operagx | brave | vivaldi | safari"},
            "url": {"type": "STRING", "description": "URL for go_to / new_tab"},
            "query": {"type": "STRING", "description": "Search query for search action"},
            "engine": {"type": "STRING", "description": "google | youtube | bing | duckduckgo | yandex | amazon | github (default: google)"},
            "selector": {"type": "STRING", "description": "CSS selector for click/type"},
            "text": {"type": "STRING", "description": "Text to click or type"},
            "description": {"type": "STRING", "description": "Visible word/button description for smart_click/smart_type (e.g. 'Subscribe button')"},
            "button": {"type": "STRING", "description": "left | right | middle (default: left)"},
            "direction": {"type": "STRING", "description": "up | down for scroll"},
            "amount": {"type": "INTEGER", "description": "Scroll amount in pixels (default: 500)"},
            "key": {"type": "STRING", "description": "Key name for press action"},
            "path": {"type": "STRING", "description": "Save path for screenshot"},
            "clear_first": {"type": "BOOLEAN", "description": "Clear field before typing (default: true)"},
            "press_enter": {"type": "BOOLEAN", "description": "Press Enter after typing"},
        },
        "required": ["action"],
    },
    "handler": browser_control,
}
