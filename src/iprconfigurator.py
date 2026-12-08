# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

from typing import override

from PySide6.QtCore import QMimeData, QPoint, QSize, Qt, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QDrag,
    QDragEnterEvent,
    QDropEvent,
    QGuiApplication,
    QKeyEvent,
    QMouseEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QScrollArea,
    QWidget,
)

from ui.Configurator import Ui_Configurator
from ui.widgets import IPRTitlebar

DOCK_MIME = "application/x-bitcap-configurator-dock"


class DockGrip(QLabel):
    drag_requested: Signal = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__("⠿  Drag to dock", parent)
        self.setObjectName("dockGrip")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("Drag onto the reporter header to dock above the table")
        self._press: QPoint | None = None

    @override
    def mousePressEvent(self, event: QMouseEvent) -> None:
        self._press = (
            event.position().toPoint()
            if event.button() == Qt.MouseButton.LeftButton
            else None
        )
        event.accept()

    @override
    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        event.accept()
        if self._press is not None and event.buttons() & Qt.MouseButton.LeftButton:
            distance = (event.position().toPoint() - self._press).manhattanLength()
            if distance >= QApplication.startDragDistance():
                self._press = None
                self.drag_requested.emit()

    @override
    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._press = None
        event.accept()


class DockDropTarget(QLabel):
    def __init__(self, header: QWidget | None, grip: DockGrip) -> None:
        super().__init__("Drop here to dock above the table", header)
        self.setObjectName("configuratorDropTarget")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAcceptDrops(True)
        self.hide()
        self.grip: DockGrip = grip
        self.dropped: bool = False

    def _accept_grip(self, event: QDropEvent) -> bool:
        if event.source() is self.grip and event.mimeData().hasFormat(DOCK_MIME):
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
            return True
        event.ignore()
        return False

    @override
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        _ = self._accept_grip(event)

    @override
    def dropEvent(self, event: QDropEvent) -> None:
        self.dropped = self._accept_grip(event)


class ConfiguratorTitlebar(IPRTitlebar):
    def __init__(self, dock: QDockWidget) -> None:
        super().__init__(dock, dock.windowTitle(), ["min", "close"])
        self._dock: QDockWidget = dock
        self.grip: DockGrip = DockGrip(self)
        layout = self.layout()
        if isinstance(layout, QHBoxLayout):
            layout.insertWidget(layout.indexOf(self.title_label) + 1, self.grip)
        self._drag_offset: QPoint | None = None

    # QDockWidget positions its content using the title bar's size hints,
    # even when the bar itself is constrained to a larger minimum height.
    @override
    def sizeHint(self) -> QSize:
        return super().sizeHint().expandedTo(self.minimumSize())

    @override
    def minimumSizeHint(self) -> QSize:
        return super().minimumSizeHint().expandedTo(self.minimumSize())

    @override
    def mousePressEvent(self, event: QMouseEvent) -> None:
        event.accept()
        self._drag_offset = None
        if event.button() != Qt.MouseButton.LeftButton or not self._dock.isFloating():
            return
        # The title bar is constructed while docked. Resolve the *current*
        # floating surface and pass the real press to the compositor.
        handle = self._dock.windowHandle()
        if handle is not None and handle.startSystemMove():
            return
        if not QGuiApplication.platformName().startswith("wayland"):
            self._drag_offset = event.globalPosition().toPoint() - self._dock.pos()

    @override
    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        event.accept()
        if (
            self._drag_offset is not None
            and event.buttons() & Qt.MouseButton.LeftButton
            and self._dock.isFloating()
        ):
            self._dock.move(event.globalPosition().toPoint() - self._drag_offset)

    @override
    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        event.accept()
        self._drag_offset = None


class IPRConfigurator(QDockWidget, Ui_Configurator):
    dismissed: Signal = Signal()

    def __init__(self, parent: QMainWindow) -> None:
        super().__init__("Miner Configuration", parent)
        self.setObjectName("minerConfiguratorDock")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._main_window: QMainWindow = parent
        self._first_show: bool = True
        self.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetClosable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )
        self._title_bar: ConfiguratorTitlebar = ConfiguratorTitlebar(self)
        self._title_bar.setObjectName("configuratorTitleBar")
        self._title_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._title_bar.setMinimumHeight(30)
        self._title_bar.title_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )
        _ = self._title_bar.close_button.clicked.connect(self.close)
        _ = self._title_bar.minimize_button.clicked.connect(self._minimize_or_float)
        self.setTitleBarWidget(self._title_bar)
        self._grip: DockGrip = self._title_bar.grip
        self._drop_target: DockDropTarget = DockDropTarget(
            parent.menuWidget(), self._grip
        )
        _ = self._grip.drag_requested.connect(self._drag_to_dock)
        content = QWidget()
        self.setupUi(content)
        # The miner table has a minimum height. On short displays, let the
        # editor scroll rather than forcing the reporter beyond the screen.
        scroll = QScrollArea(content)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        self.verticalLayout.removeWidget(self.tabConfigurator)
        scroll.setWidget(self.tabConfigurator)
        self.verticalLayout.insertWidget(0, scroll, 1)
        self.setWidget(content)
        self.hide()
        parent.addDockWidget(Qt.DockWidgetArea.TopDockWidgetArea, self)
        self.setFloating(True)
        _ = self.btnConfiguratorCancel.clicked.connect(self.close)
        _ = self.topLevelChanged.connect(self.sync_docking_policy)
        self.sync_docking_policy()

    def sync_docking_policy(self) -> None:
        window = self._main_window
        allowed = window.isMaximized() or window.isFullScreen()
        self.setAllowedAreas(
            Qt.DockWidgetArea.TopDockWidgetArea
            if allowed
            else Qt.DockWidgetArea.NoDockWidgetArea
        )
        if not allowed and not self.isFloating():
            self.setFloating(True)
        self._grip.setVisible(allowed and self.isFloating())
        self._title_bar.minimize_button.setToolTip(
            "Minimize" if self.isFloating() else "Float"
        )

    def _drag_to_dock(self) -> None:
        if not self._can_dock():
            return
        target = self._drop_target
        target.dropped = False
        menuWidget = self._main_window.menuWidget()
        if menuWidget is not None:
            target.setGeometry(menuWidget.rect())
        target.show()
        target.raise_()
        try:
            drag = QDrag(self._grip)
            mime = QMimeData()
            mime.setData(DOCK_MIME, b"1")
            drag.setMimeData(mime)
            drag.setPixmap(self._grip.grab())
            result = drag.exec(Qt.DropAction.MoveAction)
        finally:
            target.hide()
        # Do not reparent the drag source while its compositor drag is active.
        if result == Qt.DropAction.MoveAction and target.dropped:
            self._dock_above_table()

    def _can_dock(self) -> bool:
        return (
            self.isFloating()
            and self.isVisible()
            and self.isAreaAllowed(Qt.DockWidgetArea.TopDockWidgetArea)
        )

    def _dock_above_table(self) -> None:
        if self._can_dock():
            self._main_window.addDockWidget(Qt.DockWidgetArea.TopDockWidgetArea, self)
            self.setFloating(False)

    def _toggle_placement(self) -> None:
        if self.isFloating():
            self._dock_above_table()
        else:
            self.setFloating(True)

    def _minimize_or_float(self) -> None:
        if self.isFloating():
            self.showMinimized()
        else:
            self.setFloating(True)

    @override
    def showEvent(self, event: QShowEvent) -> None:
        if self._first_show and self.isFloating():
            self._first_show = False
            available = self._main_window.screen().availableGeometry()
            rect = self.geometry()
            rect.setSize(self.sizeHint().boundedTo(available.size()))
            rect.moveCenter(self._main_window.frameGeometry().center())
            if rect.right() > available.right():
                rect.moveRight(available.right())
            if rect.bottom() > available.bottom():
                rect.moveBottom(available.bottom())
            rect.moveLeft(max(available.left(), rect.left()))
            rect.moveTop(max(available.top(), rect.top()))
            self.setGeometry(rect)
        super().showEvent(event)

    @override
    def closeEvent(self, event: QCloseEvent) -> None:
        super().closeEvent(event)
        if event.isAccepted():
            self.dismissed.emit()

    @override
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            _ = self.close()
            event.accept()
        else:
            super().keyPressEvent(event)
