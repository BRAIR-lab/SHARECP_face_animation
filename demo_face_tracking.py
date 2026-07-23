"""Demo: eyes follow the person's face from the webcam, in real time.

    py demo_face_tracking.py                 # default camera 0
    py demo_face_tracking.py --camera 1
    py demo_face_tracking.py --fullscreen --sample 1   # robot screen / Pi

Needs OpenCV:  pip install -r requirements-camera.txt

Behaviour (the emotion never changes on its own -- only the gaze does):
* When a face is detected, the eyes move left / right / centre to follow the
  person's position in the camera frame, keeping the current emotion.
* When no face is in frame, the robot actively looks around (wide scanning)
  until it finds someone.

A live camera preview with the detected face's bounding box is shown in the
bottom-right corner (toggle with P, or hide with --no-preview).

Multiple cameras / Intel RealSense D435i:
    py demo_face_tracking.py --list-cameras     # find the RGB node's index
    py demo_face_tracking.py --camera 2 [--backend dshow] [--camera-size 640x480]

You choose the emotion by keyboard (1-8); reactions Q/W/E/R/T/Y/U/B are
optional. P = toggle preview, F = fullscreen, ESC = quit. The window is
resizable; a triple-tap/-click makes the face angry for ~2s.
"""

from __future__ import annotations

import argparse

import pygame

from robot_eyes import ENHANCED, FLAT, RobotEyes
from robot_eyes.preview import draw_camera_overlay
from robot_eyes.vision import FaceTracker, list_cameras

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


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Robot eyes -- face tracking demo")
    p.add_argument("--camera", type=int, default=0, help="camera index")
    p.add_argument("--fullscreen", action="store_true")
    p.add_argument("--sample", type=int, default=2, help="supersampling (1-3)")
    p.add_argument("--no-mirror", action="store_true", help="disable mirror flip")
    p.add_argument(
        "--emotion", default="neutral", help="emotion to hold (default: neutral)"
    )
    p.add_argument(
        "--no-preview",
        action="store_true",
        help="hide the camera + bounding-box overlay",
    )
    p.add_argument("--flat", action="store_true", help="plain style, no glow/gloss")
    p.add_argument("--mute", action="store_true", help="start with sound muted")
    p.add_argument("--voice", action="store_true",
                   help="use the natural 'voice' sound pack (human-like)")
    p.add_argument(
        "--backend", default=None,
        help="capture backend: dshow / msmf / v4l2 (default: auto)",
    )
    p.add_argument(
        "--camera-size", default=None,
        help="requested capture resolution, e.g. 640x480 (useful for RealSense)",
    )
    p.add_argument(
        "--list-cameras", action="store_true",
        help="probe camera indices (find the RealSense RGB node) and exit",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()

    if args.list_cameras:
        print("Probing camera indices "
              "(look for the RealSense RGB colour node)...")
        for cam in list_cameras(backend=args.backend):
            print(" ", cam)
        return

    cap_size = None
    if args.camera_size:
        w, h = args.camera_size.lower().split("x")
        cap_size = (int(w), int(h))

    eyes = RobotEyes(
        size=(1280, 720),
        emotion=args.emotion,
        fullscreen=args.fullscreen,
        supersample=args.sample,
        style=FLAT if args.flat else ENHANCED,
        sound_pack="voice" if args.voice else "chirp",
    )
    if args.mute:
        eyes.toggle_mute()

    show_preview = not args.no_preview
    tracker = FaceTracker(
        camera_index=args.camera, mirror=not args.no_mirror, preview=show_preview,
        backend=args.backend, capture_size=cap_size,
    )
    try:
        tracker.start()
    except RuntimeError as exc:
        print(f"[face tracking] {exc}")
        pygame.quit()
        return

    clock = pygame.time.Clock()
    font = pygame.font.SysFont("consolas", 24)
    small_font = pygame.font.SysFont("consolas", 18)
    running = True
    print(__doc__)

    try:
        while running:
            dt = clock.tick(eyes.fps) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_p:
                        show_preview = not show_preview
                    elif event.key == pygame.K_f:
                        eyes.toggle_fullscreen()
                    elif event.key == pygame.K_m:
                        eyes.toggle_mute()
                    elif event.key == pygame.K_v:
                        eyes.toggle_sound_pack()
                    elif event.key in EMOTION_KEYS:
                        eyes.set_emotion(EMOTION_KEYS[event.key])
                    elif event.key in REACTION_KEYS:
                        eyes.play(REACTION_KEYS[event.key])
                else:
                    eyes.handle_event(event)   # window resize + tap (3 -> angry)

            # The emotion is whatever the user picked; only the gaze reacts.
            obs = tracker.latest()
            if obs is not None:
                eyes.look_at(obs.nx, obs.ny)   # follow the person left/right/centre
            else:
                eyes.search()                  # no one in frame -> look around

            eyes.update(dt)
            eyes.render()

            if show_preview:
                rgb, box, size = tracker.get_preview()
                draw_camera_overlay(
                    eyes._screen, rgb, box, size, font=small_font
                )

            status = "following face" if obs is not None else "searching..."
            txt = font.render(
                f"{status}   emotion: {eyes.emotion}   (1-8 emotions, Q/W/E reactions, P preview, ESC quit)",
                True, (70, 70, 78),
            )
            eyes._screen.blit(txt, (24, eyes.size[1] - 40))
            pygame.display.flip()
    finally:
        tracker.stop()
        pygame.quit()


if __name__ == "__main__":
    main()
