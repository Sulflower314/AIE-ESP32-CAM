"""Level-3 enrollment: register a face into the LOCAL feature store.

The PC stores the feature in faces.json (git-ignored). The board no longer
holds identity data; it only receives the final decision at run time.

Usage:
  python enroll.py http://172.20.10.3/ 0 1 "Alice"

Args: <board_url> <user_id 0..7> <permission 1=allow 0=deny> <name>
"""
import sys
import time

import cv2
import numpy as np

import face_store
from face_lib import (PERM_ALLOW, PERM_DENY,
                      extract_feature_vec, make_detector, make_recognizer)

SAMPLES = 8
MIN_FACE_W = 40


def main():
    if len(sys.argv) < 5:
        print("Usage: python enroll.py <board_url> <user_id 0..7> "
              "<permission 1=allow/0=deny> <name>")
        sys.exit(1)

    base = sys.argv[1].rstrip("/")
    stream_url = base + "/stream"
    try:
        user_id = int(sys.argv[2])
        permission = int(sys.argv[3])
    except ValueError:
        print("ERROR: user_id and permission must be numbers.")
        sys.exit(1)
    name = " ".join(sys.argv[4:])

    if not 0 <= user_id <= 7:
        print("ERROR: user_id must be 0..7.")
        sys.exit(1)
    if permission not in (PERM_ALLOW, PERM_DENY):
        print("ERROR: permission must be 1 (allow) or 0 (deny).")
        sys.exit(1)

    print(f"Store  : {face_store.STORE_PATH}")
    print(f"User   : id={user_id} name={name} "
          f"permission={'ALLOW' if permission else 'DENY'}")
    print(f"Opening stream {stream_url} ...", flush=True)

    det = make_detector()
    rec = make_recognizer()
    cap = cv2.VideoCapture(stream_url)
    if not cap.isOpened():
        print("ERROR: cannot open stream. Check board IP and WiFi.")
        sys.exit(1)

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
                vec = extract_feature_vec(rec, frame, face)
                features.append(vec)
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

    # Average all samples, then normalise once. Same normalisation is used
    # at recognition time, so the cosine comparison is consistent.
    avg = np.mean(np.stack(features), axis=0)
    avg /= (np.linalg.norm(avg) + 1e-9)
    face_store.put(user_id, name, permission, avg)

    users = face_store.load()
    print(f"ENROLLED OK: {name} (id={user_id}, "
          f"{'ALLOW' if permission else 'DENY'})", flush=True)
    print(f"Total users in local store: {len(users)} "
          f"([{', '.join(str(u['id']) for u in users)}])", flush=True)


if __name__ == "__main__":
    main()
