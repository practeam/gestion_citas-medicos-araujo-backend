from pydantic import BaseModel, ConfigDict, Field

from app.modules.roles.schemas.role_response import RoleResponse


class StaffRoleAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_id: int = Field(gt=0)


class StaffRoleResponse(BaseModel):
    """Vínculo `staff_role` con los datos mínimos del rol (sin permisos expandidos)."""

    staff_member_id: int
    role: RoleResponse
