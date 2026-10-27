from sqlalchemy.orm import Session

from app.modules.clinics.clinic_exceptions import ClinicNotFoundError
from app.modules.clinics.services.clinic_service import ClinicService
from app.modules.schedules.schedule_errors import InvalidScheduleError, ScheduleTargetNotFoundError
from app.modules.staff_members.services.staff_member_service import StaffMemberService
from app.modules.staff_members.staff_member_exceptions import StaffMemberNotFoundError


def ensure_single_target(clinic_id: int | None, staff_member_id: int | None) -> None:
    if (clinic_id is None) == (staff_member_id is None):
        raise InvalidScheduleError("Debe indicar exactamente uno de clinic_id o staff_member_id")


def ensure_target_exists(session: Session, clinic_id: int | None, staff_member_id: int | None) -> None:
    """El objetivo llega en el cuerpo, por lo que su ausencia es un dato inválido (422)."""
    try:
        if clinic_id is not None:
            ClinicService(session).get(clinic_id)
        else:
            StaffMemberService(session).get(staff_member_id)
    except (ClinicNotFoundError, StaffMemberNotFoundError) as exc:
        raise ScheduleTargetNotFoundError() from exc
