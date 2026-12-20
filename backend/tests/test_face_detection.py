from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from engines.latentsync.face_detection import single_face_landmarks

FACE = [347.34, 542.18, 684.85, 990.10, 0.99998]
# Actual false positives recorded from IMG_1860 on the first GPU run.
HAND = [387.25, 1440.15, 789.16, 1880.17, 0.51319]
BACKGROUND = [1024.33, 437.90, 1046.36, 463.99, 0.56597]


def alignment(boxes):
    return SimpleNamespace(
        face_detector=SimpleNamespace(detect_from_image=Mock(return_value=boxes)),
        get_landmarks=Mock(return_value=[np.zeros((68, 2))]),
    )


def test_recorded_hand_and_background_do_not_become_extra_faces():
    engine = alignment([FACE, HAND, BACKGROUND])
    image = np.zeros((1920, 1080, 3), dtype=np.uint8)
    assert len(single_face_landmarks(engine, image)) == 1
    assert engine.get_landmarks.call_args.kwargs["detected_faces"] == [FACE]


def test_two_clear_faces_are_still_rejected_without_selecting_one():
    engine = alignment([FACE, [710, 500, 1050, 950, 0.99]])
    with pytest.raises(RuntimeError, match="More than one face"):
        single_face_landmarks(engine, np.zeros((1920, 1080, 3)))
    engine.get_landmarks.assert_not_called()


@pytest.mark.parametrize("boxes", [[], [HAND], [[0, 0, 20, 20, 0.999]], [[0, 0, 100, 100, float("nan")]]])
def test_unreliable_detections_do_not_pass_as_a_face(boxes):
    engine = alignment(boxes)
    with pytest.raises(RuntimeError, match="Face not detected"):
        single_face_landmarks(engine, np.zeros((100, 100, 3)))
    engine.get_landmarks.assert_not_called()
