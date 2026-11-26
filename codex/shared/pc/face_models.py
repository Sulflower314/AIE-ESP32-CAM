"""YuNet face detection and normalized 128-dimensional SFace embeddings."""

from pathlib import Path

import cv2
import numpy as np

MODELS = Path(__file__).with_name("models")
EMBEDDING_SIZE = 128
MATCH_THRESHOLD = 0.25


def _model_arguments(filename):
    path = MODELS / filename
    if str(path).isascii():
        return str(path), ""
    # OpenCV's Windows filename loader cannot open some Unicode paths.
    return "onnx", path.read_bytes(), b""


def make_detector(score_threshold):
    return cv2.FaceDetectorYN.create(
        *_model_arguments("face_detection_yunet_2023mar.onnx"), (320, 240),
        score_threshold=score_threshold, nms_threshold=0.3, top_k=5000,
    )


def make_recognizer():
    return cv2.FaceRecognizerSF.create(*_model_arguments("face_recognition_sface_2021dec.onnx"))


def detect_faces(detector, image):
    height, width = image.shape[:2]
    if detector.getInputSize() != (width, height):
        detector.setInputSize((width, height))
    _, faces = detector.detect(image)
    return faces


def normalize_embedding(vector):
    embedding = np.asarray(vector, dtype=np.float32).reshape(-1).copy()
    magnitude = np.linalg.norm(embedding)
    if embedding.size != EMBEDDING_SIZE or not np.isfinite(magnitude) or magnitude == 0:
        raise ValueError("Invalid SFace embedding")
    return embedding / magnitude


def extract_embedding(recognizer, image, face):
    aligned = recognizer.alignCrop(image, face)
    return normalize_embedding(recognizer.feature(aligned))


def best_face_index(embedding, references):
    """Return the closest enrolled index and its cosine score."""
    best_index = None
    best_similarity = -1.0
    for index, reference in enumerate(references):
        similarity = float(np.dot(embedding, reference))
        if similarity > best_similarity:
            best_index, best_similarity = index, similarity
    if best_index is None:
        return None, 0.0
    return (best_index if best_similarity >= MATCH_THRESHOLD else None), best_similarity
