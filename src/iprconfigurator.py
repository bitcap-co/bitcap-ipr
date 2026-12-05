# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QPushButton, QWidget

from ui.Configurator import Ui_Configurator
from ui.widgets import IPRTitlebar


class IPRConfigurator(QDialog, Ui_Configurator):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, f=Qt.WindowType.FramelessWindowHint)
        self.setupUi(self)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self._title_str: str = "Miner Configuration"
        self.setWindowTitle(self._title_str)

        self.title_bar: IPRTitlebar = IPRTitlebar(
            self, self._title_str, button_hints=["min", "close"]
        )
        _ = self.title_bar.close_button.clicked.connect(self.window().close)
        title_bar_widget = self.titleBarWidget.layout()
        if title_bar_widget:
            title_bar_widget.addWidget(self.title_bar)
        # Enter in a text field must not implicitly apply a miner action.
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
