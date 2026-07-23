"""Interactive demo for showing the robot eyes to colleagues.

Run it::

    py demo.py                 # 1280x720 window
    py demo.py --fullscreen    # for the actual robot screen
    py demo.py --sample 1      # lighter rendering (Raspberry Pi)

Keyboard:
    1 neutral   2 happy   3 sad        4 angry
    5 tired     6 interested   7 excited   8 surprised
    SPACE  cycle to a random emotion
    B      blink now
    G      toggle enhanced style (glow/gloss) vs flat
    M      mute / unmute the emotion sounds
    V      switch sound pack: chirp (robot) <-> voice (human-like)
    H      toggle the on-screen label
    F      toggle fullscreen (auto-fits the display)
    ESC / close window   quit

    Quadruple-tap / -click the screen  ->  the face turns amused (bigger eyes)
    for ~2s, then returns to the previous emotion. The window is resizable
    (the eyes rescale automatically). A short chirp plays on each emotion
    change, with the occasional idle sound while an emotion is held.
"""

from __future__ import annotations

import argparse
import random

import pygame

from robot_eyes import ENHANCED, FLAT, RobotEyes
from robot_eyes.emotions import EMOTIONS

KEY_TO_EMOTION = {
    pygame.K_1: "neutral",
    pygame.K_2: "happy",
    pygame.K_3: "sad",
    pygame.K_4: "angry",
    pygame.K_5: "tired",
    pygame.K_6: "interested",
    pygame.K_7: "excited",
    pygame.K_8: "surprised",
}


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Robot eyes demo")
    p.add_argument("--fullscreen", action="store_true", help="start fullscreen")
    p.add_argument("--sample", type=int, default=2, help="supersampling factor (1-3)")
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--height", type=int, default=720)
    p.add_argument("--flat", action="store_true", help="plain style, no glow/gloss")
    p.add_argument("--mute", action="store_true", help="start with sound muted")
    p.add_argument("--voice", action="store_true",
                   help="use the natural 'voice' sound pack (human-like)")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    eyes = RobotEyes(
        size=(args.width, args.height),
        fullscreen=args.fullscreen,
        supersample=args.sample,
        style=FLAT if args.flat else ENHANCED,
        sound_pack="voice" if args.voice else "chirp",
    )
    if args.mute:
        eyes.toggle_mute()

    clock = pygame.time.Clock()
    font = pygame.font.SysFont("consolas", 26)
    show_hud = True
    running = True

    print(__doc__)

    while running:
        dt = clock.tick(eyes.fps) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key in KEY_TO_EMOTION:
                    eyes.set_emotion(KEY_TO_EMOTION[event.key])
                elif event.key == pygame.K_SPACE:
                    choices = [e for e in EMOTIONS if e != eyes.emotion]
                    eyes.set_emotion(random.choice(choices))
                elif event.key == pygame.K_b:
                    eyes.blink()
                elif event.key == pygame.K_h:
                    show_hud = not show_hud
                elif event.key == pygame.K_g:
                    eyes.style = FLAT if eyes.style is ENHANCED else ENHANCED
                elif event.key == pygame.K_m:
                    eyes.toggle_mute()
                elif event.key == pygame.K_v:
                    eyes.toggle_sound_pack()
                elif event.key == pygame.K_f:
                    eyes.toggle_fullscreen()
            else:
                eyes.handle_event(event)   # window resize + tap (3 taps -> angry)

        eyes.update(dt)
        eyes.render()

        if show_hud:
            label = font.render(
                f"{eyes.emotion}   [1-8] emotion  SPACE random  B blink  F fullscreen",
                True,
                (70, 70, 78),
            )
            eyes._screen.blit(label, (24, eyes.size[1] - 42))

        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
