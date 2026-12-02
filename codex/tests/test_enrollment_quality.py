import unittest
from importlib import import_module

import cv2
import numpy as np

enroll = import_module("level3-face-access.enroll")


class EnrollmentQualityTests(unittest.TestCase):
    def setUp(self):
        self.face = np.array((48, 30, 48, 60), dtype=np.float32)
        self.image = np.full((120, 160, 3), 190, dtype=np.uint8)
        self.crop = self.image[30:90, 48:96]
        y, x = np.indices(self.crop.shape[:2])
        self.texture = ((x // 4 + y // 4) % 2).astype(np.uint8)

    def test_dark_face_with_bright_background(self):
        self.crop[:] = (4 + 8 * self.texture)[:, :, None]
        self.assertEqual(enroll.face_quality_hint(self.image, self.face), "FACE TOO DARK")

    def test_dim_but_detailed_face(self):
        self.crop[:] = (18 + 22 * self.texture)[:, :, None]
        self.assertEqual(enroll.face_quality_hint(self.image, self.face), "")

    def test_blur_with_sharp_surroundings(self):
        y, x = np.indices(self.image.shape[:2])
        self.image[:] = (220 * ((x // 2 + y // 2) % 2))[:, :, None]
        self.crop[:] = (55 + 95 * self.texture)[:, :, None]
        self.assertEqual(enroll.face_quality_hint(self.image, self.face), "")
        self.crop[5:-5, 4:-4] = cv2.GaussianBlur(self.crop, (17, 17), 4)[5:-5, 4:-4]
        self.assertEqual(enroll.face_quality_hint(self.image, self.face), "FACE BLURRED")

    def test_unusable_regions(self):
        for box in ((-80, 30, 48, 60), (200, 30, 48, 60), (48, 30, 0, 1), (48, 30, np.nan, 60)):
            with self.subTest(box=box):
                self.assertEqual(enroll.face_quality_hint(self.image, box), "FACE BLURRED")

    def test_skipped_feature_keeps_previous_stable_samples(self):
        capture = enroll.EnrollmentCapture()
        feature = np.ones(128, dtype=np.float32)
        for timestamp in (0.0, 0.5, 1.0):
            capture.observe(timestamp, self.face, feature)
        capture.observe(1.25, self.face, None)
        self.assertEqual(len(capture.features), 1)
        capture.observe(1.5, self.face, feature)
        self.assertEqual(len(capture.features), 2)


if __name__ == "__main__":
    unittest.main()
