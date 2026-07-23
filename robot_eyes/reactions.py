"""One-shot reactions: short animations layered on top of the current emotion.

A reaction is a brief, self-terminating motion (a wink, a giggle, a confused
head-shake…) that plays *over* whatever emotion is active and then disappears,
leaving the base state untouched. This is different from an emotion, which is a
persistent state reached by interpolation.

Each reaction is a small function of normalised time ``t`` in ``[0, 1]`` that
returns a :class:`ReactionOutput` of additive offsets. :class:`ReactionPlayer`
runs one at a time and reports whether it is still active.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

from .interpolation import clamp, smoothstep

# A reaction body maps normalised time [0,1] -> ReactionOutput.
ReactionFn = Callable[[float], "ReactionOutput"]


@dataclass
class ReactionOutput:
    """Additive contribution of a reaction on a single frame."""

    gaze_x: float = 0.0            # px, added to the gaze offset
    gaze_y: float = 0.0            # px
    size_scale: float = 1.0       # multiplies eye size
    # Per-eye blink override in [0,1], or None to leave that eye alone.
    blink_left: float | None = None
    blink_right: float | None = None


@dataclass
class _Reaction:
    name: str
    duration: float
    fn: ReactionFn


def _half_sine(t: float) -> float:
    """0 -> 1 -> 0 over t in [0,1] (used for smooth open/close)."""
    return math.sin(clamp(t) * math.pi)


def _decay(t: float) -> float:
    """1 -> 0 falloff, for oscillations that fade out."""
    return 1.0 - clamp(t)


# --- Reaction bodies ---------------------------------------------------------
def _wink(t: float) -> ReactionOutput:
    # Right eye closes and opens once; left eye stays open.
    return ReactionOutput(blink_right=_half_sine(t))


def _blink(t: float) -> ReactionOutput:
    v = _half_sine(t)
    return ReactionOutput(blink_left=v, blink_right=v)


def _confused(t: float) -> ReactionOutput:
    # Quick horizontal shake that fades out (a puzzled "huh?").
    amp = 34.0 * _decay(t)
    return ReactionOutput(gaze_x=amp * math.sin(t * math.pi * 6.0))


def _laugh(t: float) -> ReactionOutput:
    # Bouncy upward hops + a little size pulse; a couple of quick blinks.
    hop = -22.0 * abs(math.sin(t * math.pi * 3.0)) * (0.6 + 0.4 * _decay(t))
    size = 1.0 + 0.04 * math.sin(t * math.pi * 6.0)
    return ReactionOutput(gaze_y=hop, size_scale=size)


def _nod(t: float) -> ReactionOutput:
    # Two gentle down-up nods (agreement).
    return ReactionOutput(gaze_y=26.0 * math.sin(t * math.pi * 4.0) * _decay(t))


def _shake(t: float) -> ReactionOutput:
    # Two side-to-side "no" shakes.
    return ReactionOutput(gaze_x=30.0 * math.sin(t * math.pi * 4.0) * _decay(t))


def _look_around(t: float) -> ReactionOutput:
    # Glance right, then left, then back to centre via smooth waypoints.
    waypoints = [(0.0, 0.0), (55.0, 0.0), (-55.0, 0.0), (0.0, 0.0)]
    segs = len(waypoints) - 1
    p = clamp(t) * segs
    i = min(int(p), segs - 1)
    local = smoothstep(p - i)
    ax, ay = waypoints[i]
    bx, by = waypoints[i + 1]
    return ReactionOutput(
        gaze_x=ax + (bx - ax) * local,
        gaze_y=ay + (by - ay) * local,
    )


def _pop(t: float) -> ReactionOutput:
    # A quick surprised "pop": scale up fast, settle back.
    return ReactionOutput(size_scale=1.0 + 0.28 * _half_sine(t))


REACTIONS: dict[str, _Reaction] = {
    "wink": _Reaction("wink", 0.45, _wink),
    "blink": _Reaction("blink", 0.20, _blink),
    "confused": _Reaction("confused", 0.9, _confused),
    "laugh": _Reaction("laugh", 1.2, _laugh),
    "nod": _Reaction("nod", 0.9, _nod),
    "shake": _Reaction("shake", 0.9, _shake),
    "look_around": _Reaction("look_around", 1.6, _look_around),
    "pop": _Reaction("pop", 0.5, _pop),
}


class ReactionPlayer:
    """Plays at most one reaction at a time and yields its per-frame output."""

    def __init__(self) -> None:
        self._reaction: _Reaction | None = None
        self._elapsed = 0.0

    @property
    def active(self) -> bool:
        return self._reaction is not None

    @property
    def current(self) -> str | None:
        return self._reaction.name if self._reaction else None

    def play(self, name: str) -> None:
        try:
            self._reaction = REACTIONS[name]
        except KeyError:
            raise KeyError(
                f"Unknown reaction {name!r}. Available: {', '.join(sorted(REACTIONS))}"
            ) from None
        self._elapsed = 0.0

    def update(self, dt: float) -> ReactionOutput:
        if self._reaction is None:
            return ReactionOutput()
        self._elapsed += dt
        t = self._elapsed / self._reaction.duration
        if t >= 1.0:
            out = self._reaction.fn(1.0)
            self._reaction = None
            return ReactionOutput()      # finished: no residual contribution
        return self._reaction.fn(t)


def available_reactions() -> list[str]:
    return sorted(REACTIONS)
