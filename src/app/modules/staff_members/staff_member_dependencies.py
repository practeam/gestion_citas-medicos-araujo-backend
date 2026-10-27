from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.staff_members.services.staff_member_service import StaffMemberService
from app.modules.staff_members.services.staff_role_service import StaffRoleService
from app.modules.staff_members.services.staff_specialty_service import StaffSpecialtyService
from app.shared.database.session import get_db


def get_staff_member_service(db: Session = Depends(get_db)) -> StaffMemberService:
    return StaffMemberService(db)


def get_staff_role_service(db: Session = Depends(get_db)) -> StaffRoleService:
    return StaffRoleService(db)


def get_staff_specialty_service(db: Session = Depends(get_db)) -> StaffSpecialtyService:
    return StaffSpecialtyService(db)
