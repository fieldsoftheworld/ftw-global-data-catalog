"""parcel_stats gives byte-identical results to the numpy code it replaced."""

import sys
from pathlib import Path

import contourrs
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import parcel_stats as ps


def _ref_parcel_attrs(inst, read, aux, n_id, rows=2048):
    "The numpy parcel_attrs from before parcel_stats.py (outlines.py at c678c3dd3)."
    keys = ps.KEYS
    tot = {k: np.zeros(n_id) for k in keys}
    cnt = np.zeros(n_id)
    for r in range(0, inst.shape[0], rows):
        lab = inst[r : r + rows]
        m = lab > 0
        if not m.any():
            continue
        u8 = read(r, r + lab.shape[0])
        idx = lab[m]
        rr, cc = np.nonzero(m)
        rr += r
        q16 = aux["nod"][np.minimum(rr // 16, aux["nod"].shape[0] - 1),
                         np.minimum(cc // 16, aux["nod"].shape[1] - 1)]
        a30 = (np.minimum(rr // 12, aux["dem"].shape[0] - 1),
               np.minimum(cc // 12, aux["dem"].shape[1] - 1))
        slope = aux["slope"][a30]
        with np.errstate(invalid="ignore"):
            steep = (slope > 30).astype(np.float64)
        vals = {
            "pf": u8[0][m] / 255.0, "pb": u8[1][m] / 255.0,
            "nod1": q16 >= 1, "nod3": q16 >= 3, "water": aux["water"][a30],
            "crops": aux["crops"][a30], "slope": slope, "steep": steep, "dem": aux["dem"][a30],
            "y": rr, "x": cc,
        }
        cnt += np.bincount(idx, minlength=n_id)
        for k, v in vals.items():
            tot[k] += np.bincount(idx, v, n_id)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = {k: v / cnt for k, v in tot.items()}
    return cnt, mean


def _tile(seed, h=700, w=530, n=40):
    rng = np.random.default_rng(seed)
    blocks = rng.integers(0, n, (h // 9 + 1, w // 7 + 1)).astype(np.int32)
    inst = np.repeat(np.repeat(blocks, 9, 0), 7, 1)[:h, :w].copy()
    inst[rng.random((h, w)) < 0.02] = 0
    u8 = rng.integers(0, 256, (2, h, w), dtype=np.uint8)
    h30, w30 = -(-h // 12), -(-w // 12)
    dem = rng.normal(300, 50, (h30, w30)).astype(np.float32)
    slope = rng.uniform(0, 60, (h30, w30)).astype(np.float32)
    dem[rng.random(dem.shape) < 0.1] = np.nan
    slope[rng.random(slope.shape) < 0.1] = np.nan
    aux = {"nod": rng.integers(0, 5, (h // 16, w // 16), dtype=np.uint8), "dem": dem,
           "slope": slope, "water": rng.random((h30, w30)) < 0.2,
           "crops": rng.random((h30, w30)) < 0.6}
    return inst, u8, aux, n


@pytest.mark.parametrize(("seed", "rows"), [(0, 2048), (1, 64), (2, 37)])
def test_parcel_attrs_is_byte_identical(seed, rows):
    inst, u8, aux, n = _tile(seed)
    inst[100:180] = 0  # an empty strip is skipped
    read = lambda r0, r1: u8[:, r0:r1]
    cnt, cy, cx, attrs = ps.parcel_attrs(inst, read, aux, n, rows=rows)
    rcnt, mean = _ref_parcel_attrs(inst, read, aux, n, rows=rows)
    np.testing.assert_array_equal(cnt, rcnt)
    np.testing.assert_array_equal(cy, mean["y"])
    np.testing.assert_array_equal(cx, mean["x"])
    names = {"pf_mean": "pf", "pb_mean": "pb", "frac_nodata_1q": "nod1",
             "frac_nodata_3q": "nod3", "frac_water": "water", "frac_crops_ever": "crops",
             "slope_mean": "slope", "elev_mean": "dem"}
    for a, k in names.items():
        np.testing.assert_array_equal(attrs[a], mean[k], err_msg=a)
    steep = np.where(np.isnan(mean["slope"]), np.nan, mean["steep"])
    np.testing.assert_array_equal(attrs["frac_slope_gt30"], steep)


def test_band_and_mask_polygonize_like_a_relabelled_window():
    "A full-width band masked to a window's parcels gives the old window's shapes exactly."
    inst, _u8, _aux, n = _tile(3)
    rng = np.random.default_rng(3)
    ids = np.unique(rng.integers(1, n, 15))
    y0, y1, x0, x1 = 41, 613, 77, 401
    lut = np.zeros(n, np.int32)
    lut[ids] = ids
    owned = lut[inst[y0:y1, x0:x1]]
    t_old = (2.5, 0.0, 499980.0 + 2.5 * x0, 0.0, -2.5, 4600020.0 - 2.5 * y0)
    t_new = (2.5, 0.0, 499980.0, 0.0, -2.5, 4600020.0 - 2.5 * y0)
    old = contourrs.shapes(owned, mask=owned > 0, transform=t_old)
    keep = np.zeros(n, bool)
    keep[ids] = True
    band = inst[y0:y1]
    new = contourrs.shapes(band, mask=ps.keep_mask(band, keep, x0, x1, rows=50), transform=t_new)
    assert len(old) > 10
    assert new == old


def test_copied_narrow_box_polygonizes_like_a_relabelled_window():
    "The narrow-window path: a contiguous copy of the box, masked, gives the old shapes."
    inst, _u8, _aux, n = _tile(4)
    ids = np.array([3, 7, 11, 19, 23])
    y0, y1, x0, x1 = 5, 333, 120, 260
    lut = np.zeros(n, np.int32)
    lut[ids] = ids
    owned = lut[inst[y0:y1, x0:x1]]
    t = (2.5, 0.0, 499980.0 + 2.5 * x0, 0.0, -2.5, 4600020.0 - 2.5 * y0)
    old = contourrs.shapes(owned, mask=owned > 0, transform=t)
    keep = np.zeros(n, bool)
    keep[ids] = True
    lab = np.ascontiguousarray(inst[y0:y1, x0:x1])
    new = contourrs.shapes(lab, mask=ps.keep_mask(lab, keep, 0, x1 - x0), transform=t)
    assert len(old) > 5
    assert new == old
