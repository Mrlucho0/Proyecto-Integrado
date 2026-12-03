"""Configuración para pytest: valores de prueba (no son secretos reales) y luego la configuración normal."""
import os

os.environ.setdefault("DJANGO_SECRET_KEY", "clave-solo-para-pruebas")
os.environ.setdefault("POSTGRES_PASSWORD", "clave_local_123")
os.environ.setdefault("CLAVE_CIFRADO", "q8bUoS8lBLiQqFqhkTldxv8UOg0J1Y0d8yq3Zw0kVQE=")
os.environ["USAR_HTTPS"] = "False"

from .settings import *  # noqa: E402,F401,F403

# Argon2 es lento a propósito; en las pruebas se mantiene para verificar el algoritmo real.
