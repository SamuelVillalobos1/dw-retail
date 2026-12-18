"""Clientes compartidos entre las bases (para que el warehouse los empareje por correo).

Un cliente del warehouse es una persona real aunque compre en varias cadenas, y se empareja
por correo. Para poder probarlo, hace falta que la MISMA persona exista en más de una base
con el MISMO correo. Este módulo genera un padrón fijo de 2000 personas y reparte los
clientes con la misma estructura que el catálogo de productos:

    segmento     personas   PostgreSQL  SQL Server  MongoDB
    pg_ss        300        sí          sí
    pg_mongo     500        sí                      sí
    mongo_ss     200                    sí          sí
    solo_pg      200        sí
    solo_ss      500                    sí
    solo_mongo   300                                sí

Cada base obtiene 1000 clientes con `clientes_de("pg" | "ss" | "mongo")`.

Es determinista y no usa Faker (así no depende de su versión). Para que los correos
coincidan entre bases, el generador de MongoDB debe usar también este módulo.
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

try:
    from common.catalogo import BASES, SEGMENTOS, normalizar
except ModuleNotFoundError:      # al correr este archivo directamente: python data-gen/common/clientes.py
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from common.catalogo import BASES, SEGMENTOS, normalizar

SEMILLA_CLIENTES = 2027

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
    global_id: int            # 1..2000, solo para el generador
    nombre: str
    apellido1: str
    apellido2: str
    email: str                # único en todo el padrón y siempre en minúsculas
    provincia: str
    bases: frozenset[str]

    @property
    def nombre_completo(self) -> str:
        return f"{self.nombre} {self.apellido1} {self.apellido2}"

    def esta_en(self, base: str) -> bool:
        return base in self.bases


@lru_cache(maxsize=None)
def padron(semilla: int = SEMILLA_CLIENTES) -> tuple[Persona, ...]:
    rng = random.Random(semilla)
    personas: list[Persona] = []
    gid = 0
    for _, cantidad, bases in SEGMENTOS:
        for _ in range(cantidad):
            gid += 1
            nombre = rng.choice(NOMBRES)
            ap1 = rng.choice(APELLIDOS)
            ap2 = rng.choice(APELLIDOS)
            dominio = rng.choices([d for d, _ in DOMINIOS], weights=[w for _, w in DOMINIOS])[0]
            provincia = rng.choices([p for p, _ in PROVINCIAS], weights=[w for _, w in PROVINCIAS])[0]
            local = f"{normalizar(nombre)}.{normalizar(ap1)}{gid}".replace("-", "")
            personas.append(Persona(gid, nombre, ap1, ap2, f"{local}@{dominio}", provincia, bases))
    return tuple(personas)


def clientes_de(base: str, semilla: int = SEMILLA_CLIENTES) -> list[Persona]:
    """Los 1000 clientes de una base ("pg", "ss" o "mongo")."""
    if base not in BASES:
        raise ValueError(f"base desconocida: {base!r}; usa una de {BASES}")
    return [p for p in padron(semilla) if p.esta_en(base)]


if __name__ == "__main__":
    for b in BASES:
        print(b, len(clientes_de(b)), "clientes")
    emails = [p.email for p in padron()]
    print("correos únicos:", len(set(emails)), "de", len(emails))
    print("ejemplo:", padron()[0].nombre_completo, padron()[0].email)
