from importlib import import_module
import unittest
from unittest.mock import patch

import numpy as np

from shared.pc.live_camera import CameraFrame, MAX_BOX_AGE_SEC, StreamSnapshot

level4 = import_module("level4-face-management.run")


class StandalonePreviewTests(unittest.TestCase):
    def test_repeated_poll_redraws_only_when_visuals_change(self):
        preview = level4.StandalonePreview()
        frame = CameraFrame(1, 1, 10, np.zeros((120, 160, 3), np.uint8))
        snapshot = StreamSnapshot(frame, frame)
        face = (10, 10, 40, 40)
        with (patch.object(preview, "draw") as draw,
              patch.object(level4, "monotonic", return_value=10) as clock,
              patch.object(level4.cv2, "waitKey", return_value=-1) as keys,
              patch.object(level4.cv2, "getWindowProperty", return_value=1) as visible):
            for _ in range(3):
                self.assertTrue(preview(snapshot, "HOLD STILL", frame, face, guide=level4.enroll.GUIDE))
            self.assertEqual(draw.call_count, 1)
            self.assertEqual(keys.call_count, 3)
            self.assertEqual(visible.call_count, 3)

            preview(snapshot, "HOLD STILL", frame, face, guide=level4.enroll.GUIDE, count=1)
            self.assertIn("1/8", draw.call_args.args[-1])
            clock.return_value += MAX_BOX_AGE_SEC + 0.01
            preview(snapshot, "HOLD STILL", frame, face, guide=level4.enroll.GUIDE, count=1)
            self.assertIsNone(draw.call_args.args[1])
            self.assertEqual(draw.call_count, 3)

            disconnected = StreamSnapshot(None, frame, "VIDEO LOST - RETRYING")
            preview(disconnected, "NO FACE", None, None)
            self.assertIsNone(draw.call_args.args[0])
            keys.return_value = 27
            self.assertFalse(preview(disconnected, "NO FACE", None, None))
            keys.return_value = -1
            visible.return_value = 0
            self.assertFalse(preview(disconnected, "NO FACE", None, None))
            self.assertEqual(draw.call_count, 4)
