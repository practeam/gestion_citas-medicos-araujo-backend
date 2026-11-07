from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.conversations.models.message_media_model import MessageMedia


class MessageMediaRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_message(self, message_id: int) -> MessageMedia | None:
        return self._session.scalars(select(MessageMedia).where(MessageMedia.message_id == message_id)).first()

    def add(self, media: MessageMedia) -> None:
        self._session.add(media)
        self._session.flush()
