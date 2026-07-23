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

"""Face detection, webcam capture, and the on-screen camera preview.

Three pieces, deliberately separate so each can be used on its own:

* :class:`HaarFaceDetector` -- given a BGR frame, finds the largest face and
  reports where it is, normalised to ``[-1, 1]``, ready for
  :meth:`RobotEyes.look_at`. It does not care where the frame came from, which
  is what lets the same detection run on a webcam *or* on frames arriving from
  a ROS ``sensor_msgs/Image`` topic.
* :class:`FaceTracker` -- opens a camera and runs the detector on a **background
  thread**, so 60 fps rendering never blocks on the camera.
* :func:`draw_camera_overlay` -- draws the frame and the detected box as a
  picture-in-picture; needs only pygame, never OpenCV's GUI build.

OpenCV is imported lazily, so the rest of the library works without it; it ships
in ``requirements.txt`` and can be dropped if you never use a camera::

    tracker = FaceTracker(preview=True)
    tracker.start()
    ...
    face = tracker.latest()
    eyes.look_at(face.nx, face.ny) if face else eyes.search()
    ...
    tracker.stop()
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import pygame

_BACKENDS = {"dshow": "CAP_DSHOW", "msmf": "CAP_MSMF", "v4l2": "CAP_V4L2"}


@dataclass
class FaceObservation:
    """A detected face, normalised to the frame."""

    nx: float          # -1 (left) .. +1 (right), 0 = centred
    ny: float          # -1 (top)  .. +1 (bottom), 0 = centred
    size: float        # face width as a fraction of frame width (~ distance)
    timestamp: float   # monotonic time of detection


def normalize_face(cx: float, cy: float, frame_w: int, frame_h: int,
                   mirror: bool = True) -> tuple[float, float]:
    """Map a face-centre pixel to a gaze target in ``[-1, 1]``.

    ``mirror=True`` flips the horizontal axis, which is what a webcam facing the
    person needs: when they move to *their* right the eyes follow them, rather
    than turning the opposite way.
    """
    nx = (cx / frame_w) * 2.0 - 1.0
    ny = (cy / frame_h) * 2.0 - 1.0
    if mirror:
        nx = -nx
    return max(-1.0, min(1.0, nx)), max(-1.0, min(1.0, ny))


def _open_capture(cv2, index: int, backend: str | None):
    """Open a camera, optionally forcing a specific capture backend."""
    api = getattr(cv2, _BACKENDS.get((backend or "").lower(), ""), 0)
    return cv2.VideoCapture(index, api) if api else cv2.VideoCapture(index)


def list_cameras(max_index: int = 8, backend: str | None = None) -> list[dict]:
    """Probe camera indices and report which ones open, with their resolution.

    Use it to find the right index when several cameras are attached -- e.g. an
    Intel RealSense exposes its **RGB** node (a 3-channel colour stream) next to
    a depth node that is not usable here.
    """
    import cv2

    found = []
    for i in range(max_index):
        cap = _open_capture(cv2, i, backend)
        try:
            if not cap.isOpened():
                continue
            ok, frame = cap.read()
            entry = {"index": i, "opened": True, "reads": bool(ok)}
            if ok and frame is not None:
                h, w = frame.shape[:2]
                entry["width"], entry["height"] = int(w), int(h)
                entry["channels"] = 1 if frame.ndim == 2 else int(frame.shape[2])
            found.append(entry)
        finally:
            cap.release()
    return found


class HaarFaceDetector:
    """Finds the largest face in a frame, using OpenCV's Haar cascade.

    No model to download and light enough for a Raspberry Pi. Detection runs on
    a down-scaled copy of the frame (``detection_width``), which is the single
    biggest cost saver and costs little accuracy at conversational distance.

    Call :meth:`load` once before the first :meth:`detect`.
    """

    def __init__(self, *, detection_width: int = 320, mirror: bool = True,
                 scale_factor: float = 1.1, min_neighbors: int = 6,
                 min_size_frac: float = 0.12, cascade_path: str | None = None):
        self.detection_width = detection_width
        self.mirror = mirror
        self.scale_factor = scale_factor
        self.min_neighbors = min_neighbors
        self.min_size_frac = min_size_frac
        self.cascade_path = cascade_path
        self._cv2 = None
        self._cascade = None

    @property
    def loaded(self) -> bool:
        """Whether :meth:`load` has already run."""
        return self._cascade is not None

    def load(self) -> None:
        """Import OpenCV and load the cascade. Raises ``RuntimeError`` if it can't."""
        try:
            import cv2
        except ImportError as exc:                     # pragma: no cover
            raise RuntimeError(
                "Face detection needs OpenCV:  pip install -r requirements.txt"
            ) from exc
        self._cv2 = cv2

        # CascadeClassifier lives at cv2.CascadeClassifier on the 4.x line;
        # some 5.x builds expose it under cv2.objdetect instead.
        cascade_cls = getattr(cv2, "CascadeClassifier", None) or getattr(
            getattr(cv2, "objdetect", None), "CascadeClassifier", None)
        if cascade_cls is None:
            raise RuntimeError(
                "This OpenCV build has no Haar CascadeClassifier; install a "
                "supported 4.x one:  pip install -r requirements.txt")
        path = self.cascade_path or (
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        self._cascade = cascade_cls(path)
        if self._cascade.empty():
            raise RuntimeError(f"Could not load Haar cascade from {path!r}")

    def detect(self, frame_bgr):
        """Detect in a BGR frame.

        Returns ``(observation, small_bgr, box)`` where ``observation`` is a
        :class:`FaceObservation` or ``None``, ``small_bgr`` is the down-scaled
        frame the detection actually ran on, and ``box`` is ``(x, y, w, h)``
        within that small frame (or ``None``). The last two are what
        :meth:`preview` needs.
        """
        if self._cascade is None:
            raise RuntimeError("HaarFaceDetector.load() must be called first")
        cv2 = self._cv2
        h, w = frame_bgr.shape[:2]
        small = cv2.resize(frame_bgr, (self.detection_width,
                                       int(h * self.detection_width / float(w))))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        sh, sw = gray.shape[:2]
        min_px = int(self.min_size_frac * sw)
        faces = self._cascade.detectMultiScale(
            gray, scaleFactor=self.scale_factor,
            minNeighbors=self.min_neighbors, minSize=(min_px, min_px))
        if not len(faces):
            return None, small, None

        fx, fy, fw, fh = max(faces, key=lambda b: b[2] * b[3])   # the closest one
        nx, ny = normalize_face(fx + fw / 2.0, fy + fh / 2.0, sw, sh,
                                mirror=self.mirror)
        observation = FaceObservation(nx, ny, fw / sw, time.monotonic())
        return observation, small, (int(fx), int(fy), int(fw), int(fh))

    def preview(self, small_bgr, box):
        """Turn a detection into ``(rgb_frame, box)`` for the on-screen inset.

        Mirrored to match the gaze direction the person sees, so the inset reads
        like a mirror.
        """
        cv2 = self._cv2
        rgb = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB)
        if self.mirror:
            rgb = cv2.flip(rgb, 1)
            if box is not None:
                fx, fy, fw, fh = box
                box = (small_bgr.shape[1] - (fx + fw), fy, fw, fh)
        return rgb, box


class FaceTracker:
    """Opens a camera and runs :class:`HaarFaceDetector` on a background thread.

    Use this for a directly-attached webcam. Under ROS 2 prefer the node in
    :mod:`sharecp_face_animation.ros`, which feeds the same detector from an image topic --
    two processes cannot open the same camera device.
    """

    list_cameras = staticmethod(list_cameras)

    def __init__(self, camera_index: int = 0, *, detection_width: int = 320,
                 mirror: bool = True, scale_factor: float = 1.1,
                 min_neighbors: int = 6, min_size_frac: float = 0.12,
                 cascade_path: str | None = None, preview: bool = False,
                 backend: str | None = None,
                 capture_size: tuple[int, int] | None = None):
        self.camera_index = camera_index
        self.preview = preview            # keep frames for draw_camera_overlay
        self.backend = backend            # None = auto, else dshow/msmf/v4l2
        self.capture_size = capture_size  # e.g. (640, 480); None = camera default
        self.detector = HaarFaceDetector(
            detection_width=detection_width, mirror=mirror,
            scale_factor=scale_factor, min_neighbors=min_neighbors,
            min_size_frac=min_size_frac, cascade_path=cascade_path)

        self._cap = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._latest: FaceObservation | None = None
        self._preview_rgb = None                       # HxWx3 uint8, RGB
        self._preview_box: tuple[int, int, int, int] | None = None
        self._preview_size: tuple[int, int] = (0, 0)
        self._running = False

    @property
    def mirror(self) -> bool:
        """Whether the preview and gaze are mirrored."""
        return self.detector.mirror

    # ---------------------------------------------------------------- lifecycle
    def start(self) -> None:
        """Open the camera and start detecting in the background."""
        self.detector.load()
        cv2 = self.detector._cv2

        self._cap = _open_capture(cv2, self.camera_index, self.backend)
        if not self._cap.isOpened():
            raise RuntimeError(
                f"Could not open camera index {self.camera_index}. Is it connected "
                "and free? For a RealSense pick the RGB node -- list_cameras() helps.")
        # Ask for a plain BGR colour stream; matters for a RealSense, whose RGB
        # node may otherwise hand back an unexpected format.
        self._cap.set(cv2.CAP_PROP_CONVERT_RGB, 1.0)
        if self.capture_size is not None:
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.capture_size[0])
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.capture_size[1])

        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the worker thread and release the camera."""
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def __enter__(self) -> "FaceTracker":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    # ------------------------------------------------------------------ reading
    def latest(self, max_age: float = 0.6) -> FaceObservation | None:
        """Return the most recent detection, or ``None`` if stale or missing.

        ``max_age`` keeps a detection valid for a moment after the last sighting
        so brief dropouts don't make the eyes twitch.
        """
        with self._lock:
            obs = self._latest
        if obs is None or time.monotonic() - obs.timestamp > max_age:
            return None
        return obs

    def get_preview(self):
        """``(rgb_frame, box, (w, h))`` for :func:`draw_camera_overlay`.

        ``rgb_frame`` is an ``HxWx3`` uint8 array (or ``None`` before the first
        frame) and ``box`` is ``(x, y, w, h)`` or ``None``. Needs ``preview=True``.
        """
        with self._lock:
            return self._preview_rgb, self._preview_box, self._preview_size

    # ------------------------------------------------------------------- worker
    def _loop(self) -> None:
        """Worker thread: grab, detect, publish. Never touches pygame."""
        while self._running:
            ok, frame = self._cap.read()
            if not ok:
                time.sleep(0.02)
                continue

            observation, small, box = self.detector.detect(frame)
            if observation is not None:
                with self._lock:
                    self._latest = observation

            if self.preview:
                rgb, pbox = self.detector.preview(small, box)
                with self._lock:
                    self._preview_rgb = rgb.copy()
                    self._preview_box = pbox
                    self._preview_size = (small.shape[1], small.shape[0])

            time.sleep(0.005)   # detection already paces this loop


# --------------------------------------------------------------- camera overlay
_OVERLAY_BORDER = (90, 90, 100)
_OVERLAY_BOX = (0, 230, 120)


def draw_camera_overlay(target: pygame.Surface, rgb, box, size, *, width: int = 320,
                        margin: int = 24, corner: str = "bottomright",
                        font: pygame.font.Font | None = None) -> None:
    """Blit the camera frame with the face box as a picture-in-picture.

    ``rgb`` / ``box`` / ``size`` come straight from
    :meth:`FaceTracker.get_preview`. ``corner`` is one of ``bottomright``,
    ``bottomleft``, ``topright``, ``topleft``.
    """
    if rgb is None or size == (0, 0) or target is None:
        return
    fw, fh = size
    scale = width / fw
    height = int(fh * scale)
    surf = pygame.transform.smoothscale(
        pygame.image.frombuffer(rgb.tobytes(), size, "RGB"), (width, height))

    tw, th = target.get_size()
    x = margin if "left" in corner else tw - width - margin
    y = margin if "top" in corner else th - height - margin
    target.blit(surf, (x, y))
    pygame.draw.rect(target, _OVERLAY_BORDER, (x, y, width, height), width=2)

    if box is not None:
        bx, by, bw, bh = box
        rect = pygame.Rect(x + int(bx * scale), y + int(by * scale),
                           int(bw * scale), int(bh * scale))
        pygame.draw.rect(target, _OVERLAY_BOX, rect, width=3)
        if font is not None:
            target.blit(font.render("face", True, _OVERLAY_BOX),
                        (rect.x, max(y, rect.y - 22)))
