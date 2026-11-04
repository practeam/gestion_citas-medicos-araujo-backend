from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.schedules.schedule_dependencies import get_schedule_override_service
from app.modules.schedules.schemas.schedule_override_schemas import (
    ScheduleOverrideCreateRequest,
    ScheduleOverrideResponse,
    ScheduleOverrideStatusRequest,
    ScheduleOverrideUpdateRequest,
)
from app.modules.schedules.services.schedule_override_service import ScheduleOverrideService
from app.shared.pagination.page import PageParams, PageResult
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response
from app.shared.schemas.temporal import UTCDatetime

router = APIRouter()

OverrideId = Path(gt=0, description="Identificador de la modificación")


@router.post(
    "/schedule-overrides",
    dependencies=[require_permission("schedule_override.create")],
    response_model=ApiResponse[ScheduleOverrideResponse],
    status_code=201,
    summary="Registrar una modificación puntual de horario",
    responses=error_responses(401, 403, 409, 422, 500),
)
def create_schedule_override(
    body: ScheduleOverrideCreateRequest,
    service: ScheduleOverrideService = Depends(get_schedule_override_service),
):
    item = service.create(body.model_dump())
    return success_response(
        ScheduleOverrideResponse.model_validate(item), "Modificación registrada correctamente", 201
    )


@router.get(
    "/schedule-overrides",
    dependencies=[require_permission("schedule_override.read")],
    response_model=ApiResponse[PageResult[ScheduleOverrideResponse]],
    summary="Listar modificaciones (filtros por objetivo, estado y rango temporal)",
    responses=error_responses(401, 403, 422, 500),
)
def list_schedule_overrides(
    page_params: PageParams = Depends(),
    clinic_id: int | None = Query(default=None, gt=0),
    staff_member_id: int | None = Query(default=None, gt=0),
    is_active: bool | None = Query(default=None),
    range_start: UTCDatetime | None = Query(default=None, description="Intervalos que terminan después de este instante"),
    range_end: UTCDatetime | None = Query(default=None, description="Intervalos que empiezan antes de este instante"),
    service: ScheduleOverrideService = Depends(get_schedule_override_service),
):
    items, total = service.list(
        clinic_id, staff_member_id, is_active, range_start, range_end,
        page_params.page, page_params.page_size,
    )  # fmt: skip
    result = PageResult[ScheduleOverrideResponse](
        items=[ScheduleOverrideResponse.model_validate(i) for i in items],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Modificaciones obtenidas correctamente")


@router.get(
    "/schedule-overrides/{override_id}",
    dependencies=[require_permission("schedule_override.read")],
    response_model=ApiResponse[ScheduleOverrideResponse],
    summary="Obtener una modificación por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_schedule_override(
    override_id: int = OverrideId,
    service: ScheduleOverrideService = Depends(get_schedule_override_service),
):
    return success_response(
        ScheduleOverrideResponse.model_validate(service.get(override_id)),
        "Modificación obtenida correctamente",
    )


@router.patch(
    "/schedule-overrides/{override_id}",
    dependencies=[require_permission("schedule_override.update")],
    response_model=ApiResponse[ScheduleOverrideResponse],
    summary="Modificar el intervalo o el motivo",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_schedule_override(
    body: ScheduleOverrideUpdateRequest,
    override_id: int = OverrideId,
    service: ScheduleOverrideService = Depends(get_schedule_override_service),
):
    item = service.update(override_id, body.model_dump(exclude_unset=True))
    return success_response(
        ScheduleOverrideResponse.model_validate(item), "Modificación actualizada correctamente"
    )


@router.patch(
    "/schedule-overrides/{override_id}/status",
    dependencies=[require_permission("schedule_override.update")],
    response_model=ApiResponse[ScheduleOverrideResponse],
    summary="Activar o desactivar una modificación",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_schedule_override_status(
    body: ScheduleOverrideStatusRequest,
    override_id: int = OverrideId,
    service: ScheduleOverrideService = Depends(get_schedule_override_service),
):
    item = service.set_status(override_id, body.is_active)
    return success_response(
        ScheduleOverrideResponse.model_validate(item), "Estado de la modificación actualizado correctamente"
    )
