import os

# Debe fijarse antes de importar la aplicación: Settings exige DATABASE_URL.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost:5432/test")
