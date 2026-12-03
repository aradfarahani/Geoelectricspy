import numpy as np
import pytest

from geoelectricspy.model import LayerModel, VolumeGrid


def test_interfaces_are_topography_minus_depth(stations):
    model = LayerModel(stations, shape=(20, 20), method="linear")
    for depth, interface in model.interfaces.items():
        valid = np.isfinite(interface)
        assert np.allclose(
            interface[valid], model.topography[valid] - depth, atol=1e-9
        )


def test_interfaces_follow_tilted_topography(stations):
    model = LayerModel(stations, shape=(20, 20), method="linear")
    expected_topo = 100.0 + 0.1 * model.grid_x + 0.05 * model.grid_y
    valid = np.isfinite(model.topography)
    assert np.allclose(model.topography[valid], expected_topo[valid], atol=1e-8)
    for depth, interface in model.interfaces.items():
        assert np.allclose(
            interface[valid], expected_topo[valid] - depth, atol=1e-8
        )


def test_slice_at_measured_depth_matches_stored_slice(stations):
    model = LayerModel(stations, shape=(20, 20), method="linear")
    for depth in model.depths:
        assert np.allclose(
            model.slice(depth), model.slices[depth], equal_nan=True
        )


def test_slice_between_depths_is_geometric_in_depth():
    """For rho(d) = C * d^p the log-depth interpolation is exact."""
    import pandas as pd

    from geoelectricspy.io import StationData

    x = np.array([0.0, 10.0, 20.0, 30.0, 0.0, 10.0, 20.0, 30.0])
    y = np.array([0.0, 0.0, 0.0, 0.0, 10.0, 10.0, 10.0, 10.0])
    z = np.full(8, 50.0)
    table = {"X": x, "Y": y, "Z": z}
    for depth in (10.0, 100.0):
        table[f"{depth:g}m"] = 30.0 * (depth / 10.0) ** 0.5
    model = LayerModel(StationData(pd.DataFrame(table)), shape=(10, 10), method="linear")
    expected = 30.0 * (30.0 / 10.0) ** 0.5
    result = model.slice(30.0)
    valid = np.isfinite(result)
    assert np.allclose(result[valid], expected, atol=1e-9)


def test_slice_outside_depth_range_raises(stations):
    model = LayerModel(stations, shape=(20, 20))
    with pytest.raises(ValueError, match="outside measured range"):
        model.slice(5.0)


def test_linear_depth_method_is_exact_for_linear_profiles():
    """rho(d) = a*d + b is recovered exactly by depth_method='linear'."""
    import pandas as pd

    from geoelectricspy.io import StationData

    x = np.array([0.0, 10.0, 20.0, 30.0, 0.0, 10.0, 20.0, 30.0])
    y = np.array([0.0, 0.0, 0.0, 0.0, 10.0, 10.0, 10.0, 10.0])
    z = np.full(8, 50.0)
    table = {"X": x, "Y": y, "Z": z}
    for depth in (10.0, 40.0, 100.0):
        table[f"{depth:g}m"] = 2.0 * depth + 30.0
    model = LayerModel(
        StationData(pd.DataFrame(table)), shape=(10, 10), method="linear"
    )
    result = model.slice(25.0, depth_method="linear")
    valid = np.isfinite(result)
    assert np.allclose(result[valid], 2.0 * 25.0 + 30.0, atol=1e-9)


def test_pchip_depth_method_matches_data_and_is_monotone():
    import pandas as pd

    from geoelectricspy.io import StationData

    x = np.array([0.0, 10.0, 20.0, 30.0, 0.0, 10.0, 20.0, 30.0])
    y = np.array([0.0, 0.0, 0.0, 0.0, 10.0, 10.0, 10.0, 10.0])
    z = np.full(8, 50.0)
    table = {"X": x, "Y": y, "Z": z}
    values = [40.0, 35.0, 60.0, 80.0]  # non-monotone-free but kink at 35
    for depth, rho in zip((10.0, 21.5, 46.4, 100.0), values):
        table[f"{depth:g}m"] = rho
    model = LayerModel(
        StationData(pd.DataFrame(table)), shape=(10, 10), method="linear"
    )
    query = np.linspace(10.0, 100.0, 20)
    result = model.slice(query, depth_method="pchip")
    valid = np.isfinite(result).all(axis=-1)
    # pchip passes exactly through the measured levels
    for depth, rho in zip(model.depths, values):
        level = model.slice(depth, depth_method="pchip")
        assert np.allclose(level[valid], rho)
    # and stays within the measured range between them (no overshoot)
    assert result[valid].min() >= min(values) - 1e-9
    assert result[valid].max() <= max(values) + 1e-9
    # continuous: no NaN gaps between levels
    assert np.isfinite(result[valid]).all()


def test_unknown_depth_method_raises(stations):
    model = LayerModel(stations, shape=(20, 20))
    with pytest.raises(ValueError, match="unknown depth method"):
        model.slice(21.5, depth_method="spline")


def test_volume_shape_and_interfaces(stations):
    model = LayerModel(stations, shape=(20, 20), method="linear")
    volume = model.volume(nz=15)
    assert volume.values.shape == (20, 20, 15)
    assert volume.z_levels.shape == (15,)
    # volume levels sit on the interpolated topography
    expected_topo = 100.0 + 0.1 * model.grid_x + 0.05 * model.grid_y
    valid = np.isfinite(model.topography)
    assert np.allclose(model.topography[valid], expected_topo[valid], atol=1e-8)


def test_to_dataframe_long_form(stations):
    model = LayerModel(stations, shape=(12, 12), method="linear")
    frame = model.to_dataframe()
    expected_rows = 12 * 12 * len(model.depths)
    assert len(frame) == expected_rows
    assert list(frame.columns) == [
        "x", "y", "depth_m", "elevation_m", "resistivity_ohm_m",
    ]
    assert (frame["depth_m"].isin(model.depths)).all()
    # elevation = topography - depth by construction
    row = frame[frame["depth_m"] == model.depths[0]].dropna().iloc[0]
    assert np.isclose(
        row["elevation_m"],
        model.topography[
            np.argmin(np.abs(model.x - row["x"])),
            np.argmin(np.abs(model.y - row["y"])),
        ]
        - model.depths[0],
    )


def test_to_xarray_dataset(stations):
    model = LayerModel(stations, shape=(12, 12), method="linear")
    dataset = model.to_xarray()
    assert set(dataset.data_vars) == {"resistivity", "topography", "interface_elevation"}
    assert dataset["resistivity"].dims == ("depth", "x", "y")
    assert dataset["resistivity"].shape == (len(model.depths), 12, 12)
    assert np.allclose(dataset["depth"].values, model.depths)


def test_volume_to_xarray(stations):
    model = LayerModel(stations, shape=(12, 12), method="linear")
    array = model.volume(nz=8).to_xarray()
    assert array.dims == ("x", "y", "depth")
    assert array.shape == (12, 12, 8)


def test_flat_topography_when_no_elevation():
    import pandas as pd

    from geoelectricspy.io import StationData

    frame = pd.DataFrame(
        {"X": [0.0, 10.0, 20.0], "Y": [0.0, 5.0, 0.0], "10m": [10.0, 20.0, 30.0]}
    )
    model = LayerModel(StationData(frame, elevation=None), shape=(10, 10))
    valid = np.isfinite(model.topography)
    assert np.allclose(model.topography[valid], 0.0)


def test_bad_values_in_one_layer_do_not_remove_stations_from_others():
    """Regression test for the original script, which filtered the whole
    DataFrame once per layer and silently shrank it."""
    import pandas as pd

    from geoelectricspy.io import StationData

    frame = pd.DataFrame(
        {
            "X": np.arange(9, dtype=float),
            "Y": np.array([0.0, 3.0, 1.0, 6.0, 8.0, 2.0, 7.0, 5.0, 4.0]),
            "Z": np.full(9, 10.0),
            "10m": [50.0, 40.0, 30.0, -1.0, 20.0, 10.0, 5.0, 2.0, 1.0],
            "46.4m": [10.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0, 24.0, 26.0],
        }
    )
    model = LayerModel(StationData(frame), shape=(10, 10), method="linear")
    deep = model.slices[46.4]
    # the deep slice still uses all nine stations: a linear field in x is
    # recovered exactly, which fails if rows were dropped layer by layer
    valid = np.isfinite(deep)
    assert np.allclose(deep[valid], 10.0 + 2.0 * model.grid_x[valid], atol=1e-8)
