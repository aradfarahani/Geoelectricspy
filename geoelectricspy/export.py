"""Web-viewer export: compact JSON model files for the interactive viewer."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .model import LayerModel


def _clean(array: np.ndarray, decimals: int = 4):
    """Nested Python lists with non-finite entries replaced by None (JSON null)."""
    arr = np.asarray(array, dtype=float)
    rounded = np.round(arr, decimals)

    def convert(value):
        if isinstance(value, np.ndarray):
            return [convert(v) for v in value]
        if np.isscalar(value):
            return None if not np.isfinite(value) else float(value)
        return [convert(v) for v in value]

    return convert(rounded)


def model_to_web_dict(
    model: LayerModel,
    nz: int = 40,
    depth_method: str = "loglinear",
    name: str | None = None,
    description: str | None = None,
    source: str | None = None,
    synthetic: bool = False,
) -> dict:
    """JSON-serializable representation of a model for the web viewer."""
    volume = model.volume(nz=nz, depth_method=depth_method)
    stations = model.data
    sx, sy, sz = stations.coordinates()
    names = (
        list(stations.frame[stations.name].astype(str))
        if stations.name is not None and stations.name in stations.frame.columns
        else []
    )
    return {
        "meta": {
            "name": name or "Untitled model",
            "description": description or "",
            "source": source,
            "synthetic": bool(synthetic),
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "n_stations": stations.n_stations,
            "units": {
                "horizontal": "m",
                "depth": "m",
                "elevation": "m",
                "resistivity": "Ohm-m",
            },
        },
        "x": [float(v) for v in model.x],
        "y": [float(v) for v in model.y],
        "depth": [float(v) for v in volume.z_levels],
        "measured_depths": [float(v) for v in model.depths],
        "topography": _clean(model.topography),
        "resistivity": _clean(volume.values),
        "stations": {
            "x": _clean(sx),
            "y": _clean(sy),
            "z": _clean(sz) if sz is not None else [],
            "name": names,
        },
    }


def write_web_model(
    model: LayerModel,
    path: str | Path,
    nz: int = 40,
    depth_method: str = "loglinear",
    name: str | None = None,
    description: str | None = None,
    source: str | None = None,
    synthetic: bool = False,
) -> Path:
    """Write a model to a compact .json file readable by the web viewer."""
    path = Path(path)
    payload = model_to_web_dict(
        model,
        nz=nz,
        depth_method=depth_method,
        name=name,
        description=description,
        source=source,
        synthetic=synthetic,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, separators=(",", ":"))
    return path


def grid_to_web_dict(
    x,
    y,
    values,
    depth_m: float = 10.0,
    stations: dict | None = None,
    name: str | None = None,
    description: str | None = None,
    source: str | None = None,
    synthetic: bool = False,
) -> dict:
    """Viewer representation of a 2D gridded map as a single-level model.

    ``values[i, j]`` is the field at ``(x[i], y[j])``. The map is draped at
    ``depth_m`` below a flat reference plane: no topography is invented when
    the grid carries none. ``stations`` optionally holds the measurement
    locations as ``{"x": [...], "y": [...], "z": [...] | None, "name": [...]}``.
    """
    values = np.asarray(values, dtype=float)
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    nx, ny = values.shape
    if len(x) != nx or len(y) != ny:
        raise ValueError(
            f"values shape {values.shape} does not match x ({len(x)}) and "
            f"y ({len(y)})"
        )
    stations = stations or {}
    sx_raw = stations.get("x")
    sy_raw = stations.get("y")
    sz_raw = stations.get("z")
    names_raw = stations.get("name")
    sx = list(sx_raw) if sx_raw is not None else []
    sy = list(sy_raw) if sy_raw is not None else []
    sz = list(sz_raw) if sz_raw is not None else []
    names = list(names_raw) if names_raw is not None else []
    if sz and len(sz) == len(sx):
        sz_out = _clean(np.asarray(sz, dtype=float))
    else:
        sz_out = [0.0] * len(sx)
    return {
        "meta": {
            "name": name or "Gridded map",
            "description": description or "",
            "source": source,
            "synthetic": bool(synthetic),
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "n_stations": len(sx),
            "units": {
                "horizontal": "m",
                "depth": "m",
                "elevation": "m",
                "resistivity": "Ohm-m",
            },
        },
        "x": [float(v) for v in x],
        "y": [float(v) for v in y],
        "depth": [float(depth_m)],
        "measured_depths": [float(depth_m)],
        "topography": _clean(np.zeros((nx, ny))),
        "resistivity": _clean(values[:, :, None]),
        "stations": {
            "x": _clean(np.asarray(sx, dtype=float)),
            "y": _clean(np.asarray(sy, dtype=float)),
            "z": sz_out,
            "name": [str(v) for v in names],
        },
    }


def write_web_map(
    x,
    y,
    values,
    path: str | Path,
    depth_m: float = 10.0,
    stations: dict | None = None,
    name: str | None = None,
    description: str | None = None,
    source: str | None = None,
    synthetic: bool = False,
) -> Path:
    """Write a 2D gridded map to a compact .json file readable by the web viewer."""
    path = Path(path)
    payload = grid_to_web_dict(
        x,
        y,
        values,
        depth_m=depth_m,
        stations=stations,
        name=name,
        description=description,
        source=source,
        synthetic=synthetic,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, separators=(",", ":"))
    return path


def register_manifest(
    manifest_path: str | Path,
    name: str,
    file: str,
    description: str = "",
) -> None:
    """Add (or replace) an entry in the viewer's datasets.json manifest.

    Newly registered datasets go first, so the most recent one is the
    default shown by the viewer.
    """
    manifest_path = Path(manifest_path)
    if manifest_path.exists():
        entries = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        entries = []
    entries = [e for e in entries if e.get("name") != name]
    entries.insert(0, {"name": name, "file": file, "description": description})
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8"
    )
