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

"""Pygame rendering of the eyes from resolved parameters.

Given a fully-resolved :class:`~sharecp_face_animation.emotions.EmotionParams` (base emotion
already blended with the alive-layer offsets, palette included) plus per-eye
blink and a visual :class:`~sharecp_face_animation.style.EyeStyle`, it draws the two eyes.
Sizes scale from the reference resolution to the target surface, so drawing onto
a larger supersampled surface yields anti-aliased curves for free.

Colours come from the emotion's palette blended against the neutral palette by
``style.color_accent``; the global ``style`` only decides *whether* and *how
strongly* the glow/gradient/gloss are applied.

Paint order per frame: emissive glow (behind) -> eyeball fill -> catchlights ->
eyelid masks (which correctly occlude the catchlights).
"""

from __future__ import annotations

import pygame

from . import config
from .emotions import EmotionParams, EyeParams
from .interpolation import clamp, lerp
from .style import NEUTRAL_PALETTE, DEFAULT_STYLE, EyeStyle, mix_rgb

# Number of samples along a curved eyelid edge (more == smoother curve).
_LID_SAMPLES = 28


def draw_face(
    surface: pygame.Surface,
    params: EmotionParams,
    blink_left: float,
    blink_right: float | None = None,
    *,
    color=config.COLOR_EYE,
    background=config.COLOR_BACKGROUND,
    style: EyeStyle | None = None,
    glow_pulse: float = 0.0,
) -> None:
    """Clear ``surface`` and draw both eyes.

    ``blink_left`` / ``blink_right`` are independent so a single eye can wink.
    ``glow_pulse`` in ``[-1, 1]`` modulates the glow (fed from breathing).
    """
    if blink_right is None:
        blink_right = blink_left
    style = style or DEFAULT_STYLE

    surface.fill(background)

    scale = surface.get_width() / config.BASE_WIDTH
    sw, sh = surface.get_size()

    eye = params.eye
    ew = eye.width * scale
    gap = params.spacing * scale

    pair_cx = sw / 2 + params.offset_x * scale
    pair_cy = sh / 2 + params.offset_y * scale
    left_cx = pair_cx - (gap / 2 + ew / 2)
    right_cx = pair_cx + (gap / 2 + ew / 2)

    gaze_px = params.offset_x * scale   # for catchlight parallax

    # Resolve emotion colours (palette blended toward neutral by color_accent).
    acc = clamp(style.color_accent)
    pal = params.palette
    fill_top = mix_rgb(NEUTRAL_PALETTE.fill_top, pal.fill_top, acc)
    fill_bottom = mix_rgb(NEUTRAL_PALETTE.fill_bottom, pal.fill_bottom, acc)
    hi_color = mix_rgb(NEUTRAL_PALETTE.highlight, pal.highlight, acc)

    if style.glow:
        strength = style.glow_strength * pal.glow_gain * (
            1.0 + style.glow_breathe * glow_pulse
        )
        glow_rgb = mix_rgb(NEUTRAL_PALETTE.glow, pal.glow, acc, gain=max(0.0, strength))
        if glow_rgb != (0, 0, 0):
            _draw_glow(surface, eye, left_cx, right_cx, pair_cy,
                       blink_left, blink_right, scale, style, glow_rgb)

    _draw_eye(surface, left_cx, pair_cy, eye, "left", blink_left, scale,
              color, background, style, gaze_px, fill_top, fill_bottom, hi_color)
    _draw_eye(surface, right_cx, pair_cy, eye, "right", blink_right, scale,
              color, background, style, gaze_px, fill_top, fill_bottom, hi_color)


# --- Emissive glow -----------------------------------------------------------
def _draw_glow(surface, eye, left_cx, right_cx, cy, bl, br, scale, style, glow_rgb):
    """Additively blend a blurred copy of the eye silhouettes for a halo."""
    src = pygame.Surface(surface.get_size())
    src.fill((0, 0, 0))
    # Draw the *visible* silhouette (eyeball minus eyelids) so the halo follows
    # the actual shape -- e.g. the happy arch doesn't glow where it's cut away.
    _draw_silhouette(src, left_cx, cy, eye, "left", bl, scale, glow_rgb, (0, 0, 0))
    _draw_silhouette(src, right_cx, cy, eye, "right", br, scale, glow_rgb, (0, 0, 0))

    ds = max(2, int(style.glow_downscale))
    w, h = surface.get_size()
    small = pygame.transform.smoothscale(src, (max(1, w // ds), max(1, h // ds)))
    blurred = pygame.transform.smoothscale(small, (w, h))
    surface.blit(blurred, (0, 0), special_flags=pygame.BLEND_ADD)


def _lid_covers(eye: EyeParams, side: str):
    """Map semantic inner/outer lid coverage to physical left/right edges."""
    if side == "left":            # inner corner is on the right
        return (eye.upper_lid_outer, eye.upper_lid_inner,
                eye.lower_lid_outer, eye.lower_lid_inner)
    return (eye.upper_lid_inner, eye.upper_lid_outer,
            eye.lower_lid_inner, eye.lower_lid_outer)


def _draw_silhouette(surface, cx, cy, eye, side, blink, scale, fill, cut):
    """Draw the visible eye shape (eyeball ``fill`` minus eyelids in ``cut``)."""
    w = eye.width * scale
    h = eye.height * scale * (1.0 - config.BLINK_STRENGTH * blink)
    if h < 2.0 or w < 2.0:
        return
    radius = min(eye.radius * scale, w / 2.0, h / 2.0)
    x0, y0 = cx - w / 2.0, cy - h / 2.0
    rect = pygame.Rect(round(x0), round(y0), round(w), round(h))
    pygame.draw.rect(surface, fill, rect, border_radius=max(1, int(radius)))
    up_l, up_r, lo_l, lo_r = _lid_covers(eye, side)
    _draw_upper_lid(surface, x0, y0, w, h, up_l, up_r, eye.upper_curve, cut)
    _draw_lower_lid(surface, x0, y0, w, h, lo_l, lo_r, eye.lower_curve, cut)


# --- One eye -----------------------------------------------------------------
def _draw_eye(surface, cx, cy, eye: EyeParams, side, blink, scale, color, bg,
              style, gaze_px, fill_top, fill_bottom, hi_color):
    """Paint one eye centred on ``(cx, cy)``: fill, then eyelids, then gloss.

    ``side`` is ``"left"`` or ``"right"`` and decides how the semantic
    inner/outer eyelid values map onto the physical edges. ``blink`` in
    ``[0, 1]`` squashes the eye towards a slit.
    """
    w = eye.width * scale
    h = eye.height * scale * (1.0 - config.BLINK_STRENGTH * blink)
    if h < 2.0 or w < 2.0:
        return
    radius = min(eye.radius * scale, w / 2.0, h / 2.0)
    x0 = cx - w / 2.0
    y0 = cy - h / 2.0

    up_l, up_r, lo_l, lo_r = _lid_covers(eye, side)

    # Eyeball fill: flat colour or a subtle vertical gradient.
    if style.gradient:
        _fill_gradient(surface, x0, y0, w, h, radius, fill_top, fill_bottom)
    else:
        rect = pygame.Rect(round(x0), round(y0), round(w), round(h))
        pygame.draw.rect(surface, color, rect, border_radius=max(1, int(radius)))

    # Eyelids carve the eyeball shape.
    _draw_upper_lid(surface, x0, y0, w, h, up_l, up_r, eye.upper_curve, bg)
    _draw_lower_lid(surface, x0, y0, w, h, lo_l, lo_r, eye.lower_curve, bg)

    # Catchlights last, but strictly clipped to the *visible* eyeball (rounded
    # rect minus the eyelids) so they never spill onto the background or a lid.
    if style.highlights:
        _draw_highlights(surface, x0, y0, w, h, radius, eye, side,
                         style, gaze_px, scale, hi_color)


def _fill_gradient(surface, x0, y0, w, h, radius, top, bottom):
    """Fill the eyeball with a vertical ``top``->``bottom`` gradient.

    The gradient is generated as a tiny 1-pixel-wide column and scaled up (far
    cheaper than shading row by row), then clipped to the rounded-rect shape.
    """
    iw, ih = max(1, int(round(w))), max(1, int(round(h)))
    # Build a cheap vertical gradient from a tall 1-px column, then scale up.
    steps = min(ih, 64)
    col = pygame.Surface((1, steps))
    for i in range(steps):
        t = i / max(1, steps - 1)
        col.set_at((0, i), (
            int(lerp(top[0], bottom[0], t)),
            int(lerp(top[1], bottom[1], t)),
            int(lerp(top[2], bottom[2], t)),
        ))
    grad_rgb = pygame.transform.smoothscale(col, (iw, ih))

    # Move onto an alpha surface, then clip to the rounded-rect shape via an
    # alpha mask. Avoids convert_alpha() so it also works headless (no display).
    grad = pygame.Surface((iw, ih), pygame.SRCALPHA)
    grad.blit(grad_rgb, (0, 0))
    mask = pygame.Surface((iw, ih), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, iw, ih),
                     border_radius=max(1, int(radius)))
    grad.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    surface.blit(grad, (round(x0), round(y0)))


def _draw_highlights(surface, x0, y0, w, h, radius, eye, side, style,
                     gaze_px, scale, hi_color):
    """Paint the glossy catchlights, clipped to the visible eyeball.

    They are drawn onto their own layer and multiplied by a mask of the eye's
    real shape (rounded rect minus the eyelids). Without that clipping the
    circles would spill onto the black background or over a closed lid --
    especially when the eye is a thin slit mid-blink.
    """
    iw, ih = max(1, int(round(w))), max(1, int(round(h)))

    # Draw the catchlights onto their own layer (coords relative to the eye box).
    px = -clamp(gaze_px / (120.0 * scale), -1.0, 1.0) * style.highlight_parallax * scale
    layer = pygame.Surface((iw, ih), pygame.SRCALPHA)
    drew = False
    for fx, fy, fr in style.highlight_spots:
        r = fr * w
        if r >= 1.0:
            pygame.draw.circle(layer, hi_color,
                               (int(fx * w + px), int(fy * h)), int(r))
            drew = True
    if not drew:
        return

    # Mask = visible eyeball shape (rounded rect minus the eyelids). Multiplying
    # clips the catchlights to exactly where the white of the eye is drawn.
    mask = pygame.Surface((iw, ih), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, iw, ih),
                     border_radius=max(1, int(radius)))
    up_l, up_r, lo_l, lo_r = _lid_covers(eye, side)
    _draw_upper_lid(mask, 0, 0, w, h, up_l, up_r, eye.upper_curve, (0, 0, 0, 0))
    _draw_lower_lid(mask, 0, 0, w, h, lo_l, lo_r, eye.lower_curve, (0, 0, 0, 0))
    layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    surface.blit(layer, (round(x0), round(y0)))


# --- Eyelids -----------------------------------------------------------------
def _curved_edge(x0, w, y_ref, left_cover, right_cover, curve, h, sign):
    """Sample the inner edge of an eyelid, left to right.

    The edge starts at ``y_ref`` and moves into the eye by ``sign`` (+1 for the
    top lid, -1 for the bottom). Coverage ramps linearly from ``left_cover`` to
    ``right_cover`` -- that tilt is what makes an eye look angry or tired --
    while ``curve`` bows the edge, peaking in the middle (the happy crescent).
    """
    pts = []
    for i in range(_LID_SAMPLES + 1):
        t = i / _LID_SAMPLES
        x = x0 + t * w
        cover = lerp(left_cover, right_cover, t) * h
        bulge = curve * h * (4.0 * t * (1.0 - t))   # 0 at ends, peak in middle
        y = y_ref + sign * (cover + bulge)
        pts.append((x, y))
    return pts


def _draw_upper_lid(surface, x0, y0, w, h, left_cover, right_cover, curve, bg):
    """Mask the top of the eye down to the lid edge, in colour ``bg``."""
    if left_cover <= 0.0 and right_cover <= 0.0 and curve <= 0.0:
        return
    edge = _curved_edge(x0, w, y0, left_cover, right_cover, curve, h, sign=+1)
    poly = [(x0, y0), (x0 + w, y0)] + list(reversed(edge))
    pygame.draw.polygon(surface, bg, poly)


def _draw_lower_lid(surface, x0, y0, w, h, left_cover, right_cover, curve, bg):
    """Mask the bottom of the eye up to the lid edge, in colour ``bg``."""
    if left_cover <= 0.0 and right_cover <= 0.0 and curve <= 0.0:
        return
    y_bottom = y0 + h
    edge = _curved_edge(x0, w, y_bottom, left_cover, right_cover, curve, h, sign=-1)
    poly = edge + [(x0 + w, y_bottom), (x0, y_bottom)]
    pygame.draw.polygon(surface, bg, poly)
