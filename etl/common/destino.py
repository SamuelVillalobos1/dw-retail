"""A dónde manda el ETL las filas ya transformadas, en lotes.

Por ahora hay un solo destino, archivos JSON para revisar. Cuando se acuerde el contrato de la API
se agrega otro con el mismo método `enviar`, que haga POST de este mismo cuerpo.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path


def en_lotes(filas: list[dict], tam: int) -> Iterator[list[dict]]:
    for i in range(0, len(filas), tam):
        yield filas[i:i + tam]


class DestinoArchivos:
    def __init__(self, carpeta: Path, pipeline: str) -> None:
        self.carpeta = carpeta
        self.pipeline = pipeline

    def enviar(self, entidad: str, numero: int, filas: list[dict]) -> None:
        self.carpeta.mkdir(parents=True, exist_ok=True)
        cuerpo = {"pipeline": self.pipeline, "lote": numero, "filas": filas}
        # default=str: fechas y montos van como texto ("9.35"), así no pierden precisión
        texto = json.dumps(cuerpo, ensure_ascii=False, indent=1, default=str)
        (self.carpeta / f"{entidad}_{numero:04d}.json").write_text(texto, encoding="utf-8")


def enviar_en_lotes(destino, entidad: str, filas: list[dict], tam: int) -> int:
    """Envía todas las filas de una entidad y devuelve cuántos lotes fueron."""
    numero = 0
    for numero, lote in enumerate(en_lotes(filas, tam), start=1):
        destino.enviar(entidad, numero, lote)
    return numero
