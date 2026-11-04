from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.permissions.permission_dependencies import get_permission_service
from app.modules.permissions.schemas.permission_request import (
    PermissionCreateRequest,
    PermissionStatusRequest,
    PermissionUpdateRequest,
)
from app.modules.permissions.schemas.permission_response import (
    PermissionListResult,
    PermissionResponse,
)
from app.modules.permissions.services.permission_service import PermissionService
from app.shared.pagination.page import PageParams
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()

PermissionId = Path(gt=0, description="Identificador del permiso")


@router.post(
    "",
    dependencies=[require_permission("permission.create")],
    response_model=ApiResponse[PermissionResponse],
    status_code=201,
    summary="Crear un permiso",
    responses=error_responses(401, 403, 409, 422, 500),
)
def create_permission(
    body: PermissionCreateRequest, service: PermissionService = Depends(get_permission_service)
):
    permission = service.create(body.name, body.description)
    return success_response(
        PermissionResponse.model_validate(permission), "Permiso creado correctamente", 201
    )


@router.get(
    "",
    dependencies=[require_permission("permission.read")],
    response_model=ApiResponse[PermissionListResult],
    summary="Listar permisos con paginación y filtros",
    responses=error_responses(401, 403, 422, 500),
)
def list_permissions(
    page_params: PageParams = Depends(),
    name: str | None = Query(
        default=None, min_length=1, max_length=120, description="Filtra por nombre (contiene)"
    ),
    is_active: bool | None = Query(default=None, description="Filtra por estado"),
    service: PermissionService = Depends(get_permission_service),
):
    permissions, total = service.list(name, is_active, page_params.page, page_params.page_size)
    result = PermissionListResult(
        items=[PermissionResponse.model_validate(p) for p in permissions],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Permisos obtenidos correctamente")


@router.get(
    "/{permission_id}",
    dependencies=[require_permission("permission.read")],
    response_model=ApiResponse[PermissionResponse],
    summary="Obtener un permiso por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_permission(
    permission_id: int = PermissionId, service: PermissionService = Depends(get_permission_service)
):
    return success_response(
        PermissionResponse.model_validate(service.get(permission_id)),
        "Permiso obtenido correctamente",
    )


@router.patch(
    "/{permission_id}",
    dependencies=[require_permission("permission.update")],
    response_model=ApiResponse[PermissionResponse],
    summary="Modificar la descripción de un permiso",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_permission(
    body: PermissionUpdateRequest,
    permission_id: int = PermissionId,
    service: PermissionService = Depends(get_permission_service),
):
    permission = service.update_description(permission_id, body.description)
    return success_response(
        PermissionResponse.model_validate(permission), "Permiso actualizado correctamente"
    )


@router.patch(
    "/{permission_id}/status",
    dependencies=[require_permission("permission.update")],
    response_model=ApiResponse[PermissionResponse],
    summary="Activar o desactivar un permiso",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_permission_status(
    body: PermissionStatusRequest,
    permission_id: int = PermissionId,
    service: PermissionService = Depends(get_permission_service),
):
    permission = service.set_status(permission_id, body.is_active)
    return success_response(
        PermissionResponse.model_validate(permission),
        "Estado del permiso actualizado correctamente",
    )
