# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

import datetime
from enum import Enum
from typing import override

from pydantic import BaseModel, Field

from utils import normalize_datetime

# DNS-SD/mDNS service type advertised by iprd.
IPRD_SERVICE_TYPE = "_iprd._tcp.local."


class IPRDCommand(str, Enum):
    """Available IPRD TCP command/type literals."""

    SUBSCRIBE = "iprd_subscribe"
    STATUS = "iprd_status"

    @override
    def __str__(self) -> str:
        return self.value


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
    """Represents a broadcasted IP report from the IPRD's TCP endpoint."""

    timestamp: int = Field(default=0, description="Unix timestamp in milliseconds.")
    packet_id: str = Field(
        default="",
        validation_alias="packetID",
        description="Generated UUID (v7) of IP report.",
    )
    dst_port: int = Field(
        default=0,
        validation_alias="dstPort",
        description="UDP destination port of IP report.",
    )
    src_ip: str = Field(
        default="",
        validation_alias="srcIP",
        description="Source IP address of IP report.",
    )
    src_mac: str = Field(
        default="",
        validation_alias="srcMAC",
        description="Source MAC address of IP report.",
    )
    miner_hint: MinerTypeHint = Field(
        default=MinerTypeHint.UNKNOWN,
        validation_alias="minerHint",
        description="Resolved miner type of IP report.",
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

    version: str = Field(default="", description="Daemon version string.")
    tag: str = Field(default="", description="Git tag, if available.")
    commit_hash: str = Field(
        validation_alias="commitHash",
        default="",
        description="Git commit hash, if available.",
    )
    delta: str = Field(default="", description="Git diff in number of lines.")
    build_time: str = Field(
        validation_alias="buildTime",
        default="",
        description="Datetime string of when the binary was built. (date +FT%T%z)",
    )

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
        daemon_info = f"""IPR Daemon {self.version} {daemon_details}
Build Time: {build_time}
"""
        return daemon_info


class PacketCounters(BaseModel):
    """Represents the cumulative packet outcomes for the lifetime of a ListenerManager."""

    processed: int = Field(default=0, description="Total number of packets processed.")
    reports: int = Field(default=0, description="Total number of IP reports sent.")
    suppressed: int = Field(
        default=0, description="Total number of packets suppressed."
    )
    invalid: int = Field(default=0, description="Total number of invalid packets.")
    duplicates: int = Field(default=0, description="Total number of duplicate packets.")
    unknown_filtered: int = Field(
        default=0,
        description="Total number of unknown packets filtered. Only populated if ForwardKnown option is enabled.",
        validation_alias="unknownFiltered",
    )


class ListenerStatus(BaseModel):
    """Represents the status of one IPRListener on a specific interface."""

    interface: str = Field(default="", description="Name of network interface.")
    state: ListenerState = Field(
        default=ListenerState.IDLE, description="Current listener state."
    )
    activation_failures: int = Field(
        default=0,
        validation_alias="activationFailures",
        description="Number of handle activation failures on interface.",
    )
    capture_errors: int = Field(
        default=0,
        validation_alias="captureErrors",
        description="Number of packet capture errors on interface.",
    )
    reconnects: int = Field(default=0, description="Number of reconnects on interface.")
    last_error: str | None = Field(
        default=None,
        validation_alias="lastError",
        description="Last error message, if any.",
    )
    last_error_at: datetime.datetime | None = Field(
        default=None,
        validation_alias="lastErrorAt",
        description="Timestamp of last error, if any.",
    )


class ManagerStatus(BaseModel):
    """Represents the status of a ListenerManager."""

    daemon: DaemonInfo | None = Field(
        default=None, description="Daemon information, if available."
    )
    state: ManagerState = Field(
        default=ManagerState.IDLE, description="Current manager state."
    )
    uptime: int = Field(default=0, description="Uptime of the manager in seconds.")
    listeners_configured: int = Field(
        default=0,
        validation_alias="listenersConfigured",
        description="Number of listeners configured.",
    )
    listeners_active: int = Field(
        default=0,
        validation_alias="listenersActive",
        description="Number of listeners currently active.",
    )
    activation_failures: int = Field(
        default=0,
        validation_alias="activationFailures",
        description="Total number of handle activation failures.",
    )
    reconnects: int = Field(default=0, description="Total number of reconnects.")
    capture_errors: int = Field(
        default=0,
        validation_alias="captureErrors",
        description="Total number of packet capture errors.",
    )
    capture_write_errors: int = Field(
        default=0,
        validation_alias="captureWriteErrors",
        description="Total number of packet capture write errors.",
    )
    packets: PacketCounters = Field(
        default=PacketCounters(), description="Packet counters."
    )
    suppressed_device_count: int = Field(
        default=0,
        validation_alias="suppressedDeviceCount",
        description="Current number of suppressed devices.",
    )
    listeners: list[ListenerStatus] = Field(
        default=[], description="List of listener statuses."
    )
    last_packet_at: datetime.datetime | None = Field(
        default=None,
        validation_alias="lastPacketAt",
        description="Timestamp of the last packet, if any.",
    )
    last_report_at: datetime.datetime | None = Field(
        default=None,
        validation_alias="lastReportAt",
        description="Timestamp of the last IP report, if any.",
    )
    last_error: str | None = Field(
        default=None,
        validation_alias="lastError",
        description="Last error message, if any.",
    )
    last_error_at: datetime.datetime | None = Field(
        default=None,
        validation_alias="lastErrorAt",
        description="Timestamp of the last error, if any.",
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


class TCPRequest(BaseModel):
    """Represents the IPRD TCP command request structure."""

    command: str = Field(
        default="",
        description="Command literal for the request. Should be one of `IPRDCommand`.",
    )
    request_id: str | None = Field(
        default=None,
        serialization_alias="requestID",
        description="Optional request ID.",
    )


class TCPResponse(BaseModel):
    """Represents the IPRD TCP response envelope for one-shot TCP requests."""

    type: str = Field(description="Command type for the response.")
    request_id: str | None = Field(
        default=None,
        validation_alias="requestID",
        description="Command request ID, if available.",
    )
    timestamp: int = Field(default=0, description="Timestamp of the response.")
    daemon: DaemonInfo | None = Field(
        default=None, description="Daemon information, if any."
    )
    status: ManagerStatus | None = Field(
        default=None, description="Manager status, if any."
    )
    error: str | None = Field(default=None, description="Error message, if any.")
