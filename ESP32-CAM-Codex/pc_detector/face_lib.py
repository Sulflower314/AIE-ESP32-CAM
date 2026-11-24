"""Shared library for level-3 face access control.

Face pipeline: YuNet detects face -> SFace extracts 128-dim float feature.
Transport: UDP port 8888 to the ESP32-CAM board (same port as level 2).

Level-3 protocol: the PC does detection AND comparison locally; the board
only receives a one-byte decision over UDP port 8888:
  A = authorized -> open door
  D = registered but denied -> keep closed
  U = unregistered -> keep closed
  K = keepalive (face still visible) -> do not auto-close, never opens
  N = nobody -> close now
Level-2 legacy: P (presence, opens) / N (nobody). Kept for the old script.
"""
import os
import socket
import struct

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DET = os.path.join(HERE, "models", "face_detection_yunet_2023mar.onnx")
MODEL_REC = os.path.join(HERE, "models", "face_recognition_sface_2021dec.onnx")

UDP_PORT = 8888
FEAT_DIM = 128
FEAT_BYTES = FEAT_DIM * 4          # 512
PERM_ALLOW = 1
PERM_DENY = 0

REPLY_TEXT = {
    b"K": "OK",
    b"A": "AUTHORIZED",
    b"D": "REGISTERED / NO ACCESS",
    b"U": "UNREGISTERED",
}


def make_detector():
    det = cv2.FaceDetectorYN.create(MODEL_DET, "", (320, 240),
                                    score_threshold=0.5,
                                    nms_threshold=0.3, top_k=5000)
    det.setInputSize((320, 240))
    return det


def make_recognizer():
    return cv2.FaceRecognizerSF.create(MODEL_REC, "")


def extract_feature(recognizer, frame, face):
    """Align face and return 128-dim float32 feature bytes (little-endian)."""
    aligned = recognizer.alignCrop(frame, face)
    feat = recognizer.feature(aligned)          # np.ndarray (128, 1) float32
    return feat.astype("<f4").tobytes()


def extract_feature_vec(recognizer, frame, face):
    """Return L2-normalised 128-dim float32 vector for cosine comparison."""
    import numpy as np
    raw = extract_feature(recognizer, frame, face)
    vec = np.frombuffer(raw, dtype="<f4").astype(np.float32).copy()
    vec /= (np.linalg.norm(vec) + 1e-9)
    return vec


def udp_socket(timeout=1.0):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    return s


def send_and_wait(sock, board, payload, timeout=1.0):
    """Send a UDP payload, return the first reply code (1 byte) or None."""
    sock.sendto(payload, board)
    sock.settimeout(timeout)
    try:
        data, _ = sock.recvfrom(64)
        return data[:1]
    except socket.timeout:
        return None


def build_enroll(user_id, permission, name, feat_bytes):
    name_b = name.encode("utf-8")[:31]
    return b"E" + struct.pack("<BBB", user_id, permission, len(name_b)) + name_b + feat_bytes


def build_identify(feat_bytes):
    return b"I" + feat_bytes
