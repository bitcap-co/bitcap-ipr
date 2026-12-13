# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

from typing import Any, ClassVar, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, RootModel

APIObject: TypeAlias = dict[str, Any]
"""Raw miner API response as a dict."""


class ContentResponse(BaseModel):
    """Represents a plain-text response from a miner."""

    text: str
    raw: bytes = b""
    filename: str | None = None
    content_type: str | None = None


class ActionResult(BaseModel):
    success: bool
    msg: str = ""


class MinerPoolConfig(BaseModel):
    """Represents one miner pool from a configuration."""

    model_config: ClassVar[ConfigDict] = ConfigDict(populate_by_name=True)

    url: str = ""
    user: str = ""
    pwd: str = Field(default="", alias="pass")


class PoolConfigModel(RootModel[list[MinerPoolConfig]]):
    """Represents a miner pool configuration as a list of `MinerPoolConfig`."""


class BlinkStatusModel(BaseModel):
    pass


class BlinkStatus(BlinkStatusModel):
    blink: bool


class RawModel(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")


class SystemInfoModel(RawModel):
    """Raw model alias for system info responses."""


class VersionInfoModel(RawModel):
    """Raw model alias for version info responses."""


class NetworkInfoModel(RawModel):
    """Raw model alias for network info responses."""


class MinerStatusModel(RawModel):
    pass


class SummaryModel(RawModel):
    """Raw model alias for summary responses."""


class MinerConfigModel(RawModel):
    """Raw model alias for miner configuration responses."""


class MinerPoolModel(RawModel):
    """Raw model alias for miner pool metric responses."""


class MinerPasswdConfigModel(RawModel):
    pass


class MinerPoolConfigModel(RawModel):
    pass


class MinerNetworkConfigModel(RawModel):
    pass
