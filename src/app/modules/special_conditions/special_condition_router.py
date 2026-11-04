from typing import Literal

from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.special_conditions.schemas.special_condition_request import (
    SpecialConditionCreateRequest,
    SpecialConditionStatusRequest,
    SpecialConditionUpdateRequest,
)
from app.modules.special_conditions.schemas.special_condition_response import (
    SpecialConditionListResult,
    SpecialConditionResponse,
)
from app.modules.special_conditions.services.special_condition_service import (
    SpecialConditionService,
)
from app.modules.special_conditions.special_condition_dependencies import (
    get_special_condition_service,
)
from app.shared.pagination.page import PageParams, SortOrder
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()

SpecialConditionId = Path(gt=0, description="Identificador de la condición especial")


@router.post(
    "",
    dependencies=[require_permission("special_condition.create")],
    response_model=ApiResponse[SpecialConditionResponse],
    status_code=201,
    summary="Crear una condición especial",
    responses=error_responses(401, 403, 409, 422, 500),
)
def create_special_condition(
    body: SpecialConditionCreateRequest,
    service: SpecialConditionService = Depends(get_special_condition_service),
):
    item = service.create(body.name, body.description)
    return success_response(
        SpecialConditionResponse.model_validate(item), "Condición especial creada correctamente", 201
    )


@router.get(
    "",
    dependencies=[require_permission("special_condition.read")],
    response_model=ApiResponse[SpecialConditionListResult],
    summary="Listar condiciones especiales con paginación, filtros y orden",
    responses=error_responses(401, 403, 422, 500),
)
def list_special_conditions(
    page_params: PageParams = Depends(),
    name: str | None = Query(
        default=None, min_length=1, max_length=120, description="Busca por nombre (contiene)"
    ),
    is_active: bool | None = Query(default=None, description="Filtra por estado"),
    sort_by: Literal["id", "name", "created_at"] = Query(default="id"),
    order: SortOrder = Query(default="asc"),
    service: SpecialConditionService = Depends(get_special_condition_service),
):
    items, total = service.list(
        name, is_active, sort_by, order, page_params.page, page_params.page_size
    )
    result = SpecialConditionListResult(
        items=[SpecialConditionResponse.model_validate(item) for item in items],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Condiciones especiales obtenidas correctamente")


@router.get(
    "/{special_condition_id}",
    dependencies=[require_permission("special_condition.read")],
    response_model=ApiResponse[SpecialConditionResponse],
    summary="Obtener una condición especial por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_special_condition(
    special_condition_id: int = SpecialConditionId,
    service: SpecialConditionService = Depends(get_special_condition_service),
):
    return success_response(
        SpecialConditionResponse.model_validate(service.get(special_condition_id)),
        "Condición especial obtenida correctamente",
    )


@router.patch(
    "/{special_condition_id}",
    dependencies=[require_permission("special_condition.update")],
    response_model=ApiResponse[SpecialConditionResponse],
    summary="Modificar nombre y descripción de una condición especial",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_special_condition(
    body: SpecialConditionUpdateRequest,
    special_condition_id: int = SpecialConditionId,
    service: SpecialConditionService = Depends(get_special_condition_service),
):
    item = service.update(special_condition_id, body.model_dump(exclude_unset=True))
    return success_response(
        SpecialConditionResponse.model_validate(item), "Condición especial actualizada correctamente"
    )


@router.patch(
    "/{special_condition_id}/status",
    dependencies=[require_permission("special_condition.update")],
    response_model=ApiResponse[SpecialConditionResponse],
    summary="Activar o desactivar una condición especial",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_special_condition_status(
    body: SpecialConditionStatusRequest,
    special_condition_id: int = SpecialConditionId,
    service: SpecialConditionService = Depends(get_special_condition_service),
):
    item = service.set_status(special_condition_id, body.is_active)
    return success_response(
        SpecialConditionResponse.model_validate(item),
        "Estado de la condición especial actualizado correctamente",
    )
