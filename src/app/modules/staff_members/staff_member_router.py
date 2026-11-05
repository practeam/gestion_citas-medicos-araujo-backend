from typing import Literal

from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.staff_members.staff_member_dependencies import get_staff_member_service
from app.modules.staff_members.schemas.staff_member_request import (
    StaffMemberCreateRequest,
    StaffMemberStatusRequest,
    StaffMemberUpdateRequest,
)
from app.modules.staff_members.schemas.staff_member_response import StaffMemberListResult, StaffMemberResponse
from app.modules.staff_members.services.staff_member_service import StaffMemberService
from app.shared.pagination.page import PageParams, SortOrder
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()

StaffMemberId = Path(gt=0, description="Identificador del miembro del personal")


@router.post(
    "",
    dependencies=[require_permission("staff_member.create")],
    response_model=ApiResponse[StaffMemberResponse],
    status_code=201,
    summary="Registrar un miembro del personal a partir de una persona existente (correo y contraseña obligatorios)",
    responses=error_responses(401, 403, 409, 422, 500),
)
def create_staff_member(body: StaffMemberCreateRequest, service: StaffMemberService = Depends(get_staff_member_service)):
    staff_member, person = service.create(
        body.person_id, body.employee_number, body.hire_date, body.email, body.password
    )
    return success_response(
        StaffMemberResponse.build(staff_member, person), "Personal registrado correctamente", 201
    )


@router.get(
    "",
    dependencies=[require_permission("staff_member.read")],
    response_model=ApiResponse[StaffMemberListResult],
    summary="Listar personal con paginación, filtros y orden",
    responses=error_responses(401, 403, 422, 500),
)
def list_staff(
    page_params: PageParams = Depends(),
    name: str | None = Query(
        default=None, max_length=200, description="Busca por nombre y apellidos de la persona"
    ),
    document_number: str | None = Query(
        default=None, max_length=30, description="Documento de la persona (coincidencia exacta)"
    ),
    employee_number: str | None = Query(
        default=None, max_length=30, description="Número de miembro del personal (coincidencia exacta)"
    ),
    is_active: bool | None = Query(default=None, description="Filtra por estado"),
    sort_by: Literal["id", "created_at", "employee_number", "last_name"] = Query(default="id"),
    order: SortOrder = Query(default="asc"),
    service: StaffMemberService = Depends(get_staff_member_service),
):
    rows, total = service.list(
        name,
        "".join(document_number.split()).upper() if document_number else None,
        employee_number.strip().upper() if employee_number else None,
        is_active,
        sort_by,
        order,
        page_params.page,
        page_params.page_size,
    )
    result = StaffMemberListResult(
        items=[StaffMemberResponse.build(staff_member, person) for staff_member, person in rows],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Personals obtenidos correctamente")


@router.get(
    "/{staff_id}",
    dependencies=[require_permission("staff_member.read")],
    response_model=ApiResponse[StaffMemberResponse],
    summary="Obtener un miembro del personal por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_staff_member(staff_id: int = StaffMemberId, service: StaffMemberService = Depends(get_staff_member_service)):
    staff_member, person = service.get(staff_id)
    return success_response(StaffMemberResponse.build(staff_member, person), "Personal obtenido correctamente")


@router.patch(
    "/{staff_id}",
    dependencies=[require_permission("staff_member.update")],
    response_model=ApiResponse[StaffMemberResponse],
    summary="Actualizar los datos del personal (la contraseña es opcional)",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_staff_member(
    body: StaffMemberUpdateRequest,
    staff_id: int = StaffMemberId,
    service: StaffMemberService = Depends(get_staff_member_service),
):
    staff_member, person = service.update(staff_id, body.model_dump(exclude_unset=True))
    return success_response(
        StaffMemberResponse.build(staff_member, person), "Personal actualizado correctamente"
    )


@router.patch(
    "/{staff_id}/status",
    dependencies=[require_permission("staff_member.update")],
    response_model=ApiResponse[StaffMemberResponse],
    summary="Activar o desactivar un miembro del personal",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_staff_member_status(
    body: StaffMemberStatusRequest,
    staff_id: int = StaffMemberId,
    service: StaffMemberService = Depends(get_staff_member_service),
):
    staff_member, person = service.set_status(staff_id, body.is_active)
    return success_response(
        StaffMemberResponse.build(staff_member, person), "Estado del miembro del personal actualizado correctamente"
    )
