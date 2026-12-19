"""Short, safe display excerpts for scans."""

import re

from app.models.enums import ScanKind
from app.models.scan import Scan

_WHITESPACE = re.compile(r"\s+")


def truncate(text: str, limit: int = 90) -> str:
    collapsed = _WHITESPACE.sub(" ", text).strip()
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 1].rstrip() + "…"


def scan_excerpt(scan: Scan) -> str:
    if scan.kind == ScanKind.message and scan.message_scan is not None:
        return truncate(scan.message_scan.content)
    if scan.kind == ScanKind.url and scan.url_scan is not None:
        return truncate(scan.url_scan.url_raw)
    return "(no content)"
