import matplotlib

matplotlib.use("Agg")

import numpy as np
import pandas as pd
import pytest

from geoelectricspy.io import StationData


@pytest.fixture
def stations():
    """30 stations on a tilted plane with a smooth, positive resistivity field."""
    rng = np.random.default_rng(42)
    n = 30
    x = rng.uniform(0.0, 1000.0, n)
    y = rng.uniform(0.0, 1000.0, n)
    z = 100.0 + 0.1 * x + 0.05 * y
    table = {
        "X": x,
        "Y": y,
        "Z": z,
        "name": [f"S{i:02d}" for i in range(n)],
    }
    for depth in (10.0, 21.5, 46.4, 100.0):
        rho = 50.0 * (1.0 + x / 1000.0) * np.exp(-depth / 100.0) + 10.0
        rho = rho + rng.normal(0.0, 0.5, n)
        table[f"{depth:g}m"] = rho
    return StationData(pd.DataFrame(table))
