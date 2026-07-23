"""Headless preview: render every emotion (and a mid-transition) to a PNG grid.

    py tools/render_sheet.py [output.png]

Runs without a display (SDL 'dummy' driver), so it works over SSH / CI.
"""

from __future__ import annotations

import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from robot_eyes import config  # noqa: E402
from robot_eyes.emotions import EMOTIONS  # noqa: E402
from robot_eyes.eyes import RobotEyes  # noqa: E402


def render_tile(eyes: RobotEyes, w: int, h: int) -> pygame.Surface:
    """Render one eye state onto a fresh surface of the given size."""
    surf = pygame.Surface((w, h))
    eyes.render(surf)
    return surf


def main() -> None:
    """Render every emotion (plus a mid-transition) into one labelled grid."""
    out = sys.argv[1] if len(sys.argv) > 1 else "preview.png"
    pygame.init()

    tile_w, tile_h = config.BASE_WIDTH // 2, config.BASE_HEIGHT // 2
    names = list(EMOTIONS)

    # Extra tile: a frozen mid-transition neutral -> happy to show interpolation.
    labels = names + ["neutral->happy @50%"]
    cols = 3
    rows = (len(labels) + cols - 1) // cols

    pad = 10
    sheet = pygame.Surface(
        (cols * tile_w + (cols + 1) * pad, rows * tile_h + (rows + 1) * pad)
    )
    sheet.fill((30, 30, 34))
    font = pygame.font.SysFont("consolas", 22)

    for idx, label in enumerate(labels):
        eyes = RobotEyes(create_window=False, supersample=2, seed=1)
        if label.startswith("neutral->"):
            eyes.set_emotion("neutral", duration=0.001)
            eyes.update(1.0)
            eyes.set_emotion("happy", duration=1.0, blink=False)
            eyes.update(0.5)          # freeze halfway through the transition
        else:
            eyes.set_emotion(label, duration=0.001, blink=False)
            eyes.update(1.0)          # settle the transition; no idle offsets yet
            eyes.update(0.0)

        tile = render_tile(eyes, tile_w, tile_h)
        r, c = divmod(idx, cols)
        x = pad + c * (tile_w + pad)
        y = pad + r * (tile_h + pad)
        sheet.blit(tile, (x, y))
        text = font.render(label, True, (0, 255, 120))
        sheet.blit(text, (x + 12, y + 8))

    pygame.image.save(sheet, out)
    print(f"Wrote {out} ({sheet.get_width()}x{sheet.get_height()})")


if __name__ == "__main__":
    main()
