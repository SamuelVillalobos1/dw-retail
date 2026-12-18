"""Genera los datos de la Cadena 2 (SQL Server) como un archivo T-SQL.

No necesita instalar nada (solo la biblioteca estándar de Python) ni conectarse a la base:
escribe `data-gen/output/sqlserver_cadena2.sql`, que se carga con sqlcmd dentro del contenedor.

    python data-gen/SqlServer/generar_sqlserver.py              # genera el archivo
    python data-gen/SqlServer/generar_sqlserver.py --dry-run    # genera y valida, sin escribir nada

OJO: el archivo generado BORRA todos los datos de la Cadena 2 antes de cargar los nuevos.
Se carga con la codificación UTF-8 (sqlcmd -f 65001) para que las tildes lleguen bien.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.ventas import FECHA_FIN, FECHA_INICIO, SEMILLA_VENTAS, generar, resumen  # noqa: E402

TAM_LOTE = 500        # SQL Server permite como máximo 1000 filas por INSERT ... VALUES


def lit(v) -> str:
    """Valor de Python -> literal de T-SQL."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, Decimal):
        return f"{v:.2f}"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, datetime):
        return f"'{v:%Y-%m-%dT%H:%M:%S}'"
    if isinstance(v, date):
        return f"'{v:%Y-%m-%d}'"
    return "N'" + str(v).replace("'", "''") + "'"       # N'...' = Unicode (NVARCHAR)


def carga(tabla: str, columnas: list[str], filas) -> list[str]:
    """Una tabla con identidad: IDENTITY_INSERT ON, INSERT en lotes (cada uno termina en GO), OFF."""
    p = [f"SET IDENTITY_INSERT dbo.{tabla} ON;", "GO"]
    for i in range(0, len(filas), TAM_LOTE):
        cuerpo = ",\n".join("(" + ", ".join(lit(x) for x in f) + ")" for f in filas[i:i + TAM_LOTE])
        p += [f"INSERT INTO dbo.{tabla} ({', '.join(columnas)}) VALUES\n{cuerpo};", "GO"]
    p += [f"SET IDENTITY_INSERT dbo.{tabla} OFF;", "GO"]
    return p


def utc(local: datetime) -> datetime:
    return local + timedelta(hours=6)       # Costa Rica es UTC-6 todo el año


def construir_sql(d) -> str:
    tablas = ["CanalVenta", "Familia", "Distribuidor", "Sucursal", "Cliente", "Articulo",
              "Factura", "FacturaLinea"]
    p: list[str] = [
        "-- Generado por data-gen/SqlServer/generar_sqlserver.py. No editar a mano.",
        "-- Borra los datos de la Cadena 2 y carga el conjunto completo en una sola transacción.",
        "SET NOCOUNT ON;",
        "SET XACT_ABORT ON;",
        "BEGIN TRANSACTION;",
        "GO",
        "DELETE FROM dbo.FacturaLinea; DELETE FROM dbo.Factura; DELETE FROM dbo.Articulo;",
        "DELETE FROM dbo.Cliente; DELETE FROM dbo.Sucursal; DELETE FROM dbo.Distribuidor;",
        "DELETE FROM dbo.Familia; DELETE FROM dbo.CanalVenta;",
        "GO",
    ]
    p += carga("CanalVenta", ["IdCanal", "NombreCanal"], d.canales)
    p += carga("Familia", ["IdFamilia", "NombreFamilia"], d.categorias)
    p += carga("Distribuidor", ["IdDistribuidor", "RazonSocial", "Pais", "Contacto"], d.proveedores)
    p += carga("Sucursal", ["IdSucursal", "NombreSucursal", "Provincia", "Canton", "Direccion"], d.tiendas)
    p += carga("Cliente", ["IdCliente", "NombreCompleto", "Correo", "Provincia", "FechaAlta"], d.clientes)
    p += carga("Articulo", ["IdArticulo", "Codigo", "Descripcion", "IdFamilia", "IdDistribuidor",
                            "CostoUnit", "PrecioVenta", "Activo"], d.productos)
    p += carga("Factura", ["IdFactura", "FechaHora", "IdSucursal", "IdCanal", "IdCliente", "MontoTotal",
                           "FechaCreacion", "Eliminado"],
               [(v.id, v.fecha, v.tienda_id, v.canal_id, v.cliente_id, v.total, utc(v.fecha), v.anulada)
                for v in d.ventas])
    p += carga("FacturaLinea", ["IdLinea", "IdFactura", "IdArticulo", "Cantidad", "PrecioUnit",
                                "FechaCreacion", "Eliminado"],
               [(l.id, v.id, l.producto_id, l.cantidad, l.precio, utc(v.fecha), v.anulada)
                for v in d.ventas for l in v.lineas])
    p += ["COMMIT TRANSACTION;", "GO",
          " UNION ALL ".join(f"SELECT '{t}' AS tabla, COUNT(*) AS filas FROM dbo.{t}" for t in tablas) + ";",
          "GO"]
    return "\n".join(p) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="Genera los datos de la Cadena 2 (SQL Server).")
    ap.add_argument("--ventas", type=int, default=10_000, help="cantidad de ventas (por defecto 10000)")
    ap.add_argument("--semilla", type=int, default=SEMILLA_VENTAS)
    ap.add_argument("--desde", type=date.fromisoformat, default=FECHA_INICIO)
    ap.add_argument("--hasta", type=date.fromisoformat, default=FECHA_FIN)
    ap.add_argument("--salida", type=Path,
                    default=Path(__file__).resolve().parents[1] / "output" / "sqlserver_cadena2.sql")
    ap.add_argument("--dry-run", action="store_true", help="genera y valida sin escribir el archivo")
    a = ap.parse_args()

    d = generar("ss", a.ventas, a.semilla, a.desde, a.hasta)
    print("\n".join(resumen(d)))
    if a.dry_run:
        print("dry-run: no se escribió ningún archivo")
        return
    a.salida.parent.mkdir(parents=True, exist_ok=True)
    a.salida.write_text(construir_sql(d), encoding="utf-8", newline="\n")
    print(f"archivo: {a.salida} ({a.salida.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
