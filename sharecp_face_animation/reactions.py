# Copyright 2026 Enrico Donato
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""One-shot reactions: short animations layered over the current emotion.

A reaction is a brief, self-terminating motion -- a wink, a giggle, a puzzled
head-shake -- that plays *on top of* whatever emotion is active and then
disappears, leaving the underlying state untouched. That is what distinguishes
it from an emotion, which is a persistent state reached by interpolation.

Each reaction is a pure function of normalised time ``t`` in ``[0, 1]`` that
returns a :class:`ReactionOutput` of **additive** offsets;
:class:`ReactionPlayer` runs at most one at a time. To add a reaction, write
such a function and register it in :data:`REACTIONS` -- nothing else to touch.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

from .interpolation import clamp, smoothstep

#: A reaction body: normalised time in ``[0, 1]`` -> its offsets for that frame.
ReactionFn = Callable[[float], "ReactionOutput"]


@dataclass
class ReactionOutput:
    """What a reaction contributes on a single frame.

    Values are *added* to (or, for ``size_scale``, multiplied into) the state
    produced by the emotion and the alive layer, so a reaction composes with
    any expression.
    """

    gaze_x: float = 0.0        # px, added to the horizontal gaze offset
    gaze_y: float = 0.0        # px, added to the vertical gaze offset
    size_scale: float = 1.0    # multiplies the eye size
    blink_left: float | None = None    # 0..1 override, None = leave this eye alone
    blink_right: float | None = None


@dataclass
class _Reaction:
    """A registered reaction: its name, how long it lasts, and its body."""

    name: str
    duration: float            # seconds
    fn: ReactionFn


def _half_sine(t: float) -> float:
    """0 -> 1 -> 0 across ``t``; a smooth close-and-open."""
    return math.sin(clamp(t) * math.pi)


def _decay(t: float) -> float:
    """1 -> 0 ramp, so an oscillation fades out instead of stopping abruptly."""
    return 1.0 - clamp(t)


# --- Reaction bodies ---------------------------------------------------------
def _wink(t: float) -> ReactionOutput:
    """Right eye closes and opens once; the left one stays open."""
    return ReactionOutput(blink_right=_half_sine(t))


def _blink(t: float) -> ReactionOutput:
    """Blink both eyes once, deliberately."""
    v = _half_sine(t)
    return ReactionOutput(blink_left=v, blink_right=v)


def _confused(t: float) -> ReactionOutput:
    """Quick horizontal shake that fades out -- a puzzled "huh?"."""
    return ReactionOutput(gaze_x=34.0 * _decay(t) * math.sin(t * math.pi * 6.0))


def _laugh(t: float) -> ReactionOutput:
    """Bouncy upward hops with a faint size pulse."""
    hop = -22.0 * abs(math.sin(t * math.pi * 3.0)) * (0.6 + 0.4 * _decay(t))
    return ReactionOutput(gaze_y=hop,
                          size_scale=1.0 + 0.04 * math.sin(t * math.pi * 6.0))


def _nod(t: float) -> ReactionOutput:
    """Two gentle down-up nods: agreement."""
    return ReactionOutput(gaze_y=26.0 * math.sin(t * math.pi * 4.0) * _decay(t))


def _shake(t: float) -> ReactionOutput:
    """Two side-to-side shakes: disagreement."""
    return ReactionOutput(gaze_x=30.0 * math.sin(t * math.pi * 4.0) * _decay(t))


def _look_around(t: float) -> ReactionOutput:
    """Glance right, then left, then back to centre through smooth waypoints."""
    waypoints = [(0.0, 0.0), (55.0, 0.0), (-55.0, 0.0), (0.0, 0.0)]
    segments = len(waypoints) - 1
    position = clamp(t) * segments
    i = min(int(position), segments - 1)
    local = smoothstep(position - i)          # ease within the current segment
    (ax, ay), (bx, by) = waypoints[i], waypoints[i + 1]
    return ReactionOutput(gaze_x=ax + (bx - ax) * local,
                          gaze_y=ay + (by - ay) * local)


def _pop(t: float) -> ReactionOutput:
    """Scale up quickly and settle back: a startled pop."""
    return ReactionOutput(size_scale=1.0 + 0.28 * _half_sine(t))


#: Every available reaction, by name. Add yours here.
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
    """Plays at most one reaction at a time and yields its per-frame output.

    Starting a new reaction replaces any reaction still running, so rapid
    triggers never pile up.
    """

    def __init__(self) -> None:
        self._reaction: _Reaction | None = None
        self._elapsed = 0.0

    @property
    def active(self) -> bool:
        """Return ``True`` while a reaction is still playing."""
        return self._reaction is not None

    @property
    def current(self) -> str | None:
        """Name of the reaction playing, or ``None``."""
        return self._reaction.name if self._reaction else None

    def play(self, name: str) -> None:
        """Start reaction ``name``, replacing any that is still running."""
        try:
            self._reaction = REACTIONS[name]
        except KeyError:
            raise KeyError(f"Unknown reaction {name!r}. "
                           f"Available: {', '.join(sorted(REACTIONS))}") from None
        self._elapsed = 0.0

    def update(self, dt: float) -> ReactionOutput:
        """Advance by ``dt`` and return this frame's offsets.

        Returns a neutral (all-zero) output when nothing is playing, and on the
        frame a reaction ends -- so it leaves no residual offset behind.
        """
        if self._reaction is None:
            return ReactionOutput()
        self._elapsed += dt
        t = self._elapsed / self._reaction.duration
        if t >= 1.0:
            self._reaction = None
            return ReactionOutput()
        return self._reaction.fn(t)


def available_reactions() -> list[str]:
    """Names of every registered reaction, sorted."""
    return sorted(REACTIONS)
