"""robot_eyes -- procedurally animated, emotionally expressive robot eyes.

Public API::

    from robot_eyes import RobotEyes, EMOTIONS
    from robot_eyes import FaceTracker            # optional (needs OpenCV)
    from robot_eyes import available_reactions

Feature layers (all composable, all off by default so the base behaviour is
unchanged):

* emotions with interpolated transitions       -- ``eyes.set_emotion(...)``
* idle "aliveness" (blink, saccades, breathing) -- always on
* face following                               -- ``eyes.look_at(nx, ny)``
* one-shot reactions                           -- ``eyes.play("wink")``
"""

from .audio import AudioEngine
from .emotions import EMOTIONS, EmotionParams, EyeParams, get_emotion
from .eyes import RobotEyes
from .reactions import available_reactions
from .style import ENHANCED, FLAT, RGB, EmotionPalette, EyeStyle
from .vision import FaceObservation, FaceTracker, list_cameras, normalize_face

__all__ = [
    "RobotEyes",
    "EMOTIONS",
    "EmotionParams",
    "EyeParams",
    "get_emotion",
    "available_reactions",
    "AudioEngine",
    "EyeStyle",
    "EmotionPalette",
    "RGB",
    "ENHANCED",
    "FLAT",
    "FaceTracker",
    "FaceObservation",
    "list_cameras",
    "normalize_face",
]
__version__ = "0.2.0"
