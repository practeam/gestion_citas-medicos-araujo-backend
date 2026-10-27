from pydantic import BaseModel

from app.modules.specialties.schemas.specialty_response import SpecialtyResponse


class StaffSpecialtyResponse(BaseModel):
    """Asociación declarada en el sistema; no certifica ni autoriza procedimientos."""

    staff_member_id: int
    specialty: SpecialtyResponse
