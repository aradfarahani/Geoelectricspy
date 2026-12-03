import numpy as np
import pytest

from geoelectricspy.grid import coverage_mask, interpolate_slice, regular_grid


def test_regular_grid_covers_extent():
    x = np.array([0.0, 10.0])
    y = np.array([5.0, 15.0])
    gx, gy = regular_grid(x, y, shape=(11, 21))
    assert gx.shape == (11, 21)
    assert gy.shape == (11, 21)
    assert gx[0, 0] == 0.0 and gx[-1, 0] == 10.0
    assert gy[0, 0] == 5.0 and gy[0, -1] == 15.0


def test_linear_interpolation_is_exact_for_a_plane():
    rng = np.random.default_rng(1)
    x = rng.uniform(0, 10, 40)
    y = rng.uniform(0, 10, 40)
    values = 3.0 + 2.0 * x - 1.5 * y
    gx, gy = regular_grid(x, y, shape=(25, 25))
    z = interpolate_slice(x, y, values, gx, gy, method="linear", clip=None)
    finite = np.isfinite(z)
    assert finite.sum() > 100  # hull corners are NaN, the interior is not
    assert np.allclose(z[finite], 3.0 + 2.0 * gx[finite] - 1.5 * gy[finite], atol=1e-8)


def test_invalid_points_are_excluded_without_destroying_the_field():
    rng = np.random.default_rng(2)
    x = rng.uniform(0, 10, 40)
    y = rng.uniform(0, 10, 40)
    values = 3.0 + 2.0 * x - 1.5 * y
    values[0] = np.nan
    values[1] = -5.0
    values[2] = np.inf
    gx, gy = regular_grid(x, y, shape=(25, 25))
    z = interpolate_slice(x, y, values, gx, gy, method="linear", clip=None)
    # interior nodes still recover the plane despite the three bad stations
    inside = (gx > 0.5) & (gx < 9.5) & (gy > 0.5) & (gy < 9.5) & np.isfinite(z)
    assert inside.sum() > 100
    assert np.allclose(z[inside], 3.0 + 2.0 * gx[inside] - 1.5 * gy[inside], atol=1e-8)


def test_clip_to_range_suppresses_cubic_overshoot():
    rng = np.random.default_rng(3)
    x = rng.uniform(0, 10, 50)
    y = rng.uniform(0, 10, 50)
    values = np.sin(x) * np.cos(y) + 2.0
    gx, gy = regular_grid(x, y, shape=(30, 30))
    z = interpolate_slice(x, y, values, gx, gy, method="cubic", clip="range")
    finite = z[np.isfinite(z)]
    assert finite.min() >= values.min()
    assert finite.max() <= values.max()


def test_degenerate_point_set_falls_back_to_nearest():
    x = np.linspace(0, 10, 8)
    y = np.full(8, 5.0)  # all stations on one line: Qhull cannot triangulate
    values = x**2
    gx, gy = regular_grid(x, y, shape=(10, 10))
    with pytest.warns(UserWarning, match="falling back"):
        z = interpolate_slice(x, y, values, gx, gy, method="cubic")
    assert z.shape == (10, 10)
    assert np.isfinite(z).all()


def test_rbf_interpolates_finite_values():
    rng = np.random.default_rng(4)
    x = rng.uniform(0, 10, 30)
    y = rng.uniform(0, 10, 30)
    values = 5.0 + x + y
    gx, gy = regular_grid(x, y, shape=(20, 20))
    z = interpolate_slice(x, y, values, gx, gy, method="rbf", clip=None)
    inside = (gx > 1) & (gx < 9) & (gy > 1) & (gy < 9)
    assert np.allclose(z[inside], 5.0 + gx[inside] + gy[inside], atol=1e-6)


def test_coverage_mask_hull_and_radius():
    rng = np.random.default_rng(5)
    x = rng.uniform(0, 10, 30)
    y = rng.uniform(0, 10, 30)
    gx, gy = regular_grid(x, y, shape=(40, 40), margin=0.2)
    hull = coverage_mask(x, y, gx, gy)
    assert not hull[0, 0]  # margin corner lies outside the station hull
    center = np.argmin((gx - 5.0) ** 2 + (gy - 5.0) ** 2)
    assert hull.flat[center]
    radius = coverage_mask(x, y, gx, gy, radius=0.5)
    assert radius.sum() < hull.sum()
