# SPEC 03 — Entidad special_condition

## Prioridad
3

## Objetivo

Administrar el catálogo de condiciones especiales que pueden asociarse posteriormente a personas o pacientes, según las reglas del sistema.

Esta entidad representa condiciones que requieren consideración especial durante la atención, por ejemplo, alergias, condiciones médicas relevantes o necesidades particulares. No representa un diagnóstico clínico ni sustituye una historia clínica.

## Endpoints

- `POST /special-conditions` — Crear una condición especial.
- `GET /special-conditions` — Listar condiciones especiales con paginación y filtros.
- `GET /special-conditions/{special_condition_id}` — Obtener una condición especial por ID.
- `PATCH /special-conditions/{special_condition_id}` — Modificar los datos editables de una condición especial.
- `PATCH /special-conditions/{special_condition_id}/status` — Activar o desactivar una condición especial.

## Campos

- `id`: identificador único generado por el sistema.
- `name`: nombre de la condición especial.
- `description`: descripción opcional.
- `is_active`: indica si la condición está activa y disponible para nuevas asociaciones.
- `created_at`: fecha y hora de creación.
- `updated_at`: fecha y hora de la última actualización.

Los tipos de datos concretos deben seguir las convenciones del proyecto.

## Validaciones

- `name` es obligatorio y no puede estar vacío ni contener únicamente espacios.
- Se deben eliminar los espacios externos del nombre antes de validarlo.
- El nombre debe tener una longitud razonable definida por el proyecto.
- La unicidad del nombre debe comprobarse de manera consistente, considerando la normalización y las mayúsculas/minúsculas.
- `description` es opcional.
- `is_active` debe ser booleano.
- El cliente no puede modificar `id`, `created_at` ni `updated_at` mediante el cuerpo de la solicitud.
- Las solicitudes con campos no permitidos deben manejarse de acuerdo con la política de validación de la API.

## Reglas de negocio

1. Una condición especial es un elemento del catálogo, no una condición asignada directamente a una persona.
2. La asociación de condiciones especiales con personas o pacientes se implementará en una especificación posterior.
3. Desactivar una condición especial impide seleccionarla en nuevas asociaciones, una vez implementada dicha funcionalidad.
4. Desactivar una condición especial no debe eliminar las asociaciones históricas que pudieran existir.
5. No se deben borrar físicamente condiciones especiales que puedan estar referenciadas por registros existentes.
6. Las condiciones inactivas deben poder consultarse para conservar la trazabilidad de los registros históricos.
7. No se debe implementar lógica clínica, diagnóstico, tratamiento ni evaluación médica en esta entidad.
8. No se deben crear automáticamente condiciones especiales de ejemplo en cada arranque de la aplicación.
9. Los registros iniciales, si se necesitan, deben cargarse mediante un mecanismo controlado de datos iniciales.

## Comportamiento del listado

El listado debe admitir paginación y, como mínimo, permitir:

- Buscar por nombre.
- Filtrar por estado activo o inactivo.
- Ordenar por los campos admitidos por la API, siguiendo las convenciones del proyecto.

La respuesta debe utilizar la estructura de paginación común del sistema, si ya está definida.

## Pruebas particulares

- Crear una condición especial válida.
- Rechazar un nombre vacío o compuesto únicamente por espacios.
- Rechazar un nombre duplicado según la política de unicidad establecida.
- Verificar la normalización de espacios externos.
- Consultar una condición especial existente.
- Rechazar la consulta de un ID inexistente.
- Actualizar parcialmente el nombre o la descripción.
- Activar y desactivar una condición especial.
- Verificar que el listado filtre correctamente por estado.
- Verificar que la desactivación no elimine físicamente el registro.

## Fuera de alcance

- Asociar condiciones especiales con personas o pacientes.
- Crear historias clínicas o diagnósticos.
- Gestionar alergias con protocolos clínicos.
- Implementar citas, tratamientos o decisiones médicas.
- Crear entidades de personas o pacientes.
- Implementar permisos y autorización efectiva sobre estos endpoints, salvo que exista infraestructura común previamente definida.

## Criterio de aceptación

La especificación se considera implementada cuando se puede administrar el catálogo de condiciones especiales mediante la API, se aplican las validaciones y reglas de negocio definidas, se conserva la trazabilidad de los registros desactivados y existen pruebas para los casos principales y los errores de validación.