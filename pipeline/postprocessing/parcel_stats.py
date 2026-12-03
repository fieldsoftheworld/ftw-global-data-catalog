"""Per-parcel attributes (via fbp's ``label_stats``) and the polygonize mask.

On a tile where most pixels belong to a parcel (38NLH: four merged regions of 119M-570M
pixels cover 1.1G of its 1.6G), the numpy versions of these two steps held 7-10 GB on top of the tile's label image: int64
``nonzero`` coordinates and float64 weights for each ``bincount`` per 2048-row strip, and an
int64 index copy plus an int32 relabelled copy of a polygonize window, which a merged
parcel can stretch over most of the tile. Both steps here give byte-identical results.
"""

import numpy as np
from fbp.core.zonal import Stat, label_stats, pack_layers

#: Rows of the per-strip sums, in the order the numpy version summed them.
KEYS = ("pf", "pb", "nod1", "nod3", "water", "crops", "slope", "steep", "dem", "y", "x")

# Layers 0-4 of ``pack_aux``; the NaN of a slope without DEM coverage propagates.
_STATS = (
    Stat(0, "ge", 1),  # nod1: nodata quarters >= 1
    Stat(0, "ge", 3),  # nod3
    Stat(1),  # water
    Stat(2),  # crops
    Stat(3),  # slope
    Stat(3, "gt", 30),  # steep
    Stat(4),  # dem
)


def pack_aux(aux: dict):
    """The tile's aux rasters as fbp ``label_stats`` layers (nodata on the 1/16 grid)."""
    return pack_layers(
        ((aux["nod"], 16), (aux["water"], 12), (aux["crops"], 12), (aux["slope"], 12),
         (aux["dem"], 12))
    )


def parcel_attrs(inst: np.ndarray, read, aux: dict, n_id: int, rows: int = 2048):
    """Pixel count, centroid row and column, and the per-parcel means of the label image.

    ``read(r0, r1)`` returns the (2, r1 - r0, W) uint8 scores of a row strip. Each strip is
    summed on its own and then added to the totals, as before, so the float64 results do not
    depend on how the work is done inside a strip.
    """
    layers = pack_aux(aux)
    tot = np.zeros((len(KEYS), n_id))
    cnt = np.zeros(n_id)
    for r in range(0, inst.shape[0], rows):
        lab = inst[r : r + rows]
        if not lab.any():  # labels are >= 0, so this is "any parcel pixel"
            continue
        s_cnt, s = label_stats(
            lab, n_id, fine=read(r, r + lab.shape[0]), fine_div=255.0, layers=layers,
            stats=_STATS, offset=(r, 0),
        )
        cnt += s_cnt
        # Row sums are exact integers in float64, so adding r per pixel afterwards gives
        # the same bits as summing tile rows.
        tot += np.vstack([s[2:11], s[0] + r * s_cnt, s[1]])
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
