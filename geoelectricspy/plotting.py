"""Plotting of topography-draped resistivity models."""

from __future__ import annotations

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm, Normalize
from scipy.spatial import cKDTree

CMAP = "rainbow"


def _data_range(model, log: bool) -> tuple[float, float]:
    finite = [
        slice_[np.isfinite(slice_)] for slice_ in model.slices.values() if np.isfinite(slice_).any()
    ]
    if not finite:
        return 1.0, 10.0
    values = np.concatenate(finite)
    if log:
        values = values[values > 0]
        return float(np.percentile(values, 2)), float(np.percentile(values, 98))
    return float(np.nanmin(values)), float(np.nanmax(values))


def _norm(vmin: float, vmax: float, log: bool):
    if log:
        return LogNorm(vmin=max(vmin, 1e-6), vmax=max(vmax, vmin * 10))
    return Normalize(vmin=vmin, vmax=vmax)


def _facecolors(values: np.ndarray, cmap, norm, alpha: float = 0.95) -> np.ndarray:
    """RGBA face colors for plot_surface; invalid nodes are transparent."""
    rgba = cmap(norm(values))
    rgba[..., 3] = np.where(np.isfinite(values), alpha, 0.0)
    return rgba


def _surface(ax, x, y, z, facecolors):
    return ax.plot_surface(
        x, y, z, facecolors=facecolors, linewidth=0, antialiased=False, shade=False
    )


def plot_slices(
    model,
    depths: list[float] | None = None,
    ax=None,
    cmap: str = CMAP,
    log: bool = False,
    topo: bool = True,
    colorbar: bool = True,
    vmin: float | None = None,
    vmax: float | None = None,
    figsize: tuple[float, float] = (10, 7),
):
    """3D view of the resistivity depth levels draped under the topography.

    Each level is a surface at ``topography(x, y) - depth`` colored by its
    interpolated resistivity; the ground surface is shown in gray.
    """
    if depths is None:
        depths = list(model.depths)
    if vmin is None or vmax is None:
        vmin_default, vmax_default = _data_range(model, log)
        vmin = vmin_default if vmin is None else vmin
        vmax = vmax_default if vmax is None else vmax

    if ax is None:
        fig = plt.figure(figsize=figsize)
        ax = fig.add_subplot(111, projection="3d")
    else:
        fig = ax.figure

    norm = _norm(vmin, vmax, log)
    cm = plt.get_cmap(cmap)

    if topo:
        gray = np.full(model.topography.shape + (4,), 0.75)
        gray[..., 3] = np.where(np.isfinite(model.topography), 0.35, 0.0)
        _surface(ax, model.grid_x, model.grid_y, model.topography, gray)

    for depth in depths:
        values = model.slices[depth]
        interface = model.interfaces[depth]
        _surface(
            ax, model.grid_x, model.grid_y, interface,
            _facecolors(values, cm, norm),
        )

    if colorbar:
        mappable = plt.cm.ScalarMappable(norm=norm, cmap=cm)
        fig.colorbar(mappable, ax=ax, shrink=0.6, pad=0.1, label="Resistivity (Ohm-m)")

    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (m)")
    ax.set_zlabel("Elevation (m)")
    return fig, ax


def plot_map(
    model,
    depth: float,
    ax=None,
    cmap: str = CMAP,
    log: bool = False,
    stations: bool = True,
    topo_contours: bool = True,
    colorbar: bool = True,
    vmin: float | None = None,
    vmax: float | None = None,
    figsize: tuple[float, float] = (8, 6.5),
):
    """Map view of the resistivity at `depth` metres below the surface."""
    if vmin is None or vmax is None:
        vmin_default, vmax_default = _data_range(model, log)
        vmin = vmin_default if vmin is None else vmin
        vmax = vmax_default if vmax is None else vmax

    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    values = model.slice(depth)
    mesh = ax.pcolormesh(
        model.grid_x, model.grid_y, values,
        cmap=cmap, norm=_norm(vmin, vmax, log), shading="auto",
    )
    if topo_contours:
        ax.contour(
            model.grid_x, model.grid_y, model.topography,
            colors="k", linewidths=0.6, alpha=0.6,
        )
    if stations:
        sx, sy, _ = model.data.coordinates()
        ax.plot(sx, sy, "k.", ms=2, label=f"stations (n={len(sx)})")
        ax.legend(loc="lower right", framealpha=0.8)
    if colorbar:
        fig.colorbar(mesh, ax=ax, label="Resistivity (Ohm-m)")

    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (m)")
    ax.set_title(f"Resistivity at {depth:g} m below surface")
    ax.set_aspect("equal", adjustable="box")
    return fig, ax


def plot_section(
    model,
    axis: str = "y",
    at: float | None = None,
    ax=None,
    cmap: str = CMAP,
    log: bool = False,
    nz: int = 60,
    depth_levels: bool = True,
    colorbar: bool = True,
    vmin: float | None = None,
    vmax: float | None = None,
    figsize: tuple[float, float] = (9, 5),
):
    """Vertical cross-section through the volume along a fixed x or y line.

    `axis="y"` cuts along y at `at` in x; `axis="x"` cuts along x at `at` in y.
    Depth levels follow the topography, so the section shows true draped
    geometry (vertical exaggeration is not applied).
    """
    if axis not in ("x", "y"):
        raise ValueError(f"axis must be 'x' or 'y', got {axis!r}")
    if vmin is None or vmax is None:
        vmin_default, vmax_default = _data_range(model, log)
        vmin = vmin_default if vmin is None else vmin
        vmax = vmax_default if vmax is None else vmax

    volume = model.volume(nz=nz)
    if axis == "y":
        if at is None:
            at = float(volume.x[len(volume.x) // 2])
        index = int(np.argmin(np.abs(volume.x - at)))
        section = volume.values[index, :, :].T  # (nz, ny)
        horizontal = volume.y
        topo = volume.topography[index, :]
        coord_label = f"Y (m), X = {volume.x[index]:g} m"
    else:
        if at is None:
            at = float(volume.y[len(volume.y) // 2])
        index = int(np.argmin(np.abs(volume.y - at)))
        section = volume.values[:, index, :].T  # (nz, nx)
        horizontal = volume.x
        topo = volume.topography[:, index]
        coord_label = f"X (m), Y = {volume.y[index]:g} m"

    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    ground = np.where(np.isfinite(topo), topo, 0.0)
    horizontal_grid, depth_grid = np.meshgrid(horizontal, volume.z_levels)
    elevation = ground[None, :] - depth_grid  # draped: each row follows topography

    mesh = ax.pcolormesh(
        horizontal_grid, elevation, section,
        cmap=cmap, norm=_norm(vmin, vmax, log), shading="auto",
    )
    ax.plot(horizontal, ground, color="k", lw=1.4, label="ground surface")
    if depth_levels:
        for depth in model.depths:
            ax.plot(
                horizontal, ground - depth,
                color="0.35", lw=0.4, ls=":", zorder=3,
            )
    if colorbar:
        fig.colorbar(mesh, ax=ax, label="Resistivity (Ohm-m)")

    ax.set_xlabel(coord_label)
    ax.set_ylabel("Elevation (m)")
    ax.set_title(f"Cross-section at {at:g} m")
    return fig, ax


def plot_profile(
    model,
    x: float,
    y: float,
    ax=None,
    show_station: bool = True,
    figsize: tuple[float, float] = (7, 5),
):
    """1D resistivity-depth profile at a location, with the nearest station."""
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    ix = int(np.argmin(np.abs(model.x - x)))
    iy = int(np.argmin(np.abs(model.y - y)))

    fine_depths = np.geomspace(model.depths[0], model.depths[-1], 100)
    curve = model.slice(fine_depths)[ix, iy, :]
    ax.semilogx(fine_depths, curve, "-", lw=2, label="model")

    if show_station:
        sx, sy, _ = model.data.coordinates()
        _, station = cKDTree(np.column_stack([sx, sy])).query([x, y])
        station_values = np.array(
            [model.data.values(c)[station] for c in model.data.depth_columns]
        )
        ax.semilogx(model.depths, station_values, "o", ms=5, label="nearest station")

    ax.set_xlabel("Depth below surface (m)")
    ax.set_ylabel("Resistivity (Ohm-m)")
    ax.set_title(f"Profile at X={model.x[ix]:g} m, Y={model.y[iy]:g} m")
    ax.legend()
    return fig, ax
