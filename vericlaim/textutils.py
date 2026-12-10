"""Small deterministic text helpers shared by the agents (FR + EN vocab)."""

from __future__ import annotations

import re
import unicodedata
from datetime import date

ZONES = ("front", "rear", "left_side", "right_side", "side")


def norm(text: str) -> str:
    """Lowercase + strip accents."""
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", norm(text)).strip("-") or "x"


_SIDE = r"(portiere|porte|door|aile|wing|fender|lateral|side|cote|flanc)"
_LEFT = r"(gauche|left)"
_RIGHT = r"(droite?|right)"
_FRONT = r"(pare-?chocs avant|front|avant|capot|hood|bonnet|calandre|grille|face)"
_REAR = r"(arriere|rear|back|coffre|trunk|hayon|tailgate)"


def zones_in(text: str) -> set[str]:
    """Coarse damage zones mentioned in a text. Side parts win over 'avant' (front door)."""
    zones: set[str] = set()
    for part in re.split(r"\bet\b|\band\b|[,;/]", norm(text)):
        if re.search(_SIDE, part):
            if re.search(_LEFT, part):
                zones.add("left_side")
            elif re.search(_RIGHT, part):
                zones.add("right_side")
            else:
                zones.add("side")
        elif re.search(_FRONT, part):
            zones.add("front")
        elif re.search(_REAR, part):
            zones.add("rear")
        elif re.search(_LEFT, part):
            zones.add("left_side")
        elif re.search(_RIGHT, part):
            zones.add("right_side")
    return zones


def zones_compatible(a: set[str], b: set[str]) -> bool:
    """Unknown zones are compatible; generic 'side' matches left or right side,
    but left_side vs right_side is a contradiction."""
    if not a or not b or a & b:
        return True
    sides = {"left_side", "right_side"}
    return ("side" in a and bool(b & sides)) or ("side" in b and bool(a & sides))


_SEVERITY_WORDS = [
    ("severe", r"(major|majeur|important|severe|grave|lourd|total|heavy|destroyed|detruit)"),
    ("minor", r"(minor|mineur|leger|light (damage|impact|scratch)|small (dent|scratch)|petit|low speed|faible vitesse|scratch|rayure)"),
    ("moderate", r"(moderate|modere|moyen|medium)"),
]

SEVERITY_RANK = {"none": 0, "minor": 1, "moderate": 2, "severe": 3}


def severity_in(text: str) -> str | None:
    t = norm(text)
    for label, pattern in _SEVERITY_WORDS:
        if re.search(pattern, t):
            return label
    return None


_NO_DAMAGE = r"(aucun dommage|sans dommage|no (visible |notable )?damage|intact|undamaged|pas de dommage)"


def says_no_damage(text: str) -> bool:
    return bool(re.search(_NO_DAMAGE, norm(text)))


_AMOUNT_LABELLED = re.compile(
    r"(montant total ttc|montant total|total ttc|total amount|amount|total|montant)\s*[:=]?\s*([0-9][0-9 .,']*)\s*(eur|€)?",
    re.I,
)
_AMOUNT_ANY = re.compile(r"([0-9][0-9 .,']*[0-9])\s*(eur|€)", re.I)


def parse_number(raw: str) -> float | None:
    s = raw.strip().replace("'", "").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if len(s.split(",")[-1]) in (1, 2) else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def find_amount(text: str) -> float | None:
    for m in _AMOUNT_LABELLED.finditer(norm(text)):
        val = parse_number(m.group(2))
        if val is not None and val > 0:
            return val
    m = _AMOUNT_ANY.search(norm(text))
    return parse_number(m.group(1)) if m else None


_ISO = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b")
_FR = re.compile(r"\b(\d{2})/(\d{2})/(20\d{2})\b")


def find_dates(text: str) -> list[date]:
    out: list[date] = []
    for y, m, d in _ISO.findall(text):
        try:
            out.append(date(int(y), int(m), int(d)))
        except ValueError:
            pass
    for d, m, y in _FR.findall(text):
        try:
            out.append(date(int(y), int(m), int(d)))
        except ValueError:
            pass
    return out


def field(text: str, *labels: str) -> str | None:
    """Value of a 'Label: value' line."""
    for label in labels:
        m = re.search(rf"^\s*{label}\s*:\s*(.+)$", text, re.I | re.M)
        if m:
            return m.group(1).strip()
    return None
