from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.schedules.schedule_dependencies import get_clinic_schedule_service
from app.modules.schedules.schemas.weekly_schedule_schemas import (
    ClinicScheduleResponse,
    WeeklyScheduleCreateRequest,
    WeeklyScheduleStatusRequest,
    WeeklyScheduleUpdateRequest,
)
from app.modules.schedules.services.weekly_schedule_service import ClinicScheduleService
from app.shared.pagination.page import PageParams, PageResult
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()

ClinicId = Path(gt=0, description="Identificador de la clínica")
ScheduleId = Path(gt=0, description="Identificador del horario")
BASE = "/clinics/{clinic_id}/schedules"


@router.post(
    BASE,
    dependencies=[require_permission("clinic_schedule.create")],
    response_model=ApiResponse[ClinicScheduleResponse],
    status_code=201,
    summary="Crear un horario semanal de la clínica",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def create_clinic_schedule(
    body: WeeklyScheduleCreateRequest,
    clinic_id: int = ClinicId,
    service: ClinicScheduleService = Depends(get_clinic_schedule_service),
):
    schedule = service.create(clinic_id, body.model_dump())
    return success_response(
        ClinicScheduleResponse.model_validate(schedule), "Horario creado correctamente", 201
    )


@router.get(
    BASE,
    dependencies=[require_permission("clinic_schedule.read")],
    response_model=ApiResponse[PageResult[ClinicScheduleResponse]],
    summary="Listar los horarios semanales de la clínica",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_clinic_schedules(
    clinic_id: int = ClinicId,
    page_params: PageParams = Depends(),
    day_of_week: int | None = Query(default=None, ge=1, le=7, description="1=lunes … 7=domingo"),
    is_active: bool | None = Query(default=None, description="Filtra por estado"),
    service: ClinicScheduleService = Depends(get_clinic_schedule_service),
):
    items, total = service.list(clinic_id, day_of_week, is_active, page_params.page, page_params.page_size)
    result = PageResult[ClinicScheduleResponse](
        items=[ClinicScheduleResponse.model_validate(i) for i in items],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Horarios obtenidos correctamente")


@router.get(
    BASE + "/{schedule_id}",
    dependencies=[require_permission("clinic_schedule.read")],
    response_model=ApiResponse[ClinicScheduleResponse],
    summary="Obtener un horario de la clínica",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_clinic_schedule(
    clinic_id: int = ClinicId,
    schedule_id: int = ScheduleId,
    service: ClinicScheduleService = Depends(get_clinic_schedule_service),
):
    return success_response(
        ClinicScheduleResponse.model_validate(service.get(clinic_id, schedule_id)),
        "Horario obtenido correctamente",
    )


@router.patch(
    BASE + "/{schedule_id}",
    dependencies=[require_permission("clinic_schedule.update")],
    response_model=ApiResponse[ClinicScheduleResponse],
    summary="Modificar un horario de la clínica",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_clinic_schedule(
    body: WeeklyScheduleUpdateRequest,
    clinic_id: int = ClinicId,
    schedule_id: int = ScheduleId,
    service: ClinicScheduleService = Depends(get_clinic_schedule_service),
):
    schedule = service.update(clinic_id, schedule_id, body.model_dump(exclude_unset=True))
    return success_response(
        ClinicScheduleResponse.model_validate(schedule), "Horario actualizado correctamente"
    )


@router.patch(
    BASE + "/{schedule_id}/status",
    dependencies=[require_permission("clinic_schedule.update")],
    response_model=ApiResponse[ClinicScheduleResponse],
    summary="Activar o desactivar un horario de la clínica",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_clinic_schedule_status(
    body: WeeklyScheduleStatusRequest,
    clinic_id: int = ClinicId,
    schedule_id: int = ScheduleId,
    service: ClinicScheduleService = Depends(get_clinic_schedule_service),
):
    schedule = service.set_status(clinic_id, schedule_id, body.is_active)
    return success_response(
        ClinicScheduleResponse.model_validate(schedule), "Estado del horario actualizado correctamente"
    )
