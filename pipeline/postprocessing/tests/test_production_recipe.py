"""Production hole filling must preserve the reference topology and strict size rule."""

import numpy as np
from scipy import ndimage as ndi

from production_recipe import check_equivalence, fill_holes_indexed


def reference_fill(inst, max_area):
    """Pinned fbp rule expressed as whole-array scans for differential testing."""
    if max_area == 0:
        return inst
    components, n = ndi.label(inst == 0)
    out = inst.copy()
    for ident in range(1, n + 1):
        mask = components == ident
        if mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any():
            continue
        if max_area > 0 and mask.sum() >= max_area:
            continue
        nearby = inst[ndi.binary_dilation(mask) & ~mask]
        owners = np.unique(nearby[nearby > 0])
        if len(owners) == 1:
            out[mask] = owners[0]
    return out


def test_indexed_matches_reference():
    assert check_equivalence(reference_fill) == 155


def test_hole_area_exclusive_and_field_divider_preserved():
    a = np.ones((24, 24), np.int32)
    a[3, 3:18] = 0
    a[7, 3:19] = 0
    a[12:, 12:] = 2
    a[15:17, 11:13] = 0
    a[:2, 20] = 0
    out = fill_holes_indexed(a, 16)
    assert np.all(out[3, 3:18] == 1)
    assert np.all(out[7, 3:19] == 0)
    assert np.all(out[15:17, 11:13] == 0)
    assert np.all(out[:2, 20] == 0)
    assert np.array_equal(out[a > 0], a[a > 0])
