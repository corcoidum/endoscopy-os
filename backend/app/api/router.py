from fastapi import APIRouter

from app.api.routers import (
    appointments,
    auth,
    d1,
    medications,
    patients,
    preparations,
    procedure_executions,
    schedule,
    staff_profiles,
    users,
    verifications,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(d1.router)
api_router.include_router(users.router)
api_router.include_router(patients.router)
api_router.include_router(appointments.router)
api_router.include_router(schedule.router)
api_router.include_router(verifications.router)
api_router.include_router(medications.router)
api_router.include_router(preparations.router)
api_router.include_router(procedure_executions.router)
api_router.include_router(staff_profiles.router)
