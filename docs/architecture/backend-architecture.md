# Arquitectura del backend

## Propósito

Backend del sistema de gestión odontológica. Expone una API HTTP sobre PostgreSQL.

## Estilo arquitectónico

Monolito modular con separación de responsabilidades inspirada en Clean Architecture. Los módulos comparten la aplicación FastAPI y la base de datos, pero mantienen límites funcionales propios. Ver [architecture-decisions.md](architecture-decisions.md).

## Tecnologías

| Tecnología | Función |
|---|---|
| FastAPI | API HTTP |
| PostgreSQL | Base de datos |
| SQLAlchemy 2.x | ORM |
| Alembic | Migraciones |
| pydantic / pydantic-settings | Contratos HTTP y configuración por variables de entorno |
| PyJWT / argon2-cffi | Tokens JWT y hash de contraseñas (módulo `auth`) |
| pytest | Pruebas |

## Estructura de carpetas

Estado real del repositorio. La raíz del repositorio es la raíz del backend (no existe un directorio `backend/` intermedio).

Los elementos marcados **[cascarón]** existen pero están vacíos: reservan la ubicación y aún no tienen implementación. El resto está implementado. El archivo `.env` (local, no versionado) lo crea cada desarrollador a partir de `.env.example`.

```
sistema_gestion_citas/
├── CLAUDE.md
├── .agents/skills/backend/          # skills del proyecto
├── .agents/skills/cloudflare/       # skill oficial de Cloudflare (referencias de R2), solo este proyecto
├── specs/                           # especificaciones
├── pyproject.toml
├── alembic.ini
├── .env.example
├── .gitignore
├── README.md
├── Dockerfile                       # [cascarón]
├── docker-compose.yml               # [cascarón]
├── docs/
│   ├── architecture/
│   │   ├── backend-architecture.md
│   │   ├── module-responsibilities.md
│   │   └── architecture-decisions.md
│   ├── modules/
│   │   ├── roles.md
│   │   ├── permissions.md
│   │   ├── special_conditions.md
│   │   ├── specialties.md
│   │   ├── clinics.md
│   │   ├── persons.md
│   │   ├── patients.md
│   │   ├── staff_members.md
│   │   ├── schedules.md
│   │   ├── auth.md
│   │   ├── availability.md
│   │   ├── dashboard.md
│   │   ├── patient_guardians.md
│   │   ├── agent.md
│   │   ├── reminders.md
│   │   ├── appointments.md
│   │   ├── conversations.md
│   │   └── whatsapp.md
│   ├── integrations/
│   │   ├── whatsapp-cloud-api.md    # spec 25
│   │   └── cloudflare-r2.md         # spec 25
│   └── development/
│       └── conventions.md
├── alembic/
│   ├── env.py                       # importa todos los modelos
│   └── versions/
│       ├── 0001_initial_schema.py   # las 22 entidades (spec 00)
│       ├── 0002_extend_entities_for_specs_03_08.py   # ADR-005
│       ├── 0003_conversation_assignment_active_unique.py   # spec 21
│       ├── 0004_dashboard_indexes.py   # spec 24
│       ├── 0005_whatsapp_messaging.py  # spec 25/26 (incremental e idempotente)
│       ├── 0006_patient_guardian.py    # spec 27
│       ├── 0007_person_phone_whatsapp.py   # person.phone_whatsapp
│       └── 0008_appointment_reminder.py    # spec 28
├── scripts/
│   ├── seed_security.py             # bootstrap de seguridad (rol admin, permisos, administrador)
│   ├── export_permission_matrix.py  # matriz endpoint → permiso desde OpenAPI
│   ├── run_reminders.py             # programador (cada hora) y worker de recordatorios (specs 28 y 32)
│   └── main.py                      # utilidad: imprime el árbol del proyecto
├── src/
│   └── app/
│       ├── main.py                  # app, logging, manejadores, middleware, api_router
│       ├── api/
│       │   ├── routes.py            # reúne los routers de los módulos
│       │   └── middleware/
│       │       └── request_logging_middleware.py   # X-Request-ID, resultado y duración
│       ├── core/
│       │   ├── config.py            # configuración (Settings)
│       │   ├── exceptions.py        # AppError (con cabeceras opcionales), NotFoundError, ConflictError, UnprocessableEntityError
│       │   ├── exception_handlers.py   # errores → envoltorio común
│       │   ├── logging/
│       │   │   ├── logging_config.py   # formato JSON, redacción de campos sensibles
│       │   │   ├── log_context.py      # request_id (contextvars)
│       │   │   └── log_service.py      # [cascarón] opcional según la Skill 03
│       │   ├── middleware/          # [cascarón]
│       │   └── security/            # [cascarón]
│       ├── shared/
│       │   ├── database/
│       │   │   ├── base.py          # Base, convención de nombres, TimestampMixin
│       │   │   ├── session.py       # engine, SessionLocal, get_db
│       │   │   └── types.py         # UTCDateTime
│       │   ├── schemas/
│       │   │   ├── api_response.py  # ApiResponse, ApiData, error_responses
│       │   │   ├── contact.py       # PhoneNumber, EmailAddress
│       │   │   └── temporal.py      # UTCDatetime (zona horaria obligatoria, UTC)
│       │   ├── pagination/
│       │   │   ├── page.py          # PageParams, PageResult, SortOrder
│       │   │   └── cursor.py        # paginación por cursor (keyset): CursorParams, CursorPage, build_cursor_page
│       │   ├── storage/
│       │   │   └── r2_storage.py    # Cloudflare R2 (S3): subir, leer, borrar, existencia, URL firmada
│       │   ├── datetime/            # [cascarón]
│       │   └── utils/               # [cascarón]
│       ├── modules/                 # ver module-responsibilities.md
│       │   ├── roles/               # módulo completo (spec 01)
│       │   │   ├── role_router.py
│       │   │   ├── role_dependencies.py
│       │   │   ├── role_exceptions.py
│       │   │   ├── models/          # role, role_permission
│       │   │   ├── schemas/         # role_request.py, role_response.py
│       │   │   ├── repositories/
│       │   │   └── services/
│       │   ├── permissions/         # módulo completo (spec 02), misma estructura que roles
│       │   ├── special_conditions/, specialties/, clinics/, persons/   # módulos completos (specs 03-06)
│       │   ├── patients/, staff_members/                               # specs 07-12; usan PersonService
│       │   ├── schedules/, availability/, appointments/, conversations/   # specs 13-21
│       │   ├── procedures/          # módulo completo (spec 17-0); lo consulta appointments
│       │   ├── whatsapp/            # webhook de Meta, envío y multimedia (spec 25); ver docs/modules/whatsapp.md
│       │   ├── patient_guardians/   # apoderados de pacientes (spec 27, ADR-012); ver docs/modules/patient_guardians.md
│       │   ├── agent/               # agente conversacional (Strands), cola `agent_job` y responsable de la conversación (spec 29, ADR-014); ver docs/modules/agent.md
│       │   ├── reminders/           # recordatorios de citas: cola en PostgreSQL y worker, sin endpoints (spec 28, ADR-013); ver docs/modules/reminders.md
│       │   ├── dashboard/           # indicadores y gráficas de solo lectura (spec 24); ver docs/modules/dashboard.md
│       │   ├── auth/                # JWT + RBAC centralizados (spec 23, ADR-009); ver docs/modules/auth.md
│       │   └── <otros módulos>/models/   # solo modelos por ahora (spec 00)
│       └── bootstrap/
│           └── container.py         # [cascarón]
└── tests/
    ├── unit/
    ├── integration/
    └── e2e/                         # [cascarón]
```

## Composición de rutas

```
main.py → api/routes.py → modules/<modulo>/<entidad>_router.py
```

Cada módulo con endpoints declara su router; `api/routes.py` los incluye con su prefijo y etiqueta; `main.py` registra `api_router` con el prefijo de versión `Settings.api_v1_prefix` (`/api/v1`).

## Responsabilidades de las capas

| Componente | Responsabilidad |
|---|---|
| Router de módulo | Declara endpoints y delega. Sin lógica de negocio ni SQL. |
| Servicios | Coordinan casos de uso, reglas de negocio y la transacción (`commit`). Sin objetos HTTP. |
| Repositorios | Consultas y operaciones de persistencia (`flush`, sin `commit`). |
| Schemas | Datos de entrada y salida; no se exponen los modelos ORM. |
| Modelos | Entidades persistidas. |
| `core/` | Configuración, excepciones base, manejadores globales y logging. |
| `shared/` | Componentes reutilizables sin dominio propio. |

## Flujo de una solicitud

```
RequestLoggingMiddleware (request_id, duración)
  → api_router → router del módulo → require_permission (JWT + RBAC, módulo auth) → servicio → repositorio → PostgreSQL
  → ApiResponse   |   AppError / validación / error inesperado → exception_handlers → ApiResponse de error
```

El contrato de respuestas está en la Skill 02 (sección 8); el logging y los errores, en la Skill 03. Las relaciones entre excepciones y códigos HTTP están en [conventions.md](../development/conventions.md).

## Reglas de dependencia

Las reglas completas están en la Skill 01 (`.agents/skills/backend/backend-arquitectura/SKILL.md`, sección 5). Las sesiones de base de datos se obtienen de `shared/database/session.py`; no se crean conexiones por módulo. Los modelos de los módulos se referencian entre sí solo mediante claves foráneas por nombre de tabla, sin importarse mutuamente.

## Documentos relacionados

- [module-responsibilities.md](module-responsibilities.md)
- [architecture-decisions.md](architecture-decisions.md)
- [../development/conventions.md](../development/conventions.md)
- [../modules/roles.md](../modules/roles.md)
- [../modules/auth.md](../modules/auth.md)
