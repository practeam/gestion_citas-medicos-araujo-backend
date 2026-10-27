from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.persons.services.person_service import PersonService
from app.shared.database.session import get_db


def get_person_service(db: Session = Depends(get_db)) -> PersonService:
    return PersonService(db)
