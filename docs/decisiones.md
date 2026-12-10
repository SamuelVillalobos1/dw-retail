# Registro de decisiones

## Decisiones tomadas

| Fecha | Decisión | Motivo |
|---|---|---|
| 2026-12-08 | Modelo en esquema estrella | Mejor rendimiento en Power BI |
| 2026-12-08 | Carga incremental por watermark | Más simple que CDC para el plazo |
| 2026-12-09 | Cadena 3 en MongoDB Atlas en vez de Docker | El esquema se crea con un script que corre desde Docker contra Atlas |
| 2026-12-09 | Mongo usa `isDeleted` y `updatedAt` (camelCase) | Mantener la convención de nombres de Mongo; los llenan el generador y el frontend |
| 2026-12-09 | Colección `inventory` aparte de `products` | Que los cambios de stock no disparen la re-extracción del producto en el ETL |
| 2026-12-09 | Hechos con granularidad de línea de venta (`fact_venta_linea`) | Apriori necesita saber qué productos van en la misma venta |
| 2026-12-09 | Llave sustituta (`_sk`) y llave natural (`_origen`) como `TEXT` | MongoDB usa ObjectId (texto); Postgres y SQL Server usan números |
| 2026-12-09 | SCD tipo 2 en producto y proveedor, con índice único parcial `WHERE es_actual` | Conserva el historial de precios y proveedores; la base impide dos versiones vigentes |
| 2026-12-09 | `dim_producto` por producto de cada cadena, más `producto_maestro` y `producto_equivalencia` | Cada cadena tiene su propio SKU y precio; el producto maestro permite comparar entre cadenas |
| 2026-12-10 | Los hechos se guardan en USD; la API convierte al insertar con el tipo de cambio del día y lo guarda en cada línea | Una sola moneda para sumar las 3 cadenas; con el tipo de cambio guardado se puede volver a colones |
| 2026-12-10 | `moneda` en `dim_cadena` (C1 y C2 CRC, C3 USD) | La API sabe qué montos convertir |
| 2026-12-10 | `dim_producto` conserva precio y costo en la moneda original de su cadena | Si se convirtieran a USD con el tipo de cambio de cada día, SCD2 crearía una versión nueva a diario |
| 2026-12-10 | Función `tipo_cambio_vigente(fecha)` con respaldo al último día anterior, y error si no hay ninguno | Fines de semana y feriados no bloquean la carga; sin tipo de cambio no se inserta nada inventado |
| 2026-12-10 | Medida `descuento_usd` en los hechos; la venta neta es cantidad × precio − descuento | La Cadena 3 tiene descuentos por línea |
| 2026-12-10 | `estado_venta` en los hechos; solo `PAGADA` cuenta como ingreso (`cuenta_como_ingreso`) | Los 4 estados de la Cadena 3 significan cosas distintas para los ingresos |
| 2026-12-10 | El histórico del BCCR se carga antes que las ventas | La API necesita un tipo de cambio para cada fecha de venta |
| 2026-12-09 | Medidas (`monto`, `costo_total`, `margen`) como columnas `GENERATED` | La base las calcula y no pueden quedar inconsistentes |
| 2026-12-09 | El costo de cada línea sale de la versión del producto vigente el día de la venta | El margen histórico no cambia si el costo sube después |
| 2026-12-09 | Unicidad por `(cadena, venta_id_origen, linea_id_origen)` | La API hace upsert: reenviar un lote no duplica ventas |
| 2026-12-09 | Cliente "no identificado" con `cliente_sk = -1` | Las llaves foráneas nunca son nulas y los reportes no pierden filas |
| 2026-12-09 | Campo `es_anulada` en los hechos | Propaga los borrados lógicos del origen; la vista excluye esas filas |
| 2026-12-09 | Esquemas separados: `dw` (modelo) y `ctl` (control de ETL) | Separar los datos de negocio de la bitácora y los watermarks |

## Pendientes de acordar

| Tema | Propuesta actual |
|---|---|
| Motor del warehouse | PostgreSQL (el DDL actual lo asume) |
| Dónde vive la lógica SCD2 y el upsert | API de ingesta; la alternativa es dbt |
| Capa de staging | Sin definir; depende de si la API recibe datos ya transformados o crudos |
| Tipo de cambio y estados | Se usa el de venta del BCCR (por confirmar); solo las ventas PAGADA cuentan como ingreso (por confirmar) |
| KPIs del dashboard | Propuesta de 2 páginas: Negocio y Recomendaciones |
| Frecuencia de los DAGs | ETL cada 10-15 min; tipo de cambio y recomendaciones una vez al día |
