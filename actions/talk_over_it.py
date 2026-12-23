"""Talk Over It (Barge-In) Controller with built-in JSON persistence.

No separate settings_store.py is needed — this module saves and loads its
ON/OFF state directly in `config/talk_over_it.json`.
"""

import collections
import json
import os
from pathlib import Path
from threading import Lock
from typing import Callable, Optional

import numpy as np

# Project root -> config/talk_over_it.json
BASE_DIR = Path(__file__).resolve().parent.parent
STATE_FILE = BASE_DIR / "config" / "talk_over_it.json"
_state_lock = Lock()


def _load_persisted_state() -> bool:
    """Read saved enabled state from config/talk_over_it.json."""
    with _state_lock:
        if not STATE_FILE.exists():
            return False
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return bool(data.get("enabled", False))
        except (json.JSONDecodeError, OSError):
            pass
    return False


def _save_persisted_state(enabled: bool) -> None:
    """Atomically write enabled state to config/talk_over_it.json."""
    with _state_lock:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = STATE_FILE.with_suffix(STATE_FILE.suffix + ".tmp")
        payload = {"enabled": bool(enabled)}
        tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(str(tmp_path), str(STATE_FILE))


class TalkOverItController:
    """Detects sustained user speech while JARVIS is speaking and triggers an interrupt.

    Automatically restores the last ON/OFF state from `config/talk_over_it.json`
    on startup and saves every toggle immediately.
    """

    def __init__(
        self,
        on_interrupt: Callable[[Optional[list[bytes]]], None],
        on_log: Optional[Callable[[str], None]] = None,
        echo_guard=None,
        min_rms: float = 420.0,
        min_ratio: float = 2.0,
        trigger_blocks: int = 3,
        preroll_blocks: int = 6,
    ):
        self._on_interrupt = on_interrupt
        self._on_log = on_log
        self._echo_guard = echo_guard
        self._min_rms = float(min_rms)
        self._min_ratio = float(min_ratio)
        self._trigger_blocks = max(1, int(trigger_blocks))
        self._consecutive_hits = 0
        self._preroll = collections.deque(maxlen=max(1, int(preroll_blocks)))

        # Load persisted state directly on initialization
        self._enabled: bool = _load_persisted_state()

    def is_enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> bool:
        self._enabled = bool(enabled)
        self._consecutive_hits = 0
        self._preroll.clear()
        _save_persisted_state(self._enabled)
        return self._enabled

    def reset(self) -> None:
        self._consecutive_hits = 0
        self._preroll.clear()

    def process_mic_block(
        self,
        indata,
        sample_rate: int,
        jarvis_speaking: bool,
        out_level: float = 0.0,
        muted: bool = False,
        phone_active: bool = False,
    ) -> bool:
        """Analyze one microphone PCM block while JARVIS is speaking.

        Returns True when an interrupt was triggered.
        """
        if not self._enabled or not jarvis_speaking or muted or phone_active:
            self._consecutive_hits = 0
            return False

        try:
            x = np.asarray(indata, dtype=np.float32)
            if x.size == 0:
                return False
            rms = float(np.sqrt(np.mean(x * x)))
            raw_bytes = np.asarray(indata, dtype=np.int16).tobytes()
        except Exception:
            return False

        # Keep a short pre-roll buffer so the interrupting word is not clipped
        self._preroll.append(raw_bytes)

        # Estimate echo floor from current output level
        norm_level = min(1.0, max(0.0, (rms - 60.0) / (2600.0 - 60.0)))
        is_louder_than_echo = rms >= self._min_rms and norm_level >= max(0.08, out_level * self._min_ratio)

        # Use EchoGuard if available to reject speaker bleed
        if is_louder_than_echo and self._echo_guard is not None:
            try:
                is_louder_than_echo = bool(
                    self._echo_guard.is_user_speech(indata, sample_rate, norm_level)
                )
            except Exception:
                pass

        if is_louder_than_echo:
            self._consecutive_hits += 1
            if self._consecutive_hits >= self._trigger_blocks:
                chunks = list(self._preroll)
                self.reset()
                if callable(self._on_log):
                    try:
                        self._on_log("SYS: Talk Over It detected speech — interrupting...")
                    except Exception:
                        pass
                if callable(self._on_interrupt):
                    self._on_interrupt(chunks)
                return True
        else:
            self._consecutive_hits = 0

        return False
