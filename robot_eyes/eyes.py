"""``RobotEyes`` -- the public API.

Typical use from the rest of the robot's code::

    from robot_eyes import RobotEyes

    eyes = RobotEyes()            # opens a 1280x720 window
    eyes.set_emotion("happy")
    eyes.run()                    # blocking 60 fps loop

Or drive it yourself inside an existing loop::

    eyes = RobotEyes(headless_surface=my_surface)
    while running:
        dt = clock.tick(60) / 1000
        eyes.update(dt)
        eyes.render(target_surface)

The class keeps two things in sync every frame:

1. the **emotion transition** -- the base parameters interpolate from the
   previous emotion to the requested one over ``transition`` seconds;
2. the **alive layer** -- idle blink/gaze/breathing offsets are added on top.
"""

from __future__ import annotations

from dataclasses import replace

import time

import pygame

from . import config
from .aliveness import AlivenessEngine
from .audio import AudioEngine
from .emotions import DEFAULT_EMOTION, EMOTIONS, EmotionParams, get_emotion
from .interpolation import clamp, ease_in_out_cubic, lerp, lerp_dataclass
from .reactions import ReactionPlayer, available_reactions
from .style import DEFAULT_STYLE, EyeStyle


class _MultiTap:
    """Detects N taps within a time window (e.g. a multi-tap gesture).

    ``min_gap`` debounces near-simultaneous events: on a touch screen a single
    press typically emits *both* a ``FINGERDOWN`` and a synthetic
    ``MOUSEBUTTONDOWN`` at once, and without this they would count as two taps.
    Any tap closer than ``min_gap`` to the previous one is ignored, so the same
    gesture works identically with a real mouse and with touch.
    """

    def __init__(self, taps: int = 3, within: float = 1.2, min_gap: float = 0.08):
        self.taps = taps
        self.within = within
        self.min_gap = min_gap
        self._times: list[float] = []

    def tap(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        if self._times and now - self._times[-1] < self.min_gap:
            return False   # debounce a duplicate (touch also fires a mouse event)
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
        self._audio = AudioEngine(
            enabled=audio, volume=volume, seed=seed, pack=sound_pack
        )

        # Transition state.
        self._from: EmotionParams = get_emotion(emotion)
        self._to: EmotionParams = self._from
        self._t = 1.0
        self._duration = config.DEFAULT_TRANSITION
        self._current_name = emotion

        self._alive = AlivenessEngine(seed=seed)
        self._reactions = ReactionPlayer()
        self._max_gaze_x = 120.0    # px eyes travel at full look-left/right
        self._max_gaze_y = 70.0     # px at full look-up/down

        # Temporary-emotion (flash) state, e.g. triple-tap -> angry -> revert.
        self._flash_active = False
        self._flash_time = 0.0
        self._flash_back = config.DEFAULT_TRANSITION
        self._flash_revert = emotion

        # Multi-tap gesture -> flash an emotion (see tap()).
        self._tap = _MultiTap(taps=3, within=1.5)
        self._tap_emotion = "amused"
        self._tap_hold = 2.0

        self._screen: pygame.Surface | None = None
        self._buffer: pygame.Surface | None = None
        self._scaled: pygame.Surface | None = None   # cached scale target
        self._clock: pygame.time.Clock | None = None
        self._windowed_size = size
        self._fullscreen = False
        self._running = False

        if create_window:
            self._init_window(fullscreen)

    # -- window management ---------------------------------------------------
    def _init_window(self, fullscreen: bool) -> None:
        pygame.init()
        pygame.display.set_caption("Robot Eyes")
        self._windowed_size = self.size
        self._set_display(self.size, pygame.RESIZABLE)
        self._clock = pygame.time.Clock()
        if fullscreen:
            self.set_fullscreen(True)

    def _set_display(self, size: tuple[int, int], flags: int) -> None:
        """(Re)create the display surface and drop every cached surface.

        A ``set_mode`` call invalidates the previous display surface and may
        change the pixel format, so surfaces produced by ``convert()`` before it
        must not be reused -- stale ones lead to native crashes.
        """
        self._screen = pygame.display.set_mode(size, flags)
        # Trust the surface we actually got, not what we asked for.
        self.size = self._screen.get_size()
        self._buffer = None
        self._scaled = None
        self._ensure_buffer()

    @property
    def fullscreen(self) -> bool:
        return self._fullscreen

    def resize(self, size: tuple[int, int]) -> None:
        """Resize the windowed display; the eyes rescale to the new size."""
        if self._fullscreen:
            return                      # size is driven by the display when fullscreen
        size = (max(160, int(size[0])), max(90, int(size[1])))
        self._windowed_size = size
        if self._screen is not None:
            self._set_display(size, pygame.RESIZABLE)
        else:
            self.size = size
            self._buffer = None
            self._ensure_buffer()

    def set_fullscreen(self, on: bool) -> None:
        """Switch fullscreen on/off, filling the display.

        Fullscreen uses ``FULLSCREEN | SCALED``: the logical resolution stays the
        same and SDL scales it to the monitor (on the GPU), preserving the aspect
        ratio. That keeps the offscreen buffer small and avoids re-allocating a
        huge surface for a 4K panel. Any letterbox bars are invisible anyway,
        since the background is black.
        """
        if self._screen is None:
            return

        if not on:
            try:
                self._set_display(self._windowed_size, pygame.RESIZABLE)
            except pygame.error as exc:
                print(f"[display] could not leave fullscreen ({exc})")
                return
            self._fullscreen = False
            return

        try:
            self._set_display(self._windowed_size,
                              pygame.FULLSCREEN | pygame.SCALED)
        except pygame.error:
            # SCALED needs a renderer; if that's unavailable fall back to a
            # native fullscreen mode at the real desktop size.
            try:
                self._set_display(self._desktop_size(), pygame.FULLSCREEN)
            except pygame.error as exc:
                print(f"[display] could not switch fullscreen ({exc})")
                return
        self._fullscreen = True

    @staticmethod
    def _desktop_size() -> tuple[int, int]:
        """Real desktop resolution.

        ``get_desktop_sizes()`` is reliable; ``Info().current_w/h`` reports the
        *window* size once a window exists, which would request a bogus mode.
        """
        try:
            sizes = pygame.display.get_desktop_sizes()
            if sizes:
                return tuple(sizes[0])
        except (AttributeError, pygame.error):
            pass
        info = pygame.display.Info()
        return (info.current_w, info.current_h)

    def toggle_fullscreen(self) -> None:
        self.set_fullscreen(not self._fullscreen)

    def handle_event(self, event) -> None:
        """Convenience: auto-handle window resize (and a tap on click/touch).

        Call from your event loop; it processes ``VIDEORESIZE`` (rescaling the
        eyes) and treats a mouse-button press (``MOUSEBUTTONDOWN``) **or** a
        touch-screen press (``FINGERDOWN``) as a screen tap. On touch devices a
        press fires both events at once; :meth:`tap` debounces them so it still
        counts as a single tap.
        """
        if event.type == pygame.VIDEORESIZE:
            self.resize((event.w, event.h))
        elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.FINGERDOWN):
            self.tap()

    def _ensure_buffer(self) -> None:
        # Clamp the supersampled buffer so a big display can never make us
        # allocate (and rescale, every frame) an enormous surface.
        ss = self.supersample
        while ss > 1 and (self.size[0] * ss > config.MAX_BUFFER_WIDTH
                          or self.size[1] * ss > config.MAX_BUFFER_HEIGHT):
            ss -= 1
        w = max(1, self.size[0] * ss)
        h = max(1, self.size[1] * ss)
        if self._buffer is None or self._buffer.get_size() != (w, h):
            buf = pygame.Surface((w, h))
            # convert() speeds up blits but needs an initialised display; skip
            # it gracefully in headless mode (e.g. offline preview rendering).
            if pygame.display.get_init() and pygame.display.get_surface() is not None:
                buf = buf.convert()
            self._buffer = buf
            self._scaled = None          # cached scale target must match the buffer

    # -- public API ----------------------------------------------------------
    @property
    def emotion(self) -> str:
        """Name of the emotion currently being transitioned to / held."""
        return self._current_name

    @property
    def available_emotions(self) -> list[str]:
        return sorted(EMOTIONS)

    def set_emotion(
        self,
        name: str,
        duration: float = config.DEFAULT_TRANSITION,
        *,
        blink: bool = True,
    ) -> None:
        """Transition to emotion ``name`` over ``duration`` seconds.

        Interpolation starts from whatever is *currently on screen* (even mid
        transition), so rapid emotion changes stay smooth. A blink is triggered
        by default -- eyes naturally blink when they change expression.
        """
        target = get_emotion(name)
        self._from = self._current_base()
        self._to = target
        self._t = 0.0
        self._duration = max(1e-3, duration)
        self._current_name = name
        if blink:
            self._alive.blink_now()
        self._audio.on_emotion(name)   # a chirp on every emotion change

    # -- gaze / face following ----------------------------------------------
    def look_at(self, nx: float, ny: float) -> None:
        """Make the eyes look towards a normalised point.

        ``nx``/``ny`` are in ``[-1, 1]``: ``(0, 0)`` is straight ahead,
        ``nx = 1`` is fully to the (screen) right, ``ny = 1`` fully down. Values
        outside the range are clamped. Feed this from a face tracker.
        """
        nx = max(-1.0, min(1.0, nx))
        ny = max(-1.0, min(1.0, ny))
        self._alive.set_gaze_target(nx * self._max_gaze_x, ny * self._max_gaze_y)

    def look_forward(self) -> None:
        """Stop following/searching and resume subtle idle gaze."""
        self._alive.clear_gaze_target()

    def search(self) -> None:
        """Actively look around (wide scanning) until a target is found.

        Keeps the current emotion; only the gaze changes. Call it every frame
        while no face is detected -- it's idempotent, so the scan isn't reset.
        Calling :meth:`look_at` switches back to following.
        """
        self._alive.start_search()

    @property
    def gaze_mode(self) -> str:
        """Current gaze mode: ``"idle"``, ``"follow"`` or ``"search"``."""
        return self._alive.gaze_mode

    # -- one-shot reactions --------------------------------------------------
    @property
    def available_reactions(self) -> list[str]:
        return available_reactions()

    def play(self, reaction: str) -> None:
        """Play a one-shot reaction (e.g. ``"wink"``) over the current emotion."""
        self._reactions.play(reaction)

    def blink(self, double: bool = False) -> None:
        """Trigger a blink immediately."""
        self._alive.blink_now(double=double)

    # -- audio ---------------------------------------------------------------
    def toggle_mute(self) -> bool:
        """Mute/unmute the emotion sounds. Returns the new muted state."""
        return self._audio.toggle_muted()

    def set_volume(self, volume: float) -> None:
        self._audio.set_volume(volume)

    @property
    def muted(self) -> bool:
        return self._audio.muted

    @property
    def sound_pack(self) -> str:
        """Current sound pack: ``"chirp"`` (robot beeps) or ``"voice"`` (human)."""
        return self._audio.pack

    def set_sound_pack(self, pack: str) -> None:
        """Switch the sound pack (``"chirp"`` / ``"voice"``)."""
        self._audio.set_pack(pack)

    def toggle_sound_pack(self) -> str:
        """Cycle to the next sound pack; returns the new pack name."""
        return self._audio.toggle_pack()

    # -- temporary emotion / tap gesture -------------------------------------
    def flash_emotion(self, name: str, hold: float = 2.0,
                      transition: float = 0.3) -> None:
        """Switch to ``name`` for ``hold`` seconds, then revert automatically.

        The emotion returned to is the one active when the flash *started*, so
        repeated triggers during a flash extend it without losing the original.
        """
        if not self._flash_active:
            self._flash_revert = self._current_name
        self._flash_active = True
        self._flash_time = hold
        self._flash_back = transition
        self.set_emotion(name, duration=transition)

    def configure_tap(self, taps: int = 3, within: float = 1.5,
                      emotion: str = "amused", hold: float = 2.0) -> None:
        """Tune the multi-tap gesture handled by :meth:`tap`."""
        self._tap = _MultiTap(taps=taps, within=within)
        self._tap_emotion = emotion
        self._tap_hold = hold

    def tap(self) -> bool:
        """Register a screen tap. On the Nth quick tap, flash the tap emotion.

        Returns ``True`` when the gesture fired. Call it on each mouse/finger
        press (or let :meth:`handle_event` do it).
        """
        if self._tap.tap():
            self.flash_emotion(self._tap_emotion, hold=self._tap_hold)
            return True
        return False

    def _current_base(self) -> EmotionParams:
        """Base (emotion-only) params at the current transition progress."""
        if self._t >= 1.0:
            return self._to
        eased = ease_in_out_cubic(self._t)
        return lerp_dataclass(self._from, self._to, eased)

    def _current_energy(self) -> float:
        eased = ease_in_out_cubic(clamp(self._t))
        return lerp(self._from.energy, self._to.energy, eased)

    def update(self, dt: float) -> None:
        """Advance transition, idle animation and any active reaction."""
        # Temporary-emotion timer (e.g. triple-tap anger) reverts when elapsed.
        if self._flash_active:
            self._flash_time -= dt
            if self._flash_time <= 0.0:
                self._flash_active = False
                self.set_emotion(self._flash_revert, duration=self._flash_back)

        if self._t < 1.0:
            self._t = min(1.0, self._t + dt / self._duration)
        self._offsets = self._alive.update(dt, self._current_energy())
        self._reaction_out = self._reactions.update(dt)
        # Occasional idle chirp only while the emotion is settled/stable.
        self._audio.update(dt, self._current_name, stable=self._t >= 1.0)

    def _resolved(self) -> tuple[EmotionParams, float, float]:
        """Blend base emotion + alive layer + reaction into the frame state.

        Returns the resolved params and the per-eye blink (left, right).
        """
        base = self._current_base()
        off = getattr(self, "_offsets", None)
        rx = getattr(self, "_reaction_out", None)
        if off is None:
            return base, 0.0, 0.0

        size = off.size_scale * (rx.size_scale if rx else 1.0)
        gaze_x = off.gaze_x + (rx.gaze_x if rx else 0.0)
        gaze_y = off.gaze_y + off.breath_y + (rx.gaze_y if rx else 0.0)

        # Idle blink affects both eyes; a reaction may override one/both.
        blink_l = off.blink
        blink_r = off.blink
        if rx is not None:
            if rx.blink_left is not None:
                blink_l = max(blink_l, rx.blink_left)
            if rx.blink_right is not None:
                blink_r = max(blink_r, rx.blink_right)

        eye = replace(
            base.eye,
            width=base.eye.width * size,
            height=base.eye.height * size,
        )
        resolved = replace(
            base,
            eye=eye,
            offset_x=base.offset_x + gaze_x,
            offset_y=base.offset_y + gaze_y,
        )
        return resolved, blink_l, blink_r

    def render(self, target: pygame.Surface | None = None) -> None:
        """Draw the eyes onto ``target`` (defaults to the display surface)."""
        from .renderer import draw_face

        target = target or self._screen
        if target is None:
            raise RuntimeError("No surface to render to; create a window or pass one.")

        self._ensure_buffer()
        resolved, blink_l, blink_r = self._resolved()
        off = getattr(self, "_offsets", None)
        draw_face(
            self._buffer,
            resolved,
            blink_l,
            blink_r,
            color=self.color,
            background=self.background,
            style=self.style,
            glow_pulse=off.pulse if off is not None else 0.0,
        )
        tsize = target.get_size()
        if self._buffer.get_size() != tsize:
            # NEVER smoothscale straight into the display surface: that form
            # requires the destination to match the source's size *and* pixel
            # format, and a fullscreen display surface often differs -- which
            # corrupts the heap natively instead of raising. Scale into a cached
            # surface built from the buffer's own format, then blit normally.
            if self._scaled is None or self._scaled.get_size() != tsize:
                self._scaled = pygame.Surface(tsize, 0, self._buffer)
            pygame.transform.smoothscale(self._buffer, tsize, self._scaled)
            target.blit(self._scaled, (0, 0))
        else:
            target.blit(self._buffer, (0, 0))

    # -- turnkey loop --------------------------------------------------------
    def run(self, on_event=None) -> None:
        """Blocking render loop at ``fps``. Esc / window-close quits.

        ``on_event(event, eyes)`` is called for every pygame event, letting a
        demo add keyboard controls without reimplementing the loop.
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
                    self.handle_event(event)   # window resize + tap gesture
                if on_event is not None:
                    on_event(event, self)
            self.update(dt)
            self.render()
            pygame.display.flip()
        pygame.quit()

    def stop(self) -> None:
        self._running = False
