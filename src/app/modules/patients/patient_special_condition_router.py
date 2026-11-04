from fastapi import APIRouter, Depends, Path, Response

from app.modules.auth.auth_dependencies import require_permission
from app.modules.patients.patient_dependencies import get_patient_special_condition_service
from app.modules.patients.schemas.patient_special_condition_schemas import (
    PatientSpecialConditionNotesRequest,
    PatientSpecialConditionPutRequest,
    PatientSpecialConditionResponse,
)
from app.modules.patients.services.patient_special_condition_service import (
    PatientSpecialConditionService,
)
from app.modules.special_conditions.schemas.special_condition_response import (
    SpecialConditionResponse,
)
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

# Rutas completas según la spec 11; se incluye sin prefijo en `api/routes.py`.
router = APIRouter()

PatientId = Path(gt=0, description="Identificador del paciente")
SpecialConditionId = Path(gt=0, description="Identificador de la condición especial")
BASE = "/patients/{patient_id}/special-conditions"


def _response(patient_id, link, condition) -> PatientSpecialConditionResponse:
    return PatientSpecialConditionResponse(
        patient_id=patient_id,
        special_condition=SpecialConditionResponse.model_validate(condition),
        notes=link.notes,
    )


@router.get(
    BASE,
    dependencies=[require_permission("patient.read")],
    response_model=ApiResponse[list[PatientSpecialConditionResponse]],
    summary="Listar las condiciones especiales de un paciente",
    responses=error_responses(401, 403, 404, 422, 500),
)
def list_patient_special_conditions(
    patient_id: int = PatientId,
    service: PatientSpecialConditionService = Depends(get_patient_special_condition_service),
):
    rows = service.list(patient_id)
    return success_response(
        [_response(patient_id, link, condition) for link, condition in rows],
        "Condiciones especiales obtenidas correctamente",
    )


@router.put(
    BASE + "/{special_condition_id}",
    dependencies=[require_permission("patient.update")],
    response_model=ApiResponse[PatientSpecialConditionResponse],
    summary="Asignar una condición especial (o reemplazar sus notas) de forma idempotente",
    responses={**error_responses(401, 403, 404, 409, 422, 500), 201: {"description": "Relación creada"}},
)
def put_patient_special_condition(
    response: Response,
    body: PatientSpecialConditionPutRequest,
    patient_id: int = PatientId,
    special_condition_id: int = SpecialConditionId,
    service: PatientSpecialConditionService = Depends(get_patient_special_condition_service),
):
    link, condition, created = service.put(patient_id, special_condition_id, body.notes)
    code = 201 if created else 200
    response.status_code = code
    message = "Condición especial asignada correctamente" if created else "Notas actualizadas correctamente"
    return success_response(_response(patient_id, link, condition), message, code)


@router.patch(
    BASE + "/{special_condition_id}",
    dependencies=[require_permission("patient.update")],
    response_model=ApiResponse[PatientSpecialConditionResponse],
    summary="Modificar únicamente las notas de la relación",
    responses=error_responses(401, 403, 404, 422, 500),
)
def patch_patient_special_condition(
    body: PatientSpecialConditionNotesRequest,
    patient_id: int = PatientId,
    special_condition_id: int = SpecialConditionId,
    service: PatientSpecialConditionService = Depends(get_patient_special_condition_service),
):
    link, condition = service.update_notes(patient_id, special_condition_id, body.notes)
    return success_response(_response(patient_id, link, condition), "Notas actualizadas correctamente")


@router.delete(
    BASE + "/{special_condition_id}",
    dependencies=[require_permission("patient.update")],
    response_model=ApiResponse[PatientSpecialConditionResponse],
    summary="Quitar una condición especial de un paciente",
    responses=error_responses(401, 403, 404, 422, 500),
)
def delete_patient_special_condition(
    patient_id: int = PatientId,
    special_condition_id: int = SpecialConditionId,
    service: PatientSpecialConditionService = Depends(get_patient_special_condition_service),
):
    link, condition = service.remove(patient_id, special_condition_id)
    return success_response(
        _response(patient_id, link, condition), "Condición especial retirada correctamente"
    )
