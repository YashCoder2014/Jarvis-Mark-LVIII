"""
Additive Pilot Mode helpers for actions/computer_control.py.
Copy these functions into actions/computer_control.py without removing existing code.
"""

def _hold_key(key: str, duration: float = 0.25) -> str:
    _require_pyautogui()
    k = (key or "").strip().lower()
    if not k:
        return outcome.failed("computer_control", "no key was given to hold", wanted="hold_key")
    hold_s = max(0.02, min(5.0, float(duration or 0.25)))
    pyautogui.keyDown(k)
    try:
        time.sleep(hold_s)
    finally:
        pyautogui.keyUp(k)
    return outcome.done("computer_control", wanted="hold_key", key=k, duration=hold_s, verified=True)


def _combo_macro(keys: list[str], delay: float = 0.04) -> str:
    _require_pyautogui()
    cleaned = [str(k).strip().lower() for k in (keys or []) if str(k).strip()]
    if not cleaned:
        return outcome.failed("computer_control", "no keys provided for combo_macro", wanted="combo_macro")
    gap = max(0.0, min(1.0, float(delay or 0.04)))
    for k in cleaned:
        pyautogui.keyDown(k)
        time.sleep(gap)
    for k in reversed(cleaned):
        pyautogui.keyUp(k)
        time.sleep(gap)
    return outcome.done("computer_control", wanted="combo_macro", keys=",".join(cleaned), verified=True)


# Add inside computer_control(...) before the final `return outcome.failed(...)`:
#
#        if action == "hold_key":
#            return _hold_key(
#                params.get("key", ""),
#                duration=float(params.get("seconds", params.get("duration", 0.25))),
#            )
#
#        if action == "combo_macro":
#            raw_keys = params.get("keys", [])
#            keys = (
#                [k.strip() for k in raw_keys.split(",")]
#                if isinstance(raw_keys, str)
#                else list(raw_keys or [])
#            )
#            return _combo_macro(keys, delay=float(params.get("interval", 0.04)))
