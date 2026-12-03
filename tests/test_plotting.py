import numpy as np
import pytest

from geoelectricspy.plotting import plot_map, plot_profile, plot_section, plot_slices


def test_plot_slices_returns_figure(stations):
    from geoelectricspy.model import LayerModel

    model = LayerModel(stations, shape=(15, 15), method="linear")
    fig, ax = plot_slices(model)
    assert fig is not None
    assert ax.name == "3d"


def test_plot_slices_log_scale(stations):
    from geoelectricspy.model import LayerModel

    model = LayerModel(stations, shape=(15, 15), method="linear")
    fig, ax = plot_slices(model, log=True, depths=[10.0, 46.4])
    assert fig is not None


def test_plot_map(stations):
    from geoelectricspy.model import LayerModel

    model = LayerModel(stations, shape=(15, 15), method="linear")
    fig, ax = plot_map(model, depth=21.5)
    assert fig is not None
    assert ax.get_title().startswith("Resistivity at")


def test_plot_section_both_axes(stations):
    from geoelectricspy.model import LayerModel

    model = LayerModel(stations, shape=(15, 15), method="linear")
    fig, ax = plot_section(model, axis="y", at=500.0)
    assert fig is not None
    fig, ax = plot_section(model, axis="x", at=500.0, log=True)
    assert fig is not None


def test_plot_section_invalid_axis(stations):
    from geoelectricspy.model import LayerModel

    model = LayerModel(stations, shape=(15, 15))
    with pytest.raises(ValueError, match="axis must be"):
        plot_section(model, axis="z")


def test_plot_profile(stations):
    from geoelectricspy.model import LayerModel

    model = LayerModel(stations, shape=(15, 15), method="linear")
    fig, ax = plot_profile(model, x=500.0, y=500.0)
    assert fig is not None
