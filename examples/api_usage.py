"""Minimal example of driving the eyes from your own code.

This is the pattern you'd use on the real robot: some other part of the system
decides the emotional state and calls ``set_emotion``; a background timer here
just cycles through them so you can see it work.
"""

from __future__ import annotations

import pygame

from robot_eyes import RobotEyes

SEQUENCE = ["neutral", "interested", "happy", "excited", "surprised", "tired", "sad"]


def main() -> None:
    """Cycle through a few emotions on a timer, the way a robot would."""
    eyes = RobotEyes(size=(1280, 720))

    clock = pygame.time.Clock()
    idx = 0
    switch_every = 3.0          # seconds
    elapsed = 0.0
    running = True

    while running:
        dt = clock.tick(eyes.fps) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False

        elapsed += dt
        if elapsed >= switch_every:
            elapsed = 0.0
            idx = (idx + 1) % len(SEQUENCE)
            eyes.set_emotion(SEQUENCE[idx])   # <-- the public API

        eyes.update(dt)
        eyes.render()
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
