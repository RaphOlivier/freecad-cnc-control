"""Fixed header widget: always visible status + safety controls."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets

_CONTEXT = "CncControl"
_STATE_COLORS = {
    "Idle": "#2e7d32",
    "Run": "#1565c0",
    "Hold": "#ef6c00",
    "Alarm": "#c62828",
    "Disconnected": "#616161",
    "Jog": "#1565c0",
    "Check": "#6a1b9a",
}


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


class HeaderWidget(QtWidgets.QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("cnc_header")
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)

        top = QtWidgets.QHBoxLayout()
        top.setSpacing(6)
        self.link_label = QtWidgets.QLabel(_text("Disconnected"), self)
        self.link_label.setObjectName("header_link_label")
        top.addWidget(self.link_label, 1)
        self.pos_mode_button = QtWidgets.QPushButton("WPos", self)
        self.pos_mode_button.setCheckable(True)
        self.pos_mode_button.setChecked(True)
        self.pos_mode_button.setFixedWidth(52)
        self.pos_mode_button.setToolTip(_text("Toggle work/machine position"))
        top.addWidget(self.pos_mode_button)
        layout.addLayout(top)

        state_row = QtWidgets.QHBoxLayout()
        state_row.setSpacing(4)
        self.state_label = QtWidgets.QLabel(_text("Idle"), self)
        self.state_label.setObjectName("header_state_label")
        font = self.state_label.font()
        font.setBold(True)
        font.setPointSize(max(font.pointSize() + 3, 13))
        self.state_label.setFont(font)
        state_row.addWidget(self.state_label, 1)

        def mk(name: str, label: str, tip: str) -> QtWidgets.QPushButton:
            b = QtWidgets.QPushButton(label, self)
            b.setObjectName(name)
            b.setToolTip(tip)
            b.setMaximumHeight(28)
            b.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
            return b

        self.play_button = mk("header_play_button", _text("Play (~)"), _text("Start/resume program or motion (~ cycle start)"))
        self.pause_button = mk("header_pause_button", _text("Pause (! + spindle stop)"), _text("Feed hold + spindle stop"))
        self.hold_button = mk("header_hold_button", _text("Hold (!)"), _text("Feed hold only (!)"))
        self.spindle_stop_button = mk("header_spindle_stop_button", _text("Spindle stop (0x9E)"), _text("Stop spindle rotation only"))
        self.stop_button = mk("header_stop_button", _text("Stop (0x18)"), _text("Stop motion + spindle + program and reset progress"))
        for b in (self.play_button, self.pause_button, self.hold_button, self.spindle_stop_button, self.stop_button):
            state_row.addWidget(b)
        layout.addLayout(state_row)

        self.position_label = QtWidgets.QLabel("X 0.000  Y 0.000  Z 0.000", self)
        self.position_label.setObjectName("header_position_label")
        layout.addWidget(self.position_label)
        self.feed_spindle_label = QtWidgets.QLabel("F -  S -  Ov -/-/-", self)
        self.feed_spindle_label.setObjectName("header_feed_spindle_label")
        layout.addWidget(self.feed_spindle_label)

        self.alert_banner = QtWidgets.QLabel("", self)
        self.alert_banner.setObjectName("cnc_alert_banner")
        self.alert_banner.setVisible(False)
        self.alert_banner.setWordWrap(True)
        self.alert_banner.setStyleSheet(
            "QLabel#cnc_alert_banner { background: #7a1f1f; color: white; "
            "padding: 3px; border-radius: 2px; font-weight: bold; }"
        )
        layout.addWidget(self.alert_banner)
        self._raw_state = "Idle"

    def set_link(self, text: str) -> None:
        self.link_label.setText(text)

    def set_state(self, text: str) -> None:
        self._raw_state = str(text or "")
        self.state_label.setText(self._raw_state or _text("Idle"))
        color = _STATE_COLORS.get(self._raw_state, "#424242")
        self.state_label.setStyleSheet(f"color: {color}; font-weight: bold;")

    def set_position(self, x: float, y: float, z: float) -> None:
        self.position_label.setText(f"X {x:.3f}  Y {y:.3f}  Z {z:.3f}")

    def set_feed_spindle(self, text: str) -> None:
        self.feed_spindle_label.setText(text)

    def show_alert(self, text: str) -> None:
        self.alert_banner.setText(text)
        self.alert_banner.setVisible(bool(text))

    def clear_alert(self) -> None:
        self.alert_banner.setVisible(False)
        self.alert_banner.setText("")
