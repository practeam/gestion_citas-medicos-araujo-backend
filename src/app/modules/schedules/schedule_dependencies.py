from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.schedules.services.schedule_exception_service import ScheduleExceptionService
from app.modules.schedules.services.schedule_override_service import ScheduleOverrideService
from app.modules.schedules.services.weekly_schedule_service import (
    ClinicScheduleService,
    StaffScheduleService,
)
from app.shared.database.session import get_db


def get_clinic_schedule_service(db: Session = Depends(get_db)) -> ClinicScheduleService:
    return ClinicScheduleService(db)


def get_staff_schedule_service(db: Session = Depends(get_db)) -> StaffScheduleService:
    return StaffScheduleService(db)


def get_schedule_exception_service(db: Session = Depends(get_db)) -> ScheduleExceptionService:
    return ScheduleExceptionService(db)


def get_schedule_override_service(db: Session = Depends(get_db)) -> ScheduleOverrideService:
    return ScheduleOverrideService(db)
