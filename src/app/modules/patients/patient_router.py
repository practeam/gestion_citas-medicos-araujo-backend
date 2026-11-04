from typing import Literal

from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.patients.patient_dependencies import get_patient_service
from app.modules.patients.schemas.patient_request import (
    PatientCreateRequest,
    PatientStatusRequest,
    PatientUpdateRequest,
)
from app.modules.patients.schemas.patient_response import PatientListResult, PatientResponse
from app.modules.patients.services.patient_service import PatientService
from app.shared.pagination.page import PageParams, SortOrder
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()

PatientId = Path(gt=0, description="Identificador del paciente")


@router.post(
    "",
    dependencies=[require_permission("patient.create")],
    response_model=ApiResponse[PatientResponse],
    status_code=201,
    summary="Registrar un paciente a partir de una persona existente",
    responses=error_responses(401, 403, 409, 422, 500),
)
def create_patient(body: PatientCreateRequest, service: PatientService = Depends(get_patient_service)):
    patient, person = service.create(body.person_id, body.patient_number, body.notes)
    return success_response(
        PatientResponse.build(patient, person), "Paciente registrado correctamente", 201
    )


@router.get(
    "",
    dependencies=[require_permission("patient.read")],
    response_model=ApiResponse[PatientListResult],
    summary="Listar pacientes con paginación, filtros y orden",
    responses=error_responses(401, 403, 422, 500),
)
def list_patients(
    page_params: PageParams = Depends(),
    name: str | None = Query(
        default=None, max_length=200, description="Busca por nombre y apellidos de la persona"
    ),
    document_number: str | None = Query(
        default=None, max_length=30, description="Documento de la persona (coincidencia exacta)"
    ),
    patient_number: str | None = Query(
        default=None, max_length=30, description="Número de paciente (coincidencia exacta)"
    ),
    is_active: bool | None = Query(default=None, description="Filtra por estado"),
    sort_by: Literal["id", "created_at", "patient_number", "last_name"] = Query(default="id"),
    order: SortOrder = Query(default="asc"),
    service: PatientService = Depends(get_patient_service),
):
    rows, total = service.list(
        name,
        "".join(document_number.split()).upper() if document_number else None,
        patient_number.strip().upper() if patient_number else None,
        is_active,
        sort_by,
        order,
        page_params.page,
        page_params.page_size,
    )
    result = PatientListResult(
        items=[PatientResponse.build(patient, person) for patient, person in rows],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Pacientes obtenidos correctamente")


@router.get(
    "/{patient_id}",
    dependencies=[require_permission("patient.read")],
    response_model=ApiResponse[PatientResponse],
    summary="Obtener un paciente por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_patient(patient_id: int = PatientId, service: PatientService = Depends(get_patient_service)):
    patient, person = service.get(patient_id)
    return success_response(PatientResponse.build(patient, person), "Paciente obtenido correctamente")


@router.patch(
    "/{patient_id}",
    dependencies=[require_permission("patient.update")],
    response_model=ApiResponse[PatientResponse],
    summary="Actualizar los datos específicos del paciente",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_patient(
    body: PatientUpdateRequest,
    patient_id: int = PatientId,
    service: PatientService = Depends(get_patient_service),
):
    patient, person = service.update(patient_id, body.model_dump(exclude_unset=True))
    return success_response(
        PatientResponse.build(patient, person), "Paciente actualizado correctamente"
    )


@router.patch(
    "/{patient_id}/status",
    dependencies=[require_permission("patient.update")],
    response_model=ApiResponse[PatientResponse],
    summary="Activar o desactivar un paciente",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_patient_status(
    body: PatientStatusRequest,
    patient_id: int = PatientId,
    service: PatientService = Depends(get_patient_service),
):
    patient, person = service.set_status(patient_id, body.is_active)
    return success_response(
        PatientResponse.build(patient, person), "Estado del paciente actualizado correctamente"
    )
