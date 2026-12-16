# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

import asyncio
import logging
import re
import time
from collections.abc import Awaitable, Callable, Coroutine
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict
from PySide6.QtCore import QObject, QPersistentModelIndex, Signal
from PySide6.QtWidgets import QDialog, QToolButton, QWidget

from mod.ipr_asic import ASICClient, MinerDataResult, MinerResult
from mod.ipr_asic.data import MinerFirmware, MinerType
from mod.ipr_asic.errors import (
    APIInvalidResponse,
    UnknownClientError,
    UnsupportedOperationError,
)
from mod.ipr_asic.schemas.models import ContentResponse
from utils import get_miner_log_dir

from ..message import IPRMessage
from .controller import IPRTableController
from .controlpopup import ACTIONS, DOWNLOAD_LOGS_HINT, MinerControlPopup
from .logdownload import MinerLogDownloadDialog

logger = logging.getLogger(__name__)

AuthProvider = Callable[[MinerType], str | None]
ActionCoroutine = Callable[
    [int, str, MinerType, MinerFirmware, str | None],
    Awaitable[MinerResult] | None,
]
ActionSuccess = Callable[[int, str, MinerResult], None]
ConfirmedAction = Callable[[list[int]], Coroutine[object, object, None]]

_CONTROL_ACTIONS = {"start", "stop", "restart", "reboot"}


class MinerActionDependencies(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid", arbitrary_types_allowed=True
    )

    table_controller: IPRTableController
    asic: ASICClient
    auth_provider: AuthProvider
    bulk_control_button: QToolButton
    locate_duration_ms: int


class MinerActionController(QObject):
    """Coordinates miner control, firmware, refresh, and locate operations."""

    notification_requested: Signal = Signal(str, int)

    def __init__(
        self,
        parent: QWidget,
        dependencies: MinerActionDependencies,
    ) -> None:
        super().__init__(parent)
        self._window: QWidget = parent
        self._table_controller: IPRTableController = dependencies.table_controller
        self._asic: ASICClient = dependencies.asic
        self._auth_provider: AuthProvider = dependencies.auth_provider
        self._bulk_control_button: QToolButton = dependencies.bulk_control_button
        self._locate_duration_ms: int = dependencies.locate_duration_ms
        self._locate_task: asyncio.Task[None] | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._control_popup: MinerControlPopup | None = None
        self._log_dialog: MinerLogDownloadDialog | None = None
        self._stopping: bool = False
        self._table_controller.action_scope_changed.connect(self._update_popup_actions)

    def set_locate_duration_ms(self, duration_ms: int) -> None:
        self._locate_duration_ms = duration_ms

    def enabled_actions(self, *, selected_only: bool = False) -> set[str]:
        """Preview actions without announcing a request via action_target_rows()."""
        checked, _, visible = self._table_controller.action_scope_counts()
        if not checked and (selected_only or not visible):
            return set()
        return {key for key, _, _ in ACTIONS if key != "download_logs" or checked == 1}

    def open_bulk_control(self, *_args: object) -> None:
        if self._control_popup is not None:
            self._control_popup.close()
        popup = MinerControlPopup(self._window, enabled_actions=self.enabled_actions())
        popup.action_selected.connect(self.request_control)
        popup.destroyed.connect(lambda: self._clear_control_popup(popup))
        self._control_popup = popup
        button = self._bulk_control_button
        popup.show_at(button.mapToGlobal(button.rect().bottomLeft()))

    def _update_popup_actions(self) -> None:
        if self._control_popup is not None and self._control_popup.isVisible():
            self._control_popup.set_enabled_actions(self.enabled_actions())

    def _clear_control_popup(self, popup: MinerControlPopup) -> None:
        if self._control_popup is popup:
            self._control_popup = None

    def request_control(self, key: str, *, selected_only: bool = False) -> None:
        """Request a toolbar action, or a checked-only command from a menu."""
        if selected_only or key == "download_logs":
            rows = self._table_controller.checked_source_rows()
            if not rows and key != "download_logs":
                self.notification_requested.emit("Status :: No miners checked.", 5000)
                return
            self.dispatch_bulk_control(key, rows)
        else:
            self._table_controller.request_bulk_action(key)

    def dispatch_bulk_control(self, key: str, rows: list[int]) -> None:
        if key == "download_logs":
            if len(rows) == 1 and rows == self._table_controller.checked_source_rows():
                self.schedule(self.select_miner_logs(rows[0]))
            else:
                self.notification_requested.emit(
                    f"Status :: {DOWNLOAD_LOGS_HINT}", 5000
                )
            return
        if not rows:
            return
        single = rows[0] if len(rows) == 1 else None
        if key in ("reset_firmware", "rollback_firmware"):
            self.confirm_action(key, rows)
            return
        if key == "refresh":
            operation = (
                self.refresh_miner(single)
                if single is not None
                else self.bulk_refresh_miners(rows)
            )
        elif key == "locate":
            operation = (
                self.locate_miner(single)
                if single is not None
                else self.bulk_locate_miners(rows)
            )
        elif key == "get_miner_log":
            operation = (
                self.save_miner_logs(single)
                if single is not None
                else self.bulk_save_miner_logs(rows)
            )
        elif key in _CONTROL_ACTIONS:
            operation = (
                self.control_miner(single, key)
                if single is not None
                else self.bulk_control_miners(key, rows)
            )
        else:
            logger.warning(f"dispatch_bulk_control : unknown action '{key}'.")
            return
        self.schedule(operation)

    def schedule(self, coroutine: Coroutine[Any, Any, None]) -> None:
        if self._stopping:
            coroutine.close()
            return
        task = asyncio.ensure_future(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._on_task_done)

    def _on_task_done(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            logger.error(
                f"miner action task failed: {error!s}",
                exc_info=(type(error), error, error.__traceback__),
            )

    async def control_miner(self, source_row: int, key: str) -> None:
        if key not in _CONTROL_ACTIONS:
            logger.warning(f"control_miner : unknown action '{key}'.")
            return
        ip_addr, miner_type, _ = self._table_controller.miner_target(source_row)
        logger.info(f"control_miner : '{key}' requested for {ip_addr}.")
        alt_pwd = self._auth_provider(miner_type)
        operation = getattr(self._asic, f"{key}_miner")
        result: MinerResult = await operation(miner_type, ip_addr, alt_pwd=alt_pwd)
        if result.error:
            logger.error(f"control_miner : {key} failed for {ip_addr}: {result.error}")
            self.notification_requested.emit(
                f"Status :: Failed to {key} {ip_addr}: {result.error!s}",
                5000,
            )
            return
        self.notification_requested.emit(
            f"Status :: Successfully completed {key} for {ip_addr}.",
            3000,
        )

    async def bulk_control_miners(self, key: str, rows: list[int]) -> None:
        if key not in _CONTROL_ACTIONS:
            logger.warning(f"bulk_control_miners : unknown action '{key}'.")
            return
        operation = getattr(self._asic, f"{key}_miner")

        def make_coro(
            _row: int,
            ip_addr: str,
            miner_type: MinerType,
            _firmware: MinerFirmware,
            alt_pwd: str | None,
        ) -> Awaitable[MinerResult]:
            return operation(miner_type, ip_addr, alt_pwd=alt_pwd)

        await self.run_bulk_action(key.capitalize(), rows, make_coro)

    def reset_miner_firmware(self, *_args: object) -> None:
        self.request_control("reset_firmware", selected_only=True)

    def rollback_miner_firmware(self, *_args: object) -> None:
        self.request_control("rollback_firmware", selected_only=True)

    async def _reset_miner_firmware(self, rows: list[int]) -> None:
        def make_coro(
            _row: int,
            ip_addr: str,
            miner_type: MinerType,
            _firmware: MinerFirmware,
            alt_pwd: str | None,
        ) -> Awaitable[MinerResult] | None:
            if miner_type in (
                MinerType.HAMMER,
                MinerType.HIVEGPU,
                MinerType.IBELINK,
            ):
                logger.error(
                    f"reset_firmware : {miner_type.value} is currently not supported."
                )
                unsupported_message = f"Status :: Skipping {ip_addr}: {miner_type.value.capitalize()} reset firmware is not supported."
                self.notification_requested.emit(unsupported_message, 5000)
                return None
            return self._asic.reset_miner_firmware(miner_type, ip_addr, alt_pwd=alt_pwd)

        await self.run_bulk_action("Reset Firmware", rows, make_coro)

    async def _rollback_miner_firmware(self, rows: list[int]) -> None:
        def make_coro(
            _row: int,
            ip_addr: str,
            miner_type: MinerType,
            _firmware: MinerFirmware,
            alt_pwd: str | None,
        ) -> Awaitable[MinerResult] | None:
            if miner_type not in (MinerType.VNISH, MinerType.LUX_OS):
                logger.error(
                    f"rollback_firmware : {miner_type.value} is currently not supported."
                )
                unsupported_message = f"Status :: Skipping {ip_addr}: {miner_type.value.capitalize()} rollback firmware is not supported."
                self.notification_requested.emit(unsupported_message, 5000)
                return None
            return self._asic.rollback_miner_firmware(
                miner_type, ip_addr, alt_pwd=alt_pwd
            )

        await self.run_bulk_action("Rollback Firmware", rows, make_coro)

    def confirm_action(self, key: str, rows: list[int]) -> None:
        if key == "reset_firmware":
            self._confirm_action(
                rows,
                title="Confirm Miner Firmware Reset",
                message=f"Reset firmware for selected {len(rows)} miner(s)?",
                action_text="Reset Firmware",
                operation=self._reset_miner_firmware,
            )
        elif key == "rollback_firmware":
            self._confirm_action(
                rows,
                title="Confirm Miner Firmware Rollback",
                message=(
                    "Rollback firmware back to stock firmware for selected "
                    f"{len(rows)} miner(s)?"
                ),
                action_text="Rollback",
                operation=self._rollback_miner_firmware,
            )
        else:
            logger.warning(f"confirm_action : unknown action '{key}'.")

    def _confirm_action(
        self,
        rows: list[int],
        *,
        title: str,
        message: str,
        action_text: str,
        operation: ConfirmedAction,
    ) -> None:
        # A modal dialog runs a nested event loop. A reset can reuse every row
        # number for different miners, but invalidates these source indices.
        model = self._table_controller.model
        targets = [QPersistentModelIndex(model.index(row, 0)) for row in rows]
        confirm = IPRMessage(
            self._window,
            title,
            message,
            action_text=action_text,
        )
        if confirm.exec() != QDialog.DialogCode.Accepted:
            return
        if not all(target.isValid() for target in targets):
            self.notification_requested.emit(
                "Status :: Miner targets changed; action cancelled. Select the targets again.",
                5000,
            )
            return
        self.schedule(operation([target.row() for target in targets]))

    async def run_bulk_action(
        self,
        action: str,
        rows: list[int],
        coroutine_factory: ActionCoroutine,
        *,
        on_success: ActionSuccess | None = None,
    ) -> None:
        ips: list[str] = []
        task_rows: list[int] = []
        operations: list[Awaitable[MinerResult]] = []
        for row in rows:
            ip_addr, miner_type, firmware = self._table_controller.miner_target(row)
            alt_pwd = self._auth_provider(miner_type)
            operation = coroutine_factory(row, ip_addr, miner_type, firmware, alt_pwd)
            if operation is None:
                continue
            ips.append(ip_addr)
            task_rows.append(row)
            operations.append(operation)
        if not operations:
            return

        if action == "Locate":
            self.notification_requested.emit(
                f"Status :: {action} started for {self._locate_duration_ms / 1000}s.",
                self._locate_duration_ms,
            )
        results = await asyncio.gather(*operations, return_exceptions=True)
        if self._stopping:
            return

        passed: list[str] = []
        failed: list[str] = []
        for row, ip_addr, result in zip(task_rows, ips, results):
            if isinstance(result, BaseException) or result.error is not None:
                error = result if isinstance(result, BaseException) else result.error
                logger.error(f"{action} : {ip_addr} : {error!s}")
                failed.append(ip_addr)
                continue
            if on_success is not None:
                on_success(row, ip_addr, result)
            passed.append(ip_addr)

        logger.info(
            f"status for action '{action}': passed - {passed}, failed - {failed}"
        )
        if failed:
            self.notification_requested.emit(
                f"Status :: {action} failed for {failed}.", 5000
            )
            return
        self.notification_requested.emit(
            f"Status :: {action} succeeded for {len(passed)} miners.", 3000
        )

    @staticmethod
    def _safe_filename_component(value: str) -> str:
        return re.sub(r"[^A-Za-z0-9._-]", "_", value).strip("._") or "miner"

    @staticmethod
    def _content_suffix(content: ContentResponse, default: str) -> str:
        if content.filename:
            remote_name = content.filename.replace("\\", "/").rsplit("/", 1)[-1]
            suffix = "".join(Path(remote_name).suffixes)
            if suffix:
                return suffix
        return {
            "application/gzip": ".tgz",
            "application/x-tar": ".tar",
            "application/zip": ".zip",
            "text/plain": ".log",
        }.get(content.content_type or "", default)

    async def _save_log_content(
        self,
        ip_addr: str,
        content: ContentResponse,
        *,
        default_suffix: str,
    ) -> Path:
        directory = get_miner_log_dir()
        await asyncio.to_thread(directory.mkdir, parents=True, exist_ok=True)
        safe_ip = self._safe_filename_component(ip_addr)
        timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H%M%S_%f")
        suffix = self._content_suffix(content, default_suffix)
        if content.filename:
            remote_name = content.filename.replace("\\", "/").rsplit("/", 1)[-1]
            safe_remote_name = self._safe_filename_component(remote_name)
            if not Path(safe_remote_name).suffixes:
                safe_remote_name += suffix
            output_name = f"{safe_ip}_{timestamp}_{safe_remote_name}"
        else:
            output_name = f"{safe_ip}_{timestamp}{suffix}"
        file_path = directory / output_name
        payload = content.raw or content.text.encode("utf-8")
        await asyncio.to_thread(file_path.write_bytes, payload)
        return file_path

    async def _save_miner_log(
        self,
        ip_addr: str,
        miner_type: MinerType,
        alt_pwd: str | None,
    ) -> MinerResult:
        if miner_type in (
            MinerType.IPOLLO,
            MinerType.HIVEGPU,
            MinerType.HAMMER,
            MinerType.LUX_OS,
        ):
            error = UnsupportedOperationError(
                f"{miner_type.value.capitalize()} get_miner_log is not supported"
            )
            logger.error(f"get_miner_log: {error!s}.")
            return MinerResult(error=error)

        result = await self._asic.get_miner_log(miner_type, ip_addr, alt_pwd=alt_pwd)
        if result.error is not None:
            return result
        if not isinstance(result.data, ContentResponse):
            return MinerResult(error=APIInvalidResponse("Expected miner log content"))
        try:
            result.data = await self._save_log_content(
                ip_addr, result.data, default_suffix=".log"
            )
        except OSError as e:
            result.error = e
        return result

    async def save_miner_logs(self, source_row: int) -> None:
        ip_addr, miner_type, _ = self._table_controller.miner_target(source_row)
        alt_pwd = self._auth_provider(miner_type)
        result = await self._save_miner_log(ip_addr, miner_type, alt_pwd)
        if result.error is not None:
            logger.error(f"get_miner_log: failed for {ip_addr}: {result.error!s}")
            self.notification_requested.emit(
                f"Status :: Failed to save miner logs for {ip_addr}: {result.error!s}",
                5000,
            )
            return
        if not isinstance(result.data, Path):
            self.notification_requested.emit(
                f"Status :: Invalid miner log response from {ip_addr}.", 5000
            )
            return
        self.notification_requested.emit(
            f"Status :: Miner logs for {ip_addr} saved to {result.data}.", 5000
        )

    async def bulk_save_miner_logs(self, rows: list[int]) -> None:
        def make_coro(
            _row: int,
            ip_addr: str,
            miner_type: MinerType,
            _firmware: MinerFirmware,
            alt_pwd: str | None,
        ) -> Awaitable[MinerResult]:
            return self._save_miner_log(ip_addr, miner_type, alt_pwd)

        await self.run_bulk_action("Get Miner Log", rows, make_coro)

    async def select_miner_logs(self, source_row: int) -> None:
        ip_addr, miner_type, _ = self._table_controller.miner_target(source_row)
        alt_pwd = self._auth_provider(miner_type)
        result = await self._asic.get_log_list(miner_type, ip_addr, alt_pwd=alt_pwd)
        if isinstance(result.error, UnsupportedOperationError):
            await self.download_miner_logs(source_row)
            return
        if result.error is not None:
            self.notification_requested.emit(
                f"Status :: Failed to list logs for {ip_addr}: {result.error!s}",
                5000,
            )
            return

        logs = [str(log) for log in result.data or [] if str(log)]
        if not logs:
            self.notification_requested.emit(
                f"Status :: No stored logs found for {ip_addr}.", 5000
            )
            return
        match miner_type:
            case MinerType.ANTMINER:
                logs.sort(key=lambda x: datetime.strptime(x, "/%Y-%m/%d"))
            case _:
                pass
        dialog = MinerLogDownloadDialog(
            ip_addr,
            logs,
            self._window,
            allow_multiple=miner_type == MinerType.ANTMINER,
        )
        dialog.download_requested.connect(
            lambda selected, row=source_row: self.schedule(
                self.download_miner_logs(row, selected)
            )
        )
        dialog.destroyed.connect(self._clear_log_dialog)
        self._log_dialog = dialog
        dialog.open()

    def _clear_log_dialog(self, *_args: object) -> None:
        self._log_dialog = None

    async def download_miner_logs(
        self, source_row: int, selected_logs: list[str] | None = None
    ) -> None:
        ip_addr, miner_type, _ = self._table_controller.miner_target(source_row)
        alt_pwd = self._auth_provider(miner_type)
        if miner_type not in (
            MinerType.ANTMINER,
            MinerType.ELPHAPEX,
            MinerType.VOLCMINER,
            MinerType.WHATSMINER,
        ):
            logger.error(
                f"download_logs: {miner_type.value} is currently not supported."
            )
            self.notification_requested.emit(
                f"Status :: Failed to download logs for {ip_addr}: "
                f"{miner_type.value.capitalize()} download_logs is not supported.",
                5000,
            )
            return
        self.notification_requested.emit(
            f"Status :: Preparing log download for {ip_addr}.", 5000
        )
        result = await self._asic.download_logs(
            miner_type,
            ip_addr,
            alt_pwd=alt_pwd,
            log_list=selected_logs,
        )
        if result.error is not None:
            self.notification_requested.emit(
                f"Status :: Failed to download logs for {ip_addr}: {result.error!s}",
                5000,
            )
            return
        if not isinstance(result.data, ContentResponse):
            self.notification_requested.emit(
                f"Status :: Invalid log download response from {ip_addr}.", 5000
            )
            return
        if not result.data.raw and not result.data.text:
            self.notification_requested.emit(
                f"Status :: {ip_addr} returned an empty log download.", 5000
            )
            return

        try:
            file_path = await self._save_log_content(
                ip_addr, result.data, default_suffix=".bin"
            )
        except OSError as e:
            self.notification_requested.emit(
                f"Status :: Failed to save logs for {ip_addr}: {e!s}", 5000
            )
            return
        self.notification_requested.emit(
            f"Status :: Logs for {ip_addr} saved to {file_path}.", 5000
        )

    async def _locate_rows(self, rows: list[int]) -> None:
        def make_coro(
            _row: int,
            ip_addr: str,
            miner_type: MinerType,
            _firmware: MinerFirmware,
            alt_pwd: str | None,
        ) -> Awaitable[MinerResult] | None:
            if miner_type in (
                MinerType.VOLCMINER,
                MinerType.HIVEGPU,
                MinerType.IPOLLO,
                MinerType.IBELINK,
            ):
                logger.error(f"locate : {miner_type.value} is currently not supported.")
                self.notification_requested.emit(
                    f"Status :: Skipping {ip_addr}: "
                    f"{miner_type.value.capitalize()} locate is not supported.",
                    5000,
                )
                return None
            return self._asic.locate_miner(miner_type, ip_addr, alt_pwd=alt_pwd)

        await self.run_bulk_action("Locate", rows, make_coro)

    async def _start_locate(self, rows: list[int]) -> None:
        if not rows:
            return
        if self._locate_task and not self._locate_task.done():
            self._locate_task.cancel()
            try:
                await self._locate_task
            except asyncio.CancelledError:
                pass
        self._locate_task = asyncio.ensure_future(self._locate_rows(rows))
        try:
            await self._locate_task
        except asyncio.CancelledError:
            return
        finally:
            self._locate_task = None

    async def locate_miner(self, source_row: int) -> None:
        await self._start_locate([source_row])

    async def bulk_locate_miners(self, rows: list[int]) -> None:
        await self._start_locate(rows)

    async def refresh_miner(self, source_row: int) -> None:
        ip_addr, miner_type, _ = self._table_controller.miner_target(source_row)
        logger.info(f"refresh_miner : refresh miner {ip_addr}.")
        updated_type = await self._asic._identify_http(ip_addr)
        if updated_type is not None and updated_type != miner_type:
            miner_type = updated_type
        alt_pwd = self._auth_provider(miner_type)
        result = await self._asic.get_miner_data(miner_type, ip_addr, alt_pwd=alt_pwd)
        if isinstance(result.error, UnknownClientError):
            logger.error(f"refresh_miner : {result.error!s}")
            self.notification_requested.emit(
                f"Status :: Failed action: {result.error!s}", 5000
            )
            return
        if result.error:
            self.notification_requested.emit(
                f"Status :: Failed to get complete miner data {ip_addr}: "
                f"{result.error!s}",
                5000,
            )
            return
        self._update_refreshed_row(source_row, ip_addr, result)
        self.notification_requested.emit(
            f"Status :: Successfully refreshed {ip_addr} miner data.", 3000
        )

    async def bulk_refresh_miners(self, rows: list[int]) -> None:
        async def make_coro(
            _row: int,
            ip_addr: str,
            miner_type: MinerType,
            _firmware: MinerFirmware,
            alt_pwd: str | None,
        ) -> MinerResult:
            updated_type = await self._asic._identify_http(ip_addr)
            if updated_type is not None and updated_type != miner_type:
                miner_type = updated_type
                alt_pwd = self._auth_provider(miner_type)
            return await self._asic.get_miner_data(
                miner_type,
                ip_addr,
                alt_pwd=alt_pwd,
            )

        def on_success(row: int, ip_addr: str, result: MinerResult) -> None:
            self._update_refreshed_row(row, ip_addr, result)

        await self.run_bulk_action("Refresh", rows, make_coro, on_success=on_success)

    def _update_refreshed_row(
        self, source_row: int, ip_addr: str, result: MinerResult
    ) -> None:
        if not isinstance(result, MinerDataResult):
            raise TypeError("Expected MinerDataResult when refreshing miner data")
        miner_data = result.miner_data
        miner_data.recv_at = int(time.time())
        miner_data.ip = ip_addr
        self._table_controller.populate_data(miner_data, source_row)

    def stop(self) -> None:
        self._stopping = True
        if self._control_popup is not None:
            self._control_popup.close()
            self._control_popup = None
        log_dialog = getattr(self, "_log_dialog", None)
        if log_dialog is not None:
            log_dialog.close()
            self._log_dialog = None
        if self._locate_task is not None and not self._locate_task.done():
            self._locate_task.cancel()
        for task in tuple(self._tasks):
            task.cancel()
