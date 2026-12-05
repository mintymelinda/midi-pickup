"""Shared deterministic nine-channel R/C mismatch stress profiles.

This module intentionally has no dependency on the full Hall AFE or Stage 2
model so it can be embedded in the self-contained shared-impedance review ZIP.
The profiles are scenario assignments, not measured components or a statistical
production distribution.
"""
from __future__ import annotations

from typing import TypedDict


class ChannelMismatchProfile(TypedDict):
    channel: int
    scenario: str
    r1_scale: float
    r2_scale: float
    c1_scale: float
    c2_scale: float


def channel_mismatch_profiles() -> list[ChannelMismatchProfile]:
    """Return the fixed, reviewed R/C corner pattern for each victim channel."""
    patterns = [
        ("nominal", 1.00, 1.00, 1.00, 1.00),
        ("all_low", 0.99, 0.99, 0.95, 0.95),
        ("all_high", 1.01, 1.01, 1.05, 1.05),
        ("r1_low_c1_high", 0.99, 1.00, 1.05, 1.00),
        ("r1_high_c1_low", 1.01, 1.00, 0.95, 1.00),
        ("r2_low_c2_high", 1.00, 0.99, 1.00, 1.05),
        ("r2_high_c2_low", 1.00, 1.01, 1.00, 0.95),
        ("resistors_low_caps_high", 0.99, 0.99, 1.05, 1.05),
        ("resistors_high_caps_low", 1.01, 1.01, 0.95, 0.95),
    ]
    return [
        {
            "channel": index + 1,
            "scenario": name,
            "r1_scale": r1,
            "r2_scale": r2,
            "c1_scale": c1,
            "c2_scale": c2,
        }
        for index, (name, r1, r2, c1, c2) in enumerate(patterns)
    ]
