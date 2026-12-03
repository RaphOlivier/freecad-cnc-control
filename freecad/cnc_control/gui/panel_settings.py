"""Console, settings and diagnostics helpers for the CNC control panel."""

from __future__ import annotations

from freecad.cnc_control.freecad_adapter.host import translate
from freecad.cnc_control.freecad_adapter.qt import QtWidgets

_CONTEXT = "CncControl"


def _text(source: str) -> str:
    return translate(_CONTEXT, source)


def export_diagnostics(panel) -> None:
    lines = [panel.log_list.item(i).text() for i in range(panel.log_list.count())]
    text = "\n".join(lines)
    panel._log(_text("Diagnostics: {n} log lines").format(n=len(lines)))
    # Copy to clipboard for convenience.
    try:
        QtWidgets.QApplication.clipboard().setText(text)
    except Exception:  # noqa: BLE001, S110
        pass


def on_developer_mode_toggled(panel, enabled: bool) -> None:
    panel._developer_mode = bool(enabled)
    if panel.fake_grbl_button is not None:
        panel.fake_grbl_button.setVisible(bool(enabled))
    if panel._developer_mode_callback is not None:
        panel._developer_mode_callback(bool(enabled))
    # Persist the choice in FreeCAD preferences when available.
    try:
        import FreeCAD as _FreeCAD  # type: ignore[import-not-found]

        params = _FreeCAD.ParamGet(
            "User parameter:BaseApp/Preferences/Mod/CNCControl"
        )
        params.SetBool("DeveloperMode", bool(enabled))
    except Exception:  # noqa: BLE001, S110
        pass
    if panel.fake_grbl_button is None:
        panel._log(
            _text(
                "Developer mode {state}: restart FreeCAD to apply.".format(
                    state="enabled" if enabled else "disabled"
                )
            )
        )


def send_console_command(panel) -> None:
    text = panel.console_input.text().strip()
    if not text:
        return
    panel._bridge.submit({"cmd": "send", "params": {"line": text}})
    panel.console_input.clear()


def read_settings(panel) -> None:
    panel._bridge.submit({"cmd": "settings"})


def write_selected_setting(panel) -> None:
    row = panel.settings_table.currentRow()
    if row < 0:
        panel._log(_text("No setting selected"))
        return
    code_item = panel.settings_table.item(row, 0)
    value_item = panel.settings_table.item(row, 1)
    if code_item is None or value_item is None:
        return
    code = code_item.text()
    try:
        value = float(value_item.text())
    except ValueError:
        panel._log(_text("Invalid value"))
        return
    panel._bridge.submit(
        {"cmd": "write_setting", "params": {"code": code, "value": value}}
    )
