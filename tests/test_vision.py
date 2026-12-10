from pathlib import Path
from shutil import copyfile

import pytest
from PIL import Image, ImageDraw, ImageFilter

from vericlaim import pipeline, vision


def test_published_weights_are_optional_without_ultralytics(monkeypatch):
    monkeypatch.delenv("VEHICLE_DAMAGE_MODEL", raising=False)

    def unavailable(_):
        raise ModuleNotFoundError("Optional vision dependency", name="ultralytics")

    monkeypatch.setattr(vision, "_model", unavailable)
    photo = pipeline.DATA / "vision-demo" / "portiere-enfoncee.jpg"
    assert vision.photo_evidence(photo, 1) == ([], "model_unavailable", [])


@pytest.mark.parametrize(("image_type", "issue"), [
    ("small", "résolution insuffisante"),
    ("dark", "photo trop sombre"),
    ("flat", "contraste insuffisant"),
    ("blurred", "photo floue ou peu détaillée"),
])
def test_unusable_photo_is_flagged_before_inference(image_type, issue, tmp_path, monkeypatch):
    image = Image.new("L", (128, 128) if image_type == "small" else (320, 320), 2 if image_type == "dark" else 110)
    if image_type == "blurred":
        ImageDraw.Draw(image).rectangle((0, 0, 150, 319), fill=225)
        image = image.filter(ImageFilter.GaussianBlur(20))
    path = tmp_path / "photo.png"
    image.save(path)
    monkeypatch.setenv("VEHICLE_DAMAGE_MODEL", str(tmp_path / "absent.pt"))
    evidence, status, errors = vision.photo_evidence(path, 1)
    assert evidence == []
    assert status == "low_quality"
    assert issue in errors[0]


@pytest.mark.parametrize(("amount", "route"), [(1850, "automatic"), (5000, "human_review")])
def test_unavailable_detector_is_traced_and_high_amount_needs_inspection(amount, route, tmp_path, monkeypatch):
    claim, policy = pipeline.synthetic_cases()[0]
    folder = tmp_path / "synthetic-dataset"
    folder.mkdir()
    photo = Path(pipeline.DATA / "vision-demo" / "portiere-enfoncee.jpg")
    copyfile(photo, folder / "photo.jpg")
    (folder / "devis.txt").write_text(f"Total TTC : {amount} EUR", encoding="utf-8")
    monkeypatch.setattr(pipeline, "DATA", tmp_path)
    monkeypatch.setenv("VEHICLE_DAMAGE_MODEL", str(tmp_path / "absent.pt"))
    claim.update(attachments=["photo.jpg", "devis.txt"], estimated_amount_eur=amount)
    result = pipeline.process_claim(claim, policy)
    assert result.decision.route == route
    assert result.photo_assessments[0].status == "model_unavailable"
    assert result.decision.fraud_signals == []
    if route == "human_review":
        assert "ev-image-status-1" in result.decision.citations
