from typing import Generic, Literal, TypeVar

from fastapi import Query
from pydantic import BaseModel, Field

T = TypeVar("T")


class PageParams:
    """Parámetros de paginación de las consultas de lista."""

    def __init__(
        self,
        page: int = Query(default=1, ge=1, description="Número de página"),
        page_size: int = Query(default=20, ge=1, le=100, description="Elementos por página"),
    ) -> None:
        self.page = page
        self.page_size = page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)


SortOrder = Literal["asc", "desc"]
