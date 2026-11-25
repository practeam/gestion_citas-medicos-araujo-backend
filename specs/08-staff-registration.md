# SPEC 08 — Registro de personal (`staff`)

## Prioridad
8

## Objetivo

Implementar el registro y la administración del personal que trabaja en las clínicas del sistema.

Cada miembro del personal debe estar asociado a una persona existente mediante `person_id`. Los datos personales se administran en la entidad `person`, evitando duplicar nombres, apellidos, documentos de identidad y datos de contacto.

La entidad `staff` contiene los datos específicos de la relación de una persona con el sistema como miembro del personal.

## Dependencias

- `01-role.md`
- `04-specialty.md`
- `05-clinic.md`
- `06-person-registration.md`

Estas entidades deben estar implementadas antes de desarrollar las relaciones que dependan de ellas.

## Endpoints

- `POST /staff` — Registrar un miembro del personal a partir de una persona existente.
- `GET /staff` — Listar personal con paginación y filtros.
- `GET /staff/{staff_id}` — Obtener un miembro del personal por ID.
- `PATCH /staff/{staff_id}` — Actualizar los datos específicos del personal.
- `PATCH /staff/{staff_id}/status` — Activar o desactivar un miembro del personal.

## Campos

- `id`: identificador único generado por el sistema.
- `person_id`: referencia obligatoria a la persona asociada.
- `employee_number`: código interno del empleado, opcional si el negocio lo necesita.
- `hire_date`: fecha de incorporación, opcional.
- `is_active`: indica si el registro del personal está activo.
- `created_at`: fecha y hora de creación.
- `updated_at`: fecha y hora de la última actualización.

Los tipos de datos concretos deben seguir las convenciones del proyecto.

Las relaciones con roles, clínicas y especialidades se definirán mediante las tablas o entidades correspondientes. No deben almacenarse como campos de texto ni duplicarse dentro de `staff`.

## Validaciones

- `person_id` es obligatorio al registrar un miembro del personal.
- La persona referenciada debe existir y estar activa.
- Una persona no puede tener más de un registro de personal.
- La unicidad de la relación entre personal y persona debe garantizarse en la base de datos, además de validarse en la aplicación.
- Si se implementa `employee_number`, debe cumplir la política de unicidad y normalización definida por el proyecto.
- Si se proporciona `hire_date`, debe ser una fecha válida.
- `is_active` debe ser booleano.
- El cliente no puede modificar `id`, `created_at` ni `updated_at` mediante el cuerpo de la solicitud.
- No se deben permitir campos de relaciones futuras dentro de la solicitud, salvo que la especificación de dichas relaciones defina expresamente su administración desde este endpoint.

## Reglas de negocio

1. Un miembro del personal siempre corresponde a una persona existente.
2. Los datos personales se consultan y actualizan mediante la entidad `person`.
3. Registrar personal no debe crear automáticamente una nueva persona.
4. Una persona no puede tener dos registros de personal.
5. Una persona puede ser paciente y miembro del personal simultáneamente, si las reglas del sistema lo permiten.
6. Un miembro del personal puede tener uno o varios roles, según la relación que se defina posteriormente.
7. Crear un miembro del personal no le asigna automáticamente un rol ni permisos.
8. La asignación de roles debe utilizar la entidad `role`; no se debe guardar el nombre del rol directamente en `staff`.
9. Un rol inactivo no debe poder asignarse en nuevas asignaciones una vez implementada la relación entre personal y roles.
10. Las relaciones con clínicas y especialidades deben implementarse de acuerdo con las especificaciones correspondientes, sin asumir que cada miembro del personal tiene una única clínica o especialidad.
11. Desactivar un miembro del personal no debe eliminar físicamente su registro ni borrar sus relaciones históricas.
12. Desactivar un miembro del personal no implica desactivar la persona asociada.
13. El personal inactivo debe poder consultarse para conservar la trazabilidad de los registros históricos.
14. No se deben crear automáticamente miembros del personal de ejemplo en cada arranque de la aplicación.
15. La existencia de un registro de personal no implica que la persona tenga una cuenta de acceso al sistema. La autenticación y las cuentas de usuario se definirán por separado si son necesarias.

## Comportamiento del listado

El listado debe admitir paginación y, como mínimo, permitir:

- Buscar por nombre y apellidos de la persona asociada.
- Buscar por documento de identidad, conforme a las políticas de acceso aplicables.
- Buscar por número de empleado, si se implementa.
- Filtrar por estado activo o inactivo.
- Ordenar por los campos admitidos por la API, siguiendo las convenciones del proyecto.

La respuesta puede incluir los datos personales básicos necesarios para identificar al miembro del personal, reutilizando la información de `person` sin duplicarla en el almacenamiento.

## Pruebas particulares

- Registrar personal a partir de una persona existente y activa.
- Rechazar la creación cuando `person_id` no existe.
- Rechazar la creación cuando la persona está inactiva.
- Rechazar un segundo registro de personal para la misma persona.
- Verificar la integridad de la relación entre personal y persona.
- Verificar la unicidad de `employee_number`, si se implementa.
- Consultar un miembro del personal existente.
- Rechazar la consulta de un ID inexistente.
- Actualizar los datos específicos del personal.
- Activar y desactivar un miembro del personal.
- Verificar que desactivar personal no desactive a la persona asociada.
- Verificar que la desactivación no elimine físicamente el registro.
- Verificar que el listado permita buscar por datos de la persona asociada.
- Verificar que registrar personal no asigne roles ni permisos automáticamente.

## Fuera de alcance

- Crear y actualizar datos personales de `person` desde un formulario combinado, salvo que se defina en otra especificación.
- Implementar la relación entre personal y roles.
- Implementar la relación entre personal y clínicas.
- Implementar la relación entre personal y especialidades.
- Crear cuentas de usuario, credenciales o sesiones.
- Implementar autenticación y autorización efectiva.
- Gestionar horarios, disponibilidad o citas.
- Administrar nómina, contratos o pagos.

## Criterio de aceptación

La especificación se considera implementada cuando se puede registrar, consultar, listar, actualizar, activar y desactivar personal asociado a personas existentes; se evita duplicar los datos personales; se garantiza que una persona no tenga registros de personal duplicados; y existen pruebas para los casos principales y los errores de validación.

Las relaciones con roles, clínicas y especialidades deben implementarse únicamente cuando sus especificaciones correspondientes estén definidas y se haya establecido su cardinalidad.