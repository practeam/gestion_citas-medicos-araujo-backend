"""Herramientas de Strands para identificar pacientes y agendar citas (spec 30 §6).

Son delgadas: validan, llaman a los servicios y devuelven un JSON uniforme. El contexto de la conversación
(`conversation_id`) lo fija el runtime por turno: **no es un argumento del modelo**, de modo que el modelo no
puede consultar ni agendar para otro paciente. Cada llamada usa su propia sesión y transacción.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.agent.services.booking_service import BookingService
from app.modules.agent.services.patient_identification_service import PatientIdentificationService
from app.modules.agent.services.tool_result import ToolResult, failure

logger = logging.getLogger(__name__)

# Códigos tras los cuales el código (no el modelo) deriva a personal.
HANDOFF_CODES = {"verification_locked": "identity_unverified", "cannot_verify": "identity_unverified"}


@dataclass(frozen=True)
class ToolRuntime:
    conversation_id: int
    session_factory: Callable[[], Session]
    settings: Settings
    request_handoff: Callable[[str], None]


def _run(runtime: ToolRuntime, name: str, action: Callable[[Session], ToolResult]) -> str:
    started = time.monotonic()
    try:
        with runtime.session_factory() as session:
            result = action(session)
    except Exception as exc:  # noqa: BLE001 - el modelo nunca recibe trazas ni mensajes internos
        logger.error(
            "Agent tool failed",
            extra={"event": "agent.tool_failed", "tool": name, "conversation_id": runtime.conversation_id, "error": type(exc).__name__},
        )
        result = failure("internal_error", "Hubo un problema técnico. Si persiste, deriva con el motivo agent_error.")
    reason = HANDOFF_CODES.get(result.code)
    if reason:
        runtime.request_handoff(reason)
    # Sin argumentos ni datos personales en el log.
    logger.info(
        "Agent tool called",
        extra={
            "event": "agent.tool_called", "tool": name, "code": result.code,
            "conversation_id": runtime.conversation_id, "duration_ms": int((time.monotonic() - started) * 1000),
        },
    )  # fmt: skip
    return result.to_json()


def build_appointment_tools(runtime: ToolRuntime) -> list[Any]:
    from strands import tool

    settings = runtime.settings
    conversation_id = runtime.conversation_id

    @tool
    def get_clinic_info() -> str:
        """Datos de la clínica: nombre, dirección y teléfono."""
        return _run(runtime, "get_clinic_info", lambda s: BookingService(s, settings).clinic_info())

    @tool
    def list_procedures(query: str = "") -> str:
        """Lista los procedimientos disponibles con su duración aproximada.

        Args:
            query: Texto para filtrar por nombre (opcional).
        """
        return _run(runtime, "list_procedures", lambda s: BookingService(s, settings).list_procedures(query))

    @tool
    def identify_patient(document_number: str) -> str:
        """Busca al paciente por su DNI y lo identifica en la conversación.

        Args:
            document_number: DNI de 8 dígitos que escribió el usuario.
        """
        return _run(
            runtime, "identify_patient",
            lambda s: PatientIdentificationService(s, settings).identify(conversation_id, document_number),
        )  # fmt: skip

    @tool
    def verify_patient_birth_date(birth_date: str) -> str:
        """Verifica la identidad del paciente con su fecha de nacimiento (cuando identify_patient lo pide).

        Args:
            birth_date: Fecha de nacimiento en formato AAAA-MM-DD.
        """
        return _run(
            runtime, "verify_patient_birth_date",
            lambda s: PatientIdentificationService(s, settings).verify_birth_date(conversation_id, birth_date),
        )  # fmt: skip

    @tool
    def register_patient(
        first_name: str,
        last_name: str,
        is_self: bool,
        maternal_last_name: str = "",
        document_number: str = "",
        whatsapp: str = "",
    ) -> str:
        """Registra a un paciente nuevo.

        Args:
            first_name: Nombres del paciente.
            last_name: Apellido paterno.
            is_self: True si quien escribe es el propio paciente; False si agenda para otra persona.
            maternal_last_name: Apellido materno (opcional).
            document_number: DNI de 8 dígitos (opcional).
            whatsapp: WhatsApp del paciente, solo si es una persona distinta de quien escribe (opcional).
        """
        return _run(
            runtime, "register_patient",
            lambda s: PatientIdentificationService(s, settings).register(
                conversation_id, first_name, last_name, maternal_last_name, document_number, whatsapp, is_self
            ),
        )  # fmt: skip

    @tool
    def find_available_slots(
        date_from: str,
        date_to: str = "",
        part_of_day: str = "any",
        procedure_ids: list[int] | None = None,
        reschedule_ref: str = "",
        any_professional: bool = False,
    ) -> str:
        """Busca horarios libres reales (hasta 5 opciones). Nunca inventes horarios: usa solo estos.

        Args:
            date_from: Primer día a buscar, AAAA-MM-DD.
            date_to: Último día a buscar, AAAA-MM-DD (opcional; por defecto el mismo día).
            part_of_day: morning (mañana), afternoon (tarde), evening (noche) o any.
            procedure_ids: Identificadores de procedimientos (de list_procedures) si el usuario eligió alguno.
            reschedule_ref: appointment_ref de la cita que se quiere reprogramar (solo al reprogramar).
            any_professional: True para buscar con cualquier profesional en lugar del mismo de la cita (solo al reprogramar).
        """
        return _run(
            runtime, "find_available_slots",
            lambda s: BookingService(s, settings).find_slots(
                conversation_id, date_from, date_to, part_of_day, procedure_ids, reschedule_ref, any_professional
            ),
        )  # fmt: skip

    @tool
    def book_appointment(slot_id: str, user_confirmed: bool, reason: str = "") -> str:
        """Agenda la cita en el horario elegido. Solo después de que el usuario confirme el resumen.

        Args:
            slot_id: El slot_id exacto de la opción elegida, copiado sin cambios.
            user_confirmed: True únicamente si el usuario confirmó explícitamente el resumen.
            reason: Motivo de la consulta con las palabras del usuario (opcional).
        """
        return _run(
            runtime, "book_appointment",
            lambda s: BookingService(s, settings).book(conversation_id, slot_id, reason, user_confirmed),
        )  # fmt: skip

    @tool
    def cancel_appointment(appointment_ref: str, user_confirmed: bool, reason: str = "") -> str:
        """Cancela una cita del paciente (solo cambia su estado a cancelada). Solo tras la confirmación explícita del usuario.

        Args:
            appointment_ref: El appointment_ref exacto de la cita elegida (de list_my_appointments), sin cambios.
            user_confirmed: True únicamente si el usuario confirmó explícitamente que quiere cancelarla.
            reason: Motivo de la cancelación con las palabras del usuario (opcional).
        """
        return _run(
            runtime, "cancel_appointment",
            lambda s: BookingService(s, settings).cancel(conversation_id, appointment_ref, user_confirmed, reason),
        )  # fmt: skip

    @tool
    def reschedule_appointment(appointment_ref: str, slot_id: str, user_confirmed: bool) -> str:
        """Cambia la fecha y hora de una cita existente (la misma cita). Solo tras la confirmación explícita del usuario.

        Args:
            appointment_ref: El appointment_ref exacto de la cita a mover (de list_my_appointments).
            slot_id: El slot_id exacto del nuevo horario elegido, obtenido con find_available_slots usando esa misma cita en reschedule_ref.
            user_confirmed: True únicamente si el usuario confirmó explícitamente el cambio.
        """
        return _run(
            runtime, "reschedule_appointment",
            lambda s: BookingService(s, settings).reschedule(conversation_id, appointment_ref, slot_id, user_confirmed),
        )  # fmt: skip

    @tool
    def list_my_appointments() -> str:
        """Lista las próximas citas del paciente identificado, cada una con su appointment_ref."""
        return _run(runtime, "list_my_appointments", lambda s: BookingService(s, settings).list_appointments(conversation_id))

    return [
        get_clinic_info, list_procedures, identify_patient, verify_patient_birth_date,
        register_patient, find_available_slots, book_appointment, list_my_appointments,
        cancel_appointment, reschedule_appointment,
    ]  # fmt: skip
