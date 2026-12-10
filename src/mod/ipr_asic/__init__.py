# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

from .client import ASICClient, MinerDataResult, MinerResult
from .data import MinerAlgorithm, MinerData, MinerFirmware, MinerPlatform, MinerType
from .errors import (
    APIError,
    APIInvalidResponse,
    AuthenticationError,
    FailedConnectionError,
    UnknownClientError,
    UnsupportedOperationError,
)
from .protocol import (
    BaseClient,
    BaseHTTPClient,
    BaseRPCClient,
    BaseTCPClient,
    MinerClient,
)

__all__ = [
    "APIError",
    "APIInvalidResponse",
    "ASICClient",
    "AuthenticationError",
    "BaseClient",
    "BaseHTTPClient",
    "BaseRPCClient",
    "BaseTCPClient",
    "FailedConnectionError",
    "MinerAlgorithm",
    "MinerClient",
    "MinerData",
    "MinerDataResult",
    "MinerFirmware",
    "MinerPlatform",
    "MinerResult",
    "MinerType",
    "UnknownClientError",
    "UnsupportedOperationError",
]
