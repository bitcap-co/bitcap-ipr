# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

import datetime
from enum import Enum
from typing import override

from pydantic import BaseModel, Field

from utils import normalize_datetime

IPRD_CMD_SUBSCRIBE = "iprd_subscribe"
IPRD_CMD_STATUS = "iprd_status"

# DNS-SD/mDNS service type advertised by iprd.
IPRD_SERVICE_TYPE = "_iprd._tcp.local."


class MinerTypeHint(str, Enum):
    """Available miner type literals."""

    UNKNOWN = "unknown"
    ANTMINER = "antminer"
    ICERIVER = "iceriver"
    WHATSMINER = "whatsminer"
    GOLDSHELL = "goldshell"
    SEALMINER = "sealminer"
    ELPHAPEX = "elphapex"
    AURADINE = "auradine"
    IPOLLO = "ipollo"
    HIVEGPU = "hivegpu"
    IBELINK = "ibelink"

    @override
    def __str__(self) -> str:
        return self.value


class IPRBroadcastMessage(BaseModel):
    """Represents a broadcasted IP report from the iprd's TCP endpoint."""

    timestamp: int = Field(description="Unix timestamp in milliseconds")
    packet_id: str = Field(
        validation_alias="packetID", description="Generated UUID (v7) of report"
    )
    dst_port: int = Field(
        validation_alias="dstPort", description="UDP destination port of report"
    )
    src_ip: str = Field(validation_alias="srcIP", description="Source IP of report")
    src_mac: str = Field(validation_alias="srcMAC", description="Source MAC of report")
    miner_hint: MinerTypeHint = Field(
        validation_alias="minerHint", description="Resolved miner type of report"
    )


class ListenerState(str, Enum):
    """Available IPRListener states."""

    IDLE = "idle"
    STARTING = "starting"
    ACTIVE = "active"
    RECONNECTING = "reconnecting"
    STOPPED = "stopped"

    @override
    def __str__(self) -> str:
        return self.value


class ManagerState(str, Enum):
    """Available ListenerManager states."""

    IDLE = "idle"
    STARTING = "starting"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    FAILED = "failed"
    STOPPED = "stopped"

    @override
    def __str__(self) -> str:
        return self.value


class DaemonInfo(BaseModel):
    """Represents the running daemon build."""

    version: str
    tag: str
    commit_hash: str = Field(validation_alias="commitHash")
    delta: str
    build_time: str = Field(validation_alias="buildTime")

    def pretty_print(self) -> str:
        """Returns a human-readable string representation of the daemon info."""
        daemon_info: str = ""
        build_time: str = normalize_datetime(self.build_time)
        root_tag: str = self.tag
        if self.tag != "":
            root_tag = self.tag.split("-")[0]
        short_commit: str = self.commit_hash
        if len(self.commit_hash) > 7:
            short_commit = self.commit_hash[:7]
        details: list[str] = []
        if self.delta != "":
            if short_commit != "":
                details.append(short_commit)
            details.append(f"{self.delta} delta")
        else:
            if root_tag != "":
                details.append(root_tag)
            if short_commit != "":
                details.append(short_commit)
        daemon_details: str = ""
        if len(details) > 0:
            daemon_details = "(" + ", ".join(details) + ")"
        daemon_info = f"""IPR Daemon {self.version}{daemon_details}
Build Time: {build_time}
"""
        return daemon_info


class PacketCounters(BaseModel):
    """Represents the cumulative packet outcomes for the lifetime of a ListenerManager."""

    processed: int
    reports: int
    suppressed: int
    invalid: int
    duplicates: int
    unknown_filtered: int = Field(validation_alias="unknownFiltered")


class ListenerStatus(BaseModel):
    """Represents the status of one interface IPRListener."""

    interface: str
    state: ListenerState
    activation_failures: int = Field(validation_alias="activationFailures")
    capture_errors: int = Field(validation_alias="captureErrors")
    reconnects: int
    last_error: str | None = Field(default=None, validation_alias="lastError")
    last_error_at: datetime.datetime | None = Field(
        default=None, validation_alias="lastErrorAt"
    )


class ManagerStatus(BaseModel):
    """Represents the status of a ListenerManager."""

    daemon: DaemonInfo | None = None
    state: ManagerState
    uptime: int
    listeners_configured: int = Field(validation_alias="listenersConfigured")
    listeners_active: int = Field(validation_alias="listenersActive")
    activation_failures: int = Field(validation_alias="activationFailures")
    reconnects: int
    capture_errors: int = Field(validation_alias="captureErrors")
    capture_write_errors: int = Field(validation_alias="captureWriteErrors")
    packets: PacketCounters
    suppressed_device_count: int = Field(validation_alias="suppressedDeviceCount")
    listeners: list[ListenerStatus]
    last_packet_at: datetime.datetime | None = Field(
        default=None, validation_alias="lastPacketAt"
    )
    last_report_at: datetime.datetime | None = Field(
        default=None, validation_alias="lastReportAt"
    )
    last_error: str | None = Field(default=None, validation_alias="lastError")
    last_error_at: datetime.datetime | None = Field(
        default=None, validation_alias="lastErrorAt"
    )

    @property
    def uptime_str(self) -> str:
        """Returns the uptime as a human-readable duration string."""
        elapsed = self.uptime
        if elapsed <= 0:
            return "not started"
        days, remainder = divmod(elapsed, 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes, seconds = divmod(remainder, 60)

        duration: str = ""
        if days > 0:
            duration += f"{days}d "
        if hours > 0:
            duration += f"{hours}h "
        if minutes > 0:
            duration += f"{minutes}m "
        if seconds > 0:
            duration += f"{seconds}s"
        return duration

    def pretty_print(self) -> str:
        """Returns a human-readable string representation of the manager status."""
        daemon_info: str = ""
        if self.daemon is not None:
            daemon_info = f"Daemon: {self.daemon.pretty_print()}"
        suppressed_cnt: str = ""
        if self.suppressed_device_count > 0:
            suppressed_cnt = f"Suppressed Devices: {self.suppressed_device_count}"
        return f"""{daemon_info}
Uptime: {self.uptime_str}
State: {self.state}
Active Listeners: {self.listeners_active}/{self.listeners_configured}
Statistics:
    Errors:
        {self.activation_failures} activation
        {self.capture_errors} capture
        {self.capture_write_errors} capture-write
        {self.reconnects} reconnects
    Packets:
        {self.packets.processed} processed
        {self.packets.reports} reports
        {self.packets.suppressed} suppressed
        {self.packets.invalid} invalid
        {self.packets.duplicates} duplicates
        {self.packets.unknown_filtered} filtered
    {suppressed_cnt}
    Last Packet At: {normalize_datetime(self.last_packet_at)}
    Last Report At: {normalize_datetime(self.last_report_at)}
"""


class TCPCommand(BaseModel):
    """Represents the IPRD TCP command request structure."""

    command: str
    request_id: str | None = Field(default=None, serialization_alias="requestID")


class TCPResponse(BaseModel):
    """Represents the IPRD TCP response envelope for one-shot TCP requests."""

    type: str
    request_id: str | None = Field(default=None, validation_alias="requestID")
    timestamp: int
    daemon: DaemonInfo | None = None
    status: ManagerStatus | None = None
    error: str | None = None
