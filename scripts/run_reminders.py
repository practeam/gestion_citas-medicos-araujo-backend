"""Proceso de recordatorios de citas (spec 28): programador (cada hora, 07:00-20:00) y worker de la cola.

    python scripts/run_reminders.py run         # programador + worker en un proceso
    python scripts/run_reminders.py scheduler   # solo el programador
    python scripts/run_reminders.py worker      # solo el worker (puede haber varios)
    python scripts/run_reminders.py enqueue     # busca y encola una vez (prueba manual)

Se ejecuta aparte de `uvicorn`. Requiere las migraciones aplicadas y la configuración de WhatsApp.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.modules.reminders.reminder_worker import main  # noqa: E402

if __name__ == "__main__":
    main()
