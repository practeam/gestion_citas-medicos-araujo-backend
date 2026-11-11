from typing import Literal

from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.patient_guardians.patient_guardian_dependencies import get_patient_guardian_service
from app.modules.patient_guardians.schemas.patient_guardian_schemas import (
    GuardedPatientListResult,
    GuardedPatientResponse,
    GuardianCreateRequest,
    GuardianListResult,
    GuardianResponse,
    GuardianUpdateRequest,
)
from app.modules.patient_guardians.services.patient_guardian_service import PatientGuardianService
from app.shared.pagination.page import PageParams, SortOrder
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

# Rutas completas según la spec 27; se incluye sin prefijo en `api/routes.py`.
router = APIRouter()

PatientId = Path(gt=0, description="Identificador del paciente")
GuardianId = Path(gt=0, description="Identificador de la asociación paciente-apoderado")
PersonId = Path(gt=0, description="Identificador de la persona apoderada")
GUARDIANS = "/patients/{patient_id}/guardians"


@router.post(
    GUARDIANS,
    dependencies=[require_permission("patient_guardian.create")],
    response_model=ApiResponse[GuardianResponse],
    status_code=201,
    summary="Asociar una persona existente como apoderado de un paciente",
    description="No crea personas ni pacientes. El paciente y la persona deben estar activos.",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def create_guardian(
    body: GuardianCreateRequest,
    patient_id: int = PatientId,
    service: PatientGuardianService = Depends(get_patient_guardian_service),
):
    link, person = service.create(patient_id, body.person_id, body.relationship)
    return success_response(GuardianResponse.build(link, person), "Apoderado asociado correctamente", 201)


@router.get(
    GUARDIANS,
    dependencies=[require_permission("patient_guardian.read")],
    response_model=ApiResponse[GuardianListResult],
    summary="Listar los apoderados de un paciente",
    description="Un paciente puede no tener apoderados (lista vacía). Los datos personales salen de `person`.",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_guardians(
    patient_id: int = PatientId,
    page_params: PageParams = Depends(),
    name: str | None = Query(default=None, max_length=200, description="Busca por nombre y apellidos del apoderado"),
    document_number: str | None = Query(
        default=None, max_length=30, description="Documento del apoderado (coincidencia exacta)"
    ),
    is_active: bool | None = Query(default=None, description="Estado de la persona apoderada"),
    sort_by: Literal["id", "created_at", "relationship", "last_name"] = Query(default="id"),
    order: SortOrder = Query(default="asc"),
    service: PatientGuardianService = Depends(get_patient_guardian_service),
):
    rows, total = service.list_for_patient(
        patient_id,
        name,
        "".join(document_number.split()).upper() if document_number else None,
        is_active,
        sort_by,
        order,
        page_params.page,
        page_params.page_size,
    )
    result = GuardianListResult(
        items=[GuardianResponse.build(link, person) for link, person in rows],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Apoderados obtenidos correctamente")


@router.get(
    GUARDIANS + "/{guardian_id}",
    dependencies=[require_permission("patient_guardian.read")],
    response_model=ApiResponse[GuardianResponse],
    summary="Obtener un apoderado de un paciente",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_guardian(
    patient_id: int = PatientId,
    guardian_id: int = GuardianId,
    service: PatientGuardianService = Depends(get_patient_guardian_service),
):
    link, person = service.get(patient_id, guardian_id)
    return success_response(GuardianResponse.build(link, person), "Apoderado obtenido correctamente")


@router.patch(
    GUARDIANS + "/{guardian_id}",
    dependencies=[require_permission("patient_guardian.update")],
    response_model=ApiResponse[GuardianResponse],
    summary="Actualizar el parentesco de un apoderado",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_guardian(
    body: GuardianUpdateRequest,
    patient_id: int = PatientId,
    guardian_id: int = GuardianId,
    service: PatientGuardianService = Depends(get_patient_guardian_service),
):
    link, person = service.update_relationship(patient_id, guardian_id, body.relationship)
    return success_response(GuardianResponse.build(link, person), "Parentesco actualizado correctamente")


@router.delete(
    GUARDIANS + "/{guardian_id}",
    dependencies=[require_permission("patient_guardian.delete")],
    response_model=ApiResponse[GuardianResponse],
    summary="Eliminar la asociación entre un paciente y su apoderado",
    description="Elimina solo la asociación: no se borra el paciente, la persona ni sus otras asociaciones.",
    responses=error_responses(401, 403, 404, 422, 500),
)
def delete_guardian(
    patient_id: int = PatientId,
    guardian_id: int = GuardianId,
    service: PatientGuardianService = Depends(get_patient_guardian_service),
):
    link, person = service.remove(patient_id, guardian_id)
    return success_response(GuardianResponse.build(link, person), "Apoderado desasociado correctamente")


@router.get(
    "/persons/{person_id}/patients",
    dependencies=[require_permission("patient_guardian.read")],
    response_model=ApiResponse[GuardedPatientListResult],
    summary="Listar los pacientes de los que una persona es apoderada",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_guarded_patients(
    person_id: int = PersonId,
    page_params: PageParams = Depends(),
    is_active: bool | None = Query(default=None, description="Estado del paciente"),
    sort_by: Literal["id", "created_at", "last_name"] = Query(default="id"),
    order: SortOrder = Query(default="asc"),
    service: PatientGuardianService = Depends(get_patient_guardian_service),
):
    rows, total = service.list_guarded_patients(
        person_id, is_active, sort_by, order, page_params.page, page_params.page_size
    )
    result = GuardedPatientListResult(
        items=[GuardedPatientResponse.build(link, patient, person) for link, patient, person in rows],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Pacientes del apoderado obtenidos correctamente")
