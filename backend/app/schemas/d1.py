from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field

from app.schemas.appointment import AppointmentResponse

D1State = Literal[
    "POLICY_UNSET",
    "NOT_DUE",
    "PENDING",
    "IN_PROGRESS",
    "RECONTACT_REQUIRED",
    "RE_REVIEW_REQUIRED",
    "COMPLETED",
    "ENDED",
]


class D1AttemptRequest(BaseModel):
    task_id: UUID
    version: int = Field(ge=0)
    expected_fingerprint: str = Field(min_length=64, max_length=64)
    contact: Literal["PHONE", "SMS", "UNREACHABLE"]
    intent: Literal["PROCEED", "CHANGE", "CANCEL", "UNKNOWN"]
    state: Literal["IN_PROGRESS", "RECONTACT_REQUIRED", "COMPLETED"]
    fasting_confirmed: bool = False
    bowel_prep_confirmed: bool = False
    medication_confirmed: bool = False
    arrival_confirmed: bool = False
    assignee_user_id: UUID
    attempted_at: AwareDatetime
    recall_at: AwareDatetime | None = None
    memo: str = Field(default="", max_length=1000)


class D1AttemptResponse(BaseModel):
    id: UUID
    sequence: int
    appointment_version: int
    contact: str
    intent: str
    state: str
    fasting_confirmed: bool
    bowel_prep_confirmed: bool
    medication_confirmed: bool
    arrival_confirmed: bool
    assignee_user_id: UUID
    assignee_name: str
    recorded_by_name: str
    attempted_at: datetime
    recorded_at: datetime
    confirmed_at: datetime | None
    recall_at: datetime | None
    memo: str | None


class D1TaskResponse(BaseModel):
    id: UUID
    service_date: date
    due_date: date
    policy: str
    appointment_version: int
    version: int
    write_fingerprint: str
    closures: list[dict[str, str | int]]
    ended_at: datetime | None
    ended_reason: str | None
    ended_by_name: str | None
    attempts: list[D1AttemptResponse]


class D1AssigneeResponse(BaseModel):
    id: UUID
    name: str


class D1StatusResponse(BaseModel):
    appointment: AppointmentResponse
    policy: str | None
    warning: str | None
    due_date: date | None
    calendar_day_before: date
    state: D1State
    risk_reasons: list[str]
    current: D1TaskResponse | None
    history: list[D1TaskResponse]
    assignees: list[D1AssigneeResponse]


class D1QueueResponse(BaseModel):
    work_date: date
    policy: str | None
    warning: str | None
    items: list[D1StatusResponse]
