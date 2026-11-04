from typing import Literal

from pydantic import BaseModel, Field


class CurrentUserResponse(BaseModel):
    person_id: int
    staff_member_id: int
    first_name: str
    last_name: str
    maternal_last_name: str | None
    email: str | None
    roles: list[str] = Field(description="Nombres de los roles activos")
    permissions: list[str] = Field(description="Permisos efectivos (unión de los roles activos)")


class LoginResult(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Vigencia del token en segundos")
    user: CurrentUserResponse


class LogoutResult(BaseModel):
    logged_out: bool = True
