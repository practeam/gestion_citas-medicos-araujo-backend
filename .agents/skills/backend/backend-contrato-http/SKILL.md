---
name: backend-contrato-http
description: Skill 02 del proyecto backend (FastAPI + Pydantic). Define los contratos HTTP de los endpoints - rutas, métodos, parámetros de ruta y consulta, cuerpos de solicitud, schemas Pydantic de petición y respuesta, el envoltorio estándar de respuestas JSON (error, message, data.result, data.details, code), códigos de estado, errores de validación, paginación, documentación OpenAPI y excepciones para webhooks de proveedores externos. Úsala SIEMPRE que se vaya a crear, modificar o revisar un endpoint, un router de módulo, un schema de request o response, ApiResponse o ApiData, un código HTTP, un formato de error público o la documentación OpenAPI, aunque el usuario solo diga "agrega un endpoint", "crea el CRUD" o "devuelve este dato". Se complementa con backend-arquitectura (Skill 01), backend-logging-trazabilidad (Skill 03) y backend-documentacion (Skill 04).
---

# Skill 02: Contrato HTTP y convenciones de endpoints

## 1. Objetivo

Establecer las convenciones para definir, implementar y mantener los contratos HTTP del backend, garantizando que todos los endpoints tengan entradas y salidas explícitas, tipadas, validadas y consistentes.

Esta skill establece cómo deben definirse:

- Las rutas y los métodos HTTP.
- Los parámetros de ruta y consulta.
- Los cuerpos de las solicitudes.
- Los esquemas de petición y respuesta mediante Pydantic.
- La estructura estándar de las respuestas JSON.
- Los códigos de estado HTTP.
- Las respuestas de error y los errores de validación.
- Los contratos específicos de cada endpoint.
- La documentación del contrato mediante OpenAPI.

El objetivo es que cualquier consumidor de la API pueda conocer qué datos debe enviar, qué restricciones deben cumplir y qué estructura recibirá como respuesta, sin tener que inferir el contrato a partir de la implementación interna.

## 2. Alcance

Esta skill se limita al diseño y la implementación de la interfaz HTTP del backend.

No define la arquitectura general del proyecto, las reglas de negocio, la persistencia, el logging, la configuración de la aplicación ni las convenciones generales de documentación.

Cuando sea necesario consultar esos aspectos, se utilizarán las skills correspondientes:

- **Skill 01 — Arquitectura y diseño del backend:** organización del proyecto, composición de rutas, responsabilidades de sus componentes, configuración central y reglas de persistencia.
- **Skill 03 — Logging, errores y trazabilidad:** registro y seguimiento interno de solicitudes y errores, y manejadores globales de excepciones.
- **Skill 04 — Documentación técnica del backend:** ubicación, mantenimiento y validación de la documentación del proyecto.

Esta skill sí define cómo se representan los errores en el contrato HTTP, pero no cómo se implementa su registro interno.

## 3. Principios del contrato HTTP

Todos los endpoints deben seguir estos principios.

### 3.1. Contratos explícitos

Cada endpoint debe declarar de forma clara qué datos recibe y qué datos devuelve.

No se deben utilizar estructuras ambiguas que obliguen al consumidor a deducir los campos disponibles a partir de la implementación.

### 3.2. Tipado estricto

Los datos de entrada y salida deben utilizar tipos explícitos mediante Pydantic y los mecanismos de tipado admitidos por el framework HTTP del proyecto.

Siempre que sea posible, se deben utilizar modelos específicos en lugar de estructuras genéricas como `dict[str, Any]`.

### 3.3. Validación

Los datos recibidos deben validarse de acuerdo con el contrato declarado antes de utilizarlos en la operación correspondiente.

La validación estructural no sustituye las reglas de negocio: que una solicitud cumpla el esquema no significa que la operación sea válida en el dominio.

### 3.4. Consistencia

Los endpoints deben compartir el mismo formato de respuesta, los mismos criterios para representar errores y convenciones uniformes para nombrar campos y parámetros.

Las excepciones deben estar justificadas por requisitos técnicos o contratos externos.

### 3.5. Separación entre contrato e implementación

El contrato HTTP describe la interfaz pública de la API. No debe depender directamente de la estructura interna de los modelos ORM, las tablas de la base de datos o los objetos internos de los servicios.

### 3.6. Compatibilidad

Los cambios en los contratos existentes deben considerar a los clientes que consumen la API.

No se deben modificar campos, tipos, rutas o códigos HTTP de forma incompatible sin evaluar el impacto y contar con la autorización correspondiente.

## 4. Uso obligatorio de Pydantic

### 4.1. Regla general

**Pydantic debe utilizarse para definir y validar los esquemas de petición y respuesta de los endpoints.**

Los modelos Pydantic deben expresar explícitamente:

- Los campos admitidos.
- El tipo de cada campo.
- Si un campo es obligatorio u opcional.
- Los valores predeterminados, cuando corresponda.
- Las restricciones de validación.
- Los tipos de los elementos de colecciones.
- La estructura de los objetos anidados.
- Los campos que pueden exponerse en las respuestas.

No se debe considerar que un endpoint tiene un contrato suficientemente definido solo porque recibe JSON o devuelve un objeto serializable.

### 4.2. Ejemplo de esquema de petición

```python
from pydantic import BaseModel, ConfigDict, Field


class AppointmentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: int = Field(gt=0)
    service_id: int = Field(gt=0)
    notes: str | None = Field(default=None, max_length=500)
```

Este esquema declara explícitamente:

- `customer_id` es obligatorio y debe ser un entero positivo.
- `service_id` es obligatorio y debe ser un entero positivo.
- `notes` es opcional y admite un máximo de 500 caracteres.
- Los campos adicionales no declarados se rechazan mediante `extra="forbid"`.

El rechazo de campos adicionales es una convención recomendada para los contratos de entrada cuando no exista una necesidad justificada de aceptar extensiones.

Los tipos, restricciones y campos del ejemplo son ilustrativos. Deben adaptarse a los requisitos reales de cada operación.

### 4.3. Campos obligatorios y opcionales

Debe distinguirse entre un campo opcional y un campo obligatorio que admite `None`.

```python
from pydantic import BaseModel


class ExampleRequest(BaseModel):
    required_value: str
    optional_value: str | None = None
    nullable_required_value: str | None
```

En este ejemplo:

- `required_value` es obligatorio y no admite `None`.
- `optional_value` puede omitirse y admite `None`.
- `nullable_required_value` es obligatorio, pero su valor puede ser `None`.

Esta distinción debe mantenerse al definir los contratos para evitar comportamientos inesperados entre clientes y servidores.

No se deben marcar campos como opcionales únicamente para facilitar la implementación si el caso de uso exige que estén presentes.

### 4.4. Restricciones de validación

Las restricciones deben declararse en el esquema siempre que sean propias de la estructura de los datos.

Según corresponda, se pueden utilizar:

- `Field(gt=0)` para valores numéricos que deben ser mayores que cero.
- `Field(ge=0)` para valores numéricos que pueden ser cero.
- `Field(min_length=..., max_length=...)` para cadenas y colecciones compatibles.
- `Field(pattern=...)` para formatos de texto que deban seguir una expresión regular.
- Tipos específicos, como `EmailStr`, cuando el formato de correo electrónico sea pertinente y la dependencia necesaria esté disponible.
- `Enum` para valores pertenecientes a un conjunto definido.
- Modelos anidados para objetos estructurados.
- Validadores de Pydantic cuando una validación necesite lógica adicional.

No se deben implementar validaciones personalizadas complejas si una declaración de tipo o una restricción estándar expresa adecuadamente la condición.

Los validadores deben utilizarse para validar los datos del contrato, no para introducir operaciones de persistencia o lógica de negocio dentro de los esquemas.

### 4.5. Tipos explícitos

Se deben preferir tipos concretos a tipos excesivamente generales.

Por ejemplo:

```python
from pydantic import BaseModel


class AppointmentItem(BaseModel):
    id: int
    status: str


class AppointmentListResponse(BaseModel):
    items: list[AppointmentItem]
    total: int
```

Es preferible declarar `list[AppointmentItem]` a utilizar `list[dict]`, porque el primero permite conocer y validar la estructura de cada elemento.

Cuando los valores pertenezcan a un conjunto limitado y estable, se debe considerar un tipo enumerado en lugar de una cadena sin restricciones.

### 4.6. Modelos anidados

Cuando una respuesta contenga objetos con estructura propia, deben definirse modelos Pydantic específicos.

No se deben representar objetos complejos mediante diccionarios genéricos si sus campos y tipos son conocidos.

Por ejemplo:

```python
from pydantic import BaseModel


class CustomerSummary(BaseModel):
    id: int
    name: str


class AppointmentDetail(BaseModel):
    id: int
    customer: CustomerSummary
    status: str
```

Este enfoque permite validar la estructura completa de la respuesta y mantener un contrato legible.

### 4.7. Validación de datos frente a reglas de negocio

Pydantic debe utilizarse para validar la estructura, los tipos y las restricciones declaradas en el contrato.

Las reglas que dependen del estado del sistema o del dominio deben resolverse en la capa correspondiente.

Por ejemplo:

- Que un identificador sea un entero positivo es una validación estructural.
- Que el identificador corresponda a un recurso existente requiere comprobar el estado del sistema.
- Que un usuario tenga permiso para modificar ese recurso es una regla de autorización.
- Que una operación esté permitida según el estado actual de una entidad es una regla de negocio.

No se deben introducir consultas a la base de datos ni dependencias de servicios dentro de los modelos Pydantic para resolver estas condiciones.

## 5. Separación entre modelos Pydantic y modelos ORM

Los modelos Pydantic y los modelos ORM cumplen responsabilidades distintas.

### 5.1. Modelos Pydantic

Definen los datos que entran y salen de la API.

Se utilizan para:

- Validar solicitudes.
- Declarar los campos de los contratos.
- Representar las respuestas.
- Controlar qué información se expone.
- Generar esquemas de API cuando el framework lo permite.

### 5.2. Modelos ORM

Representan las entidades y estructuras utilizadas para la persistencia.

Su definición y organización corresponden a las convenciones de persistencia del proyecto (Skill 01).

### 5.3. Reglas obligatorias

- No se deben exponer directamente los modelos ORM como contrato público de la API.
- No se deben utilizar los modelos ORM como sustituto de los esquemas de petición.
- No se deben devolver automáticamente todos los campos de una entidad persistida.
- Los esquemas de respuesta deben seleccionar explícitamente los datos que el cliente puede recibir.
- La transformación entre objetos internos y modelos de respuesta debe realizarse mediante el mecanismo adecuado al proyecto.

Cuando se utilice Pydantic con objetos ORM, se debe configurar la compatibilidad de lectura de atributos que corresponda a la versión instalada, por ejemplo, mediante `ConfigDict(from_attributes=True)` en Pydantic v2.

No se debe añadir esa configuración indiscriminadamente a todos los modelos: debe utilizarse cuando el esquema necesite validar o construir su representación a partir de objetos con atributos.

## 6. Organización de los esquemas y endpoints

Los endpoints y los esquemas Pydantic deben ubicarse según su responsabilidad y alcance dentro del backend.

La organización debe seguir la Skill 01: mantener una estructura sencilla, evitar duplicaciones y crear carpetas o archivos adicionales solo cuando aporten un beneficio real.

En proyectos nuevos que adopten esta arquitectura, se utilizará la siguiente convención:

- Los routers HTTP pertenecen al módulo funcional que implementa los endpoints.
- `src/app/api/routes.py` reúne los routers de los módulos.
- `src/app/main.py` registra el enrutador principal en la aplicación FastAPI.
- Los esquemas generales reutilizables pertenecen a `src/app/shared/schemas/`.
- Los esquemas específicos de un dominio pertenecen al módulo correspondiente.

### 6.1. Esquemas generales compartidos

La carpeta `src/app/shared/schemas/` está destinada a los esquemas y contratos de datos genéricos que puedan reutilizarse en distintas partes del backend.

Puede contener, por ejemplo:

- El envoltorio genérico de respuestas HTTP, como `ApiResponse` y `ApiData`.
- Estructuras comunes de metadatos de respuesta, cuando corresponda.
- Otros esquemas Pydantic verdaderamente compartidos por distintos módulos.

Ejemplo:

```
src/app/shared/
└── schemas/
    └── api_response.py
```

Los nombres y archivos concretos dependerán de las necesidades reales del proyecto. No es obligatorio crear todos los archivos del ejemplo.

Los esquemas compartidos no deben contener modelos específicos de un dominio funcional. Su propósito es evitar que cada módulo defina por separado contratos generales que deberían mantener una estructura común.

### 6.2. Esquemas específicos de los módulos

Los esquemas Pydantic relacionados exclusivamente con un módulo deben permanecer dentro de ese módulo.

Cuando el módulo tenga varios esquemas o la convención del proyecto lo establezca, se agruparán en una carpeta `schemas/`.

Por ejemplo:

```
src/app/modules/appointments/
├── appointment_router.py
└── schemas/
    ├── appointment_request.py
    └── appointment_response.py
```

Responsabilidades:

- `appointment_request.py`: esquemas de entrada utilizados por los endpoints del módulo, como los datos necesarios para crear o actualizar una cita.
- `appointment_response.py`: esquemas que representan los datos específicos de las citas que se devuelven al cliente.

Se aplicará la misma convención a otros módulos, utilizando nombres coherentes con su dominio, como `user_request.py`, `user_response.py`, `auth_request.py` o `auth_response.py`.

Si un módulo es pequeño y tiene pocos esquemas, estos pueden residir directamente en el directorio del módulo, siempre que se mantenga una organización clara y coherente.

No se debe reorganizar un módulo existente únicamente para introducir una carpeta `schemas/`.

### 6.3. Routers de los módulos

Por defecto, cada módulo que exponga endpoints HTTP debe declarar su router en un archivo situado directamente dentro del módulo, utilizando el nombre `<entidad>_router.py`, donde `<entidad>` es el nombre de la entidad del módulo en singular, según la convención de nombres de la Skill 01 (por ejemplo, `appointment_router.py` en el módulo `appointments/`).

Ejemplo:

```
src/app/modules/
├── appointments/
│   └── appointment_router.py
├── users/
│   └── user_router.py
└── auth/
    └── auth_router.py
```

Cada router es responsable de declarar las rutas HTTP de su módulo y delegar las operaciones en los servicios o casos de uso correspondientes.

No debe reunir los endpoints de otros módulos ni implementar la composición general de la API.

No se debe crear una carpeta `api/` dentro de cada módulo por defecto. Si el módulo crece y necesita una organización más específica, se podrá introducir una estructura interna como `modules/appointments/api/`, siempre que se justifique por una necesidad real y se mantenga una única convención organizativa.

### 6.4. Enrutador principal de la API

El archivo `src/app/api/routes.py` es el punto central de composición de rutas HTTP.

Su responsabilidad es importar e incluir los routers de los módulos funcionales mediante un `APIRouter` principal.

Ejemplo conceptual:

```python
from fastapi import APIRouter

from app.modules.appointments.appointment_router import (
    router as appointments_router,
)
from app.modules.auth.auth_router import router as auth_router
from app.modules.users.user_router import router as users_router

api_router = APIRouter()

api_router.include_router(
    auth_router,
    prefix="/auth",
    tags=["Auth"],
)
api_router.include_router(
    users_router,
    prefix="/users",
    tags=["Users"],
)
api_router.include_router(
    appointments_router,
    prefix="/appointments",
    tags=["Appointments"],
)
```

Los nombres de los routers, los prefijos y las etiquetas son ilustrativos y deben corresponder a la implementación real del proyecto.

El enrutador principal puede definir prefijos y etiquetas comunes, pero no debe contener reglas de negocio ni consultas de persistencia.

No se deben declarar nuevamente en `api/routes.py` los endpoints que ya pertenecen a los routers de los módulos.

### 6.5. Registro de rutas en `main.py`

El archivo `src/app/main.py` crea la aplicación FastAPI y registra el enrutador principal.

Ejemplo conceptual:

```python
from fastapi import FastAPI

from app.api.routes import api_router

app = FastAPI()

app.include_router(api_router, prefix="/api/v1")
```

El prefijo `/api/v1` es ilustrativo y debe adaptarse a las convenciones del proyecto.

`main.py` también puede registrar los manejadores globales de excepciones, el middleware y los mecanismos de inicialización que correspondan.

No debe convertirse en el lugar donde se declaran individualmente todas las rutas de los módulos ni debe duplicar la composición que corresponde a `api/routes.py`.

La composición seguirá este flujo:

```
main.py
   │
   └── api/routes.py
          │
          ├── modules/auth/auth_router.py
          ├── modules/users/user_router.py
          └── modules/appointments/appointment_router.py
```

**Regla obligatoria:** router del módulo → enrutador principal en `api/routes.py` → aplicación FastAPI en `main.py`.

Esta regla aplica a los proyectos nuevos que adopten la arquitectura de la Skill 01. En proyectos existentes, se respetará una organización diferente cuando sea válida y compatible con las convenciones del proyecto.

### 6.6. Ejemplo de organización conjunta

La siguiente estructura muestra cómo conviven los esquemas compartidos, los esquemas específicos de un módulo y los routers:

```
src/app/
├── main.py
│
├── api/
│   ├── routes.py
│   └── middleware/
│       └── request_logging_middleware.py
│
├── shared/
│   └── schemas/
│       └── api_response.py
│
└── modules/
    ├── appointments/
    │   ├── appointment_router.py
    │   └── schemas/
    │       ├── appointment_request.py
    │       └── appointment_response.py
    │
    ├── users/
    │   ├── user_router.py
    │   └── schemas/
    │       ├── user_request.py
    │       └── user_response.py
    │
    └── auth/
        └── auth_router.py
```

Este árbol es ilustrativo. Los archivos de los módulos pueden variar según las funcionalidades implementadas, y no deben crearse archivos vacíos para reproducir el ejemplo.

### 6.7. Uso del contrato HTTP compartido

Cuando el proyecto establece un envoltorio común para las respuestas HTTP, los endpoints deben reutilizar el esquema genérico compartido definido para ese contrato, en lugar de implementar envoltorios independientes en cada módulo.

Por ejemplo, si `shared/schemas/api_response.py` define `ApiResponse[T]` y el módulo de citas define `AppointmentResponse`, el endpoint debe declarar el modelo de respuesta correspondiente al envoltorio y al tipo de resultado, como `ApiResponse[AppointmentResponse]`, cuando ese sea el modelo que realmente devuelve.

El esquema compartido define la estructura general de la respuesta; el esquema del módulo define el contenido específico de `data.result`. Ambos cumplen funciones distintas y complementarias.

La declaración `response_model` no garantiza por sí sola que las excepciones generadas por FastAPI o por los manejadores centrales utilicen el mismo envoltorio. Las respuestas de error deben configurarse y documentarse explícitamente cuando corresponda.

### 6.8. Criterios de ubicación y compatibilidad

Al crear o modificar endpoints y esquemas:

1. Revisar primero la estructura real del proyecto y los esquemas que ya existen.
2. Colocar en `shared/schemas/` únicamente los contratos generales que se reutilicen entre módulos.
3. Mantener en el módulo los esquemas propios de su dominio, agrupándolos en `schemas/` cuando convenga.
4. Mantener inicialmente el router directamente dentro de su módulo.
5. Reunir los routers funcionales en `api/routes.py` en los proyectos nuevos que adopten esta arquitectura.
6. Registrar el enrutador principal en `main.py`.
7. Crear carpetas o subdivisiones adicionales solo cuando la complejidad lo justifique.
8. Evitar duplicar contratos compartidos o crear abstracciones genéricas sin una necesidad concreta.
9. En proyectos existentes, respetar las convenciones compatibles que ya estén establecidas, sin reorganizar archivos innecesariamente para ajustarlos literalmente a estos ejemplos.

La Skill 01 define los principios y la estructura general del backend; esta skill concreta cómo organizar la interfaz HTTP dentro de esa arquitectura.

## 7. Convenciones para endpoints

### 7.1. Definición explícita

Cada endpoint debe declarar, mediante los mecanismos del framework utilizado, los elementos que correspondan:

- Método HTTP.
- Ruta.
- Parámetros de entrada.
- Esquema del cuerpo de la solicitud.
- Esquema de respuesta.
- Códigos de estado HTTP.
- Dependencias HTTP necesarias.

El contrato debe poder inspeccionarse sin tener que leer toda la lógica interna del endpoint.

### 7.2. Métodos HTTP

Se deben utilizar los métodos según su semántica.

| Método | Uso habitual |
|---|---|
| `GET` | Consultar recursos sin producir cambios de estado de negocio. |
| `POST` | Crear recursos o ejecutar operaciones que no encajen adecuadamente en otro método. |
| `PUT` | Sustituir un recurso o representación conforme al contrato definido. |
| `PATCH` | Modificar parcialmente un recurso. |
| `DELETE` | Solicitar la eliminación de un recurso cuando esté permitida. |

La elección debe considerar la semántica HTTP, la idempotencia y los efectos de la operación.

No se deben utilizar métodos HTTP solo por comodidad.

### 7.3. Rutas

Las rutas deben ser claras, consistentes y relacionadas con los recursos del dominio.

Ejemplo ilustrativo:

```
GET    /appointments
GET    /appointments/{appointment_id}
POST   /appointments
PATCH  /appointments/{appointment_id}
DELETE /appointments/{appointment_id}
```

Se recomienda:

- Utilizar sustantivos para identificar recursos.
- Mantener una convención uniforme para singular, plural y anidamiento.
- Evitar abreviaturas ambiguas.
- No exponer detalles internos de implementación.
- Respetar las convenciones existentes del proyecto.

No se deben imponer estas rutas literalmente si el proyecto ya tiene una convención diferente y válida.

Los prefijos de la API, como `/api/v1`, pueden establecerse en el punto de composición correspondiente, evitando repetirlos innecesariamente en cada módulo.

### 7.4. Parámetros de ruta

Los parámetros de ruta identifican los recursos o segmentos variables de una ruta.

Deben tener tipos explícitos y validarse según el formato esperado.

Ejemplo conceptual:

```
appointment_id: int
```

No se debe aceptar un identificador como una cadena sin restricciones si el contrato establece que debe ser numérico.

### 7.5. Parámetros de consulta

Los parámetros de consulta deben declararse explícitamente con su tipo, obligatoriedad, valor predeterminado y restricciones.

Ejemplo:

```python
from pydantic import BaseModel, Field


class AppointmentQueryParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    status: str | None = None
```

Este ejemplo ilustra una posible convención de paginación; no significa que todos los proyectos deban adoptar estos valores.

Si el proyecto ya tiene una convención para paginación, filtros u ordenamiento, debe mantenerse.

El modo de vincular estos parámetros a una solicitud HTTP debe ajustarse a las capacidades de la versión de FastAPI instalada. No se debe asumir que cualquier modelo Pydantic se interpreta automáticamente como parámetros de consulta sin configurar su vinculación correspondiente.

### 7.6. Cuerpo de la solicitud

Cuando un endpoint recibe un cuerpo JSON, debe utilizar un esquema Pydantic que defina explícitamente los campos admitidos.

No se debe recibir un diccionario genérico y dejar que cada endpoint interprete manualmente su contenido sin un motivo justificado.

El esquema debe reflejar el propósito de la operación y no incluir campos que el cliente no deba controlar.

## 8. Contrato estándar de respuestas HTTP

Esta sección es la **única fuente de verdad** del formato público de las respuestas. Las Skills 01, 03 y 04 no definen formatos alternativos.

### 8.1. Estructura obligatoria

Las respuestas JSON de los endpoints internos de la API deben seguir el siguiente contrato común, salvo las excepciones justificadas en esta skill:

```json
{
  "error": false,
  "message": "Operación realizada correctamente",
  "data": {
    "result": {},
    "details": null
  },
  "code": 200
}
```

Los campos son:

| Campo | Tipo | Responsabilidad |
|---|---|---|
| `error` | `bool` | Indica si la operación terminó en error. |
| `message` | `str` | Describe brevemente el resultado. |
| `data` | Objeto tipado | Contiene el resultado y la información complementaria. |
| `data.result` | Tipo definido por operación | Contiene el resultado principal o `null` cuando el contrato lo permita. |
| `data.details` | Opcional | Contiene información complementaria cuando sea necesaria. |
| `code` | `int` | Coincide con el estado HTTP real de la respuesta. |

No se deben reemplazar estos campos por nombres alternativos como `success`, `status`, `payload` o `metadata` sin una modificación explícita del contrato.

`details` puede omitirse cuando no exista información complementaria. El ejemplo lo incluye como `null` únicamente para ilustrar su carácter opcional.

### 8.2. Modelar la respuesta común con Pydantic

El contrato común debe representarse mediante modelos Pydantic explícitos.

Una implementación sencilla con Pydantic v2 utiliza un modelo genérico para que el tipo de `result` corresponda al resultado real de cada endpoint.

```python
from typing import Generic, TypeVar

from pydantic import BaseModel


T = TypeVar("T")


class ApiData(BaseModel, Generic[T]):
    result: T | None
    details: dict[str, object] | None = None


class ApiResponse(BaseModel, Generic[T]):
    error: bool
    message: str
    data: ApiData[T]
    code: int
```

En esta implementación, `result` admite `None` porque el contrato común permite representar determinadas respuestas de error con `"result": null`.

**Esta posibilidad de usar `null` no significa que los resultados exitosos puedan ser nulos indiscriminadamente.** Cada endpoint debe definir y verificar el comportamiento que le corresponde.

Por ejemplo, si un endpoint de consulta exitosa siempre debe devolver una cita, su lógica y sus pruebas deben garantizar que `result` contenga la cita. Si una operación admite legítimamente un resultado nulo, esa posibilidad debe formar parte de su contrato.

La alternativa de definir modelos distintos para éxito y error puede ofrecer un tipado más estricto, pero requiere una organización adicional y una estrategia explícita para mantener el envoltorio común. No debe introducirse automáticamente si el proyecto ha elegido el modelo genérico anterior como convención.

No se debe recurrir a `Any` o a diccionarios sin restricciones como solución predeterminada cuando el tipo del resultado sea conocido.

### 8.3. Estructura tipada del resultado

Cuando el resultado tenga una estructura conocida, debe utilizarse un modelo específico.

Ejemplo:

```python
from pydantic import BaseModel


class AppointmentResponse(BaseModel):
    id: int
    status: str
```

El contrato de una operación puede utilizar `AppointmentResponse` como tipo de `result`.

La respuesta JSON resultante mantendrá el envoltorio común, pero los campos internos de `result` estarán definidos explícitamente.

### 8.4. Respuesta exitosa

Ejemplo:

```json
{
  "error": false,
  "message": "Cita obtenida correctamente",
  "data": {
    "result": {
      "id": 123,
      "status": "confirmed"
    }
  },
  "code": 200
}
```

El modelo Pydantic utilizado para `result` debe declarar los campos `id` y `status` con sus tipos correspondientes.

En una respuesta exitosa de esta clase, `result` no debe ser `null`.

### 8.5. Respuesta de error

Ejemplo:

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

Este ejemplo es coherente con el modelo `ApiData` definido en la sección 8.2, que permite que `result` sea nulo.

Cuando se utilice esta representación, los manejadores de excepciones y las respuestas construidas por la aplicación deben respetar la misma estructura.

Si un proveedor externo exige un formato de error diferente, se aplicará la excepción delimitada en la sección 13.

No se debe afirmar que `response_model=ApiResponse[AppointmentResponse]` garantiza automáticamente que los errores tengan ese envoltorio. FastAPI puede generar respuestas de error mediante excepciones y manejadores independientes del modelo de respuesta declarado para el endpoint.

Por tanto, los códigos y esquemas de error deben declararse en OpenAPI cuando corresponda, y la implementación de los manejadores debe seguir la Skill 03.

### 8.6. Campo `details`

El campo `details` es opcional y solo debe utilizarse cuando exista información complementaria útil.

Su contenido debe estar tipado cuando se conozca su estructura.

El tipo `dict[str, object] | None` del ejemplo es un compromiso práctico para metadatos variados, no una recomendación para representar cualquier resultado de negocio.

No se debe convertir `details` en un contenedor arbitrario de datos internos ni utilizarlo para evitar definir el contrato real de la respuesta.

Si distintos endpoints necesitan estructuras de detalles diferentes y conocidas, deben declararse modelos específicos o tipos adecuados.

### 8.7. Ausencia de resultados

La ausencia de resultados debe representarse de forma explícita.

Por ejemplo:

- Una consulta de lista sin coincidencias puede devolver una colección vacía.
- Una consulta de un recurso inexistente puede producir un error `404`.
- Una operación que admita legítimamente un resultado nulo puede devolver `result: null` si su contrato así lo establece.

No se deben tratar estos casos como equivalentes.

El tipo de `result` y la lógica del endpoint deben reflejar el resultado real de la operación.

## 9. Códigos de estado HTTP

El campo `code` debe coincidir exactamente con el código de estado HTTP enviado al cliente cuando se utiliza el envoltorio común.

| Código | Uso habitual |
|---|---|
| `200 OK` | Operación exitosa con respuesta JSON. |
| `201 Created` | Recurso creado correctamente. |
| `202 Accepted` | Solicitud aceptada para procesamiento posterior. |
| `204 No Content` | Operación exitosa sin cuerpo de respuesta. |
| `400 Bad Request` | Solicitud incorrecta. |
| `401 Unauthorized` | Falta autenticación válida. |
| `403 Forbidden` | El solicitante no tiene permiso para realizar la operación. |
| `404 Not Found` | Recurso o endpoint no encontrado. |
| `409 Conflict` | Conflicto con el estado actual del recurso. |
| `422 Unprocessable Content` | Solicitud que no supera la validación, según la convención del framework y el proyecto. |
| `429 Too Many Requests` | Se ha excedido un límite de solicitudes. |
| `500 Internal Server Error` | Error interno inesperado. |
| `502 Bad Gateway` | Respuesta inválida de un servicio ascendente cuando corresponda. |
| `503 Service Unavailable` | Servicio temporalmente no disponible. |
| `504 Gateway Timeout` | Tiempo de espera agotado al esperar a un servicio ascendente. |

No es necesario utilizar todos estos códigos. Deben elegirse según el resultado real de cada operación.

### 9.1. Reglas obligatorias

- No devolver `200` cuando la operación haya fallado.
- No utilizar `500` para todos los errores.
- No utilizar `201` si no se ha creado un recurso.
- No utilizar `202` para afirmar que una operación asíncrona ya terminó.
- No utilizar `204` si se necesita devolver el envoltorio JSON.
- No devolver un código HTTP y un campo `code` diferentes cuando se utilice el envoltorio común.
- No elegir códigos de estado solo para evitar definir una respuesta de error adecuada.

### 9.2. Excepción de `204 No Content`

El estado `204` no permite devolver el envoltorio JSON.

Por tanto, si el contrato común exige una respuesta JSON, se debe utilizar un estado compatible con un cuerpo, normalmente `200`.

Solo se debe utilizar `204` cuando la operación y el contrato del endpoint establezcan expresamente que no debe devolverse contenido.

No se debe intentar incluir `error`, `message`, `data` o `code` en el cuerpo de una respuesta `204`.

## 10. Errores de validación y respuestas fallidas

### 10.1. Errores de validación

Cuando los datos de una solicitud no cumplen el esquema Pydantic, la API debe responder con el código HTTP establecido por el framework y la convención del proyecto.

En FastAPI, los errores de validación de solicitudes suelen utilizar `422`. Si se adopta el envoltorio común, la respuesta pública debe adaptarse a ese contrato.

El formato interno de las excepciones de Pydantic o FastAPI no debe exponerse automáticamente al cliente sin adaptación.

Los errores de validación pueden incluir detalles como:

- El campo afectado.
- El tipo de validación que falló.
- Un mensaje comprensible.
- La ubicación del dato incorrecto, cuando corresponda.

Estos detalles deben representarse de forma consistente y sin revelar información sensible.

Si el contrato requiere un formato común para los detalles de validación, se debe definir un esquema explícito para ellos.

### 10.2. Errores de negocio

Los errores que se producen cuando una operación no puede completarse por una condición del dominio deben representarse mediante el código HTTP y el formato de respuesta adecuados.

No se deben confundir las restricciones del esquema con las reglas de negocio.

Por ejemplo, un identificador puede ser un entero positivo válido según Pydantic, pero corresponder a un recurso inexistente. El primer caso es una cuestión de validación estructural; el segundo requiere comprobar el estado del sistema.

### 10.3. Errores inesperados

Los errores inesperados deben producir una respuesta segura y consistente.

No se debe devolver al cliente el contenido bruto de una excepción, una traza completa o detalles internos de infraestructura.

La respuesta pública debe comunicar que la operación falló sin exponer información interna.

El registro y diagnóstico interno de estos errores quedan fuera del alcance de esta skill y corresponden a la Skill 03.

### 10.4. Consistencia del envoltorio

Los errores no deben introducir formatos JSON completamente diferentes en cada endpoint.

Cuando el contrato común sea aplicable, tanto las respuestas exitosas como las fallidas deben conservar su estructura estándar.

La implementación debe garantizar que los manejadores de excepciones, los errores de validación y las respuestas construidas explícitamente respeten el contrato común.

Las excepciones deben estar justificadas por un contrato externo, una limitación técnica o una decisión explícita del proyecto.

## 11. Contratos de listas, filtros y paginación

Cuando un endpoint devuelve colecciones, sus elementos y metadatos deben estar definidos explícitamente.

Ejemplo:

```python
from pydantic import BaseModel, Field


class AppointmentItem(BaseModel):
    id: int
    status: str


class AppointmentListResult(BaseModel):
    items: list[AppointmentItem]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
```

Este ejemplo representa una posible estructura interna de `data.result`. No establece que todos los proyectos deban utilizar estos nombres.

Si el proyecto ya tiene una convención de paginación, debe respetarse.

Si no existe, se debe definir una convención explícita antes de implementarla en múltiples endpoints (los componentes reutilizables de paginación se ubican en `shared/pagination/` según la Skill 01, cuando exista la necesidad).

Los contratos deben especificar, cuando corresponda:

- Los parámetros de paginación.
- Los valores predeterminados.
- Los límites admitidos.
- Los campos de filtro.
- Los criterios de ordenamiento permitidos.
- La estructura de la colección.
- Los metadatos de paginación.

Los filtros y parámetros de ordenamiento deben tener tipos explícitos y restringirse a los valores admitidos por el endpoint.

No se deben aceptar criterios arbitrarios que permitan al cliente introducir expresiones internas de consulta.

## 12. Documentación del contrato mediante esquemas

Los contratos Pydantic deben permitir conocer la estructura de las solicitudes y respuestas.

Cuando el framework genere documentación OpenAPI a partir de las declaraciones de los endpoints y sus modelos, se deben declarar los esquemas y códigos de respuesta necesarios para que dicha documentación represente el comportamiento real.

Cada endpoint debe describir, según corresponda:

- El método y la ruta.
- Los parámetros de entrada.
- El cuerpo de la solicitud.
- El esquema de respuesta exitosa.
- Los códigos HTTP posibles.
- Las respuestas de error.
- Los campos obligatorios y opcionales.
- Las restricciones relevantes.

No se debe documentar un esquema genérico si el endpoint devuelve una estructura conocida y específica.

Tampoco se debe declarar un esquema de respuesta que contradiga la estructura que realmente devuelve el endpoint.

Cuando el envoltorio común se aplique a los errores, sus esquemas deben declararse explícitamente en las respuestas OpenAPI correspondientes. Declarar un `response_model` para el resultado exitoso no documenta automáticamente todas las respuestas de error.

La actualización general de documentos del proyecto pertenece a la Skill 04. Esta sección se limita a garantizar que el contrato HTTP sea explícito y pueda documentarse correctamente.

## 13. Compatibilidad con integraciones externas

Algunos endpoints pueden recibir webhooks o implementar contratos exigidos por proveedores externos.

Antes de aplicar el envoltorio estándar, se debe comprobar si el proveedor exige una estructura de respuesta o un código HTTP específico.

Cuando exista un contrato externo obligatorio:

- Se debe respetar el formato requerido por el proveedor.
- No se debe modificar la respuesta para imponer artificialmente el contrato interno.
- La excepción debe estar delimitada al endpoint o integración correspondiente.
- No se debe utilizar esa excepción como justificación para introducir formatos inconsistentes en el resto de la API.
- Se debe documentar la excepción cuando afecte al contrato público (en `docs/integrations/`, según la Skill 04).

El contrato externo debe ser explícito y no debe confundirse con el contrato estándar de los endpoints internos.

## 14. Procedimiento para crear o modificar un endpoint

### Paso 1. Inspeccionar el contrato existente

Antes de implementar, revisar las rutas, los métodos HTTP, los modelos Pydantic y las respuestas existentes del módulo.

Identificar las convenciones reales del proyecto y las posibles incompatibilidades.

### Paso 2. Definir la solicitud

Determinar qué datos necesita la operación y declarar un esquema Pydantic con:

- Tipos explícitos.
- Campos obligatorios y opcionales.
- Restricciones.
- Valores predeterminados cuando correspondan.
- Modelos anidados cuando sean necesarios.

No se debe comenzar con un diccionario genérico si se conoce la estructura de la solicitud.

### Paso 3. Definir el resultado

Determinar qué información debe recibir el consumidor y declarar un modelo Pydantic específico para el resultado.

No se deben exponer automáticamente todos los campos de los objetos internos.

### Paso 4. Definir el contrato de respuesta

Aplicar el envoltorio común y tipar explícitamente el contenido de `data.result`.

Definir `data.details` únicamente cuando aporte valor y especificar su estructura cuando sea conocida.

Determinar si `result` puede ser nulo para esa operación y mantener coherencia entre el modelo, la lógica y las pruebas.

### Paso 5. Definir los códigos HTTP

Establecer los estados posibles según los resultados de la operación.

Comprobar que el campo `code` coincide con el estado HTTP real cuando se utilice el envoltorio común.

### Paso 6. Declarar el endpoint

Utilizar los mecanismos del framework para declarar la ruta, el método, los parámetros, el esquema de entrada y el esquema de salida.

El endpoint debe residir en el router de su módulo, siguiendo la convención de la Skill 01.

### Paso 7. Verificar la composición de rutas

En proyectos nuevos que adopten esta arquitectura:

1. Declarar el endpoint en el router del módulo.
2. Comprobar que el router del módulo se incluye en `src/app/api/routes.py`.
3. Comprobar que `src/app/main.py` registra el enrutador principal.

No se deben registrar los mismos endpoints dos veces.

### Paso 8. Verificar los errores

Comprobar que los errores de validación, los errores de negocio y los errores inesperados respetan el formato público establecido cuando corresponda.

Verificar también que los esquemas de error estén documentados en OpenAPI.

La implementación de los mecanismos centrales de manejo y registro de errores se rige por la Skill 03.

### Paso 9. Verificar el comportamiento

Comprobar que los datos recibidos se validan, que la respuesta coincide con el esquema declarado y que los errores mantienen el formato previsto.

Cuando se modifique un endpoint existente, comprobar también la compatibilidad con los consumidores.

Si el endpoint o su comportamiento cambian, actualizar la documentación del módulo afectado según la Skill 04.

## 15. Reglas para proyectos existentes

Esta skill debe aplicarse respetando la implementación y los contratos existentes.

Antes de cambiar un endpoint, la IA debe identificar:

- Qué esquema de entrada utiliza.
- Qué esquema de respuesta declara.
- Qué estructura JSON devuelve realmente.
- Qué códigos HTTP utiliza.
- Qué consumidores pueden depender del contrato actual.
- Si existen excepciones justificadas por integraciones externas.
- Cómo están organizados los routers y cómo se registran en la aplicación.

Si un endpoint no utiliza Pydantic o tiene un contrato ambiguo, no se debe modificar automáticamente toda la API.

Se debe delimitar el cambio, evaluar su impacto y proponer una adaptación coherente con la arquitectura y las convenciones del proyecto.

Si el cambio puede romper clientes existentes, se debe señalar el riesgo antes de realizarlo.

No se deben renombrar campos públicos, modificar tipos, cambiar rutas ni alterar códigos HTTP de manera amplia sin una decisión explícita.

La convención de routers de esta skill no autoriza por sí sola a reorganizar la estructura de un proyecto existente.

## 16. Criterios de cumplimiento

Un endpoint cumple esta skill cuando:

- Su método y ruta están definidos explícitamente.
- Los parámetros tienen tipos y restricciones adecuados.
- El cuerpo de la solicitud utiliza un esquema Pydantic cuando corresponde.
- Los campos obligatorios y opcionales están claramente diferenciados.
- Las restricciones de validación están declaradas.
- Los resultados conocidos utilizan modelos Pydantic explícitos.
- Los modelos ORM no se exponen directamente como contrato público.
- La respuesta respeta el envoltorio común cuando corresponde.
- El contenido de `data.result` está tipado de acuerdo con el resultado real.
- El uso de `null` en `data.result` está permitido por el contrato de la operación.
- El campo `code` coincide con el estado HTTP real cuando se utiliza el envoltorio común.
- Los errores se representan de forma consistente y segura.
- Las respuestas de error están documentadas en OpenAPI cuando corresponde.
- Las excepciones a la convención común están justificadas.
- Los routers se organizan y registran de acuerdo con la arquitectura aplicable al proyecto.
- La documentación generada a partir de los esquemas refleja el contrato real.
- Los cambios no introducen incompatibilidades innecesarias.

Si existe una contradicción entre esta skill, la documentación arquitectónica del proyecto y el código real, se deberá identificar la discrepancia y resolverla explícitamente.

No se debe inventar una regla nueva para ocultar la contradicción. La implementación, el contrato HTTP y la documentación deben mantenerse coherentes.