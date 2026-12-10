"""Experiment: real-photo damage analysis on VehiDE (Kaggle, Apache-2.0).

Sample of validation images (seeded). Ground truth = annotated damage regions.
Compared: our quality gate, CLIP zero-shot (damage present + type), moondream
(local VLM via Ollama), YOLO-World zero-shot detection (class-agnostic hit rate),
against a majority-class baseline.

.venv/Scripts/python experiments/vision_vehide.py --n 120 --n-vlm 25 --n-yolo 60
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VEHIDE = ROOT / "data" / "raw" / "vehide"
OUT = ROOT / "results" / "experiments"

# VehiDE class names are Vietnamese; mapped to our damage vocabulary.
CLASS_MAP = {
    "mop_lom": "dent",
    "tray_son": "scratch",
    "rach": "torn part",
    "mat_bo_phan": "missing part",
    "thung": "puncture",
    "vo_kinh": "broken glass",
    "be_den": "broken lamp",
    "nut": "crack",
}


def find_annotations() -> tuple[Path, Path]:
    annos = sorted(VEHIDE.rglob("*.json"), key=lambda p: ("val" not in p.name.lower(), p.name))
    if not annos:
        raise SystemExit("no VehiDE annotation json found under data/raw/vehide")
    return annos[0], VEHIDE


def parse(anno: Path) -> list[dict]:
    """Return [{file, classes: [..], boxes: [(x0,y0,x1,y1,cls)]}] for VIA-like files."""
    data = json.loads(anno.read_text(encoding="utf-8"))
    items = data.values() if isinstance(data, dict) else data
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        fname = it.get("filename") or it.get("name") or it.get("file_name")
        regions = it.get("regions") or []
        if isinstance(regions, dict):
            regions = list(regions.values())
        boxes = []
        for r in regions:
            sa = r.get("shape_attributes", r)
            ra = r.get("region_attributes", r)
            xs = sa.get("all_points_x") or sa.get("all_x") or []
            ys = sa.get("all_points_y") or sa.get("all_y") or []
            cls = ra.get("class") or ra.get("name") or ra.get("label") or "unknown"
            if isinstance(cls, dict):
                cls = next(iter(cls), "unknown")
            if xs and ys:
                boxes.append((min(xs), min(ys), max(xs), max(ys), str(cls)))
        if fname and boxes:
            out.append({"file": fname, "boxes": boxes})
    return out


def locate(fname: str, index: dict[str, Path]) -> Path | None:
    return index.get(Path(fname).name)


def iou(a, b) -> float:
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=120)
    ap.add_argument("--n-vlm", type=int, default=25)
    ap.add_argument("--n-yolo", type=int, default=60)
    a = ap.parse_args()
    anno, root = find_annotations()
    items = parse(anno)
    index = {p.name: p for p in root.rglob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png")}
    items = [dict(it, path=locate(it["file"], index)) for it in items]
    items = [it for it in items if it["path"]]
    raw_classes = Counter(b[4] for it in items for b in it["boxes"])
    rng = random.Random(7)
    sample = rng.sample(items, min(a.n, len(items)))
    for it in sample:
        area = Counter()
        for x0, y0, x1, y1, c in it["boxes"]:
            area[CLASS_MAP.get(c, c)] += (x1 - x0) * (y1 - y0)
        it["dominant"] = area.most_common(1)[0][0]
    res: dict = {
        "dataset": "VehiDE (Kaggle hendrichscullen/vehide-dataset-automatic-vehicle-damage-detection, Apache-2.0)",
        "annotation_file": anno.name,
        "images_with_annotations": len(items),
        "raw_class_counts": dict(raw_classes.most_common()),
        "class_map": CLASS_MAP,
        "sample_n": len(sample),
        "note": "every VehiDE image contains damage: damage-present = recall only (no negatives)",
    }
    dom = Counter(it["dominant"] for it in sample)
    res["majority_baseline_type_acc"] = round(dom.most_common(1)[0][1] / len(sample), 3)
    res["sample_dominant_types"] = dict(dom)

    # quality gate
    from vericlaim.agents.image_agent import quality_check

    q = [quality_check(it["path"])[0] for it in sample]
    res["quality_gate_pass_rate"] = round(sum(q) / len(q), 3)

    # CLIP
    from vericlaim import vision

    t = time.perf_counter()
    vision.classify_clip(sample[0]["path"])
    res["clip_load_s"] = round(time.perf_counter() - t, 1)
    lat, present, top1, top3 = [], 0, 0, 0
    for it in sample:
        t = time.perf_counter()
        r = vision.classify_clip(it["path"])
        lat.append((time.perf_counter() - t) * 1000)
        present += r["damage_present"]
        ranked = sorted(r["type_scores"], key=lambda k: -r["type_scores"][k])
        top1 += ranked[0] == it["dominant"]
        top3 += it["dominant"] in ranked[:3]
    n = len(sample)
    res["clip"] = {
        "model": "openai/clip-vit-base-patch32",
        "damage_present_recall": round(present / n, 3),
        "type_top1_acc": round(top1 / n, 3),
        "type_top3_acc": round(top3 / n, 3),
        "latency_ms_mean": round(statistics.mean(lat), 1),
    }
    print("clip", res["clip"], flush=True)

    # moondream via Ollama
    sub = sample[: a.n_vlm]
    lat, present, top1, parsed, errors = [], 0, 0, 0, 0
    for it in sub:
        t = time.perf_counter()
        try:
            r = vision.classify_moondream(it["path"])
        except Exception as exc:  # noqa: BLE001
            errors += 1
            res.setdefault("moondream_errors", []).append(f"{type(exc).__name__}: {exc}"[:120])
            continue
        lat.append((time.perf_counter() - t) * 1000)
        present += r["damage_present"]
        top1 += it["dominant"] in r["damage_types"]
        parsed += r["parsed_json"]
    ok = len(lat)
    res["moondream"] = {
        "model": "moondream (Ollama)",
        "n": len(sub),
        "errors": errors,
        "damage_present_recall": round(present / ok, 3) if ok else None,
        "type_acc": round(top1 / ok, 3) if ok else None,
        "json_parse_rate": round(parsed / ok, 3) if ok else None,
        "latency_ms_mean": round(statistics.mean(lat), 1) if lat else None,
    }
    print("moondream", res["moondream"], flush=True)

    # YOLO-World zero-shot
    try:
        from ultralytics import YOLOWorld

        model = YOLOWorld("yolov8s-worldv2.pt")
        model.set_classes(["car dent", "car scratch", "broken car glass", "broken car lamp", "car body damage"])
        sub = sample[: a.n_yolo]
        lat, hit, any_box = [], 0, 0
        for it in sub:
            t = time.perf_counter()
            pr = model.predict(str(it["path"]), conf=0.05, verbose=False, imgsz=640)[0]
            lat.append((time.perf_counter() - t) * 1000)
            boxes = pr.boxes.xyxy.tolist() if pr.boxes is not None else []
            any_box += bool(boxes)
            hit += any(iou(b, g[:4]) >= 0.3 for b in boxes for g in it["boxes"])
        res["yolo_world"] = {
            "model": "yolov8s-worldv2 (zero-shot)",
            "n": len(sub),
            "any_detection_rate": round(any_box / len(sub), 3),
            "hit_rate_iou30": round(hit / len(sub), 3),
            "latency_ms_mean": round(statistics.mean(lat), 1),
        }
    except Exception as exc:  # noqa: BLE001
        res["yolo_world"] = {"error": f"{type(exc).__name__}: {exc}"[:300]}
    print("yolo_world", res["yolo_world"], flush=True)

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "vision_vehide.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "raw_class_counts"}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
