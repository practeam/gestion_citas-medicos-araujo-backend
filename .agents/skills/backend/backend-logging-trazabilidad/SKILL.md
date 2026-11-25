---
name: backend-logging-trazabilidad
description: Skill 03 del proyecto backend (FastAPI). Define cómo implementar el logging estructurado, los niveles de log, la gestión y propagación de excepciones (funcionales vs técnicas), los manejadores globales en core/exception_handlers.py, el middleware de trazabilidad HTTP en api/middleware/request_logging_middleware.py, el identificador de correlación (cabecera X-Request-ID y campo request_id con contextvars), la protección de datos sensibles en los logs y las pruebas de estos componentes. Úsala SIEMPRE que se vaya a añadir o modificar logs, logger, excepciones, try/except, manejadores de errores, middleware, request_id, trazabilidad, configuración de logging por entorno o tareas de workers que necesiten seguimiento, aunque el usuario solo diga "maneja este error", "agrega logs" o "por qué no veo el error". Se complementa con backend-arquitectura (Skill 01), backend-contrato-http (Skill 02) y backend-documentacion (Skill 04).
---

# Skill 03: Logging, errores y trazabilidad

## 1. Objetivo

Establecer las convenciones para implementar logging, gestionar excepciones y mantener la trazabilidad de las solicitudes en el backend (en el proyecto de referencia, un sistema de gestión de citas).

El objetivo es que los eventos importantes puedan investigarse, que los errores se gestionen de manera consistente y que las solicitudes puedan seguirse a través de los distintos componentes, sin exponer información sensible ni introducir complejidad innecesaria.

Esta skill complementa la arquitectura definida en la **Skill 01 — Arquitectura y diseño del backend** y en `docs/architecture/backend-architecture.md`, así como las convenciones de desarrollo de `docs/development/conventions.md`, cuando esos documentos existan.

También debe respetar las responsabilidades de los módulos documentadas en `docs/architecture/module-responsibilities.md`, las decisiones registradas en `docs/architecture/architecture-decisions.md` y el contrato HTTP establecido en la **Skill 02 — Contrato HTTP y convenciones de endpoints**.

Esta skill no define una arquitectura nueva ni sustituye las convenciones generales del proyecto. Define cómo implementar el logging, el manejo de errores y la trazabilidad dentro de la estructura existente.

### Objetivos específicos

- Centralizar la configuración del logging.
- Utilizar registros estructurados y consistentes.
- Mantener un identificador de correlación para las solicitudes HTTP.
- Gestionar las excepciones mediante mecanismos centralizados.
- Diferenciar los errores funcionales de los fallos técnicos inesperados.
- Evitar registros duplicados y mensajes sin valor diagnóstico.
- Proteger la información sensible en los logs y las respuestas HTTP.
- Facilitar el diagnóstico de problemas en desarrollo, pruebas y producción.
- Incorporar pruebas para verificar el comportamiento de los componentes transversales.
- Evitar la creación arbitraria de archivos, directorios, dependencias y abstracciones.

## 2. Alcance y relación con la arquitectura existente

Esta skill define las convenciones para:

- La configuración y el uso del sistema de logging.
- El registro de solicitudes HTTP.
- La generación y propagación de identificadores de correlación.
- El contexto de logging.
- La clasificación y propagación de excepciones.
- Los manejadores globales de excepciones de FastAPI.
- La integración entre logging y respuestas HTTP.
- La protección de información sensible.
- Las pruebas y la documentación relacionadas con estas responsabilidades.

### 2.1. Responsabilidades de los componentes

| Componente | Responsabilidad |
|---|---|
| `main.py` | Inicializar FastAPI y registrar los componentes transversales. |
| `api/middleware/request_logging_middleware.py` | Gestionar la trazabilidad HTTP y registrar el resultado general de cada solicitud. |
| `core/config.py` | Proporcionar la configuración general de la aplicación. |
| `core/exceptions.py` | Definir las excepciones técnicas y abstracciones generales que necesite la aplicación. |
| `core/exception_handlers.py` | Convertir las excepciones en respuestas HTTP conforme al contrato establecido. |
| `core/logging/logging_config.py` | Configurar los niveles, formatos, handlers y destinos del logging. |
| `core/logging/log_service.py` | Proporcionar una interfaz común de logging estructurado cuando esté justificada. |
| `core/logging/log_context.py` | Gestionar el contexto de trazabilidad compartido durante el procesamiento, cuando sea necesario. |
| Servicios de los módulos | Registrar eventos funcionales relevantes y aportar contexto diagnóstico cuando corresponda. |
| Repositorios de los módulos | Gestionar errores de persistencia conforme a su responsabilidad, sin duplicar registros innecesarios. |

Las rutas y responsabilidades deben respetar la arquitectura definida en la Skill 01 y en `docs/architecture/backend-architecture.md`.

### 2.2. Documentos de referencia y precedencia

Antes de implementar cambios, se deben consultar los documentos pertinentes cuando existan:

- `docs/architecture/backend-architecture.md`: estructura general, componentes transversales y dependencias.
- `docs/architecture/module-responsibilities.md`: límites y responsabilidades de los módulos.
- `docs/architecture/architecture-decisions.md`: decisiones arquitectónicas vigentes.
- `docs/development/conventions.md`: convenciones de desarrollo.
- `docs/modules/<modulo>.md`: comportamiento y particularidades del módulo afectado.
- **Skill 02 — Contrato HTTP y convenciones de endpoints**: formato público de las respuestas, códigos HTTP y documentación de errores.

En un proyecto nuevo estos documentos pueden no existir todavía; en ese caso se aplican las skills como referencia y se crean los documentos según la Skill 04.

Cada documento tiene un ámbito de autoridad específico:

1. **Skill 01 — Arquitectura y diseño del backend** define la estructura del proyecto, las ubicaciones y las responsabilidades de los componentes.
2. **Skill 02 — Contrato HTTP y convenciones de endpoints** define el contrato público de las respuestas, sus schemas y los códigos HTTP.
3. **Esta skill (Skill 03)** define cómo registrar eventos, propagar excepciones y aplicar el contrato HTTP desde los mecanismos centrales de manejo de errores.
4. **Skill 04 — Documentación técnica del backend** define dónde y cómo documentar estos componentes y cómo mantener la coherencia documental.

Si existe una discrepancia, el agente debe identificarla y resolverla conforme al ámbito de cada documento. No debe inventar una tercera convención ni cambiar silenciosamente una decisión vigente.

## 3. Estructura de carpetas y ubicaciones obligatorias

La implementación debe respetar la estructura del backend definida en la Skill 01 y en `docs/architecture/backend-architecture.md`.

El siguiente árbol muestra las ubicaciones relevantes para esta skill. No obliga a crear todos los archivos desde el primer día: cada archivo debe existir cuando tenga una responsabilidad real y una implementación necesaria.

```
backend/
├── docs/
│   ├── architecture/
│   │   ├── backend-architecture.md
│   │   ├── module-responsibilities.md
│   │   └── architecture-decisions.md
│   ├── modules/
│   └── development/
│       └── conventions.md
│
├── src/
│   └── app/
│       ├── main.py
│       │
│       ├── api/
│       │   ├── routes.py
│       │   └── middleware/
│       │       └── request_logging_middleware.py
│       │
│       ├── core/
│       │   ├── config.py
│       │   ├── exceptions.py
│       │   ├── exception_handlers.py
│       │   ├── logging/
│       │   │   ├── __init__.py
│       │   │   ├── logging_config.py
│       │   │   ├── log_service.py
│       │   │   └── log_context.py
│       │   ├── middleware/
│       │   └── security/
│       │
│       ├── shared/
│       ├── modules/
│       └── bootstrap/
│           └── container.py
│
└── tests/
    ├── unit/
    ├── integration/
    └── e2e/
```

### 3.1. Reglas para la ubicación de los archivos

1. El middleware de trazabilidad HTTP debe ubicarse inicialmente en `src/app/api/middleware/request_logging_middleware.py`.
2. La configuración del logging debe ubicarse en `src/app/core/logging/logging_config.py` cuando no exista ya una implementación equivalente.
3. La interfaz común de logging puede implementarse en `src/app/core/logging/log_service.py` cuando la necesidad de centralización justifique ese componente.
4. El contexto de trazabilidad puede gestionarse en `src/app/core/logging/log_context.py` cuando sea necesario compartirlo entre diferentes componentes.
5. Las excepciones generales deben ubicarse en `src/app/core/exceptions.py` cuando exista una necesidad transversal real.
6. Los manejadores globales de excepciones deben ubicarse en `src/app/core/exception_handlers.py`.
7. `src/app/main.py` registra e inicializa los componentes transversales, mientras que `src/app/api/routes.py` centraliza la incorporación de los routers de los módulos.
8. Las excepciones específicas de un dominio deben permanecer en el módulo correspondiente, por ejemplo, `src/app/modules/appointments/appointment_exceptions.py`.
9. Las pruebas deben ubicarse en el directorio correspondiente de `tests/unit/`, `tests/integration/` o `tests/e2e/`, según el nivel de verificación.
10. No se deben crear implementaciones duplicadas en `core/`, `api/` o los módulos funcionales.

### 3.2. Archivos opcionales

Los siguientes componentes no deben crearse únicamente porque aparecen en el árbol de referencia:

- `log_service.py`.
- `log_context.py`.
- Directorios adicionales dentro de `core/middleware/`.
- Clases abstractas o jerarquías de excepciones que no resuelvan una necesidad concreta.
- Adaptadores para proveedores externos de logging u observabilidad.

Si el sistema estándar de Python y los componentes existentes resuelven adecuadamente una responsabilidad, no es necesario introducir otra capa.

### 3.3. Compatibilidad con proyectos existentes

Antes de crear o modificar estos componentes, el agente debe inspeccionar el repositorio y comprobar qué mecanismos ya existen.

Si el proyecto cuenta con una implementación compatible, debe reutilizarla y mantener sus ubicaciones actuales.

Si existe una diferencia con la estructura de referencia, se deben identificar las consecuencias y proponer el cambio mínimo necesario. No se debe reorganizar el proyecto automáticamente ni crear estructuras paralelas para ajustarlo superficialmente al ejemplo.

## 4. Principios de logging

### 4.1. Logging centralizado

El backend debe utilizar el módulo estándar `logging` de Python como base.

La configuración general debe centralizarse para mantener consistencia en:

- Niveles de logging.
- Formatos.
- Handlers.
- Destinos de salida.
- Contexto de trazabilidad.
- Configuración por entorno.

Los módulos de negocio no deben configurar el logging global ni crear formatos independientes.

### 4.2. Uso de loggers por módulo

Cada componente debe obtener su logger a partir del nombre del módulo:

```python
import logging

logger = logging.getLogger(__name__)
```

Este patrón permite identificar el origen del evento y configurar niveles por paquete cuando sea necesario.

No se deben crear instancias de configuración global del logging desde los servicios, repositorios o routers.

### 4.3. Simplicidad

Se debe comenzar con el módulo estándar `logging` y las herramientas que ya utilice el proyecto.

Una interfaz común de logging puede ser útil cuando permita normalizar eventos, contexto y campos estructurados. No debe convertirse en una capa obligatoria que solo reenvíe llamadas al logger sin aportar valor.

No se debe incorporar una biblioteca de logging, un agente de observabilidad o un proveedor externo sin una necesidad técnica identificada.

### 4.4. Logging no es control de flujo

El logging sirve para registrar lo que ocurre, no para decidir si una operación es válida ni para sustituir los mecanismos de error.

Si una cita no existe y esa condición debe impedir la operación, el servicio debe aplicar la excepción o el resultado definido por el caso de uso. Registrar un mensaje no sustituye esa decisión.

## 5. Niveles de logging

Los niveles deben utilizarse según la gravedad y el propósito del evento.

| Nivel | Uso |
|---|---|
| `DEBUG` | Información técnica detallada para depuración. |
| `INFO` | Eventos relevantes del funcionamiento normal. |
| `WARNING` | Situaciones anómalas o potencialmente problemáticas que no necesariamente impiden completar la operación. |
| `ERROR` | Fallos que impiden completar una operación o solicitud. |
| `CRITICAL` | Fallos graves que comprometen una parte esencial del sistema. |

### 5.1. Criterios de uso

- No registrar todos los errores de negocio como `ERROR`.
- No utilizar `CRITICAL` para problemas habituales, como un recurso inexistente.
- No utilizar `INFO` para registrar cada paso interno de una función.
- Utilizar `DEBUG` para información detallada que solo sea necesaria durante la investigación de un problema.
- Evitar el exceso de registros en servicios de alto tráfico.

Una respuesta HTTP de error no implica automáticamente un error interno. El nivel de logging debe reflejar la naturaleza del evento.

## 6. Logging estructurado

### 6.1. Formato

Se recomienda utilizar registros estructurados, preferentemente JSON, cuando el entorno de ejecución o los requisitos de observabilidad lo justifiquen.

El formato debe facilitar la búsqueda, el filtrado y la correlación de eventos.

Ejemplo ilustrativo:

```json
{
  "timestamp": "2026-10-22T19:14:30.125-05:00",
  "level": "INFO",
  "event": "appointment.created",
  "message": "Cita creada correctamente",
  "module": "appointments",
  "operation": "create_appointment",
  "request_id": "8f31c2",
  "appointment_id": 123
}
```

El ejemplo es conceptual. No se deben construir manualmente cadenas JSON en cada servicio; la serialización debe corresponder al formatter o mecanismo central de logging.

Si el proyecto ya utiliza otro formato estructurado compatible, se debe conservar.

### 6.2. Campos recomendados

Los campos deben incorporarse cuando sean relevantes y estén disponibles.

| Campo | Propósito |
|---|---|
| `timestamp` | Fecha y hora del evento, con zona horaria definida. |
| `level` | Severidad del evento. |
| `event` | Identificador estable del tipo de evento. |
| `message` | Descripción breve y comprensible. |
| `module` | Módulo funcional responsable, cuando corresponda. |
| `operation` | Caso de uso u operación ejecutada. |
| `request_id` | Identificador de correlación de la solicitud, cuando exista. |
| `duration_ms` | Duración de una operación cuando resulte útil. |
| `http_method` | Método HTTP, cuando corresponda. |
| `http_route` | Ruta o plantilla de ruta, cuando corresponda. |
| `http_status` | Código de estado HTTP, cuando corresponda. |
| `exception_type` | Tipo de excepción cuando exista un error. |

No todos los eventos necesitan todos los campos.

Los campos deben ser consistentes y no deben contener datos sensibles. En proyectos nuevos, se utilizará `request_id` como nombre interno para el identificador de correlación. Si el proyecto ya tiene una convención equivalente, debe conservarla y documentarla.

### 6.3. Eventos estables

Los eventos deben utilizar nombres consistentes, preferentemente en minúsculas y con una estructura uniforme.

Ejemplos:

- `appointment.created`
- `appointment.rescheduled`
- `appointment.cancelled`
- `appointment.creation_failed`
- `auth.login_succeeded`
- `auth.login_failed`
- `notification.delivery_failed`

Los nombres anteriores son ejemplos, no una lista obligatoria.

Los eventos deben describir el hecho registrado y no incorporar valores dinámicos en el nombre. Los identificadores y demás datos variables deben registrarse como campos independientes.

### 6.4. Mensajes y contexto

Los mensajes deben ser claros, concisos y útiles para el diagnóstico.

Ejemplo ilustrativo:

```python
logger.info(
    "Appointment created",
    extra={
        "event": "appointment.created",
        "appointment_id": appointment.id,
    },
)
```

Los nombres de campos y su integración con el formatter deben respetar la implementación real del proyecto.

No se deben registrar indiscriminadamente objetos completos, modelos ORM, cuerpos HTTP o estructuras que puedan contener información sensible.

Cuando el proyecto utilice `log_service.py`, los componentes deben emplear su interfaz documentada en lugar de crear convenciones particulares.

### 6.5. Registro de excepciones

Cuando sea necesario conservar el traceback de una excepción, se debe utilizar `logger.exception()` dentro del bloque `except` correspondiente, o el mecanismo equivalente definido por el proyecto.

Ejemplo ilustrativo:

```python
try:
    result = await repository.get_by_id(appointment_id)
except DatabaseError:
    logger.exception("Unexpected persistence failure")
    raise
```

Este patrón solo debe utilizarse cuando esa capa tenga una responsabilidad real de registro y aporte contexto diagnóstico que no esté disponible en el punto central de manejo.

No se debe copiar indiscriminadamente en todas las capas.

## 7. Gestión de errores y excepciones

### 7.1. Clasificación de los errores

Los errores deben distinguirse según su naturaleza.

**Errores funcionales esperados**

Representan condiciones previstas del negocio o del contrato de la API.

Ejemplos:

- Una cita no existe.
- Un horario no está disponible.
- Una operación entra en conflicto con el estado actual.
- Un usuario no puede ejecutar una operación.
- Los datos de entrada no cumplen los requisitos.

Deben representarse mediante las excepciones funcionales o los resultados definidos por el módulo.

**Errores técnicos o inesperados**

Representan fallos que no forman parte del flujo normal previsto.

Ejemplos:

- Una excepción de programación no controlada.
- Un fallo inesperado de persistencia.
- Un servicio externo que falla de forma no prevista.
- Un error interno que impide completar la operación.

Deben gestionarse sin exponer detalles técnicos al consumidor de la API.

### 7.2. Excepciones específicas de los módulos

Las excepciones funcionales deben definirse en el módulo al que pertenecen.

Por ejemplo:

```
src/app/modules/appointments/appointment_exceptions.py
```

El archivo puede contener excepciones como:

- `AppointmentNotFoundError`
- `AppointmentSlotUnavailableError`
- `AppointmentConflictError`
- `AppointmentOperationNotAllowedError`

Solo deben definirse las excepciones necesarias para expresar condiciones reales del dominio.

No se debe crear una excepción distinta para cada función si varias operaciones comparten una misma condición semántica.

### 7.3. Excepciones transversales

Las excepciones técnicas compartidas o las abstracciones generales deben ubicarse en:

```
src/app/core/exceptions.py
```

Este archivo no debe convertirse en un repositorio de todas las excepciones de negocio del sistema.

Las excepciones funcionales específicas permanecen en sus respectivos módulos. Las excepciones generales solo deben compartirse cuando exista una responsabilidad transversal real.

### 7.4. Responsabilidad de cada capa

| Capa | Responsabilidad ante un error |
|---|---|
| Router | Delegar la operación y permitir que los errores se gestionen mediante los mecanismos establecidos. |
| Servicio | Aplicar las reglas de negocio y generar excepciones funcionales significativas. |
| Repositorio | Ejecutar operaciones de persistencia y propagar o traducir los errores cuando corresponda. |
| Manejador global | Convertir las excepciones que llegan a la capa HTTP en respuestas coherentes con el contrato público. |
| Sistema de logging | Registrar los eventos que necesitan diagnóstico, con el contexto apropiado. |

Los routers no deben ejecutar consultas SQL directamente ni implementar la lógica de negocio para resolver errores.

Los servicios no deben construir respuestas HTTP ni depender innecesariamente de objetos de FastAPI.

Los repositorios no deben decidir por sí solos las reglas de negocio ni convertir fallos de persistencia en resultados aparentemente válidos.

### 7.5. Propagación y traducción de excepciones

Una excepción debe propagarse hasta el componente responsable de gestionarla, salvo que exista una transformación explícita y justificada.

Cuando una capa necesite traducir una excepción técnica, debe preservar la causa original cuando sea útil.

Ejemplo ilustrativo:

```python
try:
    return await repository.get_by_id(appointment_id)
except DatabaseError as exc:
    raise AppointmentPersistenceError(
        "Unable to retrieve appointment"
    ) from exc
```

Los nombres deben adaptarse a las excepciones reales del proyecto.

No se deben capturar todas las excepciones para devolver `None`, una lista vacía o un resultado de éxito cuando la operación ha fallado.

Tampoco se deben capturar y relanzar excepciones sin aportar contexto, transformación o una necesidad real de recuperación.

### 7.6. Política de registro de excepciones

Para evitar duplicados, se debe definir un punto de registro según el tipo de error y la información que aporte cada capa.

La política predeterminada será:

1. **Errores funcionales esperados:** no necesitan un traceback completo por defecto. Se pueden registrar como eventos de negocio cuando aporten valor operativo o de auditoría.
2. **Errores técnicos que se traducen y recuperan:** la capa responsable puede registrarlos si aporta contexto diagnóstico necesario. Debe preservar la causa cuando corresponda.
3. **Excepciones inesperadas que llegan al manejador global:** el manejador registra el error y su traceback cuando no existe ya un registro equivalente.
4. **Middleware HTTP:** registra el resultado de la solicitud y su duración, pero no vuelve a registrar el traceback de la misma excepción.
5. **Capas intermedias:** no repiten el registro de una excepción solo para indicar que la han propagado.

Si una excepción se registra antes de llegar al manejador global, debe existir una razón concreta para ese registro. No se deben suprimir errores relevantes únicamente para evitar duplicados: se debe decidir claramente qué componente es responsable de registrarlos.

## 8. Manejadores globales de excepciones

### 8.1. Ubicación

Los manejadores globales deben implementarse en:

```
src/app/core/exception_handlers.py
```

Deben registrarse durante la inicialización de la aplicación, siguiendo las convenciones de `src/app/main.py`.

No se deben definir versiones independientes de los manejadores globales en cada módulo funcional.

### 8.2. Responsabilidades

Los manejadores deben:

- Reconocer las excepciones para las que exista un tratamiento definido.
- Determinar el código HTTP correspondiente.
- Mantener el formato público de respuesta establecido por el contrato HTTP (Skill 02).
- Registrar los errores que necesiten diagnóstico, respetando la política de la sección 7.6.
- Evitar la exposición de detalles internos.
- Preservar la trazabilidad de la solicitud.
- Devolver una respuesta segura ante excepciones inesperadas.

### 8.3. Excepciones funcionales

Las excepciones funcionales conocidas deben convertirse en respuestas que reflejen correctamente la condición de negocio.

Por ejemplo, una cita inexistente puede convertirse en `404 Not Found`, mientras que un conflicto de disponibilidad puede convertirse en `409 Conflict`, siempre que esos códigos coincidan con el contrato establecido por la aplicación.

No se deben convertir todos los errores funcionales en `500 Internal Server Error`.

La relación entre las excepciones y los códigos HTTP debe ser consistente y estar documentada.

### 8.4. Excepciones inesperadas

Las excepciones no controladas deben generar una respuesta pública genérica con el código HTTP apropiado, normalmente `500 Internal Server Error`.

La respuesta no debe contener:

- Tracebacks.
- Consultas SQL.
- Rutas internas del sistema de archivos.
- Credenciales o tokens.
- Detalles de infraestructura.
- Mensajes técnicos que revelen información interna.

El error completo debe permanecer en los registros internos protegidos, cuando corresponda.

### 8.5. Errores de validación

Las excepciones de validación generadas por FastAPI y Pydantic deben adaptarse al contrato HTTP adoptado por la aplicación cuando este exija un formato uniforme (Skill 02, sección 10.1).

El manejador debe conservar la información útil para que el consumidor pueda corregir la solicitud, sin revelar datos sensibles ni detalles internos innecesarios.

No se deben duplicar manualmente las validaciones que ya realiza Pydantic, salvo cuando exista una regla de negocio adicional.

### 8.6. Registro e inicialización

La configuración de los manejadores debe centralizarse en la aplicación FastAPI.

El registro de un manejador no debe provocar la duplicación de la misma excepción en distintos componentes.

La implementación debe considerar las particularidades de FastAPI, Starlette y el middleware utilizado. Debe verificarse mediante pruebas qué excepciones llegan al manejador, qué respuestas produce y qué registros se generan.

## 9. Trazabilidad de las solicitudes HTTP

### 9.1. Convención única del identificador

Para proyectos nuevos que adopten esta skill, se utilizará la siguiente convención:

- **Cabecera HTTP:** `X-Request-ID`.
- **Campo interno de los logs:** `request_id`.
- **Contexto interno:** el identificador se almacenará en el mecanismo de contexto de trazabilidad del proyecto.

La cabecera HTTP y el campo del log representan el mismo identificador de correlación de la solicitud. No se deben generar dos identificadores independientes para representar esa misma solicitud.

Si el proyecto existente ya utiliza otra convención, como `X-Correlation-ID` o `trace_id`, se conservará salvo que exista una decisión explícita de migración. En ese caso, la correspondencia debe documentarse y aplicarse consistentemente.

Un `request_id` sirve para correlacionar eventos; no equivale necesariamente a un identificador de traza distribuida conforme a un estándar de observabilidad.

### 9.2. Flujo de gestión

El middleware debe aplicar una política consistente:

1. Leer el identificador recibido, si existe.
2. Validar su formato y longitud.
3. Rechazar o sustituir los valores no válidos según la política del proyecto.
4. Generar un identificador nuevo cuando sea necesario.
5. Asociarlo al contexto de la solicitud.
6. Permitir que los componentes registren el identificador en los logs.
7. Devolverlo en la respuesta mediante `X-Request-ID`, cuando corresponda.

El identificador debe ser técnico y opaco. No debe contener nombres, correos electrónicos, tokens ni información del negocio.

### 9.3. Validación de identificadores recibidos

Un identificador proporcionado por el cliente no debe considerarse confiable sin validación.

Se deben establecer límites razonables de longitud y caracteres permitidos.

No se deben aceptar valores que puedan introducir saltos de línea u otros caracteres capaces de alterar los registros o las cabeceras.

El identificador no es una prueba de identidad, autenticación o autorización. Nunca debe utilizarse para conceder acceso a recursos.

### 9.4. Contexto de trazabilidad

Si los registros de diferentes capas necesitan acceder al identificador sin propagarlo manualmente por todas las llamadas, se puede utilizar `contextvars`.

La lógica de contexto debe centralizarse en:

```
src/app/core/logging/log_context.py
```

cuando ese archivo sea necesario.

El mecanismo debe funcionar correctamente con solicitudes asíncronas y concurrentes.

No se deben utilizar variables globales mutables para almacenar el identificador actual, porque distintas solicitudes podrían sobrescribir el contexto unas de otras.

Cuando se establezca un contexto temporal, debe limpiarse o restaurarse adecuadamente al finalizar el procesamiento para evitar filtraciones de contexto entre operaciones.

### 9.5. Propagación a otros sistemas

Cuando una solicitud desencadene una llamada a otro servicio o una tarea asíncrona, se podrá propagar el contexto de correlación si el protocolo y la política de seguridad lo permiten.

No se deben copiar indiscriminadamente todas las cabeceras HTTP a una llamada externa.

Si el sistema necesita trazabilidad distribuida completa, podrá adoptar un estándar como W3C Trace Context. Esta integración debe justificarse y documentarse; no es un requisito implícito para proyectos que solo necesitan correlación HTTP.

### 9.6. Tareas asíncronas

Las tareas ejecutadas por workers deben disponer de un identificador de ejecución que permita seguir su procesamiento.

Cuando una tarea se origine en una solicitud HTTP, puede conservar una referencia al identificador de la solicitud original, siempre que la propagación sea explícita y apropiada.

El identificador de ejecución de una tarea y el identificador de la solicitud pueden representar conceptos distintos. No deben confundirse si el sistema necesita distinguir ambos.

La trazabilidad de workers no debe depender de conservar un contexto HTTP que ya haya finalizado.

## 10. Middleware de logging HTTP

### 10.1. Ubicación y responsabilidad

El middleware debe ubicarse inicialmente en:

```
src/app/api/middleware/request_logging_middleware.py
```

Su responsabilidad es registrar información general sobre el ciclo de vida de las solicitudes HTTP y mantener el contexto de correlación.

No debe contener reglas de negocio, acceder directamente a PostgreSQL ni construir respuestas de error particulares para cada endpoint.

### 10.2. Flujo general

```
Solicitud HTTP
    |
    v
Middleware de trazabilidad
    |
    |-- Obtiene o genera request_id
    |-- Establece el contexto
    |-- Mide el tiempo inicial
    |
    v
Router principal de la API
    |
    v
Router del módulo
    |
    v
Servicio / Caso de uso
    |
    v
Repositorio
    |
    v
Base de datos o dependencia externa
    |
    v
Respuesta o excepción
    |
    v
Manejador de excepciones, cuando corresponda
    |
    v
Middleware
    |
    |-- Registra el resultado HTTP
    |-- Registra la duración
    |-- Incluye request_id
    |
    v
Respuesta HTTP
```

El flujo es conceptual: el comportamiento exacto depende de cómo FastAPI y Starlette procesen los middlewares y las excepciones. Debe verificarse mediante pruebas de integración.

### 10.3. Información mínima

El middleware debe registrar, cuando esté disponible y sea pertinente:

- Método HTTP.
- Ruta normalizada o plantilla de ruta.
- Código de estado HTTP.
- Duración total en milisegundos.
- Identificador de correlación.
- Resultado general de la solicitud.

La información debe ser suficiente para diagnosticar problemas sin registrar detalles innecesarios.

### 10.4. Medición de duración

La duración de la solicitud debe calcularse con un reloj monotónico, como `time.perf_counter()`.

No se debe utilizar únicamente la hora de pared para calcular el tiempo transcurrido.

La duración debe expresarse en una unidad consistente, preferentemente milisegundos.

### 10.5. Registro del resultado

Las solicitudes exitosas pueden registrarse en `INFO`, según la configuración del proyecto.

Las respuestas de error deben registrarse de acuerdo con su naturaleza. Un `404` esperado no necesita recibir automáticamente el mismo tratamiento que una excepción inesperada.

El middleware debe registrar el resultado HTTP y no duplicar el registro detallado de una excepción gestionada por el manejador global.

### 10.6. No registrar cuerpos completos

Por defecto, el middleware no debe registrar los cuerpos completos de las solicitudes ni de las respuestas.

Estos pueden contener contraseñas, tokens, datos personales, información financiera, mensajes privados o datos de negocio sensibles.

Tampoco se deben registrar indiscriminadamente los parámetros de consulta ni todas las cabeceras HTTP.

Si existe una necesidad concreta de registrar algún dato de entrada, debe justificarse, limitarse a lo estrictamente necesario y someterse a las reglas de protección de información.

### 10.7. Gestión del ciclo de vida

El middleware debe garantizar que el registro final y la limpieza del contexto se realicen adecuadamente, incluso cuando la solicitud termine de manera inesperada.

La implementación debe considerar la propagación de excepciones y las particularidades del ciclo de vida asíncrono de FastAPI y Starlette.

No debe asumir que cualquier excepción puede convertirse directamente en una respuesta dentro del middleware sin afectar al comportamiento de los manejadores centrales.

## 11. Integración con FastAPI

### 11.1. Responsabilidad de `main.py`

El archivo `src/app/main.py` es responsable de crear e inicializar la aplicación FastAPI y registrar los componentes transversales.

Debe integrar, según corresponda:

- Configuración de la aplicación.
- Configuración del logging.
- Manejadores globales de excepciones.
- Middleware de trazabilidad.
- Router principal de la API.
- Otros componentes de inicialización que ya formen parte de la arquitectura.

No debe contener las implementaciones completas del sistema de logging, de los manejadores ni de los endpoints.

### 11.2. Responsabilidad de `api/routes.py`

El archivo `src/app/api/routes.py` reúne e incluye los routers públicos de los módulos.

No debe configurar el logging global ni convertirse en el lugar de implementación de los manejadores de excepciones.

La incorporación de un módulo nuevo al enrutamiento debe realizarse conforme a las convenciones de arquitectura vigentes (Skill 01).

### 11.3. Registro centralizado

Los manejadores globales y el middleware deben registrarse una sola vez en la aplicación, salvo que una configuración específica justifique una estrategia diferente.

No se deben registrar versiones independientes de estos componentes dentro de los módulos funcionales.

El orden de registro debe revisarse teniendo en cuenta el comportamiento de FastAPI y Starlette, especialmente en relación con el tratamiento de excepciones, el registro final de solicitudes y la propagación del identificador de correlación.

## 12. Contrato HTTP y errores públicos

### 12.1. Única fuente de verdad

La **Skill 02 — Contrato HTTP y convenciones de endpoints** es la fuente de verdad para la estructura pública de las respuestas, los schemas, los códigos HTTP y las convenciones de documentación OpenAPI.

Esta skill no define una envoltura de respuesta alternativa. Define cómo deben actuar el logging y los manejadores al aplicar ese contrato.

La arquitectura general del backend tampoco debe introducir un formato de respuesta diferente.

### 12.2. Responsabilidad de los manejadores

Los manejadores globales deben convertir las excepciones en respuestas que respeten el contrato HTTP vigente.

No deben inventar campos, cambiar los tipos de los schemas ni establecer códigos HTTP incompatibles con las convenciones existentes.

Si se modifica el contrato HTTP, deben actualizarse la documentación correspondiente, los manejadores afectados y las pruebas.

### 12.3. Separación entre logs y respuestas públicas

Los logs internos y las respuestas públicas tienen propósitos diferentes.

Los logs pueden contener información técnica necesaria para diagnosticar un problema, siempre que su registro sea seguro y esté justificado.

La respuesta pública debe contener únicamente la información que necesita el consumidor de la API.

Ejemplo ilustrativo de un error:

```json
{
  "error": true,
  "message": "No se encontró la cita solicitada",
  "data": {
    "result": null
  },
  "code": 404
}
```

Este ejemplo ilustra el formato acordado; no crea un contrato alternativo. Los campos, los tipos y el código deben coincidir con la Skill 02, y el estado HTTP real debe ser `404`.

### 12.4. Códigos HTTP

El código HTTP debe representar correctamente el resultado de la operación.

Los manejadores no deben convertir todos los errores en `500 Internal Server Error`.

Deben respetarse los códigos definidos por el contrato de la API, incluidos los correspondientes a errores de validación, recursos inexistentes, conflictos, autenticación, autorización y fallos internos.

### 12.5. Respuestas `204 No Content`

Una respuesta `204 No Content` no debe contener un cuerpo JSON.

Si el contrato de una operación exige la envoltura común, se debe utilizar un código HTTP que permita un cuerpo. La excepción debe estar definida por el contrato de la operación, no por una decisión arbitraria del middleware.

### 12.6. Documentación OpenAPI

Los endpoints deben declarar las respuestas relevantes conforme a las convenciones de contrato HTTP.

Declarar un modelo para la respuesta exitosa no garantiza que las respuestas producidas por los manejadores globales estén representadas automáticamente en OpenAPI.

Cuando corresponda, las respuestas de error deben declararse explícitamente en la documentación del endpoint.

No se deben modificar los contratos públicos como efecto secundario de una refactorización del logging.

## 13. Seguridad y privacidad de los registros

### 13.1. Información prohibida o restringida

No se deben registrar indiscriminadamente:

- Contraseñas.
- Tokens de acceso o renovación.
- Cookies de sesión.
- Claves secretas.
- Credenciales de bases de datos.
- Cabeceras `Authorization`.
- Cuerpos completos de solicitudes o respuestas.
- Datos personales que no sean necesarios para el diagnóstico.
- Contenido completo de conversaciones privadas sin una justificación específica y controles adecuados.
- Información interna que permita comprometer la seguridad del sistema.

Los identificadores funcionales, como `appointment_id` o `customer_id`, solo deben registrarse cuando exista una necesidad diagnóstica y la política de privacidad del proyecto lo permita.

### 13.2. Redacción de datos sensibles

Si se necesita registrar información que pueda contener datos sensibles, se debe aplicar una política explícita de filtrado o redacción antes de emitir el registro.

No basta con confiar en que los consumidores de los logs ocultarán los campos después de recibirlos.

La protección debe realizarse en el punto donde se construye el evento o en el mecanismo central de logging, según el diseño adoptado.

### 13.3. Protección de los logs

Los logs deben almacenarse y transmitirse mediante los mecanismos establecidos por el entorno de ejecución.

Cuando corresponda, se deben definir controles de acceso, retención y eliminación de registros.

Los logs internos no deben exponerse directamente a los consumidores de la API.

Los identificadores de correlación no deben utilizarse como sustituto de controles de autenticación o autorización.

### 13.4. Configuración por entorno

La configuración debe adaptarse al entorno de ejecución (a través de `core/config.py`):

- En desarrollo puede utilizarse `DEBUG` cuando resulte necesario.
- En pruebas se debe conservar información suficiente para investigar fallos.
- En producción se deben seleccionar niveles apropiados para el diagnóstico operativo y evitar el exceso de registros.

Los destinos de salida deben seguir la configuración del proyecto. En entornos de contenedores suele ser apropiado escribir en `stdout` y `stderr` para permitir la recolección por la plataforma.

No se deben crear archivos de logs locales por defecto si la plataforma ya gestiona la recolección de registros.

Si se requiere almacenamiento en archivos, deben definirse las políticas de rotación, retención y permisos.

## 14. Métricas y observabilidad

El logging permite registrar eventos y contexto, pero no sustituye las métricas ni la trazabilidad distribuida.

Las métricas pueden ser necesarias para medir:

- Latencia de las solicitudes.
- Cantidad de solicitudes procesadas.
- Tasa de errores.
- Fallos de dependencias externas.
- Duración de tareas asíncronas.

No es obligatorio incorporar un sistema de métricas o una plataforma externa para cumplir esta skill.

Si el proyecto necesita métricas, tracing distribuido o integración con un proveedor de observabilidad, debe evaluarse esa necesidad y documentarse la decisión.

No se deben crear sistemas paralelos de medición ni introducir dependencias externas únicamente para anticipar un crecimiento hipotético.

## 15. Pruebas de logging, errores y trazabilidad

### 15.1. Pruebas unitarias

En `tests/unit/` se deben probar los componentes que puedan verificarse de manera aislada, cuando corresponda:

- Formato y construcción de eventos estructurados.
- Gestión del contexto de trazabilidad.
- Validación de identificadores.
- Clasificación y traducción de excepciones.
- Protección de información sensible.
- Comportamiento de utilidades de logging.

Las pruebas deben centrarse en comportamientos relevantes y no exigir una prueba independiente para cada llamada al logger.

### 15.2. Pruebas de integración

En `tests/integration/` se debe verificar la integración de los componentes con FastAPI, según corresponda:

- Generación o aceptación del identificador de correlación.
- Inclusión del identificador en la respuesta.
- Registro del estado HTTP y de la duración.
- Tratamiento de excepciones funcionales.
- Tratamiento de excepciones inesperadas.
- Adaptación de errores de validación.
- Ausencia de duplicación innecesaria de registros.
- Cumplimiento del contrato público de respuesta.
- Limpieza correcta del contexto entre solicitudes.

### 15.3. Pruebas de extremo a extremo

En `tests/e2e/` se pueden verificar los comportamientos observables de los flujos completos que necesiten comprobación, especialmente cuando involucren varios componentes.

No es necesario duplicar todas las pruebas unitarias y de integración en el nivel E2E.

### 15.4. Verificación de seguridad

Las pruebas deben comprobar que las respuestas públicas no exponen tracebacks ni detalles internos y que los registros no contienen datos sensibles que debieron filtrarse.

La verificación debe contemplar tanto los errores funcionales como las excepciones inesperadas.

## 16. Procedimiento para implementar cambios

Antes de implementar logging, trazabilidad o manejo de excepciones, el agente debe:

1. Leer `docs/architecture/backend-architecture.md` y las convenciones de desarrollo pertinentes, si existen (si no, aplicar la Skill 01).
2. Consultar `docs/architecture/module-responsibilities.md` y `docs/architecture/architecture-decisions.md` cuando el cambio afecte a responsabilidades o dependencias.
3. Consultar la Skill 02 cuando se modifiquen errores o respuestas públicas.
4. Inspeccionar el repositorio y comprobar la existencia de middleware, configuración de logging, contexto y manejadores.
5. Identificar la capa responsable del cambio.
6. Reutilizar los componentes existentes cuando sea apropiado.
7. Crear archivos nuevos únicamente cuando exista una responsabilidad real que no esté cubierta.
8. Reutilizar el identificador de correlación y la convención de respuesta vigentes.
9. Evitar registros duplicados y proteger la información sensible.
10. Añadir o actualizar las pruebas necesarias.
11. Ejecutar las verificaciones pertinentes.
12. Actualizar la documentación afectada en la misma tarea (según la Skill 04).
13. Informar los archivos creados, modificados o eliminados y las decisiones relevantes.

No se deben reorganizar directorios, cambiar bibliotecas ni introducir abstracciones adicionales si no son necesarias para resolver el problema.

## 17. Compatibilidad y evolución de proyectos existentes

Esta skill debe aplicarse respetando la implementación real del backend.

Antes de modificar componentes, se debe comprobar si el proyecto ya dispone de:

- Una configuración centralizada de logging.
- Un formatter estructurado.
- Un middleware HTTP.
- Un mecanismo de correlación de solicitudes.
- Manejadores globales de excepciones.
- Excepciones funcionales por módulo.
- Integración con sistemas de observabilidad.
- Pruebas asociadas.

Si la implementación existente es compatible con las responsabilidades y convenciones definidas, debe mantenerse.

Si existe una incompatibilidad, se debe explicar cuál es el problema, qué comportamiento se ve afectado y cuál es el cambio mínimo recomendado.

No se deben crear dos sistemas de logging, dos middlewares equivalentes ni varios mecanismos de manejo global de excepciones.

Los cambios estructurales amplios deben justificarse y no deben ejecutarse automáticamente cuando impliquen una migración de la arquitectura existente.

## 18. Documentación obligatoria

La documentación debe mantenerse sincronizada con el código real. Su actualización forma parte de la misma tarea cuando el cambio afecte a información documentada. Las reglas de dónde y cómo documentar se rigen por la Skill 04.

### 18.1. Documentos que deben revisarse

Según el alcance del cambio, se deben revisar:

- `docs/architecture/backend-architecture.md`: estructura y responsabilidades transversales.
- `docs/architecture/module-responsibilities.md`: cambios en responsabilidades o límites entre módulos.
- `docs/architecture/architecture-decisions.md`: decisiones que alteren la arquitectura o introduzcan mecanismos relevantes.
- `docs/development/conventions.md`: nuevas convenciones de logging, errores o trazabilidad.
- `docs/modules/<modulo>.md`: comportamiento de logging o errores específico de un módulo.
- **Skill 02 — Contrato HTTP y convenciones de endpoints**: cuando cambien los errores públicos, sus códigos o sus schemas.

### 18.2. Cambios que requieren documentación

Se debe actualizar la documentación cuando corresponda si se modifica:

- La ubicación o responsabilidad de los componentes.
- El formato de los registros.
- Los nombres de los campos de trazabilidad.
- El mecanismo de propagación del identificador.
- La clasificación de excepciones.
- La relación entre excepciones y códigos HTTP.
- La configuración por entorno.
- Las variables de entorno.
- La integración con proveedores externos.
- Las pruebas y los procedimientos de diagnóstico.

No es necesario modificar documentos que no se vean afectados por el cambio.

### 18.3. Verificación final

Antes de finalizar la tarea, el agente debe comprobar que:

- Las rutas documentadas corresponden a los archivos reales.
- La implementación coincide con las convenciones descritas.
- Las respuestas públicas respetan el contrato HTTP vigente.
- Los logs no exponen información sensible.
- No se han introducido componentes duplicados.
- Las pruebas pertinentes se han ejecutado.
- La documentación afectada se ha actualizado.

Si no se ha podido verificar algún aspecto, debe indicarse expresamente en el informe final.

## 19. Restricciones sobre la creación de archivos y dependencias

El agente no debe:

- Crear un archivo por cada evento de logging.
- Crear una excepción diferente para cada operación sin necesidad semántica.
- Crear carpetas vacías para posibles ampliaciones futuras.
- Crear `log_service.py` si una interfaz común no aporta valor.
- Crear `log_context.py` si el contexto puede gestionarse adecuadamente mediante los mecanismos ya existentes.
- Crear varias configuraciones globales de logging.
- Crear varios middlewares que registren las mismas solicitudes.
- Crear manejadores globales independientes dentro de cada módulo.
- Registrar la misma excepción repetidamente en todas las capas.
- Registrar cuerpos HTTP completos por defecto.
- Incorporar bibliotecas de logging u observabilidad sin justificación.
- Modificar el contrato HTTP como efecto secundario de cambios internos.
- Reorganizar el proyecto existente sin una necesidad técnica justificada.

La estructura puede evolucionar, pero cada modificación debe aportar una mejora concreta en claridad, cohesión, seguridad, diagnóstico o mantenimiento.

## 20. Criterios de aceptación

La implementación cumple esta skill cuando:

- El logging se configura de forma centralizada.
- Los componentes utilizan niveles de logging adecuados.
- Los registros tienen un formato consistente y permiten investigar eventos relevantes.
- Las excepciones se gestionan según su naturaleza y la responsabilidad de cada capa.
- Los errores funcionales no se confunden sistemáticamente con fallos internos.
- Las excepciones inesperadas generan respuestas públicas seguras.
- Los manejadores centrales respetan el contrato HTTP vigente.
- El middleware registra el resultado y la duración de las solicitudes.
- Las solicitudes pueden relacionarse mediante un identificador de correlación consistente.
- La cabecera `X-Request-ID` y el campo interno `request_id` se utilizan de forma coherente en proyectos nuevos.
- El contexto de trazabilidad funciona correctamente con solicitudes concurrentes.
- Los registros no exponen credenciales, tokens ni datos sensibles innecesarios.
- Se evitan registros duplicados para una misma excepción.
- Las pruebas cubren los comportamientos relevantes.
- Los componentes se ubican de acuerdo con la arquitectura vigente.
- No se han creado archivos, directorios o dependencias innecesarios.
- La documentación afectada está actualizada.
- Los cambios son compatibles con el comportamiento existente del backend.

## 21. Regla final

Esta skill establece las convenciones de logging, gestión de errores y trazabilidad del backend.

La **Skill 01 — Arquitectura y diseño del backend** determina la ubicación y las responsabilidades de los componentes. La **Skill 02 — Contrato HTTP y convenciones de endpoints** determina la estructura de las respuestas, los schemas y los códigos públicos. Esta skill define cómo registrar eventos, propagar excepciones y relacionar solicitudes sin contradecir esas convenciones. La **Skill 04 — Documentación técnica del backend** determina cómo se documenta todo ello.

Ante una discrepancia, el agente debe inspeccionar el código y consultar la documentación arquitectónica y las decisiones vigentes antes de realizar cambios.

No debe crear estructuras paralelas, duplicar responsabilidades ni reorganizar el proyecto automáticamente. Toda modificación debe estar justificada, ser incremental y verificable, y estar acompañada de las actualizaciones de pruebas y documentación que correspondan.