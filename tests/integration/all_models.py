"""Importa todos los modelos para registrar sus tablas en `Base.metadata`."""

import importlib

MODEL_MODULES = [
    "agent.models.agent_job_model",
    "agent.models.conversation_agent_context_model",
    "appointments.models.appointment_detail_model",
    "appointments.models.appointment_model",
    "clinics.models.clinic_model",
    "conversations.models.conversation_assignment_model",
    "conversations.models.conversation_model",
    "conversations.models.message_media_model",
    "conversations.models.message_model",
    "patient_guardians.models.patient_guardian_model",
    "patients.models.patient_model",
    "patients.models.patient_special_condition_model",
    "permissions.models.permission_model",
    "persons.models.person_model",
    "procedures.models.procedure_model",
    "reminders.models.reminder_model",
    "roles.models.role_model",
    "roles.models.role_permission_model",
    "schedules.models.clinic_schedule_model",
    "schedules.models.schedule_exception_model",
    "schedules.models.schedule_override_model",
    "schedules.models.staff_schedule_model",
    "special_conditions.models.special_condition_model",
    "specialties.models.specialty_model",
    "staff_members.models.staff_member_model",
    "staff_members.models.staff_role_model",
    "staff_members.models.staff_specialty_model",
]


def import_all_models() -> None:
    for module in MODEL_MODULES:
        importlib.import_module(f"app.modules.{module}")
