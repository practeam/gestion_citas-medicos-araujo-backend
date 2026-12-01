from fastapi import APIRouter

from app.modules.agent.agent_router import router as agent_router
from app.modules.auth.auth_router import router as auth_router
from app.modules.appointments.appointment_detail_router import router as appointment_detail_router
from app.modules.appointments.appointment_router import router as appointment_router
from app.modules.clinics.clinic_router import router as clinics_router
from app.modules.schedules.clinic_schedule_router import router as clinic_schedule_router
from app.modules.schedules.schedule_exception_router import router as schedule_exception_router
from app.modules.schedules.schedule_override_router import router as schedule_override_router
from app.modules.schedules.staff_schedule_router import router as staff_schedule_router
from app.modules.patient_guardians.patient_guardian_router import router as patient_guardian_router
from app.modules.patients.patient_router import router as patients_router
from app.modules.patients.patient_special_condition_router import (
    router as patient_special_condition_router,
)
from app.modules.conversations.assignment_router import router as assignment_router
from app.modules.conversations.conversation_router import router as conversation_router
from app.modules.conversations.message_router import router as message_router
from app.modules.dashboard.dashboard_router import router as dashboard_router
from app.modules.permissions.permission_router import router as permissions_router
from app.modules.persons.person_router import router as persons_router
from app.modules.procedures.procedure_router import router as procedures_router
from app.modules.roles.role_permission_router import router as role_permission_router
from app.modules.roles.role_router import router as roles_router
from app.modules.staff_members.staff_member_router import router as staff_router
from app.modules.staff_members.staff_role_router import router as staff_role_router
from app.modules.staff_members.staff_specialty_router import router as staff_specialty_router
from app.modules.special_conditions.special_condition_router import (
    router as special_conditions_router,
)
from app.modules.specialties.specialty_router import router as specialties_router
from app.modules.whatsapp.whatsapp_router import router as whatsapp_router

api_router = APIRouter()

# Único grupo público: el login. El resto exige JWT y el permiso de cada operación.
api_router.include_router(auth_router, prefix="/auth", tags=["Auth"])
api_router.include_router(dashboard_router, prefix="/dashboard", tags=["Dashboard"])
api_router.include_router(permissions_router, prefix="/permissions", tags=["Permissions"])
api_router.include_router(roles_router, prefix="/roles", tags=["Roles"])
api_router.include_router(
    special_conditions_router, prefix="/special-conditions", tags=["Special conditions"]
)
api_router.include_router(specialties_router, prefix="/specialties", tags=["Specialties"])
api_router.include_router(clinics_router, prefix="/clinics", tags=["Clinics"])
api_router.include_router(persons_router, prefix="/persons", tags=["Persons"])
api_router.include_router(patients_router, prefix="/patients", tags=["Patients"])
api_router.include_router(procedures_router, prefix="/procedures", tags=["Procedures"])
api_router.include_router(staff_router, prefix="/staff", tags=["Staff"])
api_router.include_router(staff_role_router, tags=["Staff roles"])
api_router.include_router(role_permission_router, tags=["Role permissions"])
api_router.include_router(patient_special_condition_router, tags=["Patient special conditions"])
api_router.include_router(patient_guardian_router, tags=["Patient guardians"])
api_router.include_router(staff_specialty_router, tags=["Staff specialties"])
api_router.include_router(clinic_schedule_router, tags=["Clinic schedules"])
api_router.include_router(staff_schedule_router, tags=["Staff schedules"])
api_router.include_router(schedule_exception_router, tags=["Schedule exceptions"])
api_router.include_router(schedule_override_router, tags=["Schedule overrides"])
api_router.include_router(appointment_router, tags=["Appointments"])
api_router.include_router(appointment_detail_router, tags=["Appointment details"])
api_router.include_router(conversation_router, tags=["Conversations"])
api_router.include_router(message_router, tags=["Messages"])
api_router.include_router(assignment_router, tags=["Conversation assignments"])
# Webhook público de Meta (firma propia, no JWT) y envío/descarga de multimedia del personal.
api_router.include_router(whatsapp_router, tags=["WhatsApp"])
# Agente conversacional (spec 29): responsable de la conversación (IA o personal).
api_router.include_router(agent_router, tags=["Agent"])
