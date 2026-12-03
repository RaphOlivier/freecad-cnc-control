"""Tests for preferences and first-run assistant."""

from freecad.cnc_control.gui.first_run import FirstRunDialog, maybe_show_first_run
from freecad.cnc_control.gui.preferences import (
    CncPreferences,
    load_preferences,
    reset_fallback_preferences,
    save_preferences,
)
from tests.gui.test_panel import make_panel


def test_preferences_round_trip_fallback():
    reset_fallback_preferences()
    prefs = CncPreferences(
        developer_mode=True,
        clean_gcode_default=True,
        jog_step_mm=2.5,
        jog_feed_mm_min=500.0,
        continuous_jog_enabled=True,
        continuous_jog_max_mm=80.0,
        default_transport="serial",
        default_baud=250000,
        show_wpos=False,
        first_run_done=True,
    )
    save_preferences(prefs)
    loaded = load_preferences()
    assert loaded.clean_gcode_default is True
    assert loaded.jog_step_mm == 2.5
    assert loaded.jog_feed_mm_min == 500.0
    assert loaded.continuous_jog_enabled is True
    assert loaded.continuous_jog_max_mm == 80.0
    assert loaded.default_transport == "serial"
    assert loaded.default_baud == 250000
    assert loaded.show_wpos is False
    assert loaded.first_run_done is True
    reset_fallback_preferences()


def test_panel_applies_preferences_defaults(qapp):
    reset_fallback_preferences()
    save_preferences(
        CncPreferences(
            clean_gcode_default=True,
            jog_step_mm=3.0,
            jog_feed_mm_min=321.0,
            default_transport="serial",
            default_baud=57600,
        )
    )
    panel, _bridge = make_panel(qapp)
    assert panel.clean_gcode_checkbox.isChecked() is True
    assert panel.step_spin.value() == 3.0
    assert panel.feed_spin.value() == 321.0
    assert panel.baud_spin.value() == 57600
    assert panel.transport_combo.currentData() == "serial"
    reset_fallback_preferences()


def test_first_run_dialog_sets_flag(qapp):
    reset_fallback_preferences()
    save_preferences(CncPreferences(first_run_done=False))
    panel, _bridge = make_panel(qapp)
    dialog = maybe_show_first_run(panel)
    assert isinstance(dialog, FirstRunDialog)
    dialog.never_show.setChecked(True)
    dialog.accept()
    assert load_preferences().first_run_done is True
    assert maybe_show_first_run(panel) is None
    reset_fallback_preferences()
