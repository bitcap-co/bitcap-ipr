# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

from .client import ASICClient, MinerDataResult, MinerResult, PoolConfig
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
from .schemas.models import (
    APIObject,
    ContentResponse,
    MinerConfigModel,
    MinerPoolConfig,
    MinerPoolModel,
    NetworkInfoModel,
    PoolConfigModel,
    SummaryModel,
    SystemInfoModel,
    VersionInfoModel,
)

__all__ = [
    "APIError",
    "APIInvalidResponse",
    "APIObject",
    "ASICClient",
    "AuthenticationError",
    "BaseClient",
    "BaseHTTPClient",
    "BaseRPCClient",
    "BaseTCPClient",
    "ContentResponse",
    "FailedConnectionError",
    "MinerAlgorithm",
    "MinerClient",
    "MinerConfigModel",
    "MinerData",
    "MinerDataResult",
    "MinerFirmware",
    "MinerPlatform",
    "MinerPoolConfig",
    "MinerPoolModel",
    "MinerResult",
    "MinerType",
    "NetworkInfoModel",
    "PoolConfig",
    "PoolConfigModel",
    "SummaryModel",
    "SystemInfoModel",
    "UnknownClientError",
    "UnsupportedOperationError",
    "VersionInfoModel",
]
