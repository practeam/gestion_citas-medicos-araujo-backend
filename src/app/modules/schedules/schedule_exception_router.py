from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.schedules.schedule_dependencies import get_schedule_exception_service
from app.modules.schedules.schemas.schedule_exception_schemas import (
    ExceptionType,
    ScheduleExceptionCreateRequest,
    ScheduleExceptionResponse,
    ScheduleExceptionUpdateRequest,
)
from app.modules.schedules.services.schedule_exception_service import ScheduleExceptionService
from app.shared.pagination.page import PageParams, PageResult
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response
from app.shared.schemas.temporal import UTCDatetime

router = APIRouter()

ExceptionId = Path(gt=0, description="Identificador de la excepción")


@router.post(
    "/schedule-exceptions",
    dependencies=[require_permission("schedule_exception.create")],
    response_model=ApiResponse[ScheduleExceptionResponse],
    status_code=201,
    summary="Registrar un cierre o bloqueo (clínica o personal)",
    responses=error_responses(401, 403, 422, 500),
)
def create_schedule_exception(
    body: ScheduleExceptionCreateRequest,
    service: ScheduleExceptionService = Depends(get_schedule_exception_service),
):
    item = service.create(body.model_dump())
    return success_response(
        ScheduleExceptionResponse.model_validate(item), "Excepción registrada correctamente", 201
    )


@router.get(
    "/schedule-exceptions",
    dependencies=[require_permission("schedule_exception.read")],
    response_model=ApiResponse[PageResult[ScheduleExceptionResponse]],
    summary="Listar excepciones (filtros por objetivo, tipo y rango temporal)",
    responses=error_responses(401, 403, 422, 500),
)
def list_schedule_exceptions(
    page_params: PageParams = Depends(),
    clinic_id: int | None = Query(default=None, gt=0),
    staff_member_id: int | None = Query(default=None, gt=0),
    exception_type: ExceptionType | None = Query(default=None),
    range_start: UTCDatetime | None = Query(default=None, description="Excepciones que terminan después de este instante"),
    range_end: UTCDatetime | None = Query(default=None, description="Excepciones que empiezan antes de este instante"),
    service: ScheduleExceptionService = Depends(get_schedule_exception_service),
):
    items, total = service.list(
        clinic_id, staff_member_id, exception_type, range_start, range_end,
        page_params.page, page_params.page_size,
    )  # fmt: skip
    result = PageResult[ScheduleExceptionResponse](
        items=[ScheduleExceptionResponse.model_validate(i) for i in items],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Excepciones obtenidas correctamente")


@router.get(
    "/schedule-exceptions/{exception_id}",
    dependencies=[require_permission("schedule_exception.read")],
    response_model=ApiResponse[ScheduleExceptionResponse],
    summary="Obtener una excepción por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_schedule_exception(
    exception_id: int = ExceptionId,
    service: ScheduleExceptionService = Depends(get_schedule_exception_service),
):
    return success_response(
        ScheduleExceptionResponse.model_validate(service.get(exception_id)),
        "Excepción obtenida correctamente",
    )


@router.patch(
    "/schedule-exceptions/{exception_id}",
    dependencies=[require_permission("schedule_exception.update")],
    response_model=ApiResponse[ScheduleExceptionResponse],
    summary="Modificar una excepción",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_schedule_exception(
    body: ScheduleExceptionUpdateRequest,
    exception_id: int = ExceptionId,
    service: ScheduleExceptionService = Depends(get_schedule_exception_service),
):
    item = service.update(exception_id, body.model_dump(exclude_unset=True))
    return success_response(
        ScheduleExceptionResponse.model_validate(item), "Excepción actualizada correctamente"
    )
