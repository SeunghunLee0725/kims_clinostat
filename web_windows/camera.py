"""
USB webcam capture + JPEG streaming for the dashboard.

A single VideoCapture is shared by all HTTP clients via reference counting:
the camera opens on the first viewer and closes again ~3 s after the last
viewer disconnects (avoids the LED staying on when nobody is watching).

Endpoints (in server.py):
    GET /api/camera/snapshot   →  one JPEG
    GET /api/camera/stream     →  multipart/x-mixed-replace MJPEG stream
"""

from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager

import cv2


class Camera:
    def __init__(
        self,
        device: str | int | None = None,
        width: int = 640,
        height: int = 480,
        fps: int = 15,
        jpeg_quality: int = 75,
        idle_close_s: float = 3.0,
    ):
        self.device = device
        self.width = width
        self.height = height
        self.fps = fps
        self.jpeg_quality = jpeg_quality
        self.idle_close_s = idle_close_s

        self._lock = threading.Lock()
        self._cap: cv2.VideoCapture | None = None
        self._capture_thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._latest_jpeg: bytes | None = None
        self._frame_cond = threading.Condition()
        self._viewers = 0
        self._last_viewer_t = 0.0
        self._last_error: str | None = None
        self._backend_name = "unopened"
        self.device = self._normalise_device(device)

    def _normalise_device(self, device: str | int | None):
        if device in (None, ""):
            return 0 if os.name == "nt" else "/dev/video0"
        if isinstance(device, str) and device.isdigit():
            return int(device)
        return device

    def _backend_candidates(self) -> list[tuple[str, int]]:
        any_backend = int(getattr(cv2, "CAP_ANY", 0))
        if os.name == "nt":
            return [
                ("CAP_DSHOW", int(getattr(cv2, "CAP_DSHOW", any_backend))),
                ("CAP_MSMF", int(getattr(cv2, "CAP_MSMF", any_backend))),
                ("CAP_ANY", any_backend),
            ]
        if os.name == "posix":
            return [
                ("CAP_V4L2", int(getattr(cv2, "CAP_V4L2", any_backend))),
                ("CAP_ANY", any_backend),
            ]
        return [("CAP_ANY", any_backend)]

    # ─────────────────────────────────────────────────────────────────────
    @property
    def is_open(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    @property
    def viewer_count(self) -> int:
        return self._viewers

    def status(self) -> dict:
        return {
            "open": self.is_open,
            "viewers": self._viewers,
            "device": self.device,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "backend": self._backend_name,
            "error": self._last_error,
        }

    # ─────────────────────────────────────────────────────────────────────
    def _open(self) -> bool:
        errors = []
        for backend_name, backend_id in self._backend_candidates():
            try:
                cap = cv2.VideoCapture(self.device, backend_id)
            except Exception as exc:
                errors.append(f"{backend_name}: {exc}")
                continue
            if not cap.isOpened():
                errors.append(f"{backend_name}: cannot open {self.device}")
                try:
                    cap.release()
                except Exception:
                    pass
                continue

            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            cap.set(cv2.CAP_PROP_FPS, self.fps)
            try:
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            except Exception:
                pass

            actual_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or self.width)
            actual_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or self.height)
            actual_fps = int(cap.get(cv2.CAP_PROP_FPS) or self.fps)
            self.width = actual_width
            self.height = actual_height
            self.fps = actual_fps or self.fps
            self._cap = cap
            self._backend_name = backend_name
            self._last_error = None
            return True

        self._backend_name = "unavailable"
        self._last_error = "; ".join(errors) if errors else f"cannot open {self.device}"
        return False

    def _close(self) -> None:
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
        self._cap = None
        self._latest_jpeg = None

    def _capture_loop(self) -> None:
        period = 1.0 / max(1, self.fps)
        encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality]
        while not self._stop.is_set():
            with self._lock:
                if self._viewers == 0:
                    # idle timeout — close camera and exit
                    if time.monotonic() - self._last_viewer_t > self.idle_close_s:
                        self._close()
                        break
                cap = self._cap
            if cap is None:
                time.sleep(0.05)
                continue
            ok, frame = cap.read()
            if not ok or frame is None:
                self._last_error = "read failed"
                time.sleep(0.1)
                continue
            ok2, jpeg = cv2.imencode(".jpg", frame, encode_param)
            if not ok2:
                time.sleep(0.05)
                continue
            with self._frame_cond:
                self._latest_jpeg = jpeg.tobytes()
                self._frame_cond.notify_all()
            time.sleep(period)
        # Cleanup
        with self._lock:
            self._close()
        self._capture_thread = None

    # ─────────────────────────────────────────────────────────────────────
    def _ensure_running(self) -> None:
        """Open the camera + start the capture thread if not already running."""
        with self._lock:
            if not self.is_open:
                if not self._open():
                    return
            if self._capture_thread is None or not self._capture_thread.is_alive():
                self._stop.clear()
                self._capture_thread = threading.Thread(
                    target=self._capture_loop, daemon=True
                )
                self._capture_thread.start()

    @contextmanager
    def viewer(self):
        """Use as `with camera.viewer():` while serving a stream. Reference
        counts the active viewer; on exit, schedules idle close."""
        self._ensure_running()
        with self._lock:
            self._viewers += 1
        try:
            yield self
        finally:
            with self._lock:
                self._viewers = max(0, self._viewers - 1)
                self._last_viewer_t = time.monotonic()

    def get_frame(self, timeout: float = 2.0) -> bytes | None:
        """Block until the next JPEG frame is available; None on timeout."""
        with self._frame_cond:
            if self._latest_jpeg is not None:
                return self._latest_jpeg
            self._frame_cond.wait(timeout=timeout)
            return self._latest_jpeg

    def snapshot(self, timeout: float = 2.0) -> bytes | None:
        """Single-shot JPEG (opens camera if needed, but does not start a
        long-lived stream — caller counts as viewer for one frame)."""
        with self.viewer():
            return self.get_frame(timeout=timeout)

    def mjpeg_generator(self):
        """Generator producing multipart/x-mixed-replace MJPEG payload."""
        boundary = b"--frame"
        # Drop the very first frame so a fresh client never sees a stale one
        prev = id(None)
        with self.viewer():
            while not self._stop.is_set():
                with self._frame_cond:
                    self._frame_cond.wait(timeout=2.0)
                    frame = self._latest_jpeg
                if not frame:
                    continue
                if id(frame) == prev:
                    continue
                prev = id(frame)
                yield (
                    boundary
                    + b"\r\nContent-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(frame)}\r\n\r\n".encode()
                    + frame
                    + b"\r\n"
                )

    def stop(self) -> None:
        """Force-stop the capture thread (used at process shutdown)."""
        self._stop.set()
        with self._frame_cond:
            self._frame_cond.notify_all()
        t = self._capture_thread
        if t is not None:
            t.join(timeout=1.0)
        with self._lock:
            self._close()
            self._backend_name = "stopped"


# Process-wide singleton
camera = Camera()
