"""Imprime la matriz endpoint → permiso (tabla Markdown) a partir del OpenAPI de la aplicación.

    python scripts/export_permission_matrix.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://x:x@localhost:5432/x")  # no se conecta

from app.main import app  # noqa: E402

METHODS = ("get", "post", "put", "patch", "delete")


def main() -> None:
    rows = []
    for path, item in app.openapi()["paths"].items():
        for method in METHODS:
            operation = item.get(method)
            if operation is None:
                continue
            security = operation.get("security")
            scopes = sorted({s for req in security or [] for v in req.values() for s in v})
            access = ", ".join(f"`{s}`" for s in scopes) or ("JWT (sin permiso de negocio)" if security else "**Público**")
            rows.append((path.removeprefix("/api/v1"), method.upper(), access, operation.get("summary", "")))
    print("| Método | Ruta | Acceso | Operación |\n|---|---|---|---|")
    for path, method, access, summary in sorted(rows):
        print(f"| {method} | `{path}` | {access} | {summary} |")
    print(f"\nTotal de operaciones: {len(rows)}")


if __name__ == "__main__":
    main()
