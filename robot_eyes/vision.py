"""Real-time face tracking that feeds :meth:`RobotEyes.look_at`.

Uses OpenCV's built-in Haar cascade face detector -- no model download, light
enough for a Raspberry Pi. Detection runs in a **background thread** on a
down-scaled frame, so the 60 fps eye rendering never blocks on the camera.

OpenCV is an *optional* dependency; it is imported lazily so the base library
still works without it::

    pip install -r requirements-camera.txt

Typical use (see ``demo_face_tracking.py``)::

    tracker = FaceTracker()
    tracker.start()
    ...
    obs = tracker.latest()
    if obs is not None:
        eyes.look_at(obs.nx, obs.ny)
    else:
        eyes.look_forward()
    ...
    tracker.stop()
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass


@dataclass
class FaceObservation:
    """A detected face, normalised to the frame."""

    nx: float          # -1 (left) .. +1 (right), 0 = centred
    ny: float          # -1 (top)  .. +1 (bottom), 0 = centred
    size: float        # face width as a fraction of frame width (rough distance)
    timestamp: float   # monotonic time of detection


def _resolve_backend(cv2, backend: str | None):
    """Map a backend name to a cv2 CAP_* constant (0 == auto)."""
    if not backend or backend == "any":
        return 0
    return {
        "dshow": getattr(cv2, "CAP_DSHOW", 0),
        "msmf": getattr(cv2, "CAP_MSMF", 0),
        "v4l2": getattr(cv2, "CAP_V4L2", 0),
    }.get(backend.lower(), 0)


def _open_capture(cv2, index: int, backend: str | None):
    api = _resolve_backend(cv2, backend)
    return cv2.VideoCapture(index, api) if api else cv2.VideoCapture(index)


def list_cameras(max_index: int = 8, backend: str | None = None) -> list[dict]:
    """Probe camera indices and report which open (with resolution).

    Handy for identifying which index is the Intel RealSense **RGB** node
    (usually a colour stream at 640x480 or 1280x720), as opposed to its depth
    node or another webcam. Requires OpenCV.

        from robot_eyes.vision import list_cameras
        for c in list_cameras():
            print(c)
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


def normalize_face(
    cx: float,
    cy: float,
    frame_w: int,
    frame_h: int,
    mirror: bool = True,
) -> tuple[float, float]:
    """Map a face-centre pixel to a normalised gaze target in ``[-1, 1]``.

    ``mirror=True`` flips the horizontal axis, which is what you want for a
    webcam facing the person: when they move to *their* right, the eyes follow
    towards the person rather than away from them.
    """
    nx = (cx / frame_w) * 2.0 - 1.0
    ny = (cy / frame_h) * 2.0 - 1.0
    if mirror:
        nx = -nx
    return max(-1.0, min(1.0, nx)), max(-1.0, min(1.0, ny))


class FaceTracker:
    """Threaded webcam face tracker producing :class:`FaceObservation`."""

    def __init__(
        self,
        camera_index: int = 0,
        *,
        detection_width: int = 320,
        mirror: bool = True,
        scale_factor: float = 1.1,
        min_neighbors: int = 6,
        min_size_frac: float = 0.12,
        cascade_path: str | None = None,
        preview: bool = False,
        backend: str | None = None,
        capture_size: tuple[int, int] | None = None,
    ):
        self.camera_index = camera_index
        self.detection_width = detection_width
        self.mirror = mirror
        self.scale_factor = scale_factor
        self.min_neighbors = min_neighbors
        self.min_size_frac = min_size_frac
        self.cascade_path = cascade_path
        # Keep the latest camera frame (+ face box) around for on-screen preview.
        self.preview = preview
        # Capture backend: None=auto, or "dshow"/"msmf"/"v4l2"/"any".
        self.backend = backend
        # Requested camera resolution, e.g. (640, 480). None = leave default.
        self.capture_size = capture_size

        self._cv2 = None
        self._cap = None
        self._cascade = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._latest: FaceObservation | None = None
        self._preview_rgb = None                       # HxWx3 uint8, RGB
        self._preview_box: tuple[int, int, int, int] | None = None
        self._preview_size: tuple[int, int] = (0, 0)   # (w, h) of the frame
        self._running = False

    # -- lifecycle -----------------------------------------------------------
    def start(self) -> None:
        """Open the camera and begin detecting in the background."""
        try:
            import cv2
        except ImportError as exc:      # pragma: no cover - depends on env
            raise RuntimeError(
                "Face tracking needs OpenCV. Install it with:\n"
                "    pip install -r requirements-camera.txt"
            ) from exc
        self._cv2 = cv2

        # CascadeClassifier lives at cv2.CascadeClassifier on the 4.x line; some
        # 5.x builds expose it under cv2.objdetect instead. Support both.
        cascade_cls = getattr(cv2, "CascadeClassifier", None)
        if cascade_cls is None and hasattr(cv2, "objdetect"):
            cascade_cls = getattr(cv2.objdetect, "CascadeClassifier", None)
        if cascade_cls is None:
            raise RuntimeError(
                "This OpenCV build has no Haar CascadeClassifier. Install the "
                "supported line:  pip install -r requirements-camera.txt"
            )

        path = self.cascade_path or (
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        self._cascade = cascade_cls(path)
        if self._cascade.empty():
            raise RuntimeError(f"Could not load Haar cascade from {path!r}")

        self._cap = _open_capture(cv2, self.camera_index, self.backend)
        if not self._cap.isOpened():
            raise RuntimeError(
                f"Could not open camera index {self.camera_index}. "
                "Is the camera connected / not in use by another app? "
                "For an Intel RealSense, pick the *RGB* node -- run "
                "`FaceTracker.list_cameras()` to find its index."
            )
        # Ask for a plain BGR colour stream at a sane size. This matters for a
        # RealSense, whose RGB node otherwise may hand back an odd format.
        self._cap.set(cv2.CAP_PROP_CONVERT_RGB, 1.0)
        if self.capture_size is not None:
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.capture_size[0])
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.capture_size[1])

        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    list_cameras = staticmethod(list_cameras)

    def __enter__(self) -> "FaceTracker":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    # -- reading -------------------------------------------------------------
    def latest(self, max_age: float = 0.6) -> FaceObservation | None:
        """Return the most recent detection, or ``None`` if it's stale/missing.

        ``max_age`` (seconds) is how long a detection stays valid after the face
        was last seen, so brief detection dropouts don't make the eyes twitch.
        """
        with self._lock:
            obs = self._latest
        if obs is None:
            return None
        if time.monotonic() - obs.timestamp > max_age:
            return None
        return obs

    # -- worker --------------------------------------------------------------
    def _loop(self) -> None:
        cv2 = self._cv2
        while self._running:
            ok, frame = self._cap.read()
            if not ok:
                time.sleep(0.02)
                continue

            h, w = frame.shape[:2]
            scale = self.detection_width / float(w)
            small = cv2.resize(frame, (self.detection_width, int(h * scale)))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            sh, sw = gray.shape[:2]
            min_px = int(self.min_size_frac * sw)

            faces = self._cascade.detectMultiScale(
                gray,
                scaleFactor=self.scale_factor,
                minNeighbors=self.min_neighbors,
                minSize=(min_px, min_px),
            )

            box = None
            if len(faces):
                # Track the largest (closest) face.
                fx, fy, fw, fh = max(faces, key=lambda b: b[2] * b[3])
                box = (int(fx), int(fy), int(fw), int(fh))
                cx = fx + fw / 2.0
                cy = fy + fh / 2.0
                nx, ny = normalize_face(cx, cy, sw, sh, mirror=self.mirror)
                obs = FaceObservation(
                    nx=nx, ny=ny, size=fw / sw, timestamp=time.monotonic()
                )
                with self._lock:
                    self._latest = obs

            if self.preview:
                # Mirror the preview (and the box) so it reads like a mirror,
                # matching the gaze direction the person sees.
                rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
                pbox = box
                if self.mirror:
                    rgb = cv2.flip(rgb, 1)
                    if box is not None:
                        fx, fy, fw, fh = box
                        pbox = (sw - (fx + fw), fy, fw, fh)
                with self._lock:
                    self._preview_rgb = rgb.copy()
                    self._preview_box = pbox
                    self._preview_size = (sw, sh)

            # Small yield; detection itself already paces the loop.
            time.sleep(0.005)

    # -- preview -------------------------------------------------------------
    def get_preview(self):
        """Return ``(rgb_frame, box, (w, h))`` for on-screen display.

        ``rgb_frame`` is an ``HxWx3`` uint8 numpy array (RGB) or ``None`` if no
        frame is available yet; ``box`` is ``(x, y, w, h)`` in frame pixels or
        ``None`` when no face is detected. Requires ``preview=True``.
        """
        with self._lock:
            return self._preview_rgb, self._preview_box, self._preview_size
