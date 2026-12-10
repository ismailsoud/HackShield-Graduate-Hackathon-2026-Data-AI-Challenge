"""Perturbations of a valid claim (used by tests and the demo).

Each function takes (claim_dict, workdir) and returns a new claim dict whose
attachment paths are absolute, so it can be run from any folder.
"""

from __future__ import annotations

import copy
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

from vericlaim import SYNTHETIC_DIR


def base_claim(claim_id: str = "CLM-SYN-001") -> dict:
    claims = json.loads((SYNTHETIC_DIR / "claims.json").read_text(encoding="utf-8"))
    c = copy.deepcopy(next(c for c in claims if c["claim_id"] == claim_id))
    c["attachments"] = [str((SYNTHETIC_DIR / a).resolve()) for a in c["attachments"]]
    return c


def drop_document(c: dict, wd: Path) -> dict:
    c["attachments"] = [a for a in c["attachments"] if not a.endswith((".txt", ".pdf"))]
    return c


def drop_image(c: dict, wd: Path) -> dict:
    c["attachments"] = [a for a in c["attachments"] if not a.endswith((".svg", ".png", ".jpg"))]
    return c


def shift_incident_date(c: dict, wd: Path, days: int = 10) -> dict:
    c["incident"]["date"] = (date.fromisoformat(c["incident"]["date"]) + timedelta(days=days)).isoformat()
    return c


def inflate_amount(c: dict, wd: Path, factor: float = 4.0) -> dict:
    c["estimated_amount_eur"] = c["estimated_amount_eur"] * factor
    return c


def corrupt_pdf(c: dict, wd: Path) -> dict:
    p = wd / "corrupt.pdf"
    p.write_bytes(b"%PDF-1.4\n\x00\x00garbage-not-a-pdf")
    return _replace_doc(c, p)


def blank_pdf(c: dict, wd: Path) -> dict:
    from vericlaim.bench.generate import write_pdf

    p = wd / "blank.pdf"
    write_pdf(p, None)
    return _replace_doc(c, p)


def tiny_image(c: dict, wd: Path) -> dict:
    from PIL import Image

    p = wd / "tiny.png"
    Image.new("RGB", (16, 16), "white").save(p)
    c["attachments"] = [a for a in c["attachments"] if not a.endswith(".svg")] + [str(p)]
    return c


def unsupported_file(c: dict, wd: Path) -> dict:
    p = wd / "scan.exe"
    p.write_bytes(b"MZ")
    c["attachments"].append(str(p))
    return c


def missing_file(c: dict, wd: Path) -> dict:
    c["attachments"].append(str(wd / "does-not-exist.svg"))
    return c


def unknown_policy(c: dict, wd: Path) -> dict:
    c["policy_id"] = "POL-DOES-NOT-EXIST"
    return c


def _replace_doc(c: dict, p: Path) -> dict:
    c["attachments"] = [a for a in c["attachments"] if not a.endswith((".txt", ".pdf"))] + [str(p)]
    return c


# name -> (function, expected route, expected error state or None)
PERTURBATIONS: dict[str, tuple[Callable[[dict, Path], dict], str, str | None]] = {
    "drop_document": (drop_document, "human_review", None),
    "drop_image": (drop_image, "human_review", None),
    "shift_incident_date": (shift_incident_date, "fraud_review", None),
    "inflate_amount": (inflate_amount, "fraud_review", None),
    "corrupt_pdf": (corrupt_pdf, "human_review", "extraction_failed"),
    "blank_pdf": (blank_pdf, "human_review", "low_quality"),
    "tiny_image": (tiny_image, "human_review", "low_quality"),
    "unsupported_file": (unsupported_file, "human_review", "invalid_input"),
    "missing_file": (missing_file, "human_review", "invalid_input"),
    "unknown_policy": (unknown_policy, "human_review", "invalid_input"),
}
