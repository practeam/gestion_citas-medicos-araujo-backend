# SPEC: Módulo de recordatorios automáticos de citas

## 1. Objetivo

Implementar un módulo que envíe recordatorios automáticos a los pacientes sobre sus próximas citas odontológicas.

En esta primera versión, el único canal de envío será WhatsApp mediante WhatsApp Business Cloud API de Meta.

**Decisión arquitectónica:** el módulo de recordatorios no debe estar acoplado a WhatsApp. Debe poder utilizar diferentes canales de notificación en el futuro, como email o Telegram, sin modificar su lógica de negocio.

El alcance actual es exclusivamente el envío de recordatorios. No implementar un sistema general de mensajería.

## 2. Alcance funcional

El sistema debe:

- Ejecutar automáticamente el proceso todos los días a las 07:00 a. m.
- Buscar citas programadas para las próximas 12 horas.
- Identificar pacientes activos.
- Generar el contenido del recordatorio.
- Encolar los envíos.
- Procesar los trabajos mediante un worker.
- Enviar los recordatorios utilizando WhatsApp.
- Registrar los resultados de cada envío.
- Evitar envíos duplicados.

No debe implementar:

- Recepción de mensajes de WhatsApp.
- Bandeja de conversaciones.
- Historial de conversaciones.
- Envío manual de mensajes.
- Recepción o almacenamiento de archivos multimedia.
- Chatbot o inteligencia artificial.
- Gestión de citas.
- Creación o administración de cuentas de WhatsApp.
- Integración con email o Telegram en esta primera versión.

## 3. Programación y ventana de búsqueda

El proceso debe ejecutarse diariamente a las 07:00 a. m.

Utilizar la zona horaria configurada en `APP_TIMEZONE`, cuyo valor predeterminado será:

`America/Lima`

En cada ejecución, calcular:

- Inicio: fecha y hora actual.
- Fin: fecha y hora actual + 12 horas.

La ventana será:

`[now, now + 12 hours)`

Esto significa que:

- Se incluyen citas desde el momento de ejecución.
- Se incluyen citas anteriores al límite de las 12 horas.
- No se incluyen citas exactamente en el límite final.
- No se incluyen citas pasadas.
- No se incluyen citas fuera de la ventana.

**Importante:** esta especificación establece una ejecución diaria a las 07:00 a. m. con una ventana de 12 horas. No significa enviar un recordatorio exactamente 12 horas antes de cada cita.

Si no existen citas elegibles, el proceso debe finalizar sin generar envíos.

## 4. Criterios de elegibilidad

Una cita será elegible cuando cumpla todas estas condiciones:

1. Pertenece a un paciente existente.
2. El paciente está activo.
3. La cita está dentro de la ventana de 12 horas.
4. La cita no ha pasado.
5. El estado de la cita es `confirmed`.
6. El paciente tiene un número telefónico válido.
7. El paciente cumple las condiciones de consentimiento aplicables al envío por WhatsApp.
8. No existe un recordatorio equivalente ya enviado o en procesamiento.

Estados que no deben generar recordatorios:

- `cancelled`
- `completed`

El estado `pending` no se incluirá inicialmente. No modificar esta regla sin autorización.

## 5. Obtención de información de la cita

Reutilizar los modelos y relaciones existentes.

La información del recordatorio debe obtenerse de:

- Paciente: nombre y phone, a donde enviar es a phone_whatsapp q es un atributo.
- Cita: fecha y hora.
- Procedimientos: información relacionada mediante los detalles de la cita.
- Motivo: `appointment.reason`, cuando corresponda.

Para el motivo o procedimiento:

1. Obtener los procedimientos asociados a la cita, si existen.
2. Utilizar `appointment.reason` como alternativa.
3. Si no existe información, utilizar un texto neutral como `Atención odontológica`.

No crear una estructura paralela para almacenar información que ya existe en las citas.

## 6. Arquitectura desacoplada de los canales

El módulo de recordatorios debe ser independiente del proveedor de notificaciones.

Separar las siguientes responsabilidades:

### 6.1. Reminder Service

Responsable de:

- Buscar citas elegibles.
- Validar las condiciones de envío.
- Preparar los datos del recordatorio.
- Solicitar el envío mediante la abstracción de notificaciones.
- Registrar el estado del recordatorio.

No debe conocer los detalles internos de WhatsApp Cloud API.

### 6.2. Notification Provider

Definir una interfaz o contrato común para los proveedores de notificaciones.

Debe permitir que cada proveedor implemente su propio mecanismo de envío.

Primera implementación:

`WhatsAppNotificationProvider`

Posibles implementaciones futuras, fuera del alcance actual:

- `EmailNotificationProvider`
- `TelegramNotificationProvider`

No implementar estos proveedores todavía.

### 6.3. Separación de responsabilidades

La lógica de negocio debe determinar qué se envía y a quién.

El proveedor debe determinar cómo se entrega el mensaje.

La incorporación de otro canal no debe exigir modificar las reglas de elegibilidad, la consulta de citas ni el proceso principal de recordatorios.

No introducir una arquitectura excesivamente compleja para soportar esta extensibilidad.

## 7. Integración con WhatsApp

Utilizar la integración existente de WhatsApp Business Cloud API de Meta.

No crear un segundo cliente HTTP ni duplicar la configuración existente. recuerda todo lo que necesitas de whatsapp ya esta e dicho módulo

### 7.1. Modo de prueba

Para las pruebas iniciales se utilizará la plantilla oficial:

`hello_world`

Esta plantilla debe utilizarse exclusivamente para verificar el funcionamiento del envío en el entorno de prueba.

No asumir que `hello_world` acepta parámetros personalizados.

### 7.2. Plantilla definitiva

Preparar la integración para utilizar posteriormente una plantilla de recordatorio aprobada por Meta.

Nombre propuesto:

`appointment_reminder`

Idioma:

`es`

Parámetros previstos:

1. Nombre del paciente.
2. Fecha de la cita.
3. Hora de la cita.
4. Motivo o procedimiento.

La plantilla definitiva debe respetar la estructura y los parámetros aprobados por Meta.

No asumir que la plantilla está aprobada ni intentar utilizarla si todavía no existe.

### 7.3. Configuración

Utilizar las variables de entorno necesarias.

Ejemplo:

```env
WHATSAPP_REMINDER_TEST_MODE=true
WHATSAPP_REMINDER_TEST_TEMPLATE=hello_world
WHATSAPP_REMINDER_TEMPLATE=appointment_reminder
WHATSAPP_REMINDER_LANGUAGE=es
```

Reutilizar las variables existentes de conexión a WhatsApp.

No duplicar tokens, identificadores o secretos.

No incluir credenciales directamente en el código.

## 8. Cola de trabajos

El proceso programado no debe realizar directamente todos los envíos.

Su responsabilidad será:

1. Buscar las citas elegibles.
2. Validar los datos necesarios.
3. Registrar los recordatorios.
4. Encolar los trabajos pendientes.
5. Finalizar.

Un worker independiente será responsable de procesar la cola y realizar los envíos.

### Requisitos

- La cola debe ser persistente.
- Los trabajos deben sobrevivir a reinicios del backend.
- Debe existir control de reintentos.
- Debe evitarse procesar dos veces el mismo trabajo.
- Debe controlarse la concurrencia.
- Los errores de un envío no deben detener los demás.

Antes de introducir una nueva tecnología, revisar las herramientas que ya utiliza el proyecto.

Prioridad:

1. Reutilizar la cola existente, si es adecuada.
2. Evaluar una cola basada en PostgreSQL.
3. Evaluar Valkey únicamente si encaja con la arquitectura y las dependencias actuales.

No instalar Redis por defecto.

No utilizar `FastAPI BackgroundTasks` ni tareas exclusivamente en memoria como mecanismo principal de procesamiento.

## 9. Persistencia e idempotencia

Antes de crear tablas, revisar los modelos y migraciones existentes.

Si no existe una entidad apropiada, implementar una tabla para registrar los recordatorios.

Campos conceptuales:

- `id`
- `appointment_id`
- `patient_id`
- `reminder_type`
- `channel`
- `status`
- `scheduled_at`
- `queued_at`
- `sent_at`
- `external_message_id`
- `attempt_count`
- `last_error`
- `created_at`
- `updated_at`

Tipo de recordatorio:

`whatsapp_12h`

Estados sugeridos:

- `pending`
- `queued`
- `processing`
- `sent`
- `delivered`
- `failed`
- `uncertain`
- `skipped`

No es obligatorio implementar todos los estados si el proyecto ya tiene una convención equivalente.

### Idempotencia

La combinación de cita y tipo de recordatorio debe ser única.

Ejemplo:

`appointment_id + reminder_type`

Implementar la protección mediante una restricción única en la base de datos y las transacciones necesarias.

No depender únicamente de comprobaciones en Python.

Si ocurre un timeout después de enviar la solicitud a Meta y no se conoce el resultado, registrar el envío como incierto cuando corresponda. No reintentar a ciegas, porque podría generar mensajes duplicados.

Diferenciar:

- `sent`: Meta aceptó la solicitud de envío.
- `delivered`: existe confirmación de entrega.

No asumir que un mensaje enviado fue necesariamente entregado.

## 10. Validaciones en el worker

Antes de enviar cada recordatorio, volver a validar:

- Que la cita todavía existe.
- Que la cita continúa siendo elegible.
- Que no fue cancelada.
- Que el paciente sigue activo.
- Que el teléfono sigue siendo válido.
- Que la cita continúa dentro de las condiciones temporales definidas.
- Que no existe un envío duplicado.
- Que se cumplen las condiciones de consentimiento.

Si alguna condición no se cumple, marcar el trabajo como `skipped` cuando corresponda y no enviar el mensaje.

## 11. Rendimiento y consultas

Las consultas deben ser eficientes.

- Evitar consultas N+1.
- Utilizar las relaciones existentes.
- Revisar los índices actuales antes de agregar otros.
- Considerar índices para fecha de cita, estado y relaciones necesarias.
- Evitar cargar información innecesaria.
- Mantener separado el proceso de búsqueda del procesamiento de envíos.

## 12. Pruebas

Implementar pruebas para:

### Ventana temporal

- Cita dentro de las próximas 12 horas.
- Cita exactamente en el límite inferior.
- Cita exactamente en el límite superior.
- Cita pasada.
- Cita fuera de la ventana.

### Pacientes y citas

- Paciente activo.
- Paciente inactivo.
- Cita confirmada.
- Cita pendiente.
- Cita cancelada.
- Cita completada.
- Número telefónico inválido.

### Envíos

- Envío correcto mediante proveedor simulado.
- Error de Meta.
- Timeout.
- Reintentos.
- Estado incierto.
- Protección contra duplicados.
- Procesamiento concurrente.
- Persistencia de trabajos después de reiniciar el backend.

Las pruebas automatizadas no deben depender de enviar mensajes reales a WhatsApp.

## 13. Revisión obligatoria antes de implementar

Antes de modificar el código, el agente debe inspeccionar el proyecto completo en lo necesario para esta tarea.

Debe:

1. Leer las instrucciones generales del repositorio.
2. Identificar y leer las skills disponibles del proyecto.
3. Leer las skills relacionadas con arquitectura, backend, base de datos, migraciones, tareas programadas, colas, integraciones externas y pruebas.
4. Revisar la arquitectura existente.
5. Revisar los modelos de pacientes y citas.
6. Revisar las migraciones.
7. Revisar la configuración y el manejo de variables de entorno.
8. Revisar la integración existente de WhatsApp.
9. Identificar servicios, interfaces y abstracciones que puedan reutilizarse.
10. Identificar si existe una cola de trabajos.
11. Revisar las convenciones de pruebas.

No asumir nombres de archivos, clases, tablas o funciones sin inspeccionar el repositorio.

No duplicar funcionalidades existentes.

Si una decisión de esta especificación entra en conflicto con la arquitectura real o con una skill del proyecto, documentar el conflicto y explicar la alternativa antes de realizar cambios que alteren esa arquitectura.

## 14. Restricciones

- No implementar funcionalidades ajenas a los recordatorios.
- No crear un sistema general de mensajería.
- No implementar recepción de WhatsApp.
- No implementar email ni Telegram todavía.
- No introducir Redis por defecto.
- No duplicar la integración existente de WhatsApp.
- No duplicar modelos de citas o pacientes.
- No modificar el funcionamiento actual de la agenda.
- No realizar refactorizaciones generales que no sean necesarias.
- No cambiar decisiones de negocio sin autorización.

## 15. Criterios de aceptación

La implementación estará completa cuando:

1. El proceso se ejecute automáticamente todos los días a las 07:00 a. m.
2. Busque únicamente citas dentro de las próximas 12 horas.
3. Excluya citas pasadas y fuera de la ventana.
4. Solo considere pacientes activos y citas confirmadas.
5. No genere envíos cuando no existan citas elegibles.
6. Encole los trabajos sin bloquear el backend.
7. El worker procese los trabajos de forma persistente.
8. WhatsApp funcione mediante el proveedor desacoplado.
9. Se pueda probar el envío con `hello_world`.
10. No se generen recordatorios duplicados.
11. Los resultados y errores queden registrados.
12. La lógica de negocio no dependa directamente de WhatsApp.
13. La implementación respete las skills y convenciones existentes del proyecto.

## 16. Entregables

Al finalizar, presentar:

- Resumen de la arquitectura implementada.
- Archivos creados y modificados.
- Modelos y migraciones nuevas, si fueron necesarias.
- Configuraciones agregadas al `.env.example`.
- Funcionamiento del scheduler.
- Funcionamiento de la cola y el worker.
- Integración con WhatsApp.
- Pruebas implementadas y sus resultados.
- Instrucciones para ejecutar y probar el módulo.
- Decisiones técnicas tomadas y justificación.

**Instrucción final:** primero inspeccionar y comprender el proyecto, sus skills y su arquitectura. Después implementar exclusivamente este módulo, reutilizando lo que ya existe y evitando complejidad innecesaria. No comenzar a programar antes de completar esa revisión.
