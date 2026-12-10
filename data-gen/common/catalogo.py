"""Catálogo maestro de productos, compartido por los generadores de las 3 cadenas.

Es determinista: con la misma semilla siempre da los mismos 2000 productos, así que los
productos compartidos entre bases salen iguales aunque cada generador corra en otra máquina.
No usa Faker a propósito: una versión distinta de Faker cambiaría los nombres y rompería
las equivalencias entre bases.

Reparto de los 2000 productos (especificación, «Productos compartidos entre bases»):

    segmento        productos   PostgreSQL  SQL Server  MongoDB
    pg_ss           300         sí          sí
    pg_mongo        500         sí                      sí
    mongo_ss        200                     sí          sí
    solo_pg         200         sí
    solo_ss         500                     sí
    solo_mongo      300                                 sí
                                ----        ----        ----
                                1000        1000        1000

Para comprobar que 2 computadoras tienen el mismo catálogo, corran
`python data-gen/common/catalogo.py` y comparen la «huella» que imprime.

Uso desde otro generador:

    from common.catalogo import productos_de, canastas_de, sku_warehouse
    for p in productos_de("pg"):      # "pg", "ss" o "mongo"
        ...
"""

from __future__ import annotations

import hashlib
import random
import re
import unicodedata
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

SEMILLA_CATALOGO = 2026

SEGMENTOS: list[tuple[str, int, frozenset[str]]] = [
    ("pg_ss", 300, frozenset({"pg", "ss"})),
    ("pg_mongo", 500, frozenset({"pg", "mongo"})),
    ("mongo_ss", 200, frozenset({"mongo", "ss"})),
    ("solo_pg", 200, frozenset({"pg"})),
    ("solo_ss", 500, frozenset({"ss"})),
    ("solo_mongo", 300, frozenset({"mongo"})),
]
BASES = ("pg", "ss", "mongo")

# Fracción de productos de PostgreSQL que llegan con sku nulo (regla 3 de la equivalencia).
FRACCION_SKU_NULO_PG = 0.10

# categoría -> (código, tag de Mongo, rango de precio en USD, productos base, presentaciones)
CATEGORIAS: dict[str, tuple[str, str, tuple[float, float], list[str], list[str]]] = {
    "Granos": ("GRA", "House", (1.0, 8.0),
               ["Arroz blanco", "Arroz integral", "Frijoles negros", "Frijoles rojos", "Lentejas",
                "Garbanzos", "Avena en hojuelas", "Maíz pozolero", "Quinoa", "Arroz precocido"],
               ["500 g", "1 kg", "2 kg", "5 kg"]),
    "Lácteos": ("LAC", "House", (0.8, 9.0),
                ["Leche entera", "Leche descremada", "Leche deslactosada", "Yogur natural",
                 "Yogur de fresa", "Queso tierno", "Queso maduro", "Natilla", "Mantequilla",
                 "Queso crema"],
                ["250 g", "500 g", "1 L", "1.8 L"]),
    "Bebidas": ("BEB", "House", (0.7, 6.0),
                ["Café molido", "Café en grano", "Té verde", "Jugo de naranja", "Jugo de manzana",
                 "Agua embotellada", "Refresco de cola", "Bebida energética", "Agua con gas",
                 "Té frío de limón"],
                ["355 ml", "500 ml", "1 L", "2 L", "250 g"]),
    "Limpieza": ("LIM", "House", (1.5, 14.0),
                 ["Detergente en polvo", "Detergente líquido", "Cloro", "Desinfectante",
                  "Limpiavidrios", "Jabón lavaplatos", "Suavizante de ropa", "Esponjas",
                  "Bolsas de basura", "Desengrasante"],
                 ["500 ml", "1 L", "3 L", "1 kg", "paquete x3"]),
    "Cuidado personal": ("CUI", "House", (1.5, 18.0),
                         ["Champú", "Acondicionador", "Jabón de baño", "Pasta dental",
                          "Cepillo dental", "Desodorante", "Crema corporal", "Protector solar",
                          "Enjuague bucal", "Papel higiénico"],
                         ["100 ml", "250 ml", "400 ml", "paquete x4", "paquete x12"]),
    "Snacks": ("SNA", "Other", (0.5, 7.0),
               ["Papas tostadas", "Galletas de chocolate", "Galletas saladas", "Maní salado",
                "Barra de granola", "Plataninas", "Palomitas de maíz", "Chocolate oscuro",
                "Gomitas", "Mezcla de frutos secos"],
               ["45 g", "150 g", "300 g", "paquete x6"]),
    "Electrodomésticos": ("ELE", "Appliances", (25.0, 450.0),
                          ["Licuadora", "Cafetera", "Microondas", "Arrocera", "Freidora de aire",
                           "Plancha de ropa", "Tostadora", "Batidora", "Ventilador",
                           "Olla de presión eléctrica"],
                          ["estándar", "compacta", "grande", "inoxidable", "digital"]),
    "Hogar": ("HOG", "House", (3.0, 60.0),
              ["Juego de sartenes", "Vasos de vidrio", "Platos hondos", "Toallas de baño",
               "Sábanas matrimoniales", "Almohada", "Organizador plástico", "Cortina de baño",
               "Tabla de picar", "Juego de cubiertos"],
              ["x2", "x4", "x6", "individual", "familiar"]),
    "Oficina": ("OFI", "Work", (0.8, 40.0),
                ["Cuaderno universitario", "Lapiceros azules", "Resma de papel", "Grapadora",
                 "Marcadores de pizarra", "Carpeta de archivo", "Calculadora", "Post-it",
                 "Tijeras", "Cinta adhesiva"],
                ["x1", "x3", "x10", "carta", "oficio"]),
    "Ferretería": ("FER", "Work", (2.0, 120.0),
                   ["Martillo", "Destornillador", "Taladro inalámbrico", "Cinta métrica",
                    "Juego de llaves", "Alicate", "Pintura blanca", "Brocha", "Tornillos",
                    "Extensión eléctrica"],
                   ["pequeño", "mediano", "grande", "1 galón", "paquete x50"]),
}

# Marcas ficticias: el nombre del producto es "<producto base> <marca> <presentación>".
MARCAS = ["Del Valle Verde", "Tico Bueno", "La Cosecha", "Sol de Oro", "Montaña Azul", "Brisa",
          "El Trapiche", "Casa Nova", "Puravida", "Nativa", "Don Chepe", "Selecta", "Altamira",
          "Río Claro", "Volcán"]


@dataclass(frozen=True)
class ProductoMaestro:
    global_id: int            # 1..2000, solo para el generador (no va a ninguna base)
    segmento: str
    bases: frozenset[str]
    sku: str                  # código común entre bases (ej. GRA-00012)
    nombre: str
    categoria: str
    categoria_codigo: str
    tag: str
    precio_usd: Decimal       # precio de referencia; cada base aplica su moneda y su variación
    costo_usd: Decimal
    sku_nulo_en_pg: bool      # si en PostgreSQL llega sin sku

    def esta_en(self, base: str) -> bool:
        return base in self.bases


def _dos_decimales(x: float | Decimal) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes, solo [a-z0-9] separado por guiones."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-")


def sku_warehouse(nombre: str, categoria: str) -> str:
    """sku que el warehouse genera cuando PostgreSQL lo manda nulo (regla 3)."""
    return f"{normalizar(nombre)}-{normalizar(categoria)}"


@lru_cache(maxsize=None)
def catalogo(semilla: int = SEMILLA_CATALOGO) -> tuple[ProductoMaestro, ...]:
    rng = random.Random(semilla)

    # 1) Nombres únicos (nombre + categoría único, así la regla 3 no choca).
    combos = [(cat, base, marca, pres)
              for cat, (_, _, _, bases, presentaciones) in CATEGORIAS.items()
              for base in bases for marca in MARCAS for pres in presentaciones]
    total = sum(n for _, n, _ in SEGMENTOS)
    elegidos = rng.sample(combos, total)

    # 2) Asignar segmentos en orden; el sample ya viene revuelto, así cada segmento mezcla categorías.
    productos: list[ProductoMaestro] = []
    consecutivo_cat: dict[str, int] = {}
    i = 0
    for segmento, cantidad, bases in SEGMENTOS:
        for _ in range(cantidad):
            cat, base, marca, pres = elegidos[i]
            i += 1
            codigo, tag, (pmin, pmax), _, _ = CATEGORIAS[cat]
            consecutivo_cat[cat] = consecutivo_cat.get(cat, 0) + 1
            precio = _dos_decimales(rng.uniform(pmin, pmax))
            costo = _dos_decimales(precio * Decimal(str(rng.uniform(0.55, 0.80))))
            productos.append(ProductoMaestro(
                global_id=i,
                segmento=segmento,
                bases=bases,
                sku=f"{codigo}-{consecutivo_cat[cat]:05d}",
                nombre=f"{base} {marca} {pres}",
                categoria=cat,
                categoria_codigo=codigo,
                tag=tag,
                precio_usd=precio,
                costo_usd=costo,
                sku_nulo_en_pg=("pg" in bases and rng.random() < FRACCION_SKU_NULO_PG),
            ))
    return tuple(productos)


def productos_de(base: str, semilla: int = SEMILLA_CATALOGO) -> list[ProductoMaestro]:
    """Los 1000 productos maestros que le tocan a una base ("pg", "ss" o "mongo")."""
    if base not in BASES:
        raise ValueError(f"base desconocida: {base!r}; usa una de {BASES}")
    return [p for p in catalogo(semilla) if p.esta_en(base)]


@lru_cache(maxsize=None)
def canastas(semilla: int = SEMILLA_CATALOGO, por_segmento: int = 12) -> tuple[tuple[int, ...], ...]:
    """Grupos de 2 o 3 productos que se compran juntos con frecuencia (para que Apriori encuentre algo).

    Cada canasta sale de un solo segmento, así aparece en todas las bases que tienen ese segmento:
    por ejemplo, una canasta de pg_mongo se repite en PostgreSQL y en MongoDB.
    """
    rng = random.Random(semilla + 1)
    resultado: list[tuple[int, ...]] = []
    for segmento, _, _ in SEGMENTOS:
        ids = [p.global_id for p in catalogo(semilla) if p.segmento == segmento]
        for _ in range(por_segmento):
            resultado.append(tuple(rng.sample(ids, rng.choice((2, 2, 3)))))
    return tuple(resultado)


def canastas_de(base: str, semilla: int = SEMILLA_CATALOGO) -> list[tuple[int, ...]]:
    """Canastas cuyos productos están todos en la base dada."""
    ids = {p.global_id for p in productos_de(base, semilla)}
    return [c for c in canastas(semilla) if set(c) <= ids]


def huella(semilla: int = SEMILLA_CATALOGO) -> str:
    """Hash corto del catálogo y las canastas, para comparar entre computadoras.

    Si la huella coincide en las 2 máquinas, los 2000 productos y las 72 canastas son idénticos.
    Si no coincide, algo cambió: el código del catálogo, la semilla o la versión de Python.
    """
    h = hashlib.sha256()
    for p in catalogo(semilla):
        # Campos en orden fijo; bases ordenado porque un frozenset no tiene orden.
        h.update(f"{p.global_id}|{p.segmento}|{','.join(sorted(p.bases))}|{p.sku}|{p.nombre}|"
                 f"{p.categoria}|{p.tag}|{p.precio_usd}|{p.costo_usd}|{p.sku_nulo_en_pg}\n".encode())
    for c in canastas(semilla):
        h.update(f"{','.join(map(str, c))}\n".encode())
    return h.hexdigest()[:12]


if __name__ == "__main__":
    import sys

    cat = catalogo()
    for b in BASES:
        print(b, len(productos_de(b)), "productos,", len(canastas_de(b)), "canastas")
    print("distintos:", len(cat), "| sku únicos:", len({p.sku for p in cat}),
          "| nombre+categoría únicos:", len({sku_warehouse(p.nombre, p.categoria) for p in cat}))
    print(f"huella del catálogo: {huella()}  (Python {sys.version.split()[0]})")
