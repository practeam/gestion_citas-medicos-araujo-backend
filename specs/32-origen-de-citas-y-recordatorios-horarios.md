# Spec 32: Origen de las citas, recordatorios cada hora y respuestas desactualizadas

## 1. Objetivo
Que el personal reconozca y confirme las citas agendadas por WhatsApp, que toda cita confirmada reciba su recordatorio y que el agente no conteste mensajes ya superados.

**Dependencias:** specs 17, 25, 28, 29, 30 y 31.

## 2. Reglas
1. Una cita agendada por el asistente nace `pending` con `source = whatsapp`. Las registradas por la API son `staff`. El cliente no puede enviar `source`.
2. `GET /appointments` y los listados por paciente y personal filtran por `source`; la respuesta lo incluye.
3. Solo se recuerdan las citas `confirmed`: el personal debe confirmar las de WhatsApp para que reciban recordatorio.
4. Los recordatorios se encolan cada hora de 07:00 a 20:00 (`APP_TIMEZONE`) para las citas de las próximas 24 h. Un recordatorio por cita.
5. El agente recibe como contexto la fecha y hora de la cita recordada en las últimas 36 h, solo si escribe el número que recibió el recordatorio.
6. La respuesta a un botón de plantilla (`type = button`) se trata como texto.
7. Los mensajes seguidos se agrupan (`AGENT_DEBOUNCE_SECONDS`, 8 s). Si llega otro durante el turno, la respuesta se descarta y se contesta a todo junto, salvo que derive, que haya agendado o cambiado una cita, o que ya se haya descartado la anterior.

## 3. Fuera de alcance
Menús interactivos de WhatsApp (fase siguiente), coexistencia con la app WhatsApp Business, Valkey y avisos al personal.

## 4. Pruebas
`test_agent_booking.py` (origen y filtro), `test_agent.py` (descarte, botones, contexto), `test_reminders.py` (ventana, horario y contexto) y `test_migrations.py`.
