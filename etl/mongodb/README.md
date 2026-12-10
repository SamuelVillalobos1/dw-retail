# ETL mongodb
Extrae cambios con watermark, transforma y envía lotes de 500 a la API de ingesta.

## Crear el esquema en Atlas (Docker)

1. Copia el `.env` y llena estas dos variables:
   ```bash
   cp .env.example .env
   ```
   ```env
   MONGODB_URI="mongodb+srv://<usuario>:<clave>@<cluster>/?retryWrites=true&w=majority"
   MONGODB_DB="Cadena3"
   ```
   En Atlas, tu IP tiene que estar en **Network Access**.

2. Corre el script de esquema (crea las colecciones, los validadores y los índices, y luego se apaga):
   ```bash
   docker compose -f docker-compose.isaac.yml run --rm mongo_cadena3_init
   ```
   Al final debe imprimir `Listo: esquema de la Cadena 3 en la base Cadena3`.

Se puede correr las veces que haga falta: si una colección ya existe, solo le actualiza el validador.
Los documentos que ya estaban no se revalidan; solo los nuevos y los que se modifiquen.

**Sin Docker** (con `mongosh` instalado):
```bash
set -a; source .env; set +a
mongosh "$MONGODB_URI" etl/mongodb/init/01_schema.js
```

## Colecciones
| Colección | Equivale a | Notas |
|---|---|---|
| `users` | cliente | |
| `branchStores` | tienda | |
| `suppliers` | proveedor | colección aparte para el SCD2 de proveedores |
| `products` | producto | `codigo_variante` único + `equivalencias {sku, codigo_alt}` opcional; categoría embebida; `supplierId` |
| `inventory` | — | stock por producto y tienda (no está en la especificación; el ETL no lo extrae) |
| `sales` | venta + detalle | 1 a 10 líneas en `items`, 1 a 50 unidades por línea; montos en USD con `NumberDecimal` |

Canales: `WEB`, `TIENDA`, `APP`. Géneros: `Masculino`, `Femenino`, `no binario`, `género fluido`.

Todas llevan `createdAt`, `updatedAt` (el watermark del ETL) e `isDeleted` (borrado lógico: no borres documentos de verdad).
En `sales`, el validador exige que `subtotal = unitPrice * quantity - discount` en cada línea y que `total` sea la suma de los subtotales.
