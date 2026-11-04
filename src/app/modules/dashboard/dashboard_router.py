from fastapi import APIRouter, Depends

from app.modules.auth.auth_dependencies import require_permission
from app.modules.dashboard.dashboard_dependencies import get_dashboard_service
from app.modules.dashboard.schemas.dashboard_request import DashboardFilters
from app.modules.dashboard.schemas.dashboard_response import DashboardResult
from app.modules.dashboard.services.dashboard_service import DashboardService
from app.shared.schemas.api_response import ApiResponse, error_responses, success_response

router = APIRouter()


@router.get(
    "",
    dependencies=[require_permission("dashboard.read")],
    response_model=ApiResponse[DashboardResult],
    summary="Dashboard: indicadores y gráficas de pacientes y citas del periodo",
    description=(
        "Devuelve en una sola respuesta las cuatro tarjetas y los cinco gráficos. Las fechas se interpretan "
        "en la zona horaria de la clínica y el rango es inclusivo. `current_month` y `current_year` abarcan el "
        "mes/año calendario completo; `last_30_days` termina hoy; `last_6_months` son los 6 meses calendario "
        "que terminan en el actual."
    ),
    responses=error_responses(401, 403, 422, 500),
)
def get_dashboard(
    filters: DashboardFilters = Depends(), service: DashboardService = Depends(get_dashboard_service)
):
    return success_response(service.get_dashboard(filters), "Dashboard obtenido correctamente")
