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

"""Interactive demo for the robot eyes.

    python demo.py                       # 1280x720 window
    python demo.py --fullscreen          # for the actual robot screen
    python demo.py --sample 1            # lighter rendering (Raspberry Pi)
    python demo.py --flat --voice        # plain style, human-like sounds
    python demo.py --face                # follow a face from the webcam
    python demo.py --face --list-cameras # find the camera index, then exit

Keyboard
    1-9    neutral happy sad angry tired interested excited surprised amused
    Q W E  wink / confused / laugh          R T Y  nod / shake / look-around
    U B    pop / blink                      SPACE  random emotion
    G      enhanced style <-> flat          M      mute / unmute
    V      sound pack: chirp <-> voice      P      camera preview on/off
    H      on-screen label                  F      fullscreen
    ESC    quit

Tapping (or clicking) the screen several times quickly makes the face amused
for ~2 s, then it returns to the previous emotion. The window is resizable and
the eyes rescale automatically.
"""

from __future__ import annotations

import argparse
import random

import pygame

from sharecp_face_animation import ENHANCED, FLAT, EMOTIONS, RobotEyes

EMOTION_KEYS = dict(zip(
    (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5,
     pygame.K_6, pygame.K_7, pygame.K_8, pygame.K_9),
    ("neutral", "happy", "sad", "angry", "tired",
     "interested", "excited", "surprised", "amused"),
))
REACTION_KEYS = {
    pygame.K_q: "wink", pygame.K_w: "confused", pygame.K_e: "laugh",
    pygame.K_r: "nod", pygame.K_t: "shake", pygame.K_y: "look_around",
    pygame.K_u: "pop", pygame.K_b: "blink",
}
HUD_COLOUR = (70, 70, 78)


def parse_args() -> argparse.Namespace:
    """Command-line options (see the module docstring for the key bindings)."""
    p = argparse.ArgumentParser(
        description="Robot eyes demo",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--height", type=int, default=720)
    p.add_argument("--fullscreen", action="store_true", help="start fullscreen")
    p.add_argument("--sample", type=int, default=2, help="supersampling factor")
    p.add_argument("--emotion", default="neutral", help="emotion to start in")
    p.add_argument("--flat", action="store_true", help="no glow/gradient/gloss")
    p.add_argument("--mute", action="store_true", help="start muted")
    p.add_argument("--voice", action="store_true",
                   help="human-like sound pack instead of robot chirps")

    cam = p.add_argument_group("face tracking (needs OpenCV)")
    cam.add_argument("--face", action="store_true", help="follow a face")
    cam.add_argument("--camera", type=int, default=0, help="camera index")
    cam.add_argument("--camera-size", help="capture size, e.g. 640x480")
    cam.add_argument("--backend", help="capture backend: dshow / msmf / v4l2")
    cam.add_argument("--no-mirror", action="store_true", help="no mirror flip")
    cam.add_argument("--no-preview", action="store_true", help="hide camera inset")
    cam.add_argument("--list-cameras", action="store_true",
                     help="probe camera indices and exit")
    return p.parse_args()


def start_tracker(args):
    """Return a running FaceTracker, or None if it could not be started."""
    from sharecp_face_animation.vision import FaceTracker

    size = None
    if args.camera_size:
        w, h = args.camera_size.lower().split("x")
        size = (int(w), int(h))
    tracker = FaceTracker(
        camera_index=args.camera, mirror=not args.no_mirror,
        preview=not args.no_preview, backend=args.backend, capture_size=size,
    )
    try:
        tracker.start()
    except RuntimeError as exc:
        print(f"[face tracking] {exc}")
        return None
    return tracker


def on_key(key, eyes, state) -> None:
    """Apply a key press. ``state`` holds the demo's own toggles."""
    if key in EMOTION_KEYS:
        eyes.set_emotion(EMOTION_KEYS[key])
    elif key in REACTION_KEYS:
        eyes.play(REACTION_KEYS[key])
    elif key == pygame.K_SPACE:
        eyes.set_emotion(random.choice([e for e in EMOTIONS if e != eyes.emotion]))
    elif key == pygame.K_g:
        eyes.style = FLAT if eyes.style is ENHANCED else ENHANCED
    elif key == pygame.K_m:
        eyes.toggle_mute()
    elif key == pygame.K_v:
        eyes.toggle_sound_pack()
    elif key == pygame.K_f:
        eyes.toggle_fullscreen()
    elif key == pygame.K_h:
        state["hud"] = not state["hud"]
    elif key == pygame.K_p:
        state["preview"] = not state["preview"]
    elif key == pygame.K_ESCAPE:
        state["running"] = False


def main() -> None:
    """Build the eyes, optionally the face tracker, and run the render loop."""
    args = parse_args()

    if args.list_cameras:
        from sharecp_face_animation.vision import list_cameras
        print("Camera indices that open (pick the RGB colour node):")
        for cam in list_cameras(backend=args.backend):
            print(" ", cam)
        return

    eyes = RobotEyes(
        size=(args.width, args.height),
        emotion=args.emotion,
        fullscreen=args.fullscreen,
        supersample=args.sample,
        style=FLAT if args.flat else ENHANCED,
        sound_pack="voice" if args.voice else "chirp",
    )
    if args.mute:
        eyes.toggle_mute()

    tracker = start_tracker(args) if args.face else None
    state = {"running": True, "hud": True, "preview": not args.no_preview}
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("consolas", 22)
    print(__doc__)

    try:
        while state["running"]:
            dt = clock.tick(eyes.fps) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    state["running"] = False
                elif event.type == pygame.KEYDOWN:
                    on_key(event.key, eyes, state)
                else:
                    eyes.handle_event(event)   # resize + tap gesture

            # Gaze follows a detected face; otherwise it looks around for one.
            # The emotion is never changed by the tracker, only where we look.
            observation = tracker.latest() if tracker else None
            if tracker:
                (eyes.look_at(observation.nx, observation.ny)
                 if observation else eyes.search())

            eyes.update(dt)
            eyes.render()

            if tracker and state["preview"]:
                from sharecp_face_animation.vision import draw_camera_overlay
                draw_camera_overlay(eyes.screen, *tracker.get_preview(), font=font)
            if state["hud"]:
                status = "" if not tracker else (
                    "  |  following face" if observation else "  |  searching...")
                hud = f"{eyes.emotion}{status}   [1-9] emotion  [QWERTYUB] reaction  H hide"
                eyes.screen.blit(font.render(hud, True, HUD_COLOUR),
                                 (24, eyes.size[1] - 36))
            pygame.display.flip()
    finally:
        if tracker:
            tracker.stop()
        pygame.quit()


if __name__ == "__main__":
    main()
