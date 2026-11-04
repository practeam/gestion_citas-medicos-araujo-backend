from fastapi import APIRouter, Depends, Path

from app.modules.appointments.appointment_dependencies import get_appointment_detail_service
from app.modules.appointments.schemas.appointment_detail_schemas import (
    AppointmentDetailCreateRequest,
    AppointmentDetailResponse,
    AppointmentDetailUpdateRequest,
)
from app.modules.appointments.services.appointment_detail_service import AppointmentDetailService
from app.modules.auth.auth_dependencies import require_permission
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

# Rutas completas según la spec 18; se incluye sin prefijo en `api/routes.py`.
router = APIRouter()

AppointmentId = Path(gt=0, description="Identificador de la cita")
DetailId = Path(gt=0, description="Identificador del detalle")
BASE = "/appointments/{appointment_id}/details"


@router.get(
    BASE,
    dependencies=[require_permission("appointment_detail.read")],
    response_model=ApiResponse[list[AppointmentDetailResponse]],
    summary="Listar los detalles (procedimientos) de una cita",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_appointment_details(
    appointment_id: int = AppointmentId,
    service: AppointmentDetailService = Depends(get_appointment_detail_service),
):
    details = service.list(appointment_id)
    return success_response(
        [AppointmentDetailResponse.model_validate(d) for d in details], "Detalles obtenidos correctamente"
    )


@router.post(
    BASE,
    dependencies=[require_permission("appointment_detail.create")],
    response_model=ApiResponse[AppointmentDetailResponse],
    status_code=201,
    summary="Agregar un procedimiento a una cita",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def create_appointment_detail(
    body: AppointmentDetailCreateRequest,
    appointment_id: int = AppointmentId,
    service: AppointmentDetailService = Depends(get_appointment_detail_service),
):
    detail = service.create(appointment_id, body.procedure_id, body.quantity, body.unit_price, body.notes)
    return success_response(
        AppointmentDetailResponse.model_validate(detail), "Detalle agregado correctamente", 201
    )


@router.patch(
    BASE + "/{detail_id}",
    dependencies=[require_permission("appointment_detail.update")],
    response_model=ApiResponse[AppointmentDetailResponse],
    summary="Modificar la cantidad o las notas de un detalle",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_appointment_detail(
    body: AppointmentDetailUpdateRequest,
    appointment_id: int = AppointmentId,
    detail_id: int = DetailId,
    service: AppointmentDetailService = Depends(get_appointment_detail_service),
):
    detail = service.update(appointment_id, detail_id, body.model_dump(exclude_unset=True))
    return success_response(
        AppointmentDetailResponse.model_validate(detail), "Detalle actualizado correctamente"
    )


@router.delete(
    BASE + "/{detail_id}",
    dependencies=[require_permission("appointment_detail.delete")],
    response_model=ApiResponse[AppointmentDetailResponse],
    summary="Quitar un detalle (no permitido en citas completadas o canceladas)",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def delete_appointment_detail(
    appointment_id: int = AppointmentId,
    detail_id: int = DetailId,
    service: AppointmentDetailService = Depends(get_appointment_detail_service),
):
    detail = service.remove(appointment_id, detail_id)
    return success_response(
        AppointmentDetailResponse.model_validate(detail), "Detalle retirado correctamente"
    )
