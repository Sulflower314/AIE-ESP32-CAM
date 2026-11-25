"""Run the Level 3 identity access demo."""

import socket
from time import monotonic

from .face_store import AccessOutcome, AccessResult
from .oled_name import name_bitmap
from shared.pc.control_protocol import CONTROL_PORT, KEEPALIVE, KEEPALIVE_SECONDS, NO_FACE
from shared.pc.face_models import detect_faces, extract_embedding, make_detector, make_recognizer
from shared.pc.live_camera import CameraStream, InferenceScheduler

MIN_FACE_WIDTH = 40
RECHECK_SECONDS = 3.0


def encode_access_result(decision):
    if decision.outcome == AccessOutcome.UNKNOWN:
        return b"U"
    code = b"A" if decision.outcome == AccessOutcome.AUTHORIZED else b"D"
    return code + name_bitmap(decision.name)


class AccessSession:
    def __init__(self):
        self.face_visible = False
        self.last_result = None
        self.last_check = 0.0
        self.last_sent = 0.0

    def reset(self):
        was_visible = self.face_visible
        self.__init__()
        return NO_FACE if was_visible else None

    def needs_identity(self, now):
        return self.last_result is None or now - self.last_check >= RECHECK_SECONDS

    def observe(self, face, decision, now):
        if face is None:
            return self.reset()
        self.face_visible = True
        if decision is not None:
            self.last_result = decision
            self.last_check = self.last_sent = now
            return encode_access_result(decision)
        if self.last_result is not None and now - self.last_sent >= KEEPALIVE_SECONDS:
            self.last_sent = now
            return KEEPALIVE
        return None


def run(host, stream_url, store, preview):
    board = (host, CONTROL_PORT)
    detector = make_detector(score_threshold=0.5)
    recognizer = make_recognizer()
    store.users()

    def analyze(image, check_identity):
        faces = detect_faces(detector, image)
        if faces is None or len(faces) == 0 or faces[0, 2] < MIN_FACE_WIDTH:
            return None, None
        face = faces[0]
        if not check_identity:
            return face, None
        try:
            return face, store.match(extract_embedding(recognizer, image, face))
        except (OSError, ValueError) as error:
            print(f"Unable to match identity: {error}", flush=True)
            return face, AccessResult(AccessOutcome.UNKNOWN, "", 0.0)

    session = AccessSession()
    connection = None
    analyzed_frame = face = None

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
        try:
            with CameraStream(stream_url) as camera, InferenceScheduler(analyze) as inference:
                while True:
                    snapshot = camera.snapshot()
                    fresh_frame = snapshot.fresh_frame
                    current_connection = None if fresh_frame is None else fresh_frame.connection
                    packet = None
                    if current_connection != connection:
                        packet = session.reset()
                        analyzed_frame = face = None
                        connection = current_connection

                    now = monotonic()
                    result = inference.poll(fresh_frame)
                    if result is not None:
                        analyzed_frame, (face, decision) = result
                        packet = session.observe(face, decision, now) or packet
                    if packet is not None:
                        sender.sendto(packet, board)
                    inference.submit(fresh_frame, check_identity=session.needs_identity(now))

                    decision = session.last_result
                    if decision is not None:
                        state = decision.outcome.value
                    else:
                        state = "SCANNING" if analyzed_frame is None or face is not None else "NO FACE"
                    if not preview(snapshot, state, analyzed_frame, face, name=decision.name if decision else ""):
                        break
        finally:
            try:
                sender.sendto(NO_FACE, board)
            except OSError:
                pass  # The firmware closes on its own timeout.
