"""Conservative global IO source selection for a prediction footprint.

Candidate cells deliberately include neighboring nominal zones/bands. Actual
raster masks determine coverage; nominal MGRS rectangles never establish it.
This includes UTM overhangs, the antimeridian and widened high-latitude zones.
"""

import math

import numpy as np

BANDS = "CDEFGHJKLMNPQRSTUVWX"


def source_cells(bbox, owner_zone):
    """Return candidate IO cells, including neighbors of all touched zones.

    bbox is densified geographic (west, south, east, north); west > east
    represents an antimeridian crossing. Missing candidates remain unknown.
    """
    west, south, east, north = bbox
    if not all(math.isfinite(v) for v in bbox):
        raise ValueError("Nonfinite geographic footprint")
    if not (-180 <= west <= 180 and -180 <= east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Invalid geographic footprint")
    if not 1 <= owner_zone <= 60:
        raise ValueError("Invalid owner zone")
    intervals = [(west, east)] if west <= east else [(west, 180), (-180, east)]
    zones = {owner_zone}
    for zone in range(1, 61):
        lo = -180 + (zone - 1) * 6
        if any(w <= lo + 6 and e >= lo for w, e in intervals):
            zones.add(zone)
    zones = {((z - 1 + offset) % 60) + 1 for z in zones for offset in (-1, 0, 1)}
    bands = set()
    for i, _ in enumerate(BANDS):
        lo, hi = -80 + 8 * i, 84 if i == 19 else -72 + 8 * i
        if south <= hi and north >= lo:
            bands.update(j for j in (i - 1, i, i + 1) if 0 <= j < len(BANDS))
    return [f"{z:02d}{BANDS[i]}" for z in sorted(zones) for i in sorted(bands)]


def merge_labels(labels, incoming):
    """Union crop support; fill missing coverage without erasing prior crops.

    Both arrays are uint8 IO classes already warped onto the same grid, with
    masked/nodata pixels normalized to zero. Class 5 is cropland. Overlapping
    sources cannot make the result depend on source iteration order for the
    crop/known masks consumed by the filter.
    """
    if labels.shape != incoming.shape:
        raise ValueError("IO grid shape mismatch")
    if labels.dtype != np.uint8 or incoming.dtype != np.uint8:
        raise ValueError("IO labels must be uint8")
    fill = (labels == 0) & (incoming != 0)
    labels[fill] = incoming[fill]
    labels[incoming == 5] = 5
