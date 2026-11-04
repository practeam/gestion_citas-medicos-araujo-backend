from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.roles.schemas.role_response import RoleResponse
from app.modules.staff_members.schemas.staff_role_schemas import (
    StaffRoleAssignRequest,
    StaffRoleResponse,
)
from app.modules.staff_members.services.staff_role_service import StaffRoleService
from app.modules.staff_members.staff_member_dependencies import get_staff_role_service
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

# Las rutas usan `/staff-members/...` según la spec 09 (el CRUD del personal vive en `/staff`).
router = APIRouter()

StaffMemberId = Path(gt=0, description="Identificador del miembro del personal")
RoleId = Path(gt=0, description="Identificador del rol")


def _link(staff_member_id: int, role) -> StaffRoleResponse:
    return StaffRoleResponse(staff_member_id=staff_member_id, role=RoleResponse.model_validate(role))


@router.get(
    "/staff-members/{staff_member_id}/roles",
    dependencies=[require_permission("staff_member.read")],
    response_model=ApiResponse[list[StaffRoleResponse]],
    summary="Listar los roles asignados a un miembro del personal",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_staff_roles(
    staff_member_id: int = StaffMemberId,
    include_inactive: bool = Query(
        default=False, description="Incluye asignaciones a roles que luego quedaron inactivos"
    ),
    service: StaffRoleService = Depends(get_staff_role_service),
):
    roles = service.list(staff_member_id, include_inactive)
    return success_response(
        [_link(staff_member_id, role) for role in roles], "Roles obtenidos correctamente"
    )


@router.post(
    "/staff-members/{staff_member_id}/roles",
    dependencies=[require_permission("staff_member.assign_role")],
    response_model=ApiResponse[StaffRoleResponse],
    status_code=201,
    summary="Asignar un rol a un miembro del personal",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def assign_staff_role(
    body: StaffRoleAssignRequest,
    staff_member_id: int = StaffMemberId,
    service: StaffRoleService = Depends(get_staff_role_service),
):
    role = service.assign(staff_member_id, body.role_id)
    return success_response(_link(staff_member_id, role), "Rol asignado correctamente", 201)


@router.delete(
    "/staff-members/{staff_member_id}/roles/{role_id}",
    dependencies=[require_permission("staff_member.remove_role")],
    response_model=ApiResponse[StaffRoleResponse],
    summary="Retirar un rol de un miembro del personal",
    responses=error_responses(401, 403, 404, 422, 500),
)
def remove_staff_role(
    staff_member_id: int = StaffMemberId,
    role_id: int = RoleId,
    service: StaffRoleService = Depends(get_staff_role_service),
):
    role = service.remove(staff_member_id, role_id)
    return success_response(_link(staff_member_id, role), "Rol retirado correctamente")
