# SPEC 27 — Gestión de apoderados de pacientes (`patient_guardian`)

## Prioridad

27

## Objetivo

Implementar la asociación y administración de apoderados de pacientes dentro del sistema.

Un apoderado es una persona existente en la entidad `person` que mantiene una relación de representación, responsabilidad o acompañamiento con uno o varios pacientes.

La entidad `patient_guardian` representa la relación entre un paciente y una persona que actúa como su apoderado, evitando duplicar los datos personales almacenados en `person`.

Un paciente puede tener múltiples apoderados y una persona puede actuar como apoderado de múltiples pacientes.

El parentesco o relación del apoderado con el paciente se almacena en el atributo `relationship`.

## Dependencias

- `06-person-registration.md`
- `07-patient-registration.md`

Las entidades `person` y `patient` deben estar implementadas antes de desarrollar esta especificación.

## Entidad

### `patient_guardian`

## Campos

- `id`: identificador único generado por el sistema.
- `patient_id`: referencia obligatoria al paciente asociado.
- `person_id`: referencia obligatoria a la persona que actúa como apoderado.
- `relationship`: parentesco o relación del apoderado con el paciente.
- `created_at`: fecha y hora de creación de la relación.
- `updated_at`: fecha y hora de la última actualización de la relación.

Los tipos de datos concretos deben seguir las convenciones del proyecto.

## Valores permitidos para `relationship`

El atributo `relationship` debe utilizar un ENUM con los siguientes valores:

- `mother`: Madre.
- `father`: Padre.
- `brother`: Hermano.
- `sister`: Hermana.
- `grandfather`: Abuelo.
- `grandmother`: Abuela.
- `uncle`: Tío.
- `aunt`: Tía.
- `husband`: Esposo.
- `wife`: Esposa.
- `son`: Hijo.
- `daughter`: Hija.
- `legal_guardian`: Tutor legal.
- `other`: Otro.

Si se utiliza `other`, no se debe asumir un parentesco específico.

## Endpoints

- `POST /patients/{patient_id}/guardians` — Asociar una persona existente como apoderado de un paciente.
- `GET /patients/{patient_id}/guardians` — Listar los apoderados de un paciente.
- `GET /patients/{patient_id}/guardians/{guardian_id}` — Obtener un apoderado específico asociado a un paciente.
- `PATCH /patients/{patient_id}/guardians/{guardian_id}` — Actualizar el parentesco de un apoderado.
- `DELETE /patients/{patient_id}/guardians/{guardian_id}` — Eliminar la asociación entre un paciente y su apoderado.
- `GET /persons/{person_id}/patients` — Listar los pacientes de los que una persona es apoderada.

## Validaciones

- `patient_id` es obligatorio al crear una asociación.
- `person_id` es obligatorio al crear una asociación.
- El paciente referenciado debe existir.
- La persona referenciada debe existir.
- El paciente debe estar activo al momento de crear la asociación.
- La persona debe estar activa al momento de crear la asociación.
- Una persona no puede asociarse como apoderado de un mismo paciente más de una vez.
- La unicidad de la relación entre `patient_id` y `person_id` debe garantizarse en la base de datos, además de validarse en la aplicación.
- `relationship` es obligatorio y debe pertenecer a los valores permitidos del ENUM.
- No se debe permitir modificar `id`, `patient_id`, `person_id`, `created_at` ni `updated_at` mediante el cuerpo de la solicitud cuando estos campos no sean editables.
- La eliminación de una asociación no debe eliminar físicamente al paciente ni a la persona asociada.

## Reglas de negocio

1. Un apoderado siempre corresponde a una persona existente en `person`.
2. Un apoderado siempre debe estar asociado a un paciente existente en `patient`.
3. Una persona puede actuar como apoderado de múltiples pacientes.
4. Un paciente puede tener múltiples apoderados.
5. La relación entre pacientes y apoderados debe implementarse mediante la entidad `patient_guardian`.
6. Los datos personales del apoderado deben consultarse y actualizarse mediante la entidad `person`.
7. Registrar una asociación de apoderado no debe crear automáticamente una nueva persona.
8. Registrar una asociación de apoderado no debe crear automáticamente un nuevo paciente.
9. El parentesco pertenece a la relación entre el paciente y el apoderado, no a la entidad `person`.
10. Una persona puede tener diferentes parentescos con distintos pacientes.
11. Una misma persona puede ser paciente y apoderado simultáneamente.
12. La eliminación de una asociación entre paciente y apoderado no debe eliminar físicamente la persona ni el paciente.
13. La eliminación de una asociación no debe afectar las demás asociaciones de la misma persona.
14. La desactivación de una persona o paciente no debe eliminar sus asociaciones históricas.
15. No se deben duplicar nombres, apellidos, documentos, teléfonos, correos electrónicos ni direcciones del apoderado en `patient_guardian`.
16. No se deben almacenar roles ni permisos directamente en `patient_guardian`.
17. Las operaciones deben respetar las políticas de privacidad y protección de datos aplicables.

## Comportamiento del listado

El listado de apoderados de un paciente debe permitir:

- Obtener los datos personales básicos del apoderado desde `person`.
- Mostrar el parentesco (`relationship`).
- Buscar apoderados por nombres y apellidos.
- Buscar por número de documento, según las reglas de acceso aplicables.
- Consultar el estado activo o inactivo de la persona asociada.
- Ordenar por los campos admitidos por la API, siguiendo las convenciones del proyecto.

El listado de pacientes asociados a una persona debe permitir:

- Obtener los pacientes de los que la persona es apoderada.
- Consultar el parentesco de la persona con cada paciente.
- Consultar el estado activo o inactivo de cada paciente.
- Respetar las reglas de acceso y privacidad aplicables.

Las respuestas deben reutilizar los datos personales de `person` y los datos específicos del paciente de `patient`, sin duplicarlos en el almacenamiento.

## Pruebas particulares

- Asociar una persona existente y activa como apoderado de un paciente existente y activo.
- Rechazar la asociación cuando el paciente no existe.
- Rechazar la asociación cuando la persona no existe.
- El paciente puede no tener ningún apoderado a si que no es obligatorio siempre crear apoderados y relacionarlos con person y patien&#x20;
- Rechazar la asociación cuando el paciente está inactivo.
- Rechazar la asociación cuando la persona está inactiva.
- Rechazar una asociación duplicada entre el mismo paciente y la misma persona.
- Verificar que una persona pueda ser apoderada de múltiples pacientes.
- Verificar que un paciente pueda tener múltiples apoderados.
- Verificar que una persona pueda ser paciente y apoderado simultáneamente.
- Verificar que el parentesco se almacene correctamente.
- Rechazar valores de parentesco no permitidos.
- Actualizar el parentesco de una asociación existente.
- Consultar los apoderados de un paciente.
- Consultar los pacientes asociados a una persona como apoderada.
- Rechazar consultas de asociaciones inexistentes.
- Eliminar una asociación de apoderado sin eliminar la persona ni el paciente.
- Verificar que eliminar una asociación no afecte otras asociaciones de la misma persona.
- Verificar que las asociaciones históricas se conserven cuando una persona o paciente se desactiva.
- Verificar que no se dupliquen datos personales del apoderado.
- Verificar las restricciones de unicidad e integridad referencial.

## Fuera de alcance

- Crear y actualizar datos personales de `person` desde un formulario de apoderados, salvo que se defina expresamente un flujo combinado.
- Registrar pacientes.
- Crear historias clínicas, diagnósticos o tratamientos.
- Gestionar citas, pagos o seguros.
- Implementar autenticación y autorización efectiva, salvo que exista infraestructura común previamente definida.
- Gestionar documentos legales de representación.
- Gestionar autorizaciones médicas o consentimientos informados.
- Implementar múltiples tipos de representación legal o poderes notariales.

## Criterio de aceptación

La especificación se considera implementada cuando se pueden asociar, consultar, listar, actualizar y eliminar asociaciones de apoderados de pacientes; se garantiza la integridad de las relaciones entre `person` y `patient`; se permite una relación de muchos a muchos entre pacientes y personas; se evita la duplicación de datos personales; y existen pruebas para los casos principales y los errores de validación.
