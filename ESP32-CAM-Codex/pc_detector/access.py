"""Level-3: PC-side face detection + feature extraction driving the door.

Flow: MJPEG stream -> YuNet detect -> SFace feature -> UDP 'I' to board
      -> board matches against NVS, replies A (authorized) / D (denied) /
         U (unknown) -> board opens door only for A.

The board keeps the identity database and makes the access decision.
This PC script stores no identity data.

Usage:
  python access.py http://172.20.10.3/
"""
import sys
import time
from urllib.parse import urlparse

import cv2

from face_lib import (UDP_PORT, build_identify, extract_feature,
                      make_detector, make_recognizer, REPLY_TEXT,
                      udp_socket)

MIN_FACE_W = 40         # QQVGA stream: faces are small; 80 was too strict

# Two-stage detection (cheap first, expensive only when needed):
#   Stage 1: YuNet face detection every frame (~1ms, no network).
#   Stage 2: SFace feature + UDP match only on state change, then rarely.
KEEPALIVE_SEC = 0.5     # send 1-byte 'K' this often while a face is visible
REVERIFY_SEC = 3.0      # re-run full identity check this often (catch swaps)


def main():
    base = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://192.168.4.1"
    stream_url = base + "/stream"
    board_host = urlparse(base).hostname or "192.168.4.1"
    board = (board_host, UDP_PORT)

    print(f"Board  : {board_host}:{UDP_PORT}", flush=True)
    print(f"Stream : {stream_url}", flush=True)
    print("Press 'q' in the video window to quit.\n", flush=True)

    det = make_detector()
    rec = make_recognizer()
    cap = cv2.VideoCapture(stream_url)
    if not cap.isOpened():
        print("ERROR: cannot open stream. Check board IP and WiFi.")
        sys.exit(1)

    sock = udp_socket()
    last_reply = b""
    frames = 0
    heartbeat = time.time()

    # Two-stage state machine:
    #   no face -> face  : full identify ONCE (SFace + UDP 'I'), start keepalive
    #   face persists    : 1-byte 'K' keepalive; re-identify every REVERIFY_SEC
    #   face -> no face  : send 'N' once so the board closes immediately
    face_visible = False
    last_verify = 0.0
    last_keepalive = 0.0

    def identify(frame, face):
        """Stage 2: extract feature and ask the board to decide access."""
        feat = extract_feature(rec, frame, face)
        sock.sendto(build_identify(feat), board)
        sock.settimeout(0.3)
        try:
            data, _ = sock.recvfrom(64)
            return data[:1]
        except socket.timeout:
            return None

    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                print("Stream disconnected, retrying...", flush=True)
                time.sleep(0.5)
                cap.release()
                cap = cv2.VideoCapture(stream_url)
                continue

            frames += 1
            now = time.time()
            if now - heartbeat >= 3.0:
                print(f"[{time.strftime('%H:%M:%S')}] frames={frames} streaming OK",
                      flush=True)
                heartbeat = now

            h, w = frame.shape[:2]
            det.setInputSize((w, h))
            _, faces = det.detect(frame)
            face = faces[0] if faces is not None and len(faces) > 0 else None
            face_ok = face is not None and face[2] >= MIN_FACE_W

            if face_ok:
                x, y, fw, fh = face[:4].astype(int)
                cv2.rectangle(frame, (x, y), (x + fw, y + fh), (0, 255, 0), 2)

                if not face_visible:
                    # Stage 2 on transition: new face appeared, verify now.
                    reply = identify(frame, face)
                    if reply:
                        last_reply = reply
                    face_visible = True
                    last_verify = now
                    last_keepalive = now
                    print(f"[{time.strftime('%H:%M:%S')}] face appeared -> "
                          f"identify: {REPLY_TEXT.get(reply, reply)}", flush=True)
                elif now - last_verify >= REVERIFY_SEC:
                    # Same face for a while: re-check in case person swapped.
                    reply = identify(frame, face)
                    if reply:
                        last_reply = reply
                    last_verify = now
                    last_keepalive = now
                elif now - last_keepalive >= KEEPALIVE_SEC:
                    # Cheap 1-byte keepalive: keep door from auto-closing,
                    # but never triggers opening (that is 'I' only).
                    sock.sendto(b"K", board)
                    last_keepalive = now
            else:
                if face_visible:
                    # Face gone: tell the board to close right away.
                    sock.sendto(b"N", board)
                    face_visible = False
                    last_reply = b""

            label = REPLY_TEXT.get(last_reply,
                                   "SCANNING..." if face_ok else "NO FACE")
            color = ((0, 200, 0) if last_reply == b"A" else
                     (0, 0, 220) if last_reply in (b"D", b"U") else (255, 255, 0))
            cv2.putText(frame, label, (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.85, color, 2)
            view = cv2.resize(frame, None, fx=3, fy=3,
                              interpolation=cv2.INTER_NEAREST)
            cv2.imshow("ESP32-CAM access control", view)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        sock.close()
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    import socket
    main()
