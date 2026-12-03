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


def register_manifest(
    manifest_path: str | Path,
    name: str,
    file: str,
    description: str = "",
) -> None:
    """Add (or replace) an entry in the viewer's datasets.json manifest."""
    manifest_path = Path(manifest_path)
    if manifest_path.exists():
        entries = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        entries = []
    entries = [e for e in entries if e.get("name") != name]
    entries.append({"name": name, "file": file, "description": description})
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8"
    )
