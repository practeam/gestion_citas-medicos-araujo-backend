# Sistema de Gestión Odontológica

Backend en FastAPI + PostgreSQL. Arquitectura y estructura: [docs/architecture/backend-architecture.md](docs/architecture/backend-architecture.md). Especificaciones: [specs/README.md](specs/README.md).

## Ejecución local

```
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
copy .env.example .env      # completar DATABASE_URL y JWT_SECRET_KEY (WhatsApp y R2 son opcionales)
alembic upgrade head        # crea las 23 tablas en PostgreSQL (incluye message_media)
python scripts/seed_security.py   # rol admin, permisos y administrador inicial (idempotente)
uvicorn app.main:app --reload --app-dir src
```

La documentación interactiva de la API queda en `http://localhost:8000/docs` (botón *Authorize* con el JWT de `POST /api/v1/auth/login`). Credenciales iniciales: `admin@amin.com` / `admin123` (cámbielas). Detalle: [docs/modules/auth.md](docs/modules/auth.md).

## Pruebas

```
python -m pytest
```

## Migraciones

- Aplicar: `alembic upgrade head`
- Revertir la última: `alembic downgrade -1`
- Ver el SQL sin ejecutarlo: `alembic upgrade head --sql`

## WhatsApp y Cloudflare R2

La mensajería de WhatsApp (spec 25) necesita las variables `WHATSAPP_*` y `R2_*` de `.env.example`; sin ellas esa parte responde 503 y el resto de la API funciona. Configuración en Meta y Cloudflare, ejecución y pruebas: [docs/integrations/whatsapp-cloud-api.md](docs/integrations/whatsapp-cloud-api.md) y [docs/integrations/cloudflare-r2.md](docs/integrations/cloudflare-r2.md).
