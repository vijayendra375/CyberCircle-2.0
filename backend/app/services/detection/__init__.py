"""Detection engine package.

Pure, testable rule functions for message and URL safety analysis.
No I/O, no external dependencies, deterministic output.
"""

from app.services.detection.compare import compare_messages, compare_urls
from app.services.detection.message import analyze_message
from app.services.detection.models import (
    DetectionResult,
    Evidence,
    Finding,
    RiskAssessment,
)
from app.services.detection.url import analyze_url

__all__ = [
    "DetectionResult",
    "Evidence",
    "Finding",
    "RiskAssessment",
    "analyze_message",
    "analyze_url",
    "compare_messages",
    "compare_urls",
]