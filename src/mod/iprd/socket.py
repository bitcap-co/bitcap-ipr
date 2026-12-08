# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

import logging
import time
from typing import ClassVar, override

from pydantic import ValidationError
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QAbstractSocket, QHostAddress, QTcpSocket

from .bindings import (
    IPRD_CMD_STATUS,
    ManagerStatus,
    TCPCommand,
    TCPResponse,
)

logger = logging.getLogger(__name__)


class IPRDSocket(QObject):
    """
    TCP socket handler for IPR Daemon.
    Facilitates sending commands to a running IPR Daemon instance over TCP.

    Args:
        parent (QObject | None): Optional parent object.

    Signals:
        error (str): emits error string on command or socket error.
    """

    # signals
    error: Signal = Signal(str)

    _timeout_ms: ClassVar[int] = 5000

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)

        self.ip: QHostAddress = QHostAddress("127.0.0.1")
        self.port: int = 7788

        self.sock: QTcpSocket = QTcpSocket(self)
        _ = self.sock.errorOccurred.connect(self.emit_error)

    @override
    def __repr__(self, /) -> str:
        return f"{self.__class__.__name__}[{self.ip.toString()}:{self.port}]"

    def set_socket_addr(self, ip: str = "127.0.0.1", port: int = 7788) -> bool:
        """Sets host IP and port for the IPRD TCP socket connection.
        Returns False on invalid address/port."""

        host_addr = QHostAddress(ip)
        if host_addr.isNull():
            logger.error(
                f"{self!r} : failed to set socket address! IP address ({ip}) is invalid."
            )
            return False
        if port < 1 or port > 65535:
            logger.error(
                f"{self!r} : failed to set socket address! Port ({port}) is invalid."
            )
            return False
        self.ip = host_addr
        self.port = port
        return True

    def _remaining_timeout(self, started_at: float) -> int:
        elapsed_ms = int((time.monotonic() - started_at) * 1000)
        return max(0, self._timeout_ms - elapsed_ms)

    def _send_command(self, command: TCPCommand) -> TCPResponse | None:
        self.close()
        started_at = time.monotonic()
        self.sock.connectToHost(self.ip, self.port)
        if not self.sock.waitForConnected(self._timeout_ms):
            self.close()
            return None

        try:
            payload = command.model_dump_json(by_alias=True, exclude_none=True) + "\n"
            if self.sock.write(payload.encode()) == -1:
                self._emit_command_error("Failed to write command.")
                return None

            remaining = self._remaining_timeout(started_at)
            if remaining <= 0 or not self.sock.waitForBytesWritten(remaining):
                self._emit_command_error("Timed out writing command.")
                return None

            while not self.sock.canReadLine():
                remaining = self._remaining_timeout(started_at)
                if remaining <= 0 or not self.sock.waitForReadyRead(remaining):
                    self._emit_command_error("Timed out reading command response.")
                    return None

            try:
                response_data = self.sock.readLine().toStdString()
                return TCPResponse.model_validate_json(response_data)
            except (ValidationError, ValueError, UnicodeDecodeError) as exc:
                self._emit_command_error(f"Invalid command response: {exc}")
                return None
        finally:
            self.close()

    def send_command(self, command: TCPCommand) -> TCPResponse | None:
        """Sends a command over the IPRD TCP socket."""
        return self._send_command(command)

    def status(self) -> ManagerStatus | None:
        """Sends 'iprd_status' command to the IPRD TCP socket and returns the response."""
        response = self.send_command(TCPCommand(command=IPRD_CMD_STATUS))
        if response is None:
            return None
        if response.error:
            self._emit_command_error(response.error)
            return None
        if response.type != IPRD_CMD_STATUS or response.status is None:
            self._emit_command_error("Invalid status response")
            return None
        if response.daemon is not None:
            response.status.daemon = response.daemon
        return response.status

    def _emit_command_error(self, message: str) -> None:
        logger.error(f"{self!r} : {message}")
        self.error.emit(message)

    def emit_error(self, error: QAbstractSocket.SocketError) -> None:
        logger.error(f"{self!r} : emit error! {self.sock.errorString()}")
        self.error.emit(error.name)

    def close(self) -> None:
        self.sock.abort()
