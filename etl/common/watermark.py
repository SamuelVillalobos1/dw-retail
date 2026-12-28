"""Recuerda hasta dónde leyó un ETL la última vez (el watermark).

Provisional: vive en un archivo local. El definitivo está en ctl.etl_watermark del warehouse y se
leerá a través de la API de ingesta cuando se acuerde el contrato.

El valor se guarda como texto porque cada fuente usa un tipo distinto (fecha en PostgreSQL,
número en SQL Server); cada ETL lo convierte al suyo.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class WatermarkArchivo:
    def __init__(self, ruta: Path) -> None:
        self.ruta = ruta

    def leer(self) -> str | None:
        """Último valor guardado, o None si el ETL nunca ha terminado una corrida."""
        if not self.ruta.exists():
            return None
        return json.loads(self.ruta.read_text(encoding="utf-8"))["ultimo_valor"]

    def guardar(self, valor: str) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        contenido = {"ultimo_valor": valor, "actualizado_en": datetime.now(timezone.utc).isoformat()}
        self.ruta.write_text(json.dumps(contenido, indent=2), encoding="utf-8")
