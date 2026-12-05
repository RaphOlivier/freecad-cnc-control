"""The committed .qm file must match the .ts and reach the interface."""

import importlib.util
from pathlib import Path

import pytest

from freecad.cnc_control.freecad_adapter.qt import QtCore
from tests.gui.test_panel import make_panel

ROOT = Path(__file__).resolve().parents[2]
TRANSLATIONS = ROOT / "freecad" / "cnc_control" / "resources" / "translations"


def _read_ts():
    spec = importlib.util.spec_from_file_location(
        "update_translations", ROOT / "tools" / "update_translations.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.read_ts(TRANSLATIONS / "CNCControl_fr.ts")


@pytest.fixture
def french(qapp):
    translator = QtCore.QTranslator()
    assert translator.load(str(TRANSLATIONS / "CNCControl_fr.qm"))
    QtCore.QCoreApplication.installTranslator(translator)
    yield translator
    QtCore.QCoreApplication.removeTranslator(translator)


def test_qm_is_in_step_with_the_ts(french):
    for (context, source), translation in _read_ts().items():
        assert french.translate(context, source) == translation, (context, source)


def test_panel_texts_are_shown_in_french(qapp, french):
    panel, _bridge = make_panel(qapp)
    assert panel.copy_all_log_button.text() == "Tout copier"


def test_grbl_alarm_and_error_banners_are_in_french(qapp, french):
    panel, _bridge = make_panel(qapp)
    panel.on_event({"event": "status", "state": "Alarm:1"})
    banner = panel.header.alert_banner.text()
    assert banner.startswith("Alarme 1 :") and "butée" in banner
    panel.on_event({"event": "error", "code": "grbl_error:20"})
    banner = panel.header.alert_banner.text()
    assert banner.startswith("Erreur 20 :") and "non prise en charge" in banner
