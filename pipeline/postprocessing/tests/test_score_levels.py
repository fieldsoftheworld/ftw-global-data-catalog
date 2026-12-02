"""The uint8 class map gives fbp the same classes and probabilities as the float16 one."""

import numpy as np

from score_levels import class_map


def float16_class_map(u8):
    """The class map outlines.py built before fbp 0.3.0 read uint8 levels."""
    pf, pb = u8.astype(np.float32) / 255
    prob = np.stack([np.clip(1 - pf - pb, 0, 1), pf, pb]).astype(np.float16)
    return prob.argmax(0).astype(np.uint8), prob


def scores():
    """Every (field, boundary) byte pair, plus a random window with an odd row count."""
    f, b = np.meshgrid(np.arange(256), np.arange(256), indexing="ij")
    every = np.stack([f, b]).astype(np.uint8)
    rng = np.random.default_rng(0)
    return [every, rng.integers(0, 256, (2, 1037, 300), dtype=np.uint8)]


def test_classes_match_float16():
    for u8 in scores():
        seg, _ = class_map(u8, rows=128)
        want, _ = float16_class_map(u8)
        assert np.array_equal(seg, want)


def test_levels_are_what_fbp_rounds_float16_to():
    for u8 in scores():
        _, lv = class_map(u8, rows=128)
        _, p16 = float16_class_map(u8)
        # fbp's fast backend rounds float probabilities with rint(p * 255) / 255 and reads
        # uint8 levels k as float32(k) / 255; both must land on the same float32 values
        rounded = np.rint(p16.astype(np.float32) * 255) / 255
        assert np.array_equal(lv.astype(np.float32) / 255, rounded.astype(np.float32))
        assert np.array_equal(lv[1:], u8)
