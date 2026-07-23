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

"""Procedural robot "voice" -- sounds tied to the emotions.

No external audio files: every sound is synthesised at start-up into a small
16-bit PCM buffer and played through ``pygame.mixer``.

Two selectable sound packs:

* ``"chirp"`` -- short synthetic robot beeps/trills (R2-D2 / Cozmo flavour).
* ``"voice"`` -- more *natural, human-like* vocalisations built with simple
  formant synthesis (vowel timbres + breath): little "ah-ha", sighs, yawns,
  giggles, "hm?" and "oh!". Friendlier for interacting with children.

Each emotion has a characteristic sound plus a softer idle version that plays
occasionally while the emotion is held. Everything degrades gracefully: with no
audio device the engine disables itself and the eyes keep working silently.
Only the standard library is used to build the waveforms -- no numpy.
"""

from __future__ import annotations

import math
import random
from array import array

import pygame

# ---------------------------------------------------------------------------
# Pack 1: "chirp" -- (freq_start, freq_end, duration_s, waveform) segments.
# ---------------------------------------------------------------------------
_CHIRPS: dict[str, list[tuple]] = {
    "neutral":    [(440, 470, 0.10, "sine"), (470, 440, 0.08, "sine")],
    "amused":     [(560, 720, 0.09, "sine"), (690, 900, 0.10, "sine"),
                   (900, 840, 0.08, "sine")],
    "happy":      [(520, 680, 0.10, "sine"), (680, 860, 0.11, "sine")],
    "excited":    [(820, 1020, 0.06, "sine"), (1000, 840, 0.05, "sine"),
                   (880, 1080, 0.06, "sine"), (1050, 1220, 0.07, "sine")],
    "sad":        [(430, 300, 0.24, "sine"), (300, 250, 0.18, "sine")],
    "tired":      [(360, 300, 0.30, "sine"), (300, 205, 0.34, "sine")],
    "angry":      [(185, 150, 0.16, "square"), (150, 128, 0.15, "square")],
    "interested": [(510, 600, 0.09, "sine"), (600, 705, 0.10, "sine")],
    "surprised":  [(600, 1150, 0.11, "sine")],
}

# ---------------------------------------------------------------------------
# Pack 2: "voice" -- vowel formant synthesis.
# Segments: (f0_start, f0_end, duration_s, vowel, breath, rough).
# f0 is a friendly, slightly high register; formants shape the vowel timbre.
# ---------------------------------------------------------------------------
_VOWELS = {
    "a": (800, 1150, 2800),
    "o": (500, 900, 2500),
    "u": (350, 800, 2400),
    "e": (500, 1800, 2500),
    "i": (300, 2300, 3000),
    "m": (250, 1100, 2200),   # nasal-ish hum
}


def _v(f0a, f0b, dur, vowel, breath=0.0, rough=0.0):
    """One sung segment: pitch glide, duration, vowel, breathiness, rasp."""
    return (f0a, f0b, dur, vowel, breath, rough)


_VOICE: dict[str, list[tuple]] = {
    "neutral":    [_v(235, 225, 0.20, "m", 0.06)],                       # soft "hm"
    "amused":     [_v(330, 345, 0.09, "e", 0.18), _v(305, 320, 0.09, "e", 0.18),
                   _v(295, 300, 0.09, "e", 0.18)],                       # "he-he-he"
    "happy":      [_v(300, 360, 0.14, "a", 0.05), _v(365, 430, 0.17, "a", 0.05)],  # "a-ha!"
    "excited":    [_v(320, 470, 0.13, "a", 0.05), _v(470, 600, 0.17, "u", 0.05)],  # "wa-hoo"
    "sad":        [_v(300, 225, 0.34, "o", 0.20)],                       # descending sigh
    "tired":      [_v(300, 300, 0.14, "a", 0.30), _v(300, 195, 0.55, "a", 0.40)],  # yawn
    "angry":      [_v(175, 155, 0.16, "a", 0.04, 0.55),
                   _v(150, 140, 0.15, "a", 0.04, 0.55)],                 # low "grr"
    "interested": [_v(255, 235, 0.10, "m", 0.06), _v(240, 335, 0.13, "m", 0.06)],  # "hm?"
    "surprised":  [_v(300, 520, 0.16, "o", 0.05)],                       # "oh!"
}

_FALLBACK = "neutral"
_VOICE_HARMONICS = 20     # cap harmonics for speed
_VOICE_NOISE_SEED = 7     # keeps the breath/roughness noise reproducible


# --- shared helpers ----------------------------------------------------------
def _waveform(kind: str, phase: float) -> float:
    """One sample of the named oscillator at ``phase`` radians."""
    if kind == "square":
        return 1.0 if math.sin(phase) >= 0.0 else -1.0
    if kind == "triangle":
        return 2.0 / math.pi * math.asin(math.sin(phase))
    return math.sin(phase)


def _to_pcm(samples, sample_rate, volume, attack=0.006, release=0.05) -> bytes:
    """Apply a click-free envelope and quantise to signed-16-bit mono PCM."""
    total = len(samples)
    if total == 0:
        return b""
    atk = max(1, int(attack * sample_rate))
    rel = max(1, int(release * sample_rate))
    out = array("h")
    amp = volume * 32767.0
    for i, s in enumerate(samples):
        env = 1.0
        if i < atk:
            env = i / atk
        elif i > total - rel:
            env = max(0.0, (total - i) / rel)
        v = s * env
        v = 1.0 if v > 1.0 else (-1.0 if v < -1.0 else v)
        out.append(int(v * amp))
    return out.tobytes()


def _render_chirp(segments, sample_rate, volume) -> bytes:
    """Render beep segments, gliding the pitch across each one."""
    samples: list[float] = []
    phase = 0.0
    for f0, f1, dur, kind in segments:
        n = max(1, int(dur * sample_rate))
        for i in range(n):
            freq = f0 + (f1 - f0) * (i / n)
            phase += 2.0 * math.pi * freq / sample_rate
            samples.append(_waveform(kind, phase))
    return _to_pcm(samples, sample_rate, volume)


def _formant_gains(f0_ref, formants, harmonics):
    """Harmonic amplitudes: 1/h roll-off boosted near the vowel's formants."""
    gains = []
    norm = 0.0
    for h in range(1, harmonics + 1):
        fh = h * f0_ref
        w = 0.0
        for ff in formants:
            d = (fh - ff) / 90.0
            w += math.exp(-d * d)
        g = (1.0 / h) * (0.3 + w)
        gains.append(g)
        norm += g
    return [g / norm for g in gains] if norm else gains


def _render_voice(segments, sample_rate, volume) -> bytes:
    """Render vowel segments by adding formant-weighted harmonics.

    A glottal-style tone (harmonics falling off as 1/h) is boosted near the
    vowel's formants, which is what gives it a recognisably human timbre;
    optional breath noise and roughness make it a sigh, a yawn or a growl.
    """
    # Fixed seed: the breath/roughness noise is baked into the clip once, and a
    # stable seed keeps the generated sounds reproducible run to run.
    rng = random.Random(_VOICE_NOISE_SEED)
    samples: list[float] = []
    phase = 0.0
    for f0a, f0b, dur, vowel, breath, rough in segments:
        n = max(1, int(dur * sample_rate))
        formants = _VOWELS.get(vowel, _VOWELS["a"])
        f0_ref = max(1.0, (f0a + f0b) / 2.0)
        harmonics = max(1, min(_VOICE_HARMONICS, int((sample_rate * 0.5) / f0_ref)))
        gains = _formant_gains(f0_ref, formants, harmonics)
        for i in range(n):
            t = i / n
            f0 = f0a + (f0b - f0a) * t
            f0 *= 1.0 + 0.012 * math.sin(2.0 * math.pi * 5.0 * (i / sample_rate))
            phase += 2.0 * math.pi * f0 / sample_rate
            s = 0.0
            for h in range(1, harmonics + 1):
                s += gains[h - 1] * math.sin(h * phase)
            if rough > 0.0:   # creaky/growly voice
                s += rough * 0.5 * math.sin(0.5 * phase)
                s += rough * 0.15 * (rng.random() * 2.0 - 1.0)
            if breath > 0.0:  # mix in airy noise
                s = s * (1.0 - breath) + breath * (rng.random() * 2.0 - 1.0)
            samples.append(s * 0.9)
    return _to_pcm(samples, sample_rate, volume)


def _idle_chirp(segments):
    """Build a gentle beep near the emotion's own pitch, for idle moments."""
    f = segments[0][0]
    return [(f, f * 1.03, 0.16, "sine")]


def _idle_voice(segments):
    """Build a soft closed-mouth hum, for idle moments."""
    f = segments[0][0]
    return [_v(f, f, 0.18, "m", 0.12)]


#: Every sound pack: its per-emotion specs, renderer and idle-variant builder.
PACKS = {
    "chirp": {"sounds": _CHIRPS, "render": _render_chirp, "idle": _idle_chirp},
    "voice": {"sounds": _VOICE, "render": _render_voice, "idle": _idle_voice},
}


class AudioEngine:
    """Synthesises and plays per-emotion sounds (change + occasional idle)."""

    def __init__(self, enabled: bool = True, volume: float = 0.5,
                 sample_rate: int = 44100, seed: int | None = None,
                 pack: str = "chirp"):
        self.enabled = False
        self.muted = False
        self.volume = volume
        self.pack = pack if pack in PACKS else "chirp"
        self._sr = sample_rate
        self._rng = random.Random(seed)
        # Built sounds cached per pack: name -> {"chirps": {...}, "idles": {...}}.
        self._built: dict[str, dict] = {}
        self._idle_timer = self._next_idle_delay()

        if enabled:
            self._try_init()

    # -- setup ---------------------------------------------------------------
    def _try_init(self) -> None:
        """Open the mixer and build the pack; disable ourselves if that fails."""
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=self._sr, size=-16, channels=1)
            self._sr = pygame.mixer.get_init()[0]
            self._ensure_pack(self.pack)
            self.enabled = True
        except Exception as exc:                       # pragma: no cover - env
            print(f"[audio] disabled ({exc})")
            self.enabled = False

    def _ensure_pack(self, pack: str) -> dict:
        """Synthesise a pack the first time it is used, then cache it."""
        if pack not in self._built:
            spec = PACKS[pack]
            render = spec["render"]
            idle_of = spec["idle"]
            chirps, idles = {}, {}
            for name, segs in spec["sounds"].items():
                chirps[name] = pygame.mixer.Sound(
                    buffer=render(segs, self._sr, self.volume)
                )
                idles[name] = pygame.mixer.Sound(
                    buffer=render(idle_of(segs), self._sr, self.volume * 0.55)
                )
            self._built[pack] = {"chirps": chirps, "idles": idles}
        return self._built[pack]

    # -- pack selection ------------------------------------------------------
    def set_pack(self, pack: str) -> None:
        """Switch to sound pack ``"chirp"`` or ``"voice"``."""
        if pack not in PACKS or not self.enabled:
            return
        self.pack = pack
        self._ensure_pack(pack)   # build (and cache) on first use

    def toggle_pack(self) -> str:
        """Cycle to the next pack; returns its name."""
        order = list(PACKS)
        nxt = order[(order.index(self.pack) + 1) % len(order)]
        self.set_pack(nxt)
        return self.pack

    def _sounds(self):
        """Return the built sounds of the active pack, empty if it failed."""
        return self._built.get(self.pack, {"chirps": {}, "idles": {}})

    def _next_idle_delay(self) -> float:
        """Seconds to wait before the next idle sound."""
        return self._rng.uniform(5.0, 11.0)

    # -- playback ------------------------------------------------------------
    def on_emotion(self, name: str) -> None:
        """Play the sound for an emotion change, and defer the next idle one."""
        if not self.enabled or self.muted:
            return
        chirps = self._sounds()["chirps"]
        snd = chirps.get(name) or chirps.get(_FALLBACK)
        if snd is not None:
            snd.play()
        self._idle_timer = self._next_idle_delay()

    def update(self, dt: float, name: str, stable: bool) -> None:
        """Occasionally play a soft idle sound while an emotion is held.

        ``stable`` is False mid-transition, where the change sound already
        covers the moment.
        """
        if not self.enabled or self.muted:
            return
        self._idle_timer -= dt
        if self._idle_timer <= 0.0:
            self._idle_timer = self._next_idle_delay()
            if stable:
                idles = self._sounds()["idles"]
                snd = idles.get(name) or idles.get(_FALLBACK)
                if snd is not None:
                    snd.play()

    # -- control -------------------------------------------------------------
    def toggle_muted(self) -> bool:
        """Flip mute; returns the new muted state."""
        self.muted = not self.muted
        return self.muted

    def set_volume(self, volume: float) -> None:
        """Set the master volume (0..1) across every built pack."""
        self.volume = max(0.0, min(1.0, volume))
        for built in self._built.values():
            for snd in built["chirps"].values():
                snd.set_volume(self.volume)
            for snd in built["idles"].values():
                snd.set_volume(self.volume * 0.55)
