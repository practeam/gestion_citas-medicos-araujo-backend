# SPEC 02 — Entidad permission

## Prioridad
2

## Objetivo
Administrar el catálogo de permisos del sistema. Cada permiso representa una acción autorizable que posteriormente podrá asignarse a roles.

En esta etapa se implementa únicamente la administración del catálogo, sin implementar todavía la relación entre roles y permisos ni la autorización efectiva de las operaciones.

## Endpoints

- `POST /permissions` — Crear un permiso.
- `GET /permissions` — Listar permisos con paginación y filtros.
- `GET /permissions/{permission_id}` — Obtener un permiso por ID.
- `PATCH /permissions/{permission_id}` — Modificar la descripción de un permiso.
- `PATCH /permissions/{permission_id}/status` — Activar o desactivar un permiso.

## Validaciones

- `name` es obligatorio, único y no puede estar vacío ni contener únicamente espacios.
- `name` debe cumplir la convención de nombres de permisos, por ejemplo:
  - `permission_create`
  - `permission_update`
  - `person.create`
  - `appointment.cancel`
  - `schedule.manage`
- El formato de `name` debe cumplir una expresión regular equivalente a:

  `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$`

- Se deben eliminar los espacios externos antes de validar el nombre, cuando corresponda.
- La unicidad debe comprobarse con una política consistente y documentada.
- `name` es un identificador funcional estable, no una etiqueta que se renombra habitualmente.
- `description` es opcional y permite describir la finalidad del permiso.
- `is_active` debe ser booleano.
- El cliente no puede modificar el ID ni los campos de auditoría mediante el cuerpo de una solicitud.

## Reglas de negocio

1. Un permiso representa una acción concreta del sistema, no un rol ni un usuario.
2. Crear un permiso no habilita automáticamente ningún endpoint ni operación.
3. Desactivar un permiso debe impedir que se conceda autorización efectiva a través de él una vez implementado el sistema de seguridad.
4. No implementar todavía la entidad o relación `role_permission`.
5. No asignar permisos directamente a usuarios. El modelo previsto establece que los permisos se asignan mediante roles.
6. Los nombres de permisos deben mantenerse sincronizados con las políticas de autorización del backend cuando estas se implementen.
7. El nombre de un permiso es inmutable después de su creación. El endpoint de actualización permite modificar únicamente la descripción.
8. Desactivar un permiso no debe eliminarlo físicamente ni borrar relaciones futuras con roles.
9. Los permisos inactivos deben seguir siendo consultables, especialmente mediante la consulta individual y los filtros de listado.
10. No implementar todavía la autorización efectiva basada en permisos.

## Catálogo inicial recomendado

Los siguientes nombres sirven como propuesta para preparar el catálogo. No implican que los módulos correspondientes deban implementarse en esta etapa.

- `person.create`
- `person.read`
- `person.update`
- `person.deactivate`
- `patient.read`
- `patient.create`
- `appointment.create`
- `appointment.update`
- `appointment.cancel`
- `schedule.read`
- `schedule.manage`
- `conversation.read`
- `message.send`
- `role.manage`
- `permission.read`

El catálogo puede ampliarse conforme se definan los módulos y sus acciones. No se deben crear permisos indiscriminadamente para funcionalidades que todavía no tengan una acción concreta definida.

## Pruebas particulares

- Crear un permiso válido.
- Rechazar un nombre vacío o compuesto únicamente por espacios.
- Rechazar un nombre con formato inválido.
- Rechazar nombres duplicados según la política de unicidad establecida.
- Rechazar un intento de modificar el nombre de un permiso existente.
- Permitir la actualización parcial de la descripción.
- Rechazar un ID inexistente.
- Activar y desactivar un permiso.
- Verificar que los permisos inactivos puedan consultarse.
- Verificar que la desactivación no elimine físicamente el registro.
- Verificar que no se creen relaciones con roles mientras `role_permission` no esté implementado.

## Fuera de alcance

- Relación entre roles y permisos.
- Asignación de permisos a usuarios.
- Middleware, guards o políticas de autorización efectiva.
- Protección de endpoints según permisos.
- Implementación de los módulos de personas, pacientes, citas, horarios, conversaciones o mensajes.
- Creación automática de permisos en cada arranque de la aplicación.

## Criterio de aceptación

La especificación se considera implementada cuando el catálogo de permisos permite crear, listar, consultar, actualizar la descripción y activar o desactivar permisos; valida los nombres según la convención definida; mantiene la identidad de los permisos estable; y cuenta con pruebas para las reglas anteriores, sin adelantar la implementación de roles y permisos ni de la autorización efectiva.