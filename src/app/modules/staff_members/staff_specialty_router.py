from fastapi import APIRouter, Depends, Path, Response

from app.modules.auth.auth_dependencies import require_permission
from app.modules.specialties.schemas.specialty_response import SpecialtyResponse
from app.modules.staff_members.schemas.staff_specialty_schemas import StaffSpecialtyResponse
from app.modules.staff_members.services.staff_specialty_service import StaffSpecialtyService
from app.modules.staff_members.staff_member_dependencies import get_staff_specialty_service
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()

StaffMemberId = Path(gt=0, description="Identificador del miembro del personal")
SpecialtyId = Path(gt=0, description="Identificador de la especialidad")
BASE = "/staff-members/{staff_member_id}/specialties"


def _link(staff_member_id: int, specialty) -> StaffSpecialtyResponse:
    return StaffSpecialtyResponse(
        staff_member_id=staff_member_id, specialty=SpecialtyResponse.model_validate(specialty)
    )


@router.get(
    BASE,
    dependencies=[require_permission("staff_member.read")],
    response_model=ApiResponse[list[StaffSpecialtyResponse]],
    summary="Listar las especialidades de un miembro del personal",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_staff_specialties(
    staff_member_id: int = StaffMemberId,
    service: StaffSpecialtyService = Depends(get_staff_specialty_service),
):
    specialties = service.list(staff_member_id)
    return success_response(
        [_link(staff_member_id, s) for s in specialties], "Especialidades obtenidas correctamente"
    )


@router.put(
    BASE + "/{specialty_id}",
    dependencies=[require_permission("staff_member.assign_specialty")],
    response_model=ApiResponse[StaffSpecialtyResponse],
    summary="Asignar una especialidad de forma idempotente",
    responses={**error_responses(401, 403, 404, 409, 422, 500), 201: {"description": "Asociación creada"}},
)
def put_staff_specialty(
    response: Response,
    staff_member_id: int = StaffMemberId,
    specialty_id: int = SpecialtyId,
    service: StaffSpecialtyService = Depends(get_staff_specialty_service),
):
    specialty, created = service.put(staff_member_id, specialty_id)
    code = 201 if created else 200
    response.status_code = code
    message = "Especialidad asignada correctamente" if created else "La especialidad ya estaba asignada"
    return success_response(_link(staff_member_id, specialty), message, code)


@router.delete(
    BASE + "/{specialty_id}",
    dependencies=[require_permission("staff_member.remove_specialty")],
    response_model=ApiResponse[StaffSpecialtyResponse],
    summary="Quitar una especialidad de un miembro del personal",
    responses=error_responses(401, 403, 404, 422, 500),
)
def delete_staff_specialty(
    staff_member_id: int = StaffMemberId,
    specialty_id: int = SpecialtyId,
    service: StaffSpecialtyService = Depends(get_staff_specialty_service),
):
    specialty = service.remove(staff_member_id, specialty_id)
    return success_response(
        _link(staff_member_id, specialty), "Especialidad retirada correctamente"
    )
