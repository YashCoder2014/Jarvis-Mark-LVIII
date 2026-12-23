import json
import os
import time
from pathlib import Path
from typing import Optional, Tuple, Dict, Any, List


def _default_memory_path() -> str:
    base_dir = Path(__file__).resolve().parent.parent
    return str(base_dir / "config" / "jarvis_memory.json")


MEMORY_FILE = _default_memory_path()


class CoordinateMemory:
    """
    Layer 3: Coordinate Memory & Layer 4: Adaptive Delta-Update Engine.
    Saves verified UI/game element coordinates in config/jarvis_memory.json
    and adjusts them when windows move or resize.
    """

    def __init__(self, memory_path: str = MEMORY_FILE):
        self.memory_path = memory_path
        self.cache: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        if os.path.exists(self.memory_path):
            try:
                with open(self.memory_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return {}
        return {}

    def _save(self) -> None:
        parent = os.path.dirname(os.path.abspath(self.memory_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(self.memory_path, "w", encoding="utf-8") as f:
            json.dump(self.cache, f, indent=4)

    @staticmethod
    def _make_key(app_name: str, action_label: str) -> str:
        return f"{app_name.strip().lower()}::{action_label.strip().lower()}"

    def remember(
        self,
        app_name: str,
        action_label: str,
        x: int,
        y: int,
        window_rect: Optional[Tuple[int, int, int, int]] = None,
    ) -> None:
        key = self._make_key(app_name, action_label)
        rel_x, rel_y = None, None

        if window_rect and window_rect[2] > 0 and window_rect[3] > 0:
            left, top, width, height = window_rect
            rel_x = (x - left) / width
            rel_y = (y - top) / height

        existing = self.cache.get(key, {})
        hits = existing.get("hits", 0) + 1

        self.cache[key] = {
            "app": app_name,
            "action": action_label,
            "x": int(x),
            "y": int(y),
            "rel_x": rel_x,
            "rel_y": rel_y,
            "window_rect": list(window_rect) if window_rect else None,
            "hits": hits,
            "successes": int(existing.get("successes", 0)),
            "failures": int(existing.get("failures", 0)),
            "last_used": time.time(),
        }
        self._save()

    def recall(
        self,
        app_name: str,
        action_label: str,
        current_window_rect: Optional[Tuple[int, int, int, int]] = None,
    ) -> Optional[Tuple[int, int]]:
        key = self._make_key(app_name, action_label)
        entry = self.cache.get(key)
        if not entry:
            return None

        failures = int(entry.get("failures", 0))
        successes = int(entry.get("successes", 0))
        if failures >= 3 and failures > successes * 2:
            return None

        if (
            current_window_rect
            and entry.get("rel_x") is not None
            and entry.get("rel_y") is not None
        ):
            left, top, width, height = current_window_rect
            adj_x = int(left + (entry["rel_x"] * width))
            adj_y = int(top + (entry["rel_y"] * height))
            return (adj_x, adj_y)

        return (int(entry["x"]), int(entry["y"]))

    def apply_delta_shift(
        self, app_name: str, action_label: str, dx: int, dy: int
    ) -> None:
        key = self._make_key(app_name, action_label)
        if key in self.cache:
            self.cache[key]["x"] = int(self.cache[key]["x"]) + int(dx)
            self.cache[key]["y"] = int(self.cache[key]["y"]) + int(dy)
            self.cache[key]["last_used"] = time.time()
            self._save()

    def record_outcome(self, app_name: str, action_label: str, ok: bool) -> None:
        key = self._make_key(app_name, action_label)
        entry = self.cache.get(key)
        if not entry:
            return
        if ok:
            entry["successes"] = int(entry.get("successes", 0)) + 1
        else:
            entry["failures"] = int(entry.get("failures", 0)) + 1
        entry["last_used"] = time.time()
        self._save()

    def save_playbook(self, name: str, steps: List[Dict[str, Any]]) -> None:
        playbooks = self.cache.setdefault("_playbooks", {})
        playbooks[name.strip().lower()] = {
            "steps": steps,
            "updated_at": time.time(),
        }
        self._save()

    def get_playbook(self, name: str) -> Optional[List[Dict[str, Any]]]:
        playbooks = self.cache.get("_playbooks") or {}
        item = playbooks.get(name.strip().lower())
        if isinstance(item, dict):
            return list(item.get("steps") or [])
        return None
