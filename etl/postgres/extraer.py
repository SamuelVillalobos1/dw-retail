"""Parte 1 del ETL de la Cadena 1: extraer de PostgreSQL solo lo que cambió.

Se lee el rango [desde, hasta) de updated_at:
  * desde = watermark: hasta dónde llegó la corrida anterior.
  * hasta = hora de corte de esta corrida (ver hora_de_corte).

Aquí no se transforma nada: los montos salen en colones y los canales con el nombre de la Cadena 1.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import psycopg2
from psycopg2.extras import RealDictCursor

from common.entorno import requerida

SQL_CLIENTES = """
SELECT cliente_id, email, nombre, fecha_registro
FROM cliente
WHERE updated_at >= %(desde)s AND updated_at < %(hasta)s
ORDER BY cliente_id
"""

SQL_TIENDAS = """
SELECT tienda_id, nombre, provincia, canton
FROM tienda
WHERE updated_at >= %(desde)s AND updated_at < %(hasta)s
ORDER BY tienda_id
"""

# El nombre de la categoría viaja con el producto: si cambia la categoría, también hay que reenviarlo.
SQL_PRODUCTOS = """
SELECT p.producto_id, p.sku, p.nombre, c.nombre AS categoria, p.precio, p.costo,
       GREATEST(p.updated_at, c.updated_at) AS updated_at
FROM producto p
JOIN categoria c ON c.categoria_id = p.categoria_id
WHERE (p.updated_at >= %(desde)s AND p.updated_at < %(hasta)s)
   OR (c.updated_at >= %(desde)s AND c.updated_at < %(hasta)s)
ORDER BY p.producto_id
"""

# Una fila = cliente + día + tienda + canal + producto (el grano de fact_ventas).
# HAVING deja solo los grupos donde cambió algo, pero los totales se calculan con TODAS las líneas
# del grupo. Así el warehouse puede reemplazar la fila en vez de sumarle, y reenviarla no infla nada.
# Si todas las líneas del grupo están anuladas, sale con unidades = 0.
# Recorre las tablas completas en cada corrida: con ~34 000 líneas no pesa; con millones habría
# que buscar primero los grupos cambiados usando los índices de updated_at.
SQL_VENTAS = """
WITH granos AS (
    SELECT (v.fecha_venta AT TIME ZONE 'America/Costa_Rica')::date AS fecha,
           v.cliente_id, v.tienda_id, v.canal_id, d.producto_id,
           COALESCE(SUM(d.cantidad)
                    FILTER (WHERE NOT v.is_deleted AND NOT d.is_deleted), 0) AS unidades,
           COALESCE(SUM(d.cantidad * d.precio_unitario)
                    FILTER (WHERE NOT v.is_deleted AND NOT d.is_deleted), 0) AS monto_crc,
           COUNT(DISTINCT v.venta_id)
                    FILTER (WHERE NOT v.is_deleted AND NOT d.is_deleted) AS cantidad_facturas
    FROM detalle_venta d
    JOIN venta v ON v.venta_id = d.venta_id
    GROUP BY 1, 2, 3, 4, 5
    HAVING bool_or((v.updated_at >= %(desde)s AND v.updated_at < %(hasta)s)
                OR (d.updated_at >= %(desde)s AND d.updated_at < %(hasta)s))
)
SELECT g.fecha, cl.email AS cliente_email, t.nombre AS tienda, ca.nombre AS canal,
       g.producto_id, p.sku, p.nombre AS producto,
       g.unidades, g.monto_crc, g.cantidad_facturas
FROM granos g
JOIN tienda t       ON t.tienda_id = g.tienda_id
JOIN canal_venta ca ON ca.canal_id = g.canal_id
JOIN producto p     ON p.producto_id = g.producto_id
LEFT JOIN cliente cl ON cl.cliente_id = g.cliente_id   -- LEFT: hay ventas sin cliente
ORDER BY g.fecha, g.tienda_id, g.canal_id, g.cliente_id, g.producto_id
"""


@dataclass
class Extraccion:
    desde: datetime
    hasta: datetime            # será el nuevo watermark cuando todo se haya enviado bien
    clientes: list[dict]
    tiendas: list[dict]
    productos: list[dict]
    ventas: list[dict]


def conectar():
    """Conexión de solo lectura en la que todas las consultas ven la misma foto de la base."""
    con = psycopg2.connect(
        host=requerida("PG_HOST"), port=requerida("PG_PORT"), dbname=requerida("PG_DB"),
        user=requerida("PG_USER"), password=requerida("PG_PASSWORD"), connect_timeout=10)
    con.set_session(isolation_level="REPEATABLE READ", readonly=True)
    return con


def hora_de_corte(cur, margen_seg: int) -> datetime:
    """Hora de la base (no la de esta computadora) menos un margen.

    El margen cubre cambios que ya tienen updated_at pero aún no se confirman (COMMIT): quedan para
    la próxima corrida. Una transacción que tarde más que el margen en confirmar sí podría perderse.
    """
    cur.execute("SELECT clock_timestamp() - make_interval(secs => %(margen)s) AS corte",
                {"margen": margen_seg})
    return cur.fetchone()["corte"]


def extraer(con, desde: datetime, margen_seg: int = 5) -> Extraccion:
    with con.cursor(cursor_factory=RealDictCursor) as cur:
        hasta = hora_de_corte(cur, margen_seg)

        def leer(sql: str) -> list[dict]:
            cur.execute(sql, {"desde": desde, "hasta": hasta})
            return [dict(fila) for fila in cur.fetchall()]

        return Extraccion(desde, hasta, leer(SQL_CLIENTES), leer(SQL_TIENDAS),
                          leer(SQL_PRODUCTOS), leer(SQL_VENTAS))
