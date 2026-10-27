from fastapi import APIRouter

from app.modules.permissions.permission_router import router as permissions_router
from app.modules.roles.role_router import router as roles_router

api_router = APIRouter()

api_router.include_router(permissions_router, prefix="/permissions", tags=["Permissions"])
api_router.include_router(roles_router, prefix="/roles", tags=["Roles"])
