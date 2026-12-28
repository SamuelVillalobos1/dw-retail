"""Parte 2 del ETL de la Cadena 1: pasar lo extraído al idioma del warehouse.

  * Canales: de los nombres de la Cadena 1 a web, tienda, app o marketplace.
  * Ventas: de colones a dólares, con el tipo de cambio del día de la venta.
  * Productos: precio y costo se quedan en colones. Convertirlos con un tipo de cambio que varía
    a diario haría parecer que el precio cambió, y crearía versiones falsas.

Son funciones puras: no se conectan a nada, así que se pueden probar sin base de datos.
La forma de las filas sigue el borrador del contrato de la API (pendiente de acordar con Isaac).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from common.tipo_cambio import exigir_fechas
from extraer import Extraccion

CADENA = "Cadena 1"
CADENA_ORIGEN = "PostgreSQL"
MONEDA = "CRC"
HISTORIAL_DESDE = date(2024, 1, 1)               # primer día con ventas
COSTA_RICA = timezone(timedelta(hours=-6))       # no tiene horario de verano
CENTAVO = Decimal("0.01")

CANALES = {
    "Tienda física": "tienda",
    "Sitio web": "web",
    "App móvil": "app",
    "Marketplace": "marketplace",
}


class CanalDesconocido(Exception):
    """La cadena tiene un canal que no está en CANALES."""


@dataclass
class Transformado:
    clientes: list[dict]
    tiendas: list[dict]
    productos: list[dict]
    ventas: list[dict]


def fechas_por_convertir(ventas: list[dict]) -> set[date]:
    """Las ventas anuladas (0 unidades) valen 0 en cualquier moneda: no necesitan tipo de cambio."""
    return {v["fecha"] for v in ventas if v["unidades"] > 0}


def transformar_cliente(c: dict) -> dict:
    return {"correo": c["email"].lower(), "nombre": c["nombre"], "fecha_afiliacion": c["fecha_registro"]}


def transformar_tienda(t: dict) -> dict:
    ubicacion = ", ".join(x for x in (t["provincia"], t["canton"]) if x)
    return {"cadena": CADENA, "nombre": t["nombre"], "ubicacion": ubicacion}


def transformar_producto(p: dict, carga_inicial: bool) -> dict:
    # En la carga inicial no se sabe desde cuándo rige el precio: se usa el inicio del historial
    # para que las ventas viejas encuentren una versión. Después, el día en que cambió.
    vigente_desde = HISTORIAL_DESDE if carga_inicial else p["updated_at"].astimezone(COSTA_RICA).date()
    return {"cadena_origen": CADENA_ORIGEN, "producto_id_origen": p["producto_id"], "sku": p["sku"],
            "nombre": p["nombre"], "categorias": [p["categoria"]], "precio": p["precio"],
            "costo": p["costo"], "moneda": MONEDA, "vigente_desde": vigente_desde}


def transformar_venta(v: dict, tipo_cambio: dict[date, Decimal]) -> dict:
    if v["canal"] not in CANALES:
        raise CanalDesconocido(f"Canal desconocido: {v['canal']!r}. Agrégalo a CANALES en transformar.py.")
    if v["unidades"] > 0:
        # Se redondea una sola vez, sobre el total de la fila
        monto_usd = (v["monto_crc"] / tipo_cambio[v["fecha"]]).quantize(CENTAVO, ROUND_HALF_UP)
    else:
        monto_usd = Decimal("0.00")
    correo = v["cliente_email"]
    return {"fecha": v["fecha"],
            "cliente": {"correo": correo.lower()} if correo else None,
            "tienda": {"cadena": CADENA, "nombre": v["tienda"]},
            "canal": CANALES[v["canal"]],
            "producto": {"cadena_origen": CADENA_ORIGEN, "producto_id_origen": v["producto_id"],
                         "sku": v["sku"], "nombre": v["producto"]},
            "unidades": v["unidades"],
            "monto_total_ventas": monto_usd,
            "cantidad_facturas": v["cantidad_facturas"]}


def transformar(e: Extraccion, tipo_cambio: dict[date, Decimal], carga_inicial: bool) -> Transformado:
    exigir_fechas(fechas_por_convertir(e.ventas), tipo_cambio)
    return Transformado(
        clientes=[transformar_cliente(c) for c in e.clientes],
        tiendas=[transformar_tienda(t) for t in e.tiendas],
        productos=[transformar_producto(p, carga_inicial) for p in e.productos],
        ventas=[transformar_venta(v, tipo_cambio) for v in e.ventas])
