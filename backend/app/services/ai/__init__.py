"""AI explanation + assistant package (features 25 and 40).

Strict separation of concerns:
- ``schemas``: validated input/output contracts (the ONLY way AI text enters
  the system);
- ``context``: builds the redacted, injection-resistant prompt context from
  stored findings — never raw user content;
- ``groq``: the HTTP client with timeouts, bounded retries, strict response
  validation and rule-id cross-check (Groq OpenAI-compatible API);
- ``service``: orchestration — deterministic explanation is always the record
  of authority; AI text is an optional, labeled, cached addition;
- ``assistant``: the feature-40 Safety Assistant client (Q&A prompt,
  ``{"answer": string}`` contract) over the same redacted-context input.
"""

from app.services.ai.assistant import (
    AssistantAnswerPayload,
    AssistantExplainer,
    build_assistant_explainer,
)
from app.services.ai.context import build_explanation_context
from app.services.ai.groq import (
    AiCallOutcome,
    AiExplanationFailed,
    AiExplanationOk,
    GroqExplainer,
    build_explainer,
)
from app.services.ai.schemas import AiExplanationPayload
from app.services.ai.service import ExplainResult, explain_scan

__all__ = [
    "AiCallOutcome",
    "AiExplanationFailed",
    "AiExplanationOk",
    "AiExplanationPayload",
    "AssistantAnswerPayload",
    "AssistantExplainer",
    "ExplainResult",
    "GroqExplainer",
    "build_assistant_explainer",
    "build_explainer",
    "build_explanation_context",
    "explain_scan",
]
