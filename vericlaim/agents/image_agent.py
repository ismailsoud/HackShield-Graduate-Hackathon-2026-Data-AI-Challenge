"""Image specialist: damage photos -> ev-image-* evidences.

Backends
- `svg`  : synthetic SVG illustrations (repo + generated cases). Reads the drawing
           itself: red damage overlay geometry + embedded labels. Deterministic.
- `raster`: png/jpg photos. Quality gate (size, blur) then an optional vision model
           (`VERICLAIM_VISION=clip`, see vericlaim/vision.py). Without a model the
           photo is reported as `extraction_failed` (never guessed).
"""

from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from vericlaim.agents.base import Agent, RunContext
from vericlaim.schemas import AgentResult, AgentStatus, Claim, Evidence
from vericlaim.textutils import says_no_damage, severity_in, slug, zones_in

STATUS_RANK = {AgentStatus.OK: 0, AgentStatus.LOW_QUALITY: 1, AgentStatus.EXTRACTION_FAILED: 2, AgentStatus.ERROR: 3}
SVG_NS = "{http://www.w3.org/2000/svg}"
_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def _is_damage_red(color: str | None) -> bool:
    if not color or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        return False
    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return r >= 170 and g <= 110 and b <= 110


def _bbox_area(el: ET.Element) -> float:
    if el.tag.endswith("rect"):
        return float(el.get("width", 0)) * float(el.get("height", 0))
    if el.tag.endswith("circle"):
        r = float(el.get("r", 0))
        return 3.14159 * r * r
    if el.tag.endswith("ellipse"):
        return 3.14159 * float(el.get("rx", 0)) * float(el.get("ry", 0))
    nums = [float(n) for n in _NUM.findall(el.get("d", "") + " " + el.get("points", ""))]
    xs, ys = nums[0::2], nums[1::2]
    if len(xs) < 2 or len(ys) < 2:
        return 0.0
    return (max(xs) - min(xs)) * (max(ys) - min(ys))


def analyse_svg(path: Path) -> dict:
    root = ET.parse(path).getroot()
    w = float(root.get("width", 0) or 0) or 1200.0
    h = float(root.get("height", 0) or 0) or 700.0
    texts = [(el.text or "").strip() for el in root.iter() if el.tag.split("}")[-1] in ("title", "desc", "text")]
    label = " | ".join(t for t in texts if t)
    red = [el for el in root.iter() if _is_damage_red(el.get("fill")) or _is_damage_red(el.get("stroke"))]
    red_frac = sum(_bbox_area(el) for el in red if _is_damage_red(el.get("fill"))) / (w * h)
    no_damage = says_no_damage(label)
    damage_present = bool(red) and not no_damage
    if not damage_present:
        severity = "none"
    else:
        severity = severity_in(label) or ("minor" if red_frac < 0.01 else "moderate" if red_frac < 0.05 else "severe")
    zone_text = next((t.split(":", 1)[1] for t in texts if ":" in t), label)
    return {
        "damage_present": damage_present,
        "zones": sorted(zones_in(zone_text) or zones_in(label)),
        "severity": severity,
        "damage_area_ratio": round(red_frac, 4),
        "label": label,
        "backend": "svg",
    }


def quality_check(path: Path) -> tuple[bool, str]:
    """Return (usable, reason) for a raster image."""
    try:
        from PIL import Image

        with Image.open(path) as im:
            im.load()
            w, h = im.size
            gray = im.convert("L").resize((min(w, 512), min(h, 512)))
    except Exception as exc:
        return False, f"unreadable image ({type(exc).__name__})"
    if min(w, h) < 64:
        return False, f"resolution too low ({w}x{h})"
    try:
        import numpy as np

        a = np.asarray(gray, dtype=float)
        lap = a[1:-1, 1:-1] * -4 + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:]
        if lap.var() < 15:
            return False, f"image too blurry (laplacian var {lap.var():.1f})"
    except ImportError:
        pass
    return True, "ok"


class ImageAgent(Agent):
    name = "image"

    def __init__(self, vision_backend: str | None = None):
        self.vision_backend = vision_backend if vision_backend is not None else os.getenv("VERICLAIM_VISION", "none")

    def _run(self, claim: Claim, ctx: RunContext) -> AgentResult:
        images = [a for a in claim.attachments if a.type == "image"]
        evidences: list[Evidence] = []
        errors: list[str] = []
        worst = AgentStatus.OK
        used: set[str] = set()
        for att in images:
            path = claim.resolve(att)
            base = f"ev-image-{slug(Path(att.path).stem)}"
            eid = base if base not in used else f"{base}-{len(used)}"
            used.add(eid)
            try:
                if path.suffix.lower() == ".svg":
                    res = analyse_svg(path)
                    conf = 0.9 if res["damage_present"] else 0.85
                else:
                    usable, reason = quality_check(path)
                    if not usable:
                        errors.append(f"{att.path}: {reason}")
                        worst = max(worst, AgentStatus.LOW_QUALITY, key=STATUS_RANK.get)
                        continue
                    res = self._raster(path)
                    if res is None:
                        errors.append(f"{att.path}: no vision backend configured (VERICLAIM_VISION)")
                        worst = max(worst, AgentStatus.EXTRACTION_FAILED, key=STATUS_RANK.get)
                        continue
                    conf = res.pop("confidence")
            except ET.ParseError as exc:
                errors.append(f"{att.path}: unreadable SVG ({exc})")
                worst = max(worst, AgentStatus.LOW_QUALITY, key=STATUS_RANK.get)
                continue
            zones = ", ".join(res["zones"]) or "zone non determinee"
            text = (
                f"L'image montre un dommage ({res['severity']}) sur: {zones}."
                if res["damage_present"]
                else f"L'image ne montre pas de dommage notable ({zones})."
            )
            evidences.append(
                Evidence(
                    evidence_id=eid,
                    source_type="image",
                    source_ref=f"{att.path}#{res['backend']}",
                    claim=text,
                    confidence=conf,
                    attributes=res,
                )
            )
        return AgentResult(agent=self.name, status=worst, evidences=evidences, errors=errors)

    def _raster(self, path: Path) -> dict | None:
        if self.vision_backend in ("", "none"):
            return None
        from vericlaim import vision

        return vision.classify(path, backend=self.vision_backend)
