# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

import hashlib
import ipaddress
import logging
from collections.abc import Callable, Iterable
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator
from PySide6.QtCore import QObject, QTimer, Signal, Slot
from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface

logger = logging.getLogger(__name__)

DEFAULT_POLL_INTERVAL_MS = 3000


class NetworkAddress(BaseModel):
    """Address identity used to detect material changes to the local network."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    interface: str = Field(description="Network interface name.")
    address: str = Field(description="IP address.")
    prefix_length: int = Field(description="Prefix length.")
    lan: bool = Field(
        default=True, description="Whether the address is on a local network."
    )

    @field_validator("address")
    @classmethod
    def _validate_address(cls, value: str) -> str:
        _ = ipaddress.ip_address(value.split("%", 1)[0])
        return value

    @property
    def ip(self) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
        """Returns the parsed IP address."""
        return ipaddress.ip_address(self.address.split("%", 1)[0])

    @property
    def usable(self) -> bool:
        """Returns whether the IP address is usable."""
        address = self.ip
        return not (
            address.is_loopback
            or address.is_unspecified
            or address.is_link_local
            or address.is_multicast
        )

    @property
    def fingerprint_key(self) -> str:
        """Returns the fingerprint key for the network address."""
        address = self.ip.compressed
        scope = self.address.partition("%")[2]
        if scope:
            address = f"{address}%{scope}"
        return f"{self.interface}|{address}/{self.prefix_length}"


class NetworkSnapshot(BaseModel):
    """Deterministic snapshot of active local network addresses."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    addresses: tuple[NetworkAddress, ...] = Field(
        default_factory=tuple, description="List of NetworkAddress objects."
    )
    available: bool = Field(
        default=False, description="Whether the network is available."
    )
    usable: bool = Field(default=False, description="Whether the network is usable.")
    fingerprint: str = Field(default="", description="The network fingerprint.")


def build_network_snapshot(addresses: Iterable[NetworkAddress]) -> NetworkSnapshot:
    """Build a fingerprint from Wi-Fi/Ethernet addresses only.

    Non-LAN interfaces still make the host generally available, but VPN, PPP,
    tunnel, and cellular-style transports do not authorize local IPRD recovery.
    """
    valid = tuple(
        address
        for address in addresses
        if not address.ip.is_loopback
        and not address.ip.is_unspecified
        and not address.ip.is_multicast
        and 0 <= address.prefix_length <= address.ip.max_prefixlen
    )
    if not valid:
        return NetworkSnapshot()

    unique_lan = {address.fingerprint_key: address for address in valid if address.lan}
    normalized = tuple(unique_lan[key] for key in sorted(unique_lan))
    if not normalized:
        return NetworkSnapshot(available=True)

    identity = "\n".join(address.fingerprint_key for address in normalized)
    fingerprint = hashlib.sha256(identity.encode()).hexdigest()
    return NetworkSnapshot(
        addresses=normalized,
        available=True,
        usable=any(address.usable for address in normalized),
        fingerprint=fingerprint,
    )


def capture_network_snapshot() -> NetworkSnapshot:
    """Capture active, non-loopback addresses from Qt's interface inventory."""
    addresses: list[NetworkAddress] = []
    for interface in QNetworkInterface.allInterfaces():
        flags = interface.flags()
        if (
            not flags & QNetworkInterface.InterfaceFlag.IsUp
            or not flags & QNetworkInterface.InterfaceFlag.IsRunning
            or flags & QNetworkInterface.InterfaceFlag.IsLoopBack
        ):
            continue

        is_lan = interface.type() in (
            QNetworkInterface.InterfaceType.Ethernet,
            QNetworkInterface.InterfaceType.Wifi,
        )
        for entry in interface.addressEntries():
            host = entry.ip()
            if host.protocol() not in (
                QAbstractSocket.NetworkLayerProtocol.IPv4Protocol,
                QAbstractSocket.NetworkLayerProtocol.IPv6Protocol,
            ):
                continue
            prefix_length = entry.prefixLength()
            if prefix_length < 0:
                continue
            address = host.toString()
            try:
                addresses.append(
                    NetworkAddress(
                        interface=interface.name(),
                        address=address,
                        prefix_length=prefix_length,
                        lan=is_lan,
                    )
                )
            except ValueError:
                logger.debug(
                    "NetworkMonitor : ignoring invalid address %r on interface %s.",
                    address,
                    interface.name(),
                )

    return build_network_snapshot(addresses)


class NetworkMonitor(QObject):
    """Poll local interfaces and report deterministic network snapshots."""

    active_changed: Signal = Signal(bool)
    """active_changed (bool) Signal: emits when the network monitor changes active state."""
    snapshot_updated: Signal = Signal(NetworkSnapshot, bool)
    """snapshot_updated (NetworkSnapshot, bool) Signal: emits when the network snapshot is updated."""
    network_changed: Signal = Signal(NetworkSnapshot)
    """network_changed (NetworkSnapshot) Signal: emits when the network changes."""
    error: Signal = Signal(str)
    """error (str) Signal: emits when an error occurs."""

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        poll_interval_ms: int = DEFAULT_POLL_INTERVAL_MS,
        snapshot_provider: Callable[[], NetworkSnapshot] = capture_network_snapshot,
    ) -> None:
        super().__init__(parent)
        if poll_interval_ms <= 0:
            raise ValueError("poll_interval_ms must be positive")

        self._snapshot_provider: Callable[[], NetworkSnapshot] = snapshot_provider
        self._snapshot: NetworkSnapshot = NetworkSnapshot()
        self._initialized: bool = False
        self._active: bool = False
        self._generation: int = 0
        self._poll_timer: QTimer = QTimer(self)
        self._poll_timer.setInterval(poll_interval_ms)
        _ = self._poll_timer.timeout.connect(self.refresh)

        logger.info(f" initialized; poll_interval_ms={poll_interval_ms}")

    @property
    def active(self) -> bool:
        """Returns whether the network monitor is active."""
        return self._active

    @property
    def initialized(self) -> bool:
        """Returns whether the network monitor has been initialized."""
        return self._initialized

    @property
    def snapshot(self) -> NetworkSnapshot:
        """Returns the current network snapshot."""
        return self._snapshot

    @property
    def generation(self) -> int:
        """Returns the current generation number."""
        return self._generation

    @Slot()
    def start(self) -> None:
        """Starts monitoring available network interfaces for changes."""
        if self._active:
            return
        self._active = True
        self.active_changed.emit(True)
        self.refresh()
        self._poll_timer.start()

    @Slot()
    def stop(self) -> None:
        """Stops the network monitor."""
        if not self._active:
            return
        self._poll_timer.stop()
        self._active = False
        self._initialized = False
        self.active_changed.emit(False)

    @Slot()
    def refresh(self) -> None:
        """Re-polls the current network state and updates the snapshot."""
        if not self._active:
            return
        try:
            snapshot = self._snapshot_provider()
        except Exception as exc:
            message = f"Failed to inspect local network interfaces: {exc}"
            logger.error(f"NetworkMonitor : {message}")
            self.error.emit(message)
            return

        changed = not self._initialized or snapshot != self._snapshot
        self._snapshot = snapshot
        self._initialized = True
        if changed:
            self._generation += 1
            self.network_changed.emit(snapshot)
        self.snapshot_updated.emit(snapshot, changed)

    def close(self) -> None:
        """Closes the network monitor."""
        self.stop()
