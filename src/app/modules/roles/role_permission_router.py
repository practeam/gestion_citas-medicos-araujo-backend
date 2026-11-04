from fastapi import APIRouter, Depends, Path

from app.modules.auth.auth_dependencies import require_permission
from app.modules.permissions.schemas.permission_response import PermissionResponse
from app.modules.roles.role_dependencies import get_role_permission_service
from app.modules.roles.schemas.role_permission_schemas import (
    RolePermissionAssignRequest,
    RolePermissionResponse,
)
from app.modules.roles.schemas.role_response import RoleResponse
from app.modules.roles.services.role_permission_service import RolePermissionService
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

# Rutas completas según la spec 10; se incluye sin prefijo en `api/routes.py`.
router = APIRouter()

RoleId = Path(gt=0, description="Identificador del rol")
PermissionId = Path(gt=0, description="Identificador del permiso")


def _link(role_id: int, permission) -> RolePermissionResponse:
    return RolePermissionResponse(
        role_id=role_id, permission=PermissionResponse.model_validate(permission)
    )


@router.get(
    "/roles/{role_id}/permissions",
    dependencies=[require_permission("role.read")],
    response_model=ApiResponse[list[RolePermissionResponse]],
    summary="Listar los permisos asignados a un rol",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_role_permissions(
    role_id: int = RoleId, service: RolePermissionService = Depends(get_role_permission_service)
):
    permissions = service.list_permissions(role_id)
    return success_response(
        [_link(role_id, p) for p in permissions], "Permisos obtenidos correctamente"
    )


@router.post(
    "/roles/{role_id}/permissions",
    dependencies=[require_permission("role.assign_permission")],
    response_model=ApiResponse[RolePermissionResponse],
    status_code=201,
    summary="Asignar un permiso a un rol",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def assign_role_permission(
    body: RolePermissionAssignRequest,
    role_id: int = RoleId,
    service: RolePermissionService = Depends(get_role_permission_service),
):
    permission = service.assign(role_id, body.permission_id)
    return success_response(_link(role_id, permission), "Permiso asignado correctamente", 201)


@router.delete(
    "/roles/{role_id}/permissions/{permission_id}",
    dependencies=[require_permission("role.remove_permission")],
    response_model=ApiResponse[RolePermissionResponse],
    summary="Retirar un permiso de un rol",
    responses=error_responses(401, 403, 404, 422, 500),
)
def remove_role_permission(
    role_id: int = RoleId,
    permission_id: int = PermissionId,
    service: RolePermissionService = Depends(get_role_permission_service),
):
    permission = service.remove(role_id, permission_id)
    return success_response(_link(role_id, permission), "Permiso retirado correctamente")


@router.get(
    "/permissions/{permission_id}/roles",
    dependencies=[require_permission("permission.read")],
    response_model=ApiResponse[list[RoleResponse]],
    summary="Consultar los roles que tienen un permiso",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_permission_roles(
    permission_id: int = PermissionId,
    service: RolePermissionService = Depends(get_role_permission_service),
):
    roles = service.list_roles(permission_id)
    return success_response(
        [RoleResponse.model_validate(r) for r in roles], "Roles obtenidos correctamente"
    )
