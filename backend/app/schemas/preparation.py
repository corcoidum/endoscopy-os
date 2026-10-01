from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.appointment import PreparationState, ReasonText, WorkflowState

GateCode = Literal["VERIFICATION", "MEDICATION"]
PreparationInvalidationType = Literal[
    "CORE_CHANGED", "VERIFICATION_CHANGED", "MEDICATION_CHANGED", "WITHDRAWN"
]


class PreparationWithdrawRequest(BaseModel):
    reason: ReasonText


class PreparationCheckResponse(BaseModel):
    code: GateCode
    label: str
    satisfied: bool
    state: str
    detail: str


class PreparationRecordResponse(BaseModel):
    id: UUID
    is_valid: bool
    # 준비 완료 당시 Gate 항목별 상태. 지금 값으로 다시 계산하지 않는다.
    gate_snapshot: dict[str, str]
    ready_by_user_id: UUID
    ready_by_name: str
    ready_at: datetime
    invalidated_at: datetime | None
    invalidated_by_name: str | None
    invalidation_type: PreparationInvalidationType | None
    invalidation_reason: str | None


class PreparationStatusResponse(BaseModel):
    appointment_id: UUID
    workflow_state: WorkflowState
    state: PreparationState
    checks: list[PreparationCheckResponse]
    # 지금 Gate를 모두 통과했고 아직 준비 완료가 아니면 true. 저장 시 Backend가 다시 판정한다.
    can_mark_ready: bool
    current: PreparationRecordResponse | None
    history: list[PreparationRecordResponse]
