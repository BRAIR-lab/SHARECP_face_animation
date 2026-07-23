# SHARE-CP Face Animation

Expressive, procedurally animated robot eyes for a robot's face screen
(16:9 HD, 1280×720). White eyes on a black background, large and soft — a look
designed for interacting with children (think Baymax).

Nothing is pre-rendered: every frame is **drawn from a small set of
parameters**, so transitions between emotions are **interpolated** rather than
cut, and the robot always looks alive thanks to continuous micro-movements.

![Emotion preview](docs/preview.png)

## Design idea

Inspired by the state of the art in expressive robot eyes — Anki **Cozmo /
Vector**, [FluxGarage/RoboEyes](https://github.com/FluxGarage/RoboEyes) and
[ggldnl/Procedural-Expression-Library](https://github.com/ggldnl/Procedural-Expression-Library):

- **An emotion is parameters, not an image.** Each eye is a rounded rectangle;
  two "eyelids" (masks) that tilt and bow produce every expression.
- **Interpolated transitions.** Changing emotion interpolates *every* numeric
  value — geometry **and** colour — through a smooth easing curve.
- **An always-on alive layer.** Blinking, micro-saccades and a gentle breathing
  motion, scaled by each emotion's `energy`.

## Installation

```bash
pip install -r requirements.txt
```

That pulls in `pygame` (required) and `opencv-python-headless`, which is only
needed for face tracking and is imported lazily -- remove it from the file if
you never use a camera.

## Demo

A single entry point; every feature is behind a flag or a key.

```bash
python demo.py                       # 1280x720 window
python demo.py --fullscreen          # the robot's screen
python demo.py --sample 1            # lighter rendering (Raspberry Pi)
python demo.py --flat --voice        # plain style, human-like sounds
python demo.py --face                # follow a face from the webcam
python demo.py --face --list-cameras # find the camera index, then exit
```

| Key | Action |
|-----|--------|
| `1`–`9` | neutral · happy · sad · angry · tired · interested · excited · surprised · amused |
| `Q W E R T Y U B` | wink · confused · laugh · nod · shake · look_around · pop · blink |
| `SPACE` | random emotion |
| `G` | enhanced style ↔ flat |
| `M` / `V` | mute on-off / sound pack chirp ↔ voice |
| `P` | camera preview on-off |
| `F` / `H` / `ESC` | fullscreen / on-screen label / quit |

## Using it as a library

On the robot, some other component decides the emotional state and calls
`set_emotion`:

```python
from robot_eyes import RobotEyes

eyes = RobotEyes(size=(1280, 720))
eyes.set_emotion("happy")     # smooth transition (0.6 s by default)
eyes.run()                    # blocking 60 fps loop
```

Inside your own loop instead:

```python
while running:
    dt = clock.tick(60) / 1000
    for event in pygame.event.get():
        eyes.handle_event(event)      # window resize + tap gesture
    eyes.update(dt)
    eyes.render()
    pygame.display.flip()
```

See [`examples/api_usage.py`](examples/api_usage.py).

### Main API

| Call | Effect |
|------|--------|
| `set_emotion(name, duration=0.6)` | transition to one of the 9 emotions |
| `play("wink")` | one-shot reaction on top of the emotion |
| `look_at(nx, ny)` / `search()` / `look_forward()` | gaze: follow / scan / idle |
| `flash_emotion(name, hold=2.0)` | temporary emotion, reverts automatically |
| `tap()` | register a screen tap (multi-tap gesture) |
| `toggle_mute()` / `set_volume()` / `set_sound_pack()` | sound |
| `toggle_fullscreen()` / `resize(size)` | window |

Emotions: `neutral`, `happy`, `sad`, `angry`, `tired`, `interested`, `excited`,
`surprised`, `amused` (`eyes.available_emotions`).
Reactions: `wink`, `blink`, `confused`, `laugh`, `nod`, `shake`, `look_around`,
`pop` (`eyes.available_reactions`).

## Visual style

The **ENHANCED** style is on by default and makes the eyes far more appealing
while staying white-on-black:

- **glow / bloom** — they read as *emissive*, like a real screen, instead of
  flat cut-outs;
- **cool gradient** in the fill — depth;
- **glossy catchlights** — what makes eyes look alive and friendly (clipped
  exactly to the eye's shape, so they never spill onto the background);
- the glow **pulses** with the breathing, and the catchlights have a subtle
  parallax against the gaze.

![FLAT vs ENHANCED](docs/style.png)

### Colour per emotion

Every emotion carries a **palette** (glow hue, brightness, fill tint): happy is
warm gold, angry red, sad a dim cool blue, excited bright cyan, tired grey.
These are **interpolated parameters**, so a change of mood also **glides in
colour**.

```python
from robot_eyes import RobotEyes, EyeStyle, FLAT

RobotEyes(style=EyeStyle(color_accent=0.4))   # subtler colour (0 = neutral)
RobotEyes(style=EyeStyle(glow_strength=1.4))  # stronger glow
RobotEyes(style=FLAT)                         # no effects (cheapest)
```

To recolour a single emotion, edit its `palette` in
[`robot_eyes/emotions.py`](robot_eyes/emotions.py).

## Face tracking (webcam)

```bash
python demo.py --face
python demo.py --face --camera 2 --camera-size 640x480 --backend dshow
```

Detection uses OpenCV's built-in Haar cascade (no model to download), on a
**background thread** over a down-scaled frame, so 60 fps rendering never
blocks. A live camera inset with the detected **bounding box** is shown in the
bottom-right corner.

**The emotion never changes on its own** — only the gaze does:

- **face in frame** → the eyes follow it left / right / centre;
- **no face** → the robot **looks around** until it finds someone.

```python
face = tracker.latest()
eyes.look_at(face.nx, face.ny) if face else eyes.search()
```

`look_at` takes normalised `[-1, 1]` coordinates, so any source can drive it —
another tracker, a sensor, the mouse.

**Multiple cameras / Intel RealSense D435i:** use `--list-cameras` to find the
right index. The RealSense **RGB** node shows up as an ordinary UVC colour
camera (3 channels) — pick that one, not the *Depth* node.

## Gestures, window and sound

- **Resizable window**: the eyes rescale themselves. `F` toggles fullscreen,
  which uses `FULLSCREEN | SCALED` so the GPU scales while preserving the
  aspect ratio (any letterbox bars are invisible against the black background).
- **Multi-tap** on the screen makes the face `amused` (bigger eyes) for ~2 s,
  then it returns to the previous emotion. Works with **both mouse and touch**:
  a touch fires two events and the debounce merges them into one.
  Tune it with `eyes.configure_tap(taps=…, emotion=…, hold=…)`.
- **Sound** is synthesised at runtime (no audio files) on every emotion change,
  plus the occasional idle sound while an emotion is held. Two packs: `chirp`
  (robot beeps) and `voice` (human-like formant synthesis — sighs, yawns,
  giggles). It disables itself silently if there is no audio device.

```bash
python tools/export_sounds.py    # export every sound as WAV to listen to them
```

## Adding an emotion

Add one entry to `EMOTIONS` in
[`robot_eyes/emotions.py`](robot_eyes/emotions.py) — there is no drawing code
to touch:

```python
"curious": _emotion(
    width=260.0, height=350.0, upper_lid_inner=0.10,
    offset_y=-6.0, energy=0.7,
    palette=_pal((92, 160, 192), 1.2)),
```

## Layout

```
robot_eyes/
  emotions.py       eye parameters + the emotion presets
  interpolation.py  easing and dataclass interpolation
  aliveness.py      blinking, saccades, breathing, gaze
  reactions.py      one-shot reactions
  style.py          glow, gradient, catchlights, palettes (ENHANCED / FLAT)
  renderer.py       the pygame drawing
  audio.py          per-emotion sounds (chirp and voice packs)
  vision.py         FaceTracker (OpenCV) + camera overlay
  eyes.py           RobotEyes, the public API
  config.py         constants
demo.py             interactive demo (every feature)
examples/           minimal library usage
tools/              emotion preview as PNG, sound export as WAV
```

## Raspberry Pi notes

- `--sample 1` halves the rendering cost; `--flat` drops glow and gradient.
- Pure Python + pygame (OpenCV only for the webcam), no heavy dependencies.
- Start fullscreen with `python demo.py --fullscreen`.
