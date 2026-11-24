"""Level-3 access control: PC detects AND identifies; board only executes.

Flow: MJPEG stream -> YuNet detect -> SFace feature -> local cosine match
      -> send one byte (A/D/U/K/N) to the board -> board opens only for A.

Identity data lives in pc_detector/faces.json (git-ignored), never on the
board and never in git. The board has no feature database.

Usage:
  python access.py http://172.20.10.3/
"""
import sys
import time
from urllib.parse import urlparse

import cv2

import face_store
from face_lib import (UDP_PORT, extract_feature_vec, make_detector,
                      make_recognizer, REPLY_TEXT, udp_socket)

MIN_FACE_W = 40
KEEPALIVE_SEC = 0.5
RECHECK_SEC = 3.0


def main():
    base = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://192.168.4.1"
    stream_url = base + "/stream"
    board_host = urlparse(base).hostname or "192.168.4.1"
    board = (board_host, UDP_PORT)

    print(f"Board  : {board_host}:{UDP_PORT}", flush=True)
    print(f"Store  : {face_store.STORE_PATH} "
          f"({len(face_store.load())} users)", flush=True)
    print(f"Stream : {stream_url}", flush=True)
    print("Press 'q' in the video window to quit.\n", flush=True)

    det = make_detector()
    rec = make_recognizer()
    cap = cv2.VideoCapture(stream_url)
    if not cap.isOpened():
        print("ERROR: cannot open stream. Check board IP and WiFi.")
        sys.exit(1)

    sock = udp_socket()
    face_visible = False
    last_check = 0.0
    last_keepalive = 0.0
    last_code = b""
    last_sim = 0.0
    frames = 0
    heartbeat = time.time()

    def decide(frame, face):
        """Extract a normalised feature and match locally; send only result."""
        nonlocal last_code, last_sim
        vec = extract_feature_vec(rec, frame, face)
        code, _name, sim = face_store.match(vec)
        last_code, last_sim = code, sim
        sock.sendto(code, board)         # board just opens/keeps closed
        print(f"[{time.strftime('%H:%M:%S')}] match {_name or '-'} "
              f"sim={sim:.3f} -> {REPLY_TEXT.get(code, code)}", flush=True)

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
                    decide(frame, face)          # new face: full check now
                    face_visible = True
                    last_check = now
                    last_keepalive = now
                elif now - last_check >= RECHECK_SEC:
                    decide(frame, face)          # periodic recheck
                    last_check = now
                    last_keepalive = now
                elif now - last_keepalive >= KEEPALIVE_SEC:
                    sock.sendto(b"K", board)     # face still here, don't close
                    last_keepalive = now
            else:
                if face_visible:
                    sock.sendto(b"N", board)     # face gone -> close now
                    face_visible = False
                    last_code = b""

            if face_ok:
                label = f"{REPLY_TEXT.get(last_code, 'SCANNING')} {last_sim:.2f}"
            else:
                label = "NO FACE"
            color = ((0, 200, 0) if last_code == b"A" else
                     (0, 0, 220) if last_code in (b"D", b"U") else (255, 255, 0))
            cv2.putText(frame, label, (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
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
    main()
