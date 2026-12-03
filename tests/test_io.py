import numpy as np
import pandas as pd
import pytest

from geoelectricspy.io import (
    StationData,
    detect_depth_columns,
    load_stations,
    parse_depth,
)


def test_parse_depth():
    assert parse_depth("10m") == 10.0
    assert parse_depth("2.15m") == 2.15
    assert parse_depth(" 31.6 m ") == 31.6
    assert parse_depth("464M") == 464.0
    assert parse_depth("X") is None
    assert parse_depth("name") is None
    assert parse_depth("depth") is None


def test_detect_depth_columns_sorted_ascending():
    columns = ["X", "Y", "Z", "name", "100m", "2.15m", "46.4m", "10m"]
    detected = detect_depth_columns(columns)
    assert detected == ["2.15m", "10m", "46.4m", "100m"]
    assert "name" not in detected


def test_stationdata_missing_required_column_raises():
    frame = pd.DataFrame({"X": [1.0], "Z": [5.0], "10m": [20.0]})
    with pytest.raises(ValueError, match="required column"):
        StationData(frame)


def test_stationdata_without_depth_columns_raises():
    frame = pd.DataFrame({"X": [1.0], "Y": [2.0]})
    with pytest.raises(ValueError, match="no depth columns"):
        StationData(frame)


def test_stationdata_explicit_depth_columns():
    frame = pd.DataFrame(
        {"X": [1.0, 2.0], "Y": [3.0, 4.0], "top": [10.0, 20.0], "deep": [30.0, 40.0]}
    )
    data = StationData(frame, depth_columns=["top", "deep"])
    assert data.depth_columns == ["top", "deep"]


def test_load_stations_csv_roundtrip(tmp_path):
    frame = pd.DataFrame(
        {
            "X": [1.0, 2.0, 3.0],
            "Y": [0.0, 1.0, 2.0],
            "Z": [100.0, 101.0, 102.0],
            "name": ["a", "b", "c"],
            "10m": [50.0, 51.0, 52.0],
            "21.5m": [40.0, 41.0, 42.0],
        }
    )
    path = tmp_path / "data.csv"
    frame.to_csv(path, index=False)
    data = load_stations(path)
    assert data.n_stations == 3
    assert np.allclose(data.depths, [10.0, 21.5])
    assert np.allclose(data.values("10m"), [50.0, 51.0, 52.0])


def test_load_stations_missing_elevation_warns(tmp_path):
    frame = pd.DataFrame({"X": [1.0], "Y": [2.0], "10m": [30.0]})
    path = tmp_path / "data.csv"
    frame.to_csv(path, index=False)
    with pytest.warns(UserWarning, match="topography set to zero"):
        data = load_stations(path)
    assert not data.has_elevation


def test_load_stations_unsupported_type(tmp_path):
    path = tmp_path / "data.txt"
    path.write_text("X,Y\n1,2")
    with pytest.raises(ValueError, match="unsupported file type"):
        load_stations(path)


def test_load_netcdf_grid(tmp_path):
    from scipy.io import netcdf_file

    from geoelectricspy.io import load_netcdf_grid

    path = tmp_path / "grid.nc"
    with netcdf_file(path, "w") as handle:
        handle.createDimension("x", 5)
        handle.createDimension("y", 4)
        xv = handle.createVariable("x", "d", ("x",))
        yv = handle.createVariable("y", "d", ("y",))
        vv = handle.createVariable("Apparent_Resistivity", "d", ("y", "x"))
        xv[:] = np.arange(5, dtype=float)
        yv[:] = np.arange(4, dtype=float) + 10
        vv[:] = np.arange(20, dtype=float).reshape(4, 5)

    x, y, values = load_netcdf_grid(path)
    assert np.allclose(x, np.arange(5.0))
    assert np.allclose(y, np.arange(4.0) + 10)
    assert values.shape == (5, 4)  # (x, y) orientation regardless of file layout
    assert values[3, 2] == 13.0  # file value at y=2, x=3


def test_load_netcdf_grid_missing_variable(tmp_path):
    from scipy.io import netcdf_file

    from geoelectricspy.io import load_netcdf_grid

    path = tmp_path / "grid.nc"
    with netcdf_file(path, "w") as handle:
        handle.createDimension("x", 3)
        xv = handle.createVariable("x", "d", ("x",))
        xv[:] = [0.0, 1.0, 2.0]
    with pytest.raises(KeyError, match="no variable"):
        load_netcdf_grid(path)
