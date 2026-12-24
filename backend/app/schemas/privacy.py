"""Privacy and Security Centre schemas (feature 38)."""

from pydantic import BaseModel, Field

from app.schemas.profile import PrivacyOut


class PrivacyOverview(BaseModel):
    settings: PrivacyOut
    stored_scans: int
    stored_reports: int
    active_sessions: int
    retention_note: str


class PrivacyUpdate(BaseModel):
    ai_explanations_enabled: bool
    community_sharing: bool
    retention_months: int = Field(ge=1, le=24)


class DeleteDataRequest(BaseModel):
    confirm: bool = False
    # Destructive actions require re-authentication with the current
    # password (H3). The value is verified server-side and never logged.
    password: str = ""


class DeleteDataResult(BaseModel):
    deleted_scans: int
    deleted_reports: int
    revoked_sessions: int
    account_deleted: bool = True
