"""Worker del agente conversacional (fuera del servidor HTTP), spec 29 §6.6.

- `run` / `worker`: procesa la cola persistente (tabla `agent_job`) y recupera conversaciones sin respuesta.
- `once`: un único ciclo (pruebas manuales).

La cola vive en PostgreSQL: sobrevive a reinicios y varios workers pueden convivir, porque cada trabajo se
toma con un cambio de estado atómico. No usa `BackgroundTasks` ni estado en memoria.

    python -m app.modules.agent.agent_worker run
"""

import argparse
import logging
import signal
import threading
import time

from app.core.config import get_settings
from app.core.logging.logging_config import configure_logging
from app.modules.agent.agent_constants import ORPHAN_SCAN_EVERY
from app.modules.agent.agent_dependencies import build_agent, build_run_service
from app.shared.database.session import SessionLocal

logger = logging.getLogger(__name__)


def run_cycle(agent, scan_orphans: bool) -> int:
    with SessionLocal() as session:
        service = build_run_service(session, agent)
        if scan_orphans:
            service.recover_orphans()
        return service.process_queue()


def run_worker(stop: threading.Event) -> None:
    settings = get_settings()
    if not settings.agent_enabled:
        logger.warning("Agent worker idle: AGENT_ENABLED is false", extra={"event": "agent.worker_disabled"})
        stop.wait()
        return
    agent = build_agent(settings)  # falla aquí, con un mensaje claro, si la configuración del modelo es inválida
    logger.info("Agent worker started", extra={"event": "agent.worker_started"})
    last_scan = 0.0
    while not stop.is_set():
        claimed = 0
        try:
            now = time.monotonic()
            scan = now - last_scan >= ORPHAN_SCAN_EVERY.total_seconds()
            if scan:
                last_scan = now
            claimed = run_cycle(agent, scan)
        except Exception:  # noqa: BLE001 - p. ej. la base de datos no responde: se reintenta en el siguiente ciclo
            logger.exception("Agent worker cycle failed", extra={"event": "agent.worker_cycle_failed"})
        if claimed == 0:
            stop.wait(settings.agent_worker_poll_seconds)
    logger.info("Agent worker stopped", extra={"event": "agent.worker_stopped"})


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Agente conversacional de WhatsApp (spec 29)")
    parser.add_argument("command", choices=("run", "worker", "once"))
    command = parser.parse_args(argv).command
    settings = get_settings()
    configure_logging(settings.log_level)

    if command == "once":
        run_cycle(build_agent(settings), scan_orphans=True)
        return

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    run_worker(stop)


if __name__ == "__main__":
    main()
