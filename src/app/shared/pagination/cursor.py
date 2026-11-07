"""Paginación por cursor (keyset) para historiales grandes: el costo no crece con la profundidad.

El cursor es opaco para el cliente: codifica el par (`ts`, `id`) del último elemento entregado y la
siguiente página se pide con `(ts, id) < cursor` sobre un índice que empieza por esas columnas. A
diferencia de `OFFSET`, no recorre ni descarta las filas anteriores.
"""

import base64
import binascii
import json
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel

from app.core.exceptions import UnprocessableEntityError

T = TypeVar("T")


class InvalidCursorError(UnprocessableEntityError):
    default_message = "El cursor de paginación no es válido"


class CursorParams:
    """Parámetros comunes de las consultas paginadas por cursor."""

    def __init__(
        self,
        limit: int = Query(default=30, ge=1, le=100, description="Elementos por página"),
        cursor: str | None = Query(
            default=None,
            max_length=200,
            description="Cursor opaco (`next_cursor` de la página anterior) para retroceder en el historial",
        ),
    ) -> None:
        self.limit = limit
        self.cursor = cursor


class CursorPage(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None
    has_more: bool


def encode_cursor(ts: datetime, item_id: int) -> str:
    payload = {"t": ts.astimezone(timezone.utc).isoformat(), "i": item_id}
    return base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        payload = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        ts = datetime.fromisoformat(payload["t"])
        item_id = int(payload["i"])
    except (binascii.Error, ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        raise InvalidCursorError() from exc
    if ts.tzinfo is None or item_id < 0:
        raise InvalidCursorError()
    return ts.astimezone(timezone.utc), item_id


def build_cursor_page(
    rows: list[T],
    limit: int,
    key: Callable[[T], tuple[datetime, int]],
    window_start: datetime | None = None,
    older_exists: Callable[[datetime], bool] | None = None,
) -> tuple[list[T], str | None, bool]:
    """Recorta `limit + 1` filas y calcula el cursor de la página anterior (más antigua).

    En la primera página el historial se acota a una ventana reciente (`window_start`). Si la ventana
    se agota pero existe historial anterior, el cursor apunta justo antes de ella, de modo que el
    cliente puede seguir retrocediendo sin huecos ni solapamientos.
    """
    items = rows[:limit]
    if len(rows) > limit:
        return items, encode_cursor(*key(items[-1])), True
    if window_start is not None and older_exists is not None and older_exists(window_start):
        return items, encode_cursor(window_start, 0), True
    return items, None, False
