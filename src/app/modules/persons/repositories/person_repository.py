from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.modules.persons.models.person_model import Person
from app.shared.pagination.page import SortOrder

SORTABLE = {
    "id": Person.id,
    "last_name": Person.last_name,
    "first_name": Person.first_name,
    "created_at": Person.created_at,
}


def apply_name_search(statement: Select, name: str) -> Select:
    """Cada palabra buscada debe aparecer en el nombre, apellido paterno o materno."""
    for token in name.lower().split():
        statement = statement.where(
            or_(
                func.lower(Person.first_name).contains(token, autoescape=True),
                func.lower(Person.last_name).contains(token, autoescape=True),
                func.lower(Person.maternal_last_name).contains(token, autoescape=True),
            )
        )
    return statement


class PersonRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, person_id: int) -> Person | None:
        return self._session.get(Person, person_id)

    def find_by_phone(self, phones: list[str]) -> Person | None:
        """Persona activa con alguno de los números exactos.

        Primero coincide con `phone_whatsapp`; si ninguna lo tiene, con `phone` (datos anteriores al campo).
        Entre varias, la más antigua.
        """
        for column in (Person.phone_whatsapp, Person.phone):
            person = self._session.scalars(
                select(Person).where(column.in_(phones), Person.is_active.is_(True)).order_by(Person.id)
            ).first()
            if person is not None:
                return person
        return None

    def find_by_document(
        self, document_type: str, document_number: str, exclude_id: int | None = None
    ) -> Person | None:
        statement = select(Person).where(
            Person.document_type == document_type, Person.document_number == document_number
        )
        if exclude_id is not None:
            statement = statement.where(Person.id != exclude_id)
        return self._session.scalars(statement).first()

    def add(self, person: Person) -> None:
        self._session.add(person)
        self._session.flush()

    def list(
        self,
        name: str | None,
        document_type: str | None,
        document_number: str | None,
        is_active: bool | None,
        sort_by: str,
        order: SortOrder,
        offset: int,
        limit: int,
    ) -> tuple[list[Person], int]:
        statement = select(Person)
        if name:
            statement = apply_name_search(statement, name)
        if document_type is not None:
            statement = statement.where(Person.document_type == document_type)
        if document_number is not None:
            statement = statement.where(Person.document_number == document_number)
        if is_active is not None:
            statement = statement.where(Person.is_active == is_active)

        column = SORTABLE[sort_by]
        direction = column.desc() if order == "desc" else column.asc()
        total = self._session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        items = self._session.scalars(
            statement.order_by(direction, Person.id).offset(offset).limit(limit)
        ).all()
        return list(items), total
