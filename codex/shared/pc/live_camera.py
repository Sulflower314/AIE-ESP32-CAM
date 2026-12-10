"""Low-latency MJPEG capture and preview for the PC-side detector."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from http.client import HTTPException, parse_headers
import re
from threading import Event, Lock, Thread
from time import monotonic
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

import cv2
import numpy as np

# The camera driver can wait up to four seconds for a frame. This socket
# timeout controls reconnection only; authorization still needs a fresh frame.
READ_TIMEOUT_SEC = 6.0
RETRY_DELAY_SEC = 0.5
MAX_FRAME_AGE_SEC = 1.0
MAX_BOX_AGE_SEC = 0.35
MAX_JPEG_BYTES = 128 * 1024
BOARD_PART_HEADER = re.compile(rb"Content-Type: image/jpeg\r\nContent-Length: ([0-9]{1,6})\r\n\r\n")


def board_stream(address):
    address = address.strip()
    if "://" not in address:
        address = f"http://{address}"
    url = urlsplit(address)
    if url.scheme not in ("http", "https") or not url.hostname:
        raise ValueError("Enter the board IP or its HTTP address.")
    path = url.path.rstrip("/")
    if not path.endswith("/stream"):
        path += "/stream"
    return url.hostname, url._replace(path=path, fragment="").geturl()


@dataclass(frozen=True)
class CameraFrame:
    sequence: int
    connection: int
    received_at: float
    image: np.ndarray

    def is_fresh(self):
        return monotonic() - self.received_at < MAX_FRAME_AGE_SEC


@dataclass(frozen=True)
class StreamSnapshot:
    fresh_frame: CameraFrame | None
    preview_frame: CameraFrame | None
    status: str = ""


def jpeg_parts(response, stopped):
    boundary = response.headers.get_boundary()
    if response.headers.get_content_type() != "multipart/x-mixed-replace" or not boundary:
        raise ValueError("The board did not return an MJPEG stream.")
    delimiter = b"--" + boundary.encode("ascii")
    peek = getattr(response, "peek", None)
    while not stopped.is_set():
        line = response.readline(1024)
        if not line or line.rstrip(b"\r\n") == delimiter + b"--":
            return
        if line.rstrip(b"\r\n") != delimiter:
            continue

        # The firmware sends both headers in one HTTP chunk. Split or custom headers
        # still use the standard parser from the same stream position.
        header = BOARD_PART_HEADER.match(peek(64)) if peek else None
        if header is not None:
            response.read(header.end())
            length = int(header[1])
        else:
            length = int(parse_headers(response).get("Content-Length", "0"))
        if not 0 < length <= MAX_JPEG_BYTES:
            raise ValueError(f"Invalid JPEG length: {length}")
        data = response.read(length)
        if len(data) != length:
            raise OSError("Video frame was cut short.")
        yield data


class CameraStream:
    def __init__(self, url, *, read_timeout=READ_TIMEOUT_SEC):
        self._url = url
        self._read_timeout = read_timeout
        self._frame = None
        self._reconnecting = False
        self._lock = Lock()
        self._stop = Event()
        self._reader = Thread(target=self._read, name="mjpeg", daemon=True)

    def __enter__(self):
        self._reader.start()
        return self

    def __exit__(self, *_):
        self._stop.set()
        self._reader.join()

    def snapshot(self):
        with self._lock:
            frame = self._frame
            reconnecting = self._reconnecting
        if reconnecting:
            return StreamSnapshot(None, frame, "VIDEO LOST - RETRYING")
        if frame is None:
            return StreamSnapshot(None, None, "WAITING FOR CAMERA")
        if not frame.is_fresh():
            return StreamSnapshot(None, frame, "VIDEO PAUSED - WAITING")
        return StreamSnapshot(frame, frame)

    def _read(self):
        # The board is on the local network. Read complete JPEG parts directly.
        opener = build_opener(ProxyHandler({}))
        sequence = 0
        connection = 0
        last_error = None
        while not self._stop.is_set():
            try:
                with opener.open(self._url, timeout=self._read_timeout) as response:
                    connection += 1
                    for data in jpeg_parts(response, self._stop):
                        if self._stop.is_set():
                            return
                        received_at = monotonic()
                        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
                        if image is not None:
                            sequence += 1
                            with self._lock:
                                self._frame = CameraFrame(sequence, connection, received_at, image)
                                self._reconnecting = False
                            last_error = None
                    raise OSError("Video stream ended.")
            except (OSError, HTTPException, ValueError, cv2.error) as error:
                with self._lock:
                    self._reconnecting = True
                if not self._stop.is_set() and str(error) != last_error:
                    last_error = str(error)
                    print(f"Video stream: {last_error} Retrying...", flush=True)
                self._stop.wait(RETRY_DELAY_SEC)


class InferenceScheduler:
    """Schedule one inference at a time, with no queue of old frames."""

    def __init__(self, analyze):
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._analyze = analyze
        self._last_sequence = 0
        self._pending = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._executor.shutdown(cancel_futures=True)

    def submit(self, frame, **options) -> bool:
        if frame is None or self._pending is not None or frame.sequence == self._last_sequence:
            return False
        self._last_sequence = frame.sequence
        self._pending = frame, self._executor.submit(self._analyze, frame.image, **options)
        return True

    def poll(self, latest):
        if self._pending is None:
            return None
        frame, future = self._pending
        if not future.done():
            return None
        self._pending = None
        if latest is not None and frame.connection == latest.connection and frame.is_fresh():
            return frame, future.result()
        return None


