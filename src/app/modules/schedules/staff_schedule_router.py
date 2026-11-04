from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.schedules.schedule_dependencies import get_staff_schedule_service
from app.modules.schedules.schemas.weekly_schedule_schemas import (
    StaffScheduleResponse,
    WeeklyScheduleCreateRequest,
    WeeklyScheduleStatusRequest,
    WeeklyScheduleUpdateRequest,
)
from app.modules.schedules.services.weekly_schedule_service import StaffScheduleService
from app.shared.pagination.page import PageParams, PageResult
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()

StaffMemberId = Path(gt=0, description="Identificador del miembro del personal")
ScheduleId = Path(gt=0, description="Identificador del horario")
BASE = "/staff-members/{staff_member_id}/schedules"


@router.post(
    BASE,
    dependencies=[require_permission("staff_schedule.create")],
    response_model=ApiResponse[StaffScheduleResponse],
    status_code=201,
    summary="Crear un horario semanal del personal",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def create_staff_schedule(
    body: WeeklyScheduleCreateRequest,
    staff_member_id: int = StaffMemberId,
    service: StaffScheduleService = Depends(get_staff_schedule_service),
):
    schedule = service.create(staff_member_id, body.model_dump())
    return success_response(
        StaffScheduleResponse.model_validate(schedule), "Horario creado correctamente", 201
    )


@router.get(
    BASE,
    dependencies=[require_permission("staff_schedule.read")],
    response_model=ApiResponse[PageResult[StaffScheduleResponse]],
    summary="Listar los horarios semanales del personal",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_staff_schedules(
    staff_member_id: int = StaffMemberId,
    page_params: PageParams = Depends(),
    day_of_week: int | None = Query(default=None, ge=1, le=7, description="1=lunes … 7=domingo"),
    is_active: bool | None = Query(default=None, description="Filtra por estado"),
    service: StaffScheduleService = Depends(get_staff_schedule_service),
):
    items, total = service.list(staff_member_id, day_of_week, is_active, page_params.page, page_params.page_size)
    result = PageResult[StaffScheduleResponse](
        items=[StaffScheduleResponse.model_validate(i) for i in items],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Horarios obtenidos correctamente")


@router.get(
    BASE + "/{schedule_id}",
    dependencies=[require_permission("staff_schedule.read")],
    response_model=ApiResponse[StaffScheduleResponse],
    summary="Obtener un horario del personal",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_staff_schedule(
    staff_member_id: int = StaffMemberId,
    schedule_id: int = ScheduleId,
    service: StaffScheduleService = Depends(get_staff_schedule_service),
):
    return success_response(
        StaffScheduleResponse.model_validate(service.get(staff_member_id, schedule_id)),
        "Horario obtenido correctamente",
    )


@router.patch(
    BASE + "/{schedule_id}",
    dependencies=[require_permission("staff_schedule.update")],
    response_model=ApiResponse[StaffScheduleResponse],
    summary="Modificar un horario del personal",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_staff_schedule(
    body: WeeklyScheduleUpdateRequest,
    staff_member_id: int = StaffMemberId,
    schedule_id: int = ScheduleId,
    service: StaffScheduleService = Depends(get_staff_schedule_service),
):
    schedule = service.update(staff_member_id, schedule_id, body.model_dump(exclude_unset=True))
    return success_response(
        StaffScheduleResponse.model_validate(schedule), "Horario actualizado correctamente"
    )


@router.patch(
    BASE + "/{schedule_id}/status",
    dependencies=[require_permission("staff_schedule.update")],
    response_model=ApiResponse[StaffScheduleResponse],
    summary="Activar o desactivar un horario del personal",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_staff_schedule_status(
    body: WeeklyScheduleStatusRequest,
    staff_member_id: int = StaffMemberId,
    schedule_id: int = ScheduleId,
    service: StaffScheduleService = Depends(get_staff_schedule_service),
):
    schedule = service.set_status(staff_member_id, schedule_id, body.is_active)
    return success_response(
        StaffScheduleResponse.model_validate(schedule), "Estado del horario actualizado correctamente"
    )
