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

"""Turn a ``sensor_msgs/Image`` into a BGR numpy array.

Deliberately does **not** use ``cv_bridge``. The conversion is a dozen lines of
numpy, and dropping the dependency avoids the numpy/cv_bridge ABI mismatches
that are a common source of breakage when the system OpenCV and the pip one
disagree. It also keeps this module importable (and testable) without ROS.

Only the encodings a colour camera actually publishes are supported; anything
else raises :class:`ValueError` rather than silently producing garbage.
"""

from __future__ import annotations

import numpy as np

#: Supported encodings and how many bytes per pixel each one uses.
CHANNELS = {"mono8": 1, "bgr8": 3, "rgb8": 3, "bgra8": 4, "rgba8": 4}


def image_msg_to_bgr(msg) -> np.ndarray:
    """Convert ``msg`` to an ``HxWx3`` uint8 BGR array (what OpenCV expects).

    Handles the row padding that ``step`` may carry, and the channel order of
    each supported encoding. The result is contiguous, so OpenCV can use it
    directly.
    """
    encoding = msg.encoding.lower()
    if encoding not in CHANNELS:
        raise ValueError(
            f"Unsupported image encoding {msg.encoding!r}; "
            f"expected one of {', '.join(sorted(CHANNELS))}")
    channels = CHANNELS[encoding]

    buffer = np.frombuffer(msg.data, dtype=np.uint8)
    needed = msg.step * msg.height
    if buffer.size < needed:
        raise ValueError(f"Image data is {buffer.size} bytes, expected {needed}")

    # Reshape by row stride first, then drop any per-row padding.
    rows = buffer[:needed].reshape(msg.height, msg.step)
    pixels = rows[:, :msg.width * channels].reshape(msg.height, msg.width, channels)

    if encoding == "bgr8":
        bgr = pixels
    elif encoding == "rgb8":
        bgr = pixels[:, :, ::-1]
    elif encoding == "bgra8":
        bgr = pixels[:, :, :3]
    elif encoding == "rgba8":
        bgr = pixels[:, :, 2::-1]          # R,G,B,A -> B,G,R
    else:                                   # mono8: replicate grey to 3 channels
        bgr = np.repeat(pixels, 3, axis=2)
    return np.ascontiguousarray(bgr)
