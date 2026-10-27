from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.conversations.services.assignment_service import AssignmentService
from app.modules.conversations.services.conversation_service import ConversationService
from app.modules.conversations.services.message_service import MessageService
from app.shared.database.session import get_db


def get_conversation_service(db: Session = Depends(get_db)) -> ConversationService:
    return ConversationService(db)


def get_message_service(db: Session = Depends(get_db)) -> MessageService:
    return MessageService(db)


def get_assignment_service(db: Session = Depends(get_db)) -> AssignmentService:
    return AssignmentService(db)
