"""Clientes compartidos entre las bases (para que el warehouse los empareje por correo).

Un cliente del warehouse es una persona real aunque compre en varias cadenas, y se empareja
por correo. Para poder probarlo, la MISMA persona tiene que existir en más de una base con el
MISMO correo. La especificación fija cuántos usuarios se repiten:

    PostgreSQL y SQL Server   300
    PostgreSQL y MongoDB      100
    MongoDB y SQL Server      200

Cada base tiene 1000 clientes, así que el padrón completo es de 2400 personas distintas:

    grupo         personas   PostgreSQL  SQL Server  MongoDB
    mongo_pg      100        sí                      sí
    mongo_ss      200                    sí          sí
    solo_mongo    700                                sí
    pg_ss         300        sí          sí
    solo_pg       600        sí
    solo_ss       500                    sí

Los usuarios de MongoDB NO se inventan aquí: salen de `usuarios_mongo.json`, el export de la
colección `users` de Atlas (mismo archivo que usa el generador de MongoDB). De ahí se toman los
compartidos, siempre entre los usuarios que NO están borrados (isDeleted = false), en el orden
del archivo: los primeros 100 se comparten con PostgreSQL y los siguientes 200 con SQL Server.
El resto de las personas (las que no están en MongoDB) se generan aquí, sin Faker.

Si cambia el archivo de usuarios, cambian los clientes compartidos de PG y SS.

Uso:
    from common.clientes import clientes_de
    for c in clientes_de("pg"):      # "pg", "ss" o "mongo"
        c.nombre_completo, c.email, c.provincia
"""

from __future__ import annotations

import json
import random
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

try:
    from common.catalogo import BASES, normalizar
except ModuleNotFoundError:      # al correr este archivo directamente: python data-gen/common/clientes.py
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from common.catalogo import BASES, normalizar

SEMILLA_CLIENTES = 2027
RUTA_USUARIOS_MONGO = Path(__file__).with_name("usuarios_mongo.json")

N_MONGO_PG = 100       # usuarios de MongoDB que también están en PostgreSQL
N_MONGO_SS = 200       # usuarios de MongoDB que también están en SQL Server
N_PG_SS = 300          # clientes que están en PostgreSQL y SQL Server
N_SOLO_PG = 600
N_SOLO_SS = 500

NOMBRES = ["José", "María", "Carlos", "Ana", "Luis", "Laura", "Jorge", "Andrea", "Mario", "Daniela",
           "Alejandro", "Sofía", "Diego", "Valeria", "Esteban", "Camila", "Fernando", "Paola",
           "Rodrigo", "Gabriela", "Marco", "Natalia", "Andrés", "Karla", "Álvaro", "Mónica",
           "Sebastián", "Adriana", "Ricardo", "Silvia", "Javier", "Carolina", "Manuel", "Lucía",
           "Óscar", "Verónica", "Felipe", "Mariana", "Gustavo", "Priscila"]

APELLIDOS = ["Rodríguez", "Vargas", "Jiménez", "Mora", "Solano", "Araya", "Quesada", "Chaves",
             "Salas", "Castro", "Ramírez", "Morales", "Hernández", "Zúñiga", "Calderón", "Rojas",
             "Campos", "Picado", "Alvarado", "Cordero", "Barrantes", "Núñez", "Villalobos",
             "Soto", "Méndez", "Gómez", "Umaña", "Brenes", "Cascante", "Fallas", "Montero",
             "Esquivel", "Arce", "Segura", "Madrigal", "Porras", "Guzmán", "Vega", "Corrales",
             "Naranjo"]

DOMINIOS = [("gmail.com", 55), ("hotmail.com", 20), ("outlook.com", 12), ("yahoo.com", 8),
            ("icloud.com", 5)]

PROVINCIAS = [("San José", 30), ("Alajuela", 20), ("Cartago", 12), ("Heredia", 12),
              ("Guanacaste", 8), ("Puntarenas", 10), ("Limón", 8)]


@dataclass(frozen=True)
class Persona:
    global_id: int            # 1..2400, solo para el generador
    nombre_completo: str
    email: str                # único en todo el padrón y siempre en minúsculas
    provincia: str
    bases: frozenset[str]

    def esta_en(self, base: str) -> bool:
        return base in self.bases


def usuarios_mongo(ruta: Path = RUTA_USUARIOS_MONGO) -> list[dict]:
    """Los 1000 usuarios exportados de Atlas (formato mongoexport), en el orden del archivo."""
    if not ruta.exists():
        raise FileNotFoundError(
            f"Falta {ruta}. Es el export de la colección users de MongoDB; "
            "debe estar en data-gen/common/usuarios_mongo.json")
    usuarios = json.loads(ruta.read_text(encoding="utf-8"))
    correos = [u["email"].lower() for u in usuarios]
    if len(usuarios) != 1000 or len(set(correos)) != 1000:
        raise ValueError("usuarios_mongo.json debe tener 1000 usuarios con correos distintos")
    return usuarios


@lru_cache(maxsize=None)
def padron(semilla: int = SEMILLA_CLIENTES) -> tuple[Persona, ...]:
    usuarios = usuarios_mongo()
    activos = [i for i, u in enumerate(usuarios) if not u.get("isDeleted")]
    con_pg = set(activos[:N_MONGO_PG])
    con_ss = set(activos[N_MONGO_PG:N_MONGO_PG + N_MONGO_SS])
    if len(con_pg) < N_MONGO_PG or len(con_ss) < N_MONGO_SS:
        raise ValueError("no hay suficientes usuarios activos en MongoDB para repartir")

    personas: list[Persona] = []
    gid = 0
    for i, u in enumerate(usuarios):                       # 1) los de MongoDB, en el orden del archivo
        gid += 1
        bases = {"mongo"} | ({"pg"} if i in con_pg else set()) | ({"ss"} if i in con_ss else set())
        personas.append(Persona(gid, u["name"], u["email"].lower(), u["address"]["province"],
                                frozenset(bases)))

    usados = {p.email for p in personas}
    rng = random.Random(semilla)
    for cantidad, bases in ((N_PG_SS, {"pg", "ss"}), (N_SOLO_PG, {"pg"}), (N_SOLO_SS, {"ss"})):
        for _ in range(cantidad):                          # 2) los que no están en MongoDB
            gid += 1
            nombre, ap1, ap2 = rng.choice(NOMBRES), rng.choice(APELLIDOS), rng.choice(APELLIDOS)
            dominio = rng.choices([d for d, _ in DOMINIOS], weights=[w for _, w in DOMINIOS])[0]
            provincia = rng.choices([p for p, _ in PROVINCIAS], weights=[w for _, w in PROVINCIAS])[0]
            correo = f"{normalizar(nombre)}.{normalizar(ap1)}{gid}@{dominio}".replace("-", "")
            if correo in usados:
                raise ValueError(f"correo repetido: {correo}")
            usados.add(correo)
            personas.append(Persona(gid, f"{nombre} {ap1} {ap2}", correo, provincia, frozenset(bases)))
    return tuple(personas)


def clientes_de(base: str, semilla: int = SEMILLA_CLIENTES) -> list[Persona]:
    """Los 1000 clientes de una base ("pg", "ss" o "mongo")."""
    if base not in BASES:
        raise ValueError(f"base desconocida: {base!r}; usa una de {BASES}")
    return [p for p in padron(semilla) if p.esta_en(base)]


if __name__ == "__main__":
    for b in BASES:
        print(b, len(clientes_de(b)), "clientes")
    c = {b: {p.email for p in clientes_de(b)} for b in BASES}
    print("compartidos  pg-ss:", len(c["pg"] & c["ss"]), "| pg-mongo:", len(c["pg"] & c["mongo"]),
          "| mongo-ss:", len(c["mongo"] & c["ss"]), "| en las 3:", len(c["pg"] & c["ss"] & c["mongo"]))
    print("personas distintas:", len(padron()))
