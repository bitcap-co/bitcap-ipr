# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDeadlineTimer, QEvent, QItemSelectionModel, QPoint, Qt
from PySide6.QtGui import QDrag, QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDockWidget

from config import IPRConfig
from ipr import IPR
from mod.ipr_asic.data import MinerData
from ui.widgets import COL_IP, COL_SELECT


class TestConfiguratorDock(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        app = QApplication.instance() or QApplication([])
        if not isinstance(app, QApplication):
            raise unittest.SkipTest("a QCoreApplication already owns the Qt process")
        cls.app = app

    def setUp(self) -> None:
        directory = self.enterContext(TemporaryDirectory())
        with patch(
            "config.get_config_file", return_value=Path(directory, "config.json")
        ):
            config = IPRConfig()
        config.general.check_updates_on_startup = False
        config.instance.options.auto_start = False
        config.instance.views.show_table = True

        with patch("ipr.PowerMonitor"):
            self.window = IPR(config)
        self.addCleanup(self.dispose_window)
        self.window.show()
        self.app.processEvents()
        self.show_action = self.window.menu_bar.actionShowConfigurator

    def dispose_window(self) -> None:
        self.window.hide()
        self.window.deleteLater()
        self.app.sendPostedEvents(self.window, QEvent.Type.DeferredDelete)

    def assert_configurator_visible(self, visible: bool) -> None:
        self.app.processEvents()
        self.assertEqual(self.window.configurator.isVisible(), visible)
        self.assertEqual(self.show_action.isChecked(), visible)

    def test_menu_toggle_leaves_main_window_geometry_unchanged(self) -> None:
        self.assert_configurator_visible(False)
        geometry = self.window.geometry()
        self.show_action.trigger()
        self.assert_configurator_visible(True)
        dock = self.window.configurator
        self.assertIsInstance(dock, QDockWidget)
        self.assertTrue(dock.isFloating())
        self.assertFalse(dock.isAreaAllowed(Qt.DockWidgetArea.TopDockWidgetArea))
        self.assertFalse(dock.titleBarWidget().grip.isVisible())
        self.assertEqual(dock.windowModality(), Qt.WindowModality.NonModal)
        self.assertEqual(self.window.geometry(), geometry)

        self.show_action.trigger()
        self.assert_configurator_visible(False)
        self.assertEqual(self.window.geometry(), geometry)

    def test_content_stays_below_title_bar_across_placement_changes(self) -> None:
        self.window.showMaximized()
        self.show_action.trigger()
        self.assert_configurator_visible(True)
        dock = self.window.configurator
        bar = dock.titleBarWidget()
        for floating in (True, False, True):
            if dock.isFloating() != floating:
                dock._toggle_placement()
                self.app.processEvents()
            self.assertEqual(dock.isFloating(), floating)
            self.assertLess(bar.geometry().bottom(), dock.widget().geometry().top())

    def test_dragging_floating_title_moves_only_the_configurator(self) -> None:
        self.show_action.trigger()
        self.assert_configurator_visible(True)
        dock = self.window.configurator
        bar = dock.titleBarWidget()
        self.assertTrue(bar.isVisible())
        start = bar.rect().center()
        old_position = dock.pos()
        geometry = self.window.geometry()
        size = dock.size()
        origin = bar.mapToGlobal(start)
        handle = dock.windowHandle()
        with patch.object(handle, "startSystemMove", return_value=False):
            QTest.mousePress(bar, Qt.MouseButton.LeftButton, pos=start)
            for dy in (32, -24, 48):
                target = origin + QPoint(0, dy)
                QTest.mouseMove(bar, bar.mapFromGlobal(target))
                self.assertEqual(dock.pos(), old_position + QPoint(0, dy))
                self.assertEqual(dock.size(), size)
                self.assertEqual(self.window.geometry(), geometry)
            QTest.mouseRelease(bar, Qt.MouseButton.LeftButton, pos=start)
        self.assertTrue(dock.isFloating())

    def test_title_drag_requests_native_move_only_on_floating_surface(self) -> None:
        self.window.showMaximized()
        self.show_action.trigger()
        self.assert_configurator_visible(True)
        dock = self.window.configurator
        bar = dock.titleBarWidget()
        start = bar.rect().center()
        with patch.object(
            dock.windowHandle(), "startSystemMove", return_value=True
        ) as move:
            QTest.mousePress(bar, Qt.MouseButton.LeftButton, pos=start)
            QTest.mouseRelease(bar, Qt.MouseButton.LeftButton, pos=start)
            move.assert_called_once_with()

        dock._dock_above_table()
        self.assert_configurator_visible(True)
        before = dock.geometry()
        with patch.object(self.window.windowHandle(), "startSystemMove") as move:
            QTest.mousePress(bar, Qt.MouseButton.LeftButton, pos=start)
            QTest.mouseMove(bar, start + QPoint(0, 40))
            QTest.mouseRelease(bar, Qt.MouseButton.LeftButton, pos=start)
            move.assert_not_called()
        self.assertFalse(dock.isFloating())
        self.assertEqual(dock.geometry(), before)

    def test_docking_grip_only_attaches_after_local_drop(self) -> None:
        self.show_action.trigger()
        self.assert_configurator_visible(True)
        dock = self.window.configurator
        grip = dock.titleBarWidget().grip
        self.assertFalse(grip.isVisible())
        self.window.showMaximized()
        self.app.processEvents()
        self.assertTrue(grip.isVisible())
        floating_geometry = dock.geometry()
        reporter_geometry = self.window.geometry()
        target = dock._drop_target

        def deliver_drop(drag, action):
            self.assertTrue(target.isVisible())
            self.assertEqual(dock.geometry(), floating_geometry)
            self.assertEqual(self.window.geometry(), reporter_geometry)
            args = (
                QPoint(3, 3),
                action,
                drag.mimeData(),
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            )
            enter = QDragEnterEvent(*args)
            drop = QDropEvent(*args)
            # Offscreen has no compositor drag source; inject only its identity.
            with (
                patch.object(enter, "source", return_value=drag.source()),
                patch.object(drop, "source", return_value=drag.source()),
            ):
                QApplication.sendEvent(target, enter)
                self.assertTrue(enter.isAccepted())
                QApplication.sendEvent(target, drop)
                self.assertTrue(drop.isAccepted())
            self.assertTrue(dock.isFloating())
            return action

        def gesture():
            start = QPoint(2, grip.height() // 2)
            QTest.mousePress(grip, Qt.MouseButton.LeftButton, pos=start)
            QTest.mouseMove(
                grip, start + QPoint(QApplication.startDragDistance() + 1, 0)
            )
            QTest.mouseRelease(grip, Qt.MouseButton.LeftButton, pos=start)
            self.app.processEvents()

        for result in (Qt.DropAction.IgnoreAction, Qt.DropAction.MoveAction):
            with patch.object(QDrag, "exec", return_value=result) as drag:
                gesture()
                drag.assert_called_once()
            self.assertTrue(dock.isFloating())
            self.assertEqual(dock.geometry(), floating_geometry)
            self.assertFalse(target.isVisible())
        with patch.object(QDrag, "exec", deliver_drop):
            gesture()
        self.assertFalse(dock.isFloating())
        self.assertEqual(
            self.window.dockWidgetArea(dock), Qt.DockWidgetArea.TopDockWidgetArea
        )
        self.assertFalse(target.isVisible())
        self.assertEqual(self.window.geometry(), reporter_geometry)

    def test_explicit_top_docking_and_restore(self) -> None:
        dock = self.window.configurator
        geometry = self.window.geometry()
        self.show_action.trigger()
        self.assert_configurator_visible(True)
        for expand in (self.window.showMaximized, self.window.showFullScreen):
            with self.subTest(state=expand.__name__):
                expand()
                self.assert_configurator_visible(True)
                self.assertTrue(dock.isFloating())
                self.assertEqual(
                    dock.allowedAreas(), Qt.DockWidgetArea.TopDockWidgetArea
                )
                self.assertTrue(dock.titleBarWidget().grip.isVisible())
                dock._dock_above_table()
                self.assert_configurator_visible(True)
                self.assertFalse(dock.isFloating())
                self.assertEqual(
                    self.window.dockWidgetArea(dock),
                    Qt.DockWidgetArea.TopDockWidgetArea,
                )
                header = self.window.menuWidget()
                self.assertIsNotNone(header)
                # The native dock may still be animating to its final position.
                deadline = QDeadlineTimer(1000)
                while (
                    dock.y() <= header.geometry().bottom() and not deadline.hasExpired()
                ):
                    QTest.qWait(10)
                self.assertLess(header.geometry().bottom(), dock.geometry().top())

                dock.titleBarWidget().minimize_button.click()
                self.assert_configurator_visible(True)
                self.assertTrue(dock.isFloating())
                dock._dock_above_table()
                self.assert_configurator_visible(True)
                self.assertFalse(dock.isFloating())

                self.window.showNormal()
                self.assert_configurator_visible(True)
                self.assertTrue(dock.isFloating())
                self.assertEqual(self.window.geometry(), geometry)

    def test_hidden_dock_stays_hidden_across_window_state_changes(self) -> None:
        geometry = self.window.geometry()
        self.window.showMaximized()
        self.assert_configurator_visible(False)
        self.show_action.trigger()
        self.assert_configurator_visible(True)
        dock = self.window.configurator
        self.assertTrue(dock.isFloating())
        dock._dock_above_table()
        self.assert_configurator_visible(True)
        self.assertFalse(dock.isFloating())
        self.show_action.trigger()
        self.assert_configurator_visible(False)

        self.window.showNormal()
        self.assert_configurator_visible(False)
        self.assertEqual(self.window.geometry(), geometry)
        self.show_action.trigger()
        self.assert_configurator_visible(True)
        self.assertTrue(dock.isFloating())

    def test_hiding_reporter_temporarily_hides_configurator(self) -> None:
        self.show_action.trigger()
        self.assert_configurator_visible(True)
        self.window.hide()
        self.app.processEvents()
        self.assertFalse(self.window.configurator.isVisible())
        self.assertTrue(self.show_action.isChecked())
        self.window.show()
        self.assert_configurator_visible(True)

    def test_minimize_restore_floating_dock_without_reactivation(self) -> None:
        self.show_action.trigger()
        self.assert_configurator_visible(True)
        dock = self.window.configurator
        changes: list[bool] = []
        dock.visibilityChanged.connect(changes.append)
        with (
            patch.object(dock, "activateWindow") as activate,
            patch.object(dock, "raise_") as raise_dock,
        ):
            self.window.showMinimized()
            QTest.qWait(50)
            self.assertTrue(self.show_action.isChecked())
            self.assertFalse(dock.isVisible())
            self.assertEqual(changes, [False])

            self.window.showNormal()
            self.assert_configurator_visible(True)
            self.assertEqual(changes, [False, True])
            activate.assert_not_called()
            raise_dock.assert_not_called()

    def test_configurator_placement_survives_minimize_restore(self) -> None:
        window = self.window
        dock = window.configurator
        window.showMaximized()
        self.show_action.trigger()
        self.assert_configurator_visible(True)
        for floating in (True, False):
            if not floating:
                dock._dock_above_table()
            for restore in (window.showMaximized, window.show_window):
                with self.subTest(floating=floating, restore=restore.__name__):
                    window.showMinimized()
                    self.app.processEvents()
                    self.assertFalse(dock.isVisible())
                    self.assertTrue(self.show_action.isChecked())
                    restore()
                    self.assert_configurator_visible(True)
                    self.assertTrue(window.isMaximized())
                    self.assertEqual(dock.isFloating(), floating)

    def test_tray_restore_preserves_selected_views(self) -> None:
        window = self.window
        table_action = window.menu_bar.actionEnableIDTable
        dock = window.configurator
        window.checkEnableSysTray.setChecked(True)
        window.comboOnWindowClose.setCurrentIndex(0)
        window.showMaximized()
        for table, configurator, docked in (
            (False, False, False),
            (True, False, False),
            (True, True, False),
            (True, True, True),
        ):
            with self.subTest(table=table, configurator=configurator, docked=docked):
                if table_action.isChecked() != table:
                    table_action.trigger()
                self.show_action.setChecked(configurator)
                self.assert_configurator_visible(configurator)
                if docked:
                    dock._dock_above_table()
                with patch.object(window.sys_tray, "showMessage"):
                    window.close_to_tray_or_exit()
                self.assertTrue(window.isHidden())
                self.assertFalse(dock.isVisible())
                window.toggle_visibility()
                self.assert_configurator_visible(configurator)
                self.assertEqual(table_action.isChecked(), table)
                self.assertEqual(window.stackedWidget.currentIndex(), int(table))
                self.assertEqual(dock.isFloating(), not docked)

    def test_dock_dismissal_unchecks_menu(self) -> None:
        for method in ("close", "title bar", "Escape", "Cancel"):
            with self.subTest(method=method):
                self.window.configurator_controller.set_visible(True)
                self.assert_configurator_visible(True)
                dialog = self.window.configurator
                if method == "close":
                    dialog.close()
                elif method == "title bar":
                    dialog.titleBarWidget().close_button.click()
                elif method == "Escape":
                    QTest.keyClick(dialog, Qt.Key.Key_Escape)
                else:
                    dialog.btnConfiguratorCancel.click()
                self.assert_configurator_visible(False)

    def test_bulk_reopen_preserves_draft_tab_and_checked_miner(self) -> None:
        table = self.window.table_controller
        table.append_miner(MinerData(ip="192.0.2.1"))
        row = table.append_miner(MinerData(ip="192.0.2.2"))
        table.model.setData(
            table.model.index(row, COL_SELECT),
            Qt.CheckState.Checked,
            Qt.ItemDataRole.CheckStateRole,
        )
        self.assertEqual(table.checked_source_rows(), [row])

        self.show_action.trigger()
        self.assert_configurator_visible(True)
        dialog = self.window.configurator
        dialog.linePoolURL.setText("stratum+tcp://pool.example:3333")
        dialog.tabConfigurator.setCurrentIndex(1)
        self.window.showMaximized()
        self.app.processEvents()
        dialog._dock_above_table()
        self.assertFalse(dialog.isFloating())
        QTest.keyClick(dialog.linePasswdNew, Qt.Key.Key_Escape)
        self.assert_configurator_visible(False)

        self.window.btnBulkConfig.click()
        self.assert_configurator_visible(True)
        reopened = self.window.configurator
        self.assertEqual(reopened.linePoolURL.text(), "stratum+tcp://pool.example:3333")
        self.assertEqual(reopened.tabConfigurator.currentIndex(), 1)
        self.assertEqual(table.checked_source_rows(), [row])

    def test_clear_selection_clears_hidden_checks_and_preserves_view(self) -> None:
        table = self.window.table_controller
        button = self.window.btnClearMinerSelection
        self.assertFalse(button.isEnabled())
        for ip in ("192.0.2.1", "192.0.2.2"):
            row = table.append_miner(MinerData(ip=ip))
            table.model.setData(
                table.model.index(row, COL_SELECT),
                Qt.CheckState.Checked,
                Qt.ItemDataRole.CheckStateRole,
            )
        table.proxy.set_filter_text("192.0.2.2")
        selection = self.window.tableIPRID.selectionModel()
        ip_cell = table.proxy.index(0, COL_IP)
        selection.select(ip_cell, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        self.assertEqual(table.action_scope_counts(), (2, 1, 1))
        self.assertTrue(button.isEnabled())

        button.click()

        self.assertFalse(button.isEnabled())
        self.assertEqual(table.action_scope_counts(), (0, 0, 1))
        self.assertEqual(table.action_target_rows("Refresh"), [1])
        self.assertTrue(selection.isSelected(ip_cell))

    def test_configurator_requires_checks_even_with_an_ip_cell_selected(self) -> None:
        table = self.window.table_controller
        configurator = self.window.configurator_controller
        row = table.append_miner(MinerData(ip="192.0.2.1"))
        self.window.tableIPRID.selectionModel().select(
            table.proxy.mapFromSource(table.model.index(row, COL_IP)),
            QItemSelectionModel.SelectionFlag.ClearAndSelect,
        )
        for controller, action in (
            (table, table.request_pool_retrieval),
            (table, table.request_pool_update),
            (configurator, configurator.update_miner_passwords),
            (configurator, configurator.update_alternative_passwords),
            (configurator, configurator.update_miner_firmware),
        ):
            with self.subTest(action=action.__name__):
                notices = []
                connection = controller.notification_requested.connect(
                    lambda text, duration: notices.append((text, duration))
                )
                try:
                    action()
                finally:
                    controller.notification_requested.disconnect(connection)
                self.assertEqual(
                    notices, [("Status :: Failed action: no selected miners.", 5000)]
                )

    def test_disabling_table_hides_dock_and_disables_menu_action(self) -> None:
        self.window.btnBulkConfig.click()
        self.assert_configurator_visible(True)
        table_action = self.window.menu_bar.actionEnableIDTable
        table_action.trigger()
        self.assertFalse(table_action.isChecked())
        self.assert_configurator_visible(False)
        self.assertFalse(self.show_action.isEnabled())

        table_action.trigger()
        self.assertTrue(self.show_action.isEnabled())
        self.assert_configurator_visible(False)


if __name__ == "__main__":
    unittest.main()
