"""Synthetic demo dataset generator.

The dataset is clearly synthetic: smooth topography, a conductive basin, a
deep resistive basement and a mid-depth resistive body, with a few bad values
(NaN and negatives) to exercise the masking. It exists so the package can be
tried and tested without a real survey file.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

DEFAULT_DEPTHS = np.geomspace(1.0, 500.0, 16)


def demo_dataset(
    n_stations: int = 50,
    seed: int = 7,
    depths: np.ndarray | None = None,
    xlim: tuple[float, float] = (0.0, 10_000.0),
    ylim: tuple[float, float] = (0.0, 10_000.0),
) -> pd.DataFrame:
    """Return a synthetic station table with columns X, Y, Z, name and one per depth."""
    rng = np.random.default_rng(seed)
    depths = np.asarray(depths, dtype=float) if depths is not None else DEFAULT_DEPTHS

    side = int(np.ceil(np.sqrt(n_stations)))
    gx = np.linspace(xlim[0] + 500.0, xlim[1] - 500.0, side)
    gy = np.linspace(ylim[0] + 500.0, ylim[1] - 500.0, side)
    gx_grid, gy_grid = np.meshgrid(gx, gy)
    x = (gx_grid + rng.normal(0.0, 200.0, gx_grid.shape)).ravel()[:n_stations]
    y = (gy_grid + rng.normal(0.0, 200.0, gy_grid.shape)).ravel()[:n_stations]

    def ridge(cx, cy, sigma, amp):
        return amp * np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * sigma**2))

    elevation = (
        900.0
        + ridge(5_500.0, 4_200.0, 2_800.0, 350.0)
        + ridge(2_500.0, 7_500.0, 1_500.0, 250.0)
        - ridge(8_000.0, 2_000.0, 1_200.0, 150.0)
        + rng.normal(0.0, 5.0, x.shape)
    )

    def log10_resistivity(xx, yy, depth):
        base = 2.0
        basin = -0.9 * np.exp(-depth / 60.0) * np.exp(
            -((xx - 5_200.0) ** 2 + (yy - 4_800.0) ** 2) / (2 * 2_500.0**2)
        )
        basement = 0.7 * (1.0 - np.exp(-depth / 700.0))
        body = 0.5 * np.exp(-depth / 350.0) * np.exp(
            -((xx - 3_000.0) ** 2 + (yy - 2_600.0) ** 2) / (2 * 3_000.0**2)
        )
        return base + basin + basement + body

    table: dict[str, np.ndarray] = {
        "name": np.array([f"S{i + 1:02d}" for i in range(n_stations)]),
        "X": x,
        "Y": y,
        "Z": elevation,
    }
    for depth in depths:
        rho = 10.0 ** log10_resistivity(x, y, depth)
        rho = rho * 10.0 ** rng.normal(0.0, 0.03, x.shape)
        bad = rng.random(x.shape)
        rho[bad < 0.005] = -1.0  # negative flags, as found in raw data
        rho[(bad >= 0.005) & (bad < 0.02)] = np.nan
        table[f"{depth:g}m"] = rho

    return pd.DataFrame(table)


def write_demo_dataset(
    path: str, n_stations: int = 50, seed: int = 7, depths: np.ndarray | None = None
) -> pd.DataFrame:
    """Write the synthetic demo dataset to an .xlsx or .csv file."""
    frame = demo_dataset(n_stations=n_stations, seed=seed, depths=depths)
    if str(path).lower().endswith(".csv"):
        frame.to_csv(path, index=False)
    else:
        frame.to_excel(path, index=False)
    return frame
