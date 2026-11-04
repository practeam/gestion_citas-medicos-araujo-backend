from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.roles.role_dependencies import get_role_service
from app.modules.roles.schemas.role_request import (
    RoleCreateRequest,
    RoleStatusRequest,
    RoleUpdateRequest,
)
from app.modules.roles.schemas.role_response import RoleListResult, RoleResponse
from app.modules.roles.services.role_service import RoleService
from app.shared.pagination.page import PageParams
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()

RoleId = Path(gt=0, description="Identificador del rol")


@router.post(
    "",
    dependencies=[require_permission("role.create")],
    response_model=ApiResponse[RoleResponse],
    status_code=201,
    summary="Crear un rol",
    responses=error_responses(401, 403, 409, 422, 500),
)
def create_role(body: RoleCreateRequest, service: RoleService = Depends(get_role_service)):
    role = service.create(body.name, body.description)
    return success_response(RoleResponse.model_validate(role), "Rol creado correctamente", 201)


@router.get(
    "",
    dependencies=[require_permission("role.read")],
    response_model=ApiResponse[RoleListResult],
    summary="Listar roles con paginación y filtros",
    responses=error_responses(401, 403, 422, 500),
)
def list_roles(
    page_params: PageParams = Depends(),
    name: str | None = Query(
        default=None, min_length=1, max_length=80, description="Filtra por nombre (contiene)"
    ),
    is_active: bool | None = Query(default=None, description="Filtra por estado"),
    service: RoleService = Depends(get_role_service),
):
    roles, total = service.list(name, is_active, page_params.page, page_params.page_size)
    result = RoleListResult(
        items=[RoleResponse.model_validate(role) for role in roles],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Roles obtenidos correctamente")


@router.get(
    "/{role_id}",
    dependencies=[require_permission("role.read")],
    response_model=ApiResponse[RoleResponse],
    summary="Obtener un rol por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_role(role_id: int = RoleId, service: RoleService = Depends(get_role_service)):
    return success_response(
        RoleResponse.model_validate(service.get(role_id)), "Rol obtenido correctamente"
    )


@router.patch(
    "/{role_id}",
    dependencies=[require_permission("role.update")],
    response_model=ApiResponse[RoleResponse],
    summary="Modificar nombre y descripción de un rol",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_role(
    body: RoleUpdateRequest,
    role_id: int = RoleId,
    service: RoleService = Depends(get_role_service),
):
    role = service.update(role_id, body.model_dump(exclude_unset=True))
    return success_response(RoleResponse.model_validate(role), "Rol actualizado correctamente")


@router.patch(
    "/{role_id}/status",
    dependencies=[require_permission("role.update")],
    response_model=ApiResponse[RoleResponse],
    summary="Activar o desactivar un rol",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_role_status(
    body: RoleStatusRequest,
    role_id: int = RoleId,
    service: RoleService = Depends(get_role_service),
):
    role = service.set_status(role_id, body.is_active)
    return success_response(
        RoleResponse.model_validate(role), "Estado del rol actualizado correctamente"
    )
