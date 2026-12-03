"""Approved R10/H100 recipe and equivalent bounded-work hole filling."""

import hashlib
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

SPEC = "nbg-pb-h0.01-t0.5+R10+F10+G2+H100lt+A900"
RECIPE = "prob10-holes100-v1"


def fill_holes_indexed(inst, max_area):
    """Same four-connected/single-owner/strict-area rule as fbp 0.3.0 (unchanged since 0.2.0).

    Bound each component scan to its bounding box instead of repeatedly scanning
    the full production raster. Owner lookup always uses the original labels.
    """
    if max_area == 0:
        return inst
    bg, n = ndi.label(inst == 0)
    if n == 0:
        return inst
    counts = np.bincount(bg.ravel())
    out = inst.copy()
    for ident, sl in enumerate(ndi.find_objects(bg), 1):
        if sl is None or (max_area > 0 and counts[ident] >= max_area):
            continue
        y, x = sl
        if (
            y.start == 0
            or x.start == 0
            or y.stop == inst.shape[0]
            or x.stop == inst.shape[1]
        ):
            continue
        box = (slice(y.start - 1, y.stop + 1), slice(x.start - 1, x.stop + 1))
        hole = bg[box] == ident
        adjacent = inst[box][ndi.binary_dilation(hole) & ~hole]
        owners = np.unique(adjacent[adjacent > 0])
        if len(owners) == 1:
            out[box][hole] = owners[0]
    return out


def check_equivalence(reference):
    """Fail startup if indexed filling diverges from the pinned implementation."""
    rng = np.random.default_rng(20261031)
    fixtures = []
    for _ in range(30):
        a = rng.integers(0, 4, (24, 29), dtype=np.int32)
        fixtures.append(a)
    a = np.ones((32, 32), np.int32)
    a[5, 5:20] = 0  # 15px filled at16; exact16 excluded.
    a[10, 5:21] = 0
    a[0:2, 25] = 0  # Border-connected component retained.
    a[20:, 16:] = 2
    a[24:26, 15:17] = 0  # Two owners retained.
    fixtures.append(a)
    for a in fixtures:
        for threshold in (0, 4, 8, 16, -1):
            assert np.array_equal(
                reference(a, threshold), fill_holes_indexed(a, threshold)
            )
    return len(fixtures) * 5


def configure():
    """Pin dependency, change only approved parameters, validate the optimization."""
    import importlib.metadata
    from dataclasses import asdict, replace

    import fbp
    import fbp.core.postprocess as post

    assert importlib.metadata.version("ftw-fbp") == "0.4.0"
    assert fbp.FTW_2E.min_mean_field_probability == 0.25
    assert fbp.FTW_2E.fill_holes_px == 0
    assert fbp.FTW_2E.min_area_m2 == 900
    method = replace(fbp.FTW_2E, min_mean_field_probability=0.10, fill_holes_px=16)
    before, after = asdict(fbp.FTW_2E), asdict(method)
    assert {k for k in before if before[k] != after[k]} == {
        "min_mean_field_probability",
        "fill_holes_px",
    }
    count = check_equivalence(post.fill_holes)
    original_sha = hashlib.sha256(Path(post.__file__).read_bytes()).hexdigest()
    assert (
        original_sha
        == "f1099619e142279e9a0dfccf2414570169c64272f4fd82b33bf116891d5e3923"
    )
    post.fill_holes = fill_holes_indexed
    stamp = {
        "spec": SPEC + "+q1",
        "backend": "fast",
        "recipe": RECIPE,
        "extraction_parameters": after,
        "hole_area_m2_exclusive": 100,
        "hole_filler_reference_sha256": original_sha,
        "recipe_module_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "hole_filler_equivalence_cases": count,
    }
    return method, stamp
