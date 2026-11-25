# 11 — Patient Special Condition

## Objetivo
Asociar condiciones especiales a pacientes mediante `patient_special_condition`. La tabla representa la relación entre un paciente y una condición del catálogo; `notes` contiene observaciones específicas de esa relación, no reemplaza la historia clínica.

## Tabla
`patient_special_condition`
- `patient_id INTEGER NOT NULL` — FK a `patient.id`, parte de PK compuesta.
- `special_condition_id INTEGER NOT NULL` — FK a `special_condition.id`, parte de PK compuesta.
- `notes TEXT NULL`.
- PK (`patient_id`, `special_condition_id`).

No agregar `id`, timestamps ni estado a esta tabla salvo cambio aprobado.

## Endpoints
- `GET /patients/{patient_id}/special-conditions`
- `PUT /patients/{patient_id}/special-conditions/{special_condition_id}` — crear o reemplazar las notas de la relación de forma idempotente.
- `PATCH /patients/{patient_id}/special-conditions/{special_condition_id}` — modificar únicamente `notes`, si se desea distinguir actualización de asignación.
- `DELETE /patients/{patient_id}/special-conditions/{special_condition_id}` — quitar la condición de ese paciente.

Elegir una sola estrategia de escritura: se recomienda `PUT` para asignación idempotente y `PATCH` para editar notas.

## Contrato recomendado
`PUT /patients/{patient_id}/special-conditions/{special_condition_id}`
```json
{ "notes": "Informado por el paciente en la admisión." }
```
Se puede aceptar `{}` para asignar la condición sin notas, o exigir el objeto con `notes`; aplicar una sola regla consistentemente.

## Validaciones y reglas
1. El paciente y la condición deben existir.
2. No asignar una condición inactiva (`special_condition.is_active = false`, si el campo se agrega al catálogo).
3. La PK compuesta impide asignaciones duplicadas.
4. Una asignación repetida con `PUT` debe actualizar las notas o dejar la relación sin cambios; no debe crear otra fila.
5. `notes` puede ser `null`; si se proporciona, debe ser texto y respetar las limitaciones de entrada acordadas para `TEXT`.
6. No borrar la condición del catálogo al quitarla de un paciente.
7. La baja de una relación no debe borrar datos del paciente.
8. No tratar estas condiciones como diagnósticos confirmados ni usarlas para inferir tratamiento automáticamente.
9. No exponer información clínica de pacientes en listados globales de condiciones.

## Nota de consistencia del modelo
La definición inicial de `special_condition` no incluía `is_active`, pero un spec previo propuso ese campo. Antes de implementar, decidir una de estas opciones:
- Añadir `is_active BOOLEAN NOT NULL DEFAULT TRUE` a `special_condition` y usar la regla de inactividad de este spec; o
- Mantener el esquema original y retirar la validación de condición inactiva.
No implementar una regla contra una columna inexistente.

## Pruebas
- Asignar una condición válida.
- Rechazar paciente o condición inexistente.
- Comportamiento idempotente de `PUT`.
- Actualizar y limpiar `notes`.
- Retirar una asociación sin borrar las entidades base.
- Probar la política acordada para condiciones inactivas.
