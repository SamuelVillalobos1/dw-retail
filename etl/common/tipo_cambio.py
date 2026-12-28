"""Tipo de cambio (colones por dólar) que usan los ETL para convertir a dólares.

Todas las fuentes devuelven lo mismo: {fecha: colones por dólar}. Por ahora hay dos, para pruebas.
La definitiva será la API de ingesta (GET /tipo-cambio), cuando se acuerde el contrato.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


class FaltaTipoCambio(Exception):
    """Hay ventas en fechas sin tipo de cambio."""


def a_tipo_cambio(valor) -> Decimal:
    try:
        numero = Decimal(str(valor))
    except InvalidOperation:
        raise ValueError(f"tipo de cambio inválido: {valor!r}") from None
    if not numero.is_finite() or numero <= 0:
        raise ValueError(f"el tipo de cambio debe ser mayor que 0: {valor!r}")
    return numero


def fijo(valor: Decimal, fechas: Iterable[date]) -> dict[date, Decimal]:
    """El mismo valor para todas las fechas."""
    return {f: valor for f in fechas}


def desde_archivo(ruta: Path) -> dict[date, Decimal]:
    """Lee un JSON como {"2024-01-02": 523.45, "2024-01-03": 522.10}."""
    # utf-8-sig: acepta también los archivos que PowerShell guarda con BOM
    crudo = json.loads(ruta.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    return {date.fromisoformat(fecha): a_tipo_cambio(valor) for fecha, valor in crudo.items()}


def exigir_fechas(fechas: Iterable[date], tabla: dict[date, Decimal]) -> None:
    """Falla si falta alguna fecha: saltarse esas ventas las perdería sin que nadie se entere."""
    faltan = sorted(set(fechas) - tabla.keys())
    if faltan:
        raise FaltaTipoCambio(f"Falta el tipo de cambio de {len(faltan)} fecha(s), "
                              f"de {faltan[0]} a {faltan[-1]}.")
