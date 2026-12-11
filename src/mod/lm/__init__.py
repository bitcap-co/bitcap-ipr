# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

"""
.. include:: ./README.md
"""

from .ipreport import (
    AuradineIPReport,
    GoldshellIPReport,
    IBeLinkIPReport,
    IPReport,
    IPReportModel,
    MinerTypeHint,
    SealminerIPReport,
    get_ip_model,
    get_msg_pattern,
    parse_ipv4,
    parse_mac,
    parse_pattern_match,
)
from .listener import Listener, ListenerError
from .listenermanager import ListenerManager, Record

__all__ = [
    "AuradineIPReport",
    "GoldshellIPReport",
    "IBeLinkIPReport",
    "IPReport",
    "IPReportModel",
    "Listener",
    "ListenerError",
    "ListenerManager",
    "MinerTypeHint",
    "Record",
    "SealminerIPReport",
    "get_ip_model",
    "get_msg_pattern",
    "parse_ipv4",
    "parse_mac",
    "parse_pattern_match",
]
