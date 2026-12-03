"""Controller linking the WorkerBridge to panel widgets.

This module centralizes bridge command submission. It keeps Qt-free logic
out of core and gives panel/actions a single place for bridge calls.
"""

from __future__ import annotations

from typing import Any


class PanelController:
    """Thin bridge adapter used by the panel."""

    def __init__(self, bridge) -> None:
        self._bridge = bridge

    @property
    def bridge(self):
        return self._bridge

    def submit(self, command: dict[str, Any]) -> None:
        self._bridge.submit(command)

    def realtime(self, command: str) -> None:
        self._bridge.realtime(command)

    def start(self) -> None:
        self._bridge.start()

    def cancel(self) -> None:
        self._bridge.cancel()

    def stop(self) -> None:
        self._bridge.stop()
