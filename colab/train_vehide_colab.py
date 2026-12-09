"""Run in Google Colab after installing kagglehub, ultralytics, Pillow and PyYAML.

Trains a one-class vehicle-damage *detector* from VehiDE VIA annotations.
It does not estimate severity, repair cost, coverage, or fraud.
"""

from __future__ import annotations

import json
import random
import shutil
import zipfile
from collections import defaultdict
from pathlib import Path

import kagglehub
import torch
import yaml
from PIL import Image
from ultralytics import YOLO


SEED = 42
TRAIN_LIMIT = 3000  # Set to None to use all official training images.
VAL_LIMIT = 300
TEST_LIMIT = 300
EPOCHS = 20
MODEL_NAME = "yolo11n.pt"
DATASET_ID = "hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection"
OUT = Path("/content/vehide_yolo")
RUNS = Path("/content/vehide_runs")


def records(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(data, dict) and "_via_img_metadata" in data:
        data = data["_via_img_metadata"]
    values = list(data.values()) if isinstance(data, dict) else data
    result = []
    for item in values:
        if isinstance(item, dict) and (filename := item.get("filename") or item.get("name")):
            result.append({**item, "filename": filename})
    if not result:
        raise ValueError(f"Aucune annotation VIA reconnue dans {path}")
    return result


def image_index(root: Path) -> dict[str, list[Path]]:
    index = defaultdict(list)
    for path in root.rglob("*"):
        if path.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            index[path.name.lower()].append(path)
    return index


def locate_image(item: dict, index: dict, split: str) -> Path:
    name = Path(str(item["filename"])).name.lower()
    candidates = index.get(name, [])
    if not candidates:
        raise FileNotFoundError(f"Image absente : {item['filename']}")
    hint = "validation" if split == "val" else "image"
    candidates = sorted(candidates, key=lambda p: (hint not in str(p).lower(), len(str(p))))
    return candidates[0]


def is_non_damage(region: dict) -> bool:
    attrs = region.get("region_attributes", region.get("class", ""))
    values = json.dumps(attrs, ensure_ascii=False).lower()
    return any(word in values for word in ("non-damag", "no damage", "undamaged", "khong_hu", "không hư"))


def box_from_shape(shape: dict, width: int, height: int):
    points_x = shape.get("all_points_x", shape.get("all_x"))
    points_y = shape.get("all_points_y", shape.get("all_y"))
    if points_x is not None and points_y is not None:
        xs = [float(v) for v in points_x]
        ys = [float(v) for v in points_y]
        if not xs or len(xs) != len(ys):
            return None
        x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
    elif all(k in shape for k in ("x", "y", "width", "height")):
        x1, y1 = float(shape["x"]), float(shape["y"])
        x2, y2 = x1 + float(shape["width"]), y1 + float(shape["height"])
    elif all(k in shape for k in ("cx", "cy", "r")):
        cx, cy, r = float(shape["cx"]), float(shape["cy"]), float(shape["r"])
        x1, x2, y1, y2 = cx - r, cx + r, cy - r, cy + r
    else:
        return None
    x1, x2 = max(0.0, x1), min(float(width), x2)
    y1, y2 = max(0.0, y1), min(float(height), y2)
    if x2 <= x1 or y2 <= y1:
        return None
    return (x1 + x2) / (2 * width), (y1 + y2) / (2 * height), (x2 - x1) / width, (y2 - y1) / height


def convert_split(items: list[tuple[dict, Path]], split: str) -> dict:
    image_dir = OUT / "images" / split
    label_dir = OUT / "labels" / split
    image_dir.mkdir(parents=True, exist_ok=True)
    label_dir.mkdir(parents=True, exist_ok=True)
    n_boxes = 0
    skipped = 0
    for i, (item, source) in enumerate(items):
        target = image_dir / f"{split}_{i:05d}{source.suffix.lower()}"
        target.symlink_to(source)
        with Image.open(source) as img:
            width, height = img.size
        regions = item.get("regions", [])
        if isinstance(regions, dict):
            regions = list(regions.values())
        lines = []
        for region in regions:
            if is_non_damage(region):
                continue
            box = box_from_shape(region.get("shape_attributes", region), width, height)
            if box is None:
                skipped += 1
                continue
            lines.append("0 " + " ".join(f"{value:.6f}" for value in box))
        n_boxes += len(lines)
        (label_dir / f"{target.stem}.txt").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return {"images": len(items), "boxes": n_boxes, "skipped_regions": skipped}


print("Téléchargement VehiDE depuis Kaggle…")
root = Path(kagglehub.dataset_download(DATASET_ID)).resolve()
print("Dataset :", root)
annotations = list(root.rglob("*via*annos*.json"))
train_annotations = next((p for p in annotations if "train" in p.stem.lower()), None)
val_annotations = next((p for p in annotations if "val" in p.stem.lower()), None)
if not train_annotations or not val_annotations:
    raise FileNotFoundError(f"Annotations train/val introuvables. JSON VIA trouvés : {annotations[:20]}")
print("Annotations :", train_annotations, val_annotations)

index = image_index(root)
train_items = [(item, locate_image(item, index, "train")) for item in records(train_annotations)]
official_val = [(item, locate_image(item, index, "val")) for item in records(val_annotations)]
if set(path for _, path in train_items) & set(path for _, path in official_val):
    raise ValueError("Chevauchement d'images entre les partitions officielles train et val")

rng = random.Random(SEED)
rng.shuffle(train_items)
rng.shuffle(official_val)
train_items = train_items[:TRAIN_LIMIT] if TRAIN_LIMIT else train_items
val_count = min(VAL_LIMIT, len(official_val) // 2)
test_count = min(TEST_LIMIT, len(official_val) - val_count)
if not train_items or val_count < 20 or test_count < 20:
    raise ValueError("Partitions insuffisantes pour l'entraînement et l'évaluation")
val_items = official_val[:val_count]
test_items = official_val[val_count:val_count + test_count]

if OUT.exists():
    shutil.rmtree(OUT)
stats = {
    "train": convert_split(train_items, "train"),
    "val": convert_split(val_items, "val"),
    "test": convert_split(test_items, "test"),
}
print("Partitions converties :", json.dumps(stats, indent=2))
if stats["train"]["boxes"] < 100 or stats["val"]["boxes"] < 10:
    raise ValueError("Trop peu de boîtes : inspecter le format des annotations avant entraînement")

config = {"path": str(OUT), "train": "images/train", "val": "images/val", "test": "images/test", "names": {0: "damage"}}
yaml_path = OUT / "data.yaml"
yaml_path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")

if not torch.cuda.is_available():
    raise RuntimeError("GPU indisponible. Dans Colab : Exécution > Modifier le type d'exécution > GPU.")
device = 0
print("Device : GPU")
model = YOLO(MODEL_NAME)
model.train(data=str(yaml_path), epochs=EPOCHS, imgsz=640, batch=8, device=device,
            project=str(RUNS), name="damage_detector", exist_ok=True,
            seed=SEED, deterministic=True, workers=2)
best = RUNS / "damage_detector" / "weights" / "best.pt"
if not best.is_file():
    raise FileNotFoundError(f"Poids entraînés introuvables : {best}")

metrics = YOLO(str(best)).val(data=str(yaml_path), split="test", device=device, plots=True)
scores = {
    "map50": float(metrics.box.map50),
    "map50_95": float(metrics.box.map),
    "precision": float(metrics.box.mp),
    "recall": float(metrics.box.mr),
}
manifest = {
    "dataset": DATASET_ID,
    "task": "one_class_damage_detection",
    "model": MODEL_NAME,
    "class_names": ["damage"],
    "seed": SEED,
    "epochs": EPOCHS,
    "split_counts": stats,
    "test_metrics": scores,
    "note": "Test séparé de l'entraînement et de la validation, issu de la partition officielle val de VehiDE. Ne mesure pas la décision d'assurance.",
}
package = Path("/content/vehicle_damage_model.zip")
with zipfile.ZipFile(package, "w", compression=zipfile.ZIP_DEFLATED) as archive:
    archive.write(best, "best.pt")
    archive.writestr("model_info.json", json.dumps(manifest, indent=2, ensure_ascii=False))
print("Résultats de test :", json.dumps(scores, indent=2))
print("Archive prête :", package)

from google.colab import files
files.download(str(package))
