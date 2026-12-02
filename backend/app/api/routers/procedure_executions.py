from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import Principal, require_permission, verify_csrf
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.procedure_execution import (
    ProcedureExecutionResponse,
    SaveProcedureExecution,
)
from app.services import procedure_executions as service

router = APIRouter(prefix="/appointments/{appointment_id}/execution", tags=["procedure-executions"])
reader = require_permission("appointment.read")
writer = require_permission("procedure.write")


@router.get("", response_model=ProcedureExecutionResponse | None)
def get_execution(
    appointment_id: UUID,
    principal: Principal = Depends(reader),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProcedureExecutionResponse | None:
    return service.get_execution(
        db, appointment_id, settings, can_view_notes="procedure.write" in principal.permissions
    )


@router.post("", status_code=201, response_model=ProcedureExecutionResponse,
             dependencies=[Depends(verify_csrf)])
def save_execution(
    appointment_id: UUID,
    payload: SaveProcedureExecution,
    principal: Principal = Depends(writer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProcedureExecutionResponse:
    try:
        result = service.save_execution(db, appointment_id, payload, principal.user.id, settings)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) == (
            "uq_procedure_executions_appointment_id"
        ):
            raise service.already_recorded() from exc
        raise
    return result
