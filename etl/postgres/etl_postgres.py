"""ETL incremental de la Cadena 1 (PostgreSQL): extraer, transformar y enviar.

    python etl/postgres/etl_postgres.py --tipo-cambio-fijo 510                # lo nuevo desde la última vez
    python etl/postgres/etl_postgres.py --tipo-cambio-fijo 510 --dry-run      # muestra, sin enviar nada
    python etl/postgres/etl_postgres.py --tipo-cambio-fijo 510 --reiniciar    # vuelve a leer todo

Por ahora los lotes se guardan como JSON en etl/output/etl_postgres/<corrida>/. El envío a la API
de ingesta se agrega cuando se acuerde el contrato.
"""

from __future__ import annotations

import argparse
import json
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # para poder importar etl/common

import psycopg2  # noqa: E402

from common import tipo_cambio  # noqa: E402
from common.destino import DestinoArchivos, enviar_en_lotes  # noqa: E402
from common.entorno import RAIZ, cargar_env, requerida  # noqa: E402
from common.watermark import WatermarkArchivo  # noqa: E402
from extraer import Extraccion, conectar, extraer  # noqa: E402
from transformar import CanalDesconocido, Transformado, fechas_por_convertir, transformar  # noqa: E402

PIPELINE = "etl_postgres"
SALIDA = RAIZ / "etl" / "output" / PIPELINE
INICIO = datetime(1970, 1, 1, tzinfo=timezone.utc)     # "todavía no he leído nada"
ENTIDADES = ("clientes", "tiendas", "productos", "ventas")   # las ventas van al final: usan las demás


def leer_argumentos() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="ETL incremental de la Cadena 1 (PostgreSQL).")
    ap.add_argument("--reiniciar", action="store_true", help="ignora el watermark y vuelve a leer todo")
    ap.add_argument("--dry-run", action="store_true",
                    help="extrae y transforma, pero no envía ni avanza el watermark")
    ap.add_argument("--margen-seg", type=int, default=5,
                    help="segundos recientes que se dejan para la próxima corrida (por defecto 5)")
    ap.add_argument("--ejemplos", type=int, default=0, help="filas de muestra por entidad")
    fuente = ap.add_mutually_exclusive_group(required=True)
    fuente.add_argument("--tipo-cambio-fijo", type=tipo_cambio.a_tipo_cambio,
                        help="mismo tipo de cambio para todas las fechas (solo para pruebas)")
    fuente.add_argument("--tipo-cambio-archivo", type=Path,
                        help='JSON con el tipo de cambio por fecha: {"2024-01-02": 523.45}')
    return ap.parse_args()


def leer_postgres(desde: datetime, margen_seg: int) -> Extraccion:
    try:
        con = conectar()
    except (psycopg2.OperationalError, UnicodeDecodeError) as error:
        # UnicodeDecodeError: en Windows en español, psycopg2 a veces no puede leer el mensaje del error
        raise SystemExit("No me pude conectar a PostgreSQL. Revisa que postgres_cadena1 esté encendido "
                         f"y los datos PG_ de tu .env.\nDetalle: {error}")
    with closing(con):
        return extraer(con, desde, margen_seg)


def convertir(e: Extraccion, a: argparse.Namespace) -> Transformado:
    if a.tipo_cambio_archivo:
        tabla = tipo_cambio.desde_archivo(a.tipo_cambio_archivo)
    else:
        tabla = tipo_cambio.fijo(a.tipo_cambio_fijo, fechas_por_convertir(e.ventas))
    return transformar(e, tabla, carga_inicial=e.desde == INICIO)


def mostrar(e: Extraccion, t: Transformado, ejemplos: int) -> None:
    print("desde: " + ("el inicio (carga inicial)" if e.desde == INICIO else e.desde.isoformat()))
    print(f"corte: {e.hasta.isoformat()}")
    for entidad in ENTIDADES:
        filas = getattr(t, entidad)
        print(f"{entidad}: {len(filas)} filas")
        for fila in filas[:ejemplos]:
            print("  " + json.dumps(fila, ensure_ascii=False, default=str))
    print(f"total de unidades: {sum(v['unidades'] for v in t.ventas)}")
    print(f"total en colones:  {sum(v['monto_crc'] for v in e.ventas)}")
    print(f"total en dólares:  {sum(v['monto_total_ventas'] for v in t.ventas)}")


def main() -> None:
    a = leer_argumentos()
    cargar_env()
    tam_lote = int(requerida("BATCH_SIZE"))
    watermark = WatermarkArchivo(SALIDA / "watermark.json")

    guardado = None if a.reiniciar else watermark.leer()
    desde = datetime.fromisoformat(guardado) if guardado else INICIO

    extraido = leer_postgres(desde, a.margen_seg)
    try:
        transformado = convertir(extraido, a)
    except (tipo_cambio.FaltaTipoCambio, CanalDesconocido, OSError, ValueError) as error:
        raise SystemExit(f"El ETL se detuvo: no se envió nada y el watermark no avanzó. {error}")
    mostrar(extraido, transformado, a.ejemplos)

    if a.dry_run:
        print("dry-run: no se envió nada y el watermark no avanzó")
        return

    carpeta = SALIDA / f"{extraido.hasta.astimezone():%Y%m%d_%H%M%S}"
    destino = DestinoArchivos(carpeta, PIPELINE)
    lotes = sum(enviar_en_lotes(destino, entidad, getattr(transformado, entidad), tam_lote)
                for entidad in ENTIDADES)
    print(f"lotes enviados: {lotes}" + (f" (en {carpeta})" if lotes else ""))

    # Siempre al final: si algo falla antes, la próxima corrida vuelve a leer lo mismo y no se pierde nada.
    watermark.guardar(extraido.hasta.isoformat())
    print("watermark guardado")


if __name__ == "__main__":
    main()
