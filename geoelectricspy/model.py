"""Topography-draped 3D resistivity models built from station data."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import grid as _grid
from .io import StationData, parse_depth


def _interp_in_depth(
    profiles: np.ndarray,
    depths: np.ndarray,
    query: np.ndarray,
    method: str = "loglinear",
) -> np.ndarray:
    """Interpolate per-node depth profiles between the measured levels.

    Parameters
    ----------
    profiles : (nx, ny, nd) resistivity at the measured depth levels.
    depths : (nd,) measured depths in metres.
    query : (nq,) target depths in metres.
    method : "loglinear" (geometric interpolation, the resistivity default),
        "linear" (arithmetic in depth) or "pchip" (monotone cubic in
        log-depth, smooths kinks between levels while preserving the data
        values and monotonicity - tomographic style).

    Returns
    -------
    (nx, ny, nq) array; NaN where the bracketing measured values are invalid.
    """
    if method not in ("loglinear", "linear", "pchip"):
        raise ValueError(
            f"unknown depth method {method!r}; choose from 'loglinear', 'linear', 'pchip'"
        )
    query = np.asarray(query, dtype=float)

    if method == "pchip":
        from scipy.interpolate import PchipInterpolator

        log_d = np.log(depths)
        log_profiles = np.log(profiles)
        nx, ny, _ = profiles.shape
        out = np.full((nx, ny, len(query)), np.nan)
        flat = log_profiles.reshape(nx * ny, -1)
        n_valid = np.isfinite(flat).sum(axis=1)
        for i in np.flatnonzero(n_valid >= 2):
            row = flat[i]
            ok = np.isfinite(row)
            interp = PchipInterpolator(log_d[ok], row[ok], extrapolate=False)
            out[i // ny, i % ny, :] = np.exp(interp(np.log(query)))
        return out

    x0 = depths if method == "linear" else np.log(depths)
    qv = query if method == "linear" else np.log(query)
    lower = np.searchsorted(depths, query, side="right") - 1
    out = np.full(profiles.shape[:2] + (len(query),), np.nan)
    for i, (q, k) in enumerate(zip(qv, lower)):
        if k < 0 or k >= len(depths) - 1:
            if k == len(depths) - 1 and q == x0[-1]:
                out[..., i] = profiles[..., -1]
            continue
        weight = (q - x0[k]) / (x0[k + 1] - x0[k])
        v0, v1 = profiles[..., k], profiles[..., k + 1]
        if weight == 0.0:
            result = v0
        elif weight == 1.0:
            result = v1
        elif method == "linear":
            result = (1.0 - weight) * v0 + weight * v1
        else:
            with np.errstate(divide="ignore", invalid="ignore"):
                result = np.exp((1.0 - weight) * np.log(v0) + weight * np.log(v1))
        out[..., i] = result
    return out


class LayerModel:
    """3D resistivity model with one grid per depth level, draped under topography.

    Each depth level is interpreted as "metres below the ground surface", so
    its interface elevation is ``topography(x, y) - depth``. Resistivity is
    interpolated per level onto a shared regular grid; coverage outside the
    station convex hull is masked.

    Parameters
    ----------
    data : StationData
    shape : grid size (nx, ny)
    method : "linear", "cubic", "nearest" or "rbf"
    clip : "range" to clip interpolated values to the measured range, else None
    positive : exclude non-positive (bad data) values from the interpolation
    radius : optional maximum distance (data units) from a station
    grid_margin : fraction of the extent added around the grid
    """

    def __init__(
        self,
        data: StationData,
        shape: tuple[int, int] = (100, 100),
        method: str = "cubic",
        clip: str | None = "range",
        positive: bool = True,
        radius: float | None = None,
        grid_margin: float = 0.0,
    ) -> None:
        self.data = data
        self.shape = tuple(shape)
        self.method = method
        self.depths = data.depths

        x, y, elevation = data.coordinates()
        self.grid_x, self.grid_y = _grid.regular_grid(x, y, shape=shape, margin=grid_margin)
        self.coverage = _grid.coverage_mask(x, y, self.grid_x, self.grid_y, radius=radius)

        if elevation is not None:
            topo = _grid.interpolate_slice(
                x, y, elevation, self.grid_x, self.grid_y,
                method="linear", clip="range", positive=False,
            )
        else:
            topo = np.zeros_like(self.grid_x)
        self.topography = np.where(self.coverage, topo, np.nan)

        self.slices: dict[float, np.ndarray] = {}
        for column in data.depth_columns:
            values = data.values(column)
            level = _grid.interpolate_slice(
                x, y, values, self.grid_x, self.grid_y,
                method=method, clip=clip, positive=positive,
            )
            self.slices[parse_depth(column)] = np.where(self.coverage, level, np.nan)

    @property
    def x(self) -> np.ndarray:
        return self.grid_x[:, 0]

    @property
    def y(self) -> np.ndarray:
        return self.grid_y[0, :]

    @property
    def interfaces(self) -> dict[float, np.ndarray]:
        """Absolute elevation of every depth level: topography minus depth."""
        return {d: self.topography - d for d in self.depths}

    def _profiles(self) -> np.ndarray:
        return np.stack([self.slices[d] for d in self.depths], axis=-1)

    def slice(
        self, depth: float | np.ndarray, depth_method: str = "loglinear"
    ) -> np.ndarray:
        """Resistivity at `depth` metres below the topography.

        Values between measured levels are obtained by interpolating each
        grid node's depth profile (`depth_method`: "loglinear", "linear" or
        "pchip"). A scalar returns (nx, ny); an array of depths returns
        (nx, ny, len(depth)).
        """
        depths = np.atleast_1d(np.asarray(depth, dtype=float))
        if depths.min() < self.depths[0] or depths.max() > self.depths[-1]:
            raise ValueError(
                f"depth {depth} outside measured range "
                f"[{self.depths[0]}, {self.depths[-1]}] m"
            )
        result = _interp_in_depth(
            self._profiles(), self.depths, depths, method=depth_method
        )
        return result if np.ndim(depth) else result[..., 0]

    def volume(
        self,
        z_levels: np.ndarray | None = None,
        nz: int = 50,
        depth_method: str = "loglinear",
    ) -> "VolumeGrid":
        """Full 3D volume interpolated in depth below the topography.

        `z_levels` are depths below the surface (default: `nz` evenly spaced
        levels between the shallowest and deepest measured level).
        `depth_method` controls the between-layer interpolation: "loglinear"
        (geometric), "linear" (arithmetic) or "pchip" (monotone cubic in
        log-depth, tomographic-style smoothing between levels).
        """
        if z_levels is None:
            z_levels = np.linspace(self.depths[0], self.depths[-1], nz)
        z_levels = np.asarray(z_levels, dtype=float)
        values = _interp_in_depth(
            self._profiles(), self.depths, z_levels, method=depth_method
        )
        return VolumeGrid(self.grid_x, self.grid_y, z_levels, values, self.topography)

    def _node_table(self, depths: np.ndarray, values: np.ndarray) -> pd.DataFrame:
        nx, ny, nz = values.shape
        gx, gy, gz = np.meshgrid(
            self.grid_x[:, 0], self.grid_y[0, :], depths, indexing="ij"
        )
        elevation = self.topography[..., None] - depths[None, None, :]
        return pd.DataFrame(
            {
                "x": gx.ravel(),
                "y": gy.ravel(),
                "depth_m": gz.ravel(),
                "elevation_m": elevation.ravel(),
                "resistivity_ohm_m": values.ravel(),
            }
        )

    def to_dataframe(self) -> pd.DataFrame:
        """Long-form table of every grid node: x, y, depth, elevation, resistivity."""
        values = self._profiles()
        return self._node_table(self.depths, values)

    def to_csv(self, path: str) -> None:
        self.to_dataframe().to_csv(path, index=False)

    def to_excel(self, path: str) -> None:
        self.to_dataframe().to_excel(path, index=False)

    def to_xarray(self):
        """xarray Dataset with resistivity (depth, x, y) and topography (x, y)."""
        xr = _import_xarray()
        resistivity = xr.DataArray(
            np.transpose(self._profiles(), (2, 0, 1)),
            coords={"depth": ("depth", self.depths), "x": ("x", self.x), "y": ("y", self.y)},
            dims=("depth", "x", "y"),
            name="resistivity",
            attrs={"units": "ohm m"},
        )
        topography = xr.DataArray(
            self.topography,
            coords={"x": ("x", self.x), "y": ("y", self.y)},
            dims=("x", "y"),
            name="topography",
            attrs={"units": "m"},
        )
        dataset = xr.Dataset({"resistivity": resistivity, "topography": topography})
        dataset["interface_elevation"] = topography - resistivity.depth
        return dataset

    def to_netcdf(self, path: str) -> None:
        self.to_xarray().to_netcdf(path)

    def __repr__(self) -> str:
        return (
            f"LayerModel(shape={self.shape}, depths={len(self.depths)} levels "
            f"[{self.depths[0]:g}..{self.depths[-1]:g}] m, method={self.method!r})"
        )


@dataclass
class VolumeGrid:
    """Interpolated 3D volume: resistivity on (x, y, depth-below-topography)."""

    grid_x: np.ndarray
    grid_y: np.ndarray
    z_levels: np.ndarray
    values: np.ndarray
    topography: np.ndarray | None = None

    @property
    def x(self) -> np.ndarray:
        return self.grid_x[:, 0]

    @property
    def y(self) -> np.ndarray:
        return self.grid_y[0, :]

    def to_dataframe(self) -> pd.DataFrame:
        nx, ny, nz = self.values.shape
        gx, gy, gz = np.meshgrid(
            self.grid_x[:, 0], self.grid_y[0, :], self.z_levels, indexing="ij"
        )
        topo = (
            self.topography
            if self.topography is not None
            else np.zeros((nx, ny))
        )
        elevation = topo[..., None] - self.z_levels[None, None, :]
        return pd.DataFrame(
            {
                "x": gx.ravel(),
                "y": gy.ravel(),
                "depth_m": gz.ravel(),
                "elevation_m": elevation.ravel(),
                "resistivity_ohm_m": self.values.ravel(),
            }
        )

    def to_csv(self, path: str) -> None:
        self.to_dataframe().to_csv(path, index=False)

    def to_excel(self, path: str) -> None:
        self.to_dataframe().to_excel(path, index=False)

    def to_xarray(self):
        xr = _import_xarray()
        return xr.DataArray(
            self.values,
            coords={
                "x": ("x", self.x),
                "y": ("y", self.y),
                "depth": ("depth", self.z_levels),
            },
            dims=("x", "y", "depth"),
            name="resistivity",
            attrs={"units": "ohm m", "long_name": "resistivity below topography"},
        )

    def to_netcdf(self, path: str) -> None:
        self.to_xarray().to_netcdf(path)


def _import_xarray():
    try:
        import xarray as xr
    except ImportError as exc:
        raise ImportError(
            "xarray is required for netCDF export; install with `pip install xarray`"
        ) from exc
    return xr
