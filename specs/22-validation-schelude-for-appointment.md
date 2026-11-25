SPEC #19 — Validación de horarios y disponibilidad en Appointments
Corrección puntual
 Sin rediseñar funcionalidades existentes

1. Objetivo
Modificar la lógica de los servicios existentes de appointments para garantizar que una cita solamente pueda crearse o reprogramarse cuando el trabajador tenga disponibilidad efectiva durante todo el intervalo solicitado.

La validación debe considerar los horarios habituales de la clínica, los horarios habituales del trabajador, las aperturas extraordinarias, los overrides individuales, las excepciones y las citas existentes.

El objetivo principal es validar correctamente los horarios al gestionar las citas.

No se debe implementar nuevamente la administración de horarios, excepciones u overrides, porque estas funcionalidades ya existen.

2. Archivos que se deben modificar
Trabajar principalmente sobre estos dos archivos:

2.1 Consideraciones muy importantes
Antes de realizar los cambios, lee y sigue las skills backend-arquitectura y backend-documentacion.

backend-arquitectura: es obligatorio seguir sus lineamientos para mantener la arquitectura y modularidad del código. Las correcciones deben respetar la separación de responsabilidades, reutilizar los servicios y repositorios existentes y evitar duplicar lógica.

backend-documentacion: actualiza la documentación del módulo appointments para reflejar las nuevas validaciones de horarios y disponibilidad implementadas.

Logs: conserva exactamente la estructura y convenciones de logging que utiliza actualmente el proyecto. No es necesario consultar ninguna skill adicional para esto.

backend-contrato-http: no es necesario leer esta skill, ya que no se deben modificar ni crear endpoints. Se deben conservar los endpoints, métodos HTTP, rutas, parámetros, esquemas y contratos actuales.

El alcance de esta tarea es exclusivamente corregir y fortalecer las validaciones de horarios y disponibilidad al crear y reprogramar citas, además de las validaciones relacionadas que ya existen. Mantén el código modular siguiendo las directrices de arquitectura del proyecto, reutiliza las funcionalidades implementadas y evita modificar componentes que no sean necesarios para cumplir este objetivo.

1. appointment_service.py
src/app/modules/appointments/services/appointment_service.py


2. appointment_detail_service.py
src/app/modules/appointments/services/appointment_detail_service.py


El primer archivo es el principal para esta corrección, porque es donde se crean y reprograman las citas.

El segundo archivo únicamente debe conservar y reforzar la validación de que los procedimientos asociados no superen la duración reservada.

No se debe modificar la estructura general de estos servicios ni eliminar sus métodos actuales.
3. Regla principal: validación del horario de una cita
Cuando se intente crear o reprogramar una cita, se debe comprobar que el intervalo completo solicitado esté permitido.

Por ejemplo:
- Fecha: domingo 15 de noviembre.
- Hora solicitada: 09:00 a 10:00.
- Trabajador: 5.
No basta con comprobar que el trabajador tenga un horario registrado ese domingo. Se debe comprobar que la clínica esté abierta y que el trabajador tenga disponibilidad efectiva durante todo el intervalo.

Para ello, se deben utilizar los registros existentes de:
- clinic_schedule
- staff_schedule
- schedule_override
- schedule_exception
- appointment
La validación debe realizarse utilizando el AvailabilityService existente. Si su implementación actual no contempla alguna de las reglas descritas a continuación, se debe corregir únicamente lo necesario en ese servicio, sin duplicar el algoritmo dentro de AppointmentService.
4. Cómo se debe determinar la disponibilidad efectiva
Esta es la lógica que debe respetar la validación de citas.
4.1. Horario habitual de la clínica
Primero se debe determinar si la clínica tiene horario habitual para la fecha solicitada.

Se deben considerar:
- Día de la semana.
- Hora de inicio y fin.
- Vigencia valid_from.
- Vigencia valid_until.
- Estado activo del horario.
- Zona horaria de la clínica.
Ejemplo:
Horario habitual de la clínica
Día	Horario
Lunes a sábado	09:00–13:00
Lunes a sábado	14:00–18:00
Domingo	Cerrado

Disponible
 Lunes 10:00–11:00

No disponible
 Lunes 13:00–14:00

No disponible
 Domingo 10:00–11:00

Los diferentes turnos deben tratarse como intervalos independientes.

Por ejemplo, el descanso de almuerzo no debe considerarse tiempo disponible.
4.2. Horario habitual del trabajador
Después se debe comprobar el horario habitual del trabajador.

El trabajador solamente puede recibir citas durante los intervalos en los que coincidan:
1. El horario habitual de la clínica.
2. Su horario habitual individual.
Ejemplo:
Horario de la clínica

09:00–13:00 y 14:00–18:00

Horario del trabajador A

09:00–13:00 y 14:00–17:00

Resultado
- 10:00–11:00: disponible.
- 16:00–17:00: disponible.
- 17:00–18:00: no disponible.
- 13:00–14:00: no disponible.

El horario individual nunca puede habilitar un intervalo en el que la clínica esté cerrada.
4.3. Overrides de la clínica
Los overrides de clínica representan aperturas extraordinarias.

Por ejemplo, la clínica normalmente cierra los domingos, pero se registra un override:
Fecha: domingo 15 de noviembre
Inicio: 09:00
Fin: 13:00


Esto significa que la clínica tendrá apertura extraordinaria durante ese intervalo.

Sin embargo, no significa que todos los trabajadores estén disponibles.

Para determinar qué trabajadores pueden recibir citas se debe aplicar la siguiente regla:
- Un trabajador cuyo horario habitual sea compatible con ese intervalo puede aparecer como disponible.
- Un trabajador cuyo horario habitual no cubra ese intervalo necesita un override individual compatible.
- Un trabajador que no tenga horario habitual ni override individual aplicable no debe aparecer como disponible.
Ejemplo:
Apertura extraordinaria del domingo
Clínica abierta
Domingo, 09:00–13:00

Trabajadores
Trabajador	Horario	Resultado
A	Habitual compatible	Disponible
B	Sin horario dominical, con override individual	Disponible
C	Sin horario dominical ni override	No disponible
D	Con excepción individual	No disponible


Esta regla evita que una apertura extraordinaria habilite automáticamente a todo el personal.
4.4. Overrides individuales del trabajador
Un override individual permite agregar disponibilidad extraordinaria a un trabajador.

Ejemplo:
- La clínica tiene una apertura extraordinaria el domingo de 09:00 a 13:00.
- El trabajador B normalmente no trabaja los domingos.
- Se registra un override individual para B de 09:00 a 13:00.
Resultado: B puede recibir citas durante ese intervalo.

Pero si el override individual es de 09:00 a 13:00 y la clínica solamente está abierta de 10:00 a 12:00, la disponibilidad efectiva será únicamente de 10:00 a 12:00.

Un override individual nunca puede ampliar la apertura efectiva de la clínica.

Tampoco debe habilitar automáticamente a otros trabajadores.
4.5. Excepciones de horario
Las excepciones siempre deben bloquear disponibilidad, aunque existan horarios habituales u overrides.

Se deben considerar:
- Excepciones de clínica.
- Excepciones individuales del trabajador.
- Coincidencias parciales con el intervalo solicitado.
- Coincidencias completas con el intervalo solicitado.
Ejemplo:

La clínica está abierta de 09:00 a 18:00 y el trabajador tiene horario de 09:00 a 18:00.

Pero existe una excepción individual:
Inicio: 11:00
Fin: 12:00


Resultados:
Cita solicitada	Resultado
09:00–10:00	Permitida
10:30–11:30	Rechazada
11:00–12:00	Rechazada
12:00–13:00	Permitida

Una excepción institucional debe bloquear a todos los trabajadores afectados.

Una excepción individual solamente debe bloquear al trabajador al que pertenece.

Las excepciones tienen prioridad sobre los horarios habituales y los overrides.
5. Validación del intervalo completo de la cita
Esta es una condición obligatoria.

La disponibilidad debe cubrir todo el intervalo solicitado, no solamente la hora de inicio.

Ejemplo:

El trabajador está disponible de 09:00 a 13:00.
Cita solicitada	Resultado
09:00–10:00	Permitida
12:00–13:00	Permitida
12:30–13:30	Rechazada
08:30–09:30	Rechazada
10:00–14:00	Rechazada

No se debe permitir una cita que comience dentro del horario disponible y termine fuera de él.

Tampoco se debe permitir una cita que atraviese una pausa de almuerzo, una excepción o un intervalo de cierre.

Para validar, se debe comprobar que exista cobertura continua del intervalo solicitado.
6. Validación de citas existentes
Antes de crear o reprogramar una cita, se debe comprobar si el trabajador tiene otra cita que ocupe el mismo intervalo.

Se deben detectar:
- Solapamiento parcial al inicio.
- Solapamiento parcial al final.
- Una cita contenida dentro de otra.
- Una cita que contiene completamente a otra.
- Dos citas con el mismo intervalo.
Ejemplo:
Cita existente

10:00–11:00

Permitida
 11:00–12:00

Rechazada
 10:30–11:30

Rechazada
 09:00–12:00

Rechazada
 10:00–11:00

La consulta debe excluir la propia cita cuando se esté reprogramando.

Se debe respetar la constante existente:
BLOCKING_STATUSES



Solo las citas que ocupen agenda deben impedir nuevas reservas.

No se deben considerar bloqueantes las citas canceladas ni aquellas que, según las reglas actuales, ya no ocupen agenda.
7. Cambios específicos en appointment_service.py
7.1. Método create()
Conservar el método y su firma actual.

Modificar su lógica para que ejecute este orden:
1. Validar que ends_at > starts_at.
2. Validar que los datetimes tengan zona horaria.
3. Validar que el paciente exista y esté activo.
4. Validar que el trabajador exista y pueda recibir trabajo.
5. Bloquear al trabajador para proteger la operación concurrente.
6. Consultar la disponibilidad efectiva del trabajador mediante AvailabilityService.
7. Rechazar si todo el intervalo no está cubierto.
8. Consultar las citas existentes que ocupan agenda.
9. Rechazar si existe solapamiento.
10. Crear la cita con STATUS_PENDING.
11. Confirmar la operación dentro de la estrategia transaccional existente.
Se deben conservar las excepciones existentes.
7.2. Método update()
Conservar el método y su firma actual.

Modificar su lógica para que:
1. Compruebe que la cita existe.
2. Compruebe que su estado permita modificaciones.
3. Obtenga los valores actuales cuando no se envíen cambios.
4. Valide el intervalo resultante.
5. Detecte si cambia el trabajador o el intervalo.
6. Si cambia la programación, bloquee los trabajadores involucrados.
7. Valide que el nuevo trabajador pueda recibir trabajo.
8. Consulte la disponibilidad efectiva del nuevo intervalo.
9. Compruebe los solapamientos excluyendo la cita actual.
10. Compruebe que los procedimientos asociados sigan cabiendo en el intervalo.
11. Persista los cambios.
Si únicamente cambia reason, no se debe ejecutar nuevamente todo el algoritmo de disponibilidad.

Si cambia el trabajador, se deben bloquear tanto el trabajador anterior como el nuevo, en orden ascendente de ID, para evitar problemas de concurrencia.
7.3. Método set_status()
Conservar el método y sus transiciones actuales.

Si una transición hace que la cita vuelva a ocupar agenda, se debe validar que no produzca un solapamiento incompatible y aplicar la protección de concurrencia.

No se deben modificar las transiciones existentes sin necesidad.
8. Cambios específicos en appointment_detail_service.py
Este archivo no debe implementar validaciones de horarios.

Su responsabilidad sigue siendo comprobar que los procedimientos asociados a una cita quepan en la duración reservada.

Se deben conservar:
- Validación de cita editable.
- Validación de procedimiento activo.
- Snapshot del precio.
- Snapshot de la duración.
- Validación de cantidad.
- Validación de duración acumulada.
La regla es:
SUM(appointment_detail.duration_minutes)
<=
appointment.ends_at - appointment.starts_at


Se debe agregar protección de concurrencia mediante bloqueo de la fila de la cita antes de consultar y modificar sus detalles.

Aplicar el bloqueo en:
- create()
- update()
- remove()
No se deben ampliar automáticamente las citas ni modificar sus horarios al agregar procedimientos.
9. Protección contra solicitudes simultáneas
La validación de disponibilidad no debe ejecutarse sin protección ante concurrencia.

En AppointmentService, utilizar el mecanismo existente:
self._repository.lock_staff_member(staff_member_id)



Verificar que utilice un bloqueo de fila en PostgreSQL (SELECT FOR UPDATE).

La secuencia debe ser:
Bloquear trabajador
       ↓
Validar disponibilidad
       ↓
Validar citas existentes
       ↓
Crear o actualizar cita
       ↓
Confirmar transacción


Para los detalles, bloquear la cita antes de calcular la duración acumulada.

No se deben crear mecanismos de bloqueo duplicados si los repositorios ya ofrecen los necesarios.
10. Pruebas específicas de horarios
Estas pruebas son prioritarias porque representan el objetivo principal de esta corrección.
Escenario	Resultado
Cita dentro del horario habitual de clínica y trabajador	Permitir
Clínica cerrada en el intervalo	Rechazar
Trabajador fuera de su horario habitual	Rechazar
Cita que atraviesa el almuerzo	Rechazar
Cita que termina después del cierre	Rechazar
Cita que empieza antes de la apertura	Rechazar
Override de clínica sin disponibilidad individual compatible	Rechazar
Override de clínica con horario habitual compatible	Permitir
Override de clínica con override individual compatible	Permitir
Override individual fuera de la apertura de clínica	Rechazar
Excepción institucional coincidente	Rechazar
Excepción individual coincidente	Rechazar
Excepción parcialmente coincidente	Rechazar
Dos citas que se solapan	Rechazar la segunda
Dos citas consecutivas	Permitir
Reprogramación a un horario no disponible	Rechazar

11. Qué NO se debe modificar
Para evitar cambios innecesarios, queda expresamente establecido:
- No crear endpoints nuevos.
- No modificar los endpoints existentes.
- No recrear AvailabilityService.
- No recrear los módulos de horarios.
- No recrear excepciones ni overrides.
- No crear tablas nuevas.
- No cambiar el modelo relacional.
- No cambiar el funcionamiento de los CRUD de horarios.
- No cambiar la administración de trabajadores.
- No cambiar la estructura de los servicios de citas.
- No eliminar funcionalidades actuales.
- No cambiar estados de citas ni sus transiciones sin una necesidad demostrada.
Si el AvailabilityService actual no cumple una de las reglas de esta especificación, se debe corregir esa regla en el componente correspondiente, pero sin duplicarla en appointments.
12. Criterios de aceptación
La tarea estará terminada cuando:
- [ ] create() rechace citas fuera de la disponibilidad efectiva.
- [ ] update() rechace reprogramaciones fuera de la disponibilidad efectiva.
- [ ] Se consideren los horarios habituales de clínica y trabajador.
- [ ] Se consideren las aperturas extraordinarias de clínica.
- [ ] Se considere la disponibilidad individual durante aperturas extraordinarias.
- [ ] Se respeten todas las excepciones.
- [ ] Se valide el intervalo completo de la cita.
- [ ] Se detecten todos los solapamientos.
- [ ] Se respete BLOCKING_STATUSES.
- [ ] Se protejan las operaciones ante concurrencia.
- [ ] Los detalles sigan respetando la duración reservada.
- [ ] No se hayan recreado ni alterado funcionalidades ajenas a esta corrección.