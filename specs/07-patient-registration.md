# SPEC 07 — Registro de pacientes (`patient`)

## Prioridad
7

## Objetivo

Implementar el registro y la administración de pacientes del sistema.

Cada paciente debe estar asociado a una persona existente mediante `person_id`. Los datos personales, como nombres, apellidos, documento de identidad y contacto, se administran en la entidad `person`.

La entidad `patient` contiene únicamente los datos y el estado específicos de la relación de una persona con el sistema como paciente.

## Dependencia

- `06-person-registration.md`

La entidad `person` debe estar implementada antes de desarrollar esta especificación.

## Endpoints

- `POST /patients` — Registrar un paciente a partir de una persona existente.
- `GET /patients` — Listar pacientes con paginación y filtros.
- `GET /patients/{patient_id}` — Obtener un paciente por ID.
- `PATCH /patients/{patient_id}` — Actualizar los datos específicos del paciente.
- `PATCH /patients/{patient_id}/status` — Activar o desactivar un paciente.

## Campos

- `id`: identificador único generado por el sistema.
- `person_id`: referencia obligatoria a la persona asociada.
- `patient_number`: número de paciente, si el sistema decide utilizar un identificador interno visible.
- `notes`: observaciones administrativas generales opcionales, si el proyecto las necesita y define su alcance.
- `is_active`: indica si el registro del paciente está activo.
- `created_at`: fecha y hora de creación.
- `updated_at`: fecha y hora de la última actualización.

Los tipos de datos concretos deben seguir las convenciones del proyecto.

`patient_number` es opcional en el modelo inicial. Si se implementa, debe definirse su generación y garantizarse su unicidad. No debe confundirse con el documento de identidad de la persona.

`notes` no debe utilizarse como sustituto de una historia clínica ni como lugar para almacenar información médica estructurada.

## Validaciones

- `person_id` es obligatorio al registrar un paciente.
- La persona referenciada debe existir.
- La persona debe estar activa al momento de crear el registro de paciente.
- Una persona no puede tener más de un registro de paciente.
- La unicidad de la relación entre paciente y persona debe garantizarse en la base de datos, además de validarse en la aplicación.
- Si se implementa `patient_number`, debe ser único y cumplir la política de generación definida por el proyecto.
- `notes` es opcional y debe respetar la longitud máxima establecida.
- `is_active` debe ser booleano.
- El cliente no puede modificar `id`, `created_at` ni `updated_at mediante el cuerpo de la solicitud.
- La creación de un paciente no debe permitir modificar los datos personales de `person` indirectamente mediante campos anidados, salvo que posteriormente se defina expresamente un flujo de actualización combinado.

## Reglas de negocio

1. Un paciente siempre corresponde a una persona existente.
2. Los datos personales se consultan y actualizan mediante la entidad `person`.
3. Registrar un paciente no debe crear automáticamente una nueva persona si el flujo de registro independiente no lo contempla.
4. Si una persona ya tiene un registro de paciente, se debe rechazar un segundo registro para esa misma persona.
5. Una persona puede ser paciente y miembro del personal simultáneamente, si las reglas del sistema lo permiten.
6. Desactivar un paciente no debe eliminar físicamente su registro ni borrar sus citas o registros históricos.
7. Desactivar un paciente no implica desactivar la persona asociada.
8. Desactivar una persona asociada debe impedir nuevas operaciones que requieran una persona activa, conforme a las reglas de negocio implementadas.
9. Los pacientes inactivos deben poder consultarse para conservar la trazabilidad de los registros históricos.
10. No se deben crear automáticamente pacientes de ejemplo en cada arranque de la aplicación.
11. No se deben almacenar roles ni permisos directamente en la entidad `patient`.
12. La información médica sensible debe gestionarse mediante módulos y políticas específicos, no mediante observaciones administrativas genéricas.

## Comportamiento del listado

El listado debe admitir paginación y, como mínimo, permitir:

- Buscar por nombre y apellidos de la persona asociada.
- Buscar por documento de identidad, según las reglas de acceso aplicables.
- Buscar por número de paciente, si se implementa.
- Filtrar por estado activo o inactivo.
- Ordenar por los campos admitidos por la API, siguiendo las convenciones del proyecto.

La respuesta puede incluir los datos personales básicos necesarios para identificar al paciente, reutilizando la información de `person` sin duplicarla en el almacenamiento.

La exposición de datos personales debe respetar las políticas de acceso y privacidad aplicables.

## Pruebas particulares

- Registrar un paciente a partir de una persona existente y activa.
- Rechazar la creación cuando `person_id` no existe.
- Rechazar la creación cuando la persona está inactiva.
- Rechazar un segundo registro de paciente para la misma persona.
- Verificar la integridad de la relación entre paciente y persona.
- Verificar la unicidad de `patient_number`, si se implementa.
- Consultar un paciente existente.
- Rechazar la consulta de un ID inexistente.
- Actualizar los campos específicos del paciente.
- Activar y desactivar un paciente.
- Verificar que desactivar un paciente no desactive a la persona asociada.
- Verificar que la desactivación no elimine físicamente el registro.
- Verificar que el listado permita buscar por datos de la persona asociada.
- Verificar que la creación de un paciente no duplique los datos personales.

## Fuera de alcance

- Crear y actualizar datos personales de `person` desde un formulario combinado, salvo que se defina en otra especificación.
- Registrar personal.
- Asignar roles o permisos.
- Asociar condiciones especiales.
- Crear historias clínicas, diagnósticos o tratamientos.
- Gestionar citas, pagos o seguros.
- Implementar autenticación y autorización efectiva, salvo que exista infraestructura común previamente definida.

## Criterio de aceptación

La especificación se considera implementada cuando se puede registrar, consultar, listar, actualizar, activar y desactivar pacientes asociados a personas existentes; se garantiza que una persona no tenga registros de paciente duplicados; se preservan los datos personales en `person`; y existen pruebas para los casos principales y los errores de validación.