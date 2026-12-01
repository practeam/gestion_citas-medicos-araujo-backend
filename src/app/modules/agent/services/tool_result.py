"""Resultado uniforme de las herramientas del agente (spec 30 §6.1).

Nunca lleva trazas ni mensajes internos: solo un código corto, datos mínimos y una instrucción breve para el modelo.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

WEEKDAYS_ES = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


@dataclass
class ToolResult:
    ok: bool
    code: str
    data: dict[str, Any] = field(default_factory=dict)
    hint: str = ""  # message_for_model

    def to_json(self) -> str:
        return json.dumps(
            {"ok": self.ok, "code": self.code, "data": self.data, "message_for_model": self.hint},
            ensure_ascii=False,
            default=str,
        )


def success(code: str = "ok", hint: str = "", **data: Any) -> ToolResult:
    return ToolResult(True, code, data, hint)


def failure(code: str, hint: str = "", **data: Any) -> ToolResult:
    return ToolResult(False, code, data, hint)


def local_parts(moment: datetime, tz: ZoneInfo) -> dict[str, str]:
    """Fecha, día de la semana y hora locales (nunca UTC) de un instante."""
    local = moment.astimezone(tz)
    return {
        "date": local.date().isoformat(),
        "weekday": WEEKDAYS_ES[local.weekday()],
        "time": local.strftime("%H:%M"),
    }
