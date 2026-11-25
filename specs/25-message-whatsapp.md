# Spec: Implementación del módulo de mensajería WhatsApp

## 1. Objetivo

Implementar el módulo de mensajería de WhatsApp Business Cloud API dentro del sistema de gestión odontológica existente.

La implementación debe permitir que el personal de la clínica gestione conversaciones con sus contactos desde el sistema, recibiendo y enviando mensajes de WhatsApp, procesando archivos multimedia y consultando los estados de los mensajes.

**Importante:** antes de implementar, se debe estudiar la arquitectura actual del proyecto, las especificaciones existentes y el código ya desarrollado. No se debe asumir que la estructura, los nombres de los módulos, las tecnologías o las convenciones son diferentes de las que realmente utiliza el repositorio.

La implementación debe integrarse con el sistema actual, evitando duplicar lógica, crear componentes innecesarios o modificar funcionalidades ajenas a este módulo.

---

## 2. Alcance de esta fase

Esta fase comprende exclusivamente la integración de mensajería de WhatsApp.

### Funcionalidades incluidas

1. Recibir mensajes de WhatsApp.
2. Enviar mensajes de WhatsApp desde el sistema.
3. Recibir y procesar imágenes.
4. Recibir y procesar audios.
5. Recibir y procesar documentos.
6. Descargar archivos multimedia desde WhatsApp y almacenarlos en Cloudflare R2.
7. Consultar y servir los archivos multimedia almacenados.
8. Procesar las actualizaciones de estado de los mensajes:
   - `sent`
   - `delivered`
   - `read`
   - `failed`
9. Guardar el historial de mensajes.
10. Gestionar conversaciones desde la bandeja de atención manual.
11. Identificar los contactos mediante el identificador proporcionado por WhatsApp.
12. Evitar la duplicación de mensajes al procesar webhooks repetidos.

### Funcionalidades fuera del alcance

No implementar en esta fase:

- Inteligencia artificial.
- Chatbots.
- Respuestas automáticas.
- Agendamiento de citas mediante WhatsApp.
- Consulta automática de disponibilidad.
- Creación, modificación o cancelación de citas.
- Recordatorios de citas.
- Automatizaciones comerciales.
- Análisis de conversaciones mediante IA.
- Gestión de múltiples cuentas o números de WhatsApp.

Estas funcionalidades podrán incorporarse en fases posteriores.

**La integración debe limitarse a la comunicación entre el sistema y WhatsApp, sin asumir responsabilidades que ya pertenecen a otros módulos del backend.**

---

## 3. Revisión obligatoria antes de implementar

Antes de escribir o modificar código, realizar una revisión del proyecto.

### 3.1 Revisar las instrucciones y skills del proyecto

Buscar y leer las instrucciones existentes, incluyendo, cuando estén disponibles:

- `AGENTS.md`.
- Archivos de instrucciones del proyecto.
- Skills instaladas o disponibles para el agente.
- Skills relacionadas con el framework backend utilizado.
- Skills relacionadas con PostgreSQL y ORM.
- Skills relacionadas con APIs REST.
- Skills relacionadas con integración de servicios externos.
- Skills relacionadas con WhatsApp Business Cloud API.
- Skills relacionadas con almacenamiento S3 o Cloudflare R2.
- Skills relacionadas con seguridad y manejo de archivos.

Si existe una skill aplicable, leerla antes de implementar y seguir sus indicaciones, en caso de que no existan buscar la documentacion oficial. o si existe una skill para dicho trabajo como de Cloudflare R2 descargarla y agregarla al proyecto solo a este proyecto

### 3.2 Revisar las especificaciones existentes

Leer obligatoriamente los siguientes archivos:

```text
specs/19-conversation.md
specs/20-message.md
specs/21-conversation-assignment.md
```

Estos archivos se encuentran actualmente en:

```text
C:\Users\braya\OneDrive - unc.edu.pe\TESIS\implementacion\sistema_gestion_citas\specs\
```

Las rutas relativas al repositorio deben utilizarse siempre que sea posible.

Analizar las especificaciones y contrastarlas con el modelo de datos acordado en esta tarea.

Si existen diferencias entre las especificaciones y las decisiones descritas aquí, aplicar las decisiones de este documento y actualizar las especificaciones correspondientes.

No modificar otras especificaciones que no estén relacionadas con esta implementación, salvo que exista una dependencia técnica justificada.

### 3.3 Revisar el código existente

Inspeccionar la implementación actual para identificar:

- Framework y estructura del backend.
- Arquitectura utilizada.
- Organización de módulos.
- Modelos y entidades existentes.
- Configuración de SQLAlchemy u ORM utilizado.
- Migraciones de base de datos.
- Esquemas de validación.
- Controladores y servicios.
- Sistema de autenticación y autorización.
- Manejo de permisos.
- Configuración de variables de entorno.
- Gestión de excepciones.
- Registro de logs.
- Convenciones para endpoints.
- Pruebas existentes.
- Configuración de dependencias.
- Agregar las columnas faltante 

También identificar si existen componentes reutilizables para almacenamiento de archivos, envío de peticiones HTTP o procesamiento de webhooks.

**No crear una segunda implementación de funcionalidades que ya existan en el proyecto.**

## 3.4 Revisión y actualización del modelo de base de datos

Existe una versión actualizada de la base de datos que puede contener nuevos campos, relaciones o modificaciones respecto a los modelos descritos en las especificaciones actuales.

Por ello, **no se debe implementar utilizando únicamente los campos que aparecen en los documentos `19-conversation.md`, `20-message.md` y `21-conversation-assignment.md`.**

Antes de modificar las especificaciones o crear migraciones, es obligatorio:

1. Inspeccionar los modelos, entidades y esquemas actuales del proyecto.
2. Revisar las migraciones existentes y la estructura real de las tablas relacionadas con mensajería.
3. Identificar los nuevos campos que se hayan agregado.
4. Revisar las relaciones y claves foráneas existentes.
5. Identificar restricciones, índices y valores por defecto.
6. Comparar la estructura actual de la base de datos con los tres documentos de especificaciones.
7. Determinar qué campos y relaciones deben incorporarse, conservarse o ajustarse en las especificaciones.

### Alcance de los cambios en la base de datos

Los cambios de esta tarea deben limitarse exclusivamente al módulo de mensajería y a las entidades directamente relacionadas con él:

- `conversation`
- `message`
- `message_media`
- `conversation_assignment`

También se podrán considerar relaciones con entidades existentes, como `person` y `staff_member`, cuando sean necesarias para mantener las relaciones del módulo.

**No modificar otras tablas ni sus relaciones ajenas a mensajería.**

No eliminar campos existentes ni reemplazarlos por los modelos antiguos descritos en las especificaciones.

Si los nuevos campos ya existen en la base de datos, deben aprovecharse y documentarse, evitando duplicarlos.

Si se identifican campos adicionales necesarios para mensajería, justificarlos antes de agregarlos.

### Actualización de las especificaciones

Actualizar los siguientes documentos para que reflejen el modelo real y actualizado:

- `specs/19-conversation.md`
- `specs/20-message.md`
- `specs/21-conversation-assignment.md`

Las especificaciones deben describir correctamente:

- Todos los campos actuales de las entidades de mensajería.
- Tipos de datos.
- Campos obligatorios y opcionales.
- Valores por defecto.
- Claves primarias y foráneas.
- Relaciones entre entidades.
- Restricciones e índices.
- Reglas de integridad.

La estructura documentada debe coincidir con la implementación real, no con una estructura hipotética.

### Migraciones

Antes de generar nuevas migraciones, comprobar si los campos y relaciones requeridos ya existen.

Generar únicamente migraciones incrementales para los cambios realmente necesarios.

No recrear tablas existentes, no duplicar columnas y no alterar tablas ajenas al módulo de mensajería.

Si se detecta una modificación que afectaría a otros módulos, detener ese cambio y documentar la dependencia, sin realizar modificaciones fuera del alcance autorizado.

---

## 4. Arquitectura general de la integración

La integración debe utilizar WhatsApp Business Cloud API de Meta.

El flujo general será:

```text
                    WhatsApp
                        |
                        |
                  Meta Cloud API
                        |
                        |
                 Webhook del backend
                        |
                        |
                 Módulo WhatsApp
                        |
              +---------+---------+
              |                   |
              |                   |
         PostgreSQL          Cloudflare R2
              |                   |
              |                   |
         Conversaciones       Archivos
         Mensajes             Multimedia
              |
              |
        API del backend
              |
              |
        Frontend del sistema
              |
              |
        Personal de la clínica
```

El backend será responsable de comunicarse con WhatsApp y gestionar el almacenamiento multimedia.

El frontend no debe comunicarse directamente con WhatsApp ni recibir las credenciales de Meta o Cloudflare.

---

## 5. Integración con WhatsApp Business Cloud API

### 5.1 Configuración

La integración utilizará inicialmente un único número de WhatsApp Business compartido por la clínica.

No implementar gestión de múltiples números ni múltiples cuentas.

Las credenciales y configuraciones se almacenarán mediante variables de entorno.

No crear una tabla `whatsapp_account`.

Variables necesarias:

```env
# WhatsApp Business Cloud API
WHATSAPP_ACCESS_TOKEN=
WHATSAPP_PHONE_NUMBER_ID=
WHATSAPP_BUSINESS_ACCOUNT_ID=
WHATSAPP_APP_SECRET=
WHATSAPP_VERIFY_TOKEN=
WHATSAPP_API_VERSION=
```

Utilizar la versión de Graph API configurada y compatible con la aplicación.

No codificar directamente credenciales, identificadores o versiones de API en los servicios.

### 5.2 Recepción de mensajes

Implementar el webhook necesario para recibir las notificaciones de Meta.

Debe contemplar:

- Verificación inicial del webhook mediante `WHATSAPP_VERIFY_TOKEN`.
- Validación de la firma de las solicitudes mediante `WHATSAPP_APP_SECRET`.
- Recepción de mensajes entrantes.
- Identificación del contacto mediante `wa_id`.
- Identificación del mensaje mediante su `wamid`.
- Identificación del tipo de mensaje.
- Procesamiento de contenido textual.
- Procesamiento de imágenes.
- Procesamiento de audios.
- Procesamiento de documentos.
- Registro del mensaje en PostgreSQL.
- Asociación con una conversación existente o creación de una nueva cuando corresponda.

La recepción debe ser idempotente.

Si Meta reenvía una notificación correspondiente a un mensaje que ya fue procesado, no se debe insertar nuevamente.

Utilizar `external_message_id` como identificador del mensaje externo.

### 5.3 Envío de mensajes

Implementar el envío de mensajes desde el backend mediante WhatsApp Cloud API.

Como mínimo, contemplar:

- Envío de mensajes de texto.
- Envío de imágenes.
- Envío de audios.
- Envío de documentos.
- Envío de plantillas aprobadas por Meta.

El envío debe respetar las restricciones y políticas de WhatsApp, incluyendo la ventana de atención de 24 horas y el uso de plantillas cuando corresponda.

No considerar que cualquier mensaje puede enviarse libremente en cualquier momento.

El flujo de envío debe contemplar:

1. Validar los datos del mensaje.
2. Validar la conversación y el destinatario.
3. Comprobar las condiciones de envío aplicables.
4. Registrar el mensaje saliente con estado inicial `queued`.
5. Enviar el mensaje a Meta.
6. Guardar el identificador externo `wamid` devuelto por Meta.
7. Actualizar el estado según el resultado del envío.
8. Gestionar errores de comunicación sin perder la trazabilidad del mensaje.

Si Meta acepta el mensaje, utilizar el estado `sent`, sin confundir aceptación por parte de la API con entrega al destinatario.

Evitar registrar mensajes duplicados cuando existan reintentos.

---

## 6. Procesamiento de estados de mensajes

Implementar el procesamiento de notificaciones de estado enviadas por Meta.

Estados contemplados:

| Estado      | Significado                               |
| ----------- | ----------------------------------------- |
| `queued`    | Mensaje registrado y pendiente de envío.  |
| `sent`      | WhatsApp aceptó el mensaje para su envío. |
| `delivered` | Mensaje entregado al destinatario.        |
| `read`      | Mensaje leído por el destinatario.        |
| `failed`    | Falló el envío del mensaje.               |
| `received`  | Mensaje entrante recibido correctamente.  |

Las actualizaciones deben relacionarse con el mensaje mediante `external_message_id`.

No crear una tabla de historial de estados en esta fase.

Actualizar el estado actual en `message.delivery_status`.

El procesamiento debe ser idempotente y evitar regresiones incorrectas de estado por notificaciones repetidas o recibidas fuera de orden.

Cuando Meta proporcione información de error, registrar información suficiente en los logs para diagnosticar el problema, sin almacenar secretos.

---

## 7. Integración con Cloudflare R2

### 7.1 Objetivo

Utilizar Cloudflare R2 como almacenamiento externo para los archivos multimedia enviados y recibidos mediante WhatsApp.

Los archivos binarios no deben almacenarse directamente en PostgreSQL.

Utilizar la compatibilidad con S3 de Cloudflare R2.

El acceso al bucket debe ser privado.

### 7.2 Variables de entorno

Agregar las siguientes variables al archivo `.env`:

```env
# Cloudflare R2
R2_ACCOUNT_ID=
R2_ACCESS_KEY_ID=
R2_SECRET_ACCESS_KEY=
R2_BUCKET_NAME=
R2_REGION=auto
R2_ENDPOINT_URL=
```

El endpoint debe seguir el formato proporcionado por Cloudflare:

```text
https://<ACCOUNT_ID>.r2.cloudflarestorage.com
```

No inventar el valor de las credenciales ni introducir valores reales en el repositorio.

Crear o actualizar el archivo `.env.example` con las variables vacías y sus nombres correspondientes.

No incluir credenciales reales en `.env.example`.

No subir el archivo `.env` al repositorio.

### 7.3 Servicio de almacenamiento

Implementar un servicio reutilizable para Cloudflare R2.

Debe permitir:

- Subir archivos.
- Obtener archivos.
- Eliminar archivos cuando corresponda.
- Comprobar la existencia de objetos cuando sea necesario.
- Gestionar errores del proveedor.
- Generar URLs temporales firmadas cuando la arquitectura lo requiera.

Utilizar una librería compatible con S3 y con el stack existente.

No crear lógica de almacenamiento duplicada dentro de los controladores de WhatsApp.

### 7.4 Organización de archivos

Utilizar una estructura similar a:

```text
whatsapp/
    conversations/
        {conversation_id}/
            messages/
                {message_id}/
                    {filename}
```

Guardar en PostgreSQL únicamente la clave del objeto mediante `message_media.storage_key`.

No almacenar URLs públicas permanentes.

Para acceder a los archivos desde el frontend, utilizar el backend como intermediario o generar URLs temporales firmadas después de comprobar los permisos del usuario.

### 7.5 Recepción de multimedia

Cuando WhatsApp notifique un mensaje multimedia:

1. Obtener el identificador `media_id`.
2. Consultar la API de Meta para obtener la información necesaria para descargar el archivo.
3. Descargar el contenido mediante una solicitud autenticada.
4. Validar el tipo MIME y el tamaño.
5. Almacenar el archivo en Cloudflare R2.
6. Registrar los metadatos en `message_media`.
7. Actualizar `storage_key` después de completar correctamente el almacenamiento.

No guardar tokens ni URLs temporales de Meta en PostgreSQL.

Gestionar los errores de descarga y almacenamiento para permitir reintentos controlados sin duplicar mensajes.

### 7.6 Envío de multimedia

Cuando el personal envíe un archivo:

1. Validar el archivo.
2. Almacenarlo en Cloudflare R2.
3. Prepararlo para el envío a WhatsApp.
4. Subirlo a WhatsApp mediante el mecanismo de media upload correspondiente.
5. Enviar el mensaje utilizando el identificador multimedia requerido por Meta.
6. Guardar la referencia en `message_media`.
7. Actualizar el estado del mensaje según la respuesta de Meta.

No asumir que la clave interna de R2 puede utilizarse directamente como identificador multimedia de WhatsApp.

---

## 8. Modelo de base de datos del módulo de mensajería

Antes de implementar, revisar la estructura actual de las siguientes tablas y sus relaciones. Las especificaciones existentes son una referencia, pero no representan necesariamente la estructura más reciente de la base de datos.
A ña hora de implementar hayq ue tener en cuanta que se manejaran historiales por es es importante buscar las mejores estrategis como cursores, indices para que sea rapido de consultar, además que simpre se deben mostrar las consersaciones de las ultimas 24 horas pero como dije con la opcion de in retrocediendo en el historial,

### 8.1 Tablas que deben revisarse y actualizarse

El alcance de revisión y modificación de la base de datos comprende exclusivamente las siguientes tablas:

| Tabla | Responsabilidad |
|---|---|
| `conversation` | Almacenar las conversaciones de WhatsApp con los contactos. |
| `message` | Almacenar los mensajes entrantes y salientes, su contenido, tipo y estado. |
| `message_media` | Almacenar las referencias y metadatos de imágenes, audios y documentos guardados en Cloudflare R2. |
| `conversation_assignment` | Registrar las asignaciones de conversaciones a los trabajadores de la clínica. |

### 8.2 Tablas relacionadas que deben inspeccionarse

También revisar las siguientes tablas para comprender y conservar las relaciones existentes:

| Tabla | Relación con mensajería |
|---|---|
| `person` | Permite vincular una conversación con un contacto registrado en el sistema. |
| `staff_member` | Permite identificar al trabajador responsable de atender una conversación. |

Estas dos últimas tablas son dependencias existentes, no tablas que deban rediseñarse o modificarse para esta implementación.

### 8.3 Instrucciones para los campos y relaciones

Para las cuatro tablas principales (`conversation`, `message`, `message_media` y `conversation_assignment`):

1. Inspeccionar todas las columnas que existen actualmente en el modelo y en la base de datos.
2. Identificar los campos nuevos que se hayan agregado y que todavía no estén documentados en las especificaciones.
3. Conservar los campos existentes que sean necesarios para el funcionamiento del módulo.
4. Incorporar a las especificaciones todos los campos nuevos que correspondan a mensajería.
5. Revisar y documentar las claves foráneas y relaciones existentes.
6. Verificar índices, restricciones, valores por defecto y nulabilidad.
7. Identificar campos redundantes o que puedan entrar en conflicto con el diseño actual.
8. No duplicar columnas ni crear relaciones que ya estén implementadas.

**No limitarse a las columnas descritas en las especificaciones anteriores.** Si el modelo actual contiene campos adicionales relacionados con mensajería, deben conservarse e incorporarse a la documentación y a la implementación cuando corresponda.

### 8.4 Límites de modificación

No crear, modificar ni eliminar columnas, relaciones o restricciones en tablas ajenas al módulo de mensajería.

En particular, no modificar la estructura de las tablas de:

- Pacientes y personas.
- Citas.
- Horarios.
- Disponibilidad.
- Servicios odontológicos.
- Trabajadores.
- Usuarios y autenticación.
- Configuración general de la clínica.

Estas tablas únicamente pueden consultarse y utilizarse mediante sus relaciones existentes.

### 8.5 Actualización de las especificaciones

Actualizar los siguientes documentos para que coincidan con el modelo real:

- `specs/19-conversation.md`
- `specs/20-message.md`
- `specs/21-conversation-assignment.md`

Documentar también `message_media` en la especificación correspondiente o crear una especificación propia si la organización actual del proyecto lo requiere.

Las especificaciones deben reflejar los campos, tipos de datos, relaciones, restricciones e índices definitivos.

### 8.6 Migraciones

Antes de crear migraciones, comprobar qué cambios ya están presentes en la base de datos.

Crear únicamente migraciones incrementales necesarias para las tablas del módulo de mensajería.

No recrear tablas, no duplicar columnas, no eliminar campos existentes y no modificar estructuras ajenas al módulo.

La implementación final debe mantener la coherencia entre los modelos del backend, las migraciones, la base de datos y las especificaciones.

## 9. Organización del módulo

La organización debe seguir la arquitectura real del proyecto.

No imponer una estructura nueva si ya existe una convención establecida.

Como referencia conceptual, el módulo debe separar responsabilidades:

- Integración con WhatsApp Cloud API.
- Recepción y validación de webhooks.
- Procesamiento de mensajes entrantes.
- Envío de mensajes salientes.
- Procesamiento de estados.
- Gestión de conversaciones.
- Gestión de archivos multimedia.
- Integración con Cloudflare R2.

Los controladores deben mantenerse ligeros.

La lógica de negocio y las integraciones externas deben estar encapsuladas en los servicios correspondientes.

Evitar acoplar directamente la lógica de WhatsApp con los modelos de citas, disponibilidad u horarios.

---

## 10. API del backend

Analizar primero las convenciones actuales de rutas y endpoints.

Implementar los endpoints necesarios para:

- Recibir el webhook de WhatsApp.
- Verificar el webhook.
- Consultar la bandeja de conversaciones.
- Consultar una conversación.
- Consultar el historial de mensajes.
- Enviar mensajes de texto.
- Enviar archivos multimedia.
- Enviar plantillas.
- Consultar o acceder a los archivos multimedia de una conversación.
- Gestionar las asignaciones de trabajadores, reutilizando la funcionalidad existente cuando esté disponible.

Los endpoints de gestión deben exigir autenticación y autorización mediante el sistema actual.

El webhook debe seguir el mecanismo de autenticación y validación propio de Meta, no el inicio de sesión del personal.

No crear endpoints redundantes si el proyecto ya dispone de funcionalidades equivalentes.

Definir contratos de entrada y salida coherentes con los esquemas de validación existentes.

---

## 11. Seguridad

Aplicar como mínimo las siguientes medidas:

- Validar la firma de los webhooks de Meta.
- No confiar únicamente en el Verify Token para autenticar las notificaciones.
- Mantener las credenciales fuera del frontend.
- No registrar tokens en logs.
- Mantener privado el bucket de R2.
- Validar MIME, extensión y tamaño de archivos.
- Evitar nombres de archivo proporcionados por el usuario como claves directas de almacenamiento.
- Generar claves de almacenamiento seguras.
- Controlar el acceso a conversaciones y archivos según los permisos existentes.
- Evitar exposición pública de archivos de pacientes.
- Gestionar errores sin revelar información sensible.

---

## 12. Pruebas

Implementar pruebas siguiendo las herramientas y convenciones existentes en el proyecto.

Como mínimo, probar:

### Recepción

- Recepción de mensajes de texto.
- Recepción de imágenes.
- Recepción de audios.
- Recepción de documentos.
- Creación o recuperación de conversaciones.
- Asociación de mensajes con contactos externos.
- Recepción duplicada del mismo mensaje.

### Envío

- Envío de texto.
- Envío de imágenes.
- Envío de audios.
- Envío de documentos.
- Envío de plantillas.
- Errores devueltos por Meta.
- Reintentos controlados.

### Estados

- Actualización a `sent`.
- Actualización a `delivered`.
- Actualización a `read`.
- Actualización a `failed`.
- Notificaciones repetidas.
- Notificaciones recibidas fuera de orden.

### Cloudflare R2

- Subida de archivos.
- Recuperación de archivos.
- Eliminación cuando corresponda.
- Gestión de errores.
- Acceso privado.
- Generación de URLs temporales si se implementan.

Las pruebas no deben depender de credenciales reales ni enviar mensajes reales a números de WhatsApp.

Utilizar mocks o mecanismos de prueba apropiados.

---

## 13. Restricciones de implementación

1. No implementar inteligencia artificial.
2. No implementar agendamiento de citas.
3. No implementar recordatorios.
4. No crear una tabla `whatsapp_account`.
5. No crear una tabla de historial de estados.
6. No crear una tabla de eventos de webhook salvo que se demuestre una necesidad técnica que no pueda resolverse con el diseño actual.
7. No almacenar archivos binarios en PostgreSQL.
8. No almacenar credenciales en la base de datos.
9. No modificar módulos ajenos a mensajería sin justificación.
10. No duplicar servicios ni funcionalidades existentes.
11. No introducir dependencias innecesarias.
12. No modificar convenciones arquitectónicas establecidas.
13. No agregar columnas únicamente por anticipar futuras funcionalidades.
14. No asumir que un contacto de WhatsApp ya existe como paciente.
15. No permitir que el frontend acceda directamente a las credenciales de los proveedores.

---

## 14. Criterios de aceptación

La implementación se considerará terminada cuando:

- [ ] El webhook de Meta pueda verificarse correctamente.
- [ ] El backend pueda recibir mensajes de WhatsApp.
- [ ] Los mensajes entrantes queden registrados en PostgreSQL.
- [ ] Las conversaciones se creen o recuperen correctamente.
- [ ] Los mensajes duplicados no se registren nuevamente.
- [ ] El backend pueda enviar mensajes de texto.
- [ ] El backend pueda enviar imágenes, audios y documentos.
- [ ] El backend pueda enviar plantillas aprobadas.
- [ ] Los estados se actualicen correctamente.
- [ ] Los archivos recibidos se almacenen en Cloudflare R2.
- [ ] Los archivos enviados puedan utilizarse desde R2 y WhatsApp.
- [ ] El historial de mensajes pueda consultarse.
- [ ] La bandeja de conversaciones pueda consultarse desde el backend.
- [ ] Los permisos del personal se respeten.
- [ ] Las migraciones sean compatibles con la base de datos existente.
- [ ] Las pruebas automatizadas correspondientes pasen.
- [ ] El archivo `.env.example` incluya las variables necesarias.
- [ ] No se hayan implementado funcionalidades fuera del alcance de esta fase.

---

## 15. Entregables

Al finalizar, entregar:

1. Diagnóstico inicial de la arquitectura y código existente.
2. Especificaciones actualizadas:
   - `specs/19-conversation.md`
   - `specs/20-message.md`
   - `specs/21-conversation-assignment.md`, únicamente si requiere cambios justificados.
3. Implementación completa del módulo de mensajería WhatsApp.
4. Integración con Cloudflare R2.
5. Migraciones necesarias.
6. Endpoints y servicios correspondientes.
7. Pruebas automatizadas.
8. Actualización de `.env.example`.
9. Documentación de configuración de Meta y Cloudflare R2.
10. Instrucciones para ejecutar y probar la integración.

Al finalizar, presentar un resumen que indique:

- Archivos creados.
- Archivos modificados.
- Dependencias agregadas.
- Migraciones generadas.
- Variables de entorno necesarias.
- Endpoints implementados.
- Pruebas ejecutadas y sus resultados.
- Configuraciones externas que debe realizar manualmente el desarrollador en Meta y Cloudflare.

---

## 16. Instrucción final para el agente

Trabaja sobre el proyecto existente y no sobre una arquitectura hipotética.

Primero inspecciona las instrucciones, las skills aplicables, las tres especificaciones indicadas y el código ya implementado.

Después, corrige las especificaciones que lo necesiten y desarrolla el módulo siguiendo el diseño acordado.

Prioriza una implementación sencilla, segura, mantenible y coherente con el sistema actual.

**No sobreingenierices la solución.** La prioridad es implementar correctamente la mensajería de WhatsApp para una única clínica y un único número compartido, manteniendo PostgreSQL ligero y utilizando Cloudflare R2 para los archivos multimedia.

No avances a funcionalidades de IA, citas ni recordatorios.

Si detectas una contradicción importante entre el código existente y esta especificación, documenta el problema y resuélvelo siguiendo la arquitectura y las reglas de negocio ya establecidas, sin introducir cambios innecesarios.
