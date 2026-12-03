"""First-use assistant for CNC Control (audit 3.7)."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets
from freecad.cnc_control.gui.preferences import load_preferences, save_preferences

_CONTEXT = "CncControlFirstRun"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


class FirstRunDialog(QtWidgets.QDialog):
    """Short guided setup shown on first workbench activation."""

    def __init__(self, panel=None, parent=None) -> None:
        super().__init__(parent or panel)
        self._panel = panel
        self.setWindowTitle(_text("CNC Control - First use"))
        self.setModal(True)

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(
            QtWidgets.QLabel(
                _text(
                    "Quick setup: connect, read $$, check homing, and test in check mode."
                ),
                self,
            )
        )

        self.step_connect = QtWidgets.QPushButton(_text("1. Connect"), self)
        self.step_read = QtWidgets.QPushButton(_text("2. Read $$ settings"), self)
        self.step_homing = QtWidgets.QLabel(
            _text("3. Homing: unknown until $$ is read."), self
        )
        self.step_homing.setWordWrap(True)
        self.step_check = QtWidgets.QLabel(
            _text(
                "4. Before moving a real machine, run a job in check mode ($C) first."
            ),
            self,
        )
        self.step_check.setWordWrap(True)

        self.never_show = QtWidgets.QCheckBox(
            _text("Do not show this assistant again"), self
        )
        self.never_show.setChecked(True)

        close = QtWidgets.QPushButton(_text("Close"), self)
        close.clicked.connect(self.accept)

        layout.addWidget(self.step_connect)
        layout.addWidget(self.step_read)
        layout.addWidget(self.step_homing)
        layout.addWidget(self.step_check)
        layout.addWidget(self.never_show)
        layout.addWidget(close)

        self.step_connect.clicked.connect(self._connect)
        self.step_read.clicked.connect(self._read_settings)

    def _connect(self) -> None:
        if self._panel is not None and hasattr(self._panel, "connect"):
            self._panel.connect()

    def _read_settings(self) -> None:
        if self._panel is not None and hasattr(self._panel, "read_settings"):
            self._panel.read_settings()
        self.step_homing.setText(
            _text(
                "3. After reading $$, check $22 (homing). If disabled, travel checks are approximate."
            )
        )

    def accept(self) -> None:
        if self.never_show.isChecked():
            prefs = load_preferences()
            from dataclasses import replace

            save_preferences(replace(prefs, first_run_done=True))
        super().accept()


def maybe_show_first_run(panel, parent=None) -> FirstRunDialog | None:
    prefs = load_preferences()
    if prefs.first_run_done:
        return None
    dialog = FirstRunDialog(panel=panel, parent=parent)
    dialog.show()
    return dialog
