from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.procedures.procedure_dependencies import get_procedure_service
from app.modules.procedures.schemas.procedure_request import (
    ProcedureCreateRequest,
    ProcedureStatusRequest,
    ProcedureUpdateRequest,
)
from app.modules.procedures.schemas.procedure_response import (
    ProcedureListResult,
    ProcedureResponse,
)
from app.modules.procedures.services.procedure_service import ProcedureService
from app.shared.pagination.page import PageParams, SortOrder
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()

ProcedureId = Path(gt=0, le=2_147_483_647, description="Identificador del procedimiento")


@router.post(
    "",
    dependencies=[require_permission("procedure.create")],
    response_model=ApiResponse[ProcedureResponse],
    status_code=201,
    summary="Crear un procedimiento",
    responses=error_responses(401, 403, 409, 422, 500),
)
def create_procedure(
    body: ProcedureCreateRequest,
    service: ProcedureService = Depends(get_procedure_service),
):
    item = service.create(
        name=body.name,
        base_price=body.base_price,
        base_duration_minutes=body.base_duration_minutes,
        code=body.code,
        parent_procedure_id=body.parent_procedure_id,
        description=body.description,
    )
    return success_response(
        ProcedureResponse.model_validate(item), "Procedimiento creado correctamente", 201
    )


@router.get(
    "",
    dependencies=[require_permission("procedure.read")],
    response_model=ApiResponse[ProcedureListResult],
    summary="Listar procedimientos con paginación, filtros y orden",
    responses=error_responses(401, 403, 422, 500),
)
def list_procedures(
    page_params: PageParams = Depends(),
    search: str | None = Query(
        default=None,
        min_length=1,
        max_length=150,
        description="Busca por nombre o código (contiene)",
    ),
    is_active: bool | None = Query(default=None, description="Filtra por estado"),
    parent_procedure_id: int | None = Query(
        default=None, gt=0, le=2_147_483_647, description="Filtra por procedimiento padre"
    ),
    min_price: Decimal | None = Query(
        default=None, ge=0, max_digits=10, decimal_places=2, description="Precio base mínimo"
    ),
    max_price: Decimal | None = Query(
        default=None, ge=0, max_digits=10, decimal_places=2, description="Precio base máximo"
    ),
    sort_by: Literal[
        "id", "name", "code", "base_price", "base_duration_minutes", "created_at"
    ] = Query(default="id"),
    order: SortOrder = Query(default="asc"),
    service: ProcedureService = Depends(get_procedure_service),
):
    items, total = service.list(
        search,
        is_active,
        parent_procedure_id,
        min_price,
        max_price,
        sort_by,
        order,
        page_params.page,
        page_params.page_size,
    )
    result = ProcedureListResult(
        items=[ProcedureResponse.model_validate(item) for item in items],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Procedimientos obtenidos correctamente")


@router.get(
    "/{procedure_id}",
    dependencies=[require_permission("procedure.read")],
    response_model=ApiResponse[ProcedureResponse],
    summary="Obtener un procedimiento por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_procedure(
    procedure_id: int = ProcedureId,
    service: ProcedureService = Depends(get_procedure_service),
):
    return success_response(
        ProcedureResponse.model_validate(service.get(procedure_id)),
        "Procedimiento obtenido correctamente",
    )


@router.patch(
    "/{procedure_id}",
    dependencies=[require_permission("procedure.update")],
    response_model=ApiResponse[ProcedureResponse],
    summary="Modificar los datos de un procedimiento",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_procedure(
    body: ProcedureUpdateRequest,
    procedure_id: int = ProcedureId,
    service: ProcedureService = Depends(get_procedure_service),
):
    item = service.update(procedure_id, body.model_dump(exclude_unset=True))
    return success_response(
        ProcedureResponse.model_validate(item), "Procedimiento actualizado correctamente"
    )


@router.patch(
    "/{procedure_id}/status",
    dependencies=[require_permission("procedure.update")],
    response_model=ApiResponse[ProcedureResponse],
    summary="Activar o desactivar un procedimiento",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_procedure_status(
    body: ProcedureStatusRequest,
    procedure_id: int = ProcedureId,
    service: ProcedureService = Depends(get_procedure_service),
):
    item = service.set_status(procedure_id, body.is_active)
    return success_response(
        ProcedureResponse.model_validate(item),
        "Estado del procedimiento actualizado correctamente",
    )
