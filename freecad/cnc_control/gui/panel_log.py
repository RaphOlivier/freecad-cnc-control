"""Log helpers for the CNC control panel."""

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def log(panel, text: str, kind: str = "info") -> None:
    panel._log_entries.append((kind, text))
    if log_entry_visible(panel, kind):
        panel.log_list.addItem(text)
        panel.log_list.scrollToBottom()


def log_entry_visible(panel, kind: str) -> bool:
    filt = "all"
    if hasattr(panel, "log_filter") and panel.log_filter is not None:
        filt = panel.log_filter.currentData() or "all"
    if filt == "all":
        return True
    if filt == "errors":
        return kind == "error"
    if filt == "traffic":
        return kind in {"sent", "recv"}
    return True


def apply_log_filter(panel) -> None:
    if not hasattr(panel, "log_list") or panel.log_list is None:
        return
    panel.log_list.clear()
    for kind, message in panel._log_entries:
        if log_entry_visible(panel, kind):
            panel.log_list.addItem(message)
    panel.log_list.scrollToBottom()


def log_lines(panel, selected_only: bool = False) -> str:
    if selected_only:
        rows = sorted({index.row() for index in panel.log_list.selectedIndexes()})
    else:
        rows = range(panel.log_list.count())
    return "\n".join(panel.log_list.item(row).text() for row in rows)


def copy_selected_log(panel) -> None:
    text = log_lines(panel, selected_only=True)
    if text:
        QtWidgets.QApplication.clipboard().setText(text)


def copy_all_log(panel) -> None:
    text = log_lines(panel)
    if text:
        QtWidgets.QApplication.clipboard().setText(text)


def show_log_menu(panel, position) -> None:
    menu = QtWidgets.QMenu(panel.log_list)
    selected = menu.addAction(_text("Copy selected lines"))
    everything = menu.addAction(_text("Copy all"))
    chosen = menu.exec_(panel.log_list.mapToGlobal(position))
    if chosen == selected:
        copy_selected_log(panel)
    elif chosen == everything:
        copy_all_log(panel)
