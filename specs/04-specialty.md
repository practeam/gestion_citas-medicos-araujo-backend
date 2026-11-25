# SPEC 04 — Entidad specialty

## Prioridad
4

## Objetivo

Administrar el catálogo de especialidades profesionales disponibles en el sistema, para utilizarlas posteriormente al registrar personal y organizar los servicios de atención.

Ejemplos de especialidades: odontología general, ortodoncia, endodoncia y periodoncia.

Esta entidad representa una especialidad del catálogo. No representa por sí misma a un profesional ni a una cita.

## Endpoints

- `POST /specialties` — Crear una especialidad.
- `GET /specialties` — Listar especialidades con paginación y filtros.
- `GET /specialties/{specialty_id}` — Obtener una especialidad por ID.
- `PATCH /specialties/{specialty_id}` — Modificar los datos editables de una especialidad.
- `PATCH /specialties/{specialty_id}/status` — Activar o desactivar una especialidad.

## Campos

- `id`: identificador único generado por el sistema.
- `name`: nombre de la especialidad.
- `description`: descripción opcional.
- `is_active`: indica si la especialidad está activa y disponible para nuevas asignaciones.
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
- El cliente no puede modificar `id`, `created_at` ni `updated_at mediante el cuerpo de la solicitud.
- Las solicitudes con campos no permitidos deben manejarse de acuerdo con la política de validación de la API.

## Reglas de negocio

1. Una especialidad es un elemento del catálogo y no representa a un profesional.
2. La asignación de especialidades al personal se implementará en una especificación posterior.
3. Desactivar una especialidad impide seleccionarla en nuevas asignaciones, una vez implementada dicha funcionalidad.
4. Desactivar una especialidad no debe eliminar las asociaciones existentes ni alterar registros históricos.
5. No se deben borrar físicamente especialidades que puedan estar referenciadas por otros registros.
6. Las especialidades inactivas deben poder consultarse para mantener la trazabilidad de los registros históricos.
7. No se debe asumir que todos los miembros del personal tienen una especialidad.
8. No se debe asumir que cada profesional tiene una única especialidad; las cardinalidades se definirán en la especificación de las relaciones correspondientes.
9. No se deben crear automáticamente especialidades de ejemplo en cada arranque de la aplicación.
10. Los registros iniciales, si se necesitan, deben cargarse mediante un mecanismo controlado de datos iniciales.

## Comportamiento del listado

El listado debe admitir paginación y, como mínimo, permitir:

- Buscar por nombre.
- Filtrar por estado activo o inactivo.
- Ordenar por los campos admitidos por la API, siguiendo las convenciones del proyecto.

La respuesta debe utilizar la estructura de paginación común del sistema, si ya está definida.

## Pruebas particulares

- Crear una especialidad válida.
- Rechazar un nombre vacío o compuesto únicamente por espacios.
- Rechazar un nombre duplicado según la política de unicidad establecida.
- Verificar la normalización de espacios externos.
- Consultar una especialidad existente.
- Rechazar la consulta de un ID inexistente.
- Actualizar parcialmente el nombre o la descripción.
- Activar y desactivar una especialidad.
- Verificar que el listado filtre correctamente por estado.
- Verificar que la desactivación no elimine físicamente el registro.

## Fuera de alcance

- Asociar especialidades con personal.
- Registrar profesionales o pacientes.
- Gestionar horarios, disponibilidad o citas.
- Implementar sedes o clínicas.
- Implementar permisos y autorización efectiva sobre estos endpoints, salvo que exista infraestructura común previamente definida.

## Criterio de aceptación

La especificación se considera implementada cuando se puede administrar el catálogo de especialidades mediante la API, se aplican las validaciones y reglas de negocio definidas, se conserva la trazabilidad de los registros desactivados y existen pruebas para los casos principales y los errores de validación.