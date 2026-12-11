# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QWidget,
)

from ... import Ui_IPRAbout
from ..svglabel import SvgLabel
from .titlebar import IPRTitlebar


class IPRAbout(QDialog, Ui_IPRAbout):
    def __init__(self, parent: QWidget, title: str, text: str):
        super().__init__(parent=parent, f=Qt.WindowType.FramelessWindowHint)
        self.setupUi(self)
        self._title_str: str = title
        self._about_text: str = text
        self.setWindowTitle(self._title_str)

        self.title_bar: IPRTitlebar = IPRTitlebar(self, self._title_str, ["close"])
        _ = self.title_bar.close_button.clicked.connect(self.window().close)
        title_bar_widget = self.titleBarWidget.layout()
        if title_bar_widget:
            title_bar_widget.addWidget(self.title_bar)
        _ = self.acceptButton.clicked.connect(self.window().close)

        central_widget = self.centralWidget.layout()
        if central_widget:
            self.logo: SvgLabel = SvgLabel()
            self.logo.setSvgFile(":rc/img/scalable/BitCapIPRCenterLogo.svg")
            self.logo.setFixedSize(QSize(150, 150))
            self.logo.setAlignment(
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
            )
            central_widget.addWidget(self.logo)

            self.text_label: QLabel = QLabel()
            self.text_label.setWordWrap(True)
            self.text_label.setMargin(10)
            self.text_label.setAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
            self.text_label.setText(self._about_text)
            central_widget.addWidget(self.text_label)
