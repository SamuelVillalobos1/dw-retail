"""Lectura de la configuración desde el archivo .env de la raíz del repo."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[2]


def cargar_env() -> None:
    """Carga el .env. Una variable que ya exista en el entorno tiene prioridad (útil en CI)."""
    load_dotenv(RAIZ / ".env")


def requerida(nombre: str) -> str:
    """Valor de una variable obligatoria; si falta, termina con un mensaje claro."""
    valor = os.environ.get(nombre)
    if not valor:
        raise SystemExit(f"Falta la variable {nombre}. Revisa tu .env (guía: .env.example).")
    return valor
