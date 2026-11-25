# Sistema de Gestión Odontológica

## Descripción

Proyecto de desarrollo de un sistema de gestión odontológica. La implementación debe seguir las especificaciones técnicas del proyecto y respetar el modelo de datos definido.

## Fuente de verdad

El modelo de datos original del sistema es la referencia obligatoria para la estructura de la base de datos.

No modificar, agregar ni eliminar entidades, campos, tipos de datos, relaciones o restricciones sin autorización expresa.

## Instrucciones para los agentes de IA

Este proyecto puede ser desarrollado con Claude Code y Codex.

### 1. Antes de implementar: preguntar

Antes de realizar cualquier implementación o modificación, el agente debe preguntar:

1. **Qué hacer:** qué especificación de `spec/` se va a implementar o en qué parte del sistema se harán los cambios.
2. **Qué archivos se relacionan:** qué archivos, módulos o especificaciones están involucrados.

Si el usuario no sabe qué archivos se relacionan, el agente debe analizar el código y las especificaciones para identificarlos, y presentar la lista al usuario antes de empezar a modificar.

### 2. Análisis del modelo de datos: una sola vez

- Al iniciar el trabajo, o al implementar desde cero, el agente debe leer `spec/00-database-model.md` y el documento original del modelo de datos **una sola vez por sesión**, únicamente para comprenderlos.
- Este análisis es de **solo lectura**: no se modifica el modelo de datos.
- No volver a analizar `spec/00-database-model.md` en cada tarea. Utilizar lo ya analizado.
- Si surge una duda sobre el modelo de datos, o hace falta revisarlo de nuevo, **pedir permiso al usuario** antes de volver a analizarlo.

### 3. Antes de modificar código

1. Revisar la especificación de la tarea y las que sean dependencias directas.
2. Inspeccionar solo el código existente relacionado con la tarea.
3. Seleccionar la skill o skills que correspondan (ver la sección siguiente).
4. Indicar brevemente el plan: qué skill se usará, qué archivos se crearán o modificarán y por qué.

### 4. Cambios de enfoque

Si durante la implementación el agente detecta que la tarea requiere otro enfoque, afectar a otra especificación o cambiar archivos no acordados, debe **detenerse y pedir permiso** antes de continuar.

## Selección de skills del backend

| Si la tarea implica... | Usa |
|---|---|
| Crear el proyecto, crear/mover archivos o carpetas, añadir un módulo, decidir dónde va un componente, dependencias entre módulos, persistencia, integración del agente de IA | `backend-arquitectura` |
| Crear o modificar endpoints, routers, schemas de request/response, ApiResponse, códigos HTTP, paginación, OpenAPI, webhooks | `backend-contrato-http` |
| Logs, excepciones, manejadores de errores, middleware, request_id, trazabilidad | `backend-logging-trazabilidad` |
| Escribir o actualizar documentación, registrar decisiones, actualizar el árbol de carpetas en `docs/` | `backend-documentacion` |

Una tarea puede requerir varias skills. Si se contradicen, cada una es la fuente de verdad de su tema: arquitectura → estructura; contrato HTTP → formato de respuestas; logging → errores y trazas; documentación → `docs/`. El modelo de datos original prevalece sobre cualquier ejemplo de las skills.

## Reglas de trabajo

- Seguir las especificaciones del proyecto.
- Respetar el modelo de datos original.
- No inventar requisitos ni tomar decisiones de negocio sin autorización.
- No modificar funcionalidades existentes sin revisar sus dependencias.
- Evitar duplicar código y mantener una estructura coherente.
- No repetir análisis ya realizados; pedir permiso para volver a analizar.
- Documentar las decisiones pendientes antes de realizar cambios que afecten al diseño.
- Ejecutar las pruebas correspondientes después de implementar cambios.
- Informar de los archivos modificados y de los resultados de las pruebas.

## Orden de implementación

1. `spec/00-database-model.md`: análisis e implementación de la base de datos.
2. Las demás especificaciones de `spec/`, siguiendo su numeración y dependencias.

No comenzar una funcionalidad cuya especificación dependa de otra que todavía no esté implementada o definida.

## Regla principal

**El agente debe implementar lo que está definido, no reinterpretar ni rediseñar el sistema por iniciativa propia.**

Si encuentra contradicciones, información incompleta o decisiones pendientes, debe comunicarlas y pedir autorización antes de realizar cambios que puedan alterar el modelo aprobado.