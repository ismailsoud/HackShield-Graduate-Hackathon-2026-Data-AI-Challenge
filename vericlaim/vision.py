"""Optional vision backends for real photos (VERICLAIM_VISION=clip|moondream).

- clip      : zero-shot CLIP (openai/clip-vit-base-patch32) - damage present + damage type
- moondream : small local VLM through Ollama, JSON answer
- yolo      : YOLO detector fine-tuned on VehiDE in Colab
              (notebooks/train_yolo_vehide_colab.ipynb -> models/vehide-yolo.pt)

Both return the same dict as the SVG backend plus `confidence`. Measured on
VehiDE in experiments/vision_vehide.py; NOT used by the default pipeline.
"""

from __future__ import annotations

import base64
import json
import os
import re
from functools import lru_cache
from pathlib import Path

DAMAGE_TYPES = ["dent", "scratch", "crack", "broken glass", "broken lamp", "missing part", "torn part", "puncture"]


@lru_cache(maxsize=1)
def _clip():
    from transformers import CLIPModel, CLIPProcessor

    name = os.getenv("VERICLAIM_CLIP", "openai/clip-vit-base-patch32")
    return CLIPModel.from_pretrained(name).eval(), CLIPProcessor.from_pretrained(name)


def clip_scores(path: Path, prompts: list[str]) -> list[float]:
    import torch
    from PIL import Image

    model, proc = _clip()
    with Image.open(path) as im:
        inputs = proc(text=prompts, images=im.convert("RGB"), return_tensors="pt", padding=True)
    with torch.no_grad():
        logits = model(**inputs).logits_per_image[0]
    return logits.softmax(-1).tolist()


def classify_clip(path: Path) -> dict:
    present = clip_scores(path, ["a photo of a damaged car", "a photo of an undamaged clean car"])
    types = clip_scores(path, [f"a close-up photo of a car with a {t}" for t in DAMAGE_TYPES])
    best = max(range(len(types)), key=types.__getitem__)
    return {
        "damage_present": present[0] > 0.5,
        "zones": [],
        "severity": "moderate" if present[0] > 0.5 else "none",
        "damage_types": [DAMAGE_TYPES[best]],
        "type_scores": dict(zip(DAMAGE_TYPES, [round(s, 3) for s in types])),
        "backend": "clip",
        "confidence": round(max(present), 3),
    }


def classify_moondream(path: Path) -> dict:
    import urllib.request

    img = base64.b64encode(Path(path).read_bytes()).decode()
    prompt = (
        "Look at this car photo. Answer ONLY with JSON: "
        '{"damage": "yes" or "no", "type": one of ' + json.dumps(DAMAGE_TYPES) + ', "part": "front|rear|left side|right side|unknown"}'
    )
    body = json.dumps({"model": os.getenv("VERICLAIM_VLM", "moondream"), "prompt": prompt, "images": [img], "stream": False, "options": {"temperature": 0}}).encode()
    req = urllib.request.Request("http://localhost:11434/api/generate", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        text = json.loads(r.read())["response"]
    m = re.search(r"\{.*\}", text, re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        data = {}
    low = text.lower()
    damage = str(data.get("damage", "")).lower().startswith("y") or ("damage" in low and "no damage" not in low)
    dtype = data.get("type") if data.get("type") in DAMAGE_TYPES else next((t for t in DAMAGE_TYPES if t.split()[-1] in low), None)
    return {
        "damage_present": damage,
        "zones": [],
        "severity": "moderate" if damage else "none",
        "damage_types": [dtype] if dtype else [],
        "raw_answer": text[:200],
        "parsed_json": bool(data),
        "backend": "moondream",
        "confidence": 0.6 if data else 0.4,
    }


@lru_cache(maxsize=1)
def _yolo():
    from ultralytics import YOLO

    from vericlaim import REPO_ROOT

    weights = Path(os.getenv("VERICLAIM_YOLO_WEIGHTS", REPO_ROOT / "models" / "vehide-yolo.pt"))
    if not weights.exists():
        raise FileNotFoundError(f"{weights} missing - train it with notebooks/train_yolo_vehide_colab.ipynb")
    return YOLO(str(weights))


def classify_yolo(path: Path, conf: float = 0.25) -> dict:
    res = _yolo().predict(str(path), conf=conf, verbose=False)[0]
    h, w = res.orig_shape
    boxes = res.boxes
    n = 0 if boxes is None else len(boxes)
    types, area, best = [], 0.0, 0.0
    for i in range(n):
        x0, y0, x1, y1 = boxes.xyxy[i].tolist()
        area += (x1 - x0) * (y1 - y0)
        types.append(res.names[int(boxes.cls[i])])
        best = max(best, float(boxes.conf[i]))
    ratio = area / (w * h) if w and h else 0.0
    severity = "none" if not n else "minor" if ratio < 0.02 else "moderate" if ratio < 0.12 else "severe"
    return {
        "damage_present": n > 0,
        "zones": [],
        "severity": severity,
        "damage_types": sorted(set(types)),
        "n_detections": n,
        "damage_area_ratio": round(ratio, 4),
        "backend": "yolo",
        "confidence": round(best if n else 0.5, 3),
    }


def classify(path: Path, backend: str = "clip") -> dict:
    if backend == "yolo":
        return classify_yolo(path)
    if backend == "clip":
        return classify_clip(path)
    if backend == "moondream":
        return classify_moondream(path)
    raise ValueError(f"unknown vision backend {backend}")
