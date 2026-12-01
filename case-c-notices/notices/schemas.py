"""The typed shapes the assistant works with. Pydantic checks every field, so a wrong type never gets through."""
from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

ROUTE_ID = r"^(M[1-4]|B[0-9]{2})$"


class StatusArgs(BaseModel):
    """Arguments of the get_trip_status tool."""
    route: str = Field(pattern=ROUTE_ID, description="Route id: M1 to M4, or B and two digits, such as B27")
    date: dt.date = Field(description="Service day, ISO format YYYY-MM-DD")


class RouteDisruption(BaseModel):
    """One disrupted route in a notice. Every number must equal the status data."""
    route: str = Field(pattern=ROUTE_ID)
    delay_minutes: int = Field(ge=0)
    cancelled_trips: int = Field(ge=0)
    reason_en: str | None = None
    reason_ar: str | None = None


class NoticeDraft(BaseModel):
    """What the model writes. The code checks it before anyone sees it."""
    date: dt.date
    disruptions: list[RouteDisruption]
    unavailable_routes: list[str] = Field(default_factory=list, description="Routes whose status could not be read")
    text_en: str = Field(min_length=20, max_length=2500)
    text_ar: str = Field(min_length=20, max_length=2500)
    policy_refs: list[str] = Field(default_factory=list, description="Policy sections the notice relies on, like P03.1")


class RightQuote(BaseModel):
    """A rider's right, quoted word for word from the policy by the code (never written by the model)."""
    ref: str
    quote_en: str
    quote_ar: str


class Notice(BaseModel):
    """The notice handed to a person for approval."""
    id: str
    date: dt.date
    routes: list[str]
    disruptions: list[RouteDisruption]
    unavailable_routes: list[str]
    text_en: str
    text_ar: str
    policy_refs: list[str]
    rights: list[RightQuote]
    status: Literal["pending_approval", "approved", "rejected", "no_notice_needed"] = "pending_approval"
    approved_by: str | None = None
    rejection_reason: str | None = None
    source: Literal["model", "template_fallback", "none"] = "model"
    attempts: int = 0
    checks_failed_before_repair: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
