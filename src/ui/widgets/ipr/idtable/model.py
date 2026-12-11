# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

from collections import Counter
from collections.abc import Callable
from typing import Any, ClassVar, override

from pydantic import BaseModel, ConfigDict
from PySide6.QtCore import (
    QAbstractTableModel,
    QDateTime,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
    Signal,
)
from PySide6.QtNetwork import QHostAddress

from mod.ipr_asic.data import MinerData, model_identity

# Transient checkbox; not backed by a MinerData field.
COL_SELECT = 0

# first data column / default sort column
COL_RECV_AT = 1

# custom role used by the proxy for type-aware sorting (epoch int, ip int, ...)
IPR_SORT_ROLE = Qt.ItemDataRole.UserRole + 1


def normalize_value(value: str) -> str:
    """Fold a value for case- and whitespace-insensitive filter matching."""
    return "".join(value.casefold().split())


class Column(BaseModel):
    """Describes one display column backed by a ``MinerData`` field."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, arbitrary_types_allowed=True
    )

    header: str
    field: str  # MinerData attribute name
    editable: bool = False
    # optional: value used for sorting instead of the display string
    sort_key: Callable[[MinerData], Any] | None = None
    # optional: hover hint shown via Qt.ItemDataRole.ToolTipRole
    tooltip: str | None = None
    # low-cardinality columns get an Excel-style header filter dropdown
    filterable: bool = False
    hidden_by_default: bool = False
    default_width: int = 150
    # normalization used to group and match header-filter values
    filter_key: Callable[[str], str] = normalize_value


def _ip_sort_key(m: MinerData) -> int:
    if not m.ip:
        return -1
    ipv4 = QHostAddress(m.ip).toIPv4Address()
    return ipv4[0] if isinstance(ipv4, tuple) else ipv4


def format_duration(total_seconds: int) -> str:
    """Format a duration in seconds as days, hours, minutes, and seconds."""
    days, remainder = divmod(max(0, total_seconds), 86_400)
    hours, remainder = divmod(remainder, 3_600)
    minutes, seconds = divmod(remainder, 60)
    return f"{days}d {hours}h {minutes}m {seconds}s"


# index in this list == column index - 1 (the selection column occupies 0)
COLUMNS: list[Column] = [
    Column(
        header="RECV AT",
        field="recv_at",
        sort_key=lambda m: m.recv_at or 0,
        default_width=180,
    ),
    Column(
        header="IP",
        field="ip",
        sort_key=_ip_sort_key,
        tooltip="Double-click to open in browser",
    ),
    Column(header="MAC", field="mac"),
    Column(header="TYPE", field="type", filterable=True),
    Column(
        header="SUBTYPE",
        field="subtype",
        filterable=True,
        filter_key=model_identity,
    ),
    Column(
        header="SERIAL",
        field="serial",
        editable=True,
        tooltip="Double-click to edit",
        default_width=180,
    ),
    Column(header="ALGORITHM", field="algorithm", filterable=True),
    Column(header="HOSTNAME", field="hostname", filterable=True),
    Column(
        header="UPTIME",
        field="uptime",
        sort_key=lambda m: m.uptime if m.uptime is not None else -1,
        hidden_by_default=True,
    ),
    Column(
        header="STRATUM URL",
        field="stratum_url",
        filterable=True,
        default_width=400,
    ),
    Column(
        header="USERNAME",
        field="username",
        filterable=True,
        default_width=300,
    ),
    Column(header="WORKER NAME", field="worker_name"),
    Column(
        header="API VERSION",
        field="api_version",
        filterable=True,
        hidden_by_default=True,
    ),
    Column(header="FIRMWARE", field="firmware", filterable=True),
    Column(
        header="FW VERSION",
        field="fw_version",
        filterable=True,
        default_width=180,
    ),
    Column(header="PLATFORM", field="platform", filterable=True),
]

# full header row including the selection column
HEADERS = [""] + [c.header for c in COLUMNS]

COLUMN_COUNT = len(HEADERS)


def configurable_columns() -> list[tuple[int, Column]]:
    """Return persistable data columns and their view indexes."""
    return list(enumerate(COLUMNS, start=COL_RECV_AT))


def default_hidden_columns() -> set[str]:
    """Return columns hidden until a preset saves an explicit visibility state."""
    return {column.field for column in COLUMNS if column.hidden_by_default}


def default_column_widths() -> dict[str, int]:
    """Return the canonical width of each configurable column."""
    return {column.field: column.default_width for column in COLUMNS}


def column_for_field(field: str) -> int | None:
    """Return the current view index for a persisted field identifier."""
    return next(
        (index for index, column in configurable_columns() if column.field == field),
        None,
    )


def _field_column(field: str) -> int:
    index = column_for_field(field)
    if index is None:
        raise ValueError(f"Unknown ID-table column field: {field}")
    return index


COL_IP = _field_column("ip")
COL_SUBTYPE = _field_column("subtype")
COL_SERIAL = _field_column("serial")
COL_URL = _field_column("stratum_url")
COL_USER = _field_column("username")
COL_FWVERSION = _field_column("fw_version")

# view column indices that expose a header filter dropdown
FILTERABLE_COLUMNS: set[int] = {i for i, c in configurable_columns() if c.filterable}


def _column_for(section: int) -> Column | None:
    """Map a view column index to its ``Column`` spec (None for the selection column)."""
    if section < COL_RECV_AT:
        return None
    return COLUMNS[section - COL_RECV_AT]


def filter_key_for_column(section: int) -> Callable[[str], str]:
    column = _column_for(section)
    return column.filter_key if column is not None else normalize_value


class IPRTableModel(QAbstractTableModel):
    checks_changed: Signal = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._rows: list[MinerData] = []
        self._checked_rows: set[int] = set()

    @override
    def rowCount(
        self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()
    ) -> int:
        return 0 if parent.isValid() else len(self._rows)

    @override
    def columnCount(
        self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()
    ) -> int:
        return 0 if parent.isValid() else COLUMN_COUNT

    @override
    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> str | None:
        if orientation == Qt.Orientation.Horizontal:
            if role == Qt.ItemDataRole.DisplayRole:
                return HEADERS[section]
            if section == COL_SELECT and role == Qt.ItemDataRole.ToolTipRole:
                return "Check miners to select them for actions"
        return None

    @override
    def flags(self, index: QModelIndex | QPersistentModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() == COL_SELECT:
            return flags | Qt.ItemFlag.ItemIsUserCheckable
        col = _column_for(index.column())
        if col is not None and col.editable:
            flags |= Qt.ItemFlag.ItemIsEditable
        return flags

    @override
    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if not index.isValid():
            return None
        miner = self._rows[index.row()]
        col = _column_for(index.column())

        if col is None:
            if role == Qt.ItemDataRole.ToolTipRole:
                return (
                    "Click the checkbox or press Space to toggle this miner for actions"
                )
            if role == Qt.ItemDataRole.CheckStateRole:
                return (
                    Qt.CheckState.Checked
                    if index.row() in self._checked_rows
                    else Qt.CheckState.Unchecked
                )
            return None

        if role == IPR_SORT_ROLE:
            if col.sort_key is not None:
                return col.sort_key(miner)
            return self._display(miner, col)

        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return self._display(miner, col)

        if role == Qt.ItemDataRole.ToolTipRole:
            return col.tooltip

        return None

    @override
    def setData(
        self,
        index: QModelIndex | QPersistentModelIndex,
        value: Any,
        role: int = Qt.ItemDataRole.EditRole,
    ) -> bool:
        if (
            not index.isValid()
            or index.model() is not self
            or index.row() >= len(self._rows)
        ):
            return False
        if index.column() == COL_SELECT and role == Qt.ItemDataRole.CheckStateRole:
            if value in (Qt.CheckState.Checked, Qt.CheckState.Checked.value):
                checked = True
            elif value in (Qt.CheckState.Unchecked, Qt.CheckState.Unchecked.value):
                checked = False
            else:
                return False
            row = index.row()
            if checked == (row in self._checked_rows):
                return True
            if checked:
                self._checked_rows.add(row)
            else:
                self._checked_rows.remove(row)
            self.dataChanged.emit(index, index, [role])
            self.checks_changed.emit()
            return True
        if role != Qt.ItemDataRole.EditRole:
            return False
        col = _column_for(index.column())
        if col is None or not col.editable:
            return False
        setattr(self._rows[index.row()], col.field, value)
        self.dataChanged.emit(index, index, [Qt.ItemDataRole.DisplayRole, role])
        return True

    @staticmethod
    def _display(miner: MinerData, col: Column) -> str:
        value = getattr(miner, col.field, None)
        if value is None or value == "":
            return "N/A"
        if col.field == "recv_at":
            # recv_at is an epoch int; render like the old QDateTime string
            return QDateTime.fromSecsSinceEpoch(int(value)).toString()
        if col.field == "uptime":
            return format_duration(int(value))
        return str(value)

    def checked_source_rows(self) -> list[int]:
        """Return checked row indexes in ascending source order, including hidden rows."""
        return sorted(self._checked_rows)

    def clear_checks(self) -> None:
        if not self._checked_rows:
            return
        first = self.index(min(self._checked_rows), COL_SELECT)
        last = self.index(max(self._checked_rows), COL_SELECT)
        self._checked_rows.clear()
        self.dataChanged.emit(first, last, [Qt.ItemDataRole.CheckStateRole])
        self.checks_changed.emit()

    def miner_at(self, row: int) -> MinerData:
        """Return the MinerData for a *source* row (caller maps proxy->source)."""
        return self._rows[row]

    @staticmethod
    def filter_key(col: int) -> Callable[[str], str]:
        return filter_key_for_column(col)

    def distinct_values(self, col: int) -> list[tuple[str, int]]:
        """Distinct ``(label, count)`` pairs for a column, grouped case-insensitively.

        Near-duplicate casings (e.g. ``Antminer``/``antminer``) collapse into a
        single entry; the representative label is the most frequently occurring
        casing within the group and the count is the group total. Returned
        sorted case-insensitively so the header filter dropdown lists values in
        a stable, readable order.
        """
        column = _column_for(col)
        if column is None:
            return []
        counts: Counter[str] = Counter(
            self._display(miner, column) for miner in self._rows
        )
        representative: dict[str, str] = {}
        best_count: dict[str, int] = {}
        total: dict[str, int] = {}
        for label, count in counts.items():
            key = column.filter_key(label)
            total[key] = total.get(key, 0) + count
            if count > best_count.get(key, -1):
                best_count[key] = count
                representative[key] = label
        return sorted(
            ((representative[key], total[key]) for key in representative),
            key=lambda pair: pair[0].casefold(),
        )

    def append(self, miner: MinerData) -> int:
        row = len(self._rows)
        self.beginInsertRows(QModelIndex(), row, row)
        self._rows.append(miner)
        self.endInsertRows()
        return row

    def update_row(self, row: int, miner: MinerData) -> None:
        """In-place refresh (e.g. from polling) — emits dataChanged for the row."""
        self._rows[row] = miner
        top = self.index(row, COL_RECV_AT)
        bottom = self.index(row, COLUMN_COUNT - 1)
        self.dataChanged.emit(top, bottom)

    def upsert(self, miner: MinerData, key: str = "mac") -> int:
        """Insert, or refresh in place if a row with the same key already exists.

        This is the polling-friendly path: matching by mac/serial means a fresh
        datagram for a known miner updates its row instead of duplicating it.
        """
        new_key = getattr(miner, key, None)
        if new_key:
            for i, existing in enumerate(self._rows):
                if getattr(existing, key, None) == new_key:
                    self.update_row(i, miner)
                    return i
        return self.append(miner)

    def clear(self) -> None:
        self.beginResetModel()
        self._rows.clear()
        had_checks = bool(self._checked_rows)
        self._checked_rows.clear()
        self.endResetModel()
        if had_checks:
            self.checks_changed.emit()

    def export_rows(self) -> list[MinerData]:
        return list(self._rows)
