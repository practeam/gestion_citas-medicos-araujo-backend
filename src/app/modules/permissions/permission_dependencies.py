from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.permissions.services.permission_service import PermissionService
from app.shared.database.session import get_db


def get_permission_service(db: Session = Depends(get_db)) -> PermissionService:
    return PermissionService(db)
