"""Interpolation of scattered station data onto regular grids."""

from __future__ import annotations

import warnings

import numpy as np
from scipy.interpolate import RBFInterpolator, griddata
from scipy.spatial import Delaunay, cKDTree

INTERP_METHODS = ("linear", "cubic", "nearest", "rbf")


def regular_grid(
    x: np.ndarray,
    y: np.ndarray,
    shape: tuple[int, int] = (100, 100),
    margin: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Evenly spaced grid covering the station extent, optionally padded by `margin`."""
    x0, x1 = float(np.nanmin(x)), float(np.nanmax(x))
    y0, y1 = float(np.nanmin(y)), float(np.nanmax(y))
    dx = (x1 - x0) * margin
    dy = (y1 - y0) * margin
    gx, gy = np.meshgrid(
        np.linspace(x0 - dx, x1 + dx, shape[0]),
        np.linspace(y0 - dy, y1 + dy, shape[1]),
        indexing="ij",
    )
    return gx, gy


def coverage_mask(
    x: np.ndarray,
    y: np.ndarray,
    grid_x: np.ndarray,
    grid_y: np.ndarray,
    radius: float | None = None,
) -> np.ndarray:
    """Mask of grid nodes inside the convex hull of the stations.

    With `radius`, nodes further than `radius` (data units) from the nearest
    station are also masked, which trims hull corners where no data supports
    the interpolation.
    """
    points = np.column_stack([np.asarray(x, dtype=float), np.asarray(y, dtype=float)])
    if len(points) < 3:
        return np.zeros(grid_x.shape, dtype=bool)
    inside = (
        Delaunay(points).find_simplex(
            np.column_stack([grid_x.ravel(), grid_y.ravel()])
        )
        >= 0
    )
    mask = inside.reshape(grid_x.shape)
    if radius is not None:
        tree = cKDTree(points)
        dist, _ = tree.query(np.column_stack([grid_x.ravel(), grid_y.ravel()]))
        mask &= (dist <= radius).reshape(grid_x.shape)
    return mask


def interpolate_slice(
    x: np.ndarray,
    y: np.ndarray,
    values: np.ndarray,
    grid_x: np.ndarray,
    grid_y: np.ndarray,
    method: str = "cubic",
    clip: str | None = "range",
    positive: bool = True,
) -> np.ndarray:
    """Interpolate one scalar field onto a regular grid.

    Points with non-finite coordinates/values are excluded; with
    `positive=True` non-positive values (bad data flags) are excluded as well.
    Excluded points do not remove the stations from other fields, so every
    layer keeps the full station set.

    `method` is one of "linear", "cubic", "nearest" or "rbf" (thin-plate
    spline). With `clip="range"` the result is clipped to the valid data
    range, which suppresses cubic overshoot. Returns NaN outside the convex
    hull of the input points.
    """
    if method not in INTERP_METHODS:
        raise ValueError(f"unknown method {method!r}; choose from {INTERP_METHODS}")

    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    v = np.asarray(values, dtype=float)

    valid = np.isfinite(x) & np.isfinite(y) & np.isfinite(v)
    if positive:
        valid &= v > 0
    if valid.sum() < 3:
        return np.full(grid_x.shape, np.nan)

    points = np.column_stack([x[valid], y[valid]])
    vals = v[valid]
    targets = np.column_stack([grid_x.ravel(), grid_y.ravel()])

    if method == "rbf":
        interp = RBFInterpolator(
            points,
            vals,
            kernel="thin_plate_spline",
            smoothing=0.0,
            neighbors=min(50, len(vals)),
        )
        result = interp(targets).reshape(grid_x.shape)
    else:
        fallbacks = {
            "cubic": ("cubic", "linear", "nearest"),
            "linear": ("linear", "nearest"),
            "nearest": ("nearest",),
        }[method]
        for candidate in fallbacks:
            try:
                result = griddata(points, vals, (grid_x, grid_y), method=candidate)
                break
            except Exception:
                if candidate == fallbacks[-1]:
                    raise
                warnings.warn(
                    f"{candidate} interpolation failed (degenerate point set); "
                    f"falling back to {fallbacks[fallbacks.index(candidate) + 1]}",
                    stacklevel=2,
                )

    if clip == "range":
        result = np.clip(result, np.nanmin(vals), np.nanmax(vals))
    return result
