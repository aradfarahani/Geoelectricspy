import json

import numpy as np
import pytest

from geoelectricspy.export import model_to_web_dict, register_manifest, write_web_model
from geoelectricspy.model import LayerModel


@pytest.fixture
def model(stations):
    return LayerModel(stations, shape=(12, 12), method="linear")


def test_model_to_web_dict_structure(model):
    payload = model_to_web_dict(model, nz=8)
    assert payload["meta"]["name"] == "Untitled model"
    assert payload["meta"]["synthetic"] is False
    assert payload["meta"]["units"]["resistivity"] == "Ohm-m"
    assert len(payload["x"]) == 12
    assert len(payload["y"]) == 12
    assert len(payload["depth"]) == 8
    assert len(payload["measured_depths"]) == len(model.depths)
    assert len(payload["topography"]) == 12
    assert len(payload["topography"][0]) == 12
    assert len(payload["resistivity"]) == 12
    assert len(payload["resistivity"][0]) == 12
    assert len(payload["resistivity"][0][0]) == 8
    assert len(payload["stations"]["x"]) == model.data.n_stations
    assert payload["stations"]["name"][0].startswith("S")


def test_masked_nodes_are_json_null(model):
    payload = model_to_web_dict(model, nz=8)
    # grid corners are outside the station hull and must be null, not NaN
    assert payload["topography"][0][0] is None
    values = payload["resistivity"]
    assert values[0][0] == [None] * 8
    # somewhere inside the hull there are real numbers
    interior = [
        values[i][j][k]
        for i in range(2, 10)
        for j in range(2, 10)
        for k in range(8)
        if values[i][j][k] is not None
    ]
    assert interior and all(isinstance(v, float) for v in interior)


def test_write_web_model_roundtrip(model, tmp_path):
    path = write_web_model(model, tmp_path / "model.json", nz=8, name="Test")
    payload = json.loads(path.read_text())
    assert payload["meta"]["name"] == "Test"
    # valid strict JSON: json.loads would fail on NaN/Infinity literals
    assert payload["resistivity"][0][0] == [None] * 8


def test_register_manifest_create_and_update(tmp_path):
    manifest = tmp_path / "web" / "datasets.json"
    register_manifest(manifest, "A", "models/a.json", "first")
    register_manifest(manifest, "B", "models/b.json", "second")
    register_manifest(manifest, "A", "models/a2.json", "updated")
    entries = json.loads(manifest.read_text())
    assert len(entries) == 2
    by_name = {e["name"]: e for e in entries}
    assert by_name["A"] == {"name": "A", "file": "models/a2.json", "description": "updated"}
    assert by_name["B"]["file"] == "models/b.json"


def test_volume_depth_methods_agree_at_measured_levels(stations):
    model = LayerModel(stations, shape=(12, 12), method="linear")
    for method in ("loglinear", "linear", "pchip"):
        volume = model.volume(nz=20, depth_method=method)
        assert volume.values.shape == (12, 12, 20)
        for k, depth in enumerate(model.depths):
            index = int(np.argmin(np.abs(volume.z_levels - depth)))
            if np.isclose(volume.z_levels[index], depth):
                expected = model.slices[depth]
                got = volume.values[..., index]
                valid = np.isfinite(expected)
                assert np.allclose(got[valid], expected[valid], atol=1e-9)


def test_grid_to_web_dict_structure():
    from geoelectricspy.export import grid_to_web_dict

    x = np.array([0.0, 10.0, 20.0])
    y = np.array([5.0, 15.0])
    values = np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]])
    payload = grid_to_web_dict(
        x, y, values, depth_m=10.0,
        stations={"x": [0.0], "y": [5.0], "name": ["GA-01"]},
        name="Map", description="real grid", source="grid.nc",
    )
    assert payload["meta"]["name"] == "Map"
    assert payload["meta"]["synthetic"] is False
    assert payload["meta"]["n_stations"] == 1
    assert payload["depth"] == [10.0]
    assert payload["measured_depths"] == [10.0]
    assert len(payload["x"]) == 3 and len(payload["y"]) == 2
    assert len(payload["resistivity"]) == 3
    assert payload["resistivity"][1][0] == [3.0]
    # no topography in the grid: flat reference plane, never invented
    assert payload["topography"] == [[0.0, 0.0], [0.0, 0.0], [0.0, 0.0]]
    assert payload["stations"]["z"] == [0.0]
    assert payload["stations"]["name"] == ["GA-01"]


def test_grid_to_web_dict_shape_mismatch():
    from geoelectricspy.export import grid_to_web_dict

    with pytest.raises(ValueError, match="does not match"):
        grid_to_web_dict([0.0, 1.0], [0.0, 1.0], np.zeros((3, 3)))


def test_write_web_map_roundtrip(tmp_path):
    from geoelectricspy.export import write_web_map

    path = write_web_map(
        [0.0, 1.0], [2.0, 3.0], [[10.0, 20.0], [30.0, 40.0]],
        tmp_path / "map.json", depth_m=15.0,
    )
    payload = json.loads(path.read_text())
    assert payload["depth"] == [15.0]
    assert payload["resistivity"][0][1] == [20.0]
