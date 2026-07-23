"""Helper to draw the camera feed + face bounding box as a pygame overlay.

Kept separate from :mod:`robot_eyes.vision` so it only needs pygame (not
OpenCV): the tracker hands over a plain RGB numpy array and a box, and this
module blits it as a picture-in-picture in a corner of the eye display.
"""

from __future__ import annotations

import pygame

_BORDER = (90, 90, 100)
_BOX_FOUND = (0, 230, 120)
_BOX_LABEL = (0, 230, 120)


def frame_to_surface(rgb, size: tuple[int, int]) -> pygame.Surface | None:
    """Convert an ``HxWx3`` uint8 RGB numpy array to a pygame surface."""
    if rgb is None or size == (0, 0):
        return None
    w, h = size
    return pygame.image.frombuffer(rgb.tobytes(), (w, h), "RGB")


def draw_camera_overlay(
    target: pygame.Surface,
    rgb,
    box,
    size: tuple[int, int],
    *,
    width: int = 320,
    margin: int = 24,
    corner: str = "bottomright",
    font: pygame.font.Font | None = None,
) -> None:
    """Blit the camera preview with the face box onto ``target``.

    ``rgb`` / ``box`` / ``size`` come straight from ``FaceTracker.get_preview``.
    ``corner`` is one of ``bottomright``/``bottomleft``/``topright``/``topleft``.
    """
    surf = frame_to_surface(rgb, size)
    if surf is None:
        return

    fw, fh = size
    scale = width / fw
    height = int(fh * scale)
    surf = pygame.transform.smoothscale(surf, (width, height))

    tw, th = target.get_size()
    if corner == "bottomright":
        x, y = tw - width - margin, th - height - margin
    elif corner == "bottomleft":
        x, y = margin, th - height - margin
    elif corner == "topright":
        x, y = tw - width - margin, margin
    else:
        x, y = margin, margin

    target.blit(surf, (x, y))
    pygame.draw.rect(target, _BORDER, (x, y, width, height), width=2)

    if box is not None:
        bx, by, bw, bh = box
        rect = pygame.Rect(
            x + int(bx * scale), y + int(by * scale),
            int(bw * scale), int(bh * scale),
        )
        pygame.draw.rect(target, _BOX_FOUND, rect, width=3)
        if font is not None:
            label = font.render("face", True, _BOX_LABEL)
            target.blit(label, (rect.x, max(y, rect.y - 22)))
