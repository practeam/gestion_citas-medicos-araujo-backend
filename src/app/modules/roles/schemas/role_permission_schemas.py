from pydantic import BaseModel, ConfigDict, Field

from app.modules.permissions.schemas.permission_response import PermissionResponse


class RolePermissionAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    permission_id: int = Field(gt=0)


class RolePermissionResponse(BaseModel):
    """Vínculo `role_permission` con los datos mínimos del permiso (incluye `is_active`)."""

    role_id: int
    permission: PermissionResponse
