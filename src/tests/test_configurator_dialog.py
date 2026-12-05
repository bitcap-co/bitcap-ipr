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

from PySide6.QtCore import QEvent, QItemSelectionModel, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from config import IPRConfig
from ipr import IPR
from mod.ipr_asic.data import MinerData
from ui.widgets import COL_IP


class TestConfiguratorDialog(unittest.TestCase):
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
        config.instance.views.show_configurator = False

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
        dialog = self.window.configurator
        self.assertIsInstance(dialog, QDialog)
        self.assertTrue(dialog.isWindow())
        self.assertEqual(dialog.windowModality(), Qt.WindowModality.NonModal)
        self.assertEqual(self.window.geometry(), geometry)

        self.show_action.trigger()
        self.assert_configurator_visible(False)
        self.assertEqual(self.window.geometry(), geometry)

    def test_dialog_dismissal_unchecks_menu(self) -> None:
        for method in ("close", "Escape", "Cancel"):
            with self.subTest(method=method):
                self.window.configurator_controller.set_visible(True)
                self.assert_configurator_visible(True)
                dialog = self.window.configurator
                if method == "close":
                    dialog.close()
                elif method == "Escape":
                    QTest.keyClick(dialog, Qt.Key.Key_Escape)
                else:
                    dialog.btnConfiguratorCancel.click()
                self.assert_configurator_visible(False)

    def test_bulk_reopen_preserves_draft_tab_and_selected_ip(self) -> None:
        table = self.window.table_controller
        table.append_miner(MinerData(ip="192.0.2.1"))
        row = table.append_miner(MinerData(ip="192.0.2.2"))
        index = table.proxy.mapFromSource(table.model.index(row, COL_IP))
        self.window.tableIPRID.selectionModel().select(
            index, QItemSelectionModel.SelectionFlag.ClearAndSelect
        )
        self.assertEqual(table.selected_source_rows(COL_IP), [row])

        self.show_action.trigger()
        self.assert_configurator_visible(True)
        dialog = self.window.configurator
        dialog.linePoolURL.setText("stratum+tcp://pool.example:3333")
        dialog.tabConfigurator.setCurrentIndex(1)
        dialog.close()
        self.assert_configurator_visible(False)

        self.window.btnBulkConfig.click()
        self.assert_configurator_visible(True)
        reopened = self.window.configurator
        self.assertEqual(reopened.linePoolURL.text(), "stratum+tcp://pool.example:3333")
        self.assertEqual(reopened.tabConfigurator.currentIndex(), 1)
        self.assertEqual(table.selected_source_rows(COL_IP), [row])

    def test_disabling_table_hides_dialog_and_disables_menu_action(self) -> None:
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
