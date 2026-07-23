"""Easing functions and dataclass interpolation.

Transitions between emotions are produced by linearly interpolating every
numeric field of :class:`~robot_eyes.emotions.EmotionParams`, with the progress
``t`` first passed through an easing curve so the motion accelerates and
decelerates smoothly instead of moving at a constant, robotic speed.
"""

from __future__ import annotations

import math
from dataclasses import fields, is_dataclass, replace
from typing import TypeVar

T = TypeVar("T")


def lerp(a: float, b: float, t: float) -> float:
    """Linear interpolation between ``a`` and ``b``."""
    return a + (b - a) * t


def clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def ease_in_out_cubic(t: float) -> float:
    """Smooth S-curve easing (slow-fast-slow), ``t`` in ``[0, 1]``."""
    t = clamp(t)
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - pow(-2.0 * t + 2.0, 3) / 2.0


def ease_out_back(t: float, overshoot: float = 1.70158) -> float:
    """Easing that slightly overshoots then settles -- nice for a lively pop."""
    t = clamp(t)
    c1 = overshoot
    c3 = c1 + 1.0
    return 1.0 + c3 * pow(t - 1.0, 3) + c1 * pow(t - 1.0, 2)


def smoothstep(t: float) -> float:
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def lerp_dataclass(a: T, b: T, t: float) -> T:
    """Recursively interpolate every numeric field of two matching dataclasses.

    ``a`` and ``b`` must be instances of the same dataclass type. Nested
    dataclasses are interpolated recursively; non-numeric fields take ``b``.
    """
    if not (is_dataclass(a) and is_dataclass(b)):
        raise TypeError("lerp_dataclass expects two dataclass instances")

    changes = {}
    for f in fields(a):
        va = getattr(a, f.name)
        vb = getattr(b, f.name)
        if is_dataclass(va):
            changes[f.name] = lerp_dataclass(va, vb, t)
        elif isinstance(va, (int, float)) and isinstance(vb, (int, float)):
            changes[f.name] = lerp(va, vb, t)
        else:
            changes[f.name] = vb
    return replace(a, **changes)


def approach(current: float, target: float, dt: float, speed: float) -> float:
    """Frame-rate independent exponential move of ``current`` toward ``target``.

    ``speed`` is roughly "how quickly" (higher == snappier). Used for smoothing
    idle gaze so saccades ease into place instead of jumping.
    """
    factor = 1.0 - math.exp(-speed * dt)
    return current + (target - current) * factor
