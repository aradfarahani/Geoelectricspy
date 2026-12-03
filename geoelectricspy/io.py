"""Reading and validation of geoelectric station data."""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

_DEPTH_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*m\s*$", re.IGNORECASE)


def parse_depth(column: str) -> float | None:
    """Depth in metres encoded in a column name ('31.6m', '10 m'), else None."""
    match = _DEPTH_RE.match(str(column))
    return float(match.group(1)) if match else None


def detect_depth_columns(
    columns, x: str = "X", y: str = "Y", elevation: str | None = "Z"
) -> list[str]:
    """Columns that encode a depth below the surface, sorted by increasing depth."""
    depth_cols = [
        c for c in columns if c not in (x, y, elevation) and parse_depth(c) is not None
    ]
    return sorted(depth_cols, key=parse_depth)


@dataclass
class StationData:
    """Geoelectric station measurements: coordinates, elevation, per-depth resistivity.

    Each row is one station. `x` and `y` are horizontal coordinates, `elevation`
    (optional) the ground surface height, and each depth column holds the
    resistivity at that depth below the surface at the station.
    """

    frame: pd.DataFrame
    x: str = "X"
    y: str = "Y"
    elevation: str | None = "Z"
    depth_columns: list[str] | None = None
    name: str | None = "name"

    def __post_init__(self) -> None:
        if self.depth_columns is None:
            self.depth_columns = detect_depth_columns(
                self.frame.columns, self.x, self.y, self.elevation
            )
        missing = [c for c in (self.x, self.y) if c not in self.frame.columns]
        if missing:
            raise ValueError(f"required column(s) not found in data: {missing}")
        for column in self.depth_columns:
            if column not in self.frame.columns:
                raise ValueError(f"depth column {column!r} not found in data")
        if not self.depth_columns:
            raise ValueError(
                "no depth columns detected; name columns like '10m' or pass "
                "depth_columns explicitly"
            )
        self.frame = self.frame.copy()

    @property
    def depths(self) -> np.ndarray:
        """Depth of each depth column, in metres, ascending."""
        return np.array([parse_depth(c) for c in self.depth_columns], dtype=float)

    @property
    def has_elevation(self) -> bool:
        return self.elevation is not None

    @property
    def n_stations(self) -> int:
        return len(self.frame)

    def coordinates(self) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
        x = self.frame[self.x].to_numpy(dtype=float)
        y = self.frame[self.y].to_numpy(dtype=float)
        z = (
            self.frame[self.elevation].to_numpy(dtype=float)
            if self.has_elevation
            else None
        )
        return x, y, z

    def values(self, column: str) -> np.ndarray:
        """Resistivity values of one column; non-numeric entries become NaN."""
        return pd.to_numeric(self.frame[column], errors="coerce").to_numpy(dtype=float)

    def __repr__(self) -> str:
        return (
            f"StationData(n_stations={self.n_stations}, "
            f"depth_columns={self.depth_columns}, elevation={self.elevation!r})"
        )


def load_stations(
    path: str | Path,
    x: str = "X",
    y: str = "Y",
    elevation: str | None = "Z",
    depth_columns: list[str] | None = None,
    sheet_name: str | int = 0,
) -> StationData:
    """Load station data from an Excel (.xlsx/.xls) or CSV file.

    If `elevation` is given but the column is missing, a warning is issued and
    the topography is treated as flat (zero elevation).
    """
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xls"):
        frame = pd.read_excel(path, sheet_name=sheet_name)
    elif path.suffix.lower() == ".csv":
        frame = pd.read_csv(path)
    else:
        raise ValueError(f"unsupported file type: {path.suffix!r} (use .xlsx, .xls or .csv)")

    if elevation is not None and elevation not in frame.columns:
        warnings.warn(
            f"elevation column {elevation!r} not found in {path.name}; "
            "topography set to zero elevation",
            stacklevel=2,
        )
        elevation = None
    return StationData(
        frame, x=x, y=y, elevation=elevation, depth_columns=depth_columns
    )


def save_table(frame: pd.DataFrame, path: str | Path) -> None:
    """Write a DataFrame to .csv, .xlsx or .xls, chosen by file extension."""
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xls"):
        frame.to_excel(path, index=False)
    elif path.suffix.lower() == ".csv":
        frame.to_csv(path, index=False)
    else:
        raise ValueError(f"unsupported file type: {path.suffix!r} (use .xlsx, .xls or .csv)")
