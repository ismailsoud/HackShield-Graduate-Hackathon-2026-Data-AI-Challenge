"""VeriClaim demo portal - streamlit run ui/app.py"""

from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vericlaim import DATA_DIR, SYNTHETIC_DIR  # noqa: E402
from vericlaim.bench.perturb import PERTURBATIONS, base_claim  # noqa: E402
from vericlaim.orchestrator import Pipeline  # noqa: E402
from vericlaim.schemas import load_policies  # noqa: E402

REVIEWS = ROOT / "results" / "reviews.jsonl"
SOURCES = {
    "Reference cases (synthetic-dataset)": SYNTHETIC_DIR,
    "Generated dev split": DATA_DIR / "generated" / "dev",
    "Generated test split": DATA_DIR / "generated" / "test",
}
ROUTE_COLOR = {"automatic": "green", "human_review": "orange", "fraud_review": "red"}

st.set_page_config(page_title="VeriClaim - team E30", layout="wide")


@st.cache_resource
def pipeline() -> Pipeline:
    return Pipeline()


def load_source(folder: Path):
    claims = json.loads((folder / "claims.json").read_text(encoding="utf-8"))
    return claims, load_policies(folder / "policies.json")


st.title("VeriClaim - triage de sinistres traçable")
st.caption("Prototype équipe E30 · données 100 % synthétiques · l'arbitre ne lit que l'EvidenceStore")

tab_claim, tab_queue, tab_metrics = st.tabs(["Dossier", "File de revue humaine", "Évaluation"])

with tab_claim:
    c1, c2, c3 = st.columns([2, 2, 2])
    src = c1.selectbox("Source", list(SOURCES))
    claims, policies = load_source(SOURCES[src])
    ids = [c["claim_id"] for c in claims]
    cid = c2.selectbox("Dossier", ids)
    pert = c3.selectbox("Perturbation (cas dégradé)", ["aucune", *PERTURBATIONS])
    upload = st.file_uploader("…ou déposer un claim.json (pièces jointes en chemins absolus)", type="json")

    raw = next(c for c in claims if c["claim_id"] == cid)
    base_dir = SOURCES[src]
    if upload is not None:
        raw = json.loads(upload.read())
    tmp = Path(tempfile.mkdtemp())
    if pert != "aucune":
        if src.startswith("Reference"):
            raw = base_claim(cid)
        else:
            raw = dict(raw, attachments=[str((base_dir / a).resolve()) for a in raw["attachments"]])
        raw = PERTURBATIONS[pert][0](json.loads(json.dumps(raw)), tmp)
        base_dir = tmp

    res = pipeline().run(raw, base_dir, policies)
    d = res.decision

    st.subheader("1. Dossier entrant")
    st.json(raw, expanded=False)

    st.subheader("2. Spécialistes")
    trace = pd.DataFrame(res.trace)
    st.dataframe(trace[[c for c in ("step", "status", "latency_ms", "n_evidence", "errors") if c in trace]], width="stretch", hide_index=True)

    st.subheader("3. EvidenceStore")
    ev = pd.DataFrame([{"evidence_id": e.evidence_id, "source": e.source_type, "claim": e.claim, "confidence": e.confidence, "source_ref": e.source_ref} for e in res.store.evidences])
    cited = set(d.citations)
    ev.insert(0, "cité", ev["evidence_id"].isin(cited).map({True: "✅", False: ""}))
    st.dataframe(ev, width="stretch", hide_index=True)

    st.subheader("4. Décision")
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Décision", d.decision)
    m2.markdown(f"**Routage**<br><span style='color:{ROUTE_COLOR[d.route]};font-size:1.4em'>{d.route}</span>", unsafe_allow_html=True)
    m3.metric("Score de risque", f"{d.fraud_score:.2f}", d.fraud_risk, delta_color="off")
    m4.metric("Montant éligible", f"{d.eligible_amount_eur:g} EUR" if d.eligible_amount_eur is not None else "—")
    m5.metric("Confiance", f"{d.confidence:.2f}")
    if d.error_states:
        st.warning("États: " + ", ".join(s.value for s in d.error_states))
    st.markdown("**Explication** (chaque [référence] pointe vers l'EvidenceStore ou une clause)")
    st.info(d.explanation)
    with st.expander("Citations vérifiées"):
        for c in d.citations:
            e = res.store.get(c) or res.store.get(f"ev-contract-{c.lower()}")
            st.markdown(f"- `{c}` — {e.claim if e else '❌ introuvable'}")
    if res.citation_errors:
        st.error("Validateur de citations: " + "; ".join(res.citation_errors))
    if d.fraud_signals:
        st.markdown("**Signaux de risque** (un signal n'est pas une preuve de fraude)")
        for s in d.fraud_signals:
            st.markdown(f"- {s}")
    with st.expander("Projet de lettre"):
        st.text(d.letter)

    if d.needs_human_review:
        st.subheader("5. Revue humaine")
        with st.form("review"):
            action = st.radio("Décision du gestionnaire", ["confirmer", "accepter (covered)", "refuser (not_covered)", "demander des pièces"], horizontal=True)
            reason = st.text_input("Motif (obligatoire)")
            if st.form_submit_button("Enregistrer") and reason.strip():
                REVIEWS.parent.mkdir(exist_ok=True)
                with REVIEWS.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "claim_id": d.claim_id, "system_route": d.route, "action": action, "reason": reason}, ensure_ascii=False) + "\n")
                st.success("Revue enregistrée dans results/reviews.jsonl")

with tab_queue:
    st.subheader("Dossiers à revoir")
    rows = []
    for name, folder in SOURCES.items():
        cl, pol = load_source(folder)
        for raw in cl:
            r = pipeline().run(raw, folder, pol)
            if r.decision.needs_human_review:
                rows.append({"source": name.split(" (")[0], "claim_id": r.decision.claim_id, "route": r.decision.route, "risk": r.decision.fraud_risk, "score": r.decision.fraud_score, "états": ", ".join(s.value for s in r.decision.error_states)})
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    if REVIEWS.exists():
        st.subheader("Revues enregistrées")
        st.dataframe(pd.DataFrame([json.loads(x) for x in REVIEWS.read_text(encoding="utf-8").splitlines() if x]), width="stretch", hide_index=True)

with tab_metrics:
    for split in ("test", "dev", "reference"):
        p = ROOT / "results" / f"metrics-{split}.json"
        if not p.exists():
            continue
        m = json.loads(p.read_text(encoding="utf-8"))
        st.subheader(f"Split {split} (n={m['n']})")
        k = st.columns(6)
        k[0].metric("Exactitude bout-en-bout", m["end_to_end_accuracy"])
        k[1].metric("Routage", m["route_accuracy"])
        k[2].metric("Clauses requises citées", m["required_clause_recall"])
        k[3].metric("Citations invalides", m["invalid_citation_rate"])
        k[4].metric("F1 revue fraude", m["fraud_review"]["f1"])
        k[5].metric("Latence p95 (ms)", m["latency_ms"]["p95"])
        st.dataframe(pd.DataFrame(m["route_confusion"]).T, width="stretch")
        if m.get("errors"):
            st.dataframe(pd.DataFrame(m["errors"]), width="stretch", hide_index=True)
