"""Demo: emotions + one-shot reactions (no webcam needed).

    py demo_reactions.py

Reactions play *on top of* whatever emotion is currently held and then vanish,
leaving the emotion untouched.

Keyboard:
    Emotions   1 neutral  2 happy  3 sad  4 angry
               5 tired    6 interested  7 excited  8 surprised
    Reactions  Q wink   W confused   E laugh   R nod
               T shake  Y look_around  U pop     B blink
    SPACE  random emotion   H  toggle label   F  fullscreen   ESC  quit

    The window is resizable; a triple-tap/-click makes the face angry for ~2s.
"""

from __future__ import annotations

import random

import argparse

import pygame

from robot_eyes import ENHANCED, FLAT, RobotEyes
from robot_eyes.emotions import EMOTIONS

EMOTION_KEYS = {
    pygame.K_1: "neutral", pygame.K_2: "happy", pygame.K_3: "sad",
    pygame.K_4: "angry", pygame.K_5: "tired", pygame.K_6: "interested",
    pygame.K_7: "excited", pygame.K_8: "surprised",
}
REACTION_KEYS = {
    pygame.K_q: "wink", pygame.K_w: "confused", pygame.K_e: "laugh",
    pygame.K_r: "nod", pygame.K_t: "shake", pygame.K_y: "look_around",
    pygame.K_u: "pop", pygame.K_b: "blink",
}


def main() -> None:
    ap = argparse.ArgumentParser(description="Robot eyes -- reactions demo")
    ap.add_argument("--flat", action="store_true", help="plain style, no glow/gloss")
    ap.add_argument("--mute", action="store_true", help="start with sound muted")
    ap.add_argument("--voice", action="store_true",
                    help="use the natural 'voice' sound pack (human-like)")
    args = ap.parse_args()
    eyes = RobotEyes(size=(1280, 720), style=FLAT if args.flat else ENHANCED,
                     sound_pack="voice" if args.voice else "chirp")
    if args.mute:
        eyes.toggle_mute()
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("consolas", 24)
    show_hud = True
    running = True
    last = ""
    print(__doc__)

    while running:
        dt = clock.tick(eyes.fps) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key in EMOTION_KEYS:
                    eyes.set_emotion(EMOTION_KEYS[event.key])
                    last = f"emotion: {eyes.emotion}"
                elif event.key in REACTION_KEYS:
                    eyes.play(REACTION_KEYS[event.key])
                    last = f"reaction: {REACTION_KEYS[event.key]}"
                elif event.key == pygame.K_SPACE:
                    choices = [e for e in EMOTIONS if e != eyes.emotion]
                    eyes.set_emotion(random.choice(choices))
                    last = f"emotion: {eyes.emotion}"
                elif event.key == pygame.K_h:
                    show_hud = not show_hud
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
            txt = font.render(
                f"{last}    [1-8] emotion  [Q W E R T Y U B] reaction",
                True, (70, 70, 78),
            )
            eyes._screen.blit(txt, (24, eyes.size[1] - 40))

        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
