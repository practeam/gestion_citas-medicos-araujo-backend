import logging

from fastapi import APIRouter, Depends

from app.modules.auth.auth_dependencies import get_auth_service, get_current_user
from app.modules.auth.schemas.auth_request import LoginRequest
from app.modules.auth.schemas.auth_response import CurrentUserResponse, LoginResult, LogoutResult
from app.modules.auth.services.auth_service import AuthenticatedUser, AuthService
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

logger = logging.getLogger(__name__)

router = APIRouter()


def _to_response(user: AuthenticatedUser) -> CurrentUserResponse:
    return CurrentUserResponse(
        person_id=user.person_id,
        staff_member_id=user.staff_member_id,
        first_name=user.first_name,
        last_name=user.last_name,
        maternal_last_name=user.maternal_last_name,
        email=user.email,
        roles=list(user.roles),
        permissions=sorted(user.permissions),
    )


@router.post(
    "/login",
    response_model=ApiResponse[LoginResult],
    summary="Iniciar sesión (público)",
    responses=error_responses(401, 422, 500),
)
def login(body: LoginRequest, service: AuthService = Depends(get_auth_service)):
    token, user = service.login(body.email, body.password)
    result = LoginResult(
        access_token=token.access_token, expires_in=token.expires_in, user=_to_response(user)
    )
    return success_response(result, "Inicio de sesión correcto")


@router.get(
    "/me",
    response_model=ApiResponse[CurrentUserResponse],
    summary="Obtener el usuario autenticado con sus roles y permisos efectivos",
    responses=error_responses(401, 500),
)
def get_me(user: AuthenticatedUser = Depends(get_current_user)):
    return success_response(_to_response(user), "Usuario autenticado obtenido correctamente")


@router.post(
    "/logout",
    response_model=ApiResponse[LogoutResult],
    summary="Cerrar sesión",
    description=(
        "El JWT es stateless: el cliente debe descartar el token. Este endpoint registra el cierre de "
        "sesión, pero no invalida el token emitido; sus efectos de autorización se recalculan en cada "
        "solicitud y el token expira por sí solo."
    ),
    responses=error_responses(401, 500),
)
def logout(user: AuthenticatedUser = Depends(get_current_user)):
    logger.info("Logout", extra={"event": "auth.logout", "person_id": user.person_id})
    return success_response(LogoutResult(), "Sesión cerrada. Descarte el token en el cliente")
