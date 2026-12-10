"""Seeded synthetic claim generator (dev / test splits) with ground-truth labels.

python -m vericlaim.bench.generate --split dev  --seed 1 --n 30
python -m vericlaim.bench.generate --split test --seed 2 --n 80

Labels follow the CONTRACT (C-01..C-05), not the system: a few scenario families
are deliberately hard (severity-only contradiction, late declaration, HT/TTC
estimates, English labels) and the test split adds variants never seen in dev.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

from vericlaim import DATA_DIR, REPO_ROOT

OUT_ROOT = DATA_DIR / "generated"

ZONES = {
    "front": {"fr": "pare-chocs avant", "en": "front bumper", "desc_fr": "Choc avant", "desc_en": "Front impact", "box": (60, 300, 180, 120)},
    "rear": {"fr": "pare-chocs arriere", "en": "rear bumper", "desc_fr": "Choc arriere", "desc_en": "Rear-end impact", "box": (960, 300, 180, 120)},
    "left_side": {"fr": "portiere avant gauche", "en": "left front door", "desc_fr": "Choc lateral gauche", "desc_en": "Impact on the left side", "box": (465, 280, 155, 115)},
    "right_side": {"fr": "portiere arriere droite", "en": "right rear door", "desc_fr": "Choc lateral droit", "desc_en": "Impact on the right side", "box": (640, 280, 150, 115)},
}
SEVERITY_SCALE = {"minor": 0.45, "moderate": 1.0, "severe": 2.6}
CONTEXT_FR = ["lors d'une manoeuvre de stationnement.", "dans un parking public.", "a faible allure en ville.", "au feu rouge."]
CONTEXT_EN = ["while parking.", "in a car park.", "at a traffic light.", "on a city street."]

# (scenario, weight, decision, route, fraud_risk, required clauses, expected_state)
SCENARIOS = [
    ("clean_covered", 6, "covered", "automatic", "low", ["C-01", "C-05"], None),
    ("missing_estimate", 2, "undetermined", "human_review", "unknown", ["C-03"], None),
    ("missing_image", 2, "undetermined", "human_review", "unknown", ["C-03"], None),
    ("image_no_damage", 2, "undetermined", "human_review", "unknown", ["C-03"], None),
    ("blank_pdf", 1, "undetermined", "human_review", "unknown", ["C-03"], "low_quality"),
    ("estimate_before_incident", 2, "undetermined", "fraud_review", "high", ["C-04"], None),
    ("amount_inflated", 2, "undetermined", "fraud_review", "high", ["C-04"], None),
    ("date_and_amount", 2, "undetermined", "fraud_review", "high", ["C-04"], None),
    ("zone_mismatch", 2, "undetermined", "fraud_review", "high", ["C-04"], None),
    ("severity_only_mismatch", 1, "undetermined", "fraud_review", "high", ["C-04"], None),  # hard
    ("late_declaration", 1, "covered", "automatic", "low", ["C-01", "C-05"], None),  # hard: not a contract rule
    ("mechanical_failure", 2, "not_covered", "automatic", "low", ["C-02"], None),
    ("out_of_period", 2, "not_covered", "automatic", "low", ["C-01"], None),
    ("coverage_absent", 1, "not_covered", "automatic", "low", ["C-01"], None),
    ("unsupported_file", 1, "undetermined", "human_review", "unknown", [], "invalid_input"),
    ("unknown_policy", 1, "undetermined", "human_review", "unknown", [], "invalid_input"),
]
TEST_ONLY_VARIANTS = ["ht_ttc_estimate", "english_labels", "dd_mm_yyyy", "no_zone_label"]


def svg(zone: str, damaged: bool, severity: str, lang: str, label: bool = True) -> str:
    z = ZONES[zone]
    x, y, w, h = z["box"]
    s = SEVERITY_SCALE.get(severity, 1.0)
    w2, h2 = w * s ** 0.5, h * s ** 0.5
    name = z[lang]
    if damaged:
        title = "Synthetic damage illustration" if lang == "en" else "Illustration synthetique d'un dommage"
        caption = (f"Damaged area: {name}" if lang == "en" else f"Zone a analyser : {name}") if label else ""
        overlay = f'<rect x="{x:.0f}" y="{y:.0f}" width="{w2:.0f}" height="{h2:.0f}" fill="#dc4b4b" fill-opacity=".72"/>'
    else:
        title = "Synthetic view without notable damage" if lang == "en" else "Vue synthetique sans dommage notable"
        caption = f"{name}: no notable damage" if lang == "en" else f"{name} : aucun dommage notable"
        overlay = ""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="700" viewBox="0 0 1200 700">
  <title>{title}</title>
  <desc>{"Generated synthetic vehicle view" if lang == "en" else "Vue de vehicule synthetique generee"}</desc>
  <rect width="1200" height="700" fill="#eef2f5"/>
  <path d="M170 460 L260 300 Q290 250 370 245 L790 245 Q875 250 935 325 L1030 460 Z" fill="#f7f8f9" stroke="#243746" stroke-width="12"/>
  <circle cx="340" cy="470" r="72" fill="#243746"/><circle cx="865" cy="470" r="72" fill="#243746"/>
  {overlay}
  <text x="55" y="80" font-size="34" fill="#243746">SYNTHETIC DATA</text>
  <text x="55" y="125" font-size="24" fill="#425563">{caption}</text>
</svg>"""


def estimate_text(ref: str, zone: str, amount: float, d: date, variant: str | None) -> str:
    lang = "en" if variant == "english_labels" else "fr"
    zone_name = ZONES[zone][lang]
    ds = d.strftime("%d/%m/%Y") if variant == "dd_mm_yyyy" else d.isoformat()
    if variant == "ht_ttc_estimate":
        ht = round(amount / 1.2)
        return f"DOCUMENT SYNTHETIQUE - DEVIS\nReference: {ref}\nZone: {zone_name}\nTotal HT: {ht} EUR\nTVA 20%\nMontant total TTC: {amount:.0f} EUR\nDate du devis: {ds}\n"
    if lang == "en":
        return f"SYNTHETIC DOCUMENT - REPAIR ESTIMATE\nReference: {ref}\nZone: {zone_name}\nTotal amount: {amount:.0f} EUR\nDate: {ds}\n"
    return f"DOCUMENT SYNTHETIQUE - DEVIS DE REPARATION\nReference: {ref}\nVehicule: modele fictif VC-01\nZone: {zone_name}\nMontant total TTC: {amount:.0f} EUR\nDate du devis: {ds}\n"


def write_pdf(path: Path, text: str | None) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=A4)
    if text:
        y = 800
        for line in text.splitlines():
            c.drawString(60, y, line)
            y -= 18
    c.showPage()
    c.save()


def generate(split: str, seed: int, n: int) -> Path:
    rng = random.Random(seed)
    out = OUT_ROOT / split
    if out.exists():
        shutil.rmtree(out)
    (out / "files").mkdir(parents=True)
    claims, policies, labels = [], [], []
    names = [s[0] for s in SCENARIOS]
    weights = [s[1] for s in SCENARIOS]
    meta = {s[0]: s for s in SCENARIOS}
    # every scenario at least once, then weighted sampling
    plan = names + rng.choices(names, weights=weights, k=max(n - len(names), 0))
    rng.shuffle(plan)
    for i, scen in enumerate(plan[:n] if n >= len(names) else plan, start=1):
        cid = f"CLM-GEN-{split.upper()}-{i:03d}"
        pid = f"POL-GEN-{split.upper()}-{i:03d}"
        variant = rng.choice(TEST_ONLY_VARIANTS + [None] * 4) if split == "test" else None
        lang = "en" if (variant == "english_labels" or rng.random() < 0.3) else "fr"
        zone = rng.choice(list(ZONES))
        severity = rng.choice(["minor", "moderate", "moderate", "severe"])
        start = date(2026, 1, 1) if rng.random() < 0.7 else date(2026, rng.randint(2, 5), 1)
        incident = start + timedelta(days=rng.randint(25, 300))
        incident = min(incident, date(2026, 12, 5))
        declared_at = datetime.combine(incident + timedelta(days=rng.randint(0, 4)), datetime.min.time()).replace(hour=9)
        est_date = incident + timedelta(days=rng.randint(0, 6))
        amount = float(rng.randrange(400, 6000, 50) if severity != "severe" else rng.randrange(3000, 9000, 50))
        declared = amount if rng.random() < 0.6 else round(amount * rng.uniform(0.9, 1.25), -1)
        deductible = rng.choice([0, 150, 300, 500, 750])
        coverage = ["collision_damage"] + rng.sample(["theft", "glass"], rng.randint(0, 2))
        inc_type = "collision"
        desc_zone, img_zone, est_zone = zone, zone, zone
        desc_sev = None
        attach_img, attach_doc, img_damaged, doc_kind = True, True, True, "txt" if rng.random() < 0.5 else "pdf"
        extra_attachments: list[str] = []
        policy_end = date(2026, 12, 31)

        if scen == "missing_estimate":
            attach_doc = False
        elif scen == "missing_image":
            attach_img = False
        elif scen == "image_no_damage":
            img_damaged = False
        elif scen == "blank_pdf":
            doc_kind = "blank"
        elif scen == "estimate_before_incident":
            est_date = incident - timedelta(days=rng.randint(3, 20))
        elif scen == "amount_inflated":
            declared = round(amount * rng.uniform(3.2, 6), -1)
        elif scen == "date_and_amount":
            est_date = incident - timedelta(days=rng.randint(3, 20))
            declared = round(amount * rng.uniform(2, 5), -1)
        elif scen == "zone_mismatch":
            desc_zone = rng.choice([z for z in ZONES if z != zone and not ({z, zone} <= {"left_side", "right_side"})])
        elif scen == "severity_only_mismatch":
            severity, desc_sev = "minor", "severe"
        elif scen == "late_declaration":
            declared_at = datetime.combine(incident + timedelta(days=rng.randint(40, 90)), datetime.min.time())
        elif scen == "mechanical_failure":
            inc_type = "mechanical_failure"
        elif scen == "out_of_period":
            policy_end = incident - timedelta(days=rng.randint(5, 60))
        elif scen == "coverage_absent":
            coverage = ["third_party_liability"]
        elif scen == "unsupported_file":
            extra_attachments.append(f"files/{cid}-scan.exe")
            (out / "files" / f"{cid}-scan.exe").write_bytes(b"MZ\x00fake")

        if desc_sev is None and severity == "severe":
            desc_sev = "severe"
        sev_word = {"severe": ("Dommages importants. ", "Major damage. "), "minor": ("Leger choc. ", "Minor damage. ")}.get(desc_sev or "", ("", ""))
        if inc_type == "mechanical_failure":
            description = "Panne moteur sans collision." if lang == "fr" else "Engine failure without a collision."
        else:
            dz = ZONES[desc_zone]
            description = (sev_word[0] + dz["desc_fr"] + " " + rng.choice(CONTEXT_FR)) if lang == "fr" else (sev_word[1] + dz["desc_en"] + " " + rng.choice(CONTEXT_EN))

        attachments = []
        if attach_img:
            p = f"files/{cid}-photo.svg"
            (out / p).write_text(svg(img_zone, img_damaged, severity, lang, label=variant != "no_zone_label"), encoding="utf-8")
            attachments.append(p)
        if attach_doc:
            text = estimate_text(f"DEV-{i:03d}", est_zone, amount, est_date, variant)
            if doc_kind == "txt":
                p = f"files/{cid}-devis.txt"
                (out / p).write_text(text, encoding="utf-8")
            else:
                p = f"files/{cid}-devis.pdf"
                write_pdf(out / p, None if doc_kind == "blank" else text)
            attachments.append(p)
        attachments += extra_attachments

        claims.append(
            {
                "claim_id": cid,
                "policy_id": pid if scen != "unknown_policy" else f"POL-UNKNOWN-{i:03d}",
                "declared_at": declared_at.isoformat() + "Z",
                "incident": {"date": incident.isoformat(), "type": inc_type, "description": description},
                "estimated_amount_eur": declared,
                "attachments": attachments,
                "reported_by": "policyholder",
            }
        )
        policies.append(
            {"policy_id": pid, "product": "auto-synthetic", "effective_from": start.isoformat(), "effective_to": policy_end.isoformat(), "coverage": coverage, "deductible_eur": deductible}
        )
        _, _, dec, route, risk, clauses, state = meta[scen]
        eligible = max(min(amount, declared) - deductible, 0) if dec == "covered" else None
        labels.append(
            {
                "claim_id": cid,
                "scenario": scen,
                "variant": variant,
                "coverage_decision": dec,
                "route": route,
                "fraud_risk": risk,
                "required_citations": clauses,
                "expected_state": state,
                "eligible_amount_eur": eligible,
                "truth": {
                    "estimate_amount_eur": amount if attach_doc and doc_kind != "blank" else None,
                    "estimate_date": est_date.isoformat() if attach_doc and doc_kind != "blank" else None,
                    "image_damage_present": img_damaged if attach_img else None,
                    "image_zone": img_zone if attach_img and img_damaged else None,
                },
            }
        )

    for name, obj in (("claims.json", claims), ("policies.json", policies), ("labels.json", labels)):
        (out / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    digest = hashlib.sha256()
    for p in sorted(out.rglob("*")):
        if p.is_file():
            digest.update(p.relative_to(out).as_posix().encode())
            digest.update(p.read_bytes())
    (REPO_ROOT / "results").mkdir(exist_ok=True)
    (REPO_ROOT / "results" / f"{split}-split.sha256").write_text(f"{digest.hexdigest()}  data/generated/{split}  seed={seed} n={len(claims)}\n", encoding="utf-8")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=["dev", "test"])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--n", type=int, default=30)
    a = ap.parse_args()
    out = generate(a.split, a.seed, a.n)
    print(f"generated {a.n} cases in {out}")


if __name__ == "__main__":
    main()
