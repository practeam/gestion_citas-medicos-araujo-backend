import logging
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.conversations.conversation_constants import HANDLER_STAFF, STATUS_CLOSED
from app.modules.conversations.conversation_exceptions import (
    AssignmentAlreadyEndedError,
    AssignmentConcurrencyError,
    AssignmentConversationClosedError,
    AssignmentNotFoundError,
    AssignmentStaffNotFoundError,
)
from app.modules.conversations.models.conversation_assignment_model import ConversationAssignment
from app.modules.conversations.models.conversation_model import Conversation
from app.modules.conversations.repositories.assignment_repository import AssignmentRepository
from app.modules.conversations.services.conversation_service import ConversationService
from app.modules.staff_members.services.staff_member_service import StaffMemberService
from app.modules.staff_members.staff_member_exceptions import StaffMemberNotFoundError

logger = logging.getLogger(__name__)


def _end(assignment: ConversationAssignment) -> None:
    """`ended_at` nunca puede ser anterior a `assigned_at`."""
    assignment.ended_at = max(datetime.now(timezone.utc), assignment.assigned_at)


class AssignmentService:
    """Historial de asignaciones; a lo sumo una activa por conversación (índice único parcial)."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._repository = AssignmentRepository(session)
        self._conversations = ConversationService(session)
        self._staff = StaffMemberService(session)

    def list_for_conversation(self, conversation_id: int) -> list[ConversationAssignment]:
        self._conversations.get(conversation_id)
        return self._repository.list_for_conversation(conversation_id)

    def list_assigned_to(
        self, staff_member_id: int, status: str | None, channel: str | None, page: int, page_size: int
    ) -> tuple[list[tuple[Conversation, ConversationAssignment]], int]:
        self._staff.get(staff_member_id)  # 404 si el personal no existe
        return self._repository.list_assigned_to(
            staff_member_id, status, channel, (page - 1) * page_size, page_size
        )

    def assign(self, conversation_id: int, staff_member_id: int) -> tuple[ConversationAssignment, bool]:
        """Asigna o transfiere en **una sola transacción**. Devuelve (asignación activa, creada)."""
        conversation = self._conversations.get(conversation_id)
        if conversation.status == STATUS_CLOSED:
            raise AssignmentConversationClosedError()
        try:
            self._staff.ensure_can_receive_work(staff_member_id)
        except StaffMemberNotFoundError as exc:
            raise AssignmentStaffNotFoundError() from exc

        active = self._repository.get_active(conversation_id)
        if active is not None and active.staff_member_id == staff_member_id:
            self._conversations.take_over_by_staff(conversation)
            return active, False  # repetir la asignación es idempotente

        try:
            if active is not None:
                _end(active)
                self._repository.flush()
            assignment = ConversationAssignment(conversation_id=conversation_id, staff_member_id=staff_member_id)
            self._repository.add(assignment)
            # Asignar fija el responsable en `staff` y da por atendida la derivación (spec 29 §7.2), en la misma transacción.
            conversation.handler = HANDLER_STAFF
            conversation.handoff_requested_at = None
            conversation.handoff_reason = None
            self._session.commit()
        except IntegrityError as exc:
            # Otra solicitud creó la asignación activa a la vez: se revierte también el cierre de la anterior.
            self._session.rollback()
            raise AssignmentConcurrencyError() from exc
        logger.info(
            "Conversation assigned",
            extra={
                "event": "conversation_assignment.created",
                "conversation_id": conversation_id,
                "assignment_id": assignment.id,
                "transfer": active is not None,
            },
        )
        return assignment, True

    def end(self, assignment_id: int) -> ConversationAssignment:
        """Termina la asignación; no cierra la conversación ni toca sus mensajes."""
        assignment = self._repository.get(assignment_id)
        if assignment is None:
            raise AssignmentNotFoundError()
        if assignment.ended_at is not None:
            raise AssignmentAlreadyEndedError()
        _end(assignment)
        self._repository.add(assignment)
        self._session.commit()
        logger.info(
            "Conversation assignment ended",
            extra={"event": "conversation_assignment.ended", "assignment_id": assignment.id},
        )
        return assignment
