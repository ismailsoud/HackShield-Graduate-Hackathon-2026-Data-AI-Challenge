"""Document specialist: repair estimates (txt / PDF) -> ev-pdf-* evidences.

Text layer via pypdf; scanned PDFs fall back to OCR (pytesseract) when the
tesseract binary is available, otherwise the document is `low_quality`.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from vericlaim.agents.base import Agent, RunContext
from vericlaim.schemas import AgentResult, AgentStatus, Claim, Evidence
from vericlaim.textutils import field, find_amount, find_dates, slug, zones_in

STATUS_RANK = {AgentStatus.OK: 0, AgentStatus.LOW_QUALITY: 1, AgentStatus.EXTRACTION_FAILED: 2, AgentStatus.ERROR: 3}


def read_text(path: Path) -> tuple[str, AgentStatus, str | None]:
    """Return (text, status, error)."""
    if path.suffix.lower() == ".txt":
        try:
            return path.read_text(encoding="utf-8"), AgentStatus.OK, None
        except UnicodeDecodeError as exc:
            return "", AgentStatus.EXTRACTION_FAILED, f"{path.name}: not valid text ({exc.reason})"
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        text = "\n".join((p.extract_text() or "") for p in reader.pages)
    except Exception as exc:  # corrupt / not a PDF
        return "", AgentStatus.EXTRACTION_FAILED, f"{path.name}: unreadable PDF ({type(exc).__name__})"
    if text.strip():
        return text, AgentStatus.OK, None
    ocr = _ocr(path)
    if ocr:
        return ocr, AgentStatus.OK, None
    return "", AgentStatus.LOW_QUALITY, f"{path.name}: no text layer and OCR unavailable or empty"


def _ocr(path: Path) -> str:
    if not shutil.which("tesseract"):
        return ""
    try:  # pragma: no cover - depends on local binaries
        import pytesseract
        from pypdf import PdfReader

        out = []
        for page in PdfReader(str(path)).pages:
            for img in page.images:
                from io import BytesIO

                from PIL import Image

                out.append(pytesseract.image_to_string(Image.open(BytesIO(img.data)), lang="fra+eng"))
        return "\n".join(out)
    except Exception:
        return ""


class DocumentAgent(Agent):
    name = "document"

    def _run(self, claim: Claim, ctx: RunContext) -> AgentResult:
        docs = [a for a in claim.attachments if a.type == "pdf"]
        evidences: list[Evidence] = []
        errors: list[str] = []
        worst = AgentStatus.OK
        for i, att in enumerate(docs):
            path = claim.resolve(att)
            suffix = "" if i == 0 else f"-{i + 1}"
            prefix = f"ev-pdf-estimate{suffix}"
            text, status, err = read_text(path) if path.exists() else ("", AgentStatus.EXTRACTION_FAILED, f"{att.path}: missing")
            if err:
                errors.append(err)
            if status is not AgentStatus.OK:
                worst = max(worst, status, key=STATUS_RANK.get)
                continue

            amount = find_amount(text)
            dates = find_dates(field(text, "Date du devis", "Date", "Estimate date") or text)
            zone_txt = field(text, "Zone", "Zones", "Parts", "Pieces") or ""
            ref = field(text, "Reference", "Ref", "Numero") or path.stem
            src = f"{att.path}"
            if amount is None and not dates:
                errors.append(f"{att.path}: no amount or date found")
                worst = max(worst, AgentStatus.EXTRACTION_FAILED, key=STATUS_RANK.get)
                continue
            if amount is not None:
                evidences.append(
                    Evidence(
                        evidence_id=f"{prefix}-amount",
                        source_type="pdf",
                        source_ref=f"{src}#montant",
                        claim=f"Le devis de reparation {ref} indique un montant de {amount:g} EUR TTC.",
                        confidence=0.95,
                        attributes={"amount_eur": amount, "reference": ref},
                    )
                )
            else:
                errors.append(f"{att.path}: amount not found")
                worst = max(worst, AgentStatus.EXTRACTION_FAILED, key=STATUS_RANK.get)
            if dates:
                evidences.append(
                    Evidence(
                        evidence_id=f"{prefix}-date",
                        source_type="pdf",
                        source_ref=f"{src}#date",
                        claim=f"Le devis {ref} est date du {dates[0].isoformat()}.",
                        confidence=0.95,
                        attributes={"estimate_date": dates[0].isoformat(), "reference": ref},
                    )
                )
            if zone_txt:
                evidences.append(
                    Evidence(
                        evidence_id=f"{prefix}-zone",
                        source_type="pdf",
                        source_ref=f"{src}#zone",
                        claim=f"Le devis {ref} porte sur: {zone_txt}.",
                        confidence=0.9,
                        attributes={"zone_text": zone_txt, "zones": sorted(zones_in(zone_txt)), "reference": ref},
                    )
                )
        if not docs:
            return AgentResult(agent=self.name, status=AgentStatus.OK, errors=["no document attached"])
        return AgentResult(agent=self.name, status=worst, evidences=evidences, errors=errors)


__all__ = ["DocumentAgent", "read_text", "slug"]
