# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

"""Tests for miner action orchestration and the retained pool bridge."""

import asyncio
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock, call, patch

from PySide6.QtCore import QTimer
from PySide6.QtGui import QStandardItemModel
from PySide6.QtWidgets import QApplication, QDialog, QPushButton, QToolButton, QWidget

import config  # noqa: F401  # initialize Pydantic before importing PySide-backed IPR
from mod.ipr_asic import MinerDataResult, MinerResult
from mod.ipr_asic.data import MinerData, MinerFirmware, MinerType
from mod.ipr_asic.errors import APIError, UnsupportedOperationError
from mod.ipr_asic.firmware import (
    BitmainLegacyFirmwareImage,
    IncompatibleFirmwareError,
    InvalidFirmwareImageError,
)
from mod.ipr_asic.schemas.antminer import MinerTypeInfo, VersionInfo
from ui.widgets import MinerActionController, MinerConfiguratorController
from ui.widgets.ipr.idtable.controlpopup import MinerControlPopup


class TestMinerControlPopup(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            self.app = QApplication.instance() or QApplication([])
        if not isinstance(self.app, QApplication):
            self.skipTest("a QCoreApplication already owns the Qt process")

    def test_popup_dismissed_before_modal_action(self):
        for key, result in (
            ("reset_firmware", QDialog.DialogCode.Accepted),
            ("rollback_firmware", QDialog.DialogCode.Rejected),
        ):
            with self.subTest(key=key):
                popup = MinerControlPopup(enabled_actions={key})
                dialog = QDialog()
                observed = []

                def confirm(selected):
                    visible = popup.isVisible()
                    QTimer.singleShot(0, lambda: dialog.done(result))
                    observed.append((selected, visible, dialog.exec()))

                popup.action_selected.connect(confirm)
                popup.show()
                popup._on_action(key)
                self.assertEqual(observed, [(key, False, result)])

    def test_toolbar_eligibility_and_click_dispatch(self):
        window = QWidget()
        table = Mock()

        deps = Mock(table_controller=table, bulk_control_button=QToolButton(window))
        controller = MinerActionController(window, deps)
        self.addCleanup(controller.stop)

        for checked, visible, download, bulk_enabled in (
            ([], [], False, False),
            ([], [2], False, True),
            ([7], [], True, True),  # checked miner hidden by the current filter
            ([7, 2], [2], False, True),
        ):
            with self.subTest(checked=checked, visible=visible):
                table.checked_source_rows.return_value = checked
                table.action_scope_counts.return_value = (
                    len(checked),
                    len(set(checked) - set(visible)),
                    len(visible),
                )
                table.request_bulk_action.reset_mock()
                self.assertEqual(
                    bool(controller.enabled_actions(selected_only=True)), bool(checked)
                )
                controller.open_bulk_control()
                popup = controller._control_popup
                self.assertIsNotNone(popup)
                buttons = {b.text(): b for b in popup.findChildren(QPushButton)}
                self.assertNotIn("Refresh Miner", buttons)
                self.assertEqual(buttons["Locate Miner"].isEnabled(), bulk_enabled)
                self.assertEqual(buttons["Download Logs..."].isEnabled(), download)
                self.assertEqual(buttons["Rollback Firmware"].isEnabled(), bulk_enabled)
                self.assertIn(
                    "exactly one miner", buttons["Download Logs..."].toolTip()
                )
                with (
                    patch.object(controller, "select_miner_logs", new=Mock()) as select,
                    patch.object(controller, "schedule") as schedule,
                ):
                    buttons["Download Logs..."].click()
                    if download:
                        select.assert_called_once_with(checked[0])
                        schedule.assert_called_once_with(select.return_value)
                    else:
                        select.assert_not_called()
                        schedule.assert_not_called()
                if not download:
                    table.request_bulk_action.assert_not_called()
                    if bulk_enabled:
                        buttons["Locate Miner"].click()
                        table.request_bulk_action.assert_called_once_with("locate")
                    else:
                        popup.close()

        table.action_target_rows.assert_not_called()  # preview is side-effect free
        table.miner_target.assert_not_called()

    def test_open_popup_disables_download_when_last_check_is_cleared(self):
        window = QWidget()
        model = QStandardItemModel(1, 1)
        table = Mock(action_scope_changed=model.modelReset)
        table.action_scope_counts.return_value = (1, 0, 1)
        deps = Mock(table_controller=table, bulk_control_button=QToolButton(window))
        controller = MinerActionController(window, deps)
        self.addCleanup(controller.stop)
        controller.open_bulk_control()
        popup = controller._control_popup
        buttons = {b.text(): b for b in popup.findChildren(QPushButton)}
        self.assertTrue(buttons["Download Logs..."].isEnabled())
        table.action_scope_counts.return_value = (0, 0, 1)
        table.action_scope_changed.emit()
        self.assertFalse(buttons["Download Logs..."].isEnabled())
        self.assertTrue(buttons["Locate Miner"].isEnabled())

    def test_model_reset_while_confirming_does_not_authorize_replacement_rows(self):
        for reset in (False, True):
            with self.subTest(reset=reset):
                model = QStandardItemModel(3, 1)
                subject: Any = SimpleNamespace(
                    _window=None,
                    _table_controller=SimpleNamespace(model=model),
                    schedule=Mock(),
                    notification_requested=Mock(),
                )
                dialog = QDialog()
                operation = Mock()

                def accept():
                    if reset:
                        model.clear()
                        model.setColumnCount(1)
                        model.setRowCount(3)  # same row numbers, different targets
                    dialog.accept()

                with patch(
                    "ui.widgets.ipr.idtable.action_controller.IPRMessage",
                    return_value=dialog,
                ):
                    QTimer.singleShot(0, accept)
                    MinerActionController._confirm_action(
                        subject,
                        [2, 0],
                        title="Reset",
                        message="Reset?",
                        action_text="Reset",
                        operation=operation,
                    )
                if reset:
                    operation.assert_not_called()
                    subject.schedule.assert_not_called()
                    subject.notification_requested.emit.assert_called_once()
                else:
                    operation.assert_called_once_with([2, 0])
                    subject.schedule.assert_called_once_with(operation.return_value)


class _ControlFacade:
    def __init__(self, result: MinerResult | None = None) -> None:
        self.result = result or MinerResult(data={"success": True})
        self.calls: list[tuple[str, MinerType, str, str | None]] = []

    async def start_miner(self, miner_type, ip, alt_pwd=None):
        self.calls.append(("start", miner_type, ip, alt_pwd))
        return self.result

    async def reboot_miner(self, miner_type, ip, alt_pwd=None):
        self.calls.append(("reboot", miner_type, ip, alt_pwd))
        return self.result


class TestMinerActionController(unittest.IsolatedAsyncioTestCase):
    async def test_single_control_forwards_target_and_auth(self):
        facade = _ControlFacade()
        subject: Any = SimpleNamespace(
            _asic=facade,
            _table_controller=SimpleNamespace(
                miner_target=Mock(
                    return_value=(
                        "10.0.0.1",
                        MinerType.ANTMINER,
                        MinerFirmware.STOCK,
                    )
                )
            ),
            _auth_provider=Mock(return_value="secret"),
            notification_requested=Mock(),
        )

        await MinerActionController.control_miner(subject, 4, "start")

        subject._table_controller.miner_target.assert_called_once_with(4)
        subject._auth_provider.assert_called_once_with(MinerType.ANTMINER.value)
        self.assertEqual(
            facade.calls,
            [("start", MinerType.ANTMINER, "10.0.0.1", "secret")],
        )
        subject.notification_requested.emit.assert_called_once_with(
            "Status :: Successfully completed start for 10.0.0.1.",
            3000,
        )

    async def test_single_control_reports_facade_error(self):
        error = APIError("command failed")
        facade = _ControlFacade(MinerResult(error=error))
        subject: Any = SimpleNamespace(
            _asic=facade,
            _table_controller=SimpleNamespace(
                miner_target=Mock(
                    return_value=(
                        "10.0.0.2",
                        MinerType.ANTMINER,
                        MinerFirmware.STOCK,
                    )
                )
            ),
            _auth_provider=Mock(return_value=None),
            notification_requested=Mock(),
        )

        await MinerActionController.control_miner(subject, 1, "start")

        subject.notification_requested.emit.assert_called_once_with(
            "Status :: Failed to start 10.0.0.2: command failed",
            5000,
        )

    async def test_bulk_control_uses_shared_bulk_engine(self):
        facade = _ControlFacade()
        run_bulk_action = AsyncMock()
        subject: Any = SimpleNamespace(
            _asic=facade,
            run_bulk_action=run_bulk_action,
        )

        await MinerActionController.bulk_control_miners(subject, "reboot", [2, 5])

        run_bulk_action.assert_awaited_once()
        awaited = run_bulk_action.await_args
        if awaited is None:
            self.fail("bulk action was not awaited")
        action, rows, make_coro = awaited.args
        self.assertEqual(action, "Reboot")
        self.assertEqual(rows, [2, 5])

        result = await make_coro(
            2,
            "10.0.0.3",
            MinerType.ANTMINER,
            MinerFirmware.STOCK,
            "secret",
        )
        self.assertTrue(result.ok)
        self.assertEqual(
            facade.calls,
            [("reboot", MinerType.ANTMINER, "10.0.0.3", "secret")],
        )

    def test_firmware_dispatch_confirms_all_requested_rows(self):
        subject: Any = SimpleNamespace(confirm_action=Mock())
        MinerActionController.dispatch_bulk_control(
            subject, "rollback_firmware", [4, 7]
        )
        subject.confirm_action.assert_called_once_with("rollback_firmware", [4, 7])

    def test_selected_only_commands_never_fall_back_to_visible(self):
        subject: Any = SimpleNamespace(
            _table_controller=Mock(),
            dispatch_bulk_control=Mock(),
            notification_requested=Mock(),
        )
        for key in ("reset_firmware", "rollback_firmware"):
            with self.subTest(key=key):
                subject._table_controller.checked_source_rows.return_value = []
                MinerActionController.request_control(subject, key, selected_only=True)
                subject.dispatch_bulk_control.assert_not_called()
                subject._table_controller.checked_source_rows.return_value = [8, 1]
                MinerActionController.request_control(subject, key, selected_only=True)
                subject.dispatch_bulk_control.assert_called_once_with(key, [8, 1])
                subject.dispatch_bulk_control.reset_mock()
        subject._table_controller.request_bulk_action.assert_not_called()
        subject._table_controller.action_target_rows.assert_not_called()

    def test_single_download_preserves_log_selection_request(self):
        subject: Any = SimpleNamespace(
            _table_controller=Mock(),
            select_miner_logs=Mock(),
            schedule=Mock(),
        )

        subject._table_controller.checked_source_rows.return_value = [7]
        MinerActionController.dispatch_bulk_control(subject, "download_logs", [7])
        subject.select_miner_logs.assert_called_once_with(7)
        subject.schedule.assert_called_once_with(subject.select_miner_logs.return_value)

    def test_download_dispatch_requires_the_requested_row_to_be_the_only_check(self):
        for checked, requested in (([], [3]), ([3, 6], [3]), ([6], [3]), ([3], [3, 6])):
            with self.subTest(checked=checked, requested=requested):
                table = Mock()
                table.checked_source_rows.return_value = checked
                subject: Any = SimpleNamespace(
                    _table_controller=table,
                    notification_requested=Mock(),
                    schedule=Mock(),
                )
                MinerActionController.dispatch_bulk_control(
                    subject, "download_logs", requested
                )
                subject.notification_requested.emit.assert_called_once()
                subject.schedule.assert_not_called()

    async def test_reset_firmware_filters_unsupported_miners(self):
        asic = SimpleNamespace(reset_miner_firmware=Mock())
        run_bulk_action = AsyncMock()
        subject: Any = SimpleNamespace(
            _asic=asic,
            run_bulk_action=run_bulk_action,
            notification_requested=Mock(),
        )

        await MinerActionController._reset_miner_firmware(subject, [4])

        awaited = run_bulk_action.await_args
        if awaited is None:
            self.fail("reset firmware bulk action was not awaited")
        action, rows, make_coro = awaited.args
        self.assertEqual(action, "Reset Firmware")
        self.assertEqual(rows, [4])
        operation = make_coro(
            4,
            "10.0.0.14",
            MinerType.HAMMER,
            MinerFirmware.STOCK,
            None,
        )
        self.assertIsNone(operation)
        asic.reset_miner_firmware.assert_not_called()
        subject.notification_requested.emit.assert_called_once_with(
            "Status :: Skipping 10.0.0.14: Hammer reset firmware is not supported.",
            5000,
        )

    async def test_rollback_firmware_forwards_supported_miner(self):
        result = MinerResult(data={"success": True})
        asic = SimpleNamespace(rollback_miner_firmware=AsyncMock(return_value=result))
        run_bulk_action = AsyncMock()
        subject: Any = SimpleNamespace(
            _asic=asic,
            run_bulk_action=run_bulk_action,
            notification_requested=Mock(),
        )

        await MinerActionController._rollback_miner_firmware(subject, [8])

        awaited = run_bulk_action.await_args
        if awaited is None:
            self.fail("rollback firmware bulk action was not awaited")
        action, rows, make_coro = awaited.args
        self.assertEqual(action, "Rollback Firmware")
        self.assertEqual(rows, [8])
        rollback_result = await make_coro(
            8,
            "10.0.0.15",
            MinerType.VNISH,
            MinerFirmware.VNISH,
            "secret",
        )
        self.assertIs(rollback_result, result)
        asic.rollback_miner_firmware.assert_awaited_once_with(
            MinerType.VNISH,
            "10.0.0.15",
            alt_pwd="secret",
        )

    async def test_unsupported_miner_log_is_returned_as_failure(self):
        subject: Any = SimpleNamespace(
            _asic=SimpleNamespace(get_miner_log=AsyncMock()),
        )

        result = await MinerActionController._save_miner_log(
            subject, "10.0.0.5", MinerType.HIVEGPU, None
        )

        self.assertIsInstance(result.error, UnsupportedOperationError)
        subject._asic.get_miner_log.assert_not_awaited()

    async def test_save_miner_logs_reports_detailed_error(self):
        error = APIError("authentication failed")
        save_miner_log = AsyncMock(return_value=MinerResult(error=error))
        subject: Any = SimpleNamespace(
            _table_controller=SimpleNamespace(
                miner_target=Mock(
                    return_value=(
                        "10.0.0.6",
                        MinerType.ANTMINER,
                        MinerFirmware.STOCK,
                    )
                )
            ),
            _auth_provider=Mock(return_value="secret"),
            _save_miner_log=save_miner_log,
            notification_requested=Mock(),
        )

        await MinerActionController.save_miner_logs(subject, 7)

        save_miner_log.assert_awaited_once_with(
            "10.0.0.6", MinerType.ANTMINER, "secret"
        )
        subject.notification_requested.emit.assert_called_once_with(
            "Status :: Failed to save miner logs for 10.0.0.6: authentication failed",
            5000,
        )

    async def test_save_miner_logs_reports_saved_path(self):
        saved_path = Path("/tmp/10.0.0.7_miner.log")
        subject: Any = SimpleNamespace(
            _table_controller=SimpleNamespace(
                miner_target=Mock(
                    return_value=(
                        "10.0.0.7",
                        MinerType.ANTMINER,
                        MinerFirmware.STOCK,
                    )
                )
            ),
            _auth_provider=Mock(return_value=None),
            _save_miner_log=AsyncMock(return_value=MinerResult(data=saved_path)),
            notification_requested=Mock(),
        )

        await MinerActionController.save_miner_logs(subject, 2)

        subject.notification_requested.emit.assert_called_once_with(
            f"Status :: Miner logs for 10.0.0.7 saved to {saved_path}.", 5000
        )

    async def test_bulk_save_miner_logs_uses_shared_bulk_engine(self):
        result = MinerResult(data=Path("/tmp/miner.log"))
        save_miner_log = AsyncMock(return_value=result)
        run_bulk_action = AsyncMock()
        subject: Any = SimpleNamespace(
            _save_miner_log=save_miner_log,
            run_bulk_action=run_bulk_action,
        )

        await MinerActionController.bulk_save_miner_logs(subject, [2, 5])

        awaited = run_bulk_action.await_args
        if awaited is None:
            self.fail("bulk log save was not awaited")
        action, rows, make_coro = awaited.args
        self.assertEqual(action, "Get Miner Log")
        self.assertEqual(rows, [2, 5])

        save_result = await make_coro(
            2,
            "10.0.0.8",
            MinerType.ANTMINER,
            MinerFirmware.STOCK,
            "secret",
        )
        self.assertIs(save_result, result)
        save_miner_log.assert_awaited_once_with(
            "10.0.0.8", MinerType.ANTMINER, "secret"
        )

    async def test_bulk_action_maps_rows_auth_and_results(self):
        success = MinerResult(data={"success": True})
        failure = MinerResult(error=APIError("offline"))
        table_controller = SimpleNamespace(
            miner_target=Mock(
                side_effect=[
                    ("10.0.0.10", MinerType.ANTMINER, MinerFirmware.STOCK),
                    ("10.0.0.11", MinerType.VNISH, MinerFirmware.VNISH),
                ]
            )
        )
        auth_provider = Mock(side_effect=["ant-secret", "vnish-secret"])
        coroutine_factory = Mock(
            side_effect=[
                self._result(success),
                self._result(failure),
            ]
        )
        on_success = Mock()
        subject: Any = SimpleNamespace(
            _table_controller=table_controller,
            _auth_provider=auth_provider,
            _locate_duration_ms=5000,
            _stopping=False,
            notification_requested=Mock(),
        )

        await MinerActionController.run_bulk_action(
            subject,
            "Refresh",
            [2, 6],
            coroutine_factory,
            on_success=on_success,
        )

        self.assertEqual(
            table_controller.miner_target.call_args_list,
            [call(2), call(6)],
        )
        self.assertEqual(
            auth_provider.call_args_list,
            [
                call(MinerType.ANTMINER.value),
                call(MinerType.VNISH.value),
            ],
        )
        on_success.assert_called_once_with(2, "10.0.0.10", success)
        subject.notification_requested.emit.assert_called_once_with(
            "Status :: Refresh failed for ['10.0.0.11'].", 5000
        )

    @staticmethod
    async def _result(result: MinerResult) -> MinerResult:
        return result

    async def test_refresh_updates_source_row_and_reports_success(self):
        result = MinerDataResult(miner_data=MinerData(mac="AA:BB:CC:DD:EE:FF"))
        table_controller = SimpleNamespace(
            miner_target=Mock(
                return_value=(
                    "10.0.0.12",
                    MinerType.VNISH,
                    MinerFirmware.VNISH,
                )
            ),
            populate_data=Mock(),
        )
        asic = SimpleNamespace(
            _identify_http=AsyncMock(return_value=MinerType.ANTMINER),
            get_miner_data=AsyncMock(return_value=result),
        )
        subject: Any = SimpleNamespace(
            _asic=asic,
            _table_controller=table_controller,
            _auth_provider=Mock(return_value="secret"),
            _update_refreshed_row=lambda row, ip, refreshed: (
                MinerActionController._update_refreshed_row(subject, row, ip, refreshed)
            ),
            notification_requested=Mock(),
        )

        await MinerActionController.refresh_miner(subject, 8)

        subject._auth_provider.assert_called_once_with(MinerType.ANTMINER.value)
        asic.get_miner_data.assert_awaited_once_with(
            MinerType.ANTMINER,
            "10.0.0.12",
            alt_pwd="secret",
        )
        table_controller.populate_data.assert_called_once()
        populated_data, source_row = table_controller.populate_data.call_args.args
        self.assertEqual(source_row, 8)
        self.assertIs(populated_data, result.miner_data)
        self.assertEqual(populated_data.ip, "10.0.0.12")
        self.assertEqual(populated_data.mac.lower(), "aa:bb:cc:dd:ee:ff")
        self.assertIsInstance(populated_data.recv_at, int)
        subject.notification_requested.emit.assert_called_once_with(
            "Status :: Successfully refreshed 10.0.0.12 miner data.", 3000
        )

    async def test_unsupported_locate_is_skipped(self):
        run_bulk_action = AsyncMock()
        subject: Any = SimpleNamespace(
            _asic=SimpleNamespace(locate_miner=Mock()),
            run_bulk_action=run_bulk_action,
            notification_requested=Mock(),
        )

        await MinerActionController._locate_rows(subject, [4])

        awaited = run_bulk_action.await_args
        if awaited is None:
            self.fail("locate bulk action was not awaited")
        action, rows, make_coro = awaited.args
        self.assertEqual(action, "Locate")
        self.assertEqual(rows, [4])
        operation = make_coro(
            4,
            "10.0.0.13",
            MinerType.IPOLLO,
            MinerFirmware.STOCK,
            None,
        )
        self.assertIsNone(operation)
        subject._asic.locate_miner.assert_not_called()
        subject.notification_requested.emit.assert_called_once_with(
            "Status :: Skipping 10.0.0.13: Ipollo locate is not supported.",
            5000,
        )

    async def test_stop_cancels_locate_and_scheduled_tasks(self):
        loop = asyncio.get_running_loop()
        locate_task = loop.create_task(self._wait_forever())
        scheduled_task = loop.create_task(self._wait_forever())
        subject: Any = SimpleNamespace(
            _stopping=False,
            _control_popup=None,
            _locate_task=locate_task,
            _tasks={scheduled_task},
        )

        MinerActionController.stop(subject)
        await asyncio.sleep(0)

        self.assertTrue(subject._stopping)
        self.assertTrue(locate_task.cancelled())
        self.assertTrue(scheduled_task.cancelled())

    @staticmethod
    async def _wait_forever() -> None:
        await asyncio.Event().wait()

    async def test_bulk_refresh_redetects_type_and_auth_before_fetch(self):
        result = MinerDataResult(miner_data=MinerData(type=MinerType.ANTMINER))
        asic = SimpleNamespace(
            _identify_http=AsyncMock(return_value=MinerType.ANTMINER),
            get_miner_data=AsyncMock(return_value=result),
        )
        run_bulk_action = AsyncMock()
        subject: Any = SimpleNamespace(
            _asic=asic,
            _auth_provider=Mock(return_value="antminer-secret"),
            run_bulk_action=run_bulk_action,
        )

        await MinerActionController.bulk_refresh_miners(subject, [3])

        awaited = run_bulk_action.await_args
        if awaited is None:
            self.fail("bulk refresh was not awaited")
        action, rows, make_coro = awaited.args
        self.assertEqual(action, "Refresh")
        self.assertEqual(rows, [3])

        refresh_result = await make_coro(
            3,
            "10.0.0.4",
            MinerType.VNISH,
            MinerFirmware.VNISH,
            "vnish-secret",
        )

        self.assertIs(refresh_result, result)
        asic._identify_http.assert_awaited_once_with("10.0.0.4")
        subject._auth_provider.assert_called_once_with(MinerType.ANTMINER.value)
        asic.get_miner_data.assert_awaited_once_with(
            MinerType.ANTMINER,
            "10.0.0.4",
            alt_pwd="antminer-secret",
        )


class TestMinerConfiguratorController(unittest.IsolatedAsyncioTestCase):
    async def test_update_pools_uses_action_controller_bulk_engine(self):
        result = MinerResult(data={"success": True})
        asic = SimpleNamespace(update_miner_pools=AsyncMock(return_value=result))
        run_bulk_action = AsyncMock()

        def field(value):
            widget = Mock()
            widget.text.return_value = value
            return widget

        pool_widgets = SimpleNamespace(
            urls=(
                field("stratum://pool-1"),
                field("stratum://pool-2"),
                field(""),
            ),
            users=(field("account.worker"), field("backup"), field("")),
            passwords=(field("x"), field("y"), field("")),
            automatic_worker_names=Mock(),
        )
        subject: Any = SimpleNamespace(
            _asic=asic,
            _action_controller=SimpleNamespace(run_bulk_action=run_bulk_action),
            _table_controller=SimpleNamespace(miner_at=Mock()),
            _widgets=SimpleNamespace(pools=pool_widgets),
        )
        subject._table_controller.miner_at.return_value = SimpleNamespace(
            serial="ANTMINER12345",
            mac="aa:bb:cc:dd:ee:ff",
        )
        pool_widgets.automatic_worker_names.isChecked.return_value = True

        await MinerConfiguratorController._update_miner_pools(subject, [7])

        awaited = run_bulk_action.await_args
        if awaited is None:
            self.fail("pool update bulk action was not awaited")
        action, rows, make_coro = awaited.args
        self.assertEqual(action, "Update Pools")
        self.assertEqual(rows, [7])

        update_result = await make_coro(
            7,
            "10.0.0.5",
            MinerType.ANTMINER,
            MinerFirmware.STOCK,
            "secret",
        )

        self.assertIs(update_result, result)
        asic.update_miner_pools.assert_awaited_once_with(
            MinerType.ANTMINER,
            "10.0.0.5",
            ["stratum://pool-1", "stratum://pool-2", ""],
            ["account.worker.12345", "backup.12345", ""],
            ["x", "y", ""],
            alt_pwd="secret",
        )

    def test_update_firmware_rejects_invalid_image(self):
        firmware_path = Mock()
        firmware_path.text.return_value = "/tmp/invalid.bmu"
        subject: Any = SimpleNamespace(
            _table_controller=SimpleNamespace(
                selected_source_rows_for_action=Mock(return_value=[4])
            ),
            _widgets=SimpleNamespace(
                firmware=SimpleNamespace(firmware_path=firmware_path)
            ),
            _action_controller=SimpleNamespace(schedule=Mock()),
            notification_requested=Mock(),
        )
        error = InvalidFirmwareImageError("bad checksum")

        with patch(
            "ui.widgets.ipr.idtable.configurator_controller.load_bitmain_firmware",
            side_effect=error,
        ):
            MinerConfiguratorController.update_miner_firmware(subject)

        subject.notification_requested.emit.assert_called_once_with(
            "Status :: Invalid firmware image: bad checksum", 5000
        )
        subject._action_controller.schedule.assert_not_called()

    async def test_update_firmware_selects_payload_from_version_info(self):
        upload_result = MinerResult(data={"stats": "success"})
        miner_info = MinerTypeInfo(
            miner_type="Antminer S19j Pro",
            subtype="AMLOGIC",
        )
        version_info = VersionInfo(
            minertype="Antminer S19j Pro",
            system_filesystem_version="Tue Jun 22 17:45:49 CST 2021",
            system_kernel_version="Linux 4.6",
            miner_info=miner_info,
        )
        asic = SimpleNamespace(
            get_miner_version_info=AsyncMock(
                return_value=MinerResult(
                    data=("Tue Jun 22 17:45:49 CST 2021", version_info)
                )
            ),
            update_miner_firmware=AsyncMock(return_value=upload_result),
        )
        run_bulk_action = AsyncMock()
        firmware = Mock()
        firmware.source = Path("/tmp/update.bmu")
        firmware.payload_for.return_value = SimpleNamespace(
            data=b"selected payload", item=None
        )
        enforce_compatibility = Mock()
        enforce_compatibility.isChecked.return_value = True
        keep_settings = Mock()
        keep_settings.isChecked.return_value = False
        subject: Any = SimpleNamespace(
            _asic=asic,
            _action_controller=SimpleNamespace(run_bulk_action=run_bulk_action),
            _widgets=SimpleNamespace(
                firmware=SimpleNamespace(
                    enforce_compatibility=enforce_compatibility,
                    keep_settings=keep_settings,
                )
            ),
            notification_requested=Mock(),
        )

        await MinerConfiguratorController._update_miner_firmware(subject, [4], firmware)

        awaited = run_bulk_action.await_args
        if awaited is None:
            self.fail("firmware update bulk action was not awaited")
        action, rows, make_coro = awaited.args
        self.assertEqual(action, "Update Firmware")
        self.assertEqual(rows, [4])

        operation = make_coro(
            4,
            "10.0.0.9",
            MinerType.ANTMINER,
            MinerFirmware.STOCK,
            "secret",
        )
        if operation is None:
            self.fail("Antminer firmware update was skipped")
        result = await operation

        self.assertIs(result, upload_result)
        asic.get_miner_version_info.assert_awaited_once_with(
            MinerType.ANTMINER, "10.0.0.9", alt_pwd="secret"
        )
        firmware.payload_for.assert_called_once_with(
            "Antminer S19j Pro",
            "AMLOGIC",
            enforce_compatibility=True,
        )
        asic.update_miner_firmware.assert_awaited_once_with(
            MinerType.ANTMINER,
            "10.0.0.9",
            b"selected payload",
            keep_settings=False,
            alt_pwd="secret",
            filename="update.bmu",
        )

    async def test_update_legacy_firmware_uses_model_and_archive_filename(self):
        upload_result = MinerResult(data={"stats": "success"})
        miner_info = MinerTypeInfo(miner_type="Antminer L3", subtype="")
        version_info = VersionInfo(
            minertype="Antminer L3",
            system_filesystem_version="Thu Apr 27 06:49:04 CST 2017",
            system_kernel_version="Linux 3.8",
            miner_info=miner_info,
        )
        asic = SimpleNamespace(
            get_miner_version_info=AsyncMock(
                return_value=MinerResult(
                    data=("Thu Apr 27 06:49:04 CST 2017", version_info)
                )
            ),
            update_miner_firmware=AsyncMock(return_value=upload_result),
        )
        run_bulk_action = AsyncMock()
        firmware = Mock(spec=BitmainLegacyFirmwareImage)
        firmware.metadata = SimpleNamespace(
            filename="Antminer-L3-201704271449-384M.tar.gz"
        )
        firmware.payload_for.return_value = b"legacy archive"
        checkbox = Mock()
        checkbox.isChecked.return_value = True
        subject: Any = SimpleNamespace(
            _asic=asic,
            _action_controller=SimpleNamespace(run_bulk_action=run_bulk_action),
            _widgets=SimpleNamespace(
                firmware=SimpleNamespace(
                    enforce_compatibility=checkbox,
                    keep_settings=checkbox,
                )
            ),
            notification_requested=Mock(),
        )

        await MinerConfiguratorController._update_miner_firmware(subject, [4], firmware)
        awaited = run_bulk_action.await_args
        if awaited is None:
            self.fail("firmware update bulk action was not awaited")
        _, _, make_coro = awaited.args
        operation = make_coro(
            4,
            "10.0.0.3",
            MinerType.ANTMINER,
            MinerFirmware.STOCK,
            "secret",
        )
        if operation is None:
            self.fail("Antminer firmware update was skipped")

        result = await operation

        self.assertIs(result, upload_result)
        firmware.payload_for.assert_called_once_with(
            "Antminer L3", enforce_compatibility=True
        )
        asic.update_miner_firmware.assert_awaited_once_with(
            MinerType.ANTMINER,
            "10.0.0.3",
            b"legacy archive",
            keep_settings=True,
            alt_pwd="secret",
            filename="Antminer-L3-201704271449-384M.tar.gz",
        )

    async def test_update_firmware_returns_compatibility_error(self):
        miner_info = MinerTypeInfo(
            miner_type="Antminer S21",
            subtype="AMLOGIC",
        )
        version_info = VersionInfo(
            minertype="Antminer S21",
            system_filesystem_version="firmware version",
            system_kernel_version="Linux 4.6",
            miner_info=miner_info,
        )
        asic = SimpleNamespace(
            get_miner_version_info=AsyncMock(
                return_value=MinerResult(data=("firmware version", version_info))
            ),
            update_miner_firmware=AsyncMock(),
        )
        run_bulk_action = AsyncMock()
        firmware = Mock()
        compatibility_error = IncompatibleFirmwareError("not compatible")
        firmware.payload_for.side_effect = compatibility_error
        checkbox = Mock()
        checkbox.isChecked.return_value = True
        subject: Any = SimpleNamespace(
            _asic=asic,
            _action_controller=SimpleNamespace(run_bulk_action=run_bulk_action),
            _widgets=SimpleNamespace(
                firmware=SimpleNamespace(
                    enforce_compatibility=checkbox,
                    keep_settings=checkbox,
                )
            ),
            notification_requested=Mock(),
        )

        await MinerConfiguratorController._update_miner_firmware(subject, [4], firmware)
        awaited = run_bulk_action.await_args
        if awaited is None:
            self.fail("firmware update bulk action was not awaited")
        operation = awaited.args[2](
            4,
            "10.0.0.9",
            MinerType.ANTMINER,
            MinerFirmware.STOCK,
            None,
        )
        if operation is None:
            self.fail("Antminer firmware update was skipped")
        result = await operation

        self.assertIs(result.error, compatibility_error)
        asic.update_miner_firmware.assert_not_awaited()

    async def test_get_pool_populates_fields_and_writes_preset(self):
        def fields():
            return tuple(Mock() for _ in range(3))

        urls = fields()
        users = fields()
        passwords = fields()
        pools = SimpleNamespace(
            preset=Mock(),
            urls=urls,
            users=users,
            passwords=passwords,
        )
        pools.preset.currentText.return_value = "Production"
        result = SimpleNamespace(
            error=None,
            data=SimpleNamespace(
                urls=["url-1", "url-2", "url-3"],
                users=["user-1", "user-2", "user-3"],
                passwds=["pass-1", "pass-2", "pass-3"],
            ),
        )
        subject: Any = SimpleNamespace(
            _table_controller=SimpleNamespace(
                miner_target=Mock(
                    return_value=(
                        "10.0.0.20",
                        MinerType.ANTMINER,
                        MinerFirmware.STOCK,
                    )
                )
            ),
            _auth_provider=Mock(return_value="secret"),
            _asic=SimpleNamespace(get_miner_pool_conf=AsyncMock(return_value=result)),
            _widgets=SimpleNamespace(pools=pools),
            _write_pool_preset=Mock(),
            notification_requested=Mock(),
        )

        await MinerConfiguratorController._get_miner_pool(subject, 3)

        for field, value in zip(urls, result.data.urls):
            field.setText.assert_called_once_with(value)
        for field, value in zip(users, result.data.users):
            field.setText.assert_called_once_with(value)
        for field, value in zip(passwords, result.data.passwds):
            field.setText.assert_called_once_with(value)
        subject._write_pool_preset.assert_called_once_with()
        subject.notification_requested.emit.assert_called_once_with(
            "Status :: Updated Production preset from 10.0.0.20.", 3000
        )

    def test_password_validation_rejects_mismatched_fields(self):
        new = Mock()
        confirm = Mock()
        new.text.return_value = "new-password"
        confirm.text.return_value = "different-password"
        subject: Any = SimpleNamespace(
            _widgets=SimpleNamespace(
                passwords=SimpleNamespace(new=new, confirm=confirm)
            ),
            notification_requested=Mock(),
        )

        valid = MinerConfiguratorController.validate_password_fields(subject)

        self.assertFalse(valid)
        subject.notification_requested.emit.assert_called_once_with(
            "Status :: Failed action: Password fields do not match", 5000
        )

    async def test_update_pools_schedules_only_first_ten_checked_miners(self):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            app = QApplication.instance() or QApplication([])
        if not isinstance(app, QApplication):
            self.skipTest("a QCoreApplication already owns the Qt process")
        deps = Mock()
        controller = MinerConfiguratorController(QWidget(), Mock(), deps)
        notify = Mock()
        controller.notification_requested.connect(notify)
        for count in (2, 10, 12):
            with self.subTest(count=count):
                rows = list(range(1, count * 2, 2))
                with patch.object(
                    controller, "_update_miner_pools", new_callable=AsyncMock
                ) as update:
                    controller.update_miner_pools(rows)
                    await deps.action_controller.schedule.call_args.args[0]
                    update.assert_awaited_once_with(rows[:10])
                self.assertEqual(notify.call_count, int(count > 10))


if __name__ == "__main__":
    unittest.main()
