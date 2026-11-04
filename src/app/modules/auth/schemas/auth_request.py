from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(description="Correo electrónico de la persona")
    password: str = Field(min_length=1, max_length=128, description="Contraseña en texto plano (solo viaja por HTTPS)")
