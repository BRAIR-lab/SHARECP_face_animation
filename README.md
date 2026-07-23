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
python -m sharecp_face_animation.demo                       # 1280x720 window
python -m sharecp_face_animation.demo --fullscreen          # the robot's screen
python -m sharecp_face_animation.demo --sample 1            # lighter rendering (Raspberry Pi)
python -m sharecp_face_animation.demo --flat --voice        # plain style, human-like sounds
python -m sharecp_face_animation.demo --face                # follow a face from the webcam
python -m sharecp_face_animation.demo --face --list-cameras # find the camera index, then exit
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
from sharecp_face_animation import RobotEyes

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

The demo in [`sharecp_face_animation/demo.py`](sharecp_face_animation/demo.py)
is a fuller worked example.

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
from sharecp_face_animation import RobotEyes, EyeStyle, FLAT

RobotEyes(style=EyeStyle(color_accent=0.4))   # subtler colour (0 = neutral)
RobotEyes(style=EyeStyle(glow_strength=1.4))  # stronger glow
RobotEyes(style=FLAT)                         # no effects (cheapest)
```

To recolour a single emotion, edit its `palette` in
[`sharecp_face_animation/emotions.py`](sharecp_face_animation/emotions.py).

## Face tracking (webcam)

```bash
python -m sharecp_face_animation.demo --face
python -m sharecp_face_animation.demo --face --camera 2 --camera-size 640x480 --backend dshow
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
python tools/generate.py sounds   # export every sound as WAV to listen to them
```

## ROS 2 (Jazzy)

The repository doubles as an `ament_python` package, so `python -m sharecp_face_animation.demo` keeps
working with no ROS installed while `colcon` can build the same tree.

```bash
cd ~/ros2_ws/src && git clone <this repo>
cd ~/ros2_ws && rosdep install --from-paths src -y --ignore-src
colcon build --packages-select sharecp_face_animation
source install/setup.bash
ros2 launch sharecp_face_animation eyes.launch.py
```

The camera driver is **not** started by the launch file — run it separately and
point the node at its topic, which is the only way that works with a RealSense
(two processes cannot open the same device):

```bash
ros2 launch realsense2_camera rs_launch.py enable_color:=true
ros2 launch sharecp_face_animation eyes.launch.py \
    image_topic:=/camera/camera/color/image_raw
```

Check the real topic name with `ros2 topic list` — it moved between
`realsense2_camera` releases.

### Topics

Everything is relative to the node, `/sharecp_face_animation` by default.

| Direction | Topic | Type | Meaning |
|-----------|-------|------|---------|
| sub | `~/set_emotion` | `std_msgs/String` | emotion name, e.g. `happy` |
| sub | `~/play_reaction` | `std_msgs/String` | reaction name, e.g. `wink` |
| sub | `~/look_at` | `geometry_msgs/Point` | gaze target, x/y in `[-1, 1]` |
| sub | `~/blink` | `std_msgs/Empty` | blink once |
| sub | *image topic* | `sensor_msgs/Image` | frames to detect faces in |
| pub | `~/current_emotion` | `std_msgs/String` | emotion held right now |
| pub | `~/gaze_mode` | `std_msgs/String` | `idle` / `follow` / `search` |
| pub | `~/face_detected` | `std_msgs/Bool` | is someone visible |
| pub | `~/face_position` | `geometry_msgs/Point` | last detection (z = apparent size) |

```bash
ros2 topic pub --once /robot_eyes/set_emotion std_msgs/String "data: happy"
ros2 topic pub --once /robot_eyes/play_reaction std_msgs/String "data: wink"
ros2 topic echo /robot_eyes/current_emotion
```

An unknown emotion or reaction name is logged and ignored — a bad message never
takes the face down.

### Parameters

Live (settable with `ros2 param set`): `emotion`, `style`, `fullscreen`,
`audio`, `volume`, `sound_pack`, `mirror`, `face_timeout`,
`search_when_no_face`, `show_camera_preview`, `state_rate`.

Launch-time only (they size the render buffers or the subscriptions, and are
declared read-only): `width`, `height`, `supersample`, `fps`, `image_topic`,
`enable_face_tracking`, `detection_width`.

```bash
ros2 param set /sharecp_face_animation style flat
ros2 param set /sharecp_face_animation sound_pack voice
```

### How it is wired

pygame owns the display and must run in the main thread, so `main()` spins the
rclpy executor on a background thread and renders in the main one. Subscription
callbacks never touch pygame: they push a command onto a queue that the render
loop drains, which keeps all drawing single-threaded. Incoming frames are
detected on their own worker thread, so a slow detection cannot stall the
executor or drop the frame rate.

Face detection reuses the very same `HaarFaceDetector` as the standalone
webcam path, and `sensor_msgs/Image` is converted with a few lines of numpy
rather than `cv_bridge` — one less dependency, and no numpy ABI surprises.

## Adding an emotion

Add one entry to `EMOTIONS` in
[`sharecp_face_animation/emotions.py`](sharecp_face_animation/emotions.py) — there is no drawing code
to touch:

```python
"curious": _emotion(
    width=260.0, height=350.0, upper_lid_inner=0.10,
    offset_y=-6.0, energy=0.7,
    palette=_pal((92, 160, 192), 1.2)),
```

## Layout

```
sharecp_face_animation/
  emotions.py       eye parameters + the emotion presets
  interpolation.py  easing and dataclass interpolation
  aliveness.py      blinking, saccades, breathing, gaze
  reactions.py      one-shot reactions
  style.py          glow, gradient, catchlights, palettes (ENHANCED / FLAT)
  renderer.py       the pygame drawing
  audio.py          per-emotion sounds (chirp and voice packs)
  vision.py         face detector, webcam tracker, camera overlay
  eyes.py           RobotEyes, the public API
  config.py         constants
  demo.py           interactive demo (every feature)
  ros/              ROS 2 node + sensor_msgs/Image conversion
launch/             ROS 2 launch file
test/               the ament linters (copyright, flake8, pep257)
tools/generate.py   regenerate docs/preview.png and the sound WAVs
package.xml         ament_python manifest; setup.py + setup.cfg do the packaging
```

## Raspberry Pi notes

- `--sample 1` halves the rendering cost; `--flat` drops glow and gradient.
- Pure Python + pygame (OpenCV only for the webcam), no heavy dependencies.
- Start fullscreen with `python -m sharecp_face_animation.demo --fullscreen`.
