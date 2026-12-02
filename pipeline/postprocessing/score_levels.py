"""uint8 class map and probability levels of a score window, the input fbp reads."""

import numpy as np

#: Background level of a (field, boundary) byte pair, clip(255 - f - b). It is also the 1/255
#: level of the float background clip(1 - f/255 - b/255) that the float16 class map computed.
BG_LEVEL = np.clip(255 - np.arange(256)[:, None] - np.arange(256)[None, :], 0, 255).astype(
    np.uint8
)


def class_map(u8: np.ndarray, rows: int = 512) -> tuple[np.ndarray, np.ndarray]:
    """uint8 argmax classes and uint8 (background, field, boundary) levels of a window.

    fbp reads uint8 probabilities as levels of 1/255, which is how the score COG stores them,
    so the classes and labels are the same as from float16 probabilities at a quarter of the
    memory of fbp's float32 copy. Built in row blocks, so the int64 index copies made by the
    lookup and by argmax stay small.
    """
    _, h, w = u8.shape
    prob = np.empty((3, h, w), np.uint8)
    prob[1:] = u8
    seg = np.empty((h, w), np.uint8)
    for r in range(0, h, rows):
        prob[0, r : r + rows] = BG_LEVEL[u8[0, r : r + rows], u8[1, r : r + rows]]
        seg[r : r + rows] = prob[:, r : r + rows].argmax(0)
    return seg, prob
