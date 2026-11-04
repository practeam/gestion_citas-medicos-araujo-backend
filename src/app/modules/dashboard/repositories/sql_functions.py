"""Agrupación temporal en la zona horaria de la clínica, ejecutada en la base de datos.

PostgreSQL: `CAST(date_trunc('<granularidad>', columna AT TIME ZONE '<zona>') AS DATE)`.
SQLite (solo pruebas): una función Python registrada con `register_sqlite_functions` que replica la
misma semántica (semana ISO que empieza en lunes). El motor de producción es siempre PostgreSQL.
"""

import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import Date
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql import literal_column
from sqlalchemy.sql.functions import FunctionElement

_GRANULARITIES = {"day", "week", "month"}
_ZONE_NAME = re.compile(r"^[A-Za-z0-9_+\-/]+$")


class local_bucket(FunctionElement):  # noqa: N801 (se usa como una función SQL)
    """Fecha local de inicio del intervalo (día, semana o mes) al que pertenece un instante."""

    type = Date()
    inherit_cache = True
    name = "local_bucket"

    def __init__(self, column, time_zone: str, granularity: str) -> None:
        # Valores validados e incrustados como literales: no provienen de texto libre del cliente.
        if granularity not in _GRANULARITIES or not _ZONE_NAME.match(time_zone):
            raise ValueError("Granularidad o zona horaria no válidas")
        ZoneInfo(time_zone)
        super().__init__(column, literal_column(f"'{time_zone}'"), literal_column(f"'{granularity}'"))


@compiles(local_bucket, "postgresql")
def _compile_postgresql(element, compiler, **kw) -> str:
    column, zone, granularity = (compiler.process(clause, **kw) for clause in element.clauses)
    return f"CAST(date_trunc({granularity}, {column} AT TIME ZONE {zone}) AS DATE)"


@compiles(local_bucket)
def _compile_default(element, compiler, **kw) -> str:
    return f"local_bucket({', '.join(compiler.process(c, **kw) for c in element.clauses)})"


def _sqlite_local_bucket(value: str | None, time_zone: str, granularity: str) -> str | None:
    if value is None:
        return None
    local = datetime.fromisoformat(value).replace(tzinfo=timezone.utc).astimezone(ZoneInfo(time_zone)).date()
    if granularity == "week":
        local = local - timedelta(days=local.weekday())
    elif granularity == "month":
        local = date(local.year, local.month, 1)
    return local.isoformat()


def register_sqlite_functions(dbapi_connection: sqlite3.Connection) -> None:
    dbapi_connection.create_function("local_bucket", 3, _sqlite_local_bucket, deterministic=True)
