"""Stabilize IO eligibility only at independently recorded native area boundaries."""

import numpy as np

VERSION = "native-area-boundaries-v1"
BOUNDARIES = (900.0, 5_000_000.0)
# One square centimetre: far below the 3.125 m² half-cell area quantum.
MAX_ROUNDTRIP_ERROR_M2 = 0.0001


def stabilize_area(projected_area, native_area):
    """Restore exact native limits after a numerically consistent CRS round trip.

    This changes classification inputs only, never geometry or stored metrics.
    Nearby areas without an exact native boundary value are not rounded. A
    finite but inconsistent boundary claim fails closed; nonfinite projected
    areas remain unknown to the existing filter.
    """
    projected = np.asarray(projected_area, dtype=np.float64)
    native = np.asarray(native_area, dtype=np.float64)
    if projected.shape != native.shape or projected.ndim != 1:
        raise ValueError("Native and projected areas must be matching vectors")
    result = projected.copy()
    for boundary in BOUNDARIES:
        selected = (native == boundary) & np.isfinite(projected)
        if np.any(np.abs(projected[selected] - boundary) > MAX_ROUNDTRIP_ERROR_M2):
            raise ValueError("Native boundary area disagrees with projected geometry")
        result[selected] = boundary
    return result
