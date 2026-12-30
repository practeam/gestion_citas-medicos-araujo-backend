from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.appointments.models.appointment_detail_model import AppointmentDetail
from app.modules.appointments.models.appointment_model import Appointment
from app.modules.staff_members.models.staff_member_model import StaffMember
from app.shared.pagination.page import SortOrder

SORTABLE = {"id": Appointment.id, "starts_at": Appointment.starts_at, "created_at": Appointment.created_at}


class AppointmentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, appointment_id: int) -> Appointment | None:
        return self._session.get(Appointment, appointment_id)

    def get_for_update(self, appointment_id: int) -> Appointment | None:
        """Obtiene la cita bloqueando su fila (`SELECT ... FOR UPDATE`) y refrescando sus datos."""
        return self._session.scalars(
            select(Appointment)
            .where(Appointment.id == appointment_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).first()

    def add(self, appointment: Appointment) -> None:
        self._session.add(appointment)
        self._session.flush()

    def lock_staff_member(self, staff_member_id: int) -> None:
        """Serializa las reservas del mismo trabajador (`SELECT ... FOR UPDATE` en PostgreSQL).

        Dos reservas simultáneas no pueden pasar a la vez la comprobación de solapamiento: la
        segunda espera a que la primera confirme y luego ve su cita. SQLite ignora el bloqueo.
        """
        self._session.execute(
            select(StaffMember.id).where(StaffMember.id == staff_member_id).with_for_update()
        )

    def sum_detail_minutes(self, appointment_id: int) -> int:
        total = self._session.scalar(
            select(func.coalesce(func.sum(AppointmentDetail.duration_minutes), 0)).where(
                AppointmentDetail.appointment_id == appointment_id
            )
        )
        return int(total or 0)

    def list(
        self,
        patient_id: int | None,
        staff_member_id: int | None,
        status: str | None,
        starts_from: datetime | None,
        starts_to: datetime | None,
        sort_by: str,
        order: SortOrder,
        offset: int,
        limit: int,
        source: str | None = None,
    ) -> tuple[list[Appointment], int]:
        statement = select(Appointment)
        if patient_id is not None:
            statement = statement.where(Appointment.patient_id == patient_id)
        if staff_member_id is not None:
            statement = statement.where(Appointment.staff_member_id == staff_member_id)
        if status is not None:
            statement = statement.where(Appointment.status == status)
        if source is not None:
            statement = statement.where(Appointment.source == source)
        if starts_from is not None:
            statement = statement.where(Appointment.starts_at >= starts_from)
        if starts_to is not None:
            statement = statement.where(Appointment.starts_at < starts_to)

        column = SORTABLE[sort_by]
        direction = column.desc() if order == "desc" else column.asc()
        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        items = self._session.scalars(
            statement.order_by(direction, Appointment.id).offset(offset).limit(limit)
        ).all()
        return list(items), total
