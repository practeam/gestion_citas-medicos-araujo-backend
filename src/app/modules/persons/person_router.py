from typing import Literal

from fastapi import APIRouter, Depends, Path, Query

from app.modules.auth.auth_dependencies import require_permission
from app.modules.persons.person_dependencies import get_person_service
from app.modules.persons.schemas.person_request import (
    PersonCreateRequest,
    PersonStatusRequest,
    PersonUpdateRequest,
)
from app.modules.persons.schemas.person_response import PersonListResult, PersonResponse
from app.modules.persons.services.person_service import PersonService
from app.shared.pagination.page import PageParams, SortOrder
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()

PersonId = Path(gt=0, description="Identificador de la persona")


@router.post(
    "",
    dependencies=[require_permission("person.create")],
    response_model=ApiResponse[PersonResponse],
    status_code=201,
    summary="Registrar una persona",
    responses=error_responses(401, 403, 409, 422, 500),
)
def create_person(body: PersonCreateRequest, service: PersonService = Depends(get_person_service)):
    person = service.create(body.model_dump())
    return success_response(
        PersonResponse.model_validate(person), "Persona registrada correctamente", 201
    )


@router.get(
    "",
    dependencies=[require_permission("person.read")],
    response_model=ApiResponse[PersonListResult],
    summary="Listar personas con paginación, filtros y orden",
    responses=error_responses(401, 403, 422, 500),
)
def list_persons(
    page_params: PageParams = Depends(),
    name: str | None = Query(
        default=None, max_length=200, description="Busca por nombre y apellidos (cada palabra)"
    ),
    document_type: str | None = Query(default=None, max_length=30, description="Tipo de documento"),
    document_number: str | None = Query(
        default=None, max_length=30, description="Número de documento (coincidencia exacta)"
    ),
    is_active: bool | None = Query(default=None, description="Filtra por estado"),
    sort_by: Literal["id", "last_name", "first_name", "created_at"] = Query(default="id"),
    order: SortOrder = Query(default="asc"),
    service: PersonService = Depends(get_person_service),
):
    persons, total = service.list(
        name,
        document_type.strip().upper() if document_type else None,
        "".join(document_number.split()).upper() if document_number else None,
        is_active,
        sort_by,
        order,
        page_params.page,
        page_params.page_size,
    )
    result = PersonListResult(
        items=[PersonResponse.model_validate(person) for person in persons],
        total=total,
        page=page_params.page,
        page_size=page_params.page_size,
    )
    return success_response(result, "Personas obtenidas correctamente")


@router.get(
    "/{person_id}",
    dependencies=[require_permission("person.read")],
    response_model=ApiResponse[PersonResponse],
    summary="Obtener una persona por ID",
    responses=error_responses(401, 403, 404, 422, 500),
)
def get_person(person_id: int = PersonId, service: PersonService = Depends(get_person_service)):
    return success_response(
        PersonResponse.model_validate(service.get(person_id)), "Persona obtenida correctamente"
    )


@router.patch(
    "/{person_id}",
    dependencies=[require_permission("person.update")],
    response_model=ApiResponse[PersonResponse],
    summary="Actualizar los datos personales editables",
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def update_person(
    body: PersonUpdateRequest,
    person_id: int = PersonId,
    service: PersonService = Depends(get_person_service),
):
    person = service.update(person_id, body.model_dump(exclude_unset=True))
    return success_response(
        PersonResponse.model_validate(person), "Persona actualizada correctamente"
    )


@router.patch(
    "/{person_id}/status",
    dependencies=[require_permission("person.update")],
    response_model=ApiResponse[PersonResponse],
    summary="Activar o desactivar una persona",
    responses=error_responses(401, 403, 404, 422, 500),
)
def update_person_status(
    body: PersonStatusRequest,
    person_id: int = PersonId,
    service: PersonService = Depends(get_person_service),
):
    person = service.set_status(person_id, body.is_active)
    return success_response(
        PersonResponse.model_validate(person), "Estado de la persona actualizado correctamente"
    )
