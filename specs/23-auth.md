# SPEC — Implementación del módulo centralizado de autenticación JWT y autorización RBAC

## 1. Objetivo general

Implementar un nuevo módulo independiente de seguridad dentro del backend, encargado de centralizar la autenticación mediante JWT y la autorización mediante roles y permisos (RBAC).

Actualmente, el sistema ya dispone de los CRUD de roles y permisos, además de las relaciones necesarias en la base de datos.

La implementación debe aprovechar completamente esta estructura existente.

El objetivo es conseguir que:

1. El personal pueda autenticarse mediante correo electrónico y contraseña.
2. El backend genere y valide tokens JWT.
3. Cada solicitud protegida identifique al usuario autenticado.
4. Los permisos efectivos se obtengan mediante los roles asignados al trabajador.
5. Todos los endpoints privados estén protegidos.
6. Los demás módulos puedan proteger sus endpoints fácilmente importando y utilizando las dependencias del nuevo módulo de seguridad.
7. Exista un administrador inicial con acceso completo mediante su rol y sus permisos.
8. React pueda consumir la API utilizando JWT y consultar los permisos del usuario autenticado.

importante: leer las skills para saber como estructurar la arquitectura, como se definen los indpoints, la documentacion y los log, además entender la spect de role y permission

**Decisión arquitectónica fundamental:** toda la lógica de autenticación y autorización debe estar centralizada en un único módulo. No distribuir implementaciones independientes de JWT, consultas de permisos o validaciones de roles entre los demás módulos.

---

## 2. Arquitectura del módulo de seguridad

Crear un módulo independiente, siguiendo exactamente las convenciones y estructura arquitectónica que utiliza actualmente el backend.

Nombre conceptual:

`security` o `auth`.

La elección del nombre debe respetar las convenciones existentes.

Este módulo será responsable de:

- Autenticación.
- Generación de JWT.
- Validación de JWT.
- Identificación del usuario autenticado.
- Obtención de roles.
- Obtención de permisos efectivos.
- Verificación de permisos.
- Dependencias reutilizables para proteger endpoints.
- Inicialización del administrador.
- Sincronización de permisos del sistema.
- Gestión de errores de autenticación y autorización.

### 2.1. Centralización obligatoria

Los demás módulos no deben implementar:

- Generación de JWT.
- Decodificación de JWT.
- Validación de contraseñas.
- Consultas manuales para obtener permisos.
- Consultas manuales para obtener roles.
- Lógica de autorización.
- Comparaciones manuales de permisos.
- Excepciones especiales para administradores.

Toda esa responsabilidad pertenece al nuevo módulo.

Los módulos existentes solamente deben importar las funciones, clases o dependencias públicas proporcionadas por `security`.

### 2.2. Integración con los módulos existentes

La integración debe ser sencilla.

Ejemplo conceptual de utilización:

```python
from app.modules.security.dependencies import (
    get_current_user,
    require_permission
)
```

Protección de un endpoint:

```python
@router.post(
    "/patients",
    dependencies=[Depends(require_permission("patient.create"))]
)
def create_patient(...):
    ...
```

Otro ejemplo:

```python
@router.get(
    "/patients",
    dependencies=[Depends(require_permission("patient.read"))]
)
def list_patients(...):
    ...
```

La sintaxis es orientativa. Adaptarla al framework y a las convenciones reales del proyecto.

También debe proporcionarse una dependencia reutilizable para obtener el usuario autenticado cuando un endpoint necesite acceder a su información.

No duplicar lógica de autorización dentro de los controladores.

### 2.3. API pública del módulo

El módulo de seguridad debe exponer una interfaz sencilla y estable para los demás módulos.

Como mínimo:

- `get_current_user`: identifica y valida al usuario autenticado.
- `require_permission(permission_name)`: valida que el usuario tenga un permiso determinado.
- `require_any_permission(...)`: permite autorizar cuando el usuario posee al menos uno de los permisos indicados, si resulta necesario.
- `require_all_permissions(...)`: permite exigir varios permisos simultáneamente, si resulta necesario.

Estas funciones deben centralizar internamente toda la lógica de autenticación y autorización.

No implementar funcionalidades duplicadas si el proyecto ya dispone de abstracciones equivalentes.

---

## 3. Contexto de base de datos existente

La base de datos ya contiene las entidades necesarias para implementar RBAC.

### Entidades principales

- `person`
- `staff_member`
- `role`
- `permission`
- `staff_role`
- `role_permission`

### Relaciones

La autorización debe seguir esta cadena:

`person → staff_member → staff_role → role → role_permission → permission`

La contraseña se almacena mediante el campo existente:

`person.password_hash`

No crear una tabla de usuarios paralela.

No crear nuevas tablas de roles ni permisos.

No duplicar las relaciones existentes.

Antes de modificar cualquier modelo, comprobar si realmente existe una necesidad que no pueda resolverse con la estructura actual.

### Reglas de autenticación

Solo pueden iniciar sesión las personas que:

- Existan en la base de datos.
- Tengan una contraseña válida.
- Estén activas mediante `person.is_active`.
- Tengan un registro `staff_member`.
- Tengan el perfil laboral activo.
- Cumplan las condiciones de acceso definidas por el sistema.

Los pacientes sin perfil laboral no pueden autenticarse en el panel administrativo.

---

## 4. Bootstrap del administrador inicial

Implementar un proceso de inicialización que garantice la existencia de un usuario administrador inicial.

### Credenciales iniciales

- Email: `admin@amin.com`
- Contraseña: `admin123`

Estas credenciales son exclusivamente iniciales y deben tratarse como credenciales de desarrollo o instalación.

### 4.1. Creación del rol administrador

Garantizar la existencia del rol:

- Nombre: `admin`.
- Descripción: Administrador con acceso completo a las funcionalidades del sistema.
- Estado: activo.

Si ya existe, reutilizarlo.

No crear roles duplicados.

### 4.2. Creación de permisos

Garantizar que existan todos los permisos correspondientes a las entidades y operaciones reales del backend.

Ejemplos:

- `person.create`
- `person.read`
- `person.update`
- `person.delete`

- `patient.create`
- `patient.read`
- `patient.update`
- `patient.delete`

- `staff_member.create`
- `staff_member.read`
- `staff_member.update`
- `staff_member.delete`

- `role.create`
- `role.read`
- `role.update`
- `role.delete`

- `permission.create`
- `permission.read`
- `permission.update`
- `permission.delete`

- `appointment.create`
- `appointment.read`
- `appointment.update`
- `appointment.delete`

- `conversation.read`
- `conversation.assign`

- `message.read`
- `message.send`

La lista definitiva debe obtenerse después de revisar todos los módulos y sus operaciones reales.

No crear permisos para funcionalidades inexistentes.

### 4.3. Asignación de permisos al administrador

Asociar todos los permisos activos del sistema al rol `admin` mediante `role_permission`.

El administrador debe obtener acceso completo exclusivamente mediante esta relación.

No implementar excepciones como:

```python
if user.email == "admin@amin.com":
    return True
```

Tampoco implementar:

```python
if "admin" in user.roles:
    return True
```

El rol `admin` no debe saltarse la validación de permisos.

Su acceso completo se debe a que posee todos los permisos activos.

### 4.4. Creación del usuario administrador

Garantizar:

1. La creación o reutilización de `person`.
2. La generación del hash seguro de la contraseña.
3. La creación o reutilización de `staff_member`.
4. La asignación del rol `admin` mediante `staff_role`.

No establecer relaciones especiales entre el usuario y los permisos.

### 4.5. Idempotencia

El bootstrap debe poder ejecutarse repetidamente sin generar duplicados.

Debe garantizar:

- Existencia del administrador.
- Existencia del rol `admin`.
- Existencia de los permisos.
- Asociación de todos los permisos al rol administrador.
- Asociación del rol administrador al trabajador.

No modificar arbitrariamente las asignaciones de otros roles.

No sobrescribir contraseñas existentes en cada ejecución.

Si la contraseña inicial ya fue modificada, el bootstrap no debe restablecerla automáticamente.

---

## 5. Catálogo centralizado de permisos

Implementar un catálogo centralizado que represente las capacidades disponibles en el backend.

La convención de nombres será:

`<entity>.<action>`

Ejemplos:

- `patient.create`
- `patient.read`
- `patient.update`
- `patient.delete`

- `appointment.create`
- `appointment.read`
- `appointment.update`
- `appointment.cancel`

- `conversation.read`
- `conversation.assign`

- `message.read`
- `message.send`

### Reglas

1. Los permisos representan operaciones de negocio.
2. No crear un permiso diferente por cada URL.
3. Varios endpoints pueden compartir un permiso.
4. Las acciones deben responder a las operaciones reales de cada entidad.
5. Mantener nombres únicos.
6. No duplicar permisos existentes.
7. Mantener las descripciones de los permisos.
8. No eliminar automáticamente permisos históricos.
9. Los permisos deben poder administrarse mediante el CRUD existente.

### Sincronización

Implementar un mecanismo centralizado de sincronización.

Debe:

- Crear los permisos faltantes.
- Mantener los existentes.
- Actualizar descripciones cuando corresponda.
- Evitar duplicados.
- Asociar los nuevos permisos al rol `admin`.
- Respetar las asignaciones de los demás roles.

La sincronización debe ser idempotente y ejecutarse mediante el mecanismo de inicialización apropiado para la arquitectura actual.

---

## 6. Autenticación JWT

Implementar JWT dentro del nuevo módulo.

### 6.1. Login

Endpoint conceptual:

`POST /api/v1/auth/login`

Request:

```json
{
  "email": "admin@amin.com",
  "password": "admin123"
}
```

El proceso debe:

1. Buscar a la persona por correo electrónico.
2. Validar su contraseña.
3. Comprobar su estado.
4. Comprobar que tenga un `staff_member` activo.
5. Generar un JWT.
6. Obtener sus roles activos.
7. Obtener sus permisos efectivos.

La respuesta debe contener:

- `access_token`
- `token_type`
- Información básica del usuario.
- Roles.
- Permisos efectivos.

Nunca devolver el hash de la contraseña.

### 6.2. Claims del JWT

Utilizar claims estándar cuando corresponda:

- `sub`: identificador de la persona.
- `iat`: fecha de emisión.
- `exp`: fecha de expiración.

Puede incluirse el identificador del trabajador si resulta útil.

No incluir contraseñas ni información sensible.

No depender exclusivamente de los roles o permisos almacenados en el token para autorizar operaciones.

### 6.3. Configuración

Utilizar variables de entorno:

- `JWT_SECRET_KEY`
- `JWT_ALGORITHM`
- `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`

Usar una clave suficientemente robusta.

Validar firma, expiración y algoritmo.

No aceptar algoritmos arbitrarios indicados por el cliente.

### 6.4. Contraseñas

Utilizar Argon2id o un mecanismo seguro equivalente compatible con el proyecto.

Nunca almacenar contraseñas en texto plano.

Evitar revelar si el correo o la contraseña fueron incorrectos mediante mensajes que faciliten la enumeración de usuarios.

---

## 7. Endpoints del módulo de seguridad

Implementar como mínimo:

### `POST /api/v1/auth/login`

Autenticar al trabajador y devolver JWT.

Debe ser público.

### `GET /api/v1/auth/me`

Obtener el usuario autenticado.

Debe devolver:

- Identificador de persona.
- Identificador de trabajador.
- Nombre.
- Apellidos.
- Email.
- Roles activos.
- Permisos efectivos.

Debe requerir autenticación JWT.

### `POST /api/v1/auth/logout`

Implementar el cierre de sesión según la estrategia de tokens adoptada.

Para un JWT stateless, eliminar el token en el cliente cierra la sesión local, pero no invalida inmediatamente el token emitido.

Si se requiere revocación inmediata, justificar e implementar el mecanismo adicional correspondiente.

No agregar tablas innecesarias sin justificación.

---

## 8. Autorización centralizada RBAC

Implementar toda la lógica de autorización dentro del módulo de seguridad.

### 8.1. Obtención de permisos

En cada solicitud protegida:

1. Validar el JWT.
2. Identificar a la persona.
3. Comprobar que la persona esté activa.
4. Identificar su `staff_member`.
5. Comprobar que el trabajador esté activo.
6. Obtener sus roles activos.
7. Obtener los permisos activos asociados a dichos roles.
8. Eliminar duplicados.
9. Comprobar el permiso requerido.

Los permisos efectivos serán la unión de los permisos de todos los roles activos del trabajador.

### 8.2. Dependencia de autorización

Implementar una dependencia reutilizable conceptualmente equivalente a:

```python
require_permission("patient.create")
```

Esta dependencia debe encapsular toda la validación.

Los módulos consumidores no deben conocer los detalles de cómo se consultan las relaciones entre roles y permisos.

### 8.3. Comportamiento

| Situación | Respuesta |
|---|---|
| Sin JWT | 401 Unauthorized |
| JWT inválido | 401 Unauthorized |
| JWT expirado | 401 Unauthorized |
| Persona inactiva | 401 Unauthorized |
| Trabajador inactivo | 401 Unauthorized |
| Sin permiso requerido | 403 Forbidden |
| Rol inactivo | No concede permisos |
| Permiso inactivo | No concede autorización |

### 8.4. Cambios dinámicos

Los permisos deben obtenerse desde la base de datos o mediante una estrategia de caché con invalidación adecuada.

Si se elimina una asignación de rol o permiso, el cambio debe reflejarse en las siguientes solicitudes según la estrategia definida.

No esperar a que expire el JWT para aplicar cambios de autorización.

---

## 9. Protección integral de todos los endpoints existentes

Este requisito es obligatorio.

Antes de implementar, revisar todos los módulos, routers y endpoints existentes.

No asumir que basta con proteger algunos routers principales.

Se debe analizar individualmente cada endpoint.

### 9.1. Auditoría de endpoints

Identificar para cada endpoint:

- Módulo.
- Método HTTP.
- Ruta.
- Operación de negocio.
- Entidad involucrada.
- Permiso requerido.
- Si debe ser público o privado.

### 9.2. Cobertura obligatoria

Todos los endpoints funcionales privados deben exigir:

1. Autenticación JWT.
2. Autorización mediante RBAC.

No dejar endpoints protegidos solamente con JWT sin comprobar sus permisos, salvo una justificación documentada.

No dejar endpoints privados sin autenticación.

Los únicos endpoints públicos deben ser aquellos estrictamente necesarios y estar identificados explícitamente.

Por ejemplo:

- Login.
- Webhooks externos que necesiten acceso público, con su mecanismo de autenticación y validación propio.
- Otros endpoints públicos debidamente justificados.

No considerar los webhooks públicos como endpoints sin seguridad: deben utilizar la autenticación, firma o validación específica del proveedor correspondiente.

### 9.3. Reutilización de permisos

No crear permisos por URL.

Ejemplo:

| Método | Ruta | Permiso |
|---|---|---|
| GET | `/patients` | `patient.read` |
| GET | `/patients/{id}` | `patient.read` |
| POST | `/patients` | `patient.create` |
| PUT | `/patients/{id}` | `patient.update` |
| PATCH | `/patients/{id}` | `patient.update` |
| DELETE | `/patients/{id}` | `patient.delete` |

Aplicar el mismo criterio a todos los módulos.

Si una operación necesita una autorización diferente, definir un permiso específico de negocio.

### 9.4. No duplicar lógica

En los routers de los demás módulos únicamente debe utilizarse la interfaz pública del módulo de seguridad.

Ejemplo conceptual:

```python
@router.delete(
    "/patients/{patient_id}",
    dependencies=[Depends(require_permission("patient.delete"))]
)
def delete_patient(...):
    ...
```

No implementar manualmente consultas de roles o permisos en los servicios de pacientes, citas, personal u otros módulos.

### 9.5. Matriz de cobertura

Generar una matriz completa con todos los endpoints encontrados y su protección correspondiente.

La matriz debe permitir verificar:

- Que ningún endpoint privado quedó olvidado.
- Que cada endpoint tiene un permiso correcto.
- Que los endpoints públicos están justificados.
- Que los permisos están registrados en la base de datos.

**Criterio de aceptación: 100 % de los endpoints funcionales privados protegidos mediante JWT y RBAC.**

---

## 10. Integración con los CRUD existentes

Los CRUD de roles y permisos ya están implementados.

No volver a implementarlos.

La nueva seguridad debe consumir las entidades y relaciones existentes.

Los administradores deben poder:

- Consultar roles.
- Crear roles.
- Actualizar roles.
- Desactivar roles.
- Consultar permisos.
- Crear permisos cuando corresponda.
- Actualizar permisos.
- Desactivar permisos.
- Asociar permisos a roles.
- Asignar roles al personal.

Cada operación debe estar protegida por su permiso correspondiente.

Ejemplos:

- `role.create`
- `role.read`
- `role.update`
- `role.delete`
- `permission.create`
- `permission.read`
- `permission.update`
- `permission.delete`

No permitir modificaciones administrativas sin autorización.

---

## 11. Integración con React

La API debe quedar preparada para su consumo desde React.

El frontend debe poder:

1. Enviar credenciales al login.
2. Recibir el JWT.
3. Utilizar el token en las solicitudes HTTP.
4. Consultar `/auth/me`.
5. Obtener los roles y permisos efectivos.
6. Construir menús según los permisos.
7. Controlar la visibilidad de botones.
8. Restringir la navegación de rutas.

Formato de autenticación:

`Authorization: Bearer <access_token>`

El backend debe configurar CORS según los orígenes reales del frontend.

La autorización efectiva siempre debe realizarse en el backend.

No confiar en las restricciones visuales de React.

No implementar lógica de autorización duplicada en el frontend.

---

## 12. Organización arquitectónica

La implementación debe respetar la arquitectura real del proyecto.

El módulo de seguridad debe mantener separadas las responsabilidades:

- Routers: exponer los endpoints de autenticación.
- Schemas: validar entradas y salidas.
- Services: gestionar los casos de uso de autenticación.
- Repositories: consultar los datos necesarios, siguiendo las convenciones existentes.
- Dependencies o equivalente: proporcionar autenticación y autorización reutilizable.
- Configuración: gestionar JWT y parámetros de seguridad.
- Seeds o bootstrap: inicializar el administrador y los permisos.
- Tests: verificar autenticación y autorización.

Esta es una separación conceptual, no una orden para crear archivos con esos nombres si el proyecto tiene otra organización.

Los demás módulos deben depender de la interfaz pública de seguridad, evitando dependencias circulares.

No implementar una segunda lógica de autorización en cada módulo.

---

## 13. Revisión de arquitectura y uso de skills del proyecto

Antes de crear o modificar archivos, revisar las skills y documentación existentes del proyecto.

Especialmente cuando sea necesario:

- Comprender la arquitectura del backend.
- Crear nuevos módulos o archivos.
- Implementar modelos, schemas, servicios y routers.
- Realizar migraciones o seeds.
- Integrar el backend con React.
- Documentar endpoints.
- Implementar pruebas.
- Modificar la configuración del proyecto.

Utilizar las skills correspondientes antes de tomar decisiones arquitectónicas.

No asumir que se utiliza una estructura estándar de FastAPI si el proyecto ya tiene convenciones propias.

No introducir DTO si el proyecto utiliza schemas.

No crear archivos innecesarios.

No duplicar implementaciones existentes.

---

## 14. Pruebas obligatorias

Implementar pruebas unitarias y de integración para:

### Autenticación

- Login exitoso.
- Contraseña incorrecta.
- Usuario inexistente.
- Persona inactiva.
- Trabajador inexistente.
- Trabajador inactivo.
- Generación de JWT.
- JWT inválido.
- JWT expirado.

### Autorización

- Acceso sin token.
- Acceso con token válido.
- Acceso sin permiso.
- Acceso con permiso.
- Permiso heredado mediante un rol.
- Usuario con varios roles.
- Rol inactivo.
- Permiso inactivo.
- Eliminación de asignación de rol.
- Eliminación de asignación de permiso.

### Administrador

- Creación inicial.
- Login con credenciales iniciales.
- Asociación con el rol `admin`.
- Asociación de todos los permisos al rol.
- Acceso a los módulos administrativos.
- Acceso a los demás módulos.
- Idempotencia del bootstrap.
- Incorporación de nuevos permisos al rol administrador.

### Protección integral

Probar todos los módulos y comprobar que ningún endpoint privado pueda ejecutarse sin el permiso correspondiente.

---

## 15. Criterios de aceptación

La implementación estará terminada cuando:

1. Existe un módulo independiente de seguridad.
2. JWT está completamente centralizado.
3. La autorización RBAC está completamente centralizada.
4. Los demás módulos utilizan únicamente las dependencias públicas de seguridad.
5. Existe un usuario administrador inicial.
6. El administrador tiene asignado el rol `admin`.
7. El rol `admin` tiene asociados todos los permisos activos.
8. No existen bypass ni excepciones para administradores.
9. Los permisos se obtienen mediante las relaciones existentes.
10. Todos los endpoints privados están protegidos.
11. Cada endpoint tiene asociado el permiso de negocio correcto.
12. No se crean permisos innecesarios por URL.
13. Los CRUD existentes de roles y permisos continúan funcionando.
14. React puede autenticarse y consumir la API.
15. La documentación OpenAPI refleja correctamente la autenticación.
16. Las pruebas automatizadas cubren los escenarios principales.
17. Existe una matriz de auditoría con el 100 % de cobertura de endpoints privados.

---

## 16. Entregables finales

Al finalizar, presentar:

1. Nuevo módulo de seguridad implementado.
2. Arquitectura y estructura de archivos creados.
3. Implementación de JWT.
4. Dependencias reutilizables de autenticación y autorización.
5. Catálogo y sincronización de permisos.
6. Bootstrap del administrador.
7. Protección de todos los endpoints existentes.
8. Matriz completa de endpoints y permisos.
9. Pruebas automatizadas.
10. Documentación de los endpoints de autenticación.
11. Variables de entorno necesarias.
12. Ejemplos de integración con React.
13. Archivos creados y modificados.
14. Cambios realizados en la base de datos, si fueran necesarios.
15. Decisiones técnicas y limitaciones pendientes.

**No dar por terminada la tarea únicamente porque el login y la validación JWT funcionan. El resultado esperado es un sistema de seguridad centralizado, reutilizable y aplicado integralmente a todos los módulos del backend.**