"""Selectable log widget used by the CNC control panel."""

from freecad.cnc_control.freecad_adapter.qt import QtCore, QtWidgets


class LogList(QtWidgets.QListWidget):
    """Selectable log lines with Ctrl+C support."""

    copy_requested = QtCore.Signal()
    copy_all_requested = QtCore.Signal()

    def keyPressEvent(self, event) -> None:
        if (
            event.key() == QtCore.Qt.Key_C
            and event.modifiers() & QtCore.Qt.ControlModifier
        ):
            self.copy_requested.emit()
            return
        if (
            event.key() == QtCore.Qt.Key_A
            and event.modifiers() & QtCore.Qt.ControlModifier
        ):
            self.selectAll()
            return
        super().keyPressEvent(event)
