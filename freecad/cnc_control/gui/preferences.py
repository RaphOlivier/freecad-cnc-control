"""Persistent CNC Control preferences.

Preferences are stored in FreeCAD parameter group
`User parameter:BaseApp/Preferences/Mod/CNCControl` when FreeCAD is
available. Outside FreeCAD (tests, CI), an in-memory fallback is used.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

_PARAM_PATH = "User parameter:BaseApp/Preferences/Mod/CNCControl"
_FALLBACK: dict[str, object] = {}


@dataclass(frozen=True)
class CncPreferences:
    developer_mode: bool = False
    clean_gcode_default: bool = False
    jog_step_mm: float = 1.0
    jog_feed_mm_min: float = 100.0
    continuous_jog_enabled: bool = False
    continuous_jog_max_mm: float = 50.0
    default_transport: str = "serial"
    default_baud: int = 115200
    show_wpos: bool = True
    first_run_done: bool = False


def _param_group():
    try:
        import FreeCAD as App  # type: ignore[import-not-found]

        return App.ParamGet(_PARAM_PATH)
    except Exception:  # noqa: BLE001
        return None


def _get_bool(group, key: str, default: bool) -> bool:
    if group is None:
        return bool(_FALLBACK.get(key, default))
    try:
        return bool(group.GetBool(key, default))
    except Exception:  # noqa: BLE001
        return default


def _set_bool(group, key: str, value: bool) -> None:
    if group is None:
        _FALLBACK[key] = bool(value)
        return
    group.SetBool(key, bool(value))


def _get_float(group, key: str, default: float) -> float:
    if group is None:
        return float(_FALLBACK.get(key, default))
    try:
        return float(group.GetFloat(key, default))
    except Exception:  # noqa: BLE001
        return default


def _set_float(group, key: str, value: float) -> None:
    if group is None:
        _FALLBACK[key] = float(value)
        return
    group.SetFloat(key, float(value))


def _get_int(group, key: str, default: int) -> int:
    if group is None:
        return int(_FALLBACK.get(key, default))
    try:
        return int(group.GetInt(key, default))
    except Exception:  # noqa: BLE001
        return default


def _set_int(group, key: str, value: int) -> None:
    if group is None:
        _FALLBACK[key] = int(value)
        return
    group.SetInt(key, int(value))


def _get_string(group, key: str, default: str) -> str:
    if group is None:
        return str(_FALLBACK.get(key, default))
    try:
        return str(group.GetString(key, default))
    except Exception:  # noqa: BLE001
        return default


def _set_string(group, key: str, value: str) -> None:
    if group is None:
        _FALLBACK[key] = str(value)
        return
    group.SetString(key, str(value))


def load_preferences() -> CncPreferences:
    group = _param_group()
    dev_env = os.environ.get("CNC_CONTROL_DEV") == "1"
    return CncPreferences(
        developer_mode=dev_env or _get_bool(group, "DeveloperMode", False),
        clean_gcode_default=_get_bool(group, "CleanGcodeDefault", False),
        jog_step_mm=_get_float(group, "JogStepMm", 1.0),
        jog_feed_mm_min=_get_float(group, "JogFeedMmMin", 100.0),
        continuous_jog_enabled=_get_bool(group, "ContinuousJogEnabled", False),
        continuous_jog_max_mm=_get_float(group, "ContinuousJogMaxMm", 50.0),
        default_transport=_get_string(group, "DefaultTransport", "serial"),
        default_baud=_get_int(group, "DefaultBaud", 115200),
        show_wpos=_get_bool(group, "ShowWPos", True),
        first_run_done=_get_bool(group, "FirstRunDone", False),
    )


def save_preferences(prefs: CncPreferences) -> None:
    group = _param_group()
    _set_bool(group, "DeveloperMode", prefs.developer_mode)
    _set_bool(group, "CleanGcodeDefault", prefs.clean_gcode_default)
    _set_float(group, "JogStepMm", prefs.jog_step_mm)
    _set_float(group, "JogFeedMmMin", prefs.jog_feed_mm_min)
    _set_bool(group, "ContinuousJogEnabled", prefs.continuous_jog_enabled)
    _set_float(group, "ContinuousJogMaxMm", prefs.continuous_jog_max_mm)
    _set_string(group, "DefaultTransport", prefs.default_transport)
    _set_int(group, "DefaultBaud", prefs.default_baud)
    _set_bool(group, "ShowWPos", prefs.show_wpos)
    _set_bool(group, "FirstRunDone", prefs.first_run_done)


def set_preference(key: str, value: object) -> None:
    group = _param_group()
    if isinstance(value, bool):
        _set_bool(group, key, value)
    elif isinstance(value, int) and not isinstance(value, bool):
        _set_int(group, key, value)
    elif isinstance(value, float):
        _set_float(group, key, value)
    else:
        _set_string(group, key, str(value))


def reset_fallback_preferences() -> None:
    """Test helper: clear in-memory fallback store."""
    _FALLBACK.clear()
