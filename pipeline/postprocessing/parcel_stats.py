"""Per-parcel sums and the polygonize mask, without whole-strip temporaries.

On a tile where most pixels belong to a parcel (38NLH: four merged regions of 119M-570M
pixels cover 1.1G of its 1.6G), the numpy versions of these two steps held 7-10 GB on top of the tile's label image: int64
``nonzero`` coordinates and float64 weights for each ``bincount`` per 2048-row strip, and an
int64 index copy plus an int32 relabelled copy of a polygonize window, which a merged
parcel can stretch over most of the tile. Both steps here give byte-identical results.
"""

import numpy as np
from numba import njit

#: Accumulator rows of ``_strip_sums``, in the order the numpy version summed them.
KEYS = ("pf", "pb", "nod1", "nod3", "water", "crops", "slope", "steep", "dem", "y", "x")


@njit(cache=True)
def _strip_sums(lab, r0, u8, nod, slope, water, crops, dem, cnt, acc):
    """Add one row strip's pixels to per-label ``cnt`` and ``acc`` (rows as in ``KEYS``).

    Pixels are taken in row-major order and added one at a time in float64, which is what
    ``np.bincount(idx, weights)`` does over the strip's ``lab[lab > 0]``.
    """
    nh, nw = nod.shape
    ah, aw = dem.shape
    for i in range(lab.shape[0]):
        rr = r0 + i
        qi = min(rr // 16, nh - 1)
        ai = min(rr // 12, ah - 1)
        for j in range(lab.shape[1]):
            k = lab[i, j]
            if k <= 0:
                continue
            q = nod[qi, min(j // 16, nw - 1)]
            aj = min(j // 12, aw - 1)
            s = slope[ai, aj]
            cnt[k] += 1
            acc[0, k] += u8[0, i, j] / 255.0
            acc[1, k] += u8[1, i, j] / 255.0
            acc[2, k] += 1.0 if q >= 1 else 0.0
            acc[3, k] += 1.0 if q >= 3 else 0.0
            acc[4, k] += 1.0 if water[ai, aj] else 0.0
            acc[5, k] += 1.0 if crops[ai, aj] else 0.0
            acc[6, k] += np.float64(s)
            acc[7, k] += 1.0 if s > 30 else 0.0
            acc[8, k] += np.float64(dem[ai, aj])
            acc[9, k] += rr
            acc[10, k] += j


def parcel_attrs(inst: np.ndarray, read, aux: dict, n_id: int, rows: int = 2048):
    """Pixel count, centroid row and column, and the per-parcel means of the label image.

    ``read(r0, r1)`` returns the (2, r1 - r0, W) uint8 scores of a row strip. Each strip is
    summed on its own and then added to the totals, as before, so the float64 results do not
    depend on how the work is done inside a strip.
    """
    tot = np.zeros((len(KEYS), n_id))
    cnt = np.zeros(n_id)
    s_acc = np.empty((len(KEYS), n_id))
    s_cnt = np.empty(n_id, np.int64)
    for r in range(0, inst.shape[0], rows):
        lab = inst[r : r + rows]
        if not lab.any():  # labels are >= 0, so this is "any parcel pixel"
            continue
        u8 = read(r, r + lab.shape[0])
        s_acc.fill(0.0)
        s_cnt.fill(0)
        _strip_sums(lab, r, u8, aux["nod"], aux["slope"], aux["water"], aux["crops"],
                    aux["dem"], s_cnt, s_acc)
        cnt += s_cnt
        tot += s_acc
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = dict(zip(KEYS, tot / cnt, strict=True))
    attrs = {
        "pf_mean": mean["pf"],
        "pb_mean": mean["pb"],
        "frac_nodata_1q": mean["nod1"],
        "frac_nodata_3q": mean["nod3"],
        "frac_water": mean["water"],
        "frac_crops_ever": mean["crops"],
        # Without DEM coverage the slope is unknown, not flat. The sum propagates NaN into
        # slope_mean, and the steep share is masked to match (nan_to_num here would report
        # coastal parcels as 0 degrees).
        "slope_mean": mean["slope"],
        "frac_slope_gt30": np.where(np.isnan(mean["slope"]), np.nan, mean["steep"]),
        "elev_mean": mean["dem"],
    }
    return cnt, mean["y"], mean["x"], attrs


def keep_mask(band: np.ndarray, keep: np.ndarray, x0: int, x1: int, rows: int = 512) -> np.ndarray:
    """``keep[band]`` inside columns ``x0:x1`` and False outside, as a bool array.

    ``band`` is a C-contiguous block of the label image for contourrs (full-width rows of it
    when a window's parcels span more than half the tile). A plain ``keep[band]`` would first copy the int32 labels to int64
    indices (8 bytes a pixel); here that copy covers ``rows`` rows at a time. ``band`` values
    must be ``< len(keep)``.
    """
    out = np.zeros(band.shape, bool)
    for r in range(0, band.shape[0], rows):
        out[r : r + rows, x0:x1] = np.take(keep, band[r : r + rows, x0:x1], mode="clip")
    return out
