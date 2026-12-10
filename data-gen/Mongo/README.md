# Generador de datos: Cadena 3 (MongoDB Atlas)

Llena las 6 colecciones de [etl/mongodb/init/01_schema.js](../../etl/mongodb/init/01_schema.js) con datos sintéticos (Faker) que cumplen sus validadores.

| Colección | Documentos | Notas |
|---|---|---|
| `users` | 1000 | 4 géneros de la especificación; 1 % con `isDeleted` |
| `branchStores` | 9 | 8 tiendas físicas + 1 centro en línea (recibe las ventas WEB y APP) |
| `suppliers` | 40 | |
| `products` | 1000 | Salen del catálogo maestro ([../common/catalogo.py](../common/catalogo.py)); 2 % con `isDeleted` |
| `inventory` | 9000 | Stock de cada producto en cada tienda |
| `sales` | 10 000 | 1 a 10 líneas, 1 a 50 unidades, USD con `Decimal128`, 18 % de las líneas con descuento |

## Uso
Desde la raíz del repo, con `MONGODB_URI` y `MONGODB_DB` en el `.env` y el esquema ya creado:

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python data-gen/Mongo/generar_mongo.py --dry-run     # genera y valida, no escribe
.venv/bin/python data-gen/Mongo/generar_mongo.py               # inserta (se detiene si ya hay datos)
.venv/bin/python data-gen/Mongo/generar_mongo.py --reset       # borra las 6 colecciones e inserta
.venv/bin/python data-gen/Mongo/generar_mongo.py --out data-gen/output/mongo   # además guarda Extended JSON
```

**Con Docker** (no necesita el `.venv`; necesita el esquema ya creado y carga con `--reset`, o sea que **borra lo que haya**):
```bash
docker compose -f docker-compose.isaac.yml run --rm mongo_cadena3_seed
```

Con la misma `--seed` (por defecto 3) siempre salen los mismos datos.

## Productos compartidos con las otras bases
El catálogo maestro es determinista y no usa Faker, así que los generadores de PostgreSQL y SQL Server sacan los mismos productos con `productos_de("pg")` y `productos_de("ss")`.

| Producto en Mongo | `equivalencias` |
|---|---|
| Compartido con SQL Server (200) o PostgreSQL (500) | `sku` = sku común del catálogo |
| Compartido con PostgreSQL, donde llega con `sku` nulo (~10 %) | `sku` = nombre normalizado + "-" + categoría (el que genera el warehouse, regla 3) |
| Solo en Mongo (300) | casi siempre sin `equivalencias` |
| Cualquiera, al azar (35 %) | además `codigo_alt` = `ALT-######` |

Para que Apriori encuentre algo, el catálogo define canastas de 2 o 3 productos que se compran juntos; el 35 % de las ventas incluye una. Cada canasta sale de un solo segmento, así que las canastas de productos compartidos aparecen también en la otra base.

## Comprobar que el catálogo es igual en las 2 computadoras
```bash
.venv/bin/python data-gen/common/catalogo.py
```
Imprime una huella (hoy `57b6d78951f5`). Si coincide en la computadora de Samuel, los 2000 productos y las 72 canastas son idénticos. Si no coincide, revisen que tengan el mismo código del catálogo y la misma versión de Python. Faker está fijado en `requirements.txt` para que este generador también dé siempre los mismos clientes y ventas.
