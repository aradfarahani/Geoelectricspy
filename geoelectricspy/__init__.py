"""Geoelectricspy: 3D geoelectric data processing.

Topography-draped resistivity models, interpolation of station data onto
regular grids and 3D visualization for geoelectric surveys.
"""

from .demo import demo_dataset, write_demo_dataset
from .export import model_to_web_dict, register_manifest, write_web_model
from .grid import coverage_mask, interpolate_slice, regular_grid
from .io import StationData, detect_depth_columns, load_stations, parse_depth, save_table
from .model import LayerModel, VolumeGrid
from .plotting import plot_map, plot_profile, plot_section, plot_slices

__version__ = "1.0.0"

__all__ = [
    "LayerModel",
    "StationData",
    "VolumeGrid",
    "coverage_mask",
    "demo_dataset",
    "detect_depth_columns",
    "interpolate_slice",
    "load_stations",
    "model_to_web_dict",
    "parse_depth",
    "plot_map",
    "plot_profile",
    "plot_section",
    "plot_slices",
    "register_manifest",
    "regular_grid",
    "save_table",
    "write_web_model",
    "write_demo_dataset",
]
