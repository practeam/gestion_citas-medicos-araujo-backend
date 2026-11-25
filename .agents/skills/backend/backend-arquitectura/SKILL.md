---
name: backend-arquitectura
description: Skill 01 del proyecto backend (FastAPI + PostgreSQL, monolito modular con separación inspirada en Clean Architecture). Define la arquitectura de referencia, el árbol de directorios, la organización interna de los módulos, la composición de rutas (router del módulo, api/routes.py, main.py), las reglas de dependencias, la persistencia y el procedimiento para cambios estructurales. Úsala SIEMPRE que se vaya a crear un backend desde cero, crear o mover archivos, carpetas o módulos, añadir un módulo funcional, decidir dónde ubicar un componente (routers, schemas, modelos, repositorios, servicios, core, shared, bootstrap), integrar el agente de IA o canales como WhatsApp y webhooks, o evaluar si un repositorio existente es compatible con esta arquitectura, aunque el usuario no mencione la palabra arquitectura. Se complementa con backend-contrato-http (Skill 02), backend-logging-trazabilidad (Skill 03) y backend-documentacion (Skill 04).
---

# Skill 01: Arquitectura y diseño del backend

## Relación con las demás skills del proyecto

Estas cuatro skills forman un único conjunto para el mismo backend y no deben contradecirse:

| Skill | Responsabilidad principal |
|---|---|
| **Skill 01 — Arquitectura y diseño del backend** (esta skill) | Estructura del proyecto, ubicaciones, capas, límites de los módulos, composición de rutas, dependencias y persistencia. |
| **Skill 02 — Contrato HTTP y convenciones de endpoints** | Contratos HTTP, schemas Pydantic, envoltorio de respuestas, códigos de estado y OpenAPI. |
| **Skill 03 — Logging, errores y trazabilidad** | Logging, manejo de excepciones, middleware de trazabilidad y `request_id`. |
| **Skill 04 — Documentación técnica del backend** | Dónde y cómo documentar, mantener el árbol documental y validar la coherencia. |

Cuando una tarea toque responsabilidades de otra skill, consultarla también.

## 1. Objetivo

Establecer la arquitectura y la estructura inicial de directorios para crear un backend desde cero, definiendo cómo deben organizarse sus módulos, responsabilidades, componentes técnicos y convenciones de desarrollo.

Esta skill está destinada a proyectos nuevos que adopten la arquitectura definida en ella. No debe imponerse automáticamente a proyectos existentes que ya tengan una arquitectura diferente.

Antes de comenzar, el agente debe inspeccionar la estructura del repositorio y determinar si esta arquitectura es aplicable.

- **Proyecto nuevo desde cero:** crear la estructura inicial del backend siguiendo el árbol de directorios definido en esta skill. Implementar los archivos necesarios para iniciar el proyecto correctamente, sin crear archivos vacíos o componentes que todavía no tengan una responsabilidad real.
- **Proyecto existente compatible:** respetar el código, la organización y las convenciones existentes. Utilizar esta arquitectura como referencia únicamente cuando sea compatible con la estructura y las decisiones del proyecto.
- **Proyecto existente con una arquitectura diferente o incompatible:** advertir explícitamente de las diferencias detectadas y explicar los posibles riesgos antes de modificar el código. No reorganizar directorios, eliminar componentes ni imponer esta estructura. Recomendar no aplicar esta skill al proyecto en su estado actual, salvo que se autorice una migración arquitectónica planificada.

Esta skill define una arquitectura de referencia para nuevos proyectos; no autoriza por sí sola migraciones, eliminaciones ni cambios estructurales en proyectos existentes.

## 2. Fuente de verdad

Antes de implementar cambios arquitectónicos, consultar la documentación disponible y pertinente:

- `docs/architecture/backend-architecture.md`: arquitectura general, estructura del proyecto, responsabilidades de las capas, convenciones y reglas de dependencias.
- `docs/architecture/module-responsibilities.md`: responsabilidades y límites de los módulos.
- `docs/architecture/architecture-decisions.md`: decisiones arquitectónicas registradas.
- `docs/modules/<modulo>.md`: documentación del módulo afectado, si existe.
- `docs/development/conventions.md`: convenciones de desarrollo.

En proyectos nuevos, estos documentos pueden no existir todavía. En ese caso, utilizar esta skill como referencia arquitectónica inicial y crear o actualizar la documentación correspondiente cuando forme parte de la implementación, siguiendo la Skill 04.

La implementación debe respetar las decisiones documentadas y el código existente. Si se detecta una contradicción, una decisión obsoleta o una necesidad no contemplada, analizarla y justificar la solución antes de realizar cambios estructurales.

No inventar convenciones nuevas cuando ya exista una definición aplicable.

## 3. Principios arquitectónicos obligatorios

### 3.1. Simplicidad primero

Aplicar el principio fundamental:

**Simplicidad primero, separación cuando exista una necesidad real.**

- Crear únicamente los componentes necesarios para implementar la funcionalidad.
- No añadir capas, clases, archivos o directorios por motivos puramente teóricos.
- No crear carpetas vacías para una posible expansión futura.
- No dividir un archivo automáticamente por su número de líneas.
- Evitar tanto los archivos con responsabilidades excesivas como la fragmentación innecesaria.
- Reutilizar componentes existentes cuando cumplan la misma responsabilidad.
- Evitar implementaciones duplicadas de una misma capacidad técnica.

Cada componente nuevo debe tener una responsabilidad identificable y aportar claridad, reutilización o facilidad de mantenimiento.

### 3.2. Monolito modular

El backend sigue una arquitectura de monolito modular, organizada por dominios funcionales y con separación de responsabilidades inspirada en Clean Architecture.

Los módulos comparten la aplicación FastAPI y la base de datos PostgreSQL, pero mantienen límites funcionales claros.

Los canales de entrada —React, WhatsApp, webhooks, el agente de IA y los workers— deben utilizar los mismos casos de uso y reglas de negocio cuando ejecuten una misma operación.

No duplicar las reglas de negocio por canal.

### 3.3. Separación de responsabilidades

Respetar las responsabilidades definidas en la arquitectura:

- **Routers de módulo:** declaran los endpoints HTTP correspondientes a su módulo y delegan las operaciones en la capa de aplicación.
- **Enrutador principal de la API:** reúne e incluye los routers de los módulos funcionales.
- **`main.py`:** crea la aplicación FastAPI, configura los componentes globales e incorpora el enrutador principal.
- **Schemas:** validan o representan datos de entrada y salida.
- **Modelos de persistencia:** representan las entidades almacenadas.
- **Repositorios:** encapsulan consultas y operaciones de persistencia.
- **Servicios:** coordinan casos de uso y aplican las reglas de negocio.
- **Core:** contiene configuración técnica y mecanismos transversales.
- **Shared:** contiene componentes reutilizables que no pertenecen a un único dominio.
- **Bootstrap:** compone dependencias e inicializa componentes cuando resulta necesario.

No trasladar lógica entre capas únicamente para cumplir una estructura teórica. Evaluar primero la responsabilidad real del componente.

## 4. Estructura de directorios del backend

### 4.1. Árbol de referencia arquitectónica

La siguiente estructura define la organización de referencia para los proyectos que adopten esta arquitectura. En un proyecto nuevo, sirve como base para crear la estructura inicial. No significa que todos los archivos y directorios deban existir desde el primer día.

```
backend/
├── pyproject.toml
├── alembic.ini
├── .env
├── .env.example
├── .gitignore
├── README.md
├── Dockerfile
├── docker-compose.yml
│
├── docs/
│   ├── architecture/
│   │   ├── backend-architecture.md
│   │   ├── module-responsibilities.md
│   │   └── architecture-decisions.md
│   ├── modules/
│   ├── integrations/
│   └── development/
│       └── conventions.md
│
├── alembic/
│   ├── env.py
│   └── versions/
│
├── scripts/
│
├── src/
│   └── app/
│       ├── __init__.py
│       ├── main.py
│       │
│       ├── api/
│       │   ├── __init__.py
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
│       │   ├── database/
│       │   ├── schemas/
│       │   ├── pagination/
│       │   ├── datetime/
│       │   └── utils/
│       │
│       ├── modules/
│       │   ├── auth/
│       │   ├── users/
│       │   ├── customers/
│       │   ├── services_catalog/
│       │   ├── professionals/
│       │   ├── availability/
│       │   ├── appointments/
│       │   ├── notifications/
│       │   ├── messaging/
│       │   └── ai_assistant/
│       │
│       └── bootstrap/
│           └── container.py
│
└── tests/
    ├── unit/
    ├── integration/
    └── e2e/
```

Cada módulo funcional deberá respetar las convenciones de organización interna de la sección 4.4, incluida la ubicación de su router y de los componentes que realmente necesite.

### 4.2. Reglas para interpretar el árbol

El árbol anterior es la referencia arquitectónica del proyecto, pero no significa que todos los archivos y directorios deban crearse obligatoriamente desde el primer día.

El agente debe distinguir entre tres situaciones:

**A. Ubicaciones arquitectónicas establecidas**

Cuando una funcionalidad corresponda a una responsabilidad definida en el árbol, deberá ubicarse en el directorio correspondiente. No se crearán estructuras paralelas para resolver una responsabilidad que ya tiene una ubicación establecida.

En particular, los routers de los módulos se ubican dentro de sus respectivos módulos, mientras que `api/routes.py` se encarga de reunirlos.

**B. Directorios y archivos condicionados por una necesidad real**

Los directorios internos como `core/security/`, `core/middleware/`, `shared/pagination/` o `shared/utils/` se utilizarán cuando exista una funcionalidad que lo justifique.

Los subdirectorios de los módulos también se crearán según sus necesidades reales. Por ejemplo, un módulo pequeño puede mantener sus schemas directamente en el directorio del módulo, mientras que otro puede organizarlos en `schemas/`.

No se crearán carpetas vacías ni archivos sin una responsabilidad concreta. La misma regla se aplica a archivos como `bootstrap/container.py`: deberá existir cuando haya una necesidad real de composición centralizada de dependencias.

**C. Módulos funcionales variables**

Los módulos mostrados bajo `src/app/modules/` son ejemplos del dominio de gestión de citas, no una lista cerrada.

Se podrán añadir, modificar o eliminar módulos según los requisitos reales. Por ejemplo, otro proyecto podría necesitar módulos como `products/`, `orders/` o `addresses/` en lugar de algunos de los módulos del ejemplo.

Antes de crear un módulo, el agente deberá comprobar si la funcionalidad pertenece a uno existente y si su separación aporta una responsabilidad funcional clara.

### 4.3. Responsabilidades de los directorios principales

| Ubicación | Responsabilidad |
|---|---|
| `docs/` | Documentación de arquitectura, módulos, integraciones y convenciones. |
| `alembic/` | Migraciones de la base de datos. |
| `scripts/` | Scripts de administración, mantenimiento y desarrollo. |
| `src/app/main.py` | Creación e inicialización de la aplicación FastAPI y registro del enrutador principal. |
| `src/app/api/` | Composición principal de rutas HTTP y componentes ligados al ciclo de vida HTTP. |
| `src/app/api/routes.py` | Importación e inclusión de los routers de los módulos funcionales. |
| `src/app/api/middleware/` | Middleware relacionado con el ciclo de vida de las solicitudes HTTP. |
| `src/app/core/` | Configuración y mecanismos técnicos transversales. |
| `src/app/shared/` | Componentes técnicos reutilizables que no pertenecen a un único dominio. |
| `src/app/modules/` | Lógica y capacidades funcionales organizadas por dominio. |
| `src/app/modules/<modulo>/` | Router y componentes propios del módulo funcional. |
| `src/app/bootstrap/` | Composición e inicialización de dependencias cuando sea necesaria. |
| `tests/unit/` | Pruebas unitarias. |
| `tests/integration/` | Pruebas de integración. |
| `tests/e2e/` | Pruebas de extremo a extremo. |

Los archivos de la raíz mantienen las responsabilidades definidas por la configuración del proyecto, incluyendo dependencias, herramientas, ejecución y contenedores.

### 4.4. Convención de nombres y organización interna de los módulos

Dentro de cada módulo se deben utilizar nombres explícitos que identifiquen la entidad o funcionalidad y su responsabilidad.

La convención de nombres para los archivos Python es `snake_case`. El directorio del módulo usa el nombre del dominio (normalmente en plural, como `appointments/`), y los archivos internos usan el nombre de la entidad en singular como prefijo (como `appointment_router.py`).

Para proyectos nuevos que adopten esta arquitectura, cada módulo tendrá su propio router y podrá organizar los componentes por responsabilidad mediante subdirectorios.

Por ejemplo:

```
src/app/modules/appointments/
├── __init__.py
├── appointment_router.py
├── schemas/
│   ├── appointment_request.py
│   └── appointment_response.py
├── models/
│   └── appointment_model.py
├── repositories/
│   └── appointment_repository.py
├── services/
│   └── appointment_service.py
├── appointment_dependencies.py
├── appointment_exceptions.py
└── appointment_constants.py
```

Este ejemplo muestra una posible organización del módulo de citas. No obliga a crear todos los archivos ni todos los subdirectorios.

Las responsabilidades son las siguientes:

- `appointment_router.py`: declara los endpoints HTTP del módulo y delega las operaciones.
- `schemas/`: contiene los schemas de entrada y salida propios del módulo, cuando se justifique agruparlos.
- `models/`: contiene los modelos de persistencia del módulo, cuando corresponda.
- `repositories/`: contiene los repositorios responsables de la persistencia del módulo, cuando sean necesarios.
- `services/`: contiene los servicios que coordinan los casos de uso y las reglas de negocio, cuando la complejidad lo justifique.
- `appointment_dependencies.py`: contiene dependencias específicas del módulo que deban reutilizarse.
- `appointment_exceptions.py`: contiene excepciones propias del módulo cuando existan (ver Skill 03).
- `appointment_constants.py`: contiene constantes específicas del módulo cuando sean necesarias.

Si el módulo es pequeño, se permite mantener los archivos directamente en su directorio:

```
src/app/modules/appointments/
├── __init__.py
├── appointment_router.py
├── appointment_request.py
├── appointment_response.py
├── appointment_model.py
├── appointment_repository.py
└── appointment_service.py
```

Ambas organizaciones son válidas. Para cada módulo se debe elegir la organización que mejor responda a su tamaño y complejidad, respetando las convenciones del proyecto.

No se deben crear subdirectorios vacíos ni mantener dos organizaciones paralelas para una misma responsabilidad. Tampoco se debe reorganizar un módulo existente únicamente para ajustarlo al ejemplo.

### 4.5. Convención de composición de rutas

La composición de rutas seguirá una jerarquía explícita de tres niveles.

**Nivel 1. Router de cada módulo**

Cada módulo funcional que exponga endpoints HTTP tendrá su propio router.

Por ejemplo:

- `modules/appointments/appointment_router.py`
- `modules/users/user_router.py`
- `modules/auth/auth_router.py`

Cada router define las rutas correspondientes a su módulo. No debe importar ni reunir indiscriminadamente las rutas de otros módulos.

**Nivel 2. Enrutador principal de la API**

El archivo `src/app/api/routes.py` será el punto central de composición de los routers funcionales.

Su responsabilidad es importar los routers de los módulos e incluirlos en el enrutador principal de FastAPI. También puede establecer prefijos o etiquetas comunes cuando corresponda.

Ejemplo conceptual:

```python
from fastapi import APIRouter

from app.modules.appointments.appointment_router import router as appointments_router
from app.modules.auth.auth_router import router as auth_router
from app.modules.users.user_router import router as users_router

api_router = APIRouter()

api_router.include_router(auth_router, prefix="/auth", tags=["Auth"])
api_router.include_router(users_router, prefix="/users", tags=["Users"])
api_router.include_router(
    appointments_router,
    prefix="/appointments",
    tags=["Appointments"],
)
```

Los nombres importados y los prefijos son ilustrativos: deberán corresponder a los routers y contratos HTTP reales del proyecto.

El enrutador principal no debe implementar reglas de negocio ni ejecutar operaciones de persistencia. Su responsabilidad es componer las rutas.

**Nivel 3. Aplicación FastAPI en `main.py`**

El archivo `src/app/main.py` crea la aplicación FastAPI y registra el enrutador principal.

Ejemplo conceptual:

```python
from fastapi import FastAPI

from app.api.routes import api_router

app = FastAPI()

app.include_router(api_router, prefix="/api/v1")
```

La versión de la API es ilustrativa y debe ajustarse a las convenciones del proyecto.

`main.py` también puede registrar los manejadores globales de excepciones, el middleware y los mecanismos de inicialización que correspondan (ver Skill 03). No debe convertirse en el lugar donde se declaran todas las rutas de los módulos.

**Flujo de composición:**

```
main.py
   │
   └── api/routes.py
          │
          ├── modules/auth/auth_router.py
          ├── modules/users/user_router.py
          └── modules/appointments/appointment_router.py
```

La jerarquía anterior describe cómo se conectan los routers, no cómo se ejecuta la lógica de negocio. Cada endpoint debe delegar las operaciones en los componentes responsables del caso de uso.

Esta convención evita concentrar todos los endpoints en `main.py` o en un único router general.

Si un proyecto existente utiliza una composición diferente que funciona y está documentada, no se debe reorganizar automáticamente. Los cambios deberán justificarse según las reglas de esta skill.

### 4.6. Procedimiento antes de modificar la estructura

Antes de crear, mover, renombrar o eliminar archivos o directorios, el agente deberá:

1. Inspeccionar el árbol real del repositorio.
2. Consultar la documentación pertinente, si existe.
3. Buscar componentes existentes que cumplan la misma función.
4. Determinar si el cambio es necesario o si puede resolverse con la estructura actual.
5. Evaluar el impacto sobre imports, dependencias, pruebas y documentación.
6. Realizar únicamente los cambios estructurales necesarios.
7. Actualizar las referencias y pruebas afectadas.
8. Actualizar la documentación correspondiente dentro de la misma tarea.

Si el cambio modifica la arquitectura general, las responsabilidades de los módulos o sus dependencias, deberá justificarse y documentarse conforme a las reglas arquitectónicas del proyecto.

## 5. Reglas de dependencias y límites arquitectónicos

Respetar la dirección general de dependencias definida en la sección de reglas de dependencias de `docs/architecture/backend-architecture.md`, si ese documento existe. Si no existe, aplicar las reglas de esta sección.

### 5.1. Routers y servicios

- Los routers de los módulos no deben ejecutar consultas SQL directamente.
- Los routers no deben implementar reglas de negocio.
- Los servicios no deben depender directamente de objetos HTTP de FastAPI.
- Los servicios deben coordinar las operaciones necesarias para ejecutar los casos de uso.
- Los servicios no deben concentrar consultas que corresponden a los repositorios.
- El enrutador principal debe limitarse a componer los routers de los módulos.
- `main.py` debe registrar el enrutador principal, no reunir manualmente todos los endpoints.
- Las dependencias de FastAPI deben ubicarse según su alcance y responsabilidad.

### 5.2. Persistencia

- Centralizar la configuración de las conexiones y sesiones de base de datos.
- Utilizar los repositorios para las operaciones de persistencia según la organización del módulo.
- Coordinar las transacciones en la capa de aplicación apropiada.
- No crear conexiones independientes de forma arbitraria en cada módulo.
- No utilizar los modelos ORM como sustitutos automáticos de los schemas de entrada y salida (ver Skill 02).
- Acompañar los cambios del esquema de PostgreSQL con migraciones de Alembic cuando corresponda.

### 5.3. Dependencias entre módulos

- Evitar dependencias circulares.
- No invocar indiscriminadamente repositorios internos de otros módulos.
- Preferir interfaces, servicios públicos o casos de uso definidos cuando un módulo necesite colaborar con otro.
- Mantener explícitas y justificadas las dependencias entre dominios.
- No introducir abstracciones o directorios como `ports/` sin una necesidad real.
- Evitar que la composición de rutas provoque dependencias innecesarias entre los componentes internos de los módulos.

### 5.4. Agente de IA e integraciones

El agente de IA debe utilizar herramientas controladas que invoquen los casos de uso del backend.

- No permitir acceso directo del agente a PostgreSQL.
- No introducir dependencias de frameworks de IA dentro de los módulos de negocio que no las necesitan.
- Mantener las reglas de negocio independientes del proveedor o framework de IA.
- Ubicar la integración y la orquestación del agente en `modules/ai_assistant/`, conforme a la arquitectura del proyecto.
- Mantener los adaptadores de comunicación con proveedores externos en las responsabilidades correspondientes, sin trasladarles reglas de negocio.

## 6. Configuración y componentes transversales

Antes de añadir mecanismos de configuración, logging, gestión de errores o seguridad, comprobar qué componentes centrales existen y reutilizarlos.

- **Configuración:** seguir `core/config.py` como punto central de configuración.
- **Logging:** reutilizar el sistema definido en `core/logging/` y el middleware de solicitudes existente (reglas detalladas en la Skill 03).
- **Errores:** respetar las excepciones funcionales de los módulos y los manejadores centrales (reglas detalladas en la Skill 03; formato público en la Skill 02).
- **Seguridad:** utilizar los mecanismos compartidos de `core/security/` cuando existan y correspondan.
- **Persistencia:** reutilizar la configuración y las sesiones compartidas de base de datos.
- **Dependencias:** utilizar los mecanismos existentes de FastAPI y `bootstrap/` cuando corresponda.
- **Rutas:** declarar los endpoints en los routers de los módulos, reunirlos en `api/routes.py` y registrar el router principal en `main.py`.

En un proyecto nuevo, implementar estos componentes cuando sean necesarios para la funcionalidad inicial o para los requisitos definidos.

No crear mecanismos paralelos para resolver una responsabilidad ya centralizada.

La ubicación de un componente debe decidirse según su responsabilidad real y las convenciones documentadas, evitando duplicar capacidades entre `core/`, `shared/`, `api/` y los módulos funcionales.

## 7. Cambios estructurales

Un cambio estructural debe estar justificado por una necesidad concreta de la funcionalidad, un problema de mantenimiento o una mejora arquitectónica identificable.

Antes de realizarlo:

1. Identificar el problema que se pretende resolver.
2. Revisar las alternativas que requieren menos cambios.
3. Determinar los módulos, imports, dependencias y pruebas afectados.
4. Evaluar el impacto en los contratos e interfaces existentes.
5. Identificar la documentación que debe actualizarse.

Después del cambio:

6. Actualizar los imports y las referencias afectadas.
7. Ejecutar las pruebas relevantes.
8. Comprobar que no se han introducido dependencias circulares ni responsabilidades duplicadas.
9. Actualizar la documentación afectada en la misma tarea.
10. Registrar las decisiones arquitectónicas cuando corresponda.

No reorganizar partes del backend que no sean necesarias para completar la tarea.

Si el cambio altera la arquitectura general o sus límites de responsabilidad, justificarlo y actualizar los documentos de arquitectura pertinentes.

En un proyecto existente con una arquitectura incompatible con esta skill, no ejecutar cambios estructurales para adaptarlo automáticamente. Una migración debe ser una tarea independiente y contar con autorización explícita.

## 8. Documentación y consistencia

La documentación debe describir el comportamiento real y verificado del sistema.

Antes de modificar un módulo, consultar su documentación cuando exista. Después de implementar el cambio, actualizar los documentos afectados si la modificación altera la información que describen.

Según corresponda, revisar:

- `docs/architecture/backend-architecture.md`
- `docs/architecture/module-responsibilities.md`
- `docs/architecture/architecture-decisions.md`
- `docs/modules/<modulo>.md`
- `docs/integrations/`
- `docs/development/conventions.md`

También se deberán actualizar `.env.example`, las migraciones y las pruebas cuando el cambio lo requiera.

En un proyecto nuevo, crear los documentos arquitectónicos definidos para el proyecto cuando corresponda, sin asumir que ya existen.

No crear un documento por cada función. Mantener la documentación proporcional a la responsabilidad y complejidad del componente.

La documentación debe actualizarse dentro de la misma tarea que modifica el código cuando cambie la información documentada.

Las reglas detalladas de documentación se complementan con la **Skill 04 — Documentación técnica del backend**.

## 9. Flujo de trabajo obligatorio

Antes de implementar una funcionalidad:

1. Leer esta skill y determinar si la arquitectura es aplicable al proyecto.
2. Inspeccionar la estructura real del repositorio.
3. Consultar las secciones relevantes de la documentación arquitectónica, si existe.
4. Revisar el módulo afectado y su documentación, cuando exista.
5. Buscar componentes, schemas, modelos, servicios, repositorios y configuraciones existentes.
6. Identificar las capas que realmente necesitan modificarse.
7. Elegir la solución más sencilla que respete las responsabilidades arquitectónicas.
8. Evitar archivos, carpetas, capas, dependencias y abstracciones innecesarias.

Durante la implementación:

9. Mantener los límites entre módulos y las convenciones aplicables.
10. Reutilizar los mecanismos centrales de configuración, persistencia, logging y gestión de errores.
11. Declarar los nuevos endpoints en el router del módulo correspondiente.
12. Comprobar que los routers de los módulos están incluidos en `api/routes.py` cuando corresponda.
13. Comprobar que `main.py` registra el enrutador principal.
14. Evitar cambios estructurales ajenos a la funcionalidad solicitada.

Antes de finalizar:

15. Revisar los imports y las dependencias afectadas.
16. Ejecutar las pruebas pertinentes y comunicar cualquier prueba que no haya podido verificarse.
17. Actualizar la documentación afectada dentro de la misma tarea.
18. Informar los archivos creados, modificados o eliminados y justificar las decisiones arquitectónicas relevantes.

Si el repositorio tiene una arquitectura incompatible, detener la adaptación estructural y advertirlo antes de realizar cambios.

## 10. Criterio de aceptación

El trabajo respeta esta skill cuando:

- Sigue la arquitectura aplicable y las convenciones existentes.
- Mantiene claras las responsabilidades de cada capa y módulo.
- Cada módulo que expone endpoints HTTP tiene un router propio.
- `api/routes.py` reúne los routers de los módulos.
- `main.py` registra el enrutador principal en la aplicación FastAPI.
- Los routers no concentran lógica de negocio ni consultas SQL.
- La organización interna de cada módulo responde a sus necesidades reales.
- No duplica reglas de negocio ni mecanismos transversales.
- No introduce archivos, directorios o abstracciones innecesarios.
- Mantiene justificadas las dependencias entre módulos.
- Conserva la separación entre las reglas de negocio y los canales de entrada.
- Reutiliza los componentes existentes cuando corresponde.
- Mantiene actualizadas las pruebas y la documentación afectadas.
- Comunica las limitaciones de verificación sin presentar suposiciones como hechos.
- No impone esta arquitectura a proyectos existentes incompatibles.

Si existe una contradicción entre esta skill, la documentación arquitectónica del proyecto y el código real, se deberá identificar la discrepancia y resolverla explícitamente. No se debe inventar una regla nueva para ocultar la contradicción.

La arquitectura documentada y el código real deben mantenerse coherentes. Los cambios que alteren responsabilidades, dependencias o decisiones arquitectónicas deben justificarse y documentarse cuando corresponda.