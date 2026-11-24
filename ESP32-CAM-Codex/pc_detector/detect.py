"""Level 2: PC-side face detection driving the ESP32-CAM door.

Flow: pull MJPEG stream -> YuNet face detection -> person/nobody state
      -> send UDP datagram "P" / "N" to the board (port 8888).
The board shows Chinese on OLED and opens/closes the servo.

UDP is used instead of HTTP because the MJPEG stream occupies the board's
single HTTP server task, so HTTP control requests cannot get through while
the stream is active.

Usage:
  python detect.py http://192.168.x.x/
The board IP is printed on serial as "WiFi connected, IP: xxx".
"""
import os
import socket
import sys
import time
from urllib.parse import urlparse

import cv2

MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "models", "face_detection_yunet_2023mar.onnx")
BASE_URL = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://192.168.4.1"
STREAM_URL = BASE_URL + "/stream"
CONTROL_UDP_PORT = 8888

# Get the host IP from the URL for UDP targeting
parsed = urlparse(BASE_URL)
BOARD_HOST = parsed.hostname or "192.168.4.1"

# Consecutive frames before declaring person / nobody (debounce)
PERSON_FRAMES = 3
NOBODY_FRAMES = 8
# Re-send state this often while a person is visible (keepalive)
KEEPALIVE_SEC = 0.5


def main():
    print(f"Board    : {BOARD_HOST}  (UDP port {CONTROL_UDP_PORT})", flush=True)
    print(f"Stream   : {STREAM_URL}", flush=True)
    print("Opening stream...", flush=True)
    print("Press 'q' in the video window to quit.\n", flush=True)

    detector = cv2.FaceDetectorYN.create(MODEL, "", (320, 240),
                                         score_threshold=0.6,
                                         nms_threshold=0.3,
                                         top_k=5000)
    detector.setInputSize((320, 240))

    cap = cv2.VideoCapture(STREAM_URL)
    if not cap.isOpened():
        print("ERROR: cannot open stream. Check board IP and network.")
        return

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    target = (BOARD_HOST, CONTROL_UDP_PORT)

    person_count = 0
    nobody_count = 0
    reported = None          # True=person, False=nobody
    last_send = 0.0
    frame_count = 0
    last_heartbeat = time.time()

    def send_state(is_person, force=False):
        nonlocal last_send
        now = time.time()
        if not force and (now - last_send) < KEEPALIVE_SEC:
            return False
        msg = b"P" if is_person else b"N"
        try:
            sock.sendto(msg, target)
            label = "P (person)" if is_person else "N (nobody)"
            print(f"[{time.strftime('%H:%M:%S')}] UDP {label} -> OK", flush=True)
            last_send = now
            return True
        except Exception as e:
            print(f"[{time.strftime('%H:%M:%S')}] UDP send FAILED: {e}", flush=True)
            return False

    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                print("Stream disconnected or no frame, retrying...", flush=True)
                time.sleep(0.5)
                cap.release()
                cap = cv2.VideoCapture(STREAM_URL)
                continue

            frame_count += 1
            now = time.time()
            if now - last_heartbeat >= 3.0:
                print(f"[{time.strftime('%H:%M:%S')}] frames={frame_count} "
                      f"streaming OK", flush=True)
                last_heartbeat = now

            h, w = frame.shape[:2]
            detector.setInputSize((w, h))
            _, faces = detector.detect(frame)

            has_face = faces is not None and len(faces) > 0

            if has_face:
                person_count += 1
                nobody_count = 0
            else:
                nobody_count += 1
                person_count = 0

            if has_face:
                for face in faces:
                    x, y, fw, fh = face[:4].astype(int)
                    cv2.rectangle(frame, (x, y), (x + fw, y + fh), (0, 0, 255), 2)

            cv2.putText(frame, f"Faces: {len(faces) if has_face else 0}", (10, 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.imshow("ESP32-CAM face detection", frame)

            if person_count >= PERSON_FRAMES and reported is not True:
                if send_state(True, force=True):
                    reported = True
            elif nobody_count >= NOBODY_FRAMES and reported is not False:
                if send_state(False, force=True):
                    reported = False
            elif reported is not None:
                send_state(reported)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        sock.close()
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
