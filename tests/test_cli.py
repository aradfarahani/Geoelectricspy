import json

import numpy as np
import pandas as pd
import pytest

from geoelectricspy.cli import main
from geoelectricspy.io import load_stations


@pytest.fixture
def demo_file(tmp_path):
    path = tmp_path / "demo.xlsx"
    assert main(["demo", "-o", str(path), "--stations", "25", "--seed", "3"]) == 0
    return path


def test_demo_creates_loadable_dataset(demo_file):
    stations = load_stations(demo_file)
    assert stations.n_stations == 25
    assert len(stations.depth_columns) == 16
    assert np.isclose(stations.depths[0], 1.0)
    assert np.isclose(stations.depths[-1], 500.0)
    assert stations.has_elevation
    # bad-value flags are present, as in real field data
    values = stations.values(stations.depth_columns[3])
    assert (np.isnan(values) | (values <= 0)).any()


def test_interpolate_to_csv(demo_file, tmp_path):
    out = tmp_path / "model.csv"
    code = main(
        ["interpolate", str(demo_file), "-o", str(out), "--shape", "20,20"]
    )
    assert code == 0
    frame = pd.read_csv(out)
    assert list(frame.columns) == [
        "x", "y", "depth_m", "elevation_m", "resistivity_ohm_m",
    ]
    assert len(frame) > 0
    assert frame["resistivity_ohm_m"].notna().any()
    # interface elevation is topography minus depth
    assert (frame["elevation_m"] < frame["elevation_m"].max()).any()


def test_interpolate_volume_to_netcdf(demo_file, tmp_path):
    out = tmp_path / "volume.nc"
    code = main(
        ["interpolate", str(demo_file), "-o", str(out), "--shape", "15,15", "--nz", "12"]
    )
    assert code == 0
    import xarray as xr

    volume = xr.open_dataarray(out)
    assert volume.dims == ("x", "y", "depth")
    assert volume.shape == (15, 15, 12)


def test_interpolate_unsupported_output(demo_file, tmp_path):
    out = tmp_path / "model.txt"
    assert main(["interpolate", str(demo_file), "-o", str(out)]) == 2


def test_plot_map_saves_png(demo_file, tmp_path):
    out = tmp_path / "map.png"
    code = main(
        ["plot", str(demo_file), "--kind", "map", "--depth", "46.4", "-o", str(out)]
    )
    assert code == 0
    assert out.exists() and out.stat().st_size > 1000


def test_plot_slices_saves_png(demo_file, tmp_path):
    out = tmp_path / "slices.png"
    code = main(["plot", str(demo_file), "--kind", "slices", "-o", str(out)])
    assert code == 0
    assert out.exists() and out.stat().st_size > 1000


def test_plot_section_requires_position(demo_file, tmp_path):
    code = main(["plot", str(demo_file), "--kind", "section", "-o", "x.png"])
    assert code == 2


def test_plot_map_requires_depth(demo_file, tmp_path):
    code = main(["plot", str(demo_file), "--kind", "map", "-o", "x.png"])
    assert code == 2


def test_info_runs(demo_file, capsys):
    assert main(["info", str(demo_file)]) == 0
    output = capsys.readouterr().out
    assert "stations:" in output
    assert "depth levels:" in output


def test_export_web_json_and_manifest(demo_file, tmp_path):
    out = tmp_path / "web" / "models" / "demo.json"
    manifest = tmp_path / "web" / "datasets.json"
    code = main(
        [
            "export-web", str(demo_file), "-o", str(out),
            "--shape", "15,15", "--nz", "10",
            "--name", "Demo basin", "--description", "synthetic test",
            "--synthetic", "--manifest", str(manifest),
        ]
    )
    assert code == 0
    payload = json.loads(out.read_text())
    assert payload["meta"]["name"] == "Demo basin"
    assert payload["meta"]["synthetic"] is True
    assert len(payload["resistivity"]) == 15
    assert len(payload["depth"]) == 10
    entries = json.loads(manifest.read_text())
    assert entries[0]["name"] == "Demo basin"
    assert entries[0]["file"] == "models/demo.json"


def test_export_web_depth_methods(demo_file, tmp_path):
    for method in ("loglinear", "linear", "pchip"):
        out = tmp_path / f"model-{method}.json"
        code = main(
            ["export-web", str(demo_file), "-o", str(out),
             "--shape", "12,12", "--nz", "8", "--depth-method", method]
        )
        assert code == 0
        assert json.loads(out.read_text())["resistivity"][0][0] == [None] * 8


def test_missing_file_reports_error(tmp_path):
    missing = tmp_path / "nope.xlsx"
    assert main(["info", str(missing)]) == 1


def test_export_map_from_netcdf(tmp_path):
    from scipy.io import netcdf_file

    grid = tmp_path / "field.nc"
    with netcdf_file(grid, "w") as handle:
        handle.createDimension("x", 4)
        handle.createDimension("y", 3)
        xv = handle.createVariable("x", "d", ("x",))
        yv = handle.createVariable("y", "d", ("y",))
        vv = handle.createVariable("Apparent_Resistivity", "d", ("y", "x"))
        xv[:] = [293000.0, 293100.0, 293200.0, 293300.0]
        yv[:] = [3866000.0, 3866100.0, 3866200.0]
        vv[:] = np.arange(12, dtype=float).reshape(3, 4)

    stations_file = tmp_path / "soundings.dat"
    stations_file.write_text(
        "Sounding X_Utm Y_Utm Apparent_Resistivity\n"
        "GA-01 293050 3866050 120.5\n"
        "GA-02 293150 3866150 80.2\n"
    )

    out = tmp_path / "web" / "models" / "field.json"
    manifest = tmp_path / "web" / "datasets.json"
    code = main([
        "export-map", str(grid), "-o", str(out),
        "--stations", str(stations_file), "--depth", "10",
        "--name", "Field map", "--description", "real survey",
        "--manifest", str(manifest),
    ])
    assert code == 0
    payload = json.loads(out.read_text())
    assert payload["meta"]["name"] == "Field map"
    assert payload["meta"]["n_stations"] == 2
    assert payload["depth"] == [10.0]
    assert len(payload["x"]) == 4 and len(payload["y"]) == 3
    assert payload["stations"]["name"] == ["GA-01", "GA-02"]
    assert payload["stations"]["x"] == [293050.0, 293150.0]
    assert payload["stations"]["z"] == [0.0, 0.0]  # flat reference plane
    entries = json.loads(manifest.read_text())
    assert entries[0]["name"] == "Field map"
    assert entries[0]["file"] == "models/field.json"
