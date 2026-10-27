from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.appointments.models.appointment_detail_model import AppointmentDetail


class AppointmentDetailRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, appointment_id: int, detail_id: int) -> AppointmentDetail | None:
        return self._session.scalars(
            select(AppointmentDetail).where(
                AppointmentDetail.id == detail_id, AppointmentDetail.appointment_id == appointment_id
            )
        ).first()

    def list(self, appointment_id: int) -> list[AppointmentDetail]:
        statement = (
            select(AppointmentDetail)
            .where(AppointmentDetail.appointment_id == appointment_id)
            .order_by(AppointmentDetail.id)
        )
        return list(self._session.scalars(statement).all())

    def add(self, detail: AppointmentDetail) -> None:
        self._session.add(detail)
        self._session.flush()

    def delete(self, detail: AppointmentDetail) -> None:
        self._session.delete(detail)
        self._session.flush()

    def sum_minutes(self, appointment_id: int, exclude_id: int | None = None) -> int:
        statement = select(func.coalesce(func.sum(AppointmentDetail.duration_minutes), 0)).where(
            AppointmentDetail.appointment_id == appointment_id
        )
        if exclude_id is not None:
            statement = statement.where(AppointmentDetail.id != exclude_id)
        return int(self._session.scalar(statement) or 0)
