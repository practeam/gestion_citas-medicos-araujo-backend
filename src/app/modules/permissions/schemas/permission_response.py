from pydantic import BaseModel, ConfigDict

from app.shared.pagination.page import PageResult


class PermissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    is_active: bool


PermissionListResult = PageResult[PermissionResponse]
