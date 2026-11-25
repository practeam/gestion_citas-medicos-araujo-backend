# SPEC 06 — Registro de personas (`person`)

## Prioridad
6

## Objetivo

Implementar el registro y la administración de los datos personales básicos de las personas que interactúan con el sistema.

La entidad `person` será la base común para identificar a pacientes y miembros del personal. Las entidades específicas y sus relaciones se definirán en sus respectivas especificaciones.

Esta separación evita duplicar datos personales cuando una misma persona cumple más de una función dentro del sistema.

## Endpoints

- `POST /persons` — Registrar una persona.
- `GET /persons` — Listar personas con paginación y filtros.
- `GET /persons/{person_id}` — Obtener una persona por ID.
- `PATCH /persons/{person_id}` — Actualizar los datos personales editables.
- `PATCH /persons/{person_id}/status` — Activar o desactivar una persona.

## Campos

- `id`: identificador único generado por el sistema.
- `first_name`: nombre o nombres de la persona.
- `last_name`: apellido o apellidos de la persona.
- `document_type`: tipo de documento de identidad, opcional según las reglas del proyecto.
- `document_number`: número de documento de identidad, opcional según las reglas del proyecto.
- `birth_date`: fecha de nacimiento, opcional.
- `phone`: teléfono de contacto, opcional.
- `email`: correo electrónico, opcional.
- `address`: dirección, opcional.
- `is_active`: indica si la persona está activa dentro del sistema.
- `created_at`: fecha y hora de creación.
- `updated_at`: fecha y hora de la última actualización.

Los tipos de datos concretos deben seguir las convenciones del proyecto. El documento de identidad no debe restringirse a un único formato nacional si el sistema necesita admitir personas con documentos de distintos países.

## Validaciones

- `first_name` es obligatorio y no puede estar vacío ni contener únicamente espacios.
- `last_name` es obligatorio y no puede estar vacío ni contener únicamente espacios.
- Se deben eliminar los espacios externos de los campos de texto antes de validarlos.
- Los nombres y apellidos deben tener una longitud máxima razonable definida por el proyecto.
- `document_type` y `document_number` deben validarse de forma coherente cuando se proporcionen.
- Si el sistema exige un documento de identidad, esa obligatoriedad debe definirse explícitamente según el tipo de persona o las reglas del negocio; no debe asumirse universalmente.
- Cuando se proporcionen `document_type` y `document_number`, debe aplicarse la política de unicidad documental definida por el proyecto.
- La unicidad documental debe contemplar el tipo de documento y la normalización correspondiente, evitando duplicados conforme a las reglas establecidas.
- `birth_date` debe ser una fecha válida y no puede estar en el futuro.
- `phone` es opcional y, si se proporciona, debe cumplir una validación razonable sin asumir un único formato internacional.
- `email` es opcional y, si se proporciona, debe tener un formato válido.
- `address` es opcional.
- `is_active` debe ser booleano.
- El cliente no puede modificar `id`, `created_at` ni `updated_at` mediante el cuerpo de la solicitud.
- Los campos que identifican a la persona no deben modificarse indirectamente mediante propiedades de entidades relacionadas.

## Reglas de negocio

1. `person` contiene únicamente los datos personales comunes.
2. Una persona puede ser paciente, miembro del personal o ambas cosas, según las relaciones que se implementen posteriormente.
3. Registrar una persona no crea automáticamente un paciente ni un miembro del personal.
4. Las entidades `patient` y `staff` deberán referenciar a `person` en lugar de duplicar sus datos personales.
5. La entidad `person` no debe almacenar roles, permisos, especialidades ni condiciones especiales como campos propios. Estos datos pertenecen a sus respectivas entidades o relaciones.
6. Desactivar una persona no debe eliminarla físicamente ni borrar sus relaciones históricas.
7. La desactivación de una persona deberá impedir nuevas operaciones que requieran una persona activa cuando se implementen las reglas correspondientes.
8. La desactivación de una persona no debe implicar automáticamente la eliminación o desactivación de sus registros relacionados. El comportamiento específico deberá definirse en las especificaciones de cada entidad.
9. No se debe asumir que el correo electrónico o el teléfono son identificadores únicos de una persona.
10. No se deben crear automáticamente personas de ejemplo en cada arranque de la aplicación.
11. Los registros iniciales, si se necesitan, deben cargarse mediante un mecanismo controlado de datos iniciales.
12. Las operaciones de registro y actualización deben respetar las políticas de privacidad y protección de datos aplicables.

## Comportamiento del listado

El listado debe admitir paginación y, como mínimo, permitir:

- Buscar por nombre y apellidos.
- Filtrar por estado activo o inactivo.
- Filtrar por tipo de documento, cuando corresponda.
- Buscar por número de documento, cuando corresponda.
- Ordenar por los campos admitidos por la API, siguiendo las convenciones del proyecto.

La respuesta debe utilizar la estructura de paginación común del sistema, si ya está definida.

Los datos personales deben exponerse únicamente a través de los endpoints y campos previstos por la API, conforme a las políticas de acceso que se implementen.

## Pruebas particulares

- Registrar una persona con los campos obligatorios.
- Registrar una persona sin documento, teléfono, correo electrónico ni dirección cuando las reglas lo permitan.
- Rechazar nombres o apellidos vacíos.
- Rechazar una fecha de nacimiento inválida o futura.
- Rechazar un correo electrónico con formato inválido cuando se proporciona.
- Verificar la normalización de espacios externos.
- Verificar la política de unicidad documental.
- Consultar una persona existente.
- Rechazar la consulta de un ID inexistente.
- Actualizar parcialmente los datos personales.
- Activar y desactivar una persona.
- Verificar que la desactivación no elimine físicamente el registro.
- Verificar la paginación, los filtros y la búsqueda.
- Verificar que registrar una persona no cree automáticamente un paciente ni un miembro del personal.

## Fuera de alcance

- Registro específico de pacientes.
- Registro específico de personal.
- Asignación de roles y permisos.
- Asignación de especialidades.
- Asociación de condiciones especiales.
- Gestión de citas, horarios o atención clínica.
- Autenticación y autorización efectiva, salvo que exista infraestructura común previamente definida.

## Criterio de aceptación

La especificación se considera implementada cuando se pueden registrar, consultar, actualizar, listar, activar y desactivar personas mediante la API; se aplican las validaciones definidas; se evita la duplicación de datos personales en las entidades derivadas; y existen pruebas para los casos principales y los errores de validación.