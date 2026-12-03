"""Command-line interface for geoelectricspy.

Subcommands:
    demo          write a synthetic demo dataset
    info          summarize a station data file
    interpolate   interpolate stations onto a grid and export the model
    plot          render slices / map / section figures
    export-web    export a station-based model as JSON for the web viewer
    export-map    export a 2D netCDF grid as JSON for the web viewer
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _add_common_data_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("data", help="input file (.xlsx, .xls or .csv)")
    parser.add_argument("--x", default="X", help="column with x coordinates (default: X)")
    parser.add_argument("--y", default="Y", help="column with y coordinates (default: Y)")
    parser.add_argument(
        "--elevation", default="Z",
        help="column with ground elevation; set to 'none' for flat topography (default: Z)",
    )
    parser.add_argument(
        "--depth-columns", default=None,
        help="comma-separated depth columns, e.g. '1m,2.15m,10m' (default: auto-detect)",
    )


def _add_model_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--method", default="cubic", choices=("linear", "cubic", "nearest", "rbf"),
        help="interpolation method (default: cubic)",
    )
    parser.add_argument("--shape", default="100,100", help="grid size nx,ny (default: 100,100)")
    parser.add_argument(
        "--radius", type=float, default=None,
        help="mask grid nodes farther than this distance from any station",
    )
    parser.add_argument(
        "--no-clip", action="store_true",
        help="do not clip interpolated values to the measured range",
    )


def _parse_shape(text: str) -> tuple[int, int]:
    try:
        nx, ny = (int(part) for part in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"shape must be 'nx,ny', got {text!r}")
    if nx < 3 or ny < 3:
        raise argparse.ArgumentTypeError("shape must be at least 3,3")
    return nx, ny


def _load_model(args):
    from .io import load_stations
    from .model import LayerModel

    elevation = None if args.elevation.lower() == "none" else args.elevation
    depth_columns = (
        [c.strip() for c in args.depth_columns.split(",") if c.strip()]
        if args.depth_columns
        else None
    )
    stations = load_stations(
        args.data, x=args.x, y=args.y, elevation=elevation, depth_columns=depth_columns
    )
    model = LayerModel(
        stations,
        shape=_parse_shape(args.shape),
        method=args.method,
        clip=None if args.no_clip else "range",
        radius=args.radius,
    )
    return stations, model


def cmd_demo(args) -> int:
    from .demo import write_demo_dataset

    write_demo_dataset(args.out, n_stations=args.stations, seed=args.seed)
    print(f"synthetic demo dataset written to {args.out}")
    print("NOTE: this dataset is synthetic, generated only for testing and demos.")
    return 0


def cmd_info(args) -> int:
    from .io import load_stations

    stations = load_stations(
        args.data,
        x=args.x,
        y=args.y,
        elevation=None if args.elevation.lower() == "none" else args.elevation,
        depth_columns=None if args.depth_columns is None else [c.strip() for c in args.depth_columns.split(",") if c.strip()],
    )
    frame = stations.frame
    print(f"file:            {args.data}")
    print(f"stations:        {stations.n_stations}")
    print(f"x range:         {frame[args.x].min():g} .. {frame[args.x].max():g}")
    print(f"y range:         {frame[args.y].min():g} .. {frame[args.y].max():g}")
    if stations.has_elevation:
        print(f"elevation range: {frame[stations.elevation].min():g} .. {frame[stations.elevation].max():g}")
    else:
        print("elevation range: (no elevation column, flat topography)")
    print(f"depth levels:    {len(stations.depth_columns)} from {stations.depths[0]:g} m to {stations.depths[-1]:g} m")
    print(f"depth columns:   {', '.join(stations.depth_columns)}")
    return 0


def cmd_interpolate(args) -> int:
    _, model = _load_model(args)
    print(model)

    path = Path(args.out)
    suffix = path.suffix.lower()
    if suffix in (".nc", ".netcdf"):
        (model.volume(nz=args.nz) if args.nz else model).to_netcdf(path)
        print(f"model written to {path} (netCDF)")
    elif suffix in (".csv", ".xlsx", ".xls"):
        grid = model.volume(nz=args.nz) if args.nz else model
        if suffix == ".csv":
            grid.to_csv(path)
        else:
            grid.to_excel(path)
        what = f"volume with {args.nz} levels" if args.nz else "measured levels"
        print(f"model written to {path} ({what})")
    else:
        print(f"unsupported output type {path.suffix!r}; use .nc, .csv, .xlsx or .xls", file=sys.stderr)
        return 2
    return 0


def cmd_export_web(args) -> int:
    from pathlib import Path

    from .export import register_manifest, write_web_model

    _, model = _load_model(args)
    path = write_web_model(
        model,
        args.out,
        nz=args.nz,
        depth_method=args.depth_method,
        name=args.name or Path(args.data).stem,
        description=args.description,
        source=str(Path(args.data).name),
        synthetic=args.synthetic,
    )
    print(f"web model written to {path}")
    if args.manifest:
        entry_file = Path(path).relative_to(Path(args.manifest).parent).as_posix()
        register_manifest(
            args.manifest,
            name=args.name or Path(args.data).stem,
            file=entry_file,
            description=args.description or "",
        )
        print(f"registered in {args.manifest}")
    return 0


def cmd_export_map(args) -> int:
    from pathlib import Path

    import pandas as pd

    from .export import register_manifest, write_web_map
    from .io import load_netcdf_grid

    x, y, values = load_netcdf_grid(args.data, x=args.x, y=args.y, value=args.value)
    stations = None
    if args.stations:
        stations = _load_station_list(args.stations)
    path = write_web_map(
        x,
        y,
        values,
        args.out,
        depth_m=args.depth,
        stations=stations,
        name=args.name or Path(args.data).stem,
        description=args.description,
        source=str(Path(args.data).name),
        synthetic=args.synthetic,
    )
    print(f"web model written to {path}")
    if args.manifest:
        entry_file = Path(path).relative_to(Path(args.manifest).parent).as_posix()
        register_manifest(
            args.manifest,
            name=args.name or Path(args.data).stem,
            file=entry_file,
            description=args.description or "",
        )
        print(f"registered in {args.manifest}")
    return 0


def _load_station_list(path: str) -> dict:
    """Station table with auto-detected name/x/y/(z) columns for the viewer."""
    import numpy as np
    import pandas as pd

    path_obj = Path(path)
    if path_obj.suffix.lower() in (".xlsx", ".xls"):
        frame = pd.read_excel(path_obj)
    else:
        frame = pd.read_csv(path_obj, sep=None, engine="python")
    columns = list(frame.columns)

    def find(tokens):
        for column in columns:
            if any(t in column.lower() for t in tokens):
                return column
        return None

    name_col = find(("name", "sounding", "station", "id"))
    x_col = find(("x",))
    y_col = find(("y",))
    z_col = find(("z", "elev"))
    if x_col is None or y_col is None:
        raise ValueError(
            f"station file {path_obj.name} needs x and y columns; "
            f"found {columns}"
        )
    out = {
        "x": frame[x_col].to_numpy(dtype=float),
        "y": frame[y_col].to_numpy(dtype=float),
        "name": [str(v) for v in frame[name_col]] if name_col else [],
    }
    if z_col is not None:
        out["z"] = pd.to_numeric(frame[z_col], errors="coerce").to_numpy(dtype=float)
    return out


def cmd_plot(args) -> int:
    import matplotlib

    if args.out:
        matplotlib.use("Agg")
    from . import plotting
    from .io import load_stations
    from .model import LayerModel

    stations = load_stations(
        args.data,
        x=args.x,
        y=args.y,
        elevation=None if args.elevation.lower() == "none" else args.elevation,
        depth_columns=None if args.depth_columns is None else [c.strip() for c in args.depth_columns.split(",") if c.strip()],
    )
    model = LayerModel(stations, shape=_parse_shape(args.shape), method=args.method, clip=None if args.no_clip else "range", radius=args.radius)

    kwargs = dict(cmap=args.cmap, log=args.log)
    if args.kind == "slices":
        fig, _ = plotting.plot_slices(model, **kwargs)
    elif args.kind == "map":
        if args.depth is None:
            print("--depth is required for kind=map", file=sys.stderr)
            return 2
        fig, _ = plotting.plot_map(model, depth=args.depth, **kwargs)
    elif args.kind == "section":
        if args.section_x is None and args.section_y is None:
            print("--section-x or --section-y is required for kind=section", file=sys.stderr)
            return 2
        if args.section_x is not None:
            fig, _ = plotting.plot_section(model, axis="y", at=args.section_x, **kwargs)
        else:
            fig, _ = plotting.plot_section(model, axis="x", at=args.section_y, **kwargs)
    else:  # pragma: no cover
        print(f"unknown kind {args.kind!r}", file=sys.stderr)
        return 2

    if args.out:
        fig.savefig(args.out, dpi=args.dpi, bbox_inches="tight")
        print(f"figure written to {args.out}")
    else:
        import matplotlib.pyplot as plt

        plt.show()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="geoelectricspy",
        description="3D geoelectric data processing: topography-draped resistivity models, interpolation and visualization",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_demo = sub.add_parser("demo", help="write a synthetic demo dataset")
    p_demo.add_argument("-o", "--out", required=True, help="output .xlsx or .csv file")
    p_demo.add_argument("--stations", type=int, default=50, help="number of stations")
    p_demo.add_argument("--seed", type=int, default=7, help="random seed")
    p_demo.set_defaults(func=cmd_demo)

    p_info = sub.add_parser("info", help="summarize a station data file")
    _add_common_data_args(p_info)
    p_info.set_defaults(func=cmd_info)

    p_interp = sub.add_parser("interpolate", help="interpolate onto a grid and export the model")
    _add_common_data_args(p_interp)
    _add_model_args(p_interp)
    p_interp.add_argument("-o", "--out", required=True, help="output .nc, .csv or .xlsx file")
    p_interp.add_argument(
        "--nz", type=int, default=0,
        help="if > 0, export a volume with this many depth levels instead of the measured levels",
    )
    p_interp.add_argument(
        "--depth-method", default="loglinear", choices=("loglinear", "linear", "pchip"),
        help="between-layer interpolation for --nz volumes (default: loglinear)",
    )
    p_interp.set_defaults(func=cmd_interpolate)

    p_export = sub.add_parser("export-web", help="export a model as JSON for the web viewer")
    _add_common_data_args(p_export)
    _add_model_args(p_export)
    p_export.add_argument("-o", "--out", required=True, help="output .json file")
    p_export.add_argument("--nz", type=int, default=40, help="depth levels in the volume (default: 40)")
    p_export.add_argument(
        "--depth-method", default="loglinear", choices=("loglinear", "linear", "pchip"),
        help="between-layer interpolation (default: loglinear)",
    )
    p_export.add_argument("--name", default=None, help="model name shown in the viewer")
    p_export.add_argument("--description", default=None, help="model description")
    p_export.add_argument("--synthetic", action="store_true", help="mark the dataset as synthetic")
    p_export.add_argument(
        "--manifest", default=None,
        help="path to the viewer datasets.json manifest to register this model in",
    )
    p_export.set_defaults(func=cmd_export_web)

    p_map = sub.add_parser(
        "export-map", help="export a 2D netCDF grid as a model for the web viewer"
    )
    p_map.add_argument("data", help="netCDF file with x, y and value variables")
    p_map.add_argument("--x", default="x", help="netCDF variable with x coordinates")
    p_map.add_argument("--y", default="y", help="netCDF variable with y coordinates")
    p_map.add_argument(
        "--value", default="Apparent_Resistivity",
        help="netCDF variable with the gridded field (default: Apparent_Resistivity)",
    )
    p_map.add_argument(
        "--depth", type=float, default=10.0,
        help="depth in metres below the surface of the map (default: 10)",
    )
    p_map.add_argument(
        "--stations", default=None,
        help="optional station table (.csv, .xlsx or whitespace-separated text) "
        "with name/x/y columns, shown as markers in the viewer",
    )
    p_map.add_argument("-o", "--out", required=True, help="output .json file")
    p_map.add_argument("--name", default=None, help="model name shown in the viewer")
    p_map.add_argument("--description", default=None, help="model description")
    p_map.add_argument("--synthetic", action="store_true", help="mark the dataset as synthetic")
    p_map.add_argument(
        "--manifest", default=None,
        help="path to the viewer datasets.json manifest to register this model in",
    )
    p_map.set_defaults(func=cmd_export_map)

    p_plot = sub.add_parser("plot", help="render slices, map or section figures")
    _add_common_data_args(p_plot)
    _add_model_args(p_plot)
    p_plot.add_argument(
        "--kind", choices=("slices", "map", "section"), default="slices",
        help="plot type (default: slices)",
    )
    p_plot.add_argument("--depth", type=float, default=None, help="depth in metres for kind=map")
    p_plot.add_argument("--section-x", type=float, default=None, help="x position for kind=section")
    p_plot.add_argument("--section-y", type=float, default=None, help="y position for kind=section")
    p_plot.add_argument("-o", "--out", default=None, help="save figure to this file (png/pdf/svg)")
    p_plot.add_argument("--cmap", default="rainbow", help="colormap (default: rainbow)")
    p_plot.add_argument("--log", action="store_true", help="logarithmic color scale")
    p_plot.add_argument("--dpi", type=int, default=150, help="figure resolution")
    p_plot.set_defaults(func=cmd_plot)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
