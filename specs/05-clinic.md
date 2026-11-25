# SPEC 05 — Entidad clinic

## Prioridad
5

## Objetivo

Administrar las clínicas o sedes donde se prestan los servicios de atención.

Esta entidad permite registrar los datos básicos de cada clínica y mantener su estado operativo dentro del sistema. Posteriormente podrá relacionarse con personal, horarios, citas y otros recursos.

## Endpoints

- `POST /clinics` — Crear una clínica.
- `GET /clinics` — Listar clínicas con paginación y filtros.
- `GET /clinics/{clinic_id}` — Obtener una clínica por ID.
- `PATCH /clinics/{clinic_id}` — Modificar los datos editables de una clínica.
- `PATCH /clinics/{clinic_id}/status` — Activar o desactivar una clínica.

## Campos

- `id`: identificador único generado por el sistema.
- `name`: nombre de la clínica o sede.
- `description`: descripción opcional.
- `address`: dirección física de la clínica.
- `phone`: teléfono de contacto, opcional.
- `email`: correo electrónico de contacto, opcional.
- `is_active`: indica si la clínica está activa.
- `created_at`: fecha y hora de creación.
- `updated_at`: fecha y hora de la última actualización.

Los tipos de datos concretos deben seguir las convenciones del proyecto. Los campos de contacto podrán ser nulos cuando no se proporcionen.

## Validaciones

- `name` es obligatorio y no puede estar vacío ni contener únicamente espacios.
- Se deben eliminar los espacios externos del nombre antes de validarlo.
- El nombre debe tener una longitud razonable definida por el proyecto.
- La unicidad del nombre debe comprobarse de manera consistente, considerando la normalización y las mayúsculas/minúsculas.
- `description` es opcional.
- `address` es obligatorio y no puede estar vacío ni contener únicamente espacios.
- `phone` es opcional y, si se proporciona, debe cumplir una validación razonable para números telefónicos. No debe asumirse que todos los países utilizan el mismo formato.
- `email` es opcional y, si se proporciona, debe tener un formato de correo electrónico válido.
- `is_active` debe ser booleano.
- El cliente no puede modificar `id`, `created_at` ni `updated_at` mediante el cuerpo de la solicitud.
- Las solicitudes con campos no permitidos deben manejarse de acuerdo con la política de validación de la API.

## Reglas de negocio

1. Una clínica representa una sede física o unidad de atención administrada por el sistema.
2. La creación de una clínica no implica crear automáticamente personal, horarios, citas ni pacientes.
3. Desactivar una clínica impide utilizarla para nuevas operaciones que requieran una sede activa, una vez implementadas las relaciones y los módulos correspondientes.
4. Desactivar una clínica no debe eliminar físicamente el registro ni borrar sus asociaciones históricas.
5. Las clínicas inactivas deben poder consultarse para mantener la trazabilidad de los registros existentes.
6. No se deben borrar físicamente clínicas que puedan estar referenciadas por otros registros.
7. No se debe asumir que una clínica tiene personal u horarios asociados al momento de su creación.
8. No se deben crear automáticamente clínicas de ejemplo en cada arranque de la aplicación.
9. Los registros iniciales, si se necesitan, deben cargarse mediante un mecanismo controlado de datos iniciales.
10. La gestión de usuarios, permisos y acceso a cada clínica queda fuera de esta especificación.

## Comportamiento del listado

El listado debe admitir paginación y, como mínimo, permitir:

- Buscar por nombre.
- Filtrar por estado activo o inactivo.
- Ordenar por los campos admitidos por la API, siguiendo las convenciones del proyecto.

La respuesta debe utilizar la estructura de paginación común del sistema, si ya está definida.

## Pruebas particulares

- Crear una clínica con los campos obligatorios.
- Crear una clínica sin teléfono ni correo electrónico.
- Rechazar un nombre vacío o compuesto únicamente por espacios.
- Rechazar una dirección vacía.
- Rechazar un nombre duplicado según la política de unicidad establecida.
- Rechazar un correo electrónico con formato inválido cuando se proporciona.
- Verificar la validación del teléfono según la política establecida.
- Consultar una clínica existente.
- Rechazar la consulta de un ID inexistente.
- Actualizar parcialmente los datos de una clínica.
- Activar y desactivar una clínica.
- Verificar que el listado filtre correctamente por estado.
- Verificar que la desactivación no elimine físicamente el registro.

## Fuera de alcance

- Asignar personal a clínicas.
- Gestionar horarios y disponibilidad.
- Crear o administrar citas.
- Asociar pacientes con clínicas.
- Administrar inventario, equipos o recursos físicos.
- Implementar permisos específicos por clínica.
- Implementar autorización efectiva sobre estos endpoints, salvo que exista infraestructura común previamente definida.

## Criterio de aceptación

La especificación se considera implementada cuando se puede administrar el catálogo de clínicas mediante la API, se aplican las validaciones y reglas de negocio definidas, se conservan los registros desactivados y existen pruebas para los casos principales y los errores de validación.