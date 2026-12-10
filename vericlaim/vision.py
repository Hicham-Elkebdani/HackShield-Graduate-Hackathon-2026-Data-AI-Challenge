"""Optional one-class photo detector. No insurance conclusion is inferred here."""

import os
from functools import lru_cache
from pathlib import Path
from threading import Lock

from .models import Evidence, PhotoStatus


ROOT = Path(__file__).resolve().parents[1]
_predict_lock = Lock()


@lru_cache(maxsize=1)
def _model(path: str):
    from ultralytics import YOLO

    return YOLO(path)


def photo_evidence(path: Path, number: int) -> tuple[list[Evidence], PhotoStatus, list[str]]:
    model_path = Path(os.environ.get("VEHICLE_DAMAGE_MODEL", str(ROOT / "models" / "vehicle_damage" / "best.pt")))
    if not model_path.is_file():
        return [], "model_unavailable", []
    try:
        from PIL import Image, ImageOps

        with Image.open(path) as photo:
            image = ImageOps.exif_transpose(photo).convert("RGB")
        # The cached Ultralytics predictor mutates its state during inference.
        with _predict_lock:
            result = _model(str(model_path)).predict(source=image, conf=0.25, verbose=False)[0]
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
