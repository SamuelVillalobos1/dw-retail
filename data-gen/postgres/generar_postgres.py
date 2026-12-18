"""Genera los datos de la Cadena 1 (PostgreSQL) como un archivo SQL.

No necesita instalar nada (solo la biblioteca estándar de Python) ni conectarse a la base:
escribe `data-gen/output/postgres_cadena1.sql`, que se carga con psql dentro del contenedor.

    python data-gen/Postgres/generar_postgres.py              # genera el archivo
    python data-gen/Postgres/generar_postgres.py --dry-run    # genera y valida, sin escribir nada

OJO: el archivo generado BORRA todos los datos de la Cadena 1 antes de cargar los nuevos.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.ventas import FECHA_FIN, FECHA_INICIO, SEMILLA_VENTAS, generar, resumen  # noqa: E402

TAM_LOTE = 500


def lit(v) -> str:
    """Valor de Python -> literal de PostgreSQL."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, Decimal):
        return f"{v:.2f}"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, datetime):          # hora local de Costa Rica (UTC-6)
        return f"'{v:%Y-%m-%d %H:%M:%S}-06'"
    if isinstance(v, date):
        return f"'{v:%Y-%m-%d}'"
    return "'" + str(v).replace("'", "''") + "'"


def inserts(tabla: str, columnas: list[str], filas) -> list[str]:
    salida = []
    for i in range(0, len(filas), TAM_LOTE):
        cuerpo = ",\n".join("(" + ", ".join(lit(x) for x in f) + ")" for f in filas[i:i + TAM_LOTE])
        salida.append(f"INSERT INTO {tabla} ({', '.join(columnas)}) VALUES\n{cuerpo};")
    return salida


def construir_sql(d) -> str:
    p: list[str] = [
        "-- Generado por data-gen/Postgres/generar_postgres.py. No editar a mano.",
        "-- Borra los datos de la Cadena 1 y carga el conjunto completo en una sola transacción.",
        "BEGIN;",
        "TRUNCATE detalle_venta, venta, producto, cliente, tienda, proveedor, categoria, canal_venta"
        " RESTART IDENTITY CASCADE;",
    ]
    p += inserts("canal_venta", ["canal_id", "nombre"], d.canales)
    p += inserts("categoria", ["categoria_id", "nombre"], d.categorias)
    p += inserts("proveedor", ["proveedor_id", "nombre", "pais", "contacto"], d.proveedores)
    p += inserts("tienda", ["tienda_id", "nombre", "provincia", "canton", "direccion"], d.tiendas)
    p += inserts("cliente", ["cliente_id", "nombre", "email", "provincia", "fecha_registro"], d.clientes)
    p += inserts("producto", ["producto_id", "sku", "nombre", "categoria_id", "proveedor_id",
                              "costo", "precio", "activo"], d.productos)
    p += inserts("venta", ["venta_id", "fecha_venta", "tienda_id", "canal_id", "cliente_id", "total",
                           "created_at", "is_deleted"],
                 [(v.id, v.fecha, v.tienda_id, v.canal_id, v.cliente_id, v.total, v.fecha, v.anulada)
                  for v in d.ventas])
    p += inserts("detalle_venta", ["detalle_id", "venta_id", "producto_id", "cantidad", "precio_unitario",
                                   "created_at", "is_deleted"],
                 [(l.id, v.id, l.producto_id, l.cantidad, l.precio, v.fecha, v.anulada)
                  for v in d.ventas for l in v.lineas])
    # Como las llaves se cargaron explícitas, hay que avanzar las secuencias
    tablas = [("canal_venta", "canal_id"), ("categoria", "categoria_id"), ("proveedor", "proveedor_id"),
              ("tienda", "tienda_id"), ("cliente", "cliente_id"), ("producto", "producto_id"),
              ("venta", "venta_id"), ("detalle_venta", "detalle_id")]
    p.append("DO $$ BEGIN")
    for t, c in tablas:
        p.append(f"    PERFORM setval(pg_get_serial_sequence('{t}', '{c}'), (SELECT MAX({c}) FROM {t}));")
    p.append("END $$;")
    p.append("COMMIT;")
    p.append(" UNION ALL ".join(f"SELECT '{t}' AS tabla, COUNT(*) AS filas FROM {t}" for t, _ in tablas) + ";")
    return "\n".join(p) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="Genera los datos de la Cadena 1 (PostgreSQL).")
    ap.add_argument("--ventas", type=int, default=10_000, help="cantidad de ventas (por defecto 10000)")
    ap.add_argument("--semilla", type=int, default=SEMILLA_VENTAS)
    ap.add_argument("--desde", type=date.fromisoformat, default=FECHA_INICIO)
    ap.add_argument("--hasta", type=date.fromisoformat, default=FECHA_FIN)
    ap.add_argument("--salida", type=Path,
                    default=Path(__file__).resolve().parents[1] / "output" / "postgres_cadena1.sql")
    ap.add_argument("--dry-run", action="store_true", help="genera y valida sin escribir el archivo")
    a = ap.parse_args()

    d = generar("pg", a.ventas, a.semilla, a.desde, a.hasta)
    print("\n".join(resumen(d)))
    if a.dry_run:
        print("dry-run: no se escribió ningún archivo")
        return
    a.salida.parent.mkdir(parents=True, exist_ok=True)
    a.salida.write_text(construir_sql(d), encoding="utf-8", newline="\n")
    print(f"archivo: {a.salida} ({a.salida.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
