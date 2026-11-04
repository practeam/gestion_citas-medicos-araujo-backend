from typing import Literal

from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.clinics.schemas.clinic_request import (
    ClinicCreateRequest,
    ClinicStatusRequest,
    ClinicUpdateRequest,
)
from app.modules.clinics.schemas.clinic_response import (
    ClinicListResult,
    ClinicResponse,
)
from app.modules.clinics.services.clinic_service import (
    ClinicService,
)
from app.modules.clinics.clinic_dependencies import (
    get_clinic_service,
)
from app.shared.pagination.page import PageParams, SortOrder
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()

ClinicId = Path(gt=0, description="Identificador de la clínica")


@router.post(
    "",
    dependencies=[require_permission("clinic.create")],
    response_model=ApiResponse[ClinicResponse],
    status_code=201,
    summary="Crear una clínica",
    responses=error_responses(401, 403, 409, 422, 500),
)
def create_clinic(
    body: ClinicCreateRequest,
    service: ClinicService = Depends(get_clinic_service),
):
    item = service.create(body.name, body.description, body.address, body.phone, body.email)
    return success_response(
        ClinicResponse.model_validate(item), "Clínica creada correctamente", 201
    )


@router.get(
    "",
    dependencies=[require_permission("clinic.read")],
    response_model=ApiResponse[ClinicListResult],
    summary="Listar clínicas con paginación, filtros y orden",
    responses=error_responses(401, 403, 422, 500),
)
def list_clinics(
    page_params: PageParams = Depends(),
    name: str | None = Query(
        default=None, min_length=1, max_length=150, description="Busca por nombre (contiene)"
    ),
    is_active: bool | None = Query(default=None, description="Filtra por estado"),
    sort_by: Literal["id", "name", "created_at"] = Query(default="id"),
    order: SortOrder = Query(default="asc"),
    service: ClinicService = Depends(get_clinic_service),
):
    items, total = service.list(
        name, is_active, sort_by, order, page_params.page, page_params.page_size
    )
    result = ClinicListResult(
        items=[ClinicResponse.model_validate(item) for item in items],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Clínicas obtenidas correctamente")


@router.get(
    "/{clinic_id}",
    dependencies=[require_permission("clinic.read")],
    response_model=ApiResponse[ClinicResponse],
    summary="Obtener una clínica por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_clinic(
    clinic_id: int = ClinicId,
    service: ClinicService = Depends(get_clinic_service),
):
    return success_response(
        ClinicResponse.model_validate(service.get(clinic_id)),
        "Clínica obtenida correctamente",
    )


@router.patch(
    "/{clinic_id}",
    dependencies=[require_permission("clinic.update")],
    response_model=ApiResponse[ClinicResponse],
    summary="Modificar los datos editables de una clínica",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_clinic(
    body: ClinicUpdateRequest,
    clinic_id: int = ClinicId,
    service: ClinicService = Depends(get_clinic_service),
):
    item = service.update(clinic_id, body.model_dump(exclude_unset=True))
    return success_response(
        ClinicResponse.model_validate(item), "Clínica actualizada correctamente"
    )


@router.patch(
    "/{clinic_id}/status",
    dependencies=[require_permission("clinic.update")],
    response_model=ApiResponse[ClinicResponse],
    summary="Activar o desactivar una clínica",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_clinic_status(
    body: ClinicStatusRequest,
    clinic_id: int = ClinicId,
    service: ClinicService = Depends(get_clinic_service),
):
    item = service.set_status(clinic_id, body.is_active)
    return success_response(
        ClinicResponse.model_validate(item),
        "Estado de la clínica actualizado correctamente",
    )
