# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE


from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from .models import APIObject, MinerPoolModel, RawModel, SummaryModel, VersionInfoModel


class Command(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow")
    command: str
    parameter: str | None = None


class Status(BaseModel):
    status: str = Field(alias="STATUS")
    when: int | None = Field(default=None, alias="When")
    code: int | None = Field(default=None, alias="Code")
    msg: str | APIObject = Field(alias="Msg")
    description: str = Field(default="", alias="Description")

    def error(self) -> str | None:
        if self.status == "E" or self.status == "F":
            return f"API error ({self.code}): {self.msg} - {self.description}"


class BaseVersion(VersionInfoModel):
    pass


class Version(BaseVersion):
    api: str = Field(default="", alias="API")
    cgminer: str = Field(default="", alias="CGMiner")
    luxminer: str = Field(default="", alias="LUXMiner")
    gcminer: str = Field(default="", alias="GCMiner")
    compile_time: str | None = Field(default=None, alias="CompileTime")
    miner: str | None = Field(default=None, alias="Miner")
    type: str | None = Field(default=None, alias="Type")


class BaseSummary(SummaryModel):
    pass


class BaseStat(RawModel):
    pass


class BaseDev(RawModel):
    pass


class BaseDevDetails(RawModel):
    pass


class BasePool(MinerPoolModel):
    url: str = Field(alias="URL")
    status: str = Field(alias="Status")
    user: str = Field(alias="User")
    pool: int = Field(alias="POOL")
    priority: int = Field(alias="Priority")
    quota: int = Field(alias="Quota")
    getworks: int = Field(alias="Getworks")
    accepted: int = Field(alias="Accepted")
    rejected: int = Field(alias="Rejected")
    stale: int = Field(alias="Stale")
    stratum_url: str | None = Field(None, alias="Stratum URL")
    stratum_diff: float | None = Field(None, alias="Stratum Difficulty")
    stratum_active: bool = Field(alias="Stratum Active")
    # diff: float | None = Field(None, alias="Diff")
    # diffa: float | None = Field(None, alias="Difficulty Accepted")
    # diffr: float | None = Field(None, alias="Difficulty Rejected")


# base cgminer summary response
# https://github.com/ckolivas/cgminer/blob/master/api.c#L2610
class BaseCGMinerSummary(BaseSummary):
    """Base vanilla CGMiner summary API response. Use the empty `BaseSummary` model for custom responses."""

    elapsed: int = Field(alias="Elapsed")
    mhs_5s: float | None = Field(default=None, alias="MHS 5s")
    mhs_av: float | None = Field(default=None, alias="MHS av")
    mhs_1m: float | None = Field(default=None, alias="MHS 1m")
    mhs_5m: float | None = Field(default=None, alias="MHS 5m")
    mhs_15m: float | None = Field(default=None, alias="MHS 15m")
    accepted: int = Field(alias="Accepted")
    rejected: int = Field(alias="Rejected")
    stale: int = Field(alias="Stale")
    hw_errors: int = Field(alias="Hardware Errors")
    getworks: int = Field(alias="Getworks")
    found_blocks: int | None = Field(default=None, alias="Found Blocks")
    utility: float = Field(alias="Utility")
    discarded: int = Field(alias="Discarded")
    get_failures: int = Field(alias="Get Failures")
    local_work: int | None = Field(default=None, alias="Local Work")
    remote_failures: int = Field(alias="Remote Failures")
    work_utility: float = Field(alias="Work Utility")
    total_mh: float = Field(alias="Total MH")
    network_blocks: int | None = Field(default=None, alias="Network Blocks")
    difficulty_accepted: float = Field(alias="Difficulty Accepted")
    difficulty_rejected: float = Field(alias="Difficulty Rejected")
    difficulty_stale: float = Field(alias="Difficulty Stale")
    best_share: int = Field(alias="Best Share")
    device_hardware_: float = Field(alias="Device Hardware%")
    device_rejected_: float = Field(alias="Device Rejected%")
    pool_rejected_: float = Field(alias="Pool Rejected%")
    pool_stale_: float = Field(alias="Pool Stale%")
    last_getwork: int | None = Field(default=None, alias="Last getwork")


class BaseCGMinerResponse(BaseModel):
    id: int
    status: list[Status] = Field(alias="STATUS")
    version: list[Version] | None = Field(None, alias="VERSION")

    def error(self) -> str | None:
        for status in self.status:
            match status.status:
                case "E" | "F":
                    return (
                        f"API error ({status.code}) {status.msg} - {status.description}"
                    )
                case _:
                    return None


# class CGMinerResponse(BaseCGMinerResponse):
#     summary: list[dict[str, Any]] | None = Field(None, alias="SUMMARY")
#     stats: list[dict[str, Any]] | None = Field(None, alias="STATS")
#     devs: list[dict[str, Any]] | None = Field(None, alias="DEVS")
#     dev_details: list[dict[str, Any]] | None = Field(None, alias="DEVDETAILS")
#     pools: list[Pool] | None = Field(None, alias="POOLS")
