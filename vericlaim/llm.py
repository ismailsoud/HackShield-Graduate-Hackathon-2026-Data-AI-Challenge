"""Optional LLM layer (local Ollama via LiteLLM): rewrites the arbiter's explanation.

The LLM never decides. Its text is re-validated by vericlaim.citations; an output
citing a non-existent id (or unsupported number/date) is rejected and regenerated
(max 2 retries), then the deterministic template is kept. Enabled with
VERICLAIM_LLM=1 (ignored when VERICLAIM_OFFLINE=1).
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Callable

from vericlaim import citations
from vericlaim.schemas import Decision, EvidenceStore

LLMFn = Callable[[str], str]

PROMPT = """Tu es redacteur pour un assureur. Reecris l'explication ci-dessous en francais clair (3 phrases max).
REGLES STRICTES:
- garde EXACTEMENT les references entre crochets, ex: [ev-pdf-estimate-amount] ou [C-01];
- n'ajoute AUCUN identifiant, montant ou date qui n'est pas deja dans l'explication;
- ne parle jamais de fraude averee: un signal n'est pas une preuve.
Identifiants autorises: {ids}

Explication:
{explanation}

Reponds uniquement avec le texte reecrit."""


@dataclass
class LLMOutcome:
    used: bool = False
    attempts: int = 0
    rejected: list[str] = field(default_factory=list)
    latency_ms: float = 0.0
    tokens: int = 0
    error: str | None = None


def enabled() -> bool:
    return os.getenv("VERICLAIM_LLM", "0") == "1" and os.getenv("VERICLAIM_OFFLINE", "0") != "1"


def ollama_fn(model: str | None = None) -> LLMFn:
    model = model or os.getenv("LLM_MODEL") or "ollama/qwen2.5:3b"

    def call(prompt: str) -> str:
        import litellm

        resp = litellm.completion(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            timeout=float(os.getenv("VERICLAIM_LLM_TIMEOUT", "60")),
            api_base=os.getenv("OLLAMA_API_BASE", "http://localhost:11434"),
        )
        call.tokens = getattr(resp, "usage", None).total_tokens if getattr(resp, "usage", None) else 0  # type: ignore[attr-defined]
        return resp.choices[0].message.content.strip()

    call.tokens = 0  # type: ignore[attr-defined]
    return call


def rewrite(decision: Decision, store: EvidenceStore, contract_ids: set[str], fn: LLMFn | None = None, max_retries: int = 2) -> tuple[Decision, LLMOutcome]:
    out = LLMOutcome()
    fn = fn or ollama_fn()
    prompt = PROMPT.format(ids=", ".join(decision.citations), explanation=decision.explanation)
    start = time.perf_counter()
    for _ in range(max_retries + 1):
        out.attempts += 1
        try:
            text = fn(prompt)
            out.tokens += getattr(fn, "tokens", 0) or 0
        except Exception as exc:  # model down / timeout -> keep template
            out.error = f"{type(exc).__name__}: {exc}"
            break
        candidate = decision.model_copy(update={"explanation": text})
        rep = citations.validate(candidate, store, contract_ids)
        if rep.valid:
            out.used = True
            out.latency_ms = round((time.perf_counter() - start) * 1000, 1)
            return candidate, out
        out.rejected.append("; ".join(rep.errors))
        prompt += "\n\nTa reponse precedente a ete REJETEE: " + "; ".join(rep.errors) + ". Corrige."
    out.latency_ms = round((time.perf_counter() - start) * 1000, 1)
    return decision, out
