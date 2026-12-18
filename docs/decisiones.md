# Registro de decisiones

## Decisiones tomadas

| Fecha | Decisión | Motivo |
|---|---|---|
| 2026-12-08 | Carga incremental por watermark | Más simple que CDC para el plazo |
| 2026-12-09 | Cadena 3 en MongoDB Atlas en vez de Docker | El esquema se crea con un script que corre desde Docker contra Atlas |
| 2026-12-09 | Mongo usa `isDeleted` y `updatedAt` (camelCase) | Mantener la convención de nombres de Mongo; los llenan el generador y el frontend |
| 2026-12-09 | Colección `inventory` aparte de `products` | Que los cambios de stock no disparen la re-extracción del producto en el ETL |
| 2026-12-14 | El modelo definitivo del warehouse es `warehouse.dbml`: dos estrellas (ventas y metas) | Reemplaza el modelo anterior; es la versión acordada |
| 2026-12-14 | Los hechos se guardan en USD; la API convierte al insertar con `colones_por_dolar` de `dim_fecha` | Una sola moneda para sumar las 3 cadenas; se vuelve a colones con monto × tipo de cambio |
| 2026-12-14 | El tipo de cambio vive en `dim_fecha`; una función repite el último valor en fines de semana y feriados | Todo día con ventas debe tener tipo de cambio |
| 2026-12-14 | `equivalencias` (no `dim_equivalencias`) | No es una dimensión: es una tabla de apoyo que empareja productos entre cadenas |
| 2026-12-14 | `dim_producto`: una fila por versión, con `vigente_desde` como única columna de historial | El fin de una versión es el inicio de la siguiente (`vw_producto_historial`) |
| 2026-12-14 | Precio y costo del producto en su moneda original | Convertirlos cada día crearía versiones falsas |
| 2026-12-14 | `fact_ventas` a nivel de cliente, día, tienda, canal y versión de producto | Es el grano definido en el modelo |
| 2026-12-14 | El ETL recalcula la fila completa y la API la reemplaza (no la suma) | Reenviar un lote no duplica ni infla las ventas |
| 2026-12-14 | Cliente "no identificado" con `id_cliente = -1` | `id_cliente` es parte de la llave primaria y no admite nulos |
| 2026-12-14 | Clientes únicos por correo (sin importar mayúsculas) | Una fila por persona real aunque compre en varias cadenas |
| 2026-12-14 | Costo y margen se calculan en `vw_ventas`, no se almacenan | Los hechos solo guardan lo que define el modelo |
| 2026-12-14 | Tablas de control (`etl_watermark`, `etl_run_log`) en el esquema `ctl` | Separarlas de las dos estrellas |
| 2026-12-14 | `sku` puede ser nulo en `producto` de la Cadena 1 (sigue `UNIQUE`) | Lo dice la especificación y el DBML; en esos casos el ETL empareja por nombre |
| 2026-12-14 | Correo obligatorio y único (sin importar mayúsculas) en los clientes de las Cadenas 1 y 2 | El warehouse empareja clientes por correo |
| 2026-12-14 | Los generadores de PostgreSQL y SQL Server escriben un archivo SQL que se carga con psql/sqlcmd dentro del contenedor | Sin dependencias ni drivers de Python; el archivo se puede revisar |
| 2026-12-14 | Padrón compartido de 2000 clientes con el mismo reparto que el catálogo | Permite probar el emparejamiento de clientes por correo entre cadenas |
| 2026-12-14 | PostgreSQL y SQL Server venden en colones, con canales y categorías de vocabulario propio | La heterogeneidad que el ETL debe unificar |
| 2026-12-14 | 10 000 ventas por cadena (2025-12-01 a 2026-11-30), ~10 % sin cliente y ~1 % anuladas | Cubre ventas anónimas y borrados lógicos en el ETL |

## Pendientes de acordar

| Tema | Propuesta actual |
|---|---|
| Motor del warehouse | PostgreSQL (el DDL actual lo asume) |
| Dónde vive la lógica de upsert y de versiones de producto | API de ingesta |
| Capa de staging | Sin definir |
| Tipo de cambio del BCCR | Compra o venta (por confirmar) |
| Estados de venta que se cargan | Solo PAGADA (por confirmar) |
| Canasta para Apriori | Mismo cliente, día, tienda y canal; se excluyen ventas sin cliente |
| Origen de las metas | Sin definir |
| Proveedores | Fuera del warehouse: no hay KPI de concentración |
| Precisión de `monto_total_ventas` | 2 decimales (el DBML); ampliar si se quiere evitar la diferencia al volver a colones |
| Correo obligatorio y SKU opcional en las bases de las cadenas | Ajustar los esquemas de las Cadenas 1 y 2 |
| KPIs del dashboard | Propuesta de 2 páginas: Negocio y Recomendaciones |
| Frecuencia de los DAGs | ETL cada 10-15 min; tipo de cambio y recomendaciones una vez al día |
