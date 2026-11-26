"""Run the Level 2 visitor detection demo."""

import socket
from time import monotonic

from shared.pc.control_protocol import CONTROL_PORT, FACE_PRESENT, KEEPALIVE_SECONDS, NO_FACE
from shared.pc.face_models import detect_faces, make_detector
from shared.pc.live_camera import CameraStream, InferenceScheduler

PRESENT_FRAMES = 3
ABSENT_FRAMES = 8


class PresenceSession:
    def __init__(self):
        self.reported = None
        self.present_frames = 0
        self.absent_frames = 0
        self.last_sent = 0.0

    def observe(self, has_face, now):
        self.present_frames = self.present_frames + 1 if has_face else 0
        self.absent_frames = 0 if has_face else self.absent_frames + 1
        previous = self.reported
        if self.present_frames >= PRESENT_FRAMES:
            self.reported = True
        elif self.absent_frames >= ABSENT_FRAMES:
            self.reported = False
        if previous != self.reported or (
            self.reported is True and now - self.last_sent >= KEEPALIVE_SECONDS
        ):
            self.last_sent = now
            return FACE_PRESENT if self.reported else NO_FACE
        return None

    def reset(self):
        was_present = self.reported is True
        self.__init__()
        return NO_FACE if was_present else None


def run(host, stream_url, preview):
    board = (host, CONTROL_PORT)
    detector = make_detector(score_threshold=0.6)
    session = PresenceSession()
    connection = None
    analyzed_frame = face = None

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
        try:
            with CameraStream(stream_url) as camera, InferenceScheduler(
                lambda image: detect_faces(detector, image)
            ) as inference:
                while True:
                    snapshot = camera.snapshot()
                    fresh_frame = snapshot.fresh_frame
                    current_connection = None if fresh_frame is None else fresh_frame.connection
                    packet = None
                    if current_connection != connection:
                        packet = session.reset()
                        connection = current_connection
                        analyzed_frame = face = None

                    result = inference.poll(fresh_frame)
                    if result is not None:
                        analyzed_frame, faces = result
                        face = None if faces is None or len(faces) == 0 else faces[0]
                        packet = session.observe(face is not None, monotonic()) or packet
                    if packet is not None:
                        sender.sendto(packet, board)
                    inference.submit(fresh_frame)

                    state = {None: "SCANNING", True: "FACE PRESENT", False: "NO FACE"}[session.reported]
                    if not preview(snapshot, state, analyzed_frame, face):
                        break
        finally:
            try:
                sender.sendto(NO_FACE, board)
            except OSError:
                pass  # The firmware closes on its own timeout.
