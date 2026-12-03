# Geoelectricspy

[![CodeFactor](https://www.codefactor.io/repository/github/aradfarahani/geoelectricspy/badge)](https://www.codefactor.io/repository/github/aradfarahani/geoelectricspy)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.10966815.svg)](https://doi.org/10.5281/zenodo.10966815)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A Python package for 3D geoelectric data processing: interpolate station
measurements onto regular grids, build resistivity models whose layers follow
the **topography** instead of floating at arbitrary heights, export the results
for use in other tools, and visualize them.

## Features

- **Topography-draped layers.** Every depth level is interpreted as metres
  below the ground surface, so interfaces sit at `elevation(x, y) - depth`.
  The model is no longer a stack of flat planes at hard-coded offsets.
- **Real interpolation, exposed as an API.** Scattered station data is
  interpolated per level (`linear`, `cubic`, `nearest` or thin-plate-spline
  `rbf`) onto a shared grid, and each grid node's depth profile is
  interpolated in log-depth space so you can query **any depth between the
  measured levels**, not just the ones in the file.
- **Full 3D volumes.** Resample the draped model to an arbitrary depth grid
  (`model.volume(nz=40)`), with `linear`, `loglinear` (geometric) or `pchip`
  depth interpolation between the measured levels — tomography style.
- **Sensible bad-data handling.** NaN and non-positive values (negative
  flags are common in raw field data) are excluded per level, without
  deleting stations from the other levels — the original script shrank the
  whole table layer by layer. Coverage is masked to the convex hull of the
  stations (optionally with a maximum distance from the nearest station).
- **Exports.** Long-form CSV/Excel tables and netCDF/xarray datasets of the
  level model or the volume, ready for other software.
- **Grid inputs.** 2D netCDF grids (e.g. Surfer exports) load directly
  (`load_netcdf_grid`) and export to the viewer with `export-map` — no
  CSV/XLSX involved.
- **Visualization.** 3D slice views with the ground surface, map views with
  station locations and topography contours, vertical cross-sections that
  follow the terrain, and 1D depth profiles. Default colormap is the classic
  rainbow.
- **Interactive web viewer.** A static web app (`web/`) that shows the 3D
  structure in the browser: the volume between the levels is interpolated
  and rendered as a **solid 3D body** draped on the topography, with a
  cutaway slice at any depth, the ground surface and the stations. Other
  people can view your exported models online or load their own
  `model.json` files.
- **CLI and library.** Everything works from the terminal
  (`geoelectricspy ...`) or from Python (`import geoelectricspy`).
- **Tested.** 58 pytest tests cover interpolation exactness, topography
  draping, depth interpolation, exports, the web export and the CLI.

## Installation

```bash
git clone https://github.com/aradfarahani/Geoelectricspy.git
cd Geoelectricspy
pip install -e .          # optional: pip install -e ".[netcdf,test]"
```

Requires Python >= 3.10. The `netcdf` extra adds xarray for netCDF export.

## Quickstart (CLI)

```bash
# 1. A synthetic demo dataset (replace with your own survey file)
geoelectricspy demo -o demo_data.xlsx --stations 60

# 2. What is in the file?
geoelectricspy info demo_data.xlsx

# 3. Interpolate and export
geoelectricspy interpolate demo_data.xlsx -o model.csv --shape 120,120
geoelectricspy interpolate demo_data.xlsx -o volume.nc --shape 120,120 --nz 40

# 4. Figures
geoelectricspy plot demo_data.xlsx --kind slices --log -o slices.png
geoelectricspy plot demo_data.xlsx --kind map --depth 46.4 --log -o map.png
geoelectricspy plot demo_data.xlsx --kind section --section-x 5500 --log -o section.png

# 5. Model for the interactive web viewer
geoelectricspy export-web demo_data.xlsx -o model.json --name "My basin" --synthetic
```

## Quickstart (Python)

```python
import geoelectricspy as ges

stations = ges.load_stations("processed-data.xlsx")       # your data
model = ges.LayerModel(stations, shape=(120, 120), method="cubic")

level  = model.slice(46.4)        # resistivity at 46.4 m below surface
volume = model.volume(nz=40)      # full 3D volume
model.to_netcdf("model.nc")       # xarray/netCDF export

fig, _ = ges.plot_slices(model, log=True)
fig.savefig("slices.png", dpi=150, bbox_inches="tight")
```

## Data format

One row per station. `X` and `Y` are horizontal coordinates, `Z` (optional)
is the ground elevation, and each depth column holds the resistivity at that
depth below the surface at that station:

| name | X | Y | Z | 1m | 1.47m | ... | 464m |
|------|---|---|---|----|-------|-----|------|
| S01 | 231.2 | 101.5 | 950.1 | 63.2 | 58.1 | ... | 210.4 |

- Depth columns are detected automatically from names like `10m`, `2.15m`
  (the number is the depth in metres) and sorted by depth. Override with
  `depth_columns=[...]` or `--depth-columns 1m,2.15m`.
- Column names are configurable: `--x`, `--y`, `--elevation` (use
  `--elevation none` for flat topography).
- CSV, .xlsx and .xls input are supported.

## Example figures

Generated from the synthetic demo dataset (`examples/demo.py`):

![3D slices under topography](examples/demo_slices.png)

![Map at 46.4 m depth](examples/demo_map.png)

![Cross-section following the terrain](examples/demo_section.png)

> The demo dataset is **synthetic** — it is generated by
> `geoelectricspy demo` only to try and test the package. Use your own
> survey file for real results; the repository does not ship field data.

## Interactive web viewer

`web/` contains a static web app that displays 3D resistivity structures
in the browser: the space between the measured levels is interpolated and
shown as a **solid 3D body** draped under the topography, a depth slider
cuts through the solid at any depth (interpolating continuously between
the modeled levels), and the ground surface and station positions are
overlaid.

![Web viewer](web/preview.png)

**Viewing your own data:**

1. Easiest: open the viewer and use **Input your own data (CSV / XLSX)**.
   Drop a station table (columns `X`, `Y`, optional `Z`, and depth columns
   like `10m`, `46.4m`) or a simple `x,y,value` table. It is interpolated
   in the browser (Delaunay linear, masked to the convex hull of the
   stations) and shown immediately — the file is read locally and never
   uploaded anywhere.

2. Or export a model with the CLI and load the resulting JSON:

   ```bash
   geoelectricspy export-web my_survey.xlsx -o model.json \
       --name "My survey" --description "..."

   # or a 2D netCDF/Surfer grid, no CSV/XLSX involved:
   geoelectricspy export-map resistivity.nc -o model.json \
       --stations soundings.dat --depth 10 --name "My map"
   ```

   Any exported model can also be added to the archive manifest
   (`--manifest web/datasets.json` registers it in the dropdown).

**Running the viewer locally:**

```bash
cd web
python -m http.server 8000      # then open http://localhost:8000/
```

The viewer is a single static page (plotly.js from CDN). Host the `web/`
folder anywhere — GitHub Pages, a lab server, or Qoder Sites — and share
the link; other people can browse the archive and upload their own models.
A specific model can be linked directly with
`index.html?model=models/demo.json`.

**Live instance:** <https://aradfarahani.com/Geoelectricspy/> — published
from the `gh-pages` branch (contents of `web/`).

The bundled archive is `web/models/gomar.json`, the **real VES survey of
Gomar (Iran)**: 32 soundings, apparent resistivity at AB/2 = 10 m in UTM
zone 39N, loaded from a netCDF grid. A synthetic demo basin
(`web/models/demo.json`) is kept as a clearly-labelled secondary dataset.

## CLI reference

```
geoelectricspy demo -o FILE [--stations N] [--seed N]
geoelectricspy info DATA [--x X --y Y --elevation Z] [--depth-columns a,b]
geoelectricspy interpolate DATA -o OUT [--shape NX,NY] [--method METHOD]
    [--radius R] [--no-clip] [--nz N] [--depth-method linear|loglinear|pchip]
geoelectricspy plot DATA [--kind slices|map|section] [--depth D]
    [--section-x X | --section-y Y] [--log] [--cmap NAME] [-o FIG] [--dpi N]
geoelectricspy export-web DATA -o MODEL.json [--shape NX,NY] [--nz N]
    [--depth-method M] [--name NAME] [--description TEXT]
    [--synthetic] [--manifest web/datasets.json]
geoelectricspy export-map GRID.nc -o MODEL.json [--x VAR] [--y VAR] [--value VAR]
    [--depth D] [--stations FILE] [--name NAME] [--description TEXT]
    [--synthetic] [--manifest web/datasets.json]
```

## Running the tests

```bash
pip install -e ".[test]"
python -m pytest
```

## License

MIT — see [LICENSE](LICENSE).

The original scripts and notebooks are kept in [`legacy/`](legacy/) for
reference; the package in `geoelectricspy/` supersedes them.

## Contact

For questions or suggestions, open an issue on GitHub.
