from typing import Literal

from fastapi import APIRouter, Depends, Path, Query

from app.modules.appointments.appointment_dependencies import get_appointment_service
from app.modules.appointments.schemas.appointment_schemas import (
    AppointmentCreateRequest,
    AppointmentResponse,
    AppointmentSource,
    AppointmentStatus,
    AppointmentStatusRequest,
    AppointmentUpdateRequest,
)
from app.modules.appointments.services.appointment_service import AppointmentService
from app.modules.auth.auth_dependencies import require_permission
from app.shared.pagination.page import PageParams, PageResult, SortOrder
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response
from app.shared.schemas.temporal import UTCDatetime

# Rutas completas según la spec 17; se incluye sin prefijo en `api/routes.py`.
router = APIRouter()

AppointmentId = Path(gt=0, description="Identificador de la cita")
PatientId = Path(gt=0, description="Identificador del paciente")
StaffMemberId = Path(gt=0, description="Identificador del miembro del personal")

AppointmentList = ApiResponse[PageResult[AppointmentResponse]]


class ListFilters:
    """Filtros comunes de los listados de citas."""

    def __init__(
        self,
        page_params: PageParams = Depends(),
        status: AppointmentStatus | None = Query(default=None),
        source: AppointmentSource | None = Query(default=None, description="Origen: `whatsapp` (agendada por el paciente) o `staff`"),
        starts_from: UTCDatetime | None = Query(default=None, description="Citas que empiezan desde este instante"),
        starts_to: UTCDatetime | None = Query(default=None, description="Citas que empiezan antes de este instante"),
        sort_by: Literal["id", "starts_at", "created_at"] = Query(default="starts_at"),
        order: SortOrder = Query(default="asc"),
    ) -> None:
        self.kwargs = {
            "status": status, "source": source, "starts_from": starts_from, "starts_to": starts_to,
            "sort_by": sort_by, "order": order, "page": page_params.page, "page_size": page_params.page_size,
        }  # fmt: skip
        self.page_params = page_params


def _page(items, total, filters: ListFilters) -> PageResult[AppointmentResponse]:
    return PageResult[AppointmentResponse](
        items=[AppointmentResponse.model_validate(i) for i in items],
        total=total,
        page=filters.page_params.page,
        page_size=filters.page_params.page_size,
    )


@router.post(
    "/appointments",
    dependencies=[require_permission("appointment.create")],
    response_model=ApiResponse[AppointmentResponse],
    status_code=201,
    summary="Crear una cita",
    responses=error_responses(401, 403, 409, 422, 500),
)
def create_appointment(
    body: AppointmentCreateRequest, service: AppointmentService = Depends(get_appointment_service)
):
    appointment = service.create(body.patient_id, body.staff_member_id, body.starts_at, body.ends_at, body.reason)
    return success_response(AppointmentResponse.model_validate(appointment), "Cita creada correctamente", 201)


@router.get(
    "/appointments",
    dependencies=[require_permission("appointment.read")],
    response_model=AppointmentList,
    summary="Listar citas (filtros por paciente, personal, estado, origen y rango de inicio)",
    responses=error_responses(401, 403, 422, 500),
)
def list_appointments(
    filters: ListFilters = Depends(),
    patient_id: int | None = Query(default=None, gt=0),
    staff_member_id: int | None = Query(default=None, gt=0),
    service: AppointmentService = Depends(get_appointment_service),
):
    items, total = service.list(patient_id=patient_id, staff_member_id=staff_member_id, **filters.kwargs)
    return success_response(_page(items, total, filters), "Citas obtenidas correctamente")


@router.get(
    "/appointments/{appointment_id}",
    dependencies=[require_permission("appointment.read")],
    response_model=ApiResponse[AppointmentResponse],
    summary="Obtener una cita por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_appointment(
    appointment_id: int = AppointmentId, service: AppointmentService = Depends(get_appointment_service)
):
    return success_response(
        AppointmentResponse.model_validate(service.get(appointment_id)), "Cita obtenida correctamente"
    )


@router.patch(
    "/appointments/{appointment_id}",
    dependencies=[require_permission("appointment.update")],
    response_model=ApiResponse[AppointmentResponse],
    summary="Reprogramar o editar una cita (horario, personal o motivo)",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_appointment(
    body: AppointmentUpdateRequest,
    appointment_id: int = AppointmentId,
    service: AppointmentService = Depends(get_appointment_service),
):
    appointment = service.update(appointment_id, body.model_dump(exclude_unset=True))
    return success_response(
        AppointmentResponse.model_validate(appointment), "Cita actualizada correctamente"
    )


@router.patch(
    "/appointments/{appointment_id}/status",
    dependencies=[require_permission("appointment.update")],
    response_model=ApiResponse[AppointmentResponse],
    summary="Cambiar el estado de una cita según la matriz de transiciones",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_appointment_status(
    body: AppointmentStatusRequest,
    appointment_id: int = AppointmentId,
    service: AppointmentService = Depends(get_appointment_service),
):
    appointment = service.set_status(appointment_id, body.status)
    return success_response(
        AppointmentResponse.model_validate(appointment), "Estado de la cita actualizado correctamente"
    )


@router.get(
    "/patients/{patient_id}/appointments",
    dependencies=[require_permission("appointment.read")],
    response_model=AppointmentList,
    summary="Listar las citas de un paciente",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_patient_appointments(
    patient_id: int = PatientId,
    filters: ListFilters = Depends(),
    service: AppointmentService = Depends(get_appointment_service),
):
    items, total = service.list_for_patient(patient_id, **filters.kwargs)
    return success_response(_page(items, total, filters), "Citas obtenidas correctamente")


@router.get(
    "/staff-members/{staff_member_id}/appointments",
    dependencies=[require_permission("appointment.read")],
    response_model=AppointmentList,
    summary="Listar las citas de un miembro del personal",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_staff_member_appointments(
    staff_member_id: int = StaffMemberId,
    filters: ListFilters = Depends(),
    service: AppointmentService = Depends(get_appointment_service),
):
    items, total = service.list_for_staff_member(staff_member_id, **filters.kwargs)
    return success_response(_page(items, total, filters), "Citas obtenidas correctamente")
