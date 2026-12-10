"""Optional one-class photo detector. No insurance conclusion is inferred here."""

import os
from functools import lru_cache
from pathlib import Path
from threading import Lock

from PIL import Image, ImageFilter, ImageOps, ImageStat

from .models import Evidence, PhotoStatus


ROOT = Path(__file__).resolve().parents[1]
_predict_lock = Lock()
MIN_SIDE = 256
CONFIDENCE_THRESHOLD = 0.25


@lru_cache(maxsize=1)
def _model(path: str):
    from ultralytics import YOLO

    return YOLO(path)


def quality_issue(image: Image.Image) -> str | None:
    if min(image.size) < MIN_SIDE:
        return f"résolution insuffisante (côté court inférieur à {MIN_SIDE} pixels)"
    gray = ImageOps.grayscale(image)
    gray.thumbnail((512, 512))
    lighting = ImageStat.Stat(gray)
    if lighting.mean[0] < 30:
        return "photo trop sombre"
    if lighting.stddev[0] < 8:
        return "contraste insuffisant"
    edges = gray.filter(ImageFilter.FIND_EDGES).crop((1, 1, gray.width - 1, gray.height - 1))
    if ImageStat.Stat(edges).stddev[0] < 5:
        return "photo floue ou peu détaillée"
    return None


def photo_evidence(path: Path, number: int) -> tuple[list[Evidence], PhotoStatus, list[str]]:
    try:
        with Image.open(path) as photo:
            if photo.width * photo.height > 40_000_000:
                return [], "low_quality", [f"low_quality: {path.name} : résolution supérieure à 40 mégapixels."]
            image = ImageOps.exif_transpose(photo).convert("RGB")
        if issue := quality_issue(image):
            return [], "low_quality", [f"low_quality: {path.name} : {issue}."]
        model_path = Path(os.environ.get("VEHICLE_DAMAGE_MODEL", str(ROOT / "models" / "vehicle_damage" / "best.pt")))
        if not model_path.is_file():
            return [], "model_unavailable", []
        # The cached Ultralytics predictor mutates its state during inference.
        with _predict_lock:
            try:
                detector = _model(str(model_path))
            except ModuleNotFoundError as exc:
                if exc.name == "ultralytics":
                    return [], "model_unavailable", []
                raise
            result = detector.predict(source=image, conf=CONFIDENCE_THRESHOLD, verbose=False)[0]
        width, height = image.size
        found = []
        for index, (box, score) in enumerate(zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist()), start=1):
            found.append(Evidence(evidence_id=f"ev-image-damage-{number}-{index}", source_type="image",
                                  source_ref=path.name, claim="Zone de dommage détectée sur la photo.",
                                  confidence=float(score), attributes={"label": "damage", "bbox_xyxy": box,
                                                                       "image_width": width, "image_height": height}))
        return found, "detected" if found else "no_detection", []
    except Exception as exc:
        return [], "error", [f"extraction_failed: image model failed for {path.name}: {type(exc).__name__}"]
