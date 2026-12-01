from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from app.core.config import get_settings
from app.shared.database.base import Base

# Importar los modelos registra sus tablas en Base.metadata.
from app.modules.agent.models import agent_job_model, conversation_agent_context_model  # noqa: F401
from app.modules.appointments.models import appointment_detail_model, appointment_model  # noqa: F401
from app.modules.clinics.models import clinic_model  # noqa: F401
from app.modules.conversations.models import (  # noqa: F401
    conversation_assignment_model,
    conversation_model,
    message_media_model,
    message_model,
)
from app.modules.patient_guardians.models import patient_guardian_model  # noqa: F401
from app.modules.patients.models import (  # noqa: F401
    patient_model,
    patient_special_condition_model,
)
from app.modules.permissions.models import permission_model  # noqa: F401
from app.modules.persons.models import person_model  # noqa: F401
from app.modules.procedures.models import procedure_model  # noqa: F401
from app.modules.reminders.models import reminder_model  # noqa: F401
from app.modules.roles.models import role_model, role_permission_model  # noqa: F401
from app.modules.schedules.models import (  # noqa: F401
    clinic_schedule_model,
    schedule_exception_model,
    schedule_override_model,
    staff_schedule_model,
)
from app.modules.special_conditions.models import special_condition_model  # noqa: F401
from app.modules.specialties.models import specialty_model  # noqa: F401
from app.modules.staff_members.models import (  # noqa: F401
    staff_member_model,
    staff_role_model,
    staff_specialty_model,
)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)  # no silenciar los loggers de la app

target_metadata = Base.metadata


def _database_url() -> str:
    """`sqlalchemy.url` explícita (pruebas) o `DATABASE_URL` de la configuración."""
    return config.get_main_option("sqlalchemy.url") or get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_database_url())
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
