"""Strict Pydantic contracts for AI explanation input/output (feature 25).

The AI response is validated against ``AiExplanationPayload`` before it can
enter the system. Anything malformed, over-long, empty, or citing unknown
rule ids is REJECTED and the deterministic explanation is shown instead
(AGENTS.md §6 AI protections; D-007).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

# Output bounds: a plain-language explanation is at most a few paragraphs.
MAX_EXPLANATION_CHARS = 2000
MAX_CITED_RULE_IDS = 40


class AiExplanationPayload(BaseModel):
    """Validated shape of the AI explainer's output.

    ``explanation`` must be non-empty plain text within bounds.
    ``cited_rule_ids`` is optional; when present every id must exist in the
    finding set supplied in the context (cross-checked by the client — the
    model can never invent evidence or sources).
    """

    model_config = ConfigDict(extra="forbid", strict=True)

    explanation: str = Field(min_length=1, max_length=MAX_EXPLANATION_CHARS)
    cited_rule_ids: list[str] = Field(default_factory=list, max_length=MAX_CITED_RULE_IDS)


class AiContextFinding(BaseModel):
    """One redacted finding in the prompt context.

    Only engine-authored metadata: rule id, category, title, severity,
    weight. NO user-submitted content, evidence snippets, URLs or PII.
    """

    model_config = ConfigDict(extra="forbid")

    rule_id: str
    category: str
    title: str
    severity: str
    weight: int


class AiExplanationContext(BaseModel):
    """Redacted, structured context sent to the AI provider.

    The provider explains THESE validated findings; it never sees the raw
    message/URL, so prompt-injection payloads in user content cannot reach
    the model at all (strongest injection defense: the data is absent).
    """

    model_config = ConfigDict(extra="forbid")

    scan_kind: str
    risk_score: int
    risk_level: str
    confidence: float
    scoring_version: str
    findings: list[AiContextFinding]
    contradicted_count: int = 0
    obfuscation_detected: bool = False