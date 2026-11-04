from app.core.exceptions import UnprocessableEntityError


class DashboardInvalidPeriodError(UnprocessableEntityError):
    default_message = "El periodo solicitado no es válido"
