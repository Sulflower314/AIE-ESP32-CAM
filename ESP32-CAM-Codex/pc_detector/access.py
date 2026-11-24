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

SEND_INTERVAL = 0.35     # min seconds between feature sends (keepalive)
MIN_FACE_W = 40       # QQVGA stream: faces are small; 80 was too strict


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
    last_send = 0.0
    last_reply = b""
    frames = 0
    heartbeat = time.time()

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

            if face is not None and face[2] >= MIN_FACE_W:
                x, y, fw, fh = face[:4].astype(int)
                cv2.rectangle(frame, (x, y), (x + fw, y + fh), (0, 255, 0), 2)

                if now - last_send >= SEND_INTERVAL:
                    feat = extract_feature(rec, frame, face)
                    sock.sendto(build_identify(feat), board)
                    last_send = now
                    sock.settimeout(0.25)
                    try:
                        data, _ = sock.recvfrom(64)
                        last_reply = data[:1]
                    except socket.timeout:
                        pass
            else:
                last_reply = b""

            face_ok = face is not None and len(face) > 0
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
