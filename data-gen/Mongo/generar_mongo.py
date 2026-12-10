"""Generador de datos sintéticos para la Cadena 3 (MongoDB Atlas).

Llena las colecciones que crea etl/mongodb/init/01_schema.js respetando sus validadores:

    users          1000  clientes
    branchStores      9  8 tiendas físicas + 1 centro en línea (ventas WEB y APP)
    suppliers        40  proveedores
    products       1000  del catálogo maestro (data-gen/common/catalogo.py)
    inventory      9000  stock de cada producto en cada tienda
    sales         10000  ventas con 1 a 10 líneas y 1 a 50 unidades por línea, en USD

Uso (desde la raíz del repo, con MONGODB_URI y MONGODB_DB en el .env):

    python data-gen/Mongo/generar_mongo.py --dry-run          # genera y valida, no escribe
    python data-gen/Mongo/generar_mongo.py --out data-gen/output/mongo   # además guarda JSON
    python data-gen/Mongo/generar_mongo.py                    # inserta (falla si ya hay datos)
    python data-gen/Mongo/generar_mongo.py --reset            # borra las 6 colecciones e inserta

Con la misma --seed el resultado es siempre el mismo.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from faker import Faker

RAIZ_DATAGEN = Path(__file__).resolve().parents[1]
RAIZ_REPO = RAIZ_DATAGEN.parent
sys.path.insert(0, str(RAIZ_DATAGEN))

from common.catalogo import (ProductoMaestro, canastas_de, huella,  # noqa: E402
                             normalizar, productos_de, sku_warehouse)

# ---------------------------------------------------------------- parámetros
N_USERS = 1000
N_SUPPLIERS = 40
N_SALES = 10_000
TAM_LOTE = 1000

INICIO_REGISTROS = datetime(2023, 1, 1, tzinfo=timezone.utc)
INICIO_VENTAS = datetime(2025, 1, 1, tzinfo=timezone.utc)
FIN_VENTAS = datetime(2026, 12, 9, 23, 59, tzinfo=timezone.utc)

COLECCIONES = ["users", "branchStores", "suppliers", "products", "inventory", "sales"]

GENEROS = (["Masculino", "Femenino", "no binario", "género fluido"], [47, 47, 4, 2])
CANALES = (["TIENDA", "WEB", "APP"], [55, 25, 20])
ESTADOS = (["PAGADA", "PENDIENTE", "ANULADA", "DEVUELTA"], [86, 6, 4, 4])
PAGOS = {
    "TIENDA": (["EFECTIVO", "TARJETA", "SINPE"], [35, 45, 20]),
    "WEB": (["TARJETA", "SINPE", "TRANSFERENCIA"], [60, 25, 15]),
    "APP": (["TARJETA", "SINPE"], [55, 45]),
}

# Provincia -> cantones (Costa Rica); el validador solo acepta estas 7 provincias.
CANTONES = {
    "San José": ["San José", "Escazú", "Desamparados", "Goicoechea", "Santa Ana", "Curridabat",
                 "Moravia", "Tibás", "Montes de Oca", "Pérez Zeledón"],
    "Alajuela": ["Alajuela", "San Ramón", "Grecia", "Atenas", "Palmares", "San Carlos", "Naranjo"],
    "Cartago": ["Cartago", "Paraíso", "La Unión", "Turrialba", "Oreamuno", "El Guarco"],
    "Heredia": ["Heredia", "Barva", "Santo Domingo", "Santa Bárbara", "San Rafael", "Belén",
                "Flores", "San Pablo", "Sarapiquí"],
    "Guanacaste": ["Liberia", "Nicoya", "Santa Cruz", "Cañas", "Tilarán", "Carrillo"],
    "Puntarenas": ["Puntarenas", "Esparza", "Buenos Aires", "Osa", "Quepos", "Garabito"],
    "Limón": ["Limón", "Pococí", "Siquirres", "Talamanca", "Guácimo"],
}
PESO_PROVINCIA = [38, 18, 11, 11, 8, 8, 6]   # aprox. a la población
DISTRITOS = ["Centro", "San Francisco", "San Juan", "San Rafael", "Santa Lucía", "La Ribera",
             "Los Ángeles", "Mercedes", "San Isidro", "Concepción", "Guadalupe", "San Antonio"]

TIENDAS = [
    ("San José", "San José", "Retail 3 Avenida Central"),
    ("San José", "Escazú", "Retail 3 Escazú"),
    ("San José", "Desamparados", "Retail 3 Desamparados"),
    ("Alajuela", "Alajuela", "Retail 3 Alajuela Centro"),
    ("Cartago", "Cartago", "Retail 3 Cartago"),
    ("Heredia", "Heredia", "Retail 3 Heredia"),
    ("Guanacaste", "Liberia", "Retail 3 Liberia"),
    ("Puntarenas", "Puntarenas", "Retail 3 Puntarenas"),
]
TIENDA_EN_LINEA = ("Heredia", "Belén", "Retail 3 Centro de Despacho en Línea")

CENTAVO = Decimal("0.01")


def dinero(x: float | Decimal) -> Decimal:
    return Decimal(str(x)).quantize(CENTAVO, rounding=ROUND_HALF_UP)


class Generador:
    def __init__(self, semilla: int):
        self.rng = random.Random(semilla)
        self.fake = Faker("es_MX")
        self.fake.seed_instance(semilla)
        self.emails: set[str] = set()

    # ------------------------------------------------------------ utilidades
    def uid(self) -> uuid.UUID:
        return uuid.UUID(int=self.rng.getrandbits(128), version=4)

    def fecha_entre(self, a: datetime, b: datetime) -> datetime:
        segundos = int((b - a).total_seconds())
        # Mongo guarda milisegundos: se trunca para que lo guardado sea igual a lo generado.
        return (a + timedelta(seconds=self.rng.randint(0, segundos))).replace(microsecond=0)

    def elegir(self, opciones_pesos: tuple[list, list]):
        opciones, pesos = opciones_pesos
        return self.rng.choices(opciones, weights=pesos, k=1)[0]

    def telefono(self) -> str:
        numero = f"{self.rng.choice('678')}{self.rng.randint(0, 9_999_999):07d}"
        return f"+506{numero}" if self.rng.random() < 0.3 else numero

    def direccion(self, provincia: str | None = None, canton: str | None = None) -> dict:
        provincia = provincia or self.rng.choices(list(CANTONES), weights=PESO_PROVINCIA, k=1)[0]
        canton = canton or self.rng.choice(CANTONES[provincia])
        d = {
            "province": provincia,
            "canton": canton,
            "district": self.rng.choice(DISTRITOS),
            "line1": f"{self.rng.choice(['Del', 'De la'])} {self.fake.word().capitalize()} "
                     f"{self.rng.choice([100, 150, 200, 300, 400])} m "
                     f"{self.rng.choice(['norte', 'sur', 'este', 'oeste'])}",
        }
        if self.rng.random() < 0.4:
            d["line2"] = f"Casa {self.rng.randint(1, 80)}{self.rng.choice(['', 'A', 'B'])}"
        return d

    def email_unico(self, nombre: str) -> str:
        base = normalizar(nombre).replace("-", ".")[:30] or "cliente"
        dominio = self.rng.choice(["gmail.com", "hotmail.com", "yahoo.com", "outlook.com", "ice.co.cr"])
        email, n = f"{base}@{dominio}", 1
        while email in self.emails:
            n += 1
            email = f"{base}{n}@{dominio}"
        self.emails.add(email)
        return email

    def control(self, creado: datetime, borrado: bool = False, hasta: datetime = FIN_VENTAS) -> dict:
        actualizado = creado if self.rng.random() < 0.6 else self.fecha_entre(creado, hasta)
        return {"createdAt": creado, "updatedAt": actualizado, "isDeleted": borrado}

    # ------------------------------------------------------------ colecciones
    def branch_stores(self) -> list[dict]:
        docs = []
        for provincia, canton, nombre in TIENDAS + [TIENDA_EN_LINEA]:
            creado = self.fecha_entre(datetime(2020, 1, 1, tzinfo=timezone.utc), INICIO_REGISTROS)
            docs.append({
                "_id": self.uid(),
                "name": nombre,
                "email": f"tienda{len(docs) + 1}@retail3.cr",
                "phone": f"2{self.rng.randint(0, 9_999_999):07d}",
                "address": self.direccion(provincia, canton),
                "isActive": True,
                **self.control(creado, hasta=INICIO_VENTAS),
            })
        return docs

    def suppliers(self) -> list[dict]:
        docs, nombres = [], set()
        while len(docs) < N_SUPPLIERS:
            nombre = f"{self.fake.last_name()} {self.rng.choice(['y Asociados', 'Distribuidora', 'Importaciones', 'Comercial', 'Hermanos'])} S.A."
            if nombre in nombres:
                continue
            nombres.add(nombre)
            creado = self.fecha_entre(datetime(2020, 1, 1, tzinfo=timezone.utc), INICIO_REGISTROS)
            contacto = self.fake.name()
            docs.append({
                "_id": self.uid(),
                "name": nombre,
                "contact": contacto,
                "email": f"ventas{len(docs) + 1}@proveedor{len(docs) + 1}.cr",
                "phone": f"2{self.rng.randint(0, 9_999_999):07d}",
                "address": self.direccion(),
                **self.control(creado),
            })
        return docs

    def products(self, maestros: list[ProductoMaestro], suppliers: list[dict]) -> list[dict]:
        docs = []
        codigos_var = self.rng.sample(range(10_000, 99_999), len(maestros))
        codigos_alt = iter(self.rng.sample(range(100_000, 999_999), len(maestros)))
        for m, cv in zip(maestros, codigos_var):
            # Precio propio de la tienda 3 (USD), con una variación sobre el de referencia.
            precio = dinero(m.precio_usd * Decimal(str(self.rng.uniform(0.95, 1.10))))
            costo = min(dinero(m.costo_usd * Decimal(str(self.rng.uniform(0.97, 1.03)))), precio)

            # Equivalencias según la especificación («Tabla de equivalencia de productos»):
            # - compartido con SQL Server: sku común (regla 1).
            # - compartido con PostgreSQL: sku común; si allá llega nulo, el sku que genera
            #   el warehouse (nombre normalizado + categoría, regla 3).
            # - solo en Mongo: la mayoría sin equivalencias; algunos con un codigo_alt propio.
            equiv: dict[str, str] = {}
            if m.esta_en("ss") or m.esta_en("pg"):
                equiv["sku"] = m.sku
                if m.esta_en("pg") and m.sku_nulo_en_pg:
                    equiv["sku"] = sku_warehouse(m.nombre, m.categoria)
            if self.rng.random() < 0.35:
                equiv["codigo_alt"] = f"ALT-{next(codigos_alt)}"

            borrado = self.rng.random() < 0.02
            creado = self.fecha_entre(datetime(2023, 6, 1, tzinfo=timezone.utc), INICIO_VENTAS)
            doc = {
                "_id": self.uid(),
                "codigo_variante": f"VAR-{cv}",
                "name": m.nombre,
                "category": {"code": m.categoria_codigo, "name": m.categoria},
                "supplierId": self.rng.choice(suppliers)["_id"],
                "cost": costo,
                "price": precio,
                "tags": [m.tag] if self.rng.random() < 0.85 else sorted({m.tag, "Other"}),
                "isActive": not borrado,
                **self.control(creado, borrado),
            }
            if borrado:   # el borrado es lo último que le pasó, después de todas las ventas
                doc["updatedAt"] = self.fecha_entre(FIN_VENTAS - timedelta(days=5), FIN_VENTAS)
            if equiv:
                doc["equivalencias"] = equiv
            doc["_global_id"] = m.global_id   # solo interno; se quita antes de insertar
            docs.append(doc)
        return docs

    def users(self) -> list[dict]:
        docs = []
        for _ in range(N_USERS):
            genero = self.elegir(GENEROS)
            if genero == "Masculino":
                nombre = f"{self.fake.first_name_male()} {self.fake.last_name()} {self.fake.last_name()}"
            elif genero == "Femenino":
                nombre = f"{self.fake.first_name_female()} {self.fake.last_name()} {self.fake.last_name()}"
            else:
                nombre = f"{self.fake.first_name()} {self.fake.last_name()} {self.fake.last_name()}"
            registro = self.fecha_entre(INICIO_REGISTROS, INICIO_VENTAS)
            borrado = self.rng.random() < 0.01
            doc = {
                "_id": self.uid(),
                "name": nombre,
                "email": self.email_unico(nombre),
                "gender": genero,
                "birthDate": datetime.combine(
                    self.fake.date_of_birth(minimum_age=18, maximum_age=80),
                    datetime.min.time(), tzinfo=timezone.utc),
                "registrationDate": registro,
                "address": self.direccion(),
                "isActive": not borrado,
                **self.control(registro, borrado),
            }
            if self.rng.random() < 0.9:
                doc["cellphone"] = self.telefono()
            docs.append(doc)
        return docs

    def inventory(self, products: list[dict], tiendas: list[dict]) -> list[dict]:
        docs = []
        for p in products:
            for t in tiendas:
                creado = max(p["createdAt"], t["createdAt"])
                docs.append({
                    "_id": self.uid(),
                    "productId": p["_id"],
                    "branchStoreId": t["_id"],
                    "stock": 0 if p["isDeleted"] else self.rng.randint(0, 400),
                    "minStock": self.rng.choice([5, 10, 15, 20, 30]),
                    **self.control(creado, p["isDeleted"]),
                })
        return docs

    def sales(self, products: list[dict], users: list[dict], tiendas: list[dict],
              canastas: list[tuple[int, ...]]) -> list[dict]:
        por_global = {p["_global_id"]: p for p in products}
        canastas_docs = [[por_global[g] for g in c] for c in canastas]
        fisicas, en_linea = tiendas[:-1], tiendas[-1]
        # Popularidad desigual: pocos productos venden mucho (realista y útil para Apriori).
        pesos = [self.rng.paretovariate(1.3) for _ in products]

        docs = []
        for _ in range(N_SALES):
            fecha = self.fecha_entre(INICIO_VENTAS, FIN_VENTAS)
            canal = self.elegir(CANALES)
            n_lineas = min(10, max(1, int(self.rng.triangular(1, 11, 2))))

            elegidos: list[dict] = []
            if canastas_docs and self.rng.random() < 0.35:
                elegidos.extend(self.rng.choice(canastas_docs))
            while len(elegidos) < n_lineas:
                p = self.rng.choices(products, weights=pesos, k=1)[0]
                if all(p["_id"] != e["_id"] for e in elegidos):
                    elegidos.append(p)
            elegidos = elegidos[:10]

            items, total = [], Decimal("0")
            for p in elegidos:
                r = self.rng.random()
                # Los productos caros (electrodomésticos, herramientas) se venden de a pocos.
                cantidad = (self.rng.randint(1, 4) if p["price"] > 50 else
                            self.rng.randint(1, 5) if r < 0.75 else
                            self.rng.randint(6, 20) if r < 0.96 else self.rng.randint(21, 50))
                precio = p["price"]
                bruto = precio * cantidad
                linea = {
                    "productId": p["_id"],
                    "codigo_variante": p["codigo_variante"],
                    "name": p["name"],
                    "unitPrice": precio,
                    "quantity": cantidad,
                }
                descuento = Decimal("0")
                if self.rng.random() < 0.18:
                    descuento = dinero(bruto * Decimal(self.rng.choice(["0.05", "0.10", "0.15", "0.20"])))
                    linea["discount"] = descuento
                linea["subtotal"] = bruto - descuento
                total += linea["subtotal"]
                items.append(linea)

            sale = {
                "_id": self.uid(),
                "branchStoreId": (self.rng.choice(fisicas) if canal == "TIENDA" else en_linea)["_id"],
                "items": items,
                "total": total,
                "currency": "USD",
                "saleChannel": canal,
                "paymentMethod": self.elegir(PAGOS[canal]),
                "status": self.elegir(ESTADOS),
                "saleDate": fecha,
            }
            # Las ventas en línea siempre tienen cliente; en tienda, 15 % son de contado sin registro.
            if canal != "TIENDA" or self.rng.random() < 0.85:
                sale["userId"] = self.rng.choice(users)["_id"]
            # Las pendientes se pagan o anulan después: su updatedAt queda más adelante.
            hasta = min(fecha + timedelta(days=15), FIN_VENTAS)
            sale.update(self.control(fecha, self.rng.random() < 0.005, hasta))
            docs.append(sale)
        return docs

    def todo(self) -> dict[str, list[dict]]:
        tiendas = self.branch_stores()
        suppliers = self.suppliers()
        products = self.products(productos_de("mongo"), suppliers)
        users = self.users()
        inventory = self.inventory(products, tiendas)
        sales = self.sales(products, users, tiendas, canastas_de("mongo"))
        for p in products:
            p.pop("_global_id")
        return {"users": users, "branchStores": tiendas, "suppliers": suppliers,
                "products": products, "inventory": inventory, "sales": sales}


# ---------------------------------------------------------------- conversión a BSON
def a_bson(valor):
    """Decimal -> Decimal128 y UUID -> Binary subtipo 4, recursivo."""
    from bson import Binary, Decimal128
    from bson.binary import UuidRepresentation

    if isinstance(valor, dict):
        return {k: a_bson(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [a_bson(v) for v in valor]
    if isinstance(valor, Decimal):
        return Decimal128(valor)
    if isinstance(valor, uuid.UUID):
        return Binary.from_uuid(valor, UuidRepresentation.STANDARD)
    return valor


# ---------------------------------------------------------------- verificación local
def verificar(datos: dict[str, list[dict]]) -> None:
    """Las mismas reglas del validador de Mongo, para fallar antes de tocar Atlas."""
    errores = []
    for s in datos["sales"]:
        if not 1 <= len(s["items"]) <= 10:
            errores.append(f"venta {s['_id']}: {len(s['items'])} líneas")
        for it in s["items"]:
            if not 1 <= it["quantity"] <= 50:
                errores.append(f"venta {s['_id']}: cantidad {it['quantity']}")
            if it["subtotal"] != it["unitPrice"] * it["quantity"] - it.get("discount", 0):
                errores.append(f"venta {s['_id']}: subtotal no cuadra")
        if s["total"] != sum(it["subtotal"] for it in s["items"]):
            errores.append(f"venta {s['_id']}: total no cuadra")
    for col, campo in [("users", "email"), ("products", "codigo_variante")]:
        valores = [d[campo] for d in datos[col]]
        if len(valores) != len(set(valores)):
            errores.append(f"{col}.{campo} repetido")
    for campo in ["sku", "codigo_alt"]:
        valores = [d["equivalencias"][campo] for d in datos["products"]
                   if campo in d.get("equivalencias", {})]
        if len(valores) != len(set(valores)):
            errores.append(f"products.equivalencias.{campo} repetido")
    if errores:
        raise SystemExit("Datos inválidos:\n  " + "\n  ".join(errores[:20]))


def resumen(datos: dict[str, list[dict]]) -> None:
    print(f"Huella del catálogo maestro: {huella()} (debe coincidir con la de los otros generadores)")
    print("Documentos:")
    for c in COLECCIONES:
        print(f"  {c:<13}{len(datos[c]):>6}")
    prods = datos["products"]
    eq = Counter(tuple(sorted(p.get("equivalencias", {}))) for p in prods)
    print("Equivalencias en products:", {"+".join(k) or "(ninguna)": v for k, v in eq.items()})
    ventas = datos["sales"]
    lineas = sum(len(s["items"]) for s in ventas)
    print(f"Ventas: {len(ventas)} | líneas: {lineas} (prom. {lineas / len(ventas):.2f}) | "
          f"total USD: {sum(s['total'] for s in ventas):,.2f}")
    print("  canal:", dict(Counter(s["saleChannel"] for s in ventas)))
    print("  estado:", dict(Counter(s["status"] for s in ventas)))
    print("  género clientes:", dict(Counter(u["gender"] for u in datos["users"])))


def guardar_json(datos: dict[str, list[dict]], carpeta: Path) -> None:
    from bson import json_util
    carpeta.mkdir(parents=True, exist_ok=True)
    for c, docs in datos.items():
        (carpeta / f"{c}.json").write_text(
            json_util.dumps(a_bson(docs), json_options=json_util.CANONICAL_JSON_OPTIONS, ensure_ascii=False),
            encoding="utf-8")
    print(f"JSON en {carpeta}")


def insertar(datos: dict[str, list[dict]], reset: bool) -> None:
    from dotenv import load_dotenv
    from pymongo import MongoClient
    from pymongo.errors import BulkWriteError

    load_dotenv(RAIZ_REPO / ".env")
    uri, nombre_db = os.getenv("MONGODB_URI"), os.getenv("MONGODB_DB", "Cadena3")
    if not uri:
        raise SystemExit("Falta MONGODB_URI en el .env")

    cliente = MongoClient(uri, uuidRepresentation="standard")
    db = cliente[nombre_db]
    faltan = [c for c in COLECCIONES if c not in db.list_collection_names()]
    if faltan:
        raise SystemExit(f"Faltan colecciones {faltan}: corre primero el script de esquema "
                         "(docker compose -f docker-compose.isaac.yml run --rm mongo_cadena3_init)")

    con_datos = [c for c in COLECCIONES if db[c].estimated_document_count() > 0]
    if con_datos and not reset:
        raise SystemExit(f"Ya hay datos en {con_datos} de la base {nombre_db}. Usa --reset para borrarlos.")
    if reset:
        for c in COLECCIONES:
            n = db[c].delete_many({}).deleted_count
            if n:
                print(f"  borrados {n} de {c}")

    # Orden: primero lo que otros referencian.
    for c in ["branchStores", "suppliers", "products", "users", "inventory", "sales"]:
        docs = a_bson(datos[c])
        for i in range(0, len(docs), TAM_LOTE):
            try:
                db[c].insert_many(docs[i:i + TAM_LOTE], ordered=True)
            except BulkWriteError as e:
                err = e.details["writeErrors"][0]
                raise SystemExit(f"Error insertando en {c}: {err.get('errmsg')}\n{err.get('errInfo')}")
        print(f"  {c:<13}{db[c].count_documents({}):>6} insertados")
    print(f"Listo: base {nombre_db}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=3, help="semilla (default 3)")
    ap.add_argument("--dry-run", action="store_true", help="genera y valida sin conectarse a Mongo")
    ap.add_argument("--out", type=Path, help="carpeta donde guardar los JSON (Extended JSON)")
    ap.add_argument("--reset", action="store_true", help="borra los documentos de las 6 colecciones antes de insertar")
    args = ap.parse_args()

    datos = Generador(args.seed).todo()
    verificar(datos)
    resumen(datos)
    if args.out:
        guardar_json(datos, args.out)
    if not args.dry_run:
        insertar(datos, args.reset)


if __name__ == "__main__":
    main()
