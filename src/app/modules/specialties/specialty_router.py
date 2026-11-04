from typing import Literal

from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.specialties.schemas.specialty_request import (
    SpecialtyCreateRequest,
    SpecialtyStatusRequest,
    SpecialtyUpdateRequest,
)
from app.modules.specialties.schemas.specialty_response import (
    SpecialtyListResult,
    SpecialtyResponse,
)
from app.modules.specialties.services.specialty_service import (
    SpecialtyService,
)
from app.modules.specialties.specialty_dependencies import (
    get_specialty_service,
)
from app.shared.pagination.page import PageParams, SortOrder
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()

SpecialtyId = Path(gt=0, description="Identificador de la especialidad")


@router.post(
    "",
    dependencies=[require_permission("specialty.create")],
    response_model=ApiResponse[SpecialtyResponse],
    status_code=201,
    summary="Crear una especialidad",
    responses=error_responses(401, 403, 409, 422, 500),
)
def create_specialty(
    body: SpecialtyCreateRequest,
    service: SpecialtyService = Depends(get_specialty_service),
):
    item = service.create(body.name, body.description)
    return success_response(
        SpecialtyResponse.model_validate(item), "Especialidad creada correctamente", 201
    )


@router.get(
    "",
    dependencies=[require_permission("specialty.read")],
    response_model=ApiResponse[SpecialtyListResult],
    summary="Listar especialidades con paginación, filtros y orden",
    responses=error_responses(401, 403, 422, 500),
)
def list_specialties(
    page_params: PageParams = Depends(),
    name: str | None = Query(
        default=None, min_length=1, max_length=120, description="Busca por nombre (contiene)"
    ),
    is_active: bool | None = Query(default=None, description="Filtra por estado"),
    sort_by: Literal["id", "name", "created_at"] = Query(default="id"),
    order: SortOrder = Query(default="asc"),
    service: SpecialtyService = Depends(get_specialty_service),
):
    items, total = service.list(
        name, is_active, sort_by, order, page_params.page, page_params.page_size
    )
    result = SpecialtyListResult(
        items=[SpecialtyResponse.model_validate(item) for item in items],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Especialidades obtenidas correctamente")


@router.get(
    "/{specialty_id}",
    dependencies=[require_permission("specialty.read")],
    response_model=ApiResponse[SpecialtyResponse],
    summary="Obtener una especialidad por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_specialty(
    specialty_id: int = SpecialtyId,
    service: SpecialtyService = Depends(get_specialty_service),
):
    return success_response(
        SpecialtyResponse.model_validate(service.get(specialty_id)),
        "Especialidad obtenida correctamente",
    )


@router.patch(
    "/{specialty_id}",
    dependencies=[require_permission("specialty.update")],
    response_model=ApiResponse[SpecialtyResponse],
    summary="Modificar nombre y descripción de una especialidad",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_specialty(
    body: SpecialtyUpdateRequest,
    specialty_id: int = SpecialtyId,
    service: SpecialtyService = Depends(get_specialty_service),
):
    item = service.update(specialty_id, body.model_dump(exclude_unset=True))
    return success_response(
        SpecialtyResponse.model_validate(item), "Especialidad actualizada correctamente"
    )


@router.patch(
    "/{specialty_id}/status",
    dependencies=[require_permission("specialty.update")],
    response_model=ApiResponse[SpecialtyResponse],
    summary="Activar o desactivar una especialidad",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_specialty_status(
    body: SpecialtyStatusRequest,
    specialty_id: int = SpecialtyId,
    service: SpecialtyService = Depends(get_specialty_service),
):
    item = service.set_status(specialty_id, body.is_active)
    return success_response(
        SpecialtyResponse.model_validate(item),
        "Estado de la especialidad actualizado correctamente",
    )
