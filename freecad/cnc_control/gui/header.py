"""Fixed header widget for the CNC Control panel (audit 2, section 3.3).

The header stays visible above the tabs and shows link state, machine
state, position, feed/spindle/overrides and safety buttons.
"""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtCore, QtWidgets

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
    """Compact, always-visible summary of the machine state."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("cnc_header")

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)

        self.link_label = QtWidgets.QLabel(_text("Disconnected"), self)
        self.link_label.setObjectName("header_link_label")
        layout.addWidget(self.link_label)

        state_row = QtWidgets.QHBoxLayout()
        self.state_label = QtWidgets.QLabel(_text("Idle"), self)
        self.state_label.setObjectName("header_state_label")
        font = self.state_label.font()
        font.setBold(True)
        font.setPointSize(max(font.pointSize() + 4, 14))
        self.state_label.setFont(font)
        self.state_label.setAlignment(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft)
        state_row.addWidget(self.state_label, 1)
        self.hold_button = QtWidgets.QPushButton(_text("Hold"), self)
        self.hold_button.setObjectName("header_hold_button")
        self.resume_button = QtWidgets.QPushButton(_text("Resume"), self)
        self.resume_button.setObjectName("header_resume_button")
        self.stop_button = QtWidgets.QPushButton(_text("Stop"), self)
        self.stop_button.setObjectName("header_stop_button")
        for btn in (self.hold_button, self.resume_button, self.stop_button):
            btn.setMinimumHeight(32)
            state_row.addWidget(btn)
        layout.addLayout(state_row)

        pos_row = QtWidgets.QHBoxLayout()
        self.position_label = QtWidgets.QLabel(
            _text("X 0.000  Y 0.000  Z 0.000"), self
        )
        self.position_label.setObjectName("header_position_label")
        pos_row.addWidget(self.position_label, 1)
        self.pos_mode_button = QtWidgets.QPushButton("WPos", self)
        self.pos_mode_button.setObjectName("header_pos_mode_button")
        self.pos_mode_button.setCheckable(True)
        self.pos_mode_button.setChecked(True)
        self.pos_mode_button.setToolTip(_text("Toggle work/machine position"))
        pos_row.addWidget(self.pos_mode_button)
        layout.addLayout(pos_row)

        self.feed_spindle_label = QtWidgets.QLabel(
            _text("F -  S -  Ov -/-"), self
        )
        self.feed_spindle_label.setObjectName("header_feed_spindle_label")
        layout.addWidget(self.feed_spindle_label)

        self.alert_banner = QtWidgets.QLabel("", self)
        self.alert_banner.setObjectName("cnc_alert_banner")
        self.alert_banner.setVisible(False)
        self.alert_banner.setWordWrap(True)
        self.alert_banner.setStyleSheet(
            "QLabel#cnc_alert_banner { background: #7a1f1f; color: white; "
            "padding: 4px; border-radius: 2px; font-weight: bold; }"
        )
        layout.addWidget(self.alert_banner)

        self._raw_state = "Idle"

    def set_link(self, text: str) -> None:
        self.link_label.setText(text)

    def set_state(self, text: str) -> None:
        self._raw_state = str(text or "")
        self.state_label.setText(self._raw_state or _text("Idle"))
        color = _STATE_COLORS.get(self._raw_state, "#424242")
        self.state_label.setStyleSheet(f"color: {color};")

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
