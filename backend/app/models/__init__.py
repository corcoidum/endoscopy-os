"""Import every model here so Alembic sees complete Base.metadata."""

from app.models.appointment import (
    Appointment,
    AppointmentAdditionalExam,
    AppointmentHistoryEvent,
    AppointmentProcedure,
    ScheduleAdditionalSlot,
    ScheduleDateOverride,
    ScheduleResource,
)
from app.models.d1 import D1Attempt, D1Task
from app.models.iam import (
    IAM_SCHEMA,
    Permission,
    Role,
    RolePermission,
    StaffProfile,
    User,
    UserRole,
    UserSession,
)
from app.models.medication import (
    MedicationItem,
    MedicationReview,
    MedicationReviewRevision,
)
from app.models.patient import Patient, PatientHistoryEvent
from app.models.preparation import AppointmentPreparation
from app.models.procedure_execution import ProcedureExecution
from app.models.verification import PatientVerification

__all__ = [
    "IAM_SCHEMA",
    "Appointment",
    "AppointmentAdditionalExam",
    "AppointmentHistoryEvent",
    "AppointmentPreparation",
    "AppointmentProcedure",
    "D1Attempt",
    "D1Task",
    "MedicationItem",
    "MedicationReview",
    "MedicationReviewRevision",
    "Patient",
    "PatientHistoryEvent",
    "PatientVerification",
    "Permission",
    "ProcedureExecution",
    "Role",
    "RolePermission",
    "ScheduleAdditionalSlot",
    "ScheduleDateOverride",
    "ScheduleResource",
    "StaffProfile",
    "User",
    "UserRole",
    "UserSession",
]
