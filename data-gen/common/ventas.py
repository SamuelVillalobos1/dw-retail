"""Generador de ventas para las cadenas en colones (PostgreSQL y SQL Server).

Construye en memoria un conjunto de datos coherente para una cadena: catálogos, productos del
catálogo compartido, clientes del padrón compartido y N ventas con sus líneas. Cada base lo
convierte después a su propio SQL (ver data-gen/Postgres y data-gen/SqlServer).

Patrones que se meten a propósito, para que los algoritmos de recomendación encuentren algo:
  * ~45 % de las ventas incluyen una canasta frecuente completa (catálogo.canastas_de).
  * Cada cliente tiene 2 categorías favoritas y la mitad de sus compras salen de ellas
    (da estructura al filtrado colaborativo item-based).
  * Estacionalidad: diciembre (aguinaldo) y noviembre fuertes cada año, fines de semana más que entre semana.
  * Algunos clientes compran mucho más que otros.

Todo es determinista: misma semilla y mismos parámetros, mismos datos.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from common.catalogo import CATEGORIAS, canastas_de, productos_de
from common.clientes import clientes_de

SEMILLA_VENTAS = 2026
FECHA_INICIO = date(2024, 1, 1)
FECHA_FIN = date(2026, 11, 30)
TIPO_CAMBIO_REFERENCIA = Decimal("510")     # colones por dólar, solo para fijar el nivel de precios

N_PROVEEDORES = 40
PROB_CANASTA = 0.45
PROB_CATEGORIA_FAVORITA = 0.55

PROVINCIAS_ORDEN = ["San José", "Alajuela", "Cartago", "Heredia", "Guanacaste", "Puntarenas", "Limón"]

# Configuración propia de cada cadena: mismo negocio, otro vocabulario.
CONFIG = {
    "pg": {
        "desplazamiento_semilla": 1,
        "categorias": {c: c for c in CATEGORIAS},
        "canales": [("Tienda física", 60), ("Sitio web", 20), ("App móvil", 12), ("Marketplace", 8)],
        "tiendas": [("Sucursal Escazú", "San José", "Escazú"),
                    ("Sucursal Desamparados", "San José", "Desamparados"),
                    ("Sucursal Alajuela Centro", "Alajuela", "Alajuela"),
                    ("Sucursal San Ramón", "Alajuela", "San Ramón"),
                    ("Sucursal Cartago Centro", "Cartago", "Cartago"),
                    ("Sucursal Heredia Centro", "Heredia", "Heredia"),
                    ("Sucursal Liberia", "Guanacaste", "Liberia"),
                    ("Sucursal Puntarenas Centro", "Puntarenas", "Puntarenas"),
                    ("Sucursal Limón Centro", "Limón", "Limón")],
        "variacion_tasa": Decimal("505"),
    },
    "ss": {
        "desplazamiento_semilla": 2,
        "categorias": {
            "Granos": "Granos y cereales", "Lácteos": "Productos lácteos",
            "Bebidas": "Bebidas y líquidos", "Limpieza": "Artículos de limpieza",
            "Cuidado personal": "Higiene y belleza", "Snacks": "Confitería y snacks",
            "Electrodomésticos": "Línea blanca y electro", "Hogar": "Hogar y cocina",
            "Oficina": "Papelería y oficina", "Ferretería": "Ferretería y construcción",
        },
        "canales": [("Mostrador", 60), ("Comercio electrónico", 20), ("Aplicación", 12),
                    ("Mercado en línea", 8)],
        "tiendas": [("Sucursal Curridabat", "San José", "Curridabat"),
                    ("Sucursal Tibás", "San José", "Tibás"),
                    ("Sucursal Grecia", "Alajuela", "Grecia"),
                    ("Sucursal Paraíso", "Cartago", "Paraíso"),
                    ("Sucursal Belén", "Heredia", "Belén"),
                    ("Sucursal Santa Ana", "San José", "Santa Ana"),
                    ("Sucursal Nicoya", "Guanacaste", "Nicoya"),
                    ("Sucursal Quepos", "Puntarenas", "Quepos"),
                    ("Sucursal Guápiles", "Limón", "Pococí")],
        "variacion_tasa": Decimal("515"),
    },
}

PESOS_TIENDA = [3, 2, 2, 1, 1, 2, 1, 1, 1]
FACTOR_MES = {1: 0.9, 2: 0.9, 3: 1.0, 4: 1.0, 5: 1.0, 6: 1.0, 7: 1.05, 8: 1.0, 9: 1.0, 10: 1.05,
              11: 1.25, 12: 1.6}
PESOS_HORA = [4, 6, 8, 9, 8, 7, 7, 8, 9, 8, 6, 3, 1]          # de 8:00 a 20:59
LINEAS_POR_VENTA = [(1, 18), (2, 24), (3, 20), (4, 14), (5, 9), (6, 6), (7, 4), (8, 3), (9, 1.5), (10, 0.5)]
CATEGORIAS_CARAS = {"Electrodomésticos", "Hogar", "Ferretería"}

_PREFIJOS_PROV = ["Distribuidora", "Comercial", "Importadora", "Alimentos", "Corporación",
                  "Representaciones", "Suplidora", "Grupo"]
_NOMBRES_PROV = ["Central", "del Valle", "Tropical", "Pacífico", "Caribe", "Volcán", "Cordillera",
                 "Los Ángeles", "Montecristo", "San Rafael", "La Sabana", "Río Frío", "Tico",
                 "Mesoamericana", "Costa Verde", "Altos del Sur"]
_PAISES = [("Costa Rica", 85), ("México", 4), ("Guatemala", 3), ("Panamá", 3), ("Colombia", 2),
           ("Estados Unidos", 2), ("China", 1)]
_NOMBRES_CONTACTO = ["Marta", "Pedro", "Elena", "Raúl", "Irene", "Hugo", "Beatriz", "Tomás"]
_APELLIDOS_CONTACTO = ["Arias", "Bonilla", "Cruz", "Delgado", "Fonseca", "Ibarra", "Lizano", "Pacheco"]
_DIRECCIONES = ["100 m norte de la plaza de {c}", "Avenida central, {c}",
                "Costado sur del mercado de {c}", "Frente al parque de {c}",
                "200 m este de la iglesia de {c}"]


@dataclass
class Linea:
    id: int
    producto_id: int
    cantidad: int
    precio: Decimal


@dataclass
class Venta:
    id: int
    fecha: datetime            # hora local de Costa Rica (UTC-6), sin zona
    tienda_id: int
    canal_id: int
    cliente_id: int | None
    anulada: bool
    lineas: list[Linea] = field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return sum((l.cantidad * l.precio for l in self.lineas), Decimal("0.00"))


@dataclass
class Dataset:
    base: str
    categorias: list[tuple]    # (id, nombre)
    proveedores: list[tuple]   # (id, nombre, pais, contacto)
    tiendas: list[tuple]       # (id, nombre, provincia, canton, direccion)
    canales: list[tuple]       # (id, nombre)
    clientes: list[tuple]      # (id, nombre, email, provincia, fecha_registro)
    productos: list[tuple]     # (id, sku|None, nombre, categoria_id, proveedor_id, costo, precio, activo)
    ventas: list[Venta]
    meta: dict                 # datos auxiliares para validar


def _a_multiplo_de_5(x: Decimal) -> Decimal:
    return (x / 5).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * 5


def _pesos_dias(dias: list[date]) -> list[float]:
    return [FACTOR_MES[d.month] * (1.35 if d.weekday() >= 5 else 1.0) for d in dias]


def generar(base: str, n_ventas: int = 10_000, semilla: int = SEMILLA_VENTAS,
            desde: date = FECHA_INICIO, hasta: date = FECHA_FIN,
            pct_anonimas: float = 0.10, pct_anuladas: float = 0.01) -> Dataset:
    if base not in CONFIG:
        raise ValueError(f"esta generación es solo para {list(CONFIG)}; recibí {base!r}")
    cfg = CONFIG[base]
    rng = random.Random(semilla * 10 + cfg["desplazamiento_semilla"])

    # ---------- catálogos pequeños ----------
    nombres_cat = list(CATEGORIAS)
    categorias = [(i + 1, cfg["categorias"][c]) for i, c in enumerate(nombres_cat)]
    cat_id = {c: i + 1 for i, c in enumerate(nombres_cat)}

    combos = [f"{p} {n} S.A." for p in _PREFIJOS_PROV for n in _NOMBRES_PROV]
    proveedores = []
    for i, nombre in enumerate(rng.sample(combos, N_PROVEEDORES), start=1):
        pais = rng.choices([p for p, _ in _PAISES], weights=[w for _, w in _PAISES])[0]
        contacto = f"{rng.choice(_NOMBRES_CONTACTO)} {rng.choice(_APELLIDOS_CONTACTO)}"
        proveedores.append((i, nombre, pais, contacto))

    tiendas = [(i, nombre, prov, canton, rng.choice(_DIRECCIONES).format(c=canton))
               for i, (nombre, prov, canton) in enumerate(cfg["tiendas"], start=1)]
    canales = [(i, nombre) for i, (nombre, _) in enumerate(cfg["canales"], start=1)]
    pesos_canal = [w for _, w in cfg["canales"]]

    # ---------- productos (catálogo compartido, precios en colones) ----------
    maestros = productos_de(base)
    productos = []
    cat_de_producto: dict[int, str] = {}
    for idx, p in enumerate(maestros, start=1):
        variacion = Decimal(str(round(rng.uniform(0.92, 1.10), 4)))
        precio = _a_multiplo_de_5(p.precio_usd * cfg["variacion_tasa"] * variacion)
        razon = p.costo_usd / p.precio_usd * Decimal(str(round(rng.uniform(0.97, 1.03), 4)))
        costo = min(_a_multiplo_de_5(precio * razon), precio - 5)
        sku = None if (base == "pg" and p.sku_nulo_en_pg) else p.sku
        activo = rng.random() > 0.03
        productos.append((idx, sku, p.nombre, cat_id[p.categoria], rng.randint(1, N_PROVEEDORES),
                          costo, precio, activo))
        cat_de_producto[idx] = p.categoria
    idx_de_global = {p.global_id: i for i, p in enumerate(maestros, start=1)}
    por_categoria: dict[str, list[int]] = {}
    for pid, cat in cat_de_producto.items():
        por_categoria.setdefault(cat, []).append(pid)
    caras = {pid for pid, c in cat_de_producto.items() if c in CATEGORIAS_CARAS}

    # ---------- clientes ----------
    padron = clientes_de(base)
    n_cli = len(padron)
    registro = {i: date(2022, 1, 1) + timedelta(days=rng.randrange(0, 1795)) for i in range(1, n_cli + 1)}
    favoritas = {i: rng.sample(nombres_cat, 2) for i in range(1, n_cli + 1)}
    orden = list(range(1, n_cli + 1))
    rng.shuffle(orden)
    pesos_cliente = [0.0] * (n_cli + 1)
    for rango, cid in enumerate(orden):
        pesos_cliente[cid] = 1.0 / ((rango + 1) ** 0.5)
    ids_cliente = list(range(1, n_cli + 1))
    pesos_cliente = pesos_cliente[1:]

    # ---------- canastas frecuentes ----------
    canastas = [tuple(idx_de_global[g] for g in c) for c in canastas_de(base)]
    pesos_canasta = [1.0 / ((i + 1) ** 0.6) for i in range(len(canastas))]
    rng.shuffle(canastas)

    # ---------- fechas y horas ----------
    dias = [desde + timedelta(days=i) for i in range((hasta - desde).days + 1)]
    fechas = rng.choices(dias, weights=_pesos_dias(dias), k=n_ventas)
    horas = rng.choices(range(8, 21), weights=PESOS_HORA, k=n_ventas)
    momentos = sorted(datetime(f.year, f.month, f.day, h, rng.randrange(60), rng.randrange(60))
                      for f, h in zip(fechas, horas))

    def elegir_producto(favs: list[str] | None) -> int:
        if favs and rng.random() < PROB_CATEGORIA_FAVORITA:
            return rng.choice(por_categoria[rng.choice(favs)])
        return rng.randrange(1, len(productos) + 1)

    def elegir_cantidad(pid: int) -> int:
        if pid in caras:
            return rng.choices([1, 2, 3], weights=[75, 20, 5])[0]
        if rng.random() < 0.03:
            return rng.randint(6, 50)
        return rng.choices([1, 2, 3, 4, 5], weights=[50, 25, 12, 8, 5])[0]

    # ---------- ventas ----------
    precio_de = {p[0]: p[6] for p in productos}
    ventas: list[Venta] = []
    id_linea = 0
    primera_compra: dict[int, date] = {}
    for n, momento in enumerate(momentos, start=1):
        cliente = None if rng.random() < pct_anonimas else rng.choices(ids_cliente, weights=pesos_cliente)[0]
        favs = favoritas[cliente] if cliente else None
        objetivo = rng.choices([n for n, _ in LINEAS_POR_VENTA], weights=[w for _, w in LINEAS_POR_VENTA])[0]
        items: list[int] = []
        if canastas and rng.random() < PROB_CANASTA:
            items = list(rng.choices(canastas, weights=pesos_canasta)[0])
        objetivo = max(objetivo, len(items))
        intentos = 0
        while len(items) < objetivo and intentos < 200:
            intentos += 1
            pid = elegir_producto(favs)
            if pid not in items:
                items.append(pid)
        rng.shuffle(items)
        lineas = []
        for pid in items:
            id_linea += 1
            lineas.append(Linea(id_linea, pid, elegir_cantidad(pid), precio_de[pid]))
        tienda = rng.choices([t[0] for t in tiendas], weights=PESOS_TIENDA)[0]
        canal = rng.choices([c[0] for c in canales], weights=pesos_canal)[0]
        ventas.append(Venta(n, momento, tienda, canal, cliente, rng.random() < pct_anuladas, lineas))
        if cliente and cliente not in primera_compra:
            primera_compra[cliente] = momento.date()

    # nadie se registra después de su primera compra
    for cid, primera in primera_compra.items():
        if registro[cid] > primera:
            registro[cid] = primera - timedelta(days=rng.randrange(0, 30))
    clientes = [(i, p.nombre_completo, p.email, p.provincia, registro[i])
                for i, p in enumerate(padron, start=1)]

    return Dataset(base, categorias, proveedores, tiendas, canales, clientes, productos, ventas,
                   {"canastas": canastas, "n_ventas": n_ventas})


def resumen(d: Dataset) -> list[str]:
    """Verificaciones y estadísticas para revisar el resultado antes de cargarlo."""
    v = d.ventas
    lineas = [l for x in v for l in x.lineas]
    anon = sum(1 for x in v if x.cliente_id is None)
    anul = sum(1 for x in v if x.anulada)
    por_mes: dict[str, int] = {}
    for x in v:
        k = f"{x.fecha:%Y-%m}"
        por_mes[k] = por_mes.get(k, 0) + 1
    conjuntos = [frozenset(l.producto_id for l in x.lineas) for x in v if not x.anulada]
    con_canasta = sum(1 for c in conjuntos if any(set(b) <= c for b in d.meta["canastas"]))
    sin_sku = sum(1 for p in d.productos if p[1] is None)
    errores = []
    if len({c[2] for c in d.clientes}) != len(d.clientes):
        errores.append("correos repetidos")
    if any(not (1 <= len(x.lineas) <= 10) for x in v):
        errores.append("ventas con menos de 1 o más de 10 líneas")
    if any(not (1 <= l.cantidad <= 50) for l in lineas):
        errores.append("cantidades fuera de 1-50")
    if any(p[5] >= p[6] for p in d.productos):
        errores.append("costo >= precio")
    return [
        f"ventas: {len(v)} | líneas: {len(lineas)} | promedio: {len(lineas) / len(v):.2f} líneas por venta",
        f"clientes: {len(d.clientes)} | productos: {len(d.productos)} (sin sku: {sin_sku}) | "
        f"tiendas: {len(d.tiendas)} | proveedores: {len(d.proveedores)}",
        f"ventas sin cliente: {anon} ({anon / len(v):.1%}) | anuladas: {anul} ({anul / len(v):.1%})",
        f"ventas con una canasta frecuente completa: {con_canasta / len(conjuntos):.1%}",
        f"clientes con al menos una compra: {len({x.cliente_id for x in v if x.cliente_id})}",
        "ventas por mes: " + ", ".join(f"{k[-2:]}/{k[2:4]}={n}" for k, n in sorted(por_mes.items())),
        "ERRORES: " + "; ".join(errores) if errores else "verificaciones: todo bien",
    ]
