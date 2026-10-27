from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.staff_members.services.staff_member_service import StaffMemberService
from app.shared.database.session import get_db


def get_staff_member_service(db: Session = Depends(get_db)) -> StaffMemberService:
    return StaffMemberService(db)
