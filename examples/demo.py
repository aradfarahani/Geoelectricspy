"""End-to-end example: demo dataset -> interpolated model -> figures and exports.

Run from the repository root:
    python examples/demo.py

Everything the CLI does can also be done with the Python API shown here.
"""

from pathlib import Path

import numpy as np

import geoelectricspy as ges

HERE = Path(__file__).resolve().parent
DATA = HERE / "demo_data.xlsx"

# 1. Synthetic demo dataset (replace with your own survey file)
if not DATA.exists():
    ges.write_demo_dataset(DATA, n_stations=60, seed=7)
    print(f"wrote synthetic demo dataset to {DATA}")

# 2. Load stations and build the topography-draped model
stations = ges.load_stations(DATA)
model = ges.LayerModel(stations, shape=(120, 120), method="cubic")
print(model)

# 3. Interpolate: any depth between the measured levels, and full volumes
level = model.slice(46.4)               # (nx, ny) at 46.4 m below surface
volume = model.volume(nz=40)            # (nx, ny, nz) volume
print(f"slice at 46.4 m: {level.shape}, finite nodes: {np.isfinite(level).sum()}")
print(f"volume: {volume.values.shape}")

# 4. Export for use in other tools
model.to_csv(HERE / "demo_model.csv")
volume.to_netcdf(HERE / "demo_volume.nc")

# 5. Figures
fig, _ = ges.plot_slices(model, log=True)
fig.savefig(HERE / "demo_slices.png", dpi=150, bbox_inches="tight")

fig, _ = ges.plot_map(model, depth=46.4, log=True)
fig.savefig(HERE / "demo_map.png", dpi=150, bbox_inches="tight")

fig, _ = ges.plot_section(model, axis="y", at=5500.0, log=True)
fig.savefig(HERE / "demo_section.png", dpi=150, bbox_inches="tight")

print("done: see examples/demo_*.png, demo_model.csv and demo_volume.nc")
