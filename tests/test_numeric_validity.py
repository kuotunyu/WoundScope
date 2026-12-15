"""Non-finite logits must never be scored as an empty mask."""

import numpy as np
import pytest
import torch
from PIL import Image

from woundscope.calibration import CalibrationArtifact
from woundscope.evaluation import evaluate_logits
from woundscope.inference import TorchPredictor


@pytest.mark.parametrize("view", [1, 2])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_invalid_prediction_stops_before_mask(view: int, value: float) -> None:
    class BrokenView(torch.nn.Module):
        calls = 0

        def forward(self, image: torch.Tensor) -> torch.Tensor:
            self.calls += 1
            logits = torch.full_like(image[:, :1], 4.0)
            if self.calls == view:
                logits[0, 0, 2, 2] = value
            return logits

    calibration = CalibrationArtifact(1.0, 0.5, 0.9, "a" * 64, "b" * 64)
    predictor = TorchPredictor(BrokenView(), calibration, image_size=8)
    with pytest.raises(ValueError, match="finite"):
        predictor.predict(Image.new("RGB", (8, 8)))


@pytest.mark.parametrize("field", ["logits", "targets", "flipped_logits"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_invalid_evaluation_does_not_score(field: str, value: float) -> None:
    data = {key: torch.zeros(1, 1, 2, 2) for key in ("logits", "targets", "flipped_logits")}
    data[field].fill_(value)
    with pytest.raises(ValueError, match="finite"):
        evaluate_logits(**data, sample_ids=["synthetic"], bootstrap_samples=4)


@pytest.mark.parametrize("field", ["temperature", "threshold", "confidence_cutoff"])
def test_nonfinite_calibration_is_rejected(field: str) -> None:
    values = dict(temperature=1.0, threshold=0.5, confidence_cutoff=0.9)
    values[field] = np.nan
    with pytest.raises(ValueError, match="finite"):
        CalibrationArtifact(**values, checkpoint_sha256="a" * 64, config_hash="b" * 64)
    logits = torch.zeros(1, 1, 2, 2)
    with pytest.raises(ValueError, match="finite"):
        evaluate_logits(logits, logits, ["synthetic"], bootstrap_samples=4, **values)


def test_valid_empty_masks_keep_their_score() -> None:
    logits = torch.full((1, 1, 2, 2), -4.0)
    result = evaluate_logits(logits, torch.zeros_like(logits), ["synthetic"], bootstrap_samples=4)
    assert result["global_metrics"]["dice"] == 1.0
