"""Export every emotion sound (both packs) to WAV files, so you can listen.

    py tools/export_sounds.py [out_dir]

Writes  <out_dir>/<pack>/<emotion>.wav  (default out_dir: sounds_preview/).
Works fully headless -- it synthesises straight from robot_eyes.audio, no audio
device or pygame display needed.
"""

from __future__ import annotations

import os
import sys
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from robot_eyes.audio import _PACKS   # noqa: E402

SAMPLE_RATE = 44100


def write_wav(path: str, pcm: bytes) -> None:
    """Write raw 16-bit mono PCM out as a .wav file."""
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)          # 16-bit
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm)


def main() -> None:
    """Synthesise every emotion in every pack and write them to disk."""
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "sounds_preview"
    for pack, spec in _PACKS.items():
        render = spec["render"]
        pack_dir = os.path.join(out_dir, pack)
        os.makedirs(pack_dir, exist_ok=True)
        for name, segs in spec["sounds"].items():
            pcm = render(segs, SAMPLE_RATE, 0.7)
            path = os.path.join(pack_dir, f"{name}.wav")
            write_wav(path, pcm)
            print(f"  {path}  ({len(pcm) / 2 / SAMPLE_RATE * 1000:.0f} ms)")
    print(f"Done. Open the '{out_dir}' folder to listen.")


if __name__ == "__main__":
    main()
