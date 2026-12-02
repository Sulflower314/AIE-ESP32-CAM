"""Enroll a user from eight fresh frames in the live camera guide."""

import cv2
import numpy as np

from shared.pc.face_models import detect_faces, extract_embedding, make_detector, make_recognizer
from shared.pc.live_camera import CameraStream, InferenceScheduler

SAMPLES = 8
MIN_FACE_WIDTH = 40
GUIDE = (0.15, 0.07, 0.85, 0.93)
GUIDE_PADDING_RATIO = 0.025
HOLD_SEC = 1.0
SAMPLE_INTERVAL_SEC = 0.20
MAX_FRAME_GAP_SEC = 0.75
QUALITY_MAX_SIDE = 48
MIN_FACE_HIGHLIGHT = 28
MIN_LAPLACIAN_VARIANCE = 12.0


def face_in_guide(faces, image_shape):
    if faces is None or len(faces) == 0:
        return None, "CENTER YOUR FACE"
    if len(faces) > 1:
        return None, "ONE FACE AT A TIME"

    face = faces[0]
    x, y, face_width, face_height = face[:4]
    height, width = image_shape[:2]
    left, top, right, bottom = GUIDE
    padding = min(height, width) * GUIDE_PADDING_RATIO
    if (face_width > (right - left) * width - 2 * padding
            or face_height > (bottom - top) * height - 2 * padding):
        return None, "MOVE BACK"
    if not (x >= left * width + padding and y >= top * height + padding
            and x + face_width <= right * width - padding
            and y + face_height <= bottom * height - padding and face_height > 0):
        return None, "FIT WHOLE FACE IN THE BOX"
    if face_width < MIN_FACE_WIDTH:
        return None, "MOVE CLOSER"
    return face, ""


def face_quality_hint(image, face):
    """Check exposure and detail inside a detected face before Level 4 enrollment."""
    if image is None or face is None or len(face) < 4 or not np.isfinite(face[:4]).all():
        return "FACE BLURRED"
    height, width = image.shape[:2]
    x, y, w, h = map(float, face[:4])
    # Leave out the box edges: a sharp, bright background can hide a poor face crop.
    left = max(0, round(x + 0.10 * w))
    top = max(0, round(y + 0.10 * h))
    right = min(width, round(x + 0.90 * w))
    bottom = min(height, round(y + 0.90 * h))
    if min(right - left, bottom - top) < 8:
        return "FACE BLURRED"
    crop = image[top:bottom, left:right]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if crop.ndim == 3 else crop
    scale = QUALITY_MAX_SIDE / max(gray.shape)
    if scale < 1:
        size = (max(1, round(gray.shape[1] * scale)), max(1, round(gray.shape[0] * scale)))
        gray = cv2.resize(gray, size, interpolation=cv2.INTER_AREA)
    # Require near-black upper tones, rather than judging exposure by mean skin brightness.
    if np.count_nonzero(gray >= MIN_FACE_HIGHLIGHT) < gray.size * 0.10:
        return "FACE TOO DARK"
    if cv2.Laplacian(gray, cv2.CV_32F).var() < MIN_LAPLACIAN_VARIANCE:
        return "FACE BLURRED"
    return ""


def steady_position(face, reference):
    reference_size = reference[2:4]
    size = face[2:4]
    center_delta = (face[:2] + size / 2) - (reference[:2] + reference_size / 2)
    return (np.all(np.abs(center_delta) <= reference_size * 0.15)
            and np.all(np.abs(size - reference_size) <= reference_size * 0.20))


class EnrollmentCapture:
    def __init__(self):
        self.reset()

    def reset(self):
        self.features = []
        self.reference_box = None
        self.steady_since = None
        self.last_seen = None
        self.last_sample = None

    @property
    def remaining(self):
        if self.steady_since is None:
            return HOLD_SEC
        return max(0.0, HOLD_SEC - (self.last_seen - self.steady_since))

    def can_sample(self, timestamp):
        return (self.steady_since is not None
                and timestamp - self.steady_since >= HOLD_SEC
                and timestamp - self.last_seen <= MAX_FRAME_GAP_SEC
                and (self.last_sample is None or timestamp - self.last_sample >= SAMPLE_INTERVAL_SEC))

    def observe(self, timestamp, face, feature):
        if face is None:
            self.reset()
            return
        if (self.reference_box is None or timestamp - self.last_seen > MAX_FRAME_GAP_SEC
                or not steady_position(face, self.reference_box)):
            self.reset()
            self.reference_box = face[:4].copy()
            self.steady_since = timestamp
        self.last_seen = timestamp
        if feature is not None and self.can_sample(timestamp):
            self.features.append(feature)
            self.last_sample = timestamp


def capture_embedding(stream_url, preview):
    detector = make_detector(score_threshold=0.5)
    recognizer = make_recognizer()
    capture = EnrollmentCapture()
    connection = None
    placement = "CENTER YOUR FACE"

    def analyze(image, sample_due):
        face, guidance = face_in_guide(detect_faces(detector, image), image.shape)
        feature = extract_embedding(recognizer, image, face) if face is not None and sample_due else None
        return face, guidance, feature

    with CameraStream(stream_url) as camera, InferenceScheduler(analyze) as inference:
        while len(capture.features) < SAMPLES:
            snapshot = camera.snapshot()
            fresh_frame = snapshot.fresh_frame
            current_connection = None if fresh_frame is None else fresh_frame.connection
            if current_connection != connection:
                capture.reset()
                placement = "CENTER YOUR FACE"
                connection = current_connection

            result = inference.poll(fresh_frame)
            if result is not None:
                analyzed_frame, (face, placement, feature) = result
                capture.observe(analyzed_frame.received_at, face, feature)

            count = len(capture.features)
            if fresh_frame is not None and count < SAMPLES:
                inference.submit(fresh_frame, sample_due=capture.can_sample(fresh_frame.received_at))

            if snapshot.status:
                status = snapshot.status
            elif placement:
                status = placement
            else:
                if capture.remaining > 0:
                    status = f"HOLD STILL {max(0.1, capture.remaining):.1f}s"
                else:
                    status = "CAPTURING - HOLD STILL" if count < SAMPLES else "COMPLETE"

            if not preview(snapshot, status, guide=GUIDE, count=count):
                return None
    return np.mean(np.stack(capture.features), axis=0)
