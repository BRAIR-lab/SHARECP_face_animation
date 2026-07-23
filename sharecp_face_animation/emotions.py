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

"""The parametric eye model and the built-in emotion presets.

An emotion is *not* an image: it is a handful of numbers. The renderer redraws
the eyes from them every frame, and a transition is just those numbers being
interpolated (see :mod:`sharecp_face_animation.interpolation`).

Geometry of one eye
-------------------
The eye is a rounded rectangle. Expression comes from two "eyelids" --
background-coloured masks painted over the top and the bottom:

* ``upper_lid_inner`` / ``upper_lid_outer`` -- how much of the eye height the
  TOP lid covers at the inner corner (towards the nose) and the outer one. The
  difference tilts the lid: covered towards the inside reads as *angry*,
  towards the outside as *tired* or *sad*.
* ``lower_lid_inner`` / ``lower_lid_outer`` -- the same for the BOTTOM lid.
* ``upper_curve`` / ``lower_curve`` -- bow a lid. A positive ``lower_curve``
  bulges the bottom lid up in the middle, giving the happy crescent ("^_^").

Lid values are fractions of the eye height in ``[0, 1]``. "inner"/"outer" are
semantic (relative to the face centre) and the renderer mirrors them, so one
:class:`EyeParams` describes both eyes.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace

from .style import RGB, EmotionPalette, neutral_palette


@dataclass
class EyeParams:
    """Shape of a single (semantic) eye. Used for both eyes, mirrored."""

    width: float = 240.0
    height: float = 300.0
    radius: float = 90.0
    upper_lid_inner: float = 0.0
    upper_lid_outer: float = 0.0
    lower_lid_inner: float = 0.0
    lower_lid_outer: float = 0.0
    upper_curve: float = 0.0
    lower_curve: float = 0.0


@dataclass
class EmotionParams:
    """A full facial state: eye shape, placement, liveliness and colour."""

    eye: EyeParams = field(default_factory=EyeParams)
    spacing: float = 170.0        # gap between the inner edges of the eyes (px)
    offset_x: float = 0.0         # offset of the pair from centre (px)
    offset_y: float = 0.0         # positive looks down
    energy: float = 0.45          # 0..1, scales the idle motion (see aliveness)
    palette: EmotionPalette = field(default_factory=neutral_palette)


# Large, soft, rounded eyes: friendly and easy for young children to read.
_BASE_EYE = EyeParams(width=250.0, height=310.0, radius=95.0)
_EYE_FIELDS = {f.name for f in fields(EyeParams)}


def _emotion(**kw) -> EmotionParams:
    """Build a preset: eye-shape keywords go to the eye, the rest to the face."""
    eye = {k: kw.pop(k) for k in list(kw) if k in _EYE_FIELDS}
    return EmotionParams(eye=replace(_BASE_EYE, **eye), **kw)


def _pal(glow, gain=1.0, top=(255, 255, 255), bottom=(198, 216, 231),
         hi=(255, 255, 255)) -> EmotionPalette:
    """Palette from plain RGB tuples (glow hue, brightness, fill tint)."""
    return EmotionPalette(glow=RGB(*glow), glow_gain=gain, fill_top=RGB(*top),
                          fill_bottom=RGB(*bottom), highlight=RGB(*hi))


#: Built-in emotions. Add your own here -- no drawing code to touch.
EMOTIONS: dict[str, EmotionParams] = {
    # Calm, wide open, gently attentive. Neutral cool-white.
    "neutral": _emotion(energy=0.40),

    # Playful, with noticeably bigger eyes; used by the multi-tap gesture.
    "amused": _emotion(
        width=278.0, height=342.0, radius=118.0,
        lower_lid_inner=0.17, lower_lid_outer=0.17, lower_curve=0.26,
        spacing=160.0, offset_y=-8.0, energy=0.82,
        palette=_pal((205, 178, 120), 1.30, (255, 255, 252), (242, 228, 194))),

    # Eyes squint upward into smiling crescents. Warm, bright glow.
    "happy": _emotion(
        height=300.0, lower_lid_inner=0.20, lower_lid_outer=0.20, lower_curve=0.30,
        offset_y=-6.0, energy=0.62,
        palette=_pal((196, 168, 118), 1.20, (255, 255, 250), (240, 224, 188))),

    # Upper lids droop outwards, gaze cast downward. Cool and dim.
    "sad": _emotion(
        height=285.0, upper_lid_inner=0.06, upper_lid_outer=0.34,
        lower_lid_inner=0.10, lower_lid_outer=0.02,
        spacing=185.0, offset_y=34.0, energy=0.16,
        palette=_pal((70, 115, 200), 0.75, (240, 245, 255), (178, 200, 238))),

    # Upper lids come down hard towards the inner corners (the classic V).
    "angry": _emotion(
        height=300.0, upper_lid_inner=0.40, upper_lid_outer=0.04,
        spacing=150.0, offset_y=6.0, energy=0.55,
        palette=_pal((212, 84, 62), 1.25, (255, 250, 248), (244, 206, 200))),

    # Heavy lids, half shut, looking slightly down. Dim and greyish.
    "tired": _emotion(
        height=300.0, upper_lid_inner=0.46, upper_lid_outer=0.52,
        lower_lid_inner=0.08, lower_lid_outer=0.08,
        offset_y=14.0, energy=0.10,
        palette=_pal((120, 126, 142), 0.50, (245, 246, 250), (205, 210, 222))),

    # Tall, rounder, alert, leaning in a touch. Bright and cool.
    "interested": _emotion(
        width=255.0, height=345.0, radius=110.0,
        upper_lid_inner=0.06, upper_lid_outer=0.02,
        spacing=165.0, offset_y=-8.0, energy=0.72,
        palette=_pal((92, 160, 192), 1.18, bottom=(200, 220, 238))),

    # Very wide with a hint of a happy curve, buzzing. Vivid cyan pop.
    "excited": _emotion(
        width=258.0, height=355.0, radius=115.0,
        lower_lid_inner=0.10, lower_lid_outer=0.10, lower_curve=0.16,
        spacing=160.0, offset_y=-10.0, energy=0.95,
        palette=_pal((120, 196, 212), 1.45, (255, 255, 255), (210, 232, 242))),

    # Huge, almost circular, fully open. Bright neutral cyan.
    "surprised": _emotion(
        width=270.0, height=360.0, radius=135.0,
        spacing=175.0, offset_y=-4.0, energy=0.60,
        palette=_pal((110, 176, 206), 1.30, bottom=(206, 224, 240))),
}

DEFAULT_EMOTION = "neutral"


def get_emotion(name: str) -> EmotionParams:
    """Return the preset for ``name``, or raise a helpful ``KeyError``."""
    try:
        return EMOTIONS[name]
    except KeyError:
        raise KeyError(f"Unknown emotion {name!r}. "
                       f"Available: {', '.join(sorted(EMOTIONS))}") from None
