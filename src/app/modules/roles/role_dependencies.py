from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.roles.services.role_permission_service import RolePermissionService
from app.modules.roles.services.role_service import RoleService
from app.shared.database.session import get_db


def get_role_service(db: Session = Depends(get_db)) -> RoleService:
    return RoleService(db)


def get_role_permission_service(db: Session = Depends(get_db)) -> RolePermissionService:
    return RolePermissionService(db)
