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

"""Procedurally animated, emotionally expressive robot eyes.

    from sharecp_face_animation import RobotEyes

    eyes = RobotEyes()
    eyes.set_emotion("happy")
    eyes.run()

Layers, all composable and all optional except the first two:

* **emotions** -- named parameter presets, reached by interpolation
  (:mod:`sharecp_face_animation.emotions`, :mod:`sharecp_face_animation.interpolation`);
* **alive layer** -- blink, saccades, breathing, always on
  (:mod:`sharecp_face_animation.aliveness`);
* **reactions** -- one-shot animations, ``eyes.play("wink")``
  (:mod:`sharecp_face_animation.reactions`);
* **gaze** -- ``eyes.look_at(nx, ny)`` / ``eyes.search()``, optionally driven by
  a webcam (:mod:`sharecp_face_animation.vision`);
* **style** -- glow, gradient and catchlights (:mod:`sharecp_face_animation.style`);
* **audio** -- per-emotion sounds (:mod:`sharecp_face_animation.audio`).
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
