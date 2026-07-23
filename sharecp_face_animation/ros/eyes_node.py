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

"""ROS 2 node that renders the robot's face and drives it from topics.

Threading
---------
pygame owns the display and must run in the **main thread**, while rclpy needs
to spin. So:

* ``main()`` builds the node, spins an executor on a background thread, and
  runs the render loop in the main thread;
* subscription callbacks never touch pygame -- they push a small command onto a
  queue that the render loop drains, which keeps all drawing single-threaded;
* image frames are detected on their own worker thread, so a slow detection
  never stalls either the executor or the frame rate.

Interface (topics are relative to the node, ``/sharecp_face_animation`` by default)
----------------------------------------------------------------------
Subscribes

* ``~/set_emotion``   ``std_msgs/String``      -- e.g. ``"happy"``
* ``~/play_reaction`` ``std_msgs/String``      -- e.g. ``"wink"``
* ``~/look_at``       ``geometry_msgs/Point``  -- x, y normalised to [-1, 1]
* ``~/blink``         ``std_msgs/Empty``
* the image topic     ``sensor_msgs/Image``    -- when face tracking is on

Publishes

* ``~/current_emotion`` ``std_msgs/String``
* ``~/gaze_mode``       ``std_msgs/String``   -- idle / follow / search
* ``~/face_detected``   ``std_msgs/Bool``
* ``~/face_position``   ``geometry_msgs/Point`` -- last detection, normalised

Try it::

    ros2 run sharecp_face_animation eyes_node
    ros2 topic pub --once /robot_eyes/set_emotion std_msgs/String "data: happy"
"""

from __future__ import annotations

import threading
import time
from queue import Empty as QueueEmpty
from queue import SimpleQueue

import pygame
import rclpy
from geometry_msgs.msg import Point
from rcl_interfaces.msg import ParameterDescriptor, SetParametersResult
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from std_msgs.msg import Bool, Empty, String

from ..eyes import RobotEyes
from ..style import ENHANCED, FLAT
from ..vision import HaarFaceDetector, draw_camera_overlay
from .image_convert import image_msg_to_bgr

#: Parameters that can only be set at launch (changing them needs a restart).
_STARTUP_ONLY = ("width", "height", "supersample", "fps", "image_topic",
                 "enable_face_tracking", "detection_width")


def _fixed(description: str) -> ParameterDescriptor:
    """Build a descriptor for a launch-time-only parameter."""
    return ParameterDescriptor(description=description, read_only=True)


class EyesNode(Node):
    """Renders the eyes and exposes them over ROS topics and parameters."""

    def __init__(self) -> None:
        super().__init__("robot_eyes")
        self._declare_parameters()
        p = self.get_parameter

        self.eyes = RobotEyes(
            size=(p("width").value, p("height").value),
            emotion=p("emotion").value,
            fullscreen=p("fullscreen").value,
            supersample=p("supersample").value,
            fps=p("fps").value,
            style=FLAT if p("style").value == "flat" else ENHANCED,
            audio=p("audio").value,
            volume=p("volume").value,
            sound_pack=p("sound_pack").value,
        )

        self._commands: SimpleQueue = SimpleQueue()
        self._running = True

        # Face tracking state, shared between the image callback, the detector
        # thread and the render loop.
        self._detector: HaarFaceDetector | None = None
        self._detector_thread: threading.Thread | None = None
        self._msg_lock = threading.Lock()
        self._latest_msg: Image | None = None
        self._face_lock = threading.Lock()
        self._face = None                      # FaceObservation | None
        self._preview = (None, None, (0, 0))   # rgb, box, size

        self._make_interface()
        if p("enable_face_tracking").value:
            self._start_face_tracking()

        self.add_on_set_parameters_callback(self._on_set_parameters)
        self.get_logger().info(
            f"robot eyes up: {p('width').value}x{p('height').value}, "
            f"emotion '{self.eyes.emotion}', "
            f"face tracking {'on' if self._detector else 'off'}")

    # ------------------------------------------------------------- parameters
    def _declare_parameters(self) -> None:
        """Declare every parameter, marking the launch-time-only ones read-only."""
        d = self.declare_parameter
        # Display (fixed at launch: they size the render buffers).
        d("width", 1280, _fixed("window width in pixels"))
        d("height", 720, _fixed("window height in pixels"))
        d("supersample", 2, _fixed("anti-aliasing factor; 1 is cheapest"))
        d("fps", 60, _fixed("render frame rate"))
        # Look and sound (all live).
        d("emotion", "neutral", ParameterDescriptor(description="initial emotion"))
        d("fullscreen", False, ParameterDescriptor(description="fullscreen display"))
        d("style", "enhanced", ParameterDescriptor(description="enhanced | flat"))
        d("audio", True, ParameterDescriptor(description="enable sound"))
        d("volume", 0.5, ParameterDescriptor(description="sound volume 0..1"))
        d("sound_pack", "chirp", ParameterDescriptor(description="chirp | voice"))
        # Face tracking.
        d("enable_face_tracking", True,
          _fixed("subscribe to the image topic and follow a face"))
        d("image_topic", "/camera/color/image_raw",
          _fixed("sensor_msgs/Image topic to detect faces in"))
        d("detection_width", 320, _fixed("frames are scaled to this before detection"))
        d("mirror", True,
          ParameterDescriptor(description="mirror the gaze, as a webcam facing you needs"))
        d("face_timeout", 0.6,
          ParameterDescriptor(description="seconds a detection stays valid"))
        d("search_when_no_face", True,
          ParameterDescriptor(description="look around when nobody is visible"))
        d("show_camera_preview", True,
          ParameterDescriptor(description="draw the camera inset"))
        d("state_rate", 5.0, ParameterDescriptor(description="state publish rate (Hz)"))

    def _on_set_parameters(self, params) -> SetParametersResult:
        """Apply live parameter changes; anything touching pygame is queued."""
        for param in params:
            name, value = param.name, param.value
            if name in _STARTUP_ONLY:       # read_only, but be explicit if it slips
                return SetParametersResult(
                    successful=False,
                    reason=f"'{name}' can only be set at launch")
            if name == "style":
                if value not in ("enhanced", "flat"):
                    return SetParametersResult(
                        successful=False, reason="style must be 'enhanced' or 'flat'")
                self._commands.put(("style", value))
            elif name == "fullscreen":
                self._commands.put(("fullscreen", bool(value)))
            elif name == "volume":
                self._commands.put(("volume", float(value)))
            elif name == "audio":
                self._commands.put(("mute", not bool(value)))
            elif name == "sound_pack":
                if value not in ("chirp", "voice"):
                    return SetParametersResult(
                        successful=False, reason="sound_pack must be 'chirp' or 'voice'")
                self._commands.put(("sound_pack", value))
            elif name == "emotion":
                self._commands.put(("emotion", str(value)))
            elif name == "mirror" and self._detector is not None:
                self._detector.mirror = bool(value)
        return SetParametersResult(successful=True)

    # -------------------------------------------------------------- interface
    def _make_interface(self) -> None:
        """Create the subscriptions and publishers."""
        self.create_subscription(String, "~/set_emotion", self._on_emotion, 10)
        self.create_subscription(String, "~/play_reaction", self._on_reaction, 10)
        self.create_subscription(Point, "~/look_at", self._on_look_at, 10)
        self.create_subscription(Empty, "~/blink", self._on_blink, 10)

        self._pub_emotion = self.create_publisher(String, "~/current_emotion", 10)
        self._pub_gaze = self.create_publisher(String, "~/gaze_mode", 10)
        self._pub_seen = self.create_publisher(Bool, "~/face_detected", 10)
        self._pub_face = self.create_publisher(Point, "~/face_position", 10)

    # Callbacks only enqueue: they run on executor threads, never on pygame's.
    def _on_emotion(self, msg: String) -> None:
        self._commands.put(("emotion", msg.data.strip()))

    def _on_reaction(self, msg: String) -> None:
        self._commands.put(("reaction", msg.data.strip()))

    def _on_look_at(self, msg: Point) -> None:
        self._commands.put(("look_at", (msg.x, msg.y)))

    def _on_blink(self, _msg: Empty) -> None:
        self._commands.put(("blink", None))

    # ----------------------------------------------------------- face tracking
    def _start_face_tracking(self) -> None:
        """Subscribe to the image topic and start the detector thread."""
        topic = self.get_parameter("image_topic").value
        detector = HaarFaceDetector(
            detection_width=self.get_parameter("detection_width").value,
            mirror=self.get_parameter("mirror").value)
        try:
            detector.load()
        except RuntimeError as exc:
            self.get_logger().error(f"face tracking disabled: {exc}")
            return
        self._detector = detector

        # Sensor QoS (best effort): camera drivers publish that way, and a
        # RELIABLE subscription would simply never receive their frames.
        self.create_subscription(Image, topic, self._on_image,
                                 qos_profile_sensor_data)
        self._detector_thread = threading.Thread(target=self._detect_loop,
                                                 daemon=True)
        self._detector_thread.start()
        self.get_logger().info(f"following faces on '{topic}'")

    def _on_image(self, msg: Image) -> None:
        """Keep only the newest frame; detection happens on its own thread."""
        with self._msg_lock:
            self._latest_msg = msg

    def _detect_loop(self) -> None:
        """Worker: convert the newest frame and run the detector on it."""
        while self._running:
            want_preview = self.get_parameter("show_camera_preview").value
            with self._msg_lock:
                msg, self._latest_msg = self._latest_msg, None
            if msg is None:
                time.sleep(0.005)
                continue
            try:
                frame = image_msg_to_bgr(msg)
                observation, small, box = self._detector.detect(frame)
                preview = (self._detector.preview(small, box) if want_preview
                           else (None, None))
            except (ValueError, RuntimeError) as exc:
                self.get_logger().warn(f"dropped a frame: {exc}",
                                       throttle_duration_sec=5.0)
                continue
            with self._face_lock:
                if observation is not None:
                    self._face = observation
                if want_preview and preview[0] is not None:
                    self._preview = (preview[0].copy(), preview[1],
                                     (small.shape[1], small.shape[0]))

    def _current_face(self):
        """Return the newest detection if it is still fresh, else ``None``."""
        timeout = self.get_parameter("face_timeout").value
        with self._face_lock:
            face = self._face
        if face is None:
            return None
        return face if time.monotonic() - face.timestamp <= timeout else None

    # -------------------------------------------------------------- rendering
    def _apply(self, command, value) -> None:
        """Apply one queued command. Runs on the render thread only."""
        try:
            if command == "emotion":
                self.eyes.set_emotion(value)
            elif command == "reaction":
                self.eyes.play(value)
            elif command == "look_at":
                self.eyes.look_at(*value)
            elif command == "blink":
                self.eyes.blink()
            elif command == "style":
                self.eyes.style = FLAT if value == "flat" else ENHANCED
            elif command == "fullscreen":
                self.eyes.set_fullscreen(value)
            elif command == "volume":
                self.eyes.set_volume(value)
            elif command == "mute":
                if self.eyes.muted != value:
                    self.eyes.toggle_mute()
            elif command == "sound_pack":
                self.eyes.set_sound_pack(value)
        except KeyError as exc:
            # A bad name on a topic must not take the face down.
            self.get_logger().warn(f"ignored {command}: {exc}")

    def _publish_state(self, face) -> None:
        """Publish the current emotion, gaze mode and face detection."""
        self._pub_emotion.publish(String(data=self.eyes.emotion))
        self._pub_gaze.publish(String(data=self.eyes.gaze_mode))
        self._pub_seen.publish(Bool(data=face is not None))
        if face is not None:
            self._pub_face.publish(Point(x=float(face.nx), y=float(face.ny),
                                         z=float(face.size)))

    def run_display(self) -> None:
        """Blocking render loop. **Must** run in the main thread."""
        clock = pygame.time.Clock()
        font = pygame.font.SysFont("consolas", 22)
        fps = self.get_parameter("fps").value
        since_publish = 0.0

        while self._running and rclpy.ok():
            dt = clock.tick(fps) / 1000.0
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self._running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self._running = False
                else:
                    self.eyes.handle_event(event)   # resize + touch/tap gesture

            while True:                              # drain queued commands
                try:
                    command, value = self._commands.get_nowait()
                except QueueEmpty:
                    break
                self._apply(command, value)

            face = self._current_face() if self._detector else None
            if self._detector:
                if face is not None:
                    self.eyes.look_at(face.nx, face.ny)
                elif self.get_parameter("search_when_no_face").value:
                    self.eyes.search()

            self.eyes.update(dt)
            self.eyes.render()

            if self._detector and self.get_parameter("show_camera_preview").value:
                with self._face_lock:
                    rgb, box, size = self._preview
                draw_camera_overlay(self.eyes.screen, rgb, box, size, font=font)
            pygame.display.flip()

            since_publish += dt
            rate = max(0.1, self.get_parameter("state_rate").value)
            if since_publish >= 1.0 / rate:
                since_publish = 0.0
                self._publish_state(face)

    def shutdown(self) -> None:
        """Stop the worker threads and close the window."""
        self._running = False
        if self._detector_thread is not None:
            self._detector_thread.join(timeout=1.0)
        pygame.quit()


def main(args=None) -> None:
    """Spin rclpy on a background thread and render in the main one."""
    rclpy.init(args=args)
    node = EyesNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    spin_thread = threading.Thread(target=executor.spin, daemon=True)
    spin_thread.start()
    try:
        node.run_display()
    except KeyboardInterrupt:
        pass
    finally:
        node.shutdown()
        executor.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
