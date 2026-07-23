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

"""The "alive" layer: idle micro-behaviours applied on top of any emotion.

Even when the robot holds a single emotion, real eyes are never perfectly
still. This module produces small, continuous variations so the face always
looks awake:

* **Blinking** -- occasional quick close/open (sometimes a double blink).
* **Saccades** -- tiny gaze shifts, plus the rare larger "look around".
* **Breathing** -- a slow vertical bob and a faint size pulse.

Everything scales with the current emotion's ``energy`` (0..1): an excited face
darts around and breathes fast, a tired face is calm and slow. All output is
expressed as *offsets* added to the base emotion, so the same behaviour works
for every expression.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .interpolation import approach, clamp


@dataclass
class AliveOffsets:
    """What the alive layer contributes on a given frame."""

    gaze_x: float = 0.0        # px, added to offset_x
    gaze_y: float = 0.0        # px, added to offset_y
    breath_y: float = 0.0      # px, slow vertical bob
    size_scale: float = 1.0    # multiplies eye width/height (breathing pulse)
    blink: float = 0.0         # 0 open .. 1 shut
    pulse: float = 0.0         # raw breathing wave -1..1 (e.g. to pulse a glow)


class _Blinker:
    """Schedules blinks and drives a 0..1 blink value through each blink."""

    def __init__(self, rng: random.Random):
        self._rng = rng
        self.value = 0.0
        self._time_to_next = self._schedule(energy=0.5)
        self._active = False
        self._phase = 0.0          # 0..1 progress through the current blink
        self._duration = 0.18
        self._blinks_left = 0

    def _schedule(self, energy: float) -> float:
        """Seconds until the next spontaneous blink (more energy = more often)."""
        base = self._rng.uniform(2.5, 6.0)
        return base * (1.0 - 0.35 * energy)

    def force(self, double: bool = False) -> None:
        """Blink right now, e.g. because the expression just changed."""
        self._active = True
        self._phase = 0.0
        self._blinks_left = 1 if not double else 2

    def update(self, dt: float, energy: float) -> float:
        """Advance the blink clock; returns 0 (open) .. 1 (shut)."""
        if not self._active:
            self._time_to_next -= dt
            if self._time_to_next <= 0.0:
                self._active = True
                self._phase = 0.0
                # Roughly one blink in six is a double blink.
                self._blinks_left = 2 if self._rng.random() < 0.15 else 1
                self._duration = self._rng.uniform(0.14, 0.22)
        if self._active:
            self._phase += dt / self._duration
            # Half sine: 0 -> 1 (shut) -> 0 (open).
            self.value = clamp(math.sin(min(self._phase, 1.0) * math.pi))
            if self._phase >= 1.0:
                self.value = 0.0
                self._blinks_left -= 1
                if self._blinks_left > 0:
                    self._phase = 0.0
                else:
                    self._active = False
                    self._time_to_next = self._schedule(energy)
        return self.value


class _Gaze:
    """Gaze offset, in one of three modes.

    * ``idle``   -- small random saccades (the default liveliness);
    * ``follow`` -- track an external point (e.g. a detected face) with a little
      residual jitter so it still looks alive;
    * ``search`` -- deliberately look around with wide sweeps and pauses, as if
      scanning the room for someone.

    The emotion itself never changes -- only where the eyes point.
    """

    # Wide, deliberate scan targets (px offset from centre) used in search mode.
    _SEARCH_X = (-115.0, -70.0, 0.0, 70.0, 115.0)

    def __init__(self, rng: random.Random):
        self._rng = rng
        self._mode = "idle"
        self._tx = 0.0
        self._ty = 0.0
        self.x = 0.0
        self.y = 0.0
        self._time_to_next = 0.6
        self._external: tuple[float, float] | None = None
        self._jitter_t = 0.0

    @property
    def mode(self) -> str:
        """``"idle"``, ``"follow"`` or ``"search"``."""
        return self._mode

    def set_target(self, x: float, y: float) -> None:
        """Follow an external point (px from centre), e.g. a detected face."""
        self._external = (x, y)
        self._mode = "follow"

    def clear_target(self) -> None:
        """Return to idle random saccades."""
        self._external = None
        if self._mode != "idle":
            self._mode = "idle"
            self._time_to_next = self._rng.uniform(0.4, 1.0)

    def start_search(self) -> None:
        """Begin (or continue) actively looking around. Idempotent."""
        self._external = None
        if self._mode != "search":
            self._mode = "search"
            self._time_to_next = 0.0        # pick a scan target at once

    def _pick_target(self, energy: float) -> None:
        """Choose where to look next, and how long to dwell there."""
        if self._mode == "search":
            # Wide, deliberate scan with clear pauses on each side.
            self._tx = self._rng.choice(self._SEARCH_X) + self._rng.uniform(-8, 8)
            self._ty = self._rng.uniform(-32.0, 22.0)
            self._time_to_next = self._rng.uniform(0.8, 1.5)
            return
        # idle: occasional larger glance; otherwise a small drift.
        if self._rng.random() < 0.2 + 0.2 * energy:
            amp_x, amp_y = 42.0, 26.0
        else:
            amp_x, amp_y = 16.0, 10.0
        amp_x *= 0.5 + energy
        amp_y *= 0.5 + energy
        self._tx = self._rng.uniform(-amp_x, amp_x)
        self._ty = self._rng.uniform(-amp_y, amp_y)
        # More energy -> shorter fixations.
        self._time_to_next = self._rng.uniform(0.7, 2.6) * (1.2 - 0.6 * energy)

    def update(self, dt: float, energy: float) -> tuple[float, float]:
        """Advance the gaze and return its ``(x, y)`` offset in pixels."""
        if self._mode == "follow" and self._external is not None:
            # Follow the external target with a small, lively jitter on top.
            self._jitter_t += dt
            jx = 2.5 * math.sin(self._jitter_t * 3.1)
            jy = 2.0 * math.sin(self._jitter_t * 2.3 + 1.0)
            tx = self._external[0] + jx
            ty = self._external[1] + jy
            # Snappier than idle: the robot actively locks onto the face.
            self.x = approach(self.x, tx, dt, 12.0)
            self.y = approach(self.y, ty, dt, 12.0)
            return self.x, self.y

        self._time_to_next -= dt
        if self._time_to_next <= 0.0:
            self._pick_target(energy)
        # Search glides deliberately; idle is a touch snappier with energy.
        speed = 4.5 if self._mode == "search" else 6.0 + 8.0 * energy
        self.x = approach(self.x, self._tx, dt, speed)
        self.y = approach(self.y, self._ty, dt, speed)
        return self.x, self.y


class AlivenessEngine:
    """Combines blink, gaze and breathing into per-frame offsets."""

    def __init__(self, seed: int | None = None):
        self._rng = random.Random(seed)
        self._blinker = _Blinker(self._rng)
        self._gaze = _Gaze(self._rng)
        self._breath_t = self._rng.uniform(0.0, 10.0)

    def blink_now(self, double: bool = False) -> None:
        """Trigger a blink immediately (e.g. on an emotion change)."""
        self._blinker.force(double=double)

    def set_gaze_target(self, x: float, y: float) -> None:
        """Make the eyes follow an external point (px offset from centre)."""
        self._gaze.set_target(x, y)

    def clear_gaze_target(self) -> None:
        """Resume idle random saccades."""
        self._gaze.clear_target()

    def start_search(self) -> None:
        """Actively look around (wide scanning) until told otherwise."""
        self._gaze.start_search()

    @property
    def gaze_mode(self) -> str:
        """Report what the gaze is doing: idle, follow or search."""
        return self._gaze.mode

    def update(self, dt: float, energy: float) -> AliveOffsets:
        """Advance every idle behaviour and return this frame's offsets."""
        energy = clamp(energy)
        blink = self._blinker.update(dt, energy)
        gx, gy = self._gaze.update(dt, energy)

        # Breathing: slow bob + faint size pulse; a touch faster with energy.
        rate = 0.20 + 0.35 * energy          # cycles per second
        self._breath_t += dt * rate
        wave = math.sin(self._breath_t * 2.0 * math.pi)
        breath_y = wave * (3.0 + 4.0 * energy)
        size_scale = 1.0 + wave * (0.006 + 0.010 * energy)

        return AliveOffsets(
            gaze_x=gx,
            gaze_y=gy,
            breath_y=breath_y,
            size_scale=size_scale,
            blink=blink,
            pulse=wave,
        )
