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

"""Regenerate the repository's generated assets.

    python tools/generate.py preview [docs/preview.png]   # emotion grid
    python tools/generate.py sounds  [sounds_preview]     # every sound as WAV

Both run headless (SDL 'dummy' driver), so they work over SSH and in CI.
"""

from __future__ import annotations

import os
import sys
import wave

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from sharecp_face_animation import config  # noqa: E402
from sharecp_face_animation.audio import PACKS  # noqa: E402
from sharecp_face_animation.emotions import EMOTIONS  # noqa: E402
from sharecp_face_animation.eyes import RobotEyes  # noqa: E402

SAMPLE_RATE = 44100
TRANSITION_LABEL = 'neutral->happy @50%'


def preview(out: str = 'docs/preview.png') -> None:
    """Render every emotion, plus a frozen mid-transition, into one grid."""
    pygame.init()
    tile_w, tile_h = config.BASE_WIDTH // 2, config.BASE_HEIGHT // 2
    labels = list(EMOTIONS) + [TRANSITION_LABEL]
    cols, pad = 3, 10
    rows = (len(labels) + cols - 1) // cols

    sheet = pygame.Surface((cols * tile_w + (cols + 1) * pad,
                            rows * tile_h + (rows + 1) * pad))
    sheet.fill((30, 30, 34))
    font = pygame.font.SysFont('consolas', 22)

    for index, label in enumerate(labels):
        eyes = RobotEyes(create_window=False, supersample=2, seed=1, audio=False)
        if label == TRANSITION_LABEL:
            eyes.set_emotion('neutral', duration=0.001)
            eyes.update(1.0)
            eyes.set_emotion('happy', duration=1.0, blink=False)
            eyes.update(0.5)          # freeze halfway through the transition
        else:
            eyes.set_emotion(label, duration=0.001, blink=False)
            eyes.update(1.0)          # settle it, with no idle offsets yet
            eyes.update(0.0)

        tile = pygame.Surface((tile_w, tile_h))
        eyes.render(tile)
        row, col = divmod(index, cols)
        x, y = pad + col * (tile_w + pad), pad + row * (tile_h + pad)
        sheet.blit(tile, (x, y))
        sheet.blit(font.render(label, True, (0, 255, 120)), (x + 12, y + 8))

    pygame.image.save(sheet, out)
    print(f'Wrote {out} ({sheet.get_width()}x{sheet.get_height()})')


def sounds(out_dir: str = 'sounds_preview') -> None:
    """Synthesise every emotion in every pack and write them out as WAV."""
    for pack, spec in PACKS.items():
        pack_dir = os.path.join(out_dir, pack)
        os.makedirs(pack_dir, exist_ok=True)
        for name, segments in spec['sounds'].items():
            pcm = spec['render'](segments, SAMPLE_RATE, 0.7)
            path = os.path.join(pack_dir, f'{name}.wav')
            with wave.open(path, 'wb') as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)        # 16-bit
                handle.setframerate(SAMPLE_RATE)
                handle.writeframes(pcm)
            print(f'  {path}  ({len(pcm) / 2 / SAMPLE_RATE * 1000:.0f} ms)')
    print(f"Done. Open '{out_dir}' to listen.")


COMMANDS = {'preview': preview, 'sounds': sounds}


def main() -> None:
    """Dispatch to the requested generator."""
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(f'usage: {sys.argv[0]} {{{" | ".join(COMMANDS)}}} [output]')
    COMMANDS[sys.argv[1]](*sys.argv[2:3])


if __name__ == '__main__':
    main()
