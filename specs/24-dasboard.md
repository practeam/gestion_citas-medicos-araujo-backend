SPEC — Dashboard Odontológico

1. Objetivo

Implementar un Dashboard que permita visualizar rápidamente el estado general de la clínica mediante indicadores principales y gráficos estadísticos de pacientes y citas.

Antes de implementar:

Leer las skills completas relacionadas con arquitectura, backend, integración, schemas, repositories, services, testing y documentación.

Revisar los contratos OpenAPI disponibles y utilizarlos como fuente de verdad para la integración frontend-backend.

No inventar endpoints, contratos, schemas, métodos ni estructuras que no correspondan a la arquitectura existente.

Ten en cuenta que puede ser un modulo para en dasboard pero utilizar schemas, queries, etc de otros modulos

2. Cards principales

Mostrar cuatro cards superiores:

Card 1: Total de pacientes

Cantidad total de pacientes registrados.

Fuente: patient.

Contabilizar pacientes existentes hasta la fecha final del periodo seleccionado.

Card 2: Nuevos pacientes

Cantidad de pacientes registrados durante el periodo seleccionado.

Fuente: patient.registered_at.

Card 3: Total de citas

Cantidad de citas programadas dentro del periodo seleccionado.

Fuente: appointment.starts_at.

Incluir todos los estados de citas.

Card 4: Citas de hoy

Cantidad de citas cuya fecha corresponde al día actual de la clínica.

Fuente: appointment.starts_at.

Considerar todos los estados.

3. Gráficos

Implementar cinco gráficos:

Gráfico 1: Evolución de citas

Tipo: gráfico de líneas.

Mostrar cantidad de citas a lo largo del periodo seleccionado.

Fuente: appointment.starts_at.

Agrupación temporal configurable según el rango.

Gráfico 2: Evolución de pacientes

Tipo: gráfico de líneas.

Mostrar nuevos pacientes registrados a lo largo del periodo.

Fuente: patient.registered_at.

Agrupación temporal configurable según el rango.

Gráfico 3: Citas por estado

Tipo: gráfico circular.

Mostrar distribución de citas según:

pending: Pendiente.

confirmed: Confirmada.

completed: Completada.

cancelled: Cancelada.

Fuente: appointment.status.

Considerar únicamente citas del periodo seleccionado.

Gráfico 4: Pacientes registrados por mes

Tipo: gráfico de barras.

Mostrar cantidad de nuevos pacientes por mes.

Fuente: patient.registered_at.

Permitir visualizar la evolución mensual de los registros.

Gráfico 5: Citas por mes

Tipo: gráfico de barras.

Mostrar cantidad de citas por mes.

Fuente: appointment.starts_at.

Incluir todos los estados.

4. Filtros temporales

Incluir un selector de periodo que permita:

Mes actual.

Últimos 30 días.

Últimos 6 meses.

Año actual.

Rango personalizado.

Todos los indicadores y gráficos deben actualizarse según el periodo seleccionado, respetando las particularidades de cada métrica.

5. Reglas de implementación

Los conteos y agrupaciones deben ejecutarse en PostgreSQL.

Utilizar timezone configurado en clinic.time_zone.

Los rangos de fechas seleccionados deben ser inclusivos.

Las series temporales deben mantener continuidad y representar periodos vacíos con cero cuando corresponda.

Evitar consultas innecesarias, N+1 y duplicaciones causadas por JOIN.

Reutilizar índices existentes y justificar cualquier índice adicional.

Implementar schemas, endpoints, servicios y consultas conforme a las skills y arquitectura.

Aplicar JWT y RBAC mediante el permiso dashboard.read.

Documentar los contratos en OpenAPI.

Implementar pruebas de las agregaciones, rangos, timezone, estados y casos sin información.

7. Exclusiones

Todo lo no especificado en este alcance queda fuera del MVP. No implementar funcionalidades adicionales ni modificar módulos existentes fuera de lo estrictamente necesario para esta integración.