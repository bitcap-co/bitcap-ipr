# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

import csv
import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from io import StringIO
from typing import Any

from pydantic import ValidationError

from mod.ipr_asic.data import MinerData

_QT_TEXT_DATE_FORMAT = "%a %b %d %H:%M:%S %Y"
_UPTIME_DURATION_PATTERN = re.compile(
    r"(?P<days>\d+)d\s+(?P<hours>\d+)h\s+(?P<minutes>\d+)m\s+(?P<seconds>\d+)s",
    re.IGNORECASE,
)


class MinerCSVError(ValueError):
    pass


def normalize_recv_at(value: Any) -> int | None:
    """Convert supported table timestamp values to epoch seconds."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return int(value.timestamp())
    if isinstance(value, int):
        return value

    text = str(value).strip()
    if not text or text == "N/A":
        return None
    try:
        return int(text)
    except ValueError:
        pass

    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = datetime.strptime(text, _QT_TEXT_DATE_FORMAT).astimezone()
        except ValueError:
            return None
    return int(parsed.timestamp())


def normalize_uptime(value: Any) -> int | None:
    """Convert a displayed uptime duration to integer seconds."""
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value

    text = str(value).strip()
    if not text or text == "N/A":
        return None

    match = _UPTIME_DURATION_PATTERN.fullmatch(text)
    if match is None:
        raise ValueError(f"Invalid uptime: {text}")
    parts = {name: int(value) for name, value in match.groupdict().items()}
    return (
        parts["days"] * 86_400
        + parts["hours"] * 3_600
        + parts["minutes"] * 60
        + parts["seconds"]
    )


def miner_from_mapping(data: Mapping[str, Any]) -> MinerData:
    """Build typed miner data from API or CSV-style string values."""
    cleaned: dict[str, Any] = {}
    for key in MinerData.model_fields:
        if key not in data:
            continue
        value = data[key]
        cleaned[key] = None if value in ("N/A", "") else value
    cleaned["recv_at"] = normalize_recv_at(data.get("recv_at"))
    if "uptime" in data:
        cleaned["uptime"] = normalize_uptime(data["uptime"])
    return MinerData(**cleaned)


def _field_name(header: str) -> str:
    return "_".join(header.lstrip("\ufeff").strip().lower().split())


def parse_miner_csv(text: str) -> list[MinerData]:
    """Parse CSV text into typed miners, accepting partial or reordered columns."""
    try:
        reader = csv.DictReader(StringIO(text))
        if reader.fieldnames is None:
            return []
        fields = {_field_name(header) for header in reader.fieldnames}
        miner_fields = fields.intersection(MinerData.model_fields)
        if not miner_fields:
            raise MinerCSVError("CSV does not contain any supported miner columns")

        miners: list[MinerData] = []
        for row in reader:
            normalized = {
                _field_name(header): value
                for header, value in row.items()
                if header is not None
            }
            if not any(
                normalized.get(field) not in (None, "") for field in miner_fields
            ):
                continue
            miners.append(miner_from_mapping(normalized))
        return miners
    except MinerCSVError:
        raise
    except (csv.Error, TypeError, ValueError, ValidationError) as error:
        raise MinerCSVError(f"Invalid miner CSV: {error}") from error


def serialize_csv(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """Serialize tabular values with standard CSV quoting and newlines."""
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return output.getvalue()
