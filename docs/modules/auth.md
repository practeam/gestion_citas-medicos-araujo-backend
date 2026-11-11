# Módulo `auth`

## Propósito

Único lugar donde se implementan la **autenticación JWT** y la **autorización RBAC** (spec 23). Los demás módulos no generan ni decodifican JWT, no validan contraseñas, no consultan roles ni permisos y no tienen excepciones para administradores: solo importan la API pública de `auth_dependencies.py`.

No tiene tablas propias. Reutiliza la cadena existente `person → staff_member → staff_role → role → role_permission → permission` y `person.password_hash`.

## Estructura

```
modules/auth/
├── auth_router.py                 # login, me, logout
├── auth_dependencies.py           # API pública: get_current_user, require_*
├── auth_exceptions.py             # 401 / 403
├── auth_permission_catalog.py     # catálogo de permisos y rol admin
├── schemas/                       # auth_request.py, auth_response.py
├── repositories/auth_repository.py
└── services/
    ├── auth_service.py            # login, autenticación del token, permisos efectivos
    ├── token_service.py           # emisión y validación del JWT
    ├── password_service.py        # Argon2id
    └── bootstrap_service.py       # rol admin, sincronización de permisos, administrador inicial
scripts/seed_security.py           # ejecuta el bootstrap
scripts/export_permission_matrix.py  # genera la matriz endpoint → permiso
```

## Endpoints (prefijo `/api/v1/auth`)

| Método | Ruta | Acceso | Éxito | Errores |
|---|---|---|---|---|
| POST | `/auth/login` | Público | 200 | 401, 422 |
| GET | `/auth/me` | JWT | 200 | 401 |
| POST | `/auth/logout` | JWT | 200 | 401 |

- **Login:** cuerpo `{"email", "password"}`. Respuesta (`data.result`): `access_token`, `token_type` (`bearer`), `expires_in` (segundos) y `user` (`person_id`, `staff_member_id`, nombre, apellidos, `email`, `roles`, `permissions`). Nunca se devuelve el hash.
- **Me:** el mismo objeto `user`, recalculado en la solicitud.
- **Logout:** el JWT es *stateless*: el cliente descarta el token. El endpoint solo registra el evento; **no invalida** el token emitido (ver limitaciones).

Todas las respuestas usan el envoltorio común (Skill 02). Los errores 401 incluyen `WWW-Authenticate: Bearer`.

## Reglas de autenticación

Solo inicia sesión quien tenga contraseña, `person.is_active`, un `staff_member` con `is_active` y `employment_status = 'active'`. Correo inexistente, contraseña incorrecta, persona sin perfil laboral y cuentas inactivas devuelven **el mismo 401** `Credenciales inválidas`; el motivo real solo se registra (`auth.login_failed`, campo `reason`). Si el correo no existe se verifica igualmente un hash de relleno para igualar el tiempo de respuesta. El correo se compara sin distinguir mayúsculas.

## JWT

- Claims: `sub` (id de la persona), `sid` (id del trabajador), `iat`, `exp`. Sin roles, permisos ni datos sensibles.
- Firma HMAC; el algoritmo es **fijo por configuración** (`HS256`/`HS384`/`HS512`), nunca el del cliente (se rechaza `alg=none`). Se exigen `sub`, `iat` y `exp`.
- Librería: PyJWT. Contraseñas: **Argon2id** (`argon2-cffi`).

## Autorización RBAC

En **cada** solicitud protegida se valida el JWT y se consulta la base de datos: persona activa → trabajador activo → roles activos → permisos activos de esos roles (sin duplicados). Los permisos efectivos son la unión de los de todos los roles activos. Un rol inactivo o un permiso inactivo no concede nada, y cualquier cambio (quitar un rol, quitar un permiso, desactivar la cuenta) se aplica en la solicitud siguiente sin esperar a que expire el token. No hay caché.

| Situación | Respuesta |
|---|---|
| Sin JWT, inválido, expirado, firma ajena | 401 |
| Persona o trabajador inactivo / inexistente | 401 |
| Sin el permiso requerido | 403 (el mensaje no revela el permiso; se registra `auth.access_denied`) |

**No existen bypass**: ni por correo ni por tener el rol `admin`. El administrador accede a todo porque el rol `admin` tiene asociados todos los permisos activos.

## API pública para los demás módulos

```python
from app.modules.auth.auth_dependencies import get_current_user, require_permission

@router.post("", dependencies=[require_permission("patient.create")])
def create_patient(...): ...

@router.get("/mine")
def mine(user: AuthenticatedUser = Depends(get_current_user)): ...
```

- `require_permission(p)`, `require_all_permissions(*p)`, `require_any_permission(*p)`: ya devuelven la dependencia (un `Security` de FastAPI); **no** se envuelven en `Depends`. Los permisos viajan como *scopes* de OpenAPI, de modo que cada operación documenta el permiso que exige y la matriz de abajo se puede generar y verificar automáticamente.
- `get_current_user` devuelve `AuthenticatedUser` (`person_id`, `staff_member_id`, nombre, `email`, `roles`, `permissions`).

## Catálogo de permisos

`auth_permission_catalog.py` es la fuente de verdad. Convención `<entidad>.<acción>`; un permiso representa una operación de negocio y lo comparten varias rutas. Acciones: `create`, `read`, `update` (incluye cambios de estado) y las específicas (`assign_role`, `remove_role`, `assign_permission`, `remove_permission`, `assign_specialty`, `remove_specialty`, `assign` y `send`). Solo existen permisos para operaciones implementadas: `delete` solo existe en `appointment_detail`, porque es la única entidad con `DELETE` sobre el recurso (el resto se desactiva con `PATCH .../status`). Añadir un permiso: agregarlo al catálogo, usarlo en el router y ejecutar `python scripts/seed_security.py`; el test de protección falla si hay permisos sin usar o rutas sin permiso.

## Datos iniciales (bootstrap)

`python scripts/seed_security.py` (tras `alembic upgrade head`). **No** se ejecuta al arrancar la aplicación (decisión de las specs 01-02: carga controlada). Es idempotente y:

1. Crea o reutiliza el rol `admin` (activo). Si ya existe inactivo no lo reactiva (solo avisa).
2. Sincroniza el catálogo: crea los permisos faltantes y actualiza descripciones; no elimina ni reactiva permisos.
3. Asocia al rol `admin` todos los permisos activos que falten (no toca otros roles).
4. Crea o reutiliza `person` (correo `ADMIN_EMAIL`), `staff_member` y la asignación `staff_role` del rol `admin`.

La contraseña inicial (`ADMIN_PASSWORD`) solo se escribe si la persona **no tiene** contraseña: nunca se sobrescribe una existente. Credenciales iniciales por defecto: `admin@amin.com` / `admin123` (solo instalación y desarrollo; **cambiarlas**).

## Variables de entorno

| Variable | Descripción |
|---|---|
| `JWT_SECRET_KEY` | **Obligatoria**, mínimo 32 caracteres. Generar con `python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| `JWT_ALGORITHM` | `HS256` (por defecto), `HS384` o `HS512`. |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Vigencia del token (60 por defecto). |
| `CORS_ALLOWED_ORIGINS` | Orígenes del frontend separados por comas (`*` por defecto; fijar el real en producción). |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Credenciales iniciales que usa el bootstrap. |

## Integración con React

```js
// login: guarda el token y los permisos
const res = await fetch(`${API}/api/v1/auth/login`, {
  method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ email, password }),
});
const { data } = await res.json();          // data.result = { access_token, user: { permissions, ... } }
const { access_token, user } = data.result;

// solicitudes protegidas
await fetch(`${API}/api/v1/patients`, { headers: { Authorization: `Bearer ${access_token}` } });

// al recargar la página, recuperar permisos vigentes
const me = await (await fetch(`${API}/api/v1/auth/me`, { headers: { Authorization: `Bearer ${token}` } })).json();

// menús y botones: solo visibilidad; la autorización real la hace el backend
const can = (p) => user.permissions.includes(p);
{can("patient.create") && <button>Nuevo paciente</button>}
```

Ante un `401` el cliente debe limpiar el token y volver al login; ante un `403` mostrar "sin permiso". Si el frontend se sirve desde otro origen hay que incluirlo en `CORS_ALLOWED_ORIGINS`. Se recomienda `sessionStorage` en memoria o cookie `HttpOnly` según la política del frontend; el backend solo espera la cabecera `Authorization`.

## Matriz de cobertura endpoint → permiso

Generada con `python scripts/export_permission_matrix.py` desde OpenAPI. `tests/integration/test_endpoint_protection.py` verifica que **todas** las operaciones privadas declaran un permiso del catálogo, que el único endpoint público es el login, que cada una devuelve 401 sin token y 403 sin su permiso, y que ningún permiso del catálogo queda sin uso.

| Método | Ruta | Acceso | Operación |
|---|---|---|---|
| GET | `/appointments` | `appointment.read` | Listar citas (filtros por paciente, personal, estado y rango de inicio) |
| POST | `/appointments` | `appointment.create` | Crear una cita |
| GET | `/appointments/{appointment_id}` | `appointment.read` | Obtener una cita por ID |
| PATCH | `/appointments/{appointment_id}` | `appointment.update` | Reprogramar o editar una cita (horario, personal o motivo) |
| GET | `/appointments/{appointment_id}/details` | `appointment_detail.read` | Listar los detalles (procedimientos) de una cita |
| POST | `/appointments/{appointment_id}/details` | `appointment_detail.create` | Agregar un procedimiento a una cita |
| DELETE | `/appointments/{appointment_id}/details/{detail_id}` | `appointment_detail.delete` | Quitar un detalle (no permitido en citas completadas o canceladas) |
| PATCH | `/appointments/{appointment_id}/details/{detail_id}` | `appointment_detail.update` | Modificar la cantidad o las notas de un detalle |
| PATCH | `/appointments/{appointment_id}/status` | `appointment.update` | Cambiar el estado de una cita según la matriz de transiciones |
| POST | `/auth/login` | **Público** | Iniciar sesión (público) |
| POST | `/auth/logout` | JWT (sin permiso de negocio) | Cerrar sesión |
| GET | `/auth/me` | JWT (sin permiso de negocio) | Obtener el usuario autenticado con sus roles y permisos efectivos |
| GET | `/clinics` | `clinic.read` | Listar clínicas con paginación, filtros y orden |
| POST | `/clinics` | `clinic.create` | Crear una clínica |
| GET | `/clinics/{clinic_id}` | `clinic.read` | Obtener una clínica por ID |
| PATCH | `/clinics/{clinic_id}` | `clinic.update` | Modificar los datos editables de una clínica |
| GET | `/clinics/{clinic_id}/schedules` | `clinic_schedule.read` | Listar los horarios semanales de la clínica |
| POST | `/clinics/{clinic_id}/schedules` | `clinic_schedule.create` | Crear un horario semanal de la clínica |
| GET | `/clinics/{clinic_id}/schedules/{schedule_id}` | `clinic_schedule.read` | Obtener un horario de la clínica |
| PATCH | `/clinics/{clinic_id}/schedules/{schedule_id}` | `clinic_schedule.update` | Modificar un horario de la clínica |
| PATCH | `/clinics/{clinic_id}/schedules/{schedule_id}/status` | `clinic_schedule.update` | Activar o desactivar un horario de la clínica |
| PATCH | `/clinics/{clinic_id}/status` | `clinic.update` | Activar o desactivar una clínica |
| PATCH | `/conversation-assignments/{assignment_id}/end` | `conversation.assign` | Terminar una asignación |
| GET | `/conversations` | `conversation.read` | Listar conversaciones (filtros por persona, canal, estado y rango) |
| POST | `/conversations` | `conversation.create` | Crear una conversación (uso interno) |
| GET | `/conversations/inbox` | `conversation.read` | Bandeja de atención: conversaciones por actividad reciente (cursor) |
| GET | `/conversations/{conversation_id}` | `conversation.read` | Obtener una conversación por ID |
| GET | `/conversations/{conversation_id}/assignments` | `conversation.read` | Historial de asignaciones de una conversación |
| POST | `/conversations/{conversation_id}/assignments` | `conversation.assign` | Asignar o transferir una conversación |
| GET | `/conversations/{conversation_id}/history` | `message.read` | Historial de mensajes paginado por cursor (últimas 24 horas y hacia atrás) |
| GET | `/conversations/{conversation_id}/messages` | `message.read` | Listar los mensajes de una conversación |
| POST | `/conversations/{conversation_id}/messages` | `message.send` | Enviar un mensaje de texto por WhatsApp |
| POST | `/conversations/{conversation_id}/messages/media` | `message.send` | Enviar una imagen, audio o documento por WhatsApp |
| POST | `/conversations/{conversation_id}/messages/template` | `message.send` | Enviar una plantilla aprobada de WhatsApp |
| GET | `/conversations/{conversation_id}/messages/{message_id}` | `message.read` | Obtener un mensaje de la conversación |
| GET | `/conversations/{conversation_id}/messages/{message_id}/media` | `message.read` | Descargar el archivo adjunto de un mensaje |
| PATCH | `/conversations/{conversation_id}/status` | `conversation.update` | Cerrar o reabrir una conversación |
| GET | `/dashboard` | `dashboard.read` | Dashboard: indicadores y gráficas de pacientes y citas del periodo |
| PATCH | `/messages/{message_id}/delivery-status` | `message.update` | Actualizar el estado de entrega desde el resultado del proveedor |
| GET | `/patients` | `patient.read` | Listar pacientes con paginación, filtros y orden |
| POST | `/patients` | `patient.create` | Registrar un paciente a partir de una persona existente |
| GET | `/patients/{patient_id}` | `patient.read` | Obtener un paciente por ID |
| PATCH | `/patients/{patient_id}` | `patient.update` | Actualizar los datos específicos del paciente |
| GET | `/patients/{patient_id}/appointments` | `appointment.read` | Listar las citas de un paciente |
| GET | `/patients/{patient_id}/guardians` | `patient_guardian.read` | Listar los apoderados de un paciente |
| POST | `/patients/{patient_id}/guardians` | `patient_guardian.create` | Asociar una persona existente como apoderado de un paciente |
| DELETE | `/patients/{patient_id}/guardians/{guardian_id}` | `patient_guardian.delete` | Eliminar la asociación entre un paciente y su apoderado |
| GET | `/patients/{patient_id}/guardians/{guardian_id}` | `patient_guardian.read` | Obtener un apoderado de un paciente |
| PATCH | `/patients/{patient_id}/guardians/{guardian_id}` | `patient_guardian.update` | Actualizar el parentesco de un apoderado |
| GET | `/patients/{patient_id}/special-conditions` | `patient.read` | Listar las condiciones especiales de un paciente |
| DELETE | `/patients/{patient_id}/special-conditions/{special_condition_id}` | `patient.update` | Quitar una condición especial de un paciente |
| PATCH | `/patients/{patient_id}/special-conditions/{special_condition_id}` | `patient.update` | Modificar únicamente las notas de la relación |
| PUT | `/patients/{patient_id}/special-conditions/{special_condition_id}` | `patient.update` | Asignar una condición especial (o reemplazar sus notas) de forma idempotente |
| PATCH | `/patients/{patient_id}/status` | `patient.update` | Activar o desactivar un paciente |
| GET | `/permissions` | `permission.read` | Listar permisos con paginación y filtros |
| POST | `/permissions` | `permission.create` | Crear un permiso |
| GET | `/permissions/{permission_id}` | `permission.read` | Obtener un permiso por ID |
| PATCH | `/permissions/{permission_id}` | `permission.update` | Modificar la descripción de un permiso |
| GET | `/permissions/{permission_id}/roles` | `permission.read` | Consultar los roles que tienen un permiso |
| PATCH | `/permissions/{permission_id}/status` | `permission.update` | Activar o desactivar un permiso |
| GET | `/persons` | `person.read` | Listar personas con paginación, filtros y orden |
| POST | `/persons` | `person.create` | Registrar una persona |
| GET | `/persons/{person_id}` | `person.read` | Obtener una persona por ID |
| PATCH | `/persons/{person_id}` | `person.update` | Actualizar los datos personales editables |
| GET | `/persons/{person_id}/conversations` | `conversation.read` | Listar las conversaciones de una persona |
| GET | `/persons/{person_id}/patients` | `patient_guardian.read` | Listar los pacientes de los que una persona es apoderada |
| PATCH | `/persons/{person_id}/status` | `person.update` | Activar o desactivar una persona |
| GET | `/procedures` | `procedure.read` | Listar procedimientos con paginación, filtros y orden |
| POST | `/procedures` | `procedure.create` | Crear un procedimiento |
| GET | `/procedures/{procedure_id}` | `procedure.read` | Obtener un procedimiento por ID |
| PATCH | `/procedures/{procedure_id}` | `procedure.update` | Modificar los datos de un procedimiento |
| PATCH | `/procedures/{procedure_id}/status` | `procedure.update` | Activar o desactivar un procedimiento |
| GET | `/roles` | `role.read` | Listar roles con paginación y filtros |
| POST | `/roles` | `role.create` | Crear un rol |
| GET | `/roles/{role_id}` | `role.read` | Obtener un rol por ID |
| PATCH | `/roles/{role_id}` | `role.update` | Modificar nombre y descripción de un rol |
| GET | `/roles/{role_id}/permissions` | `role.read` | Listar los permisos asignados a un rol |
| POST | `/roles/{role_id}/permissions` | `role.assign_permission` | Asignar un permiso a un rol |
| DELETE | `/roles/{role_id}/permissions/{permission_id}` | `role.remove_permission` | Retirar un permiso de un rol |
| PATCH | `/roles/{role_id}/status` | `role.update` | Activar o desactivar un rol |
| GET | `/schedule-exceptions` | `schedule_exception.read` | Listar excepciones (filtros por objetivo, tipo y rango temporal) |
| POST | `/schedule-exceptions` | `schedule_exception.create` | Registrar un cierre o bloqueo (clínica o personal) |
| GET | `/schedule-exceptions/{exception_id}` | `schedule_exception.read` | Obtener una excepción por ID |
| PATCH | `/schedule-exceptions/{exception_id}` | `schedule_exception.update` | Modificar una excepción |
| GET | `/schedule-overrides` | `schedule_override.read` | Listar modificaciones (filtros por objetivo, estado y rango temporal) |
| POST | `/schedule-overrides` | `schedule_override.create` | Registrar una modificación puntual de horario |
| GET | `/schedule-overrides/{override_id}` | `schedule_override.read` | Obtener una modificación por ID |
| PATCH | `/schedule-overrides/{override_id}` | `schedule_override.update` | Modificar el intervalo o el motivo |
| PATCH | `/schedule-overrides/{override_id}/status` | `schedule_override.update` | Activar o desactivar una modificación |
| GET | `/special-conditions` | `special_condition.read` | Listar condiciones especiales con paginación, filtros y orden |
| POST | `/special-conditions` | `special_condition.create` | Crear una condición especial |
| GET | `/special-conditions/{special_condition_id}` | `special_condition.read` | Obtener una condición especial por ID |
| PATCH | `/special-conditions/{special_condition_id}` | `special_condition.update` | Modificar nombre y descripción de una condición especial |
| PATCH | `/special-conditions/{special_condition_id}/status` | `special_condition.update` | Activar o desactivar una condición especial |
| GET | `/specialties` | `specialty.read` | Listar especialidades con paginación, filtros y orden |
| POST | `/specialties` | `specialty.create` | Crear una especialidad |
| GET | `/specialties/{specialty_id}` | `specialty.read` | Obtener una especialidad por ID |
| PATCH | `/specialties/{specialty_id}` | `specialty.update` | Modificar nombre y descripción de una especialidad |
| PATCH | `/specialties/{specialty_id}/status` | `specialty.update` | Activar o desactivar una especialidad |
| GET | `/staff` | `staff_member.read` | Listar personal con paginación, filtros y orden |
| POST | `/staff` | `staff_member.create` | Registrar un miembro del personal a partir de una persona existente (correo y contraseña obligatorios) |
| GET | `/staff-members/{staff_member_id}/appointments` | `appointment.read` | Listar las citas de un miembro del personal |
| GET | `/staff-members/{staff_member_id}/conversations` | `conversation.read` | Conversaciones actualmente asignadas a un miembro del personal |
| GET | `/staff-members/{staff_member_id}/roles` | `staff_member.read` | Listar los roles asignados a un miembro del personal |
| POST | `/staff-members/{staff_member_id}/roles` | `staff_member.assign_role` | Asignar un rol a un miembro del personal |
| DELETE | `/staff-members/{staff_member_id}/roles/{role_id}` | `staff_member.remove_role` | Retirar un rol de un miembro del personal |
| GET | `/staff-members/{staff_member_id}/schedules` | `staff_schedule.read` | Listar los horarios semanales del personal |
| POST | `/staff-members/{staff_member_id}/schedules` | `staff_schedule.create` | Crear un horario semanal del personal |
| GET | `/staff-members/{staff_member_id}/schedules/{schedule_id}` | `staff_schedule.read` | Obtener un horario del personal |
| PATCH | `/staff-members/{staff_member_id}/schedules/{schedule_id}` | `staff_schedule.update` | Modificar un horario del personal |
| PATCH | `/staff-members/{staff_member_id}/schedules/{schedule_id}/status` | `staff_schedule.update` | Activar o desactivar un horario del personal |
| GET | `/staff-members/{staff_member_id}/specialties` | `staff_member.read` | Listar las especialidades de un miembro del personal |
| DELETE | `/staff-members/{staff_member_id}/specialties/{specialty_id}` | `staff_member.remove_specialty` | Quitar una especialidad de un miembro del personal |
| PUT | `/staff-members/{staff_member_id}/specialties/{specialty_id}` | `staff_member.assign_specialty` | Asignar una especialidad de forma idempotente |
| GET | `/staff/{staff_id}` | `staff_member.read` | Obtener un miembro del personal por ID |
| PATCH | `/staff/{staff_id}` | `staff_member.update` | Actualizar los datos del personal (la contraseña es opcional) |
| PATCH | `/staff/{staff_id}/status` | `staff_member.update` | Activar o desactivar un miembro del personal |
| GET | `/webhooks/whatsapp` | **Público** | Verificación del webhook por Meta (hub.challenge) |
| POST | `/webhooks/whatsapp` | **Público** | Recepción de eventos de WhatsApp (mensajes y estados) |

Total de operaciones: 119

## Limitaciones y decisiones pendientes

- **Logout sin revocación:** el token sigue siendo criptográficamente válido hasta `exp`. Se mitiga porque la identidad y los permisos se recalculan en cada solicitud (desactivar la cuenta o el rol corta el acceso al instante) y por la vida corta del token. Una revocación inmediata exigiría una lista de tokens revocados (`jti`) o una tabla de sesiones; no se añadió por no ser necesaria (spec 23, sección 7).
- **Sin endpoint para cambiar o establecer contraseñas** (no está en la spec): las contraseñas del personal nuevo solo pueden fijarse con acceso a la base de datos o con el bootstrap. Pendiente de una spec propia (cambio de contraseña, recuperación).
- **Sin límite de intentos de login** (rate limiting / bloqueo): recomendable antes de producción.
- **Sin refresh tokens**: al expirar se vuelve a iniciar sesión.
- **Control por recurso:** RBAC por operación; no hay reglas de propiedad (p. ej. "solo mis citas").
- `PATCH /messages/{id}/delivery-status` está protegido con `message.update` (JWT + permiso). Si un proveedor externo debe llamarlo, necesitará un webhook propio con su validación de firma; hoy no existe ningún webhook público.
- Una persona con `employment_status` distinto de `active` (p. ej. `on_leave`) no puede iniciar sesión: es la política de acceso aplicada ("condiciones de acceso del sistema").
- Si varias personas compartieran correo, el login usa la de menor `id` con contraseña y perfil laboral (`person.email` no es único en el modelo).

## Pruebas

`tests/unit/test_auth_primitives.py` (Argon2id, claims, firma, expiración, `alg=none`), `tests/integration/test_auth_api.py` (login, `me`, `logout`, JWT inválido, autorización, roles/permisos inactivos, cambios dinámicos), `test_auth_bootstrap.py` (administrador, idempotencia, sin bypass, permisos nuevos) y `test_endpoint_protection.py` (cobertura integral).

Las pruebas funcionales de los demás módulos usan la fixture `client`, que sustituye solo `get_current_user` por un usuario con todos los permisos del catálogo (la comprobación del permiso de cada ruta sigue siendo real). Para probar la seguridad real se usa `anon_client`.

