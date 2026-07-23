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

"""Global configuration and default constants.

All geometry in the emotion presets is expressed in pixels relative to the
reference resolution below (1280x720, 16:9 HD). The renderer scales everything
by ``surface_width / BASE_WIDTH`` so the same presets look identical on a
larger (supersampled) surface or on a smaller embedded screen.
"""

# Reference / design resolution (16:9 HD). Emotion presets are authored for this.
BASE_WIDTH = 1280
BASE_HEIGHT = 720

# Colours (R, G, B).
COLOR_BACKGROUND = (0, 0, 0)        # black background
COLOR_EYE = (255, 255, 255)         # white eyes

# Rendering.
DEFAULT_FPS = 60
# Supersampling factor for smooth (anti-aliased) curved eyelids.
# 2 looks great on a desktop; drop to 1 on a Raspberry Pi if you need the CPU.
DEFAULT_SUPERSAMPLE = 2

# Hard cap on the offscreen (supersampled) buffer. Without this, going
# fullscreen on a 4K display with supersample=2 would try to allocate a
# 7680x4320 surface (~130 MB) and smooth-scale it every frame.
MAX_BUFFER_WIDTH = 4096
MAX_BUFFER_HEIGHT = 2304

# Default duration (seconds) of an emotion transition.
DEFAULT_TRANSITION = 0.6

# How much a full blink collapses the eye height (1.0 == fully shut).
BLINK_STRENGTH = 0.92
