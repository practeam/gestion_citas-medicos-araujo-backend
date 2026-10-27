from datetime import timezone
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime

# Fecha y hora que exige zona horaria y se normaliza a UTC, para devolver siempre el mismo instante.
UTCDatetime = Annotated[AwareDatetime, AfterValidator(lambda value: value.astimezone(timezone.utc))]
