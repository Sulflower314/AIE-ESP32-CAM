"""PC camera preview and SFace feature extraction for Level 4."""

import argparse
from dataclasses import dataclass
from importlib import import_module
from ipaddress import IPv4Address
import socket
from struct import Struct
from time import monotonic, sleep

import cv2
import numpy as np

from shared.pc.face_models import (
    detect_faces, extract_embedding, make_detector, make_recognizer, normalize_embedding,
)
from shared.pc.control_protocol import KEEPALIVE_SECONDS
from shared.pc.live_camera import MAX_BOX_AGE_SEC, CameraStream, InferenceScheduler, board_stream

from .registry import RegistrySync, match_user

enroll = import_module("level3-face-access.enroll")
level3 = import_module("level3-face-access.run")
CONTROL_PORT = 8889
HEADER = Struct("!4sI")
STATUS = Struct("!4sIIBBB")
IDLE, RECOGNIZE, CAPTURE = range(3)
QUERY_INTERVAL = 0.25
LINK_TIMEOUT = 1.25
INFERENCE_INTERVAL = 0.15
WINDOW = "AIE Level 4 - Face Access"


@dataclass(frozen=True)
class BoardState:
    epoch: int
    revision: int
    mode: int
    face_status: int
    user_id: int

class BoardLink:
    def __init__(self, peer):
        self.peer = peer
        self.state = None
        self.last_reply = float("-inf")
        self.next_query = 0.0

    def send(self, packet):
        try:
            self.peer.send(packet)
        except OSError:
            pass  # The board times out and closes the door after a disconnect.

    def poll(self, now):
        if now >= self.next_query:
            self.send(b"L4Q2")
            self.next_query = now + QUERY_INTERVAL
        for _ in range(8):
            try:
                packet = self.peer.recv(STATUS.size + 1)
            except OSError:
                break
            if len(packet) != STATUS.size:
                continue
            tag, epoch, revision, mode, face_status, user_id = STATUS.unpack(packet)
            if tag == b"L4S2" and mode in (IDLE, RECOGNIZE, CAPTURE) and face_status < 4:
                self.state = BoardState(epoch, revision, mode, face_status, user_id)
                self.last_reply = now
        return self.state if now - self.last_reply < LINK_TIMEOUT else None

    def report(self, tag, state, payload=b""):
        self.send(HEADER.pack(tag, state.epoch) + payload)


class RecognitionReports:
    def __init__(self):
        self.user_id = None
        self.last_check = self.last_report = float("-inf")
        self.result_started = self.clear_started = None

    def no_face(self, now, state, *, force_clear=False):
        if self.clear_started is None and (self.user_id is not None or state.face_status or force_clear):
            self.clear_started = now
            self.last_report = float("-inf")
        self.user_id = self.result_started = None
        self.last_check = float("-inf")

    def observe_board(self, link, state):
        if self.clear_started is not None and link.last_reply > self.clear_started and state.face_status == 0:
            self.clear_started = None

    def send_clear_if_due(self, now, link, state):
        if self.clear_started is not None and now - self.last_report >= KEEPALIVE_SECONDS:
            link.report(b"L4N2", state)
            self.last_report = now

    def confirmed(self, link, state):
        if self.result_started is None or link.last_reply <= self.result_started:
            return False
        if self.user_id == 0:
            return state.face_status == 1
        return state.face_status in (2, 3) and state.user_id == self.user_id

    def single_face(self, now, link, state, feature, templates):
        # Wait for the board to forget the previous visitor before reporting a new one.
        if self.clear_started is not None:
            return
        if feature is not None:
            user_id = match_user(feature, templates)
            if self.user_id != user_id:
                self.result_started = now
            self.user_id = user_id
            self.last_check = now
            link.report(b"L4R2", state, bytes((self.user_id,)))
        elif self.user_id is not None and now - self.last_report >= KEEPALIVE_SECONDS:
            if not self.confirmed(link, state):
                self.last_check = float("-inf")
                return
            link.report(b"L4K2", state)
        else:
            return
        self.last_report = now


def probe_board(host):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
        peer.connect((host, CONTROL_PORT))
        peer.setblocking(False)
        link = BoardLink(peer)
        until = monotonic() + 1.5
        while monotonic() < until:
            if link.poll(monotonic()) is not None:
                return True
            sleep(0.04)
    return False


def preview_state(state, ready, guidance):
    if state is None:
        return "WAITING FOR LEVEL 4 BOARD", "", None
    if not ready:
        return "SYNCING USERS", "", None
    if state.mode == IDLE:
        return "OLED MENU", "", None
    if state.mode == CAPTURE:
        return guidance or "CENTER YOUR FACE", "", enroll.GUIDE
    if guidance:
        return guidance, "", None
    outcome = ("NO FACE", "UNREGISTERED", "REGISTERED / NO ACCESS", "AUTHORIZED")[state.face_status]
    name = f"U{state.user_id:02d}" if state.face_status in (2, 3) else ""
    return outcome, name, None


def show_preview(snapshot, state, frame, face, *, name="", guide=None, count=0):
    preview_frame = snapshot.fresh_frame
    image = preview_frame.image if preview_frame else None
    if image is None:
        canvas = np.zeros((480, 640, 3), dtype=np.uint8)
    else:
        height, width = image.shape[:2]
        canvas = cv2.resize(image, (640, 480))
        if guide:
            left, top, right, bottom = guide
            cv2.rectangle(canvas, (int(640 * left), int(480 * top)),
                          (int(640 * right), int(480 * bottom)), (170, 210, 60), 2)
        if (face is not None and frame is not None and frame.connection == preview_frame.connection
                and 0 <= preview_frame.received_at - frame.received_at <= MAX_BOX_AGE_SEC):
            x, y, w, h = face[:4]
            cv2.rectangle(canvas, (int(x * 640 / width), int(y * 480 / height)),
                          (int((x + w) * 640 / width), int((y + h) * 480 / height)), (60, 220, 150), 2)

    title = "ENROLLMENT" if guide else f"{name} {state}".strip()
    detail = snapshot.status or (f"{count}/{enroll.SAMPLES}  {state}" if guide else "ESC TO EXIT")
    cv2.rectangle(canvas, (0, 0), (640, 35), (20, 20, 20), -1)
    cv2.rectangle(canvas, (0, 445), (640, 480), (20, 20, 20), -1)
    cv2.putText(canvas, title, (12, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
    cv2.putText(canvas, detail, (12, 469), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
    cv2.imshow(WINDOW, canvas)
    if cv2.waitKey(10) & 0xFF == 27:
        return False
    try:
        return cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) >= 1
    except cv2.error:
        return False


def run(host, url, preview, on_registry=None):
    detector = make_detector(score_threshold=0.5)
    recognizer = make_recognizer()
    capture = enroll.EnrollmentCapture()

    def analyze(image, session, sample_due):
        _, mode, _ = session
        faces = detect_faces(detector, image)
        if mode == CAPTURE:
            face, guidance = enroll.face_in_guide(faces, image.shape)
            if face is not None and sample_due:
                guidance = enroll.face_quality_hint(image, face)
        elif faces is not None and len(faces) > 1:
            face, guidance = None, "ONE FACE AT A TIME"
        else:
            face = faces[0] if faces is not None and len(faces) and faces[0, 2] >= level3.MIN_FACE_WIDTH else None
            guidance = "" if face is not None else "NO FACE"
        feature = extract_embedding(recognizer, image, face) if face is not None and sample_due and not guidance else None
        return session, face, guidance, feature

    session = None
    state = frame = face = enrollment_report = None
    guidance = ""
    reports = RecognitionReports()
    next_inference = session_started = repeat_enrollment_at = 0.0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
        peer.connect((host, CONTROL_PORT))
        peer.setblocking(False)
        link = BoardLink(peer)
        with (CameraStream(url, read_timeout=3.0) as camera, InferenceScheduler(analyze) as inference,
              RegistrySync(url, on_registry) as registry):
            try:
                while True:
                    now = monotonic()
                    state = link.poll(now)
                    templates = registry.poll(state.revision if state is not None else None, now)
                    snapshot = camera.snapshot()
                    fresh = snapshot.fresh_frame
                    connection = fresh.connection if fresh else None
                    current = (state.epoch, state.mode, connection) if (
                        state is not None and templates is not None and state.mode != IDLE
                    ) else None
                    if current != session:
                        # Do not carry over samples or queued results across menu transitions or stream reconnects.
                        if session is None or current is None or session[:2] != current[:2]:
                            reports = RecognitionReports()
                        if state and state.mode == RECOGNIZE:
                            reports.no_face(now, state, force_clear=fresh is None)
                        session = current
                        session_started = now
                        capture.reset()
                        frame = face = enrollment_report = None
                        guidance = "CENTER YOUR FACE" if state and state.mode == CAPTURE else "NO FACE"
                    if state and state.mode == RECOGNIZE:
                        reports.observe_board(link, state)
                    result = inference.poll(fresh)
                    if (result is not None and session is not None and result[1][0] == session
                            and result[0].received_at >= session_started):
                        frame, (_, face, guidance, feature) = result
                        if state.mode == CAPTURE:
                            capture.observe(frame.received_at, face, feature)
                            if len(capture.features) == enroll.SAMPLES:
                                template = normalize_embedding(np.mean(np.stack(capture.features), axis=0))
                                enrollment_report = (
                                    (b"L4D2", b"") if match_user(template, templates)
                                    else (b"L4E2", template.astype("<f4", copy=False).tobytes())
                                )
                                repeat_enrollment_at = 0.0
                            elif not guidance:
                                guidance = "CAPTURING - HOLD STILL" if capture.remaining == 0 else "HOLD STILL"
                        elif face is None:
                            reports.no_face(now, state)
                        else:
                            reports.single_face(now, link, state, feature, templates)

                    if state and state.mode == RECOGNIZE:
                        reports.send_clear_if_due(now, link, state)

                    if enrollment_report is not None:
                        if now >= repeat_enrollment_at:
                            tag, payload = enrollment_report
                            link.report(tag, state, payload)
                            repeat_enrollment_at = now + QUERY_INTERVAL
                        guidance = "WAITING FOR BOARD TO SAVE"
                    elif session is not None and fresh and fresh.received_at >= session_started and now >= next_inference:
                        sample_due = (now - reports.last_check >= level3.RECHECK_SECONDS if state.mode == RECOGNIZE
                                      else capture.can_sample(fresh.received_at))
                        inference.submit(fresh, session=session, sample_due=sample_due)
                        next_inference = now + INFERENCE_INTERVAL

                    hint = guidance
                    if state and state.mode == RECOGNIZE and face is not None and not reports.confirmed(link, state):
                        hint = "RECOGNIZING"
                    display, name, guide = preview_state(state, templates is not None, hint)
                    if not preview(snapshot, display, frame, face, name=name, guide=guide,
                                   count=len(capture.features)):
                        break
            finally:
                if state and state.mode == RECOGNIZE:
                    now = monotonic()
                    reports.no_face(now, state)
                    reports.send_clear_if_due(now, link, state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address", nargs="?", type=IPv4Address)
    args = parser.parse_args()
    try:
        address = args.address or IPv4Address(input("ESP32-CAM IP on OLED [192.168.4.1]: ").strip() or "192.168.4.1")
        host, url = board_stream(str(address))
        cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
        try:
            run(host, url, show_preview)
        finally:
            cv2.destroyAllWindows()
    except (OSError, ValueError, cv2.error) as error:
        parser.exit(1, f"Level 4: {error}\n")


if __name__ == "__main__":
    main()
