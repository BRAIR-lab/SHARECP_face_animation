"""Parametric description of the eyes and the built-in emotion presets.

An emotion is *not* an image: it is a small set of geometric parameters. The
renderer draws the eyes from these numbers every frame, and transitions between
emotions are produced by interpolating the numbers (see ``interpolation.py``).

Geometry model for a single eye
-------------------------------
The eye is a white rounded rectangle. Expression comes from two "eyelids"
(background-coloured masks) painted over the top and the bottom:

* ``upper_lid_inner`` / ``upper_lid_outer`` -- how much of the eye height the
  TOP lid covers, measured at the inner corner (towards the nose) and the outer
  corner. A difference between the two tilts the lid, which is what makes an eye
  read as angry (covered towards the inside) or tired/sad (covered towards the
  outside).
* ``lower_lid_inner`` / ``lower_lid_outer`` -- same idea for the BOTTOM lid.
* ``upper_curve`` / ``lower_curve`` -- bow the lid edge. A positive
  ``lower_curve`` bulges the bottom lid upward in the middle, turning the eye
  into a happy upward crescent ("^_^").

All lid values are fractions of the eye height in ``[0, 1]``. "inner" / "outer"
are semantic (relative to the face centre); the renderer mirrors them for the
left and the right eye, so a single :class:`EyeParams` describes both eyes.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from . import config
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
    """A full facial state: eye shape plus placement and liveliness."""

    eye: EyeParams = field(default_factory=EyeParams)
    # Horizontal gap between the inner edges of the two eyes (px).
    spacing: float = 170.0
    # Offset of the eye pair from screen centre (px). Positive y looks down.
    offset_x: float = 0.0
    offset_y: float = 0.0
    # 0..1 liveliness: scales idle motion amplitude/frequency (excited high,
    # tired low). See ``aliveness.py``.
    energy: float = 0.45
    # Per-emotion colours (glow hue/brightness + subtle fill tint). Interpolated
    # with the emotion, so mood changes glide in colour too. See ``style.py``.
    palette: EmotionPalette = field(default_factory=neutral_palette)


# --- Base building block -----------------------------------------------------
# Large, soft, rounded eyes -> friendly and easy for young children to read.
_BASE_EYE = EyeParams(width=250.0, height=310.0, radius=95.0)


def _emotion(eye_overrides=None, **face) -> EmotionParams:
    """Small helper to author presets concisely from the base eye."""
    eye = replace(_BASE_EYE, **(eye_overrides or {}))
    return EmotionParams(eye=eye, **face)


def _pal(glow, gain=1.0, top=(255, 255, 255), bottom=(198, 216, 231),
         hi=(255, 255, 255)) -> EmotionPalette:
    """Concise palette builder from RGB tuples."""
    return EmotionPalette(
        glow=RGB(*glow), glow_gain=gain,
        fill_top=RGB(*top), fill_bottom=RGB(*bottom), highlight=RGB(*hi),
    )


# --- Built-in emotion presets ------------------------------------------------
EMOTIONS: dict[str, EmotionParams] = {
    # Calm, wide-open, gently attentive default. Neutral cool-white.
    "neutral": _emotion(energy=0.40),

    # Amused ("divertita"): playful, happy, with noticeably bigger, bright eyes.
    # Used by the multi-tap gesture (temporarily enlarged eyes). Warm & lively.
    "amused": _emotion(
        {
            "width": 278.0,
            "height": 342.0,
            "radius": 118.0,
            "lower_lid_inner": 0.17,
            "lower_lid_outer": 0.17,
            "lower_curve": 0.26,
        },
        spacing=160.0,
        offset_y=-8.0,
        energy=0.82,
        palette=_pal((205, 178, 120), gain=1.30,
                     top=(255, 255, 252), bottom=(242, 228, 194)),
    ),

    # Happy: eyes squint upward into smiling crescents. Warm, bright glow.
    "happy": _emotion(
        {
            "height": 300.0,
            "lower_lid_inner": 0.20,
            "lower_lid_outer": 0.20,
            "lower_curve": 0.30,
        },
        offset_y=-6.0,
        energy=0.62,
        palette=_pal((196, 168, 118), gain=1.20,
                     top=(255, 255, 250), bottom=(240, 224, 188)),
    ),

    # Sad: upper lids droop towards the outside, gaze cast downward. Cool, dim.
    "sad": _emotion(
        {
            "height": 285.0,
            "upper_lid_inner": 0.06,
            "upper_lid_outer": 0.34,
            "lower_lid_inner": 0.10,
            "lower_lid_outer": 0.02,
        },
        spacing=185.0,
        offset_y=34.0,
        energy=0.16,
        palette=_pal((70, 115, 200), gain=0.75,
                     top=(240, 245, 255), bottom=(178, 200, 238)),
    ),

    # Angry: upper lids come down hard towards the inner corners (V shape). Warm red.
    "angry": _emotion(
        {
            "height": 300.0,
            "upper_lid_inner": 0.40,
            "upper_lid_outer": 0.04,
        },
        spacing=150.0,
        offset_y=6.0,
        energy=0.55,
        palette=_pal((212, 84, 62), gain=1.25,
                     top=(255, 250, 248), bottom=(244, 206, 200)),
    ),

    # Tired: heavy lids, both eyes half shut, looking slightly down. Dim, greyish.
    "tired": _emotion(
        {
            "height": 300.0,
            "upper_lid_inner": 0.46,
            "upper_lid_outer": 0.52,
            "lower_lid_inner": 0.08,
            "lower_lid_outer": 0.08,
        },
        offset_y=14.0,
        energy=0.10,
        palette=_pal((120, 126, 142), gain=0.50,
                     top=(245, 246, 250), bottom=(205, 210, 222)),
    ),

    # Interested / curious: tall, rounder, alert, leaning in a touch. Bright cool.
    "interested": _emotion(
        {
            "width": 255.0,
            "height": 345.0,
            "radius": 110.0,
            "upper_lid_inner": 0.06,
            "upper_lid_outer": 0.02,
        },
        spacing=165.0,
        offset_y=-8.0,
        energy=0.72,
        palette=_pal((92, 160, 192), gain=1.18, bottom=(200, 220, 238)),
    ),

    # Excited: very wide, a hint of a happy lower curve, buzzing with energy.
    # Vivid, bright cyan pop.
    "excited": _emotion(
        {
            "width": 258.0,
            "height": 355.0,
            "radius": 115.0,
            "lower_lid_inner": 0.10,
            "lower_lid_outer": 0.10,
            "lower_curve": 0.16,
        },
        spacing=160.0,
        offset_y=-10.0,
        energy=0.95,
        palette=_pal((120, 196, 212), gain=1.45,
                     top=(255, 255, 255), bottom=(210, 232, 242)),
    ),

    # Surprised: huge, almost circular, fully open. Bright neutral cyan.
    "surprised": _emotion(
        {
            "width": 270.0,
            "height": 360.0,
            "radius": 135.0,
        },
        spacing=175.0,
        offset_y=-4.0,
        energy=0.60,
        palette=_pal((110, 176, 206), gain=1.30, bottom=(206, 224, 240)),
    ),
}

# The emotion the eyes boot into.
DEFAULT_EMOTION = "neutral"


def get_emotion(name: str) -> EmotionParams:
    """Return the preset for ``name`` (raises KeyError with a helpful message)."""
    try:
        return EMOTIONS[name]
    except KeyError:
        raise KeyError(
            f"Unknown emotion {name!r}. Available: {', '.join(sorted(EMOTIONS))}"
        ) from None
