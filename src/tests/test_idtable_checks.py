# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

import os
import unittest
from unittest.mock import Mock

from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionViewItem, QTableView

import config  # noqa: F401  # initialize Pydantic before importing miner models
from mod.ipr_asic.data import MinerData
from ui.widgets import COL_IP, COL_SELECT, IPRFilterProxyModel, IPRTableModel

CHECK_ROLE = Qt.ItemDataRole.CheckStateRole
CHECKED = Qt.CheckState.Checked
UNCHECKED = Qt.CheckState.Unchecked


class TestIDTableChecks(unittest.TestCase):
    def setUp(self) -> None:
        self.model = IPRTableModel()
        for suffix in (1, 2, 3):
            self.model.append(MinerData(ip=f"10.0.0.{suffix}"))

    def test_only_select_column_accepts_checks(self) -> None:
        model = self.model
        index = model.index(0, COL_SELECT)
        ip = model.index(0, COL_IP)
        self.assertEqual(index.data(CHECK_ROLE), UNCHECKED)
        self.assertIsNone(index.data())
        self.assertIsNone(ip.data(CHECK_ROLE))
        self.assertTrue(index.flags() & Qt.ItemFlag.ItemIsUserCheckable)
        self.assertFalse(ip.flags() & Qt.ItemFlag.ItemIsUserCheckable)
        self.assertFalse(model.setData(ip, CHECKED, CHECK_ROLE))
        self.assertFalse(model.setData(index, CHECKED, Qt.ItemDataRole.EditRole))
        self.assertFalse(
            model.setData(index, Qt.CheckState.PartiallyChecked, CHECK_ROLE)
        )
        self.assertFalse(model.setData(QModelIndex(), CHECKED, CHECK_ROLE))
        self.assertEqual(model.checked_source_rows(), [])

    def test_checkbox_click_then_space_in_real_view(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        if not isinstance(app, QApplication):
            self.skipTest("a QCoreApplication already owns the Qt process")
        view = QTableView()
        self.addCleanup(view.close)
        view.setModel(self.model)

        view.show()
        app.processEvents()

        index = self.model.index(1, COL_SELECT)
        view.setCurrentIndex(index)
        option = QStyleOptionViewItem()
        view.initViewItemOption(option)
        option.rect = view.visualRect(index)
        option.features |= QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
        indicator = view.style().subElementRect(
            QStyle.SubElement.SE_ItemViewItemCheckIndicator, option, view
        )
        QTest.mouseClick(
            view.viewport(),
            Qt.MouseButton.LeftButton,
            pos=indicator.center(),
        )

        self.assertEqual(self.model.checked_source_rows(), [1])
        QTest.keyClick(view, Qt.Key.Key_Space)
        self.assertEqual(self.model.checked_source_rows(), [])

    def test_notifications_report_only_changes(self) -> None:
        model = self.model
        index = model.index(1, COL_SELECT)
        changed = Mock()
        cell_changed = Mock()
        model.checks_changed.connect(changed)
        model.dataChanged.connect(cell_changed)
        self.assertTrue(model.setData(index, CHECKED.value, CHECK_ROLE))
        self.assertTrue(model.setData(index, CHECKED, CHECK_ROLE))
        changed.assert_called_once_with()
        cell_changed.assert_called_once_with(index, index, [CHECK_ROLE])
        self.assertEqual(index.data(CHECK_ROLE), CHECKED)
        self.assertTrue(model.setData(index, UNCHECKED.value, CHECK_ROLE))
        self.assertEqual(model.checked_source_rows(), [])
        self.assertEqual(changed.call_count, 2)

    def test_checks_follow_source_rows_across_sort_filter_and_refresh(self) -> None:
        model = self.model
        proxy = IPRFilterProxyModel()
        proxy.setSourceModel(model)
        proxy.sort(COL_IP, Qt.SortOrder.DescendingOrder)
        proxy.setData(proxy.index(0, COL_SELECT), CHECKED, CHECK_ROLE)
        proxy.setData(proxy.index(2, COL_SELECT), CHECKED, CHECK_ROLE)
        proxy.set_filter_text("10.0.0.2")
        self.assertEqual(proxy.rowCount(), 1)
        model.upsert(MinerData(ip="10.0.0.1", serial="updated"), key="ip")
        model.update_row(2, MinerData(ip="10.0.0.4"))
        model.append(MinerData(ip="10.0.0.5"))
        self.assertEqual(model.checked_source_rows(), [0, 2])
        self.assertEqual(model.distinct_values(COL_SELECT), [])

        restored = IPRTableModel()
        for miner in model.export_rows():
            restored.append(miner)
        self.assertEqual(restored.checked_source_rows(), [])

    def test_clear_notifies_and_does_not_reuse_checks(self) -> None:
        model = self.model
        model.setData(model.index(0, COL_SELECT), CHECKED, CHECK_ROLE)
        changed = Mock()
        model.checks_changed.connect(changed)
        model.clear()
        model.clear()
        model.append(MinerData(ip="10.0.0.1"))
        self.assertEqual(model.index(0, COL_SELECT).data(CHECK_ROLE), UNCHECKED)
        self.assertEqual(model.checked_source_rows(), [])
        changed.assert_called_once_with()
