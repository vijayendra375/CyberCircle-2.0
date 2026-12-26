"""Request/response schemas for Feature 40 — CyberCircle Safety Assistant."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class SafetyAssistantRequest(BaseModel):
    """Request to the safety assistant.

    ``question`` is the user's natural-language question about digital safety.
    ``topic`` is an optional category hint that narrows the guidance.
    """

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=1000)
    topic: str | None = Field(default=None, max_length=60)


class SafetyAssistantResponse(BaseModel):
    """Response from the safety assistant."""

    model_config = ConfigDict(extra="forbid")

    answer: str
    topic: str | None = None
    status: str  # "ok" | "unavailable" | "error"
    message: str


class SafetyAssistantError(BaseModel):
    """Standard error envelope for the safety assistant."""

    model_config = ConfigDict(extra="forbid")

    error: dict
