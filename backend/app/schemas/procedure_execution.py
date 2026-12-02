from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

ProcedureOutcome = Literal["COMPLETED", "ABORTED", "NOT_PERFORMED"]
ExecutionStatus = Literal["COMPLETED", "PARTIAL", "ABORTED"]
BowelPreparation = Literal["ADEQUATE", "INADEQUATE", "NOT_ASSESSED"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class SaveProcedureExecution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_version: int = Field(ge=1)
    upper_outcome: ProcedureOutcome | None = None
    colon_outcome: ProcedureOutcome | None = None
    started_at: AwareDatetime
    ended_at: AwareDatetime
    bowel_preparation: BowelPreparation | None = None
    interruption_reason: ShortText | None = None
    memo: ShortText | None = None


class ProcedureExecutionResponse(BaseModel):
    id: UUID
    status: ExecutionStatus
    upper_outcome: ProcedureOutcome | None
    colon_outcome: ProcedureOutcome | None
    started_at: datetime
    ended_at: datetime
    bowel_preparation: BowelPreparation | None
    interruption_reason: str | None
    memo: str | None
    recorded_by_name: str
    recorded_at: datetime
