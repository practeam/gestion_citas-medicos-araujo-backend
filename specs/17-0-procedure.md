# SPEC 02 — Entidad `procedure`

**Prioridad:** 2

## Objetivo

Administrar el catálogo de procedimientos odontológicos disponibles en el sistema, permitiendo registrar, consultar, actualizar, organizar jerárquicamente, activar y desactivar procedimientos.

Cada procedimiento debe almacenar su nombre, código opcional, precio base, duración estimada, descripción y, opcionalmente, una relación con otro procedimiento padre.

El catálogo servirá como fuente de información para incorporar procedimientos a las citas mediante la entidad `appointment_detail`.

## Endpoints requeridos

| Método | Endpoint | Función |
|---|---|---|
| POST | `/procedures` | Crear un procedimiento. |
| GET | `/procedures` | Listar procedimientos con paginación y filtros. |
| GET | `/procedures/{procedure_id}` | Obtener un procedimiento por ID. |
| PATCH | `/procedures/{procedure_id}` | Modificar los datos de un procedimiento. |
| PATCH | `/procedures/{procedure_id}/status` | Activar o desactivar un procedimiento. |

## Campos de la entidad

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| `id` | INTEGER | Generado | Identificador único. |
| `parent_procedure_id` | INTEGER | No | ID del procedimiento padre. |
| `code` | VARCHAR(50) | No | Código identificador del procedimiento. |
| `name` | VARCHAR(150) | Sí | Nombre del procedimiento. |
| `base_price` | NUMERIC(10,2) | Sí | Precio base del procedimiento. |
| `base_duration_minutes` | INTEGER | Sí | Duración estimada en minutos. |
| `description` | TEXT | No | Descripción del procedimiento. |
| `is_active` | BOOLEAN | Sí | Estado del procedimiento. |
| `created_at` | TIMESTAMPTZ | Generado | Fecha de creación. |
| `updated_at` | TIMESTAMPTZ | Generado | Fecha de última actualización. |

## Validaciones específicas

- `name` es obligatorio y no puede estar vacío ni contener únicamente espacios.
- El nombre debe normalizarse antes de comprobar su unicidad, eliminando los espacios externos.
- No se permiten nombres duplicados considerando una política consistente de mayúsculas y minúsculas.
- `code` es opcional. Si se proporciona, no puede estar vacío ni contener únicamente espacios.
- No se permiten códigos duplicados cuando el código esté informado.
- El código debe normalizarse antes de comprobar su unicidad.
- `base_price` es obligatorio y debe ser un valor numérico mayor o igual a cero.
- No se permiten valores negativos ni formatos numéricos inválidos para `base_price`.
- `base_duration_minutes` es obligatorio y debe ser un número entero mayor que cero.
- `description` es opcional y admite texto extenso.
- `parent_procedure_id` es opcional y, cuando se proporciona, debe corresponder a un procedimiento existente.
- Un procedimiento no puede establecerse a sí mismo como padre.
- No se permiten relaciones jerárquicas circulares, directas ni indirectas.
- `is_active` debe ser booleano.
- No se permite modificar `id`, `created_at` ni `updated_at` desde el cuerpo de la petición.
- Los campos no enviados en una actualización parcial deben conservar sus valores actuales.
- Cuando se proporcione parent_procedure_id, el procedimiento padre debe existir y estar activo (is_active = true). Si está desactivado, se debe rechazar la operación.

## Reglas de negocio

1. Los procedimientos representan el catálogo de prestaciones odontológicas que ofrece la clínica.
2. Cada procedimiento debe tener un nombre, precio base y duración estimada.
3. El código es opcional, pero cuando se utiliza debe ser único.
4. Se permite organizar los procedimientos mediante una jerarquía utilizando `parent_procedure_id`.
5. Un procedimiento puede tener varios procedimientos hijos, pero solamente un procedimiento padre.
6. No se permite establecer relaciones jerárquicas que generen ciclos.
7. Los procedimientos iniciales pueden registrarse mediante una estrategia controlada de datos iniciales.
8. No se deben crear automáticamente procedimientos de ejemplo en cada arranque de la aplicación.
9. Desactivar un procedimiento impide seleccionarlo para nuevas incorporaciones a citas.
10. Desactivar un procedimiento no debe eliminarlo físicamente ni modificar su información histórica.
11. No se permite eliminar físicamente un procedimiento que esté referenciado por registros de `appointment_detail`.
12. Los procedimientos que ya fueron utilizados en citas deben conservar su información histórica.
13. El `base_price` representa el precio de referencia actual del catálogo, no necesariamente el precio cobrado en una cita.
14. Cuando un procedimiento se agrega a `appointment_detail`, se debe copiar su precio base a `unit_price`, permitiendo conservar el precio acordado aunque posteriormente cambie el catálogo.
15. De igual manera, la duración debe copiarse a `appointment_detail.duration_minutes` para conservar la duración acordada.
16. Modificar el precio o la duración del procedimiento no debe modificar automáticamente los detalles de citas existentes.
17. No implementar todavía la relación con `appointment_detail` dentro de esta especificación; únicamente administrar el catálogo de procedimientos.
18. No implementar facturación, pagos ni tratamientos clínicos dentro de esta entidad.
19. Si un procedimiento padre está desactivado (is_active = false), no se permitirá asignarle nuevos procedimientos hijos. Tampoco se permitirá cambiar el padre de un procedimiento existente a un procedimiento desactivado.

## Comportamiento de los endpoints

### POST `/procedures`

Debe permitir crear un procedimiento enviando los siguientes datos:

- `parent_procedure_id` (opcional).
- `code` (opcional).
- `name` (obligatorio).
- `base_price` (obligatorio).
- `base_duration_minutes` (obligatorio).
- `description` (opcional).

El sistema debe validar los datos, comprobar la unicidad del nombre y del código cuando corresponda, verificar la existencia del procedimiento padre y registrar el procedimiento.

Los campos `id`, `is_active`, `created_at` y `updated_at` deben ser gestionados por el sistema. El procedimiento se crea activo por defecto.

### GET `/procedures`

Debe permitir consultar el catálogo con paginación y filtros.

Filtros recomendados:

- `search`: búsqueda por nombre o código.
- `is_active`: filtrar por estado.
- `parent_procedure_id`: filtrar por procedimiento padre.
- `min_price`: precio mínimo.
- `max_price`: precio máximo.

Debe permitir ordenar los resultados y devolver metadatos de paginación.

### GET `/procedures/{procedure_id}`

Debe devolver toda la información del procedimiento solicitado.

Si el ID no existe, debe devolver un error de recurso no encontrado.

### PATCH `/procedures/{procedure_id}`

Debe permitir actualizar parcialmente:

- `parent_procedure_id`.
- `code`.
- `name`.
- `base_price`.
- `base_duration_minutes`.
- `description`.

Antes de guardar los cambios, debe validar las reglas correspondientes y comprobar que la modificación de la jerarquía no genere ciclos.

No debe permitir modificar el identificador ni los campos de auditoría.

### PATCH `/procedures/{procedure_id}/status`

Debe permitir activar o desactivar un procedimiento mediante el campo `is_active`.

La operación debe conservar el registro y sus referencias históricas.

## Pruebas particulares

- Creación de procedimiento con datos válidos.
- Creación sin nombre.
- Creación con nombre vacío o compuesto únicamente por espacios.
- Creación con nombre duplicado.
- Creación con código duplicado.
- Creación sin código.
- Creación con precio negativo.
- Creación con precio igual a cero.
- Creación con duración igual a cero.
- Creación con duración negativa.
- Creación con duración decimal.
- Creación con procedimiento padre inexistente.
- Creación de un procedimiento que se establece a sí mismo como padre.
- Actualización parcial del nombre.
- Actualización parcial del precio.
- Actualización parcial de la duración.
- Actualización con nombre duplicado.
- Actualización con código duplicado.
- Cambio de procedimiento padre.
- Intento de generar una relación jerárquica circular.
- Consulta de procedimiento existente.
- Consulta de procedimiento inexistente.
- Listado con paginación.
- Búsqueda por nombre.
- Búsqueda por código.
- Filtrado por estado activo e inactivo.
- Filtrado por procedimiento padre.
- Filtrado por rango de precios.
- Desactivación de un procedimiento.
- Activación de un procedimiento.
- Verificar que la desactivación no elimina el registro.
- Verificar que los cambios del catálogo no modifican precios ni duraciones históricas de citas.
- Verificar que no se pueda eliminar físicamente un procedimiento referenciado por `appointment_detail`.

## Fuera del alcance

- Gestión de citas (`appointment`).
- Gestión del detalle de citas (`appointment_detail`).
- Facturación y pagos.
- Registro de tratamientos realizados.
- Historial clínico del paciente.
- Gestión de materiales e insumos.
- Asignación de procedimientos a odontólogos.
- Cálculo automático de precios según materiales, especialistas o condiciones del paciente.