"""Carga controlada de los datos iniciales de seguridad (idempotente).

Crea/sincroniza el rol `admin`, el catálogo de permisos, sus asociaciones y el administrador inicial
(`ADMIN_EMAIL`/`ADMIN_PASSWORD`). Ejecútelo tras aplicar las migraciones y cada vez que se añadan
permisos nuevos al catálogo:

    python scripts/seed_security.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.core.config import get_settings  # noqa: E402
from app.core.logging.logging_config import configure_logging  # noqa: E402
from app.modules.auth.services.bootstrap_service import SecurityBootstrapService  # noqa: E402
from app.shared.database.session import SessionLocal  # noqa: E402


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    with SessionLocal() as session:
        SecurityBootstrapService(session).run(settings.admin_email, settings.admin_password)
    print(f"Seguridad inicializada. Administrador: {settings.admin_email}")


if __name__ == "__main__":
    main()
