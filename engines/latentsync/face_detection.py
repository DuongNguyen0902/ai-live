"""Face selection policy shared with the pinned inference runtime; no GPU imports."""

import math

MIN_CONFIDENCE = 0.9
MIN_FACE_PIXELS = 40


def single_face_landmarks(alignment, image):
    """Reject ambiguous frames before asking FAN to estimate landmarks.

    SFD's default threshold of 0.5 accepted hands and tiny background patterns
    in the first GPU test. Only confident, usable detections count as faces.
    This never chooses the largest face when several usable faces are present.
    """
    candidates = []
    for box in alignment.face_detector.detect_from_image(image.copy()):
        if len(box) < 5:
            continue
        x1, y1, x2, y2, confidence = map(float, box[:5])
        if not all(math.isfinite(value) for value in (x1, y1, x2, y2, confidence)):
            continue
        if confidence >= MIN_CONFIDENCE and min(x2 - x1, y2 - y1) >= MIN_FACE_PIXELS:
            candidates.append(box)
    if not candidates:
        raise RuntimeError("Face not detected with sufficient confidence; use a clear, unobstructed face")
    if len(candidates) != 1:
        raise RuntimeError("More than one face detected; use a single-face reference")
    landmarks = alignment.get_landmarks(image, detected_faces=candidates)
    if landmarks is None or len(landmarks) != 1:
        raise RuntimeError("Face not detected with usable landmarks")
    return landmarks
