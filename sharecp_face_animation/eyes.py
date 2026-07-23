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

"""``RobotEyes`` -- the public façade tying every layer together.

    from sharecp_face_animation import RobotEyes

    eyes = RobotEyes()             # opens a 1280x720 window
    eyes.set_emotion("happy")
    eyes.run()                     # blocking 60 fps loop

Or drive it from an existing loop::

    while running:
        dt = clock.tick(60) / 1000
        eyes.update(dt)            # transition + alive layer + reactions
        eyes.render()              # draw to the display
        pygame.display.flip()

Each frame combines three things, in this order:

1. **emotion transition** -- every numeric parameter interpolates from the
   previous emotion to the requested one (see :mod:`sharecp_face_animation.interpolation`);
2. **alive layer** -- idle blink / gaze / breathing offsets on top of it;
3. **reaction** -- an optional one-shot animation (a wink, a giggle...).
"""

from __future__ import annotations

import time
from dataclasses import replace

import pygame

from . import config
from .aliveness import AlivenessEngine
from .audio import AudioEngine
from .emotions import DEFAULT_EMOTION, EMOTIONS, EmotionParams, get_emotion
from .interpolation import clamp, ease_in_out_cubic, lerp, lerp_dataclass
from .reactions import ReactionPlayer, available_reactions
from .style import DEFAULT_STYLE, EyeStyle


class _MultiTap:
    """Detects N taps within a time window.

    ``min_gap`` debounces near-simultaneous events: a touch screen emits *both*
    a ``FINGERDOWN`` and a synthetic ``MOUSEBUTTONDOWN`` for one press, which
    would otherwise count as two taps. So the gesture behaves the same whether
    it comes from a mouse or from a finger.
    """

    def __init__(self, taps: int = 3, within: float = 1.2, min_gap: float = 0.08):
        self.taps, self.within, self.min_gap = taps, within, min_gap
        self._times: list[float] = []

    def tap(self, now: float | None = None) -> bool:
        """Record a tap; ``True`` when this one completes the gesture."""
        now = time.monotonic() if now is None else now
        if self._times and now - self._times[-1] < self.min_gap:
            return False                       # duplicate of the same press
        self._times = [t for t in self._times if now - t <= self.within]
        self._times.append(now)
        if len(self._times) >= self.taps:
            self._times.clear()
            return True
        return False


class RobotEyes:
    """Animated robot eyes with emotional states and smooth transitions."""

    def __init__(
        self,
        size: tuple[int, int] = (config.BASE_WIDTH, config.BASE_HEIGHT),
        *,
        emotion: str = DEFAULT_EMOTION,
        fullscreen: bool = False,
        supersample: int = config.DEFAULT_SUPERSAMPLE,
        fps: int = config.DEFAULT_FPS,
        color=config.COLOR_EYE,
        background=config.COLOR_BACKGROUND,
        style: EyeStyle | None = None,
        audio: bool = True,
        volume: float = 0.5,
        sound_pack: str = "chirp",
        seed: int | None = None,
        create_window: bool = True,
    ):
        self.size = size
        self.fps = fps
        self.color = color
        self.background = background
        self.style = style or DEFAULT_STYLE
        self.supersample = max(1, int(supersample))

        self._audio = AudioEngine(enabled=audio, volume=volume, seed=seed,
                                  pack=sound_pack)
        self._alive = AlivenessEngine(seed=seed)
        self._reactions = ReactionPlayer()

        # Emotion transition: interpolate _from -> _to as _t goes 0 -> 1.
        self._from: EmotionParams = get_emotion(emotion)
        self._to: EmotionParams = self._from
        self._t = 1.0
        self._duration = config.DEFAULT_TRANSITION
        self._current_name = emotion

        self._max_gaze_x = 120.0     # px travelled at a full look left/right
        self._max_gaze_y = 70.0      # px at a full look up/down

        # Temporary emotion ("flash"), e.g. multi-tap -> amused -> revert.
        self._flash_active = False
        self._flash_time = 0.0
        self._flash_back = config.DEFAULT_TRANSITION
        self._flash_revert = emotion
        self._tap = _MultiTap(taps=3, within=1.5)
        self._tap_emotion = "amused"
        self._tap_hold = 2.0

        self._screen: pygame.Surface | None = None
        self._buffer: pygame.Surface | None = None   # supersampled draw target
        self._scaled: pygame.Surface | None = None   # cached scale-down target
        self._clock: pygame.time.Clock | None = None
        self._windowed_size = size
        self._fullscreen = False
        self._running = False

        if create_window:
            self._init_window(fullscreen)

    # ------------------------------------------------------------------ window
    def _init_window(self, fullscreen: bool) -> None:
        """Boot pygame and open the window."""
        pygame.init()
        pygame.display.set_caption("Robot Eyes")
        self._windowed_size = self.size
        self._set_display(self.size, pygame.RESIZABLE)
        self._clock = pygame.time.Clock()
        if fullscreen:
            self.set_fullscreen(True)

    def _set_display(self, size: tuple[int, int], flags: int) -> None:
        """(Re)create the display surface and drop every cached surface.

        ``set_mode`` invalidates the old display surface and may change the
        pixel format, so anything produced by ``convert()`` before it must be
        rebuilt -- reusing a stale surface crashes natively.
        """
        self._screen = pygame.display.set_mode(size, flags)
        self.size = self._screen.get_size()   # trust what we got, not what we asked
        self._buffer = self._scaled = None
        self._ensure_buffer()

    def _ensure_buffer(self) -> None:
        """Allocate the offscreen buffer, capped so huge displays stay safe."""
        ss = self.supersample
        while ss > 1 and (self.size[0] * ss > config.MAX_BUFFER_WIDTH
                          or self.size[1] * ss > config.MAX_BUFFER_HEIGHT):
            ss -= 1
        w, h = max(1, self.size[0] * ss), max(1, self.size[1] * ss)
        if self._buffer is None or self._buffer.get_size() != (w, h):
            buf = pygame.Surface((w, h))
            # convert() speeds blits up but needs a display; skip it headless.
            if pygame.display.get_init() and pygame.display.get_surface() is not None:
                buf = buf.convert()
            self._buffer = buf
            self._scaled = None

    @property
    def screen(self) -> pygame.Surface | None:
        """Return the display surface, to draw overlays on top of the eyes."""
        return self._screen

    @property
    def fullscreen(self) -> bool:
        """Whether the display is currently fullscreen."""
        return self._fullscreen

    def resize(self, size: tuple[int, int]) -> None:
        """Resize the window; the eyes rescale to the new size."""
        if self._fullscreen:
            return                     # while fullscreen the display drives the size
        size = (max(160, int(size[0])), max(90, int(size[1])))
        self._windowed_size = size
        if self._screen is not None:
            self._set_display(size, pygame.RESIZABLE)
        else:
            self.size, self._buffer = size, None
            self._ensure_buffer()

    def set_fullscreen(self, on: bool) -> None:
        """Switch fullscreen on/off, filling the display.

        Uses ``FULLSCREEN | SCALED``: the logical resolution stays put and SDL
        scales it on the GPU, preserving the aspect ratio. That keeps the buffer
        small (no 4K-sized allocation) and any letterbox bars are invisible on
        the black background. Falls back to a native mode if SCALED is refused.
        """
        if self._screen is None:
            return
        if not on:
            try:
                self._set_display(self._windowed_size, pygame.RESIZABLE)
            except pygame.error as exc:
                return print(f"[display] could not leave fullscreen ({exc})")
            self._fullscreen = False
            return
        try:
            self._set_display(self._windowed_size,
                              pygame.FULLSCREEN | pygame.SCALED)
        except pygame.error:
            try:
                self._set_display(self._desktop_size(), pygame.FULLSCREEN)
            except pygame.error as exc:
                return print(f"[display] could not switch fullscreen ({exc})")
        self._fullscreen = True

    def toggle_fullscreen(self) -> None:
        """Enter fullscreen if windowed, and vice versa."""
        self.set_fullscreen(not self._fullscreen)

    @staticmethod
    def _desktop_size() -> tuple[int, int]:
        """Return the real desktop resolution, for the fullscreen fallback."""
        # Info().current_w reports the *window* once one exists, which would
        # request a bogus video mode; get_desktop_sizes() is the reliable one.
        try:
            sizes = pygame.display.get_desktop_sizes()
            if sizes:
                return tuple(sizes[0])
        except (AttributeError, pygame.error):
            pass
        info = pygame.display.Info()
        return (info.current_w, info.current_h)

    def handle_event(self, event) -> None:
        """Handle window resize and screen taps (mouse *or* touch) for you."""
        if event.type == pygame.VIDEORESIZE:
            self.resize((event.w, event.h))
        elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
            self.tap()

    # ----------------------------------------------------------------- emotion
    @property
    def emotion(self) -> str:
        """Emotion currently held, or being transitioned to."""
        return self._current_name

    @property
    def available_emotions(self) -> list[str]:
        """Names of every emotion that :meth:`set_emotion` accepts."""
        return sorted(EMOTIONS)

    def set_emotion(self, name: str, duration: float = config.DEFAULT_TRANSITION,
                    *, blink: bool = True) -> None:
        """Transition to emotion ``name`` over ``duration`` seconds.

        Interpolation starts from what is *currently on screen*, even mid
        transition, so rapid changes stay smooth. Blinks by default, the way
        real eyes do when the expression changes.
        """
        self._from = self._current_base()
        self._to = get_emotion(name)
        self._t = 0.0
        self._duration = max(1e-3, duration)
        self._current_name = name
        if blink:
            self._alive.blink_now()
        self._audio.on_emotion(name)

    def _current_base(self) -> EmotionParams:
        """Emotion-only parameters at the current transition progress."""
        if self._t >= 1.0:
            return self._to
        return lerp_dataclass(self._from, self._to, ease_in_out_cubic(self._t))

    def _current_energy(self) -> float:
        """Liveliness right now, interpolated across the transition."""
        return lerp(self._from.energy, self._to.energy,
                    ease_in_out_cubic(clamp(self._t)))

    # -------------------------------------------------------------------- gaze
    def look_at(self, nx: float, ny: float) -> None:
        """Look towards a normalised point.

        ``(0, 0)`` is straight ahead and ``(1, 1)`` the bottom right; values are
        clamped to ``[-1, 1]``. Feed this from a face tracker.
        """
        nx, ny = clamp(nx, -1.0, 1.0), clamp(ny, -1.0, 1.0)
        self._alive.set_gaze_target(nx * self._max_gaze_x, ny * self._max_gaze_y)

    def look_forward(self) -> None:
        """Stop following/searching; resume the subtle idle gaze."""
        self._alive.clear_gaze_target()

    def search(self) -> None:
        """Actively look around until something is found.

        Keeps the current emotion -- only the gaze changes. Safe to call every
        frame (idempotent); :meth:`look_at` switches back to following.
        """
        self._alive.start_search()

    @property
    def gaze_mode(self) -> str:
        """``"idle"``, ``"follow"`` or ``"search"``."""
        return self._alive.gaze_mode

    # --------------------------------------------------------------- reactions
    @property
    def available_reactions(self) -> list[str]:
        """Names of every reaction that :meth:`play` accepts."""
        return available_reactions()

    def play(self, reaction: str) -> None:
        """Play a one-shot reaction (``"wink"``...) over the current emotion."""
        self._reactions.play(reaction)

    def blink(self, double: bool = False) -> None:
        """Blink once now, or twice with ``double=True``."""
        self._alive.blink_now(double=double)

    # ------------------------------------------------------------------- audio
    @property
    def muted(self) -> bool:
        """Whether the emotion sounds are silenced."""
        return self._audio.muted

    @property
    def sound_pack(self) -> str:
        """``"chirp"`` (robot beeps) or ``"voice"`` (human-like)."""
        return self._audio.pack

    def toggle_mute(self) -> bool:
        """Mute or unmute; returns the new muted state."""
        return self._audio.toggle_muted()

    def set_volume(self, volume: float) -> None:
        """Set the sound volume, 0..1."""
        self._audio.set_volume(volume)

    def set_sound_pack(self, pack: str) -> None:
        """Select ``"chirp"`` (robot beeps) or ``"voice"`` (human-like)."""
        self._audio.set_pack(pack)

    def toggle_sound_pack(self) -> str:
        """Switch to the other sound pack; returns its name."""
        return self._audio.toggle_pack()

    # ------------------------------------------------- temporary emotion / tap
    def flash_emotion(self, name: str, hold: float = 2.0,
                      transition: float = 0.3) -> None:
        """Show ``name`` for ``hold`` seconds, then revert automatically.

        Reverts to whatever was active when the flash *started*, so repeated
        triggers extend it instead of losing the original emotion.
        """
        if not self._flash_active:
            self._flash_revert = self._current_name
        self._flash_active = True
        self._flash_time = hold
        self._flash_back = transition
        self.set_emotion(name, duration=transition)

    def configure_tap(self, taps: int = 3, within: float = 1.5,
                      emotion: str = "amused", hold: float = 2.0) -> None:
        """Tune the multi-tap gesture driven by :meth:`tap`."""
        self._tap = _MultiTap(taps=taps, within=within)
        self._tap_emotion = emotion
        self._tap_hold = hold

    def tap(self) -> bool:
        """Register a screen tap; flashes the tap emotion on the Nth quick one.

        Returns ``True`` when the gesture fired. Call on every mouse/finger
        press, or just let :meth:`handle_event` do it.
        """
        if self._tap.tap():
            self.flash_emotion(self._tap_emotion, hold=self._tap_hold)
            return True
        return False

    # ------------------------------------------------------------ frame update
    def update(self, dt: float) -> None:
        """Advance the transition, the alive layer and any active reaction."""
        if self._flash_active:
            self._flash_time -= dt
            if self._flash_time <= 0.0:
                self._flash_active = False
                self.set_emotion(self._flash_revert, duration=self._flash_back)

        if self._t < 1.0:
            self._t = min(1.0, self._t + dt / self._duration)
        self._offsets = self._alive.update(dt, self._current_energy())
        self._reaction_out = self._reactions.update(dt)
        # Idle sounds only once the emotion has settled.
        self._audio.update(dt, self._current_name, stable=self._t >= 1.0)

    def _resolved(self) -> tuple[EmotionParams, float, float]:
        """Blend emotion + alive layer + reaction into this frame's state.

        Returns the parameters plus the per-eye blink (left, right).
        """
        base = self._current_base()
        off = getattr(self, "_offsets", None)
        rx = getattr(self, "_reaction_out", None)
        if off is None:
            return base, 0.0, 0.0

        size = off.size_scale * (rx.size_scale if rx else 1.0)
        gaze_x = off.gaze_x + (rx.gaze_x if rx else 0.0)
        gaze_y = off.gaze_y + off.breath_y + (rx.gaze_y if rx else 0.0)

        # The idle blink closes both eyes; a reaction may override either.
        blink_l = blink_r = off.blink
        if rx is not None:
            if rx.blink_left is not None:
                blink_l = max(blink_l, rx.blink_left)
            if rx.blink_right is not None:
                blink_r = max(blink_r, rx.blink_right)

        eye = replace(base.eye, width=base.eye.width * size,
                      height=base.eye.height * size)
        return (replace(base, eye=eye, offset_x=base.offset_x + gaze_x,
                        offset_y=base.offset_y + gaze_y), blink_l, blink_r)

    def render(self, target: pygame.Surface | None = None) -> None:
        """Draw the eyes onto ``target`` (the display surface by default)."""
        from .renderer import draw_face

        target = target or self._screen
        if target is None:
            raise RuntimeError("No surface to render to; create a window or pass one.")

        self._ensure_buffer()
        resolved, blink_l, blink_r = self._resolved()
        off = getattr(self, "_offsets", None)
        draw_face(self._buffer, resolved, blink_l, blink_r, color=self.color,
                  background=self.background, style=self.style,
                  glow_pulse=off.pulse if off is not None else 0.0)

        tsize = target.get_size()
        if self._buffer.get_size() == tsize:
            target.blit(self._buffer, (0, 0))
            return
        # Never smoothscale straight into the display surface: that form needs
        # the destination to match the source's size *and* pixel format, and a
        # fullscreen surface often does not -- it corrupts the heap natively
        # rather than raising. Scale into a surface built from the buffer's own
        # format (cached, so no per-frame allocation), then blit normally.
        if self._scaled is None or self._scaled.get_size() != tsize:
            self._scaled = pygame.Surface(tsize, 0, self._buffer)
        pygame.transform.smoothscale(self._buffer, tsize, self._scaled)
        target.blit(self._scaled, (0, 0))

    # -------------------------------------------------------------- turnkey loop
    def run(self, on_event=None) -> None:
        """Blocking render loop at ``fps``. Esc or closing the window quits.

        ``on_event(event, eyes)`` is called for every pygame event, so a demo
        can add controls without reimplementing the loop.
        """
        if self._screen is None:
            self._init_window(fullscreen=False)
        self._running = True
        assert self._clock is not None
        while self._running:
            dt = self._clock.tick(self.fps) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self._running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self._running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_f:
                    self.toggle_fullscreen()
                else:
                    self.handle_event(event)
                if on_event is not None:
                    on_event(event, self)
            self.update(dt)
            self.render()
            pygame.display.flip()
        pygame.quit()

    def stop(self) -> None:
        """Ask :meth:`run` to exit after the current frame."""
        self._running = False
