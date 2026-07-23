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

"""Visual style of the eyes -- appeal on top of the black background.

Two layers of control:

* :class:`EyeStyle` -- *global* rendering: whether glow/gradient/catchlights are
  on, the overall glow intensity and blur, and ``color_accent`` (how strongly
  each emotion's colour shows, 0 = fully neutral cool-white, 1 = full accent).
* :class:`EmotionPalette` -- *per-emotion* colours (glow hue + brightness gain,
  a subtle fill tint, highlight colour). Because a palette is attached to every
  emotion and made of numeric fields, it is interpolated together with the
  emotion, so mood changes also glide in colour (e.g. neutral -> angry warms up).

Presets: :data:`ENHANCED` (appealing default) and :data:`FLAT` (plain white, no
effects -- cheapest, good for a low-power Raspberry Pi).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from .interpolation import clamp, lerp


@dataclass
class RGB:
    """A colour whose channels are **floats**, so it can be interpolated.

    Emotion palettes are blended along with the rest of the emotion, which needs
    fractional channel values; :meth:`tup` converts to the 0..255 integers that
    pygame expects.
    """

    r: float
    g: float
    b: float

    def tup(self) -> tuple[int, int, int]:
        """Clamp to a plain ``(r, g, b)`` integer tuple for pygame."""
        return (
            int(clamp(self.r, 0, 255)),
            int(clamp(self.g, 0, 255)),
            int(clamp(self.b, 0, 255)),
        )


def mix_rgb(a: RGB, b: RGB, t: float, gain: float = 1.0) -> tuple[int, int, int]:
    """Blend ``a``->``b`` by ``t`` and scale by ``gain``, clamped to 0..255."""
    return (
        int(clamp(lerp(a.r, b.r, t) * gain, 0, 255)),
        int(clamp(lerp(a.g, b.g, t) * gain, 0, 255)),
        int(clamp(lerp(a.b, b.b, t) * gain, 0, 255)),
    )


@dataclass
class EmotionPalette:
    """Colours for one emotion (interpolated together with the emotion)."""

    glow: RGB = field(default_factory=lambda: RGB(90, 140, 175))
    glow_gain: float = 1.0                                   # per-emotion brightness
    fill_top: RGB = field(default_factory=lambda: RGB(255, 255, 255))
    fill_bottom: RGB = field(default_factory=lambda: RGB(198, 216, 231))
    highlight: RGB = field(default_factory=lambda: RGB(255, 255, 255))


# The neutral cool-white look; also the baseline that ``color_accent`` blends
# every emotion's palette against.
NEUTRAL_PALETTE = EmotionPalette()


def neutral_palette() -> EmotionPalette:
    """Return a fresh copy of the neutral palette, safe as a default."""
    return replace(NEUTRAL_PALETTE)


@dataclass
class EyeStyle:
    """*Global* look: which effects are on, how strong, and how much colour.

    It deliberately holds no per-emotion colours -- those live in the emotion's
    :class:`EmotionPalette`. This one answers "whether and how much",
    the palette answers "which colour".
    """

    # --- Emissive glow (bloom halo) ---
    glow: bool = True
    glow_strength: float = 1.0        # global intensity (0..~2)
    glow_downscale: int = 12          # blur radius (higher = softer)
    glow_breathe: float = 0.25        # glow pulse amount with breathing

    # --- Gradient fill + catchlights ---
    gradient: bool = True
    highlights: bool = True
    highlight_spots: tuple[tuple[float, float, float], ...] = (
        (0.30, 0.26, 0.15),   # big catchlight, upper-left
        (0.60, 0.44, 0.07),   # small secondary sparkle
    )
    highlight_parallax: float = 10.0  # px catchlights slide against the gaze

    # --- Colour ---
    # 0 = ignore per-emotion colour (everything neutral cool-white),
    # 1 = full per-emotion accent. Lower it for a more uniform/neutral look.
    color_accent: float = 0.85


# Appealing default.
ENHANCED = EyeStyle()

# Original plain look / lowest cost (glow, gradient and gloss all off).
FLAT = EyeStyle(glow=False, gradient=False, highlights=False)

DEFAULT_STYLE = ENHANCED
