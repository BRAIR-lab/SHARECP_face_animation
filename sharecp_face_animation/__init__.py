"""Procedurally animated, emotionally expressive robot eyes.

    from robot_eyes import RobotEyes

    eyes = RobotEyes()
    eyes.set_emotion("happy")
    eyes.run()

Layers, all composable and all optional except the first two:

* **emotions** -- named parameter presets, reached by interpolation
  (:mod:`robot_eyes.emotions`, :mod:`robot_eyes.interpolation`);
* **alive layer** -- blink, saccades, breathing, always on
  (:mod:`robot_eyes.aliveness`);
* **reactions** -- one-shot animations, ``eyes.play("wink")``
  (:mod:`robot_eyes.reactions`);
* **gaze** -- ``eyes.look_at(nx, ny)`` / ``eyes.search()``, optionally driven by
  a webcam (:mod:`robot_eyes.vision`);
* **style** -- glow, gradient and catchlights (:mod:`robot_eyes.style`);
* **audio** -- per-emotion sounds (:mod:`robot_eyes.audio`).
"""

from .audio import AudioEngine
from .emotions import EMOTIONS, EmotionParams, EyeParams, get_emotion
from .eyes import RobotEyes
from .reactions import available_reactions
from .style import ENHANCED, FLAT, RGB, EmotionPalette, EyeStyle
from .vision import (FaceObservation, FaceTracker, draw_camera_overlay,
                     list_cameras, normalize_face)

__all__ = [
    "RobotEyes",
    # emotions
    "EMOTIONS", "EmotionParams", "EyeParams", "get_emotion",
    # reactions
    "available_reactions",
    # look
    "EyeStyle", "EmotionPalette", "RGB", "ENHANCED", "FLAT",
    # camera
    "FaceTracker", "FaceObservation", "list_cameras", "normalize_face",
    "draw_camera_overlay",
    # sound
    "AudioEngine",
]
__version__ = "1.0.0"
