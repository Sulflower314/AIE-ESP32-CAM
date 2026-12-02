import unittest
from contextlib import nullcontext
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from shared.pc.live_camera import CameraFrame, StreamSnapshot

level4 = import_module("level4-face-management.run")
BoardUser = import_module("level4-face-management.registry").BoardUser


class InlineInference:
    """Deliver each frame's actual analysis on the following preview cycle."""

    def __init__(self, analyze):
        self.analyze = analyze
        self.result = None

    def submit(self, frame, **kwargs):
        self.result = frame, self.analyze(frame.image, **kwargs)

    def poll(self, latest):
        result, self.result = self.result, None
        return result


class Level4RecognitionTests(unittest.TestCase):
    def play(self, mode, frame_codes, *, drop_first_clear=False):
        face = np.array((70, 40, 48, 60), dtype=np.float32)
        features = np.eye(128, dtype=np.float32)
        users = {i: BoardUser(i == 1, features[i]) for i in (1, 2)} if mode == level4.RECOGNIZE else {}
        board = SimpleNamespace(face_status=0, user_id=0)
        reports, previews = [], []
        step = 0

        def poll(now):
            link.last_reply = now
            return level4.BoardState(1, 1, mode, board.face_status, board.user_id)

        def report(tag, state, payload=b""):
            reports.append((step, tag, payload))
            if tag == b"L4R2":
                board.user_id = payload[0]
                board.face_status = 3 if board.user_id == 1 else 2
            elif tag == b"L4N2":
                if drop_first_clear and sum(t == tag for _, t, _ in reports) == 1:
                    return
                board.face_status = board.user_id = 0

        def snapshot():
            code = frame_codes[step]
            image = np.full((150, 200, 3), code, dtype=np.uint8)
            if code in (1, 2):
                image[::3, ::3] = 200
            image[0, 0] = code
            frame = CameraFrame(step + 1, 1, step * 0.25, image)
            return StreamSnapshot(frame, frame)

        def detect(detector, image):
            return np.stack((face, face)) if image[0, 0, 0] == 3 else np.array([face])

        def extract(recognizer, image, box):
            self.assertIn(int(image[0, 0, 0]), (1, 2))
            return features[image[0, 0, 0]]

        def preview(snapshot, state, frame, face, *, name, count, guide):
            nonlocal step
            previews.append((state, name, count))
            step += 1
            return step < len(frame_codes)

        link = SimpleNamespace(last_reply=-1, poll=poll, report=report)
        with (patch.object(level4.socket, "socket"),
              patch.multiple(level4, make_detector=Mock(), make_recognizer=Mock(), detect_faces=detect,
                             extract_embedding=extract, monotonic=lambda: step * 0.25,
                             BoardLink=Mock(return_value=link),
                             CameraStream=Mock(return_value=nullcontext(SimpleNamespace(snapshot=snapshot))),
                             InferenceScheduler=lambda analyze: nullcontext(InlineInference(analyze)),
                             RegistrySync=Mock(return_value=nullcontext(Mock(poll=Mock(return_value=users)))))):
            level4.run("example.invalid", "", preview)
        return reports, previews

    def test_group_clears_previous_user_even_when_first_clear_is_lost(self):
        reports, previews = self.play(level4.RECOGNIZE, [1] * 3 + [3] * 4 + [2] * 4, drop_first_clear=True)
        self.assertEqual(previews[2][:2], ("AUTHORIZED", "U01"))
        self.assertEqual([item[:2] for item in previews[4:8]], [("ONE FACE AT A TIME", "")] * 4)
        self.assertEqual([(step, tag) for step, tag, _ in reports if 4 <= step < 8],
                         [(4, b"L4N2"), (6, b"L4N2")])
        self.assertEqual(previews[8][:2], ("RECOGNIZING", ""))
        self.assertEqual(previews[9][:2], ("REGISTERED / NO ACCESS", "U02"))
        self.assertEqual([payload for _, tag, payload in reports if tag == b"L4R2"], [bytes([1]), bytes([2])])

    def test_enrollment_skips_poor_frames_and_resumes_counting(self):
        reports, previews = self.play(level4.CAPTURE, [1] * 7 + [0, 90] + [1] * 10)
        self.assertEqual(previews[8], ("FACE TOO DARK", "", previews[7][2]))
        self.assertGreater(previews[7][2], 0)
        self.assertEqual(previews[9], ("FACE BLURRED", "", previews[8][2]))
        self.assertEqual(previews[10][2], previews[9][2] + 1)
        self.assertEqual(previews[-1][2], 8)
        self.assertTrue(any(tag == b"L4E2" for _, tag, _ in reports))
