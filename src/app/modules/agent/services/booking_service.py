"""Búsqueda de horarios y agendamiento de citas desde la conversación (spec 30 §6 a §10).

Orquesta `AppointmentService`, `AppointmentDetailService`, `ProcedureService` y `SlotSearchService`; no
duplica sus reglas. Las citas se crean siempre `pending`. El paciente sale del estado de la conversación, nunca
del modelo, y solo se aceptan `slot_id` emitidos por este servicio.
"""

import logging
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError
from app.modules.agent.agent_constants import IDENTITY_VERIFIED
from app.modules.agent.models.conversation_agent_context_model import ConversationAgentContext
from app.modules.agent.repositories.bookable_staff_repository import BookableStaffRepository
from app.modules.agent.services.agent_context_service import AgentContextService
from app.modules.agent.services.slot_token import (
    SlotPayload,
    SlotTokenError,
    SlotTokenExpiredError,
    decode_slot,
    encode_slot,
)
from app.modules.agent.services.tool_result import ToolResult, failure, local_parts, success
from app.modules.appointments.appointment_constants import (
    BLOCKING_STATUSES,
    STATUS_CANCELLED,
    STATUS_CONFIRMED,
    STATUS_PENDING,
)
from app.modules.appointments.appointment_exceptions import (
    AppointmentOutsideAvailabilityError,
    AppointmentOverlapError,
)
from app.modules.appointments.services.appointment_detail_service import AppointmentDetailService
from app.modules.appointments.services.appointment_service import AppointmentService
from app.modules.availability.slot_search_service import Slot, SlotSearchService
from app.modules.clinics.services.clinic_service import ClinicService
from app.modules.procedures.procedure_exceptions import ProcedureNotFoundError
from app.modules.procedures.services.procedure_service import ProcedureService
from app.modules.staff_members.services.staff_member_service import StaffMemberService

logger = logging.getLogger(__name__)

MAX_OPTIONS = 5
MAX_REASON_LENGTH = 500
PARTS_OF_DAY = {"morning": (0, 12), "afternoon": (12, 18), "evening": (18, 24), "any": (0, 24)}
STATUS_LABELS = {STATUS_PENDING: "pendiente de confirmación", STATUS_CONFIRMED: "confirmada"}
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def clean_reason(value: str | None) -> str | None:
    text = re.sub(r"\s+", " ", _CONTROL.sub(" ", value or "")).strip()[:MAX_REASON_LENGTH]
    return text or None


def spread(items: list[Slot], quota: int) -> list[Slot]:
    """`quota` elementos repartidos a lo largo de la lista (no los primeros consecutivos)."""
    if quota >= len(items):
        return list(items)
    if quota == 1:
        return [items[0]]
    return [items[round(i * (len(items) - 1) / (quota - 1))] for i in range(quota)]


class BookingService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._tz = ZoneInfo(settings.app_timezone)
        self._context = AgentContextService(session)
        self._appointments = AppointmentService(session)
        self._details = AppointmentDetailService(session)
        self._procedures = ProcedureService(session)
        self._slots = SlotSearchService(session, settings.app_timezone)
        self._staff = StaffMemberService(session)

    # --- información ----------------------------------------------------------------------------

    def clinic_info(self) -> ToolResult:
        clinics, _ = ClinicService(self._session).list(None, True, "id", "asc", 1, 1)
        if not clinics:
            return failure("not_available", "No tienes datos de la clínica; deriva si el usuario los necesita.")
        clinic = clinics[0]
        return success(name=clinic.name, address=clinic.address, phone=clinic.phone)

    def list_procedures(self, query: str = "") -> ToolResult:
        items, _ = self._procedures.list((query or "").strip() or None, True, None, None, None, "name", "asc", 1, 10)
        procedures = []
        for item in items:
            entry = {"procedure_id": item.id, "name": item.name, "duration_minutes": item.base_duration_minutes}
            if self._settings.agent_show_prices:
                entry["price"] = str(item.base_price)
            procedures.append(entry)
        if not procedures:
            return failure("no_results", "No hay procedimientos con ese nombre. No inventes ninguno.")
        return success(procedures=procedures)

    # --- horarios -------------------------------------------------------------------------------

    def find_slots(
        self,
        conversation_id: int,
        date_from: str,
        date_to: str = "",
        part_of_day: str = "any",
        procedure_ids: list[int] | None = None,
    ) -> ToolResult:
        context = self._context.get(conversation_id)
        if part_of_day not in PARTS_OF_DAY:
            return failure("invalid_part_of_day", "Usa morning, afternoon, evening o any.")
        try:
            first = date.fromisoformat((date_from or "").strip())
            last = date.fromisoformat((date_to or "").strip()) if (date_to or "").strip() else first
        except ValueError:
            return failure("invalid_date", "Envía las fechas como AAAA-MM-DD.")
        if last < first:
            return failure("invalid_date", "La fecha final no puede ser anterior a la inicial.")
        if (last - first).days + 1 > self._settings.agent_slot_search_days:
            return failure("range_too_large", f"Busca como máximo {self._settings.agent_slot_search_days} días a la vez.")

        durations = self._duration(procedure_ids or [])
        if isinstance(durations, ToolResult):
            return durations
        minutes, names = durations

        now = datetime.now(timezone.utc)
        earliest = now + timedelta(minutes=self._settings.agent_min_lead_minutes)
        latest = now + timedelta(days=self._settings.agent_max_advance_days)
        start = max(self._local_midnight(first), earliest)
        end = min(self._local_midnight(last + timedelta(days=1)), latest)
        if start >= end:
            return failure("date_out_of_range", "Esa fecha no está disponible para agendar por este medio.")

        staff_ids = self._bookable_staff()
        if not staff_ids:
            return failure("no_slots", "No hay horarios para ofrecer por este medio. Ofrece derivar a una persona del equipo.")
        found = self._slots.find_free_slots(staff_ids, start, end, minutes, self._settings.agent_slot_step_minutes)
        chosen = self._select(self._filter_part_of_day(found, part_of_day))
        if not chosen:
            return failure("no_slots", "No hay horarios libres en ese rango. Ofrece otro día o derivar a una persona del equipo.")

        expires = now + timedelta(minutes=self._settings.agent_slot_ttl_minutes)
        options = []
        for slot in chosen:
            token = encode_slot(
                self._settings.jwt_secret_key,
                SlotPayload(
                    conversation_id, context.patient_id or 0, slot.staff_member_id,
                    slot.starts_at, slot.ends_at, tuple(procedure_ids or []), expires,
                ),
            )  # fmt: skip
            options.append({"slot_id": token, **local_parts(slot.starts_at, self._tz)})
        return success(
            hint="Ofrece estas opciones con día y hora. Copia el slot_id exactamente al agendar.",
            slots=options,
            duration_minutes=minutes,
            procedures=names,
        )

    # --- agendar --------------------------------------------------------------------------------

    def book(self, conversation_id: int, slot_id: str, reason: str = "", user_confirmed: bool = False) -> ToolResult:
        context = self._context.get(conversation_id)
        blocked = self._require_verified_patient(context)
        if blocked is not None:
            return blocked
        patient_id = context.patient_id
        assert patient_id is not None

        try:
            slot = decode_slot(self._settings.jwt_secret_key, slot_id, conversation_id)
        except SlotTokenExpiredError:
            return failure("slot_expired", "El horario venció. Busca horarios de nuevo.")
        except SlotTokenError:
            return failure("slot_invalid", "Ese horario no es válido. Busca horarios y usa un slot_id recibido.")
        if slot.patient_id not in (0, patient_id):
            return failure("slot_invalid", "Ese horario no es válido para este paciente. Busca horarios de nuevo.")

        summary = {**local_parts(slot.starts_at, self._tz), "procedures": self._procedure_names(slot.procedure_ids)}
        if not user_confirmed:
            return failure("confirmation_required", "Resume los datos al usuario y pide su confirmación explícita antes de agendar.", **summary)

        rule = self._check_rules(context, patient_id, slot)
        if rule is not None:
            return rule

        appointment_id = self._create(patient_id, slot, clean_reason(reason))
        if isinstance(appointment_id, ToolResult):
            return appointment_id

        today = datetime.now(self._tz).date()
        if context.bookings_day != today:
            context.bookings_day, context.bookings_today = today, 0
        context.bookings_today += 1
        self._context.save(context)
        logger.info(
            "Appointment booked by the agent",
            extra={"event": "agent.appointment_booked", "conversation_id": conversation_id, "appointment_id": appointment_id},
        )
        return success(
            "booked",
            "Dile que la cita quedó registrada y está pendiente de confirmación por el equipo. No digas que está confirmada.",
            status=STATUS_LABELS[STATUS_PENDING],
            **summary,
        )

    def list_appointments(self, conversation_id: int) -> ToolResult:
        context = self._context.get(conversation_id)
        blocked = self._require_verified_patient(context)
        if blocked is not None:
            return blocked
        assert context.patient_id is not None
        upcoming = self._upcoming(context.patient_id)[:MAX_OPTIONS]
        if not upcoming:
            return success("none", "El paciente no tiene citas próximas.", appointments=[])
        return success(
            appointments=[{**local_parts(a.starts_at, self._tz), "status": STATUS_LABELS[a.status]} for a in upcoming]
        )

    # --- reglas ---------------------------------------------------------------------------------

    def _require_verified_patient(self, context: ConversationAgentContext) -> ToolResult | None:
        if context.patient_id is None or context.identity_status != IDENTITY_VERIFIED:
            return failure("patient_required", "Primero identifica o registra al paciente.")
        return None

    def _check_rules(self, context: ConversationAgentContext, patient_id: int, slot: SlotPayload) -> ToolResult | None:
        now = datetime.now(timezone.utc)
        if slot.starts_at < now + timedelta(minutes=self._settings.agent_min_lead_minutes):
            return failure("too_soon", "Ese horario ya no admite agendamiento. Ofrece uno más adelante.")
        if slot.starts_at > now + timedelta(days=self._settings.agent_max_advance_days):
            return failure("too_far", "Ese horario queda demasiado lejos. Ofrece uno más cercano.")
        today = datetime.now(self._tz).date()
        if context.bookings_day == today and context.bookings_today >= self._settings.agent_max_bookings_per_day:
            return failure("daily_limit", "Se alcanzó el máximo de citas por este medio hoy. Deriva con el motivo out_of_scope.")
        upcoming = self._upcoming(patient_id)
        if len(upcoming) >= self._settings.agent_max_active_appointments:
            return failure("active_limit", "El paciente ya tiene el máximo de citas próximas. Deriva con el motivo out_of_scope.")
        day = slot.starts_at.astimezone(self._tz).date()
        if any(a.starts_at.astimezone(self._tz).date() == day for a in upcoming):
            return failure("duplicate_appointment", "El paciente ya tiene una cita ese día. Ofrece otro día o deriva.")
        return None

    def _create(self, patient_id: int, slot: SlotPayload, reason: str | None) -> int | ToolResult:
        """Cita + detalles. Los servicios existentes confirman por separado: si un detalle falla se cancela la cita."""
        try:
            self._staff.ensure_can_receive_work(slot.staff_member_id)
            appointment = self._appointments.create(patient_id, slot.staff_member_id, slot.starts_at, slot.ends_at, reason)
        except (AppointmentOverlapError, AppointmentOutsideAvailabilityError):
            self._session.rollback()
            return failure("slot_taken", "Ese horario ya no está disponible. Busca horarios de nuevo y ofrece otros.")
        except AppError:
            self._session.rollback()
            return failure("booking_failed", "No se pudo agendar. Deriva a una persona del equipo con el motivo other.")
        try:
            for procedure_id in slot.procedure_ids:
                self._details.create(appointment.id, procedure_id, 1, None, None)
        except AppError:
            self._session.rollback()
            self._appointments.set_status(appointment.id, STATUS_CANCELLED)  # no queda una cita a medias bloqueando agenda
            return failure("booking_failed", "No se pudo agendar. Deriva a una persona del equipo con el motivo other.")
        return appointment.id

    # --- utilidades -----------------------------------------------------------------------------

    def _duration(self, procedure_ids: list[int]) -> tuple[int, list[str]] | ToolResult:
        if not procedure_ids:
            return self._settings.agent_default_appointment_minutes, []
        minutes, names = 0, []
        for procedure_id in dict.fromkeys(procedure_ids):
            try:
                procedure = self._procedures.get(procedure_id)
            except ProcedureNotFoundError:
                return failure("invalid_procedure", "Ese procedimiento no existe. Consulta la lista de procedimientos.")
            if not procedure.is_active:
                return failure("invalid_procedure", "Ese procedimiento no está disponible.")
            minutes += procedure.base_duration_minutes
            names.append(procedure.name)
        return minutes, names

    def _procedure_names(self, procedure_ids: tuple[int, ...]) -> list[str]:
        names = []
        for procedure_id in procedure_ids:
            try:
                names.append(self._procedures.get(procedure_id).name)
            except ProcedureNotFoundError:
                continue
        return names

    def _bookable_staff(self) -> list[int]:
        candidates = BookableStaffRepository(self._session).candidate_ids(
            self._settings.bookable_roles, self._settings.bookable_specialties
        )
        usable = []
        for staff_id in candidates:
            try:
                self._staff.ensure_can_receive_work(staff_id)
            except AppError:
                continue
            usable.append(staff_id)
        return usable

    def _local_midnight(self, day: date) -> datetime:
        return datetime.combine(day, time.min, tzinfo=self._tz).astimezone(timezone.utc)

    def _filter_part_of_day(self, slots: list[Slot], part: str) -> list[Slot]:
        low, high = PARTS_OF_DAY[part]
        return [slot for slot in slots if low <= slot.starts_at.astimezone(self._tz).hour < high]

    def _select(self, slots: list[Slot]) -> list[Slot]:
        """Un solo profesional por horario (el de menos citas ese día) y hasta 5 opciones repartidas entre los días."""
        by_start: dict[datetime, list[Slot]] = {}
        for slot in slots:
            by_start.setdefault(slot.starts_at, []).append(slot)
        load: dict[tuple[int, date], int] = {}

        def appointments_that_day(slot: Slot) -> int:
            day = slot.starts_at.astimezone(self._tz).date()
            key = (slot.staff_member_id, day)
            if key not in load:
                load[key] = self._slots.appointments_on_day(
                    slot.staff_member_id, self._local_midnight(day), self._local_midnight(day + timedelta(days=1))
                )
            return load[key]

        unique = [
            min(group, key=lambda s: (appointments_that_day(s), s.staff_member_id)) for _, group in sorted(by_start.items())
        ]
        days: dict[date, list[Slot]] = {}
        for slot in unique:
            days.setdefault(slot.starts_at.astimezone(self._tz).date(), []).append(slot)
        ordered = sorted(days)[:MAX_OPTIONS]
        if not ordered:
            return []
        base, extra = divmod(MAX_OPTIONS, len(ordered))
        chosen: list[Slot] = []
        for index, day in enumerate(ordered):
            chosen += spread(days[day], base + (1 if index < extra else 0))
        return chosen

    def _upcoming(self, patient_id: int):
        items, _ = self._appointments.list_for_patient(
            patient_id, status=None, starts_from=datetime.now(timezone.utc), starts_to=None,
            sort_by="starts_at", order="asc", page=1, page_size=100,
        )  # fmt: skip
        return [item for item in items if item.status in BLOCKING_STATUSES]
