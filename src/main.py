#!/usr/bin/env python3
#
# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

# nuitka-project: --lto=no
# nuitka-project: --jobs=4
# nuitka-project: --static-libpython=no
# nuitka-project: --no-prefer-source-code
# nuitka-project: --enable-plugin=pyside6
# nuitka-project: --nofollow-import-to="*.tests"
# nuitka-project: --nofollow-import-to="*.distutils"
# nuitka-project: --nofollow-import-to="distutils"
# nuitka-project: --nofollow-import-to="unittest"
# nuitka-project: --nofollow-import-to="pydoc"
# nuitka-project: --nofollow-import-to="tkinter"
# nuitka-project: --nofollow-import-to="test"
# nuitka-project: --nofollow-import-to="pydantic.mypy"
# nuitka-project: --nofollow-import-to="pydantic.v1"
# nuitka-project: --nofollow-import-to="passlib.handlers.sha2_crypt"
# nuitka-project: --noinclude-dlls=*.cpp.o
# nuitka-project: --noinclude-dlls=*.qsb
# nuitka-project: --noinclude-qt-translations
# nuitka-project: --no-prefer-source-code
# nuitka-project: --include-package=passlib.handlers.md5_crypt
# nuitka-project: --include-data-files=src/ui/theme.qss=ui/theme.qss
# nuitka-project: --remove-output


import asyncio
import logging
import logging.handlers
import os
import signal
import sys
import traceback
from json.decoder import JSONDecodeError
from pathlib import Path
from types import TracebackType

from pydantic import ValidationError
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QMessageBox,
)
from qasync import QEventLoop

from config import IPRConfig
from ipr import IPR
from utils import (
    IPR_METADATA,
    IPR_THEME,
    MAX_ROTATE_LOG_FILES,
    flush_log,
    get_log_dir,
    get_log_file,
)

# logger
logger = logging.getLogger(__name__)

# windows taskbar
try:
    from ctypes import windll

    myappid = "bitcap.ipr.ipreporter"
    windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
except ImportError:
    pass


class Main:
    def __init__(self, argv: list[str] | None = None):
        self.args: list[str] = []
        if argv is not None:
            self.args = argv
        self.config: IPRConfig = IPRConfig()
        self.log_path: Path = get_log_file()
        self._init_logger()
        self._handling_exception: bool = False
        self._sigint_pending: bool = False
        self.exit_code: int = 0
        self.ipc_server: QLocalServer
        self._signal_timer: QTimer
        self.app: QApplication = QApplication(self.args)
        # run the asyncio loop as the Qt event loop (qasync) so the async
        # ipr_asic clients can be awaited directly from Qt slots.
        self.event_loop: QEventLoop = QEventLoop(self.app)
        asyncio.set_event_loop(self.event_loop)

        font = QFont()
        font.setPointSize(10)
        self.app.setFont(font)
        with open(IPR_THEME) as theme:
            self.app.setStyleSheet(theme.read())

        self.app.setWindowIcon(QIcon(":rc/img/BitCapIPR_BLK-02_Square.png"))
        self.app.setStyle("Fusion")
        self.app.aboutToQuit.connect(self._close_app)

        self._ipr_entry()

    def _init_conf(self) -> bool:
        try:
            self.config.read()
            self.config.write()
        except (JSONDecodeError, ValidationError) as exc:
            logger.critical("init_conf : failed to read/validate configuration file.")
            logger.critical(f"init_conf : {exc}")
            error_action = QMessageBox.critical(
                None,
                "BitCapIPR - Critical error",
                f"Failed to read existing configuration file!\n{exc.__repr__()}\nPlease fix the configuration file or restore defaults to continue.",
                buttons=QMessageBox.StandardButton.Open
                | QMessageBox.StandardButton.RestoreDefaults
                | QMessageBox.StandardButton.Ok,
            )
            match error_action:
                case QMessageBox.StandardButton.Open:
                    _ = QDesktopServices.openUrl(
                        QUrl.fromLocalFile(self.config.config_path.resolve())
                    )
                case QMessageBox.StandardButton.RestoreDefaults:
                    self.config.write_default()
                    logger.info(
                        "init_conf : restored default configuration; continuing startup."
                    )
                    return True
                case _:
                    pass
            return False
        return True

    def _init_logger(self) -> None:
        os.makedirs(get_log_dir(), exist_ok=True)
        logging.basicConfig(
            format="%(asctime)s - %(levelname)s - %(name)s:%(message)s",
            datefmt="%m/%d/%Y %I:%M:%S%p",
            level=logging.INFO,
            handlers=[logging.FileHandler(self.log_path.as_posix())],
            force=True,
        )
        logger.info("init_logger : initialized file logging.")

    def _init_log_handler(self) -> None:
        max_log_size_kb = self.config.logs.max_log_size * 1000
        rfh = logging.handlers.RotatingFileHandler(
            self.log_path.as_posix(), maxBytes=max_log_size_kb, backupCount=1
        )
        match self.config.logs.on_max_log_size:
            case 0:  # flush

                def namer(name: str):
                    return name

                def rotator(*_):
                    # override rotator to flush log instead.
                    flush_log()

                rfh.rotator = rotator
                rfh.namer = namer
            case 1:  # rotate
                rfh.backupCount = MAX_ROTATE_LOG_FILES
            case _:
                pass

        logging.basicConfig(
            format="%(asctime)s - %(levelname)s - %(name)s:%(message)s",
            datefmt="%m/%d/%Y %I:%M:%S%p",
            level=logging.INFO,
            handlers=[rfh],
            force=True,
        )
        logger.info("init_log_handler : init finished.")

        logger.manager.root.setLevel(self.config.logs.log_level)
        logger.info(f"init_logger : set logger to level {self.config.logs.log_level}.")

    def _ipr_entry(self) -> None:
        app_key = IPR_METADATA["appname"]
        # check for existing instance
        conn = QLocalSocket()
        conn.connectToServer(app_key)
        if conn.waitForConnected(500):
            # an instance is already running, exit this instance
            conn.disconnectFromServer()
            conn.deleteLater()
            sys.exit(0)
        conn.deleteLater()
        # clean up any stale socket file left by a previous crash
        _ = QLocalServer.removeServer(app_key)

        self.ipc_server = QLocalServer(self.app)
        if not self.ipc_server.listen(app_key):
            logger.critical("launch_app : failed to listen on local IPC server")
            logger.error(f"launch_app : {self.ipc_server.errorString()}")
            self.app.exit(1)
        self.ipc_server.newConnection.connect(self._handle_ipc_connection)

        # initialize app
        if not self._init_conf():
            return
        self._init_log_handler()
        logger.debug(f"launch_app : bitcap-ipr v{IPR_METADATA['appversion']}")
        logger.info("launch_app : start app.")

        self.main_window: IPR = IPR(stored=self.config)
        self.main_window.show()

        sys.excepthook = self._exc_hook
        self._init_signal_handler()
        with self.event_loop:
            self.exit_code = self.event_loop.run_forever()

    def _init_signal_handler(self) -> None:
        _ = signal.signal(signal.SIGINT, self._handle_sigint)

        # Qt can otherwise keep Python from dispatching SIGINT until another
        # UI event occurs. This timer regularly returns control to Python.
        self._signal_timer = QTimer(self.app)
        _ = self._signal_timer.timeout.connect(self._process_signals)
        self._signal_timer.start(200)

    def _handle_sigint(self, _signum: int, _frame: object | None) -> None:
        # A signal can interrupt a Python Qt callback while its receiver is in use.
        self._sigint_pending = True

    def _process_signals(self) -> None:
        if not self._sigint_pending:
            return
        self._signal_timer.stop()
        self._sigint_pending = False

        logger.info("received SIGINT; closing application.")
        try:
            self.main_window.quit()
        finally:
            self.app.quit()

    def _handle_ipc_connection(self):
        conn = self.ipc_server.nextPendingConnection()
        try:
            self.main_window.show_window()
        except AttributeError:
            pass
        conn.disconnectFromServer()
        conn.deleteLater()

    def _close_app(self):
        logger.info(" close_app : clean up")
        if self.ipc_server.isListening():
            self.ipc_server.close()
            if QLocalServer.removeServer(IPR_METADATA["appname"]):
                logger.info(" close local ipc server.")
        logger.info(" done.")
        for handler in logger.root.handlers:
            handler.close()
            logger.root.removeHandler(handler)

    def _exc_hook(
        self,
        exc_type: type[BaseException],
        exc_value: BaseException,
        exc_tb: TracebackType | None,
    ):
        # Prevent an error raised during fatal-error cleanup from recursively
        # entering this hook after Qt has started deleting child objects.
        if self._handling_exception:
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            self.app.exit(1)
            return
        self._handling_exception = True

        tb = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logger.critical("exception_hook : exception caught!")
        logger.critical(f"exception_hook : {tb}")
        logger.info("exception_hook : store any unsaved data.")
        if (
            self.main_window.menu_bar.actionEnableIDTable.isChecked()
            and self.main_window.table_controller.has_rows()
        ):
            logger.info("exception_hook: export current table.")
            self.main_window.table_controller.export_all_table()

        # Keep the window and its actions alive until all error handling that
        # reads them has completed. Closing it first can delete its C++ objects.
        response = QMessageBox.critical(
            None,
            "BitCap IPR - Critical Error",
            f"Application has encountered an error!\nSee output log at {self.log_path.resolve()}.",
            buttons=QMessageBox.StandardButton.Open | QMessageBox.StandardButton.Ok,
        )
        if response == QMessageBox.StandardButton.Open:
            _ = QDesktopServices.openUrl(QUrl.fromLocalFile(self.log_path.resolve()))

        self.main_window.quit()
        self.app.exit(1)


if __name__ == "__main__":
    sys.exit(Main(sys.argv).exit_code)
