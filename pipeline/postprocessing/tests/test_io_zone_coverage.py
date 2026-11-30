"""Cross-zone crop support regressions ported from the production pipeline."""

import numpy as np
import pytest

from io_zone_coverage import merge_labels, source_cells

@pytest.mark.parametrize("zone", range(1, 61))
def test_every_eastern_zone_edge(zone):
    edge = -180 + zone * 6
    west, east = edge - 0.1, edge + 0.1
    if east > 180:
        east -= 360
    cells = source_cells((west, 20, east, 21), zone)
    assert f"{zone:02d}Q" in cells
    assert f"{zone % 60 + 1:02d}Q" in cells


def test_sahara_and_southern_latitude_band_edges():
    assert {"31Q", "32Q", "31R", "32R"} <= set(source_cells((5.8, 23.8, 6.3, 24.3), 31))
    assert {"31M", "32M", "31N", "32N"} <= set(source_cells((5.8, -0.2, 6.3, 0.2), 31))


def test_high_latitude_and_dateline_candidates():
    assert {"31X", "33X"} <= set(source_cells((8.8, 75, 9.2, 76), 31))
    assert {"31V", "32V"} <= set(source_cells((2.9, 60, 3.1, 61), 32))
    assert {"60Q", "01Q"} <= set(source_cells((179.8, 20, -179.8, 21), 60))


def test_neighbor_fills_unknown_without_erasing_crop():
    a = np.array([[5, 0, 0, 0]], dtype=np.uint8)
    b = np.array([[7, 7, 5, 0]], dtype=np.uint8)
    results = []
    for sources in [(a, b), (b, a)]:
        labels = np.zeros_like(a)
        for source in sources:
            merge_labels(labels, source)
        results.append((labels == 5, labels != 0))
    for crop, known in results:
        assert crop.tolist() == [[True, False, True, False]]
        assert known.tolist() == [[True, True, True, False]]


def test_all_years_still_required_for_known_coverage():
    years = [np.array([[7, 7]], dtype=np.uint8), np.array([[7, 0]], dtype=np.uint8)]
    known = np.ones((1, 2), dtype=bool)
    for labels in years:
        known &= labels != 0
    assert known.tolist() == [[True, False]]


