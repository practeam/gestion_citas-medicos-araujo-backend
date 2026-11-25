## Selección de skills del backend

Antes de implementar, modificar, crear o eliminar cualquier cosa en el backend:

1. Analiza qué se pide y qué partes del proyecto afecta.
2. Elige la skill o skills que correspondan según esta tabla:

| Si la tarea implica... | Usa |
|---|---|
| Crear el proyecto, crear/mover archivos o carpetas, añadir un módulo, decidir dónde va un componente, dependencias entre módulos, persistencia, integración del agente de IA | `$backend-arquitectura` |
| Crear o modificar endpoints, routers, schemas de request/response, ApiResponse, códigos HTTP, paginación, OpenAPI, webhooks | `$backend-contrato-http` |
| Logs, excepciones, try/except, manejadores de errores, middleware, request_id, trazabilidad | `$backend-logging-trazabilidad` |
| Escribir o actualizar documentación, registrar decisiones, actualizar el árbol de carpetas en docs/ | `$backend-documentacion` |

3. Antes de escribir código, indica en una línea qué skill(s) vas a usar y por qué.
4. Si no está claro qué hacer o qué skill aplica, pregunta antes de implementar.
5. Una tarea puede requerir varias skills (por ejemplo, un endpoint nuevo usa la de contrato HTTP y la de documentación). Si se contradicen, cada skill es la fuente de verdad de su tema:
   arquitectura → estructura; contrato HTTP → formato de respuestas; logging → errores y trazas; documentación → docs.