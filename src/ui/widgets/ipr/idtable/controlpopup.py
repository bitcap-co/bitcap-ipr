# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

"""Toolbar popup for actions on the current set of target miners."""

from typing import override

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication, QHideEvent, QIcon, QKeyEvent
from PySide6.QtWidgets import QFrame, QPushButton, QVBoxLayout, QWidget

# (key, label, icon resource path | None) — the order here is the display order
ACTIONS: list[tuple[str, str, str | None]] = [
    ("locate", "Locate Miner", ":theme/icons/rc/flash.png"),
    ("start", "Start Miner", ":theme/icons/rc/start.png"),
    ("stop", "Stop Miner", ":theme/icons/rc/pause.png"),
    ("restart", "Restart Miner", ":theme/icons/rc/restart.png"),
    ("reboot", "Reboot Miner", ":theme/icons/rc/reboot.png"),
    ("get_miner_log", "Get Miner Log", ":theme/icons/rc/file.png"),
    ("download_logs", "Download Logs...", ":theme/icons/rc/archive.png"),
    ("reset_firmware", "Factory Reset", ":theme/icons/rc/reset.png"),
    ("rollback_firmware", "Rollback Firmware", ":theme/icons/rc/rollback.png"),
]

DOWNLOAD_LOGS_HINT = "Check exactly one miner to download logs."

_ICON_SIZE = QSize(15, 15)


class MinerControlPopup(QFrame):
    action_selected: Signal = Signal(str)  # the chosen action key (see ACTIONS)

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        enabled_actions: set[str],
    ) -> None:
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("minerControlPopup")
        self.setFrameShape(QFrame.Shape.StyledPanel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)

        self._buttons: dict[str, QPushButton] = {}
        for key, label, icon_path in ACTIONS:
            # flat QPushButtons fill the popup width and left-align like a menu
            button = QPushButton(label, self)
            self._buttons[key] = button
            if key == "download_logs":
                button.setToolTip(DOWNLOAD_LOGS_HINT)
            button.setFlat(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            if icon_path:
                button.setIcon(QIcon(icon_path))
                button.setIconSize(_ICON_SIZE)
            button.clicked.connect(lambda _checked=False, k=key: self._on_action(k))
            layout.addWidget(button)

        self.set_enabled_actions(enabled_actions)

    def set_enabled_actions(self, enabled: set[str]) -> None:
        for key, button in self._buttons.items():
            button.setEnabled(key in enabled)

    def _on_action(self, key: str) -> None:
        # A slot may open a modal dialog and process the popup's deferred deletion.
        _ = self.close()
        self.action_selected.emit(key)

    def show_at(self, global_pos: QPoint) -> None:
        self.adjustSize()
        self.move(self._clamp_to_bounds(global_pos))
        self.show()

    def _clamp_to_bounds(self, global_pos: QPoint) -> QPoint:
        """Keep the popup inside the parent window (and the screen).

        The toolbar button anchors the popup at its bottom-left.
        """
        size = self.sizeHint()
        x, y = global_pos.x(), global_pos.y()

        rect: QRect | None = None
        parent = self.parentWidget()
        if parent is not None:
            win = parent.window()
            rect = QRect(win.mapToGlobal(QPoint(0, 0)), win.size())
        screen = QGuiApplication.screenAt(global_pos)
        if screen is not None:
            avail = screen.availableGeometry()
            rect = avail if rect is None else rect.intersected(avail)
        if rect is None:
            return global_pos

        if x + size.width() > rect.right():
            x = rect.right() - size.width()
        if y + size.height() > rect.bottom():
            y = rect.bottom() - size.height()
        x = max(x, rect.left())
        y = max(y, rect.top())
        return QPoint(x, y)

    @override
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            _ = self.close()
            return
        super().keyPressEvent(event)

    @override
    def hideEvent(self, event: QHideEvent) -> None:
        # single-use popup: any dismissal (selection/Esc/outside-click) disposes
        # of it, matching ColumnFilterPopup's lifecycle
        super().hideEvent(event)
        self.deleteLater()
