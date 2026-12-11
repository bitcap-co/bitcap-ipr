# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit

from ... import Ui_IPRConfirmation
from .titlebar import IPRTitlebar


class IPRConfirmation(QDialog, Ui_IPRConfirmation):
    def __init__(self, stay_on_top: bool = False):
        super().__init__(f=Qt.WindowType.FramelessWindowHint)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, stay_on_top)
        self.setupUi(self)

        self.title_bar: IPRTitlebar = IPRTitlebar(
            self, "IP Confirmation", ["min", "close"]
        )
        _ = self.title_bar.minimize_button.clicked.connect(self.window().showMinimized)
        _ = self.title_bar.close_button.clicked.connect(self.window().hide)
        title_bar_widget = self.titleBarWidget.layout()
        if title_bar_widget:
            title_bar_widget.addWidget(self.title_bar)
        _ = self.acceptButton.clicked.connect(self.window().hide)

        self.labelRecvAtLogo.setPixmap(QPixmap(":theme/icons/rc/time.png"))
        self.labelIPLogo.setPixmap(QPixmap(":theme/icons/rc/wifi.png"))
        self.labelMACLogo.setPixmap(QPixmap(":theme/icons/rc/stack.png"))
        self.labelASICLogo.setPixmap(QPixmap(":theme/icons/rc/miner.png"))
        _ = self._create_copy_action(self.lineIPField)
        _ = self._create_copy_action(self.lineMACField)
        _ = self._create_copy_action(self.lineASICField)

        self.actionOpenDashboard: QAction = self._create_open_action(self.lineIPField)

    def _create_copy_action(self, lineEdit: QLineEdit) -> QAction:
        copy_action = lineEdit.addAction(
            QIcon(":theme/icons/rc/copy.png"),
            QLineEdit.ActionPosition.TrailingPosition,
        )
        copy_action.setToolTip("Copy content")
        _ = copy_action.triggered.connect(lambda: self._copy_text(lineEdit))
        return copy_action

    def _copy_text(self, lineEdit: QLineEdit):
        lineEdit.selectAll()
        text = lineEdit.text()
        if lineEdit.objectName() == "lineIPField":
            text = f"http://{lineEdit.text()}"
        cb = QApplication.clipboard()
        cb.clear(mode=cb.Mode.Clipboard)
        cb.setText(text.strip(), mode=cb.Mode.Clipboard)

    def _create_open_action(self, lineEdit: QLineEdit) -> QAction:
        open_action = lineEdit.addAction(
            QIcon(":theme/icons/rc/dashboard.png"),
            QLineEdit.ActionPosition.TrailingPosition,
        )
        open_action.setToolTip("Open Dashboard")
        return open_action
