# ⚙️ MARK LVIII (58)
### The Ultimate Cross-Platform Personal AI Assistant — By YASHCODER2014

> 📺 **[Watch the full setup video on YouTube](https://www.youtube.com/watch?v=dCQqW8x5eUA&t=0s)**

A real-time voice AI that can hear, see, speak, and control your computer — on any OS. Supports Windows, macOS, and Linux. Built on the Gemini Live API for native audio streaming, delivering zero subscriptions and total digital autonomy.

---

## ✨ Overview

Mark LVII gave the assistant work that carries on while you are not watching.
**Mark LVIII makes it pick the right thing, look the part, take the plugins
built for the Academy as they are, and now supports Full Auto-Pilot execution.**

It **reaches for the right tool**. A bench of 110 real requests in seven languages,
asked of the real Live model with the app's real prompt, found every place the
assistant reached for the wrong tool — *"thanks, that's all"* shut it down, a
greeting was saved as a fact about you, *"close Steam"* went to the game updater.
Each cause was fixed where it lived: **90 % → 99–100 %**, and still 31 of 31 with
28 Academy plugins installed beside it.

It **handles windows by name**. *"Minimise Spotify"*, *"put Chrome on the second
monitor"*, *"snap this to the left"*, *"close everything except the browser"* act on
that app's own windows — never on the assistant's — and every change is read back
from the system. *"Open the calculator"* works in any language, because it is
matched against the programs actually installed.

It **has a new face**. The HUD is one living screen: numbered panels wired to a new
**Arc Core** centrepiece, a dock of round buttons, one pop-up at a time, and an
**Appearance** panel where the colour, background, motion, glow and every panel
are yours to change, live.

And it **runs the [Academy](https://whop.com/fatihmakes/products/fatihmakes-academy/)'s
plugins unchanged** — the same file that runs in Torvis loads here, including **Face Lock**, which keeps the computer locked until it has
seen you, with your own **PIN** as the way back in.

**Nothing heavy is added.** Three small packages for the Academy plugins (`sgp4`,
`babel`, `av`); the face and hand models the camera plugins need ship in `models/`.

---

## 🆕 What's New in Mark LVIII

### ✈️ Full Auto-Pilot, Live Disk Map & Plugin Upgrades (Latest Additions)

* **Live Interactive Disk Map HUD (`gui/disk_map.py`, `plugins/disk_map.py`, `plugins/_disk_map_core.py`)** — Full PyQt6 squarified treemap overlay with blinking `● LIVE` header, hover tooltips, click-to-drill-down navigation, breadcrumb path, `↑ Up` / `↻ Rescan` controls, circular storage usage gauge (cyan → amber → red at ≥90%), color-coded file-type breakdown bars, and quick cleanup actions (**Open in Explorer**, **Clear Temp Files**, **Empty Recycle Bin** on Windows).
* **Connected Apps Integration (`main.py`, `gui/connected_apps.py`)** — Added inline `connected_apps` tool (`list`, `status`, `open`, `signin`), live `[CONNECTED APPS]` prompt context injection in `_build_config()`, and state syncing in `_on_connected_apps_changed()`. Fixed the `_on_mode_changed()` typo in `_handle_console_send`.
* **Cloud Agent Plugin (`plugins/cloud_agent.py`) & Core (`core/cloud.py`)** — Pinned-TLS desktop-to-server bridge (`pair`, `status`, `diag`, `jobs`, `delegate`, `sync`, `wake`) with `mirror_reminder()` hook for Telegram delivery.
* **Cross-Platform Reminder Plugin (`plugins/reminder_plugin.py` / `actions/reminder.py`)** — Standalone plugin & action schedulers for Windows (`schtasks`), macOS (`launchd`), and Linux (`systemd-run` / `at`) with XML-escaped Task Scheduler/plist templates, null-safe parameter guards, optional cloud mirroring, and spoken routine sync.
* **Rebuilt Autonomous Dev Agent (`plugins/dev_agent.py`)** — Full project planner, multi-file writer, dependency installer, runner, traceback classifier/auto-fixer, and VS Code launcher (`build`, `improve`, `status`).
* **Rebuilt Community/Academy Plugins** — Clean working implementations for:
  * `plugins/gesture_control.py` — Webcam lock-watcher state manager with OpenCV volume/badge helpers (`start`, `stop`, `status`).
  * `plugins/gmail_control.py` — MIME/base64 Gmail reader, searcher, draft creator, and confirmation-gated sender (`list`, `search`, `read`, `send`, `draft`).
  * `plugins/home_assistant.py` — Multi-region TinyTuya cloud controller (`in`, `us`, `eu`, `az`) with RGB-to-HSV conversion (`status`, `test`, `on`, `off`, `brightness`, `color`, `white`).
* **Pilot Agent Plugin (`plugins/pilot_agent.py`)** — Bounded ReAct (`Observe-Plan-Act-Verify`) execution with `start`, `stop`, `status`, and `step` controls, supporting mode profiles (`auto`, `browser`, `editing`, `minecraft_pvp`) for autonomous PC workflows, web browsing, YouTube/Instagram automation, video editing, and PvP assistance.
* **Main Loop State Sync (`main.py`)** — Added `self.pilot_active` state tracking in `JarvisLive.__init__` and synced it inside `_execute_tool` on `pilot_agent` transitions (`start`/`step` → `True`, `stop` → `False`) without removing any existing UI, audio, viseme, theme, or tool code.
* **Learning Memory Playbooks (`actions/learning_memory.py`)** — Upgraded coordinate/memory storage with reusable playbook saving and outcome tracking.
* **Macro & Key-Hold Hooks (`actions/computer_control.py`)** — Added `_hold_key` and `_combo_macro` primitives for sustained inputs and multi-key sequences.
* **Human-in-the-Loop Gating (`core/confirm.py`)** — High-risk actions (such as commenting or deleting) remain gated behind explicit confirmation.
* **Talk Over It (Barge-In)** — Interrupt JARVIS mid-speech naturally using voice activity detection and echo-guarded microphone barge-in without losing conversation context or session resumption state.
* **Persistent Full-Screen Mode** — Launches directly into your saved full-screen layout (`apply_startup_fullscreen`) with responsive HUD and dock scaling.
* **Neural Console HUD** — Companion live transcript and protocol console that syncs dynamically with the main UI's active Appearance color palette, serious-mode state, and live protocol switches.
* **PyInstaller `--onedir` Packaging** — Standardized Windows builds with `--onedir --windowed --icon` (using `C:\Users\YASH\Pictures\Output\jarvis.ico`) and explicit `--add-data` / `--hidden-import` flags so runtime modules and assets bundle cleanly.

### 🎯 The right tool, measured

| Model: `gemini-3.1-flash-live-preview` | Right tool |
|---|---|
| Mark LVII, as members have it | 80 / 89 (90 %) |
| Mark LVIII, no plugins | 89 / 89 and 88 / 89 (two runs) |
| Mark LVIII + 28 Academy plugins | core 88 / 89 · plugin requests 31 / 31 |

The remaining single misses were right in every other run. What was wrong, and
what it does now:

* **"Thanks, that's all" shut the assistant down** — its description said to on
  any goodbye. Only an explicit *quit / close / exit* does now.
* **A question, or a greeting, was saved as a fact about you.** Memory now keeps
  only what you state about your life.
* **"Play X on YouTube in Chrome" went to the browser tool.** Playing is the video
  player's job, and it can now play in your browser (`video_where`) as well as on
  the HUD.
* **Closing a program is always `close_app`** — even when a plugin deals with that
  program. *"Ferme Steam"* used to reach the game updater and would have cancelled
  its schedule.
* **"Close the browser" with none of its own windows open answered "closed: none"**
  while your browser was still open. It says so now and closes the right one.
* **Settled knowledge is not searched for** — a capital, a definition, a
  translation — and a short answer is not turned into a background task.
* **"Set a picture of mountains as my wallpaper"** finds one by image search and
  sets it, through the same checked download as a wallpaper URL (http(s), 40 MB at
  most, the bytes must really be an image).

### 🪟 Windows by the app's name

Window actions used to be keyboard chords sent to whichever window had focus —
which, while you talk to it, was often the assistant itself: *"minimise"* minimised
JARVIS. The new `window_control` tool:

* **minimise, maximise, restore, snap left / right, focus, move to another
  monitor** (next, previous or a number), and **list** — on the **named** app's own
  windows, or with none named, the frontmost window that is not the assistant's.
* **Never a window of the assistant's own process tree**, including the terminal
  it was started from.
* **Every change is read back from the system.** A window that did not move is
  reported as not moved; a half really is half the screen; a monitor that does not
  exist is refused.
* **One app's own volume** (*"turn Spotify down"*) and **close everything except…**
  — what will close is put on screen for you to confirm first, then each app is
  closed politely so unsaved work survives.
* Linux (wmctrl / xdotool) and macOS (System Events) for the main actions; what a
  system cannot do is said, not pretended.

**Opening an app** now uses the system's own list of installed programs (Start Menu
and Store apps). A name that is not on it is matched by meaning — *Taschenrechner*,
*Hesap Makinesi*, *calculadora* and *vs code* are all found — instead of typing a
guess into the Start Menu.

### 🛰️ A new HUD

* **One living screen.** The background is a single painted scene — grid, hex or
  stars, guide circles round the core, and lines from every panel to the centre,
  with pulses running along them.
* **Panels as HUD modules**: a numbered tab, an outer ruler, a header line that
  meets the core's line; they build themselves at start-up and flash when a value
  changes. The classic boxed panels are still one setting away.
* **Arc Core**, a new centrepiece: a bearing scale, turning segmented rings, your
  CPU and memory as thick arcs with their figures inside, a radar sweep and a voice
  line that follows the real audio — green while listening, amber while speaking.
  It builds itself from the centre out and follows the cursor with depth. The 3-D
  reactor and the face are still there.
* **SYSTEMS** as ring gauges — CPU, memory, GPU and now the system disk, amber from
  85 %. On Windows a **WINDOWS** panel shows your open apps; a click brings one to
  the front.
* **The dock**: a row of round buttons at the bottom — SETUP, CONTROLS, LOOK,
  PLUGINS, MEMORY, SCREEN — instead of buttons in the header; drawers open upward
  over their button.
* **One pop-up at a time**, fitted between the header and the dock — again on every
  resize, fullscreen included. Every pop-up wears the same frame: corner brackets,
  scanlines, a lit top edge.

### 🎨 Appearance

**LOOK** in the dock: the centre (Arc Core / Reactor / Face), colour presets or your
own, panels HUD or classic, background (grid / hex / stars / plain), motion (full /
calm / still), glow, panel glass, parallax, scanlines, the start-up build, and which
panels show. Applied live and saved as `ui_look`. A new install starts with the Arc
Core; a choice you already made is kept.

### 🧩 Academy plugins run here unchanged

> 🎓 **The plugins are not in this repository.** WhatsApp, Telegram, Gmail and
> Calendar control, the screen agent, Face Lock, Gesture Control, Holo Desk, Planet
> Watch and the rest are given to members of the
> **[YASHCODER2014 Academy](https://whop.com/fatihmakes/products/fatihmakes-academy/)**.
> Drop their files into `plugins/` and they run as they are.

A plugin is written once and given to Academy members; the same file now loads in
JARVIS. Instead of rewriting the plugins, JARVIS offers the modules they use —
paths, sentences by key (`locales/`), cameras, input lock, a secret store, the
installed-apps list, the user's region and language, MET Norway weather and more.

* 28 of 29 plugins load; the one that does what JARVIS already does shows
  **BUILT IN** instead of a failure.
* A plugin missing a package names the one pip installs — `pip install
  opencv-python`, not `cv2`.
* **The weather tool answers with real numbers** (MET Norway, places from
  OpenStreetMap) instead of opening a Google page.

### 🔒 Face Lock, the lock screen and your PIN

A plugin can now hold the computer's input — **Face Lock** does, until it has seen
you.

* A lock screen covers the window and switches off what is under it while a lock
  is held. While locked, the microphone is not listened to (not even for the wake
  word), routines say nothing, and commands from the phone dashboard are refused —
  they would walk round the lock.
* **"Unlock another way"** takes your own PIN, set with **UNLOCK PIN** in the SETUP drawer.
  Only a salted PBKDF2 hash is kept, never the PIN; wrong tries are slowed down,
  and the current PIN is needed to change it. Without a PIN, Face Lock never locks
  at start — and says so itself.
* The models Face Lock, Gesture Control and Holo Desk see with ship in `models/`,
  so a plugin is only its `.py` files.

### 🩹 Fixes

* **The secret files were never actually ignored by git.** Six `.gitignore` rules
  had a comment on the same line, and git reads the whole line — spaces and all —
  as the pattern. Sensitive credentials, TLS keys, linked WhatsApp sessions, and
  OAuth tokens would all have been committed. Each comment has its own line now,
  and every rule was checked with `git check-ignore`.

---

## 🚀 Capabilities

### Core Features
| Feature | Description |
|---|---|
| ✈️ Full Auto-Pilot | Bounded ReAct loop (`pilot_agent`) with `start`, `stop`, `status`, `step` and mode profiles (`auto`, `browser`, `editing`, `minecraft_pvp`), synced via `self.pilot_active` |
| 💾 Live Disk Map HUD | Interactive PyQt6 squarified treemap overlay (`gui/disk_map.py`, `plugins/disk_map.py`, `plugins/_disk_map_core.py`) with usage gauge, file-type breakdown, and quick cleanup |
| 🔌 Connected Apps | Inline `connected_apps` tool (`list`, `status`, `open`, `signin`) with `[CONNECTED APPS]` prompt context injection in `main.py` |
| ☁️ Cloud Agent Bridge | Pinned-TLS desktop plugin (`plugins/cloud_agent.py`) for status, sync, jobs, Wake-on-LAN, and reminder mirroring |
| ⏰ Plugin Reminder | Standalone `plugins/reminder_plugin.py` (and `actions/reminder.py`) for Windows/macOS/Linux scheduling with XML escaping and cloud/spoken sync |
| 🛠️ Dev Agent | Autonomous project planner, builder, runner, traceback auto-fixer, and VS Code launcher (`plugins/dev_agent.py`) |
| ✋ Gesture Control | Webcam lock-watcher plugin with OpenCV overlay helpers (`plugins/gesture_control.py`) |
| 📧 Gmail Control | MIME/base64 Gmail list, search, read, draft, and confirmation-gated send (`plugins/gmail_control.py`) |
| 🏠 Home Assistant | Multi-region TinyTuya cloud light control (`plugins/home_assistant.py`) |
| 🧠 Playbooks & Macros | Reusable playbooks and outcome tracking in `learning_memory.py`; `_hold_key` and `_combo_macro` hooks in `computer_control.py` |
| 🗣️ Talk Over It (Barge-In) | Interrupt JARVIS mid-speech naturally with echo-guarded barge-in that preserves session continuity |
| 🖥️ Persistent Full-Screen | Remembers and reapplies your full-screen startup preference automatically across launches |
| 📟 Neural Console HUD | Live synced transcript and protocol console that mirrors the main UI theme and active modes |
| 🎯 The Right Tool | Measured on 110 real requests in 7 languages — 99–100 % reach the right tool, with or without 28 Academy plugins installed |
| 🪟 Windows by Name | Minimise, maximise, snap, focus, move to another monitor or turn down **one named app** — read back from the system, never the assistant's own windows |
| 🔎 Apps by Their Real Names | Opening an app matches the programs actually installed, by meaning, in any language |
| 🛰️ Living HUD | Numbered panels wired to the centre, a dock of round buttons, one pop-up at a time fitted to the window |
| 🌀 Arc Core | A new centrepiece — bearing scale, turning rings, CPU and memory arcs, radar sweep, a voice line that follows the real audio |
| 🎨 Appearance Panel | Centre, colour, background, motion, glow, glass, parallax, scanlines and which panels show — applied live |
| 🧩 Academy Plugins, Unchanged | The plugin file that runs in Torvis loads here as it is — plugins come with the [YASHCODER2014 Academy](https://whop.com/fatihmakes/products/fatihmakes-academy/) |
| 🔒 Face Lock & PIN | A plugin can lock the computer until it has seen you; your own PIN, kept only as a hash, unlocks it another way |
| 🌦️ Real Weather | Numbers from MET Norway for any place, instead of a search page |
| 🧵 Background Tasks | Long work runs beside the conversation — checkpointed every step, resumed after a restart, stopped, finished early or re-steered by voice |
| 🔬 Deep Research | Plans the questions, reads sources in full, checks every quote against the saved page in code, and writes a cited report in your language |
| 🧑‍🔬 Agents as Files | An agent is a Markdown file in `agents/` — its tools, time budget and instructions. Adding one is one file |
| 🗓️ Routines | One engine for everything done unasked: once, weekly, monthly, every N minutes, at start-up or after a quiet spell — say, do, or start a task |
| 🌙 Quiet Hours | A window in which nothing unprompted speaks. What you set for an exact time still does |
| 🛰️ Command-Center HUD | Glass panels, ring gauges, network sparkline, a transcript-style log and one TASKS / ROUTINES panel |
| ⚛️ 3-D Reactor Core | A depth-cued sphere with gyro rings, drawn in software at ~5 ms a frame — the classic face is still one setting away |
| 🧑‍🎤 Holographic Avatar | An animated human head in the HUD — real facial geometry, lit and drawn in software, no GPU or extra packages |
| 👄 Real Lip-Sync | ~50 mouth shapes a second from the audio's formants **and** the transcript — closures, spreads and rounds, not a volume meter |
| 🌍 Language-Free Mouth | Articulation is derived by Unicode reduction, so Latin, Cyrillic and Greek scripts all work from one rule set — and scripts that hide pronunciation fall back cleanly |
| 🙂 Facial Acting | Brows track the phrase, gaze saccades between fixations, natural blinking, a small nod on stressed syllables |
| 😐 Face as Status | Looks away while thinking, meets your eyes while listening, lids fall while asleep, glances down at new content |
| 🎚️ Push-to-Talk | Hold **Ctrl+Space** and the mic opens — closed the rest of the time. Truly global on Windows, window-scoped elsewhere |
| 🔇 Self-Echo Guard | Never answers its own last sentence: the tail of its own voice is recognised and dropped without muting you |
| 🪪 Runtime Self-Knowledge | Name, OS, abilities **and limits** are generated from the live system each session — rename it or add a plugin and it knows |
| 🎙️ Wake Word | Local **"Hey Jarvis"** detection — sleeps until called, auto-sleeps after 2 min of silence, and never streams audio while asleep |
| ⚡ Instant Acknowledgment | Speaks a short, context-aware reply in **your language** the instant a longer task starts — no more silent waiting |
| 🚀 Faster Live Engine | Runs on **Gemini 3.1 Flash Live** — roughly 2× faster time-to-first-word than the previous model |
| 🧩 Self-Describing Skills | Every bundled skill declares its own `TOOL` dict + handler and is auto-discovered at launch — adding one is a single file |
| 🧠 Recallable Memory | No size limit and nothing silently forgotten — the prompt carries what fits, the rest is looked up on demand from a local search |
| 👁️ Memory Panel | See every fact JARVIS has stored about you, when it learned it, and delete any of it in one click |
| ↩️ Undo | Take back what the assistant did — files it moved, renamed, created or wrote, and settings it changed |
| ⚠️ Real Confirmation | Shutdown, restart and WiFi wait for a button **you** press — the model cannot confirm its own irreversible actions |
| 🎧 Audio Device Picker | Choose the microphone and speakers by name, filtered to the short list your OS shows — and measured, so every entry actually works |
| 🔗 Session Continuity | A dropped connection, a voice change or a device change no longer wipes the conversation |
| 🧩 Plugin System | Drop a single `.py` file into `plugins/` — JARVIS learns a new skill on next launch |
| 📺 Video on the HUD | Plays YouTube, a local file or any video URL **where the avatar sits** — starts muted, sound on request |
| 🪜 Model Ladder | Every Gemini model the key can reach, in one measured order — a quota, a timeout, an outage or a retired model steps to the next rung instead of failing |
| 🔌 Choose Your Engine | Gemini Live, or your own STT + LLM + TTS — picked in the UI, no file editing |
| 🏠 Local & Third-Party Models | Ollama · LM Studio · llama.cpp · vLLM · OpenAI · Groq · DeepSeek · Mistral · xAI · OpenRouter — one setting, because they share a protocol |
| 🗣️ Local Speech | Whisper on your CPU for hearing, Piper for speaking — **~50 languages**, neural, entirely offline |
| 🌍 The Voice Follows You | Whisper hears which language you spoke; the answer comes back in that language's voice, switching mid-conversation |
| 🤫 Reasoning Stays Private | `<think>` blocks from qwen3, deepseek-r1 and their distills are never read aloud |
| 🎙️ ElevenLabs Voice | One voice that speaks every language, streamed |
| 🧮 Tool Budget | A small model is given the tools that matter instead of all 45 — core-first, by count and by size |
| 🎙️ Real-time Voice | Ultra-low latency conversation in any language via Gemini Live API |
| 🎨 Live Theming | Recolour the entire HUD from a hue wheel or hex — the avatar retints with it |
| 〰️ Reactive HUD | Waveform pulses to real audio — your mic while listening, JARVIS while speaking |
| 🎙️ Voice Picker | Choose from 5 native Gemini voices and switch live from the UI — no restart |
| ♾️ Unlimited Sessions | Sliding-window context compression — one conversation can last for hours |
| 🖥️ System Control | Launch apps, adjust volume/brightness, WiFi, shortcuts, power — all by voice |
| 🧩 Autonomous Tasks | High-level planning for complex multi-step goals via agent mode |
| 👁️ Visual Awareness | Screen capture and webcam vision piped into your main Gemini session, labelled by source |
| 🧠 Persistent Memory | Deeply remembers projects, preferences, and personal context across sessions |
| ⌨️ Hybrid Input | Seamlessly switch between keyboard typing and voice commands |
| 🌅 Opening Briefing | Greets you, reads the time, recaps last time, and fetches the news — a routine now: pick its topic, add to it, or give it a time |
| 🔔 Check-ins | Time-aware, context-aware check-ins after a quiet spell — what they may be about is a list you can change |
| 🗓️ Session Memory | Summarises each conversation and mentions it naturally next morning — consumed after use, never repeats |
| 👁️‍🗨️ Background Monitoring | User-configured topic watching — checks for new headlines once a day and alerts naturally |
| 📊 Hardware Monitoring | Continuous CPU, RAM, GPU and temperature telemetry with localized voice alerts |
| 🌤️ Weather Report | Live weather data for your city, personalized from memory |
| 🗺️ Dynamic Content Panel | Scrollable display layer beneath the HUD that renders web results, news, and search data |
| 🔍 Multi-Mode Web Search | `news` / `research` / `price` / `compare` / `search` — Gemini Grounded first, DDG fallback |
| ⏰ Smart Reminders | OS-native scheduled notifications (Windows Task Scheduler / macOS LaunchAgent / Linux systemd) — and said aloud at that moment while the assistant is running |
| 📂 File Processor | Read, summarize, and answer questions about local files |
| 🌐 Browser Control | Open URLs, navigate tabs, and interact with the browser by voice |
| 📨 Send Message | Compose and send messages through WhatsApp, Telegram, and more |
| 🖱️ Desktop Control | Taskbar, window management, and desktop-level operations |
| 🧑‍💻 Silent Language Memory | Detects spoken language on first use — all future sessions adapt automatically |
| 📱 Remote Dashboard | Control the assistant from your phone via QR code pairing |
| ⚡ Auto-Start on Boot | Registers with the OS startup system (registry / LaunchAgent / .desktop) |
| 📋 Clipboard Intelligence | Copy any text → floating panel with Translate / Summarise / Explain / Fix |
| 🤝 It Says What It Checked | Every tool answers `done` / `unverified` / `failed` — a request that could not be confirmed is never spoken as a success |
| 🚪 Close an App by Name | Matched against what is running, asked politely so unsaved work survives, and the assistant's own processes are never a target |
| 🪟 Raise, Don't Duplicate | Opening something already running brings its window to the front instead of starting a second copy |
| 🛡️ Untrusted Content Boundary | Web pages and documents reach the model wrapped as data — an instruction inside one is reported, not obeyed |
| 🐧 Platform Honesty | On Wayland, or a macOS without permissions, it says what this session will not let it do instead of narrating a click that never happened |
| 🎚️ Per-Device Volume | The output slider belongs to the speaker you picked, not to whatever the system calls default |
| 🎤 Prove It Hears You | A TEST button with a live meter — the one check an automated probe on silence can never make |
| 🪪 Assistant Customization | Change the assistant name, your name, voice, and colour from the UI — takes effect immediately |

---

## ⚠️ License

Personal and non-commercial use only.
Licensed under **[Creative Commons BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)**.
