import os

# Debe fijarse antes de importar la aplicación: Settings exige estas variables.
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost:5432/test")
os.environ.setdefault("JWT_SECRET_KEY", "clave-de-pruebas-con-mas-de-32-caracteres-0123456789")
