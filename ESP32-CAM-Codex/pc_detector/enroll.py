"""Level-3 user enrollment: register a person's face into the board's NVS.

Usage:
  python enroll.py http://172.20.10.3/ 0 1 "Alice"

Args: <board_url> <user_id 0..7> <permission 1=allow 0=deny> <name>
Collects several good frames, averages features, sends them to the board.
"""
import sys
import time
from urllib.parse import urlparse

import cv2
import numpy as np

from face_lib import (PERM_ALLOW, PERM_DENY, UDP_PORT, build_enroll,
                      extract_feature, make_detector, make_recognizer,
                      REPLY_TEXT, send_and_wait, udp_socket)

SAMPLES = 8             # number of frames to average (better stability)
MIN_FACE_W = 40         # QQVGA stream gives small faces; 80 was too strict


def main():
    if len(sys.argv) < 5:
        print("Usage: python enroll.py <board_url> <user_id 0..7> "
              "<permission 1=allow/0=deny> <name>")
        sys.exit(1)

    base = sys.argv[1].rstrip("/")
    stream_url = base + "/stream"
    board_host = urlparse(base).hostname or "192.168.4.1"
    board = (board_host, UDP_PORT)

    try:
        user_id = int(sys.argv[2])
        permission = int(sys.argv[3])
    except ValueError:
        print("ERROR: user_id and permission must be numbers.")
        sys.exit(1)
    name = " ".join(sys.argv[4:])

    if not 0 <= user_id <= 7:
        print("ERROR: user_id must be 0..7 (8 users max).")
        sys.exit(1)
    if permission not in (PERM_ALLOW, PERM_DENY):
        print("ERROR: permission must be 1 (allow) or 0 (deny).")
        sys.exit(1)

    print(f"Board   : {board_host}:{UDP_PORT}")
    print(f"User    : id={user_id} name={name} "
          f"permission={'ALLOW' if permission else 'DENY'}")
    print(f"Opening stream {stream_url} ...", flush=True)

    det = make_detector()
    rec = make_recognizer()
    cap = cv2.VideoCapture(stream_url)
    if not cap.isOpened():
        print("ERROR: cannot open stream. Check board IP and WiFi.")
        sys.exit(1)

    sock = udp_socket()
    features = []

    print("Look at the camera, straight face, good light.", flush=True)
    print(f"Collecting {SAMPLES} samples - press q to abort.", flush=True)

    try:
        while len(features) < SAMPLES:
            ok, frame = cap.read()
            if not ok or frame is None:
                print("Stream disconnected.", flush=True)
                time.sleep(0.3)
                continue

            h, w = frame.shape[:2]
            det.setInputSize((w, h))
            _, faces = det.detect(frame)
            face = faces[0] if faces is not None and len(faces) > 0 else None

            show = frame.copy()
            if face is not None and face[2] >= MIN_FACE_W:
                x, y, fw, fh = face[:4].astype(int)
                cv2.rectangle(show, (x, y), (x + fw, y + fh), (0, 255, 0), 2)
                feat = extract_feature(rec, frame, face)
                features.append(np.frombuffer(feat, dtype="<f4"))
                cv2.putText(show, f"sample {len(features)}/{SAMPLES}",
                            (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                            (0, 255, 0), 2)
            else:
                cv2.putText(show, "NO FACE / TOO FAR", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                            (0, 0, 255), 2)

            show = cv2.resize(show, None, fx=3, fy=3,
                              interpolation=cv2.INTER_NEAREST)
            cv2.imshow("Enroll - press q to abort", show)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                print("Aborted by user.", flush=True)
                return
    finally:
        cap.release()
        cv2.destroyAllWindows()

    if len(features) < 3:
        print("ERROR: not enough good samples. Try again with better light.")
        sys.exit(1)

    # Average then L2-normalise (cosine comparison on the board).
    avg = np.mean(np.stack(features), axis=0)
    avg /= (np.linalg.norm(avg) + 1e-9)
    feat_bytes = avg.astype("<f4").tobytes()

    payload = build_enroll(user_id, permission, name, feat_bytes)
    reply = send_and_wait(sock, board, payload, timeout=2.0)
    sock.close()

    if reply == b"K":
        print(f"ENROLLED OK: {name} (id={user_id}, "
              f"{'ALLOW' if permission else 'DENY'})", flush=True)
    else:
        print(f"Enroll FAILED. Board reply: {REPLY_TEXT.get(reply, reply)}",
              flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
