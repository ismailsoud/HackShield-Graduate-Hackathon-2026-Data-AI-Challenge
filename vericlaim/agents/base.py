"""Common interface for specialist agents.

Every specialist subclasses `Agent` and implements `_run`. Calling the agent never
raises: unexpected exceptions become AgentResult(status=ERROR), so the
orchestrator's graph always finishes.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from vericlaim.schemas import AgentResult, AgentStatus, Claim, Policy


@dataclass
class RunContext:
    """Shared, read-only context for one claim run."""

    policy: Policy | None = None
    extras: dict = field(default_factory=dict)


class Agent(ABC):
    name: str = "agent"

    @abstractmethod
    def _run(self, claim: Claim, ctx: RunContext) -> AgentResult: ...

    def __call__(self, claim: Claim, ctx: RunContext) -> AgentResult:
        start = time.perf_counter()
        try:
            result = self._run(claim, ctx)
        except Exception as exc:  # noqa: BLE001 - every failure must become a state
            result = AgentResult(agent=self.name, status=AgentStatus.ERROR, errors=[f"{type(exc).__name__}: {exc}"])
        result.latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return result
