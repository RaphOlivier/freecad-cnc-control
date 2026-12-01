"""Fixed header widget for the CNC Control panel (audit 2, section 3.3).

The header stays visible above the tabs and shows the link state, machine
state, position and the safety buttons (Hold / Resume / Stop) at all times.
"""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


class HeaderWidget(QtWidgets.QWidget):
    """Compact, always-visible summary of the machine state."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("cnc_header")

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.link_label = QtWidgets.QLabel(_text("Disconnected"), self)
        layout.addWidget(self.link_label)

        state_row = QtWidgets.QHBoxLayout()
        self.state_label = QtWidgets.QLabel(_text("Idle"), self)
        state_row.addWidget(self.state_label)
        state_row.addStretch(1)
        self.hold_button = QtWidgets.QPushButton(_text("Hold"), self)
        self.resume_button = QtWidgets.QPushButton(_text("Resume"), self)
        self.stop_button = QtWidgets.QPushButton(_text("Stop"), self)
        state_row.addWidget(self.hold_button)
        state_row.addWidget(self.resume_button)
        state_row.addWidget(self.stop_button)
        layout.addLayout(state_row)

        self.position_label = QtWidgets.QLabel(
            _text("X 0.000  Y 0.000  Z 0.000"), self
        )
        layout.addWidget(self.position_label)

        self.alert_banner = QtWidgets.QLabel("", self)
        self.alert_banner.setObjectName("cnc_alert_banner")
        self.alert_banner.setVisible(False)
        self.alert_banner.setWordWrap(True)
        self.alert_banner.setStyleSheet(
            "QLabel#cnc_alert_banner { background: #7a1f1f; color: white; "
            "padding: 4px; border-radius: 2px; font-weight: bold; }"
        )
        layout.addWidget(self.alert_banner)

    def set_link(self, text: str) -> None:
        self.link_label.setText(text)

    def set_state(self, text: str) -> None:
        self.state_label.setText(text)

    def set_position(self, x: float, y: float, z: float) -> None:
        self.position_label.setText(
            f"X {x:.3f}  Y {y:.3f}  Z {z:.3f}"
        )

    def show_alert(self, text: str) -> None:
        self.alert_banner.setText(text)
        self.alert_banner.setVisible(bool(text))

    def clear_alert(self) -> None:
        self.alert_banner.setVisible(False)
        self.alert_banner.setText("")