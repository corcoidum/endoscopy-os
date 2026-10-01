from __future__ import annotations

from uuid import UUID

from app.models import AppointmentPreparation
from app.schemas.preparation import (
    PreparationCheckResponse,
    PreparationRecordResponse,
    PreparationStatusResponse,
)
from app.services.preparations import ACTIVE_WORKFLOW_STATE, PreparationStatus


def present_record(
    item: AppointmentPreparation, user_names: dict[UUID, str]
) -> PreparationRecordResponse:
    invalidated_by = item.invalidated_by_user_id
    return PreparationRecordResponse(
        id=item.id,
        is_valid=item.is_valid,
        gate_snapshot={key: str(value) for key, value in item.gate_snapshot.items()},
        ready_by_user_id=item.ready_by_user_id,
        ready_by_name=user_names.get(item.ready_by_user_id, "알 수 없는 사용자"),
        ready_at=item.ready_at,
        invalidated_at=item.invalidated_at,
        invalidated_by_name=user_names.get(invalidated_by) if invalidated_by else None,
        invalidation_type=item.invalidation_type,
        invalidation_reason=item.invalidation_reason,
    )


def present_preparation(status: PreparationStatus) -> PreparationStatusResponse:
    records = [present_record(item, status.user_names) for item in status.records]
    current = next((record for record in records if record.is_valid), None)
    return PreparationStatusResponse(
        appointment_id=status.appointment.id,
        workflow_state=status.appointment.workflow_state,
        state=status.state,
        checks=[
            PreparationCheckResponse(
                code=item.code,
                label=item.label,
                satisfied=item.satisfied,
                state=item.state,
                detail=item.detail,
            )
            for item in status.checks
        ],
        can_mark_ready=(
            status.appointment.workflow_state == ACTIVE_WORKFLOW_STATE
            and status.state != "READY"
            and all(item.satisfied for item in status.checks)
        ),
        current=current,
        history=records,
    )
