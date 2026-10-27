from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.appointments.services.appointment_detail_service import AppointmentDetailService
from app.modules.appointments.services.appointment_service import AppointmentService
from app.shared.database.session import get_db


def get_appointment_service(db: Session = Depends(get_db)) -> AppointmentService:
    return AppointmentService(db)


def get_appointment_detail_service(db: Session = Depends(get_db)) -> AppointmentDetailService:
    return AppointmentDetailService(db)
