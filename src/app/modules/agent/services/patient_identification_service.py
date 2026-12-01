"""Identificación, verificación y registro de pacientes desde la conversación (spec 30 §4 y §5).

Orquesta servicios existentes (`PersonService`, `PatientService`, `ConversationService`); no duplica sus reglas.
Toda la seguridad se aplica aquí, en código: el modelo solo pasa texto y recibe códigos.
"""

import logging
import re
from datetime import date

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError
from app.modules.agent.agent_constants import IDENTITY_PENDING, IDENTITY_UNIDENTIFIED, IDENTITY_VERIFIED
from app.modules.agent.models.conversation_agent_context_model import ConversationAgentContext
from app.modules.agent.services.agent_context_service import AgentContextService
from app.modules.agent.services.tool_result import ToolResult, failure, success
from app.modules.conversations.services.conversation_service import (
    CONTACT_LAST_NAME,
    ConversationService,
    phone_digits,
)
from app.modules.patients.models.patient_model import Patient
from app.modules.patients.services.patient_service import PatientService
from app.modules.persons.models.person_model import Person
from app.modules.persons.services.person_service import PersonService

logger = logging.getLogger(__name__)

DOCUMENT_TYPE = "DNI"
DNI_LENGTH = 8
MAX_NAME_LENGTH = 100
_NAME_EXTRA = " '-."


def normalize_dni(value: str) -> str | None:
    """Solo dígitos; un DNI peruano tiene 8."""
    digits = "".join(ch for ch in value or "" if ch.isdigit())
    return digits if len(digits) == DNI_LENGTH else None


def clean_name(value: str | None, required: bool = True) -> str | None:
    """Nombre normalizado (espacios y mayúsculas razonables) o `None` si es inválido; vacío válido si no es obligatorio."""
    text = re.sub(r"\s+", " ", (value or "").strip())
    if not text:
        return None
    if len(text) > MAX_NAME_LENGTH or not any(ch.isalpha() for ch in text):
        return None
    if not all(ch.isalpha() or ch in _NAME_EXTRA for ch in text):
        return None
    return " ".join(word[:1].upper() + word[1:].lower() if word.isupper() or word.islower() else word for word in text.split(" "))


def normalize_whatsapp(value: str | None) -> str | None:
    """`+<dígitos>`; un celular peruano de 9 dígitos (empieza con 9) recibe el prefijo 51. `None` si no es un número."""
    digits = phone_digits(value)
    if digits is None:
        return None
    if len(digits) == 9 and digits.startswith("9"):
        digits = "51" + digits
    return f"+{digits}"


def _first_name(person: Person) -> str:
    return person.first_name.split(" ")[0]


class PatientIdentificationService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._context = AgentContextService(session)
        self._persons = PersonService(session)
        self._patients = PatientService(session)
        self._conversations = ConversationService(session)

    # --- identificar por DNI --------------------------------------------------------------------

    def identify(self, conversation_id: int, document_number: str) -> ToolResult:
        context = self._context.get(conversation_id)
        if context.verification_locked:
            return failure("verification_locked", "No se puede continuar con esta verificación. Deriva con identity_unverified.")
        dni = normalize_dni(document_number)
        if dni is None:
            return failure("invalid_document", "El DNI debe tener 8 dígitos. Pídelo de nuevo.")

        person = self._persons.find_by_document(DOCUMENT_TYPE, dni)
        if person is None:
            self._reset(context)
            return failure("not_found", "No hay un paciente con ese DNI. Pide sus nombres y apellidos para registrarlo.")
        patient = self._patients.find_by_person_id(person.id)
        if not person.is_active or (patient is not None and not patient.is_active):
            return failure("patient_inactive", "No puedes continuar con este paciente. Deriva con el motivo other.")

        if self._number_matches(conversation_id, person):
            return self._verified(context, conversation_id, person, patient, by_number=True)
        if person.birth_date is None:
            self._reset(context)
            return failure("cannot_verify", "No se puede verificar su identidad por este medio. Deriva con identity_unverified.")
        context.identity_status = IDENTITY_PENDING
        context.pending_person_id = person.id
        context.patient_id = None
        self._context.save(context)
        return success("needs_birth_date", "Pide la fecha de nacimiento del paciente (día, mes y año) para verificar su identidad.")

    # --- verificar con fecha de nacimiento ------------------------------------------------------

    def verify_birth_date(self, conversation_id: int, value: str) -> ToolResult:
        context = self._context.get(conversation_id)
        if context.verification_locked:
            return failure("verification_locked", "Verificación bloqueada. Deriva con identity_unverified.")
        if context.identity_status != IDENTITY_PENDING or context.pending_person_id is None:
            return failure("no_pending_verification", "Primero identifica al paciente con su DNI.")
        try:
            given = date.fromisoformat((value or "").strip())
        except ValueError:
            return failure("invalid_date", "Pide la fecha otra vez y envíala como AAAA-MM-DD.")

        person = self._persons.get(context.pending_person_id)
        if person.birth_date is not None and person.birth_date == given:
            patient = self._patients.find_by_person_id(person.id)
            return self._verified(context, conversation_id, person, patient, by_number=False)

        context.verification_attempts += 1
        if context.verification_attempts >= self._settings.agent_max_verification_attempts:
            context.verification_locked = True
            context.identity_status = IDENTITY_UNIDENTIFIED
            context.pending_person_id = None
            self._context.save(context)
            logger.warning(
                "Identity verification locked",
                extra={"event": "agent.verification_locked", "conversation_id": conversation_id},
            )
            return failure("verification_locked", "Intentos agotados. Deriva con identity_unverified.")
        self._context.save(context)
        remaining = self._settings.agent_max_verification_attempts - context.verification_attempts
        return failure("mismatch", "No coincide. Pide que la revise, sin dar pistas.", attempts_left=remaining)

    # --- registrar ------------------------------------------------------------------------------

    def register(
        self,
        conversation_id: int,
        first_name: str,
        last_name: str,
        maternal_last_name: str = "",
        document_number: str = "",
        whatsapp: str = "",
        is_self: bool = True,
    ) -> ToolResult:
        context = self._context.get(conversation_id)
        first = clean_name(first_name)
        last = clean_name(last_name)
        maternal = clean_name(maternal_last_name) if (maternal_last_name or "").strip() else None
        if first is None or last is None or ((maternal_last_name or "").strip() and maternal is None):
            return failure("invalid_name", "Pide los nombres y apellidos de nuevo: solo letras y hasta 100 caracteres.")

        dni = None
        if (document_number or "").strip():
            dni = normalize_dni(document_number)
            if dni is None:
                return failure("invalid_document", "El DNI debe tener 8 dígitos. Pídelo de nuevo o continúa sin DNI.")
            if self._persons.find_by_document(DOCUMENT_TYPE, dni) is not None:
                return failure("document_in_use", "Ese DNI ya está registrado. Identifica al paciente con su DNI en lugar de registrarlo.")

        phone = None
        if (whatsapp or "").strip():
            phone = normalize_whatsapp(whatsapp)
            if phone is None:
                return failure("invalid_whatsapp", "El número de WhatsApp no es válido. Pídelo de nuevo.")

        repeated = self._already_registered(context, first, last, maternal)
        if repeated is not None:
            return repeated

        try:
            if is_self:
                person = self._complete_own_person(conversation_id, first, last, maternal, dni)
                if isinstance(person, ToolResult):
                    return person
            else:
                data = {"first_name": first, "last_name": last, "maternal_last_name": maternal, "phone_whatsapp": phone}
                if dni:
                    data.update(document_type=DOCUMENT_TYPE, document_number=dni)
                person = self._persons.create(data)
            patient, _ = self._patients.create(person.id, None, None)
        except AppError:
            self._session.rollback()
            return failure("registration_failed", "No se pudo registrar. Deriva con el motivo other.")

        context.patient_id = patient.id
        context.identity_status = IDENTITY_VERIFIED
        context.pending_person_id = None
        self._context.save(context)
        logger.info(
            "Patient registered by the agent",
            extra={"event": "agent.patient_registered", "conversation_id": conversation_id, "patient_id": patient.id},
        )
        return success(
            "registered",
            "Paciente registrado. Continúa con la cita.",
            first_name=_first_name(person),
            has_whatsapp=bool(person.phone_whatsapp),
        )

    # --- utilidades -----------------------------------------------------------------------------

    def _complete_own_person(
        self, conversation_id: int, first: str, last: str, maternal: str | None, dni: str | None
    ) -> Person | ToolResult:
        """Quien escribe es el paciente: se completa la persona provisional del contacto (sin duplicados)."""
        conversation = self._conversations.get(conversation_id)
        person = self._persons.get(conversation.person_id)
        if person.last_name != CONTACT_LAST_NAME or self._patients.find_by_person_id(person.id) is not None:
            return failure("person_exists", "Este número ya está asociado a otra persona. Pide su DNI para identificarla.")
        changes = {"first_name": first, "last_name": last, "maternal_last_name": maternal}
        if dni:
            changes.update(document_type=DOCUMENT_TYPE, document_number=dni)
        return self._persons.update(person.id, changes)

    def _already_registered(
        self, context: ConversationAgentContext, first: str, last: str, maternal: str | None
    ) -> ToolResult | None:
        """Mensajes duplicados o reintentos: el mismo registro no crea otra persona."""
        if context.patient_id is None or context.identity_status != IDENTITY_VERIFIED:
            return None
        _, person = self._patients.get(context.patient_id)
        same = (
            person.first_name.lower() == first.lower()
            and person.last_name.lower() == last.lower()
            and (person.maternal_last_name or "").lower() == (maternal or "").lower()
        )
        if not same:
            return None
        return success("registered", "Ya estaba registrado. Continúa con la cita.", first_name=_first_name(person))

    def _number_matches(self, conversation_id: int, person: Person) -> bool:
        """El número que escribe coincide con el WhatsApp o el teléfono registrados del paciente."""
        sender = self._conversations.get(conversation_id).external_contact_id
        if not sender or not sender.isdigit():  # un BSUID u otro identificador no es un número
            return False
        return sender in {phone_digits(person.phone_whatsapp), phone_digits(person.phone)}

    def _verified(
        self, context: ConversationAgentContext, conversation_id: int, person: Person, patient: Patient | None, by_number: bool
    ) -> ToolResult:
        if patient is None:  # la persona existía sin ser paciente: se completa el registro
            try:
                patient, _ = self._patients.create(person.id, None, None)
            except AppError:
                self._session.rollback()
                return failure("registration_failed", "No se pudo continuar. Deriva con el motivo other.")
        context.patient_id = patient.id
        context.identity_status = IDENTITY_VERIFIED
        context.pending_person_id = None
        self._context.save(context)
        if by_number:
            # La bandeja del personal debe mostrar a la persona real, no a la provisional del contacto.
            self._conversations.relink_person(conversation_id, person.id)
        logger.info(
            "Patient identified by the agent",
            extra={"event": "agent.patient_identified", "conversation_id": conversation_id, "by_number": by_number},
        )
        return success("verified", "Identificado. Salúdalo por su nombre y pregunta para qué día quiere la cita.", first_name=_first_name(person))

    def _reset(self, context: ConversationAgentContext) -> None:
        context.patient_id = None
        context.pending_person_id = None
        context.identity_status = IDENTITY_UNIDENTIFIED
        self._context.save(context)
