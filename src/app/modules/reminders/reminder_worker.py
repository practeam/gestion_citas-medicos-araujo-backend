"""Proceso programado y worker de los recordatorios (fuera del servidor HTTP).

- `scheduler`: cada hora de 07:00 a 20:00 (`APP_TIMEZONE`) busca las citas de las próximas 24 horas y las encola.
- `worker`: procesa la cola persistente (tabla `appointment_reminder`) y realiza los envíos.
- `run`: ambos en un mismo proceso (desarrollo y despliegues pequeños).
- `enqueue`: ejecuta una vez la búsqueda y el encolado (pruebas manuales).

La cola vive en PostgreSQL: sobrevive a reinicios y varios workers pueden convivir, porque cada trabajo se
toma con un cambio de estado atómico. No usa `BackgroundTasks` ni estado en memoria.
"""

import argparse
import logging
import signal
import threading
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.core.logging.logging_config import configure_logging
from app.modules.reminders.reminder_constants import FIRST_RUN_HOUR, LAST_RUN_HOUR
from app.modules.reminders.reminder_dependencies import build_reminder_service
from app.shared.database.session import SessionLocal

logger = logging.getLogger(__name__)

SCHEDULER_TICK_SECONDS = 30


def next_run_at(now: datetime, time_zone: ZoneInfo) -> datetime:
    """Próxima hora en punto dentro del horario de envío local (siempre posterior a `now`), en UTC."""
    local = now.astimezone(time_zone)
    day, hour = local.date(), max(local.hour + 1, FIRST_RUN_HOUR)
    if hour > LAST_RUN_HOUR:
        day, hour = day + timedelta(days=1), FIRST_RUN_HOUR
    return datetime.combine(day, time(hour), tzinfo=time_zone).astimezone(timezone.utc)


def enqueue_once() -> None:
    with SessionLocal() as session:
        build_reminder_service(session).enqueue_due()


def run_scheduler(stop: threading.Event) -> None:
    time_zone = ZoneInfo(get_settings().app_timezone)
    while not stop.is_set():
        target = next_run_at(datetime.now(timezone.utc), time_zone)
        logger.info("Reminder scheduler waiting", extra={"event": "reminder.scheduler_waiting", "next_run": target.isoformat()})
        while not stop.is_set() and datetime.now(timezone.utc) < target:
            stop.wait(min(SCHEDULER_TICK_SECONDS, max((target - datetime.now(timezone.utc)).total_seconds(), 0.1)))
        if stop.is_set():
            return
        try:
            enqueue_once()
        except Exception:  # noqa: BLE001 - un fallo no debe impedir la siguiente ejecución
            logger.exception("Reminder enqueue failed", extra={"event": "reminder.enqueue_failed"})


def run_worker(stop: threading.Event) -> None:
    poll = get_settings().reminder_worker_poll_seconds
    logger.info("Reminder worker started", extra={"event": "reminder.worker_started"})
    while not stop.is_set():
        claimed = 0
        try:
            with SessionLocal() as session:
                claimed = build_reminder_service(session).process_queue().claimed
        except Exception:  # noqa: BLE001 - p. ej. la base de datos no responde: se reintenta en el siguiente ciclo
            logger.exception("Reminder worker cycle failed", extra={"event": "reminder.worker_cycle_failed"})
        if claimed == 0:
            stop.wait(poll)  # cola vacía: espera; si había trabajo, sigue de inmediato
    logger.info("Reminder worker stopped", extra={"event": "reminder.worker_stopped"})


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Recordatorios de citas (spec 28)")
    parser.add_argument("command", choices=("run", "scheduler", "worker", "enqueue"))
    command = parser.parse_args(argv).command
    configure_logging(get_settings().log_level)

    if command == "enqueue":
        enqueue_once()
        return

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    if command == "scheduler":
        run_scheduler(stop)
    elif command == "worker":
        run_worker(stop)
    else:
        scheduler = threading.Thread(target=run_scheduler, args=(stop,), daemon=True, name="reminder-scheduler")
        scheduler.start()
        run_worker(stop)
        scheduler.join(timeout=5)


if __name__ == "__main__":
    main()
