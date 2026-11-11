"""Catálogo centralizado de permisos de negocio (`<entidad>.<acción>`).

Un permiso representa una operación de negocio, no una URL: varios endpoints comparten permiso.
Solo existen permisos para operaciones que el backend implementa hoy. Los cambios de estado
(`PATCH .../status`) se consideran una actualización de la entidad. Las rutas los exigen con
`require_permission(...)` (ver `auth_dependencies.py`); `sync_permissions` los carga en la base de datos.
"""

ADMIN_ROLE_NAME = "admin"
ADMIN_ROLE_DESCRIPTION = "Administrador con acceso completo a las funcionalidades del sistema"

PERMISSION_CATALOG: dict[str, str] = {
    # Personas, pacientes y personal
    "person.create": "Registrar personas",
    "person.read": "Consultar personas",
    "person.update": "Modificar personas y cambiar su estado",
    "patient.create": "Registrar pacientes",
    "patient.read": "Consultar pacientes y sus condiciones especiales",
    "patient.update": "Modificar pacientes, su estado y sus condiciones especiales",
    "patient_guardian.create": "Asociar personas como apoderados de un paciente",
    "patient_guardian.read": "Consultar los apoderados de un paciente y los pacientes de un apoderado",
    "patient_guardian.update": "Actualizar el parentesco de un apoderado",
    "patient_guardian.delete": "Eliminar la asociación entre un paciente y su apoderado",
    "staff_member.create": "Registrar personal",
    "staff_member.read": "Consultar personal, sus roles y sus especialidades",
    "staff_member.update": "Modificar personal y cambiar su estado",
    "staff_member.assign_role": "Asignar roles al personal",
    "staff_member.remove_role": "Quitar roles al personal",
    "staff_member.assign_specialty": "Asignar o actualizar especialidades del personal",
    "staff_member.remove_specialty": "Quitar especialidades al personal",
    # Seguridad (RBAC)
    "role.create": "Crear roles",
    "role.read": "Consultar roles y sus permisos",
    "role.update": "Modificar roles y cambiar su estado",
    "role.assign_permission": "Asociar permisos a un rol",
    "role.remove_permission": "Quitar permisos a un rol",
    "permission.create": "Crear permisos",
    "permission.read": "Consultar permisos y los roles que los tienen",
    "permission.update": "Modificar permisos y cambiar su estado",
    # Catálogos
    "special_condition.create": "Crear condiciones especiales",
    "special_condition.read": "Consultar condiciones especiales",
    "special_condition.update": "Modificar condiciones especiales y su estado",
    "specialty.create": "Crear especialidades",
    "specialty.read": "Consultar especialidades",
    "specialty.update": "Modificar especialidades y su estado",
    "procedure.create": "Crear procedimientos",
    "procedure.read": "Consultar procedimientos",
    "procedure.update": "Modificar procedimientos y su estado",
    # Clínica y horarios
    "clinic.create": "Crear clínicas",
    "clinic.read": "Consultar clínicas",
    "clinic.update": "Modificar clínicas y su estado",
    "clinic_schedule.create": "Crear horarios de la clínica",
    "clinic_schedule.read": "Consultar horarios de la clínica",
    "clinic_schedule.update": "Modificar horarios de la clínica y su estado",
    "staff_schedule.create": "Crear horarios del personal",
    "staff_schedule.read": "Consultar horarios del personal",
    "staff_schedule.update": "Modificar horarios del personal y su estado",
    "schedule_exception.create": "Crear excepciones de horario",
    "schedule_exception.read": "Consultar excepciones de horario",
    "schedule_exception.update": "Modificar excepciones de horario",
    "schedule_override.create": "Crear modificaciones de horario",
    "schedule_override.read": "Consultar modificaciones de horario",
    "schedule_override.update": "Modificar modificaciones de horario y su estado",
    # Citas
    "appointment.create": "Crear citas",
    "appointment.read": "Consultar citas",
    "appointment.update": "Reprogramar citas y cambiar su estado (confirmar, completar, cancelar)",
    "appointment_detail.create": "Agregar procedimientos a una cita",
    "appointment_detail.read": "Consultar los procedimientos de una cita",
    "appointment_detail.update": "Modificar los procedimientos de una cita",
    "appointment_detail.delete": "Quitar procedimientos de una cita",
    # Dashboard
    "dashboard.read": "Consultar el dashboard (indicadores y gráficas de pacientes y citas)",
    # Conversaciones y mensajes
    "conversation.create": "Crear conversaciones",
    "conversation.read": "Consultar conversaciones y sus asignaciones",
    "conversation.update": "Cambiar el estado de una conversación",
    "conversation.assign": "Asignar, transferir o finalizar la asignación de una conversación",
    "message.read": "Consultar mensajes",
    "message.send": "Enviar mensajes salientes",
    "message.update": "Actualizar el estado de entrega de un mensaje",
}
