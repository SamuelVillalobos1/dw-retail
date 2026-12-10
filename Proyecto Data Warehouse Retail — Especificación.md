# Proyecto Data Warehouse Retail — Especificación

Dec 7, 2026 · @Isaac

## Resumen

Un empresario ficticio tiene 3 retail stores, cada una con un sistema distinto: PostgreSQL, SQL Server y MongoDB. El proyecto integra las 3 en un data warehouse mediante ETL incremental, para que el empresario tome decisiones de negocio con dashboards de Power BI y 2 algoritmos de recomendación de productos.

Lo construimos entre 2 personas, en 2 computadoras.

## Arquitectura

PostgreSQL, SQL Server y el data warehouse corren en Docker: PostgreSQL y SQL Server en la computadora de Samuel, y el data warehouse en la de Isaac. MongoDB corre en MongoDB Atlas (en la nube) y lo administra Isaac; su esquema se crea con un script que corre desde Docker. Ningún ETL escribe directo al warehouse: todo entra por la API de ingesta.

&#91;embedded content: arquitectura · 2 computadoras, 3 fuentes, 1 API de ingesta\]

## Fuentes de datos y volumen

Los datos son sintéticos, generados con una IA. Cada base tiene 1000 clientes, 1000 productos y 10 000 ventas (30 000 en total). Cada factura tiene entre 1 y 10 líneas, y cada línea entre 1 y 50 unidades.

| Retail store | Base de datos | Máquina | Clientes | Productos |
| --- | --- | --- | --- | --- |
| Retail store nº 1 | PostgreSQL | Samuel | 1000 | 1000 |
| Retail store nº 2 | SQL Server | Samuel | 1000 | 1000 |
| Retail store nº 3 | MongoDB (Atlas) | Isaac | 1000 | 1000 |

Entidades a llenar en cada retail store:

- Clientes
- Productos
- Facturas (ventas) y líneas de factura
- Canales de venta
- Proveedores
- Localizaciones por tienda

### Productos compartidos entre bases

De los 1000 productos de cada base, una parte se repite en otra base para poder probar la tabla de equivalencia.

| Bases | Productos compartidos |
| --- | --- |
| PostgreSQL y SQL Server | 300 |
| PostgreSQL y MongoDB | 500 |
| MongoDB y SQL Server | 200 |

Si ningún producto está en las 3 bases, quedan 2000 productos distintos: 200 solo en PostgreSQL, 500 solo en SQL Server y 300 solo en MongoDB.

### Valores que cambian entre bases

| Dato | PostgreSQL | SQL Server | MongoDB |
| --- | --- | --- | --- |
| Canales de venta | web, tienda | web, tienda, marketplace | WEB, TIENDA, APP |
| Género del cliente | M, F, otro | M, F, x | Masculino, Femenino, no binario, género fluido |
| Moneda | CRC | CRC o USD | USD |
| Código de producto | `sku` (puede ser nulo) | `sku` | `codigo_variante` + `equivalencias {sku, codigo_alt}` opcional |

Los montos se guardan en el warehouse solo en USD, convertidos con el tipo de cambio del día de la venta. El monto en CRC se obtiene cruzando con la tabla de tipo de cambio.

### Catálogos estáticos de canales y géneros

Los canales y los géneros se traducen a valores fijos del warehouse con un catálogo estático.

| Canal en el warehouse | PostgreSQL | SQL Server | MongoDB |
| --- | --- | --- | --- |
| Web | web | web | WEB |
| Tienda | tienda | tienda | TIENDA |
| Marketplace |  | marketplace |  |
| App |  |  | APP |

| Género en el warehouse | PostgreSQL | SQL Server | MongoDB |
| --- | --- | --- | --- |
| Masculino | M | M | Masculino |
| Femenino | F | F | Femenino |
| No binario |  | x | no binario, género fluido |
| Otro | otro |  |  |

## Pipelines ETL e API de ingesta

Hay 3 pipelines ETL incrementales, uno por base de datos fuente. Ninguno escribe directo en el warehouse: todos envían los datos a una API de ingesta.

- **Carga incremental por watermark:** cada base marca cuándo o en qué orden cambió cada fila: `updated_at` en PostgreSQL, `rowversion` en SQL Server y `updatedAt` en MongoDB. Cada ETL lee solo las filas con un valor mayor a su último watermark.
- **Tabla de watermarks:** vive en el warehouse y guarda el último valor leído de cada fuente (`updatedat_psql`, `lastrv_mssql`, `updatedat_mongo`). Los ETL la consultan a través de la misma API de ingesta.
- **Borrados:** soft delete con una columna `is_deleted`, para que el watermark detecte el borrado.
- **Lotes:** los ETL hacen POST en lotes de 500 registros.
- **Atomicidad:** cada lote se inserta completo o no se inserta nada.
- **Seguridad:** la API se expone por HTTPS (TLS) y autentica cada request con API key.

### Decisiones por ETL

Tabla por llenar con las decisiones de cada pipeline.

| ETL | Extracción | Cómo evita duplicados | CRC → USD |
| --- | --- | --- | --- |
| `etl_postgres` |  |  |  |
| `etl_sqlserver` |  |  |  |
| `etl_mongodb` |  |  |  |

## Orquestación con DAGs

Apache Airflow orquesta todos los procesos del proyecto. Cada proceso es un DAG (grafo dirigido acíclico): un conjunto de tareas con el orden en que deben correr y sin ciclos. Airflow programa cada DAG, reintenta las tareas que fallan y muestra en una interfaz web qué corrió y qué falló.

| DAG | Qué hace | Cuándo corre |
| --- | --- | --- |
| `etl_postgres` | Extrae los cambios dentro de la retail store nº 1 del cliente, los transforma y los envía a la API | Una vez al día, solo si tipo\_cambio\_diario terminó correctamente |
| `etl_sqlserver` | Lo mismo para la retail store nº 2 | Una vez al día, solo si tipo\_cambio\_diario terminó correctamente |
| `etl_mongodb` | Lo mismo para la retail store nº 3 | Una vez al día, solo si tipo\_cambio\_diario terminó correctamente |
| `tipo_cambio_diario` | Consulta el BCCR y guarda el tipo de cambio del día | Una vez al día |
| `recomendaciones` | Recalcula Apriori desde las líneas de factura de las bases OLTP y el item-based, y guarda los resultados en el warehouse | Al terminar los 3 ETL |

Cada DAG de ETL tiene 3 tareas en orden: extraer, transformar y enviar los lotes de 500 a la API. Si una tarea falla, las siguientes no corren y Airflow la reintenta.

El orden diario es: primero `tipo_cambio_diario`; si termina correctamente, corren los 3 DAGs de ETL; al terminar los 3, corre `recomendaciones`. Si el tipo de cambio falla, ese día no corre ningún ETL.

&#91;embedded content: DAGs · 3 ETL en paralelo, recomendaciones al final\]

## Modelo del data warehouse

El warehouse usa esquema estrella: una tabla de hechos de ventas rodeada de dimensiones (producto, cliente, proveedor, canal de venta, tienda/localización, fecha y retail store). Cada retail store se identifica con su id\_retail\_store.

### Tabla de equivalencia de productos

Cada retail store identifica sus productos de forma distinta (ver «Valores que cambian entre bases»). La tabla de equivalencia mapea cada producto de cada retail store a un `producto_global_id` del warehouse. El mapeo se hace una sola vez, cuando el producto aparece por primera vez, con estas reglas en orden:

1. `sku` igual entre PostgreSQL y SQL Server, o contra `equivalencias.sku` de MongoDB.
2. `equivalencias.codigo_alt` de MongoDB.
3. Sin código (el `sku` nulo de PostgreSQL): se genera el sku como nombre del producto normalizado + "-" + categoría.

Siempre que se crea un producto, se crea también su equivalencia. Así basta buscar en `Equivalencias` para saber si el producto ya existe: si lo encuentra por alguno de sus códigos, se asocia a esa fila; si no, se crea una fila nueva.

La tabla `Equivalencias` tiene una fila por producto, con su código en cada base:

| Columna | Tipo | Llave |
| --- | --- | --- |
| id | int | PK |
| sku | varchar |  |
| codigo\_variante | varchar |  |
| codigo\_alt | varchar |  |

Ejemplo:

| id | sku | codigo\_variante | codigo\_alt |
| --- | --- | --- | --- |
| 77 | A-55 | VAR-551 | ALT-9 |
| 78 | arroz-integral-1kg-granos |  |  |

Si el `sku` llega nulo desde PostgreSQL, se genera como `nombreproductonormalizado-categoria` (fila 78 del ejemplo).

### SCD tipo 2 en productos y proveedores

Cuando cambia un atributo (precio, categoría, proveedor de un producto), no se sobrescribe la fila: se cierra la versión vieja y se inserta una nueva. Así cada venta queda ligada a como era el producto el día en que se vendió.

Cada dimensión SCD2 lleva estas columnas extra:

- **Llave sustituta** (`producto_sk`): id propio del warehouse, distinto por versión.
- **Llave natural** (`producto_id`): id del producto en el sistema origen; se repite entre versiones.
- **`fecha_inicio` y `fecha_fin`:** rango en que esa versión fue válida.
- **`es_actual`:** marca la versión vigente.

Ejemplo, el precio de un arroz sube el 1 de diciembre:

| producto\_sk | producto\_id | nombre | precio (₡) | fecha\_inicio | fecha\_fin | es\_actual |
| --- | --- | --- | --- | --- | --- | --- |
| 101 | A-55 | Arroz 1 kg | 1200 | 2026-01-01 | 2026-11-30 | No |
| 245 | A-55 | Arroz 1 kg | 1350 | 2026-12-01 | 9999-12-31 | Sí |

Una venta del 15 de noviembre apunta a la llave 101; una del 5 de diciembre, a la 245. El ETL, al encontrar un cambio, actualiza `fecha_fin` y `es_actual` de la fila vieja e inserta la nueva en la misma transacción.

Para detectar el cambio, el ETL compara un hash de los atributos del producto con el de su versión actual. Si cualquiera cambia, se crea una versión nueva con una `producto_sk` nueva, y las ventas anteriores siguen apuntando a la vieja.

El nombre del producto no se versiona: se sobrescribe con el último cambio, venga de la retail store que venga, en todas las filas de ese producto (SCD tipo 1). Por eso el hash del SCD2 no incluye el nombre, y el dashboard siempre muestra un solo nombre por producto.

## Tipo de cambio diario

Un job corre una vez al día y consulta el tipo de cambio colones–dólares en el web service del Banco Central de Costa Rica (BCCR). El valor se guarda en el warehouse por fecha, para saber cuánto valían en dólares las ventas de cada día.

## Algoritmos de recomendación

Se implementan 2 algoritmos de recomendación. Apriori se calcula desde las bases OLTP, porque necesita las líneas de cada factura y el warehouse no las guarda. Los resultados ya calculados se guardan en el warehouse, y Power BI los consulta desde ahí.

1. **Market basket con Apriori:** encuentra qué productos se compran juntos en una misma venta.
2. **Filtrado colaborativo item-based:** recomienda productos similares a los que ya compró un cliente, según los patrones de compra.

Al consultar las recomendaciones hay que descartar las que no tienen sentido por diferencias entre bases, por ejemplo reglas con productos que faltan en otra retail store o que no tienen equivalencia. Esa transformación está por definir.

## Power BI

El dashboard se hace en Power BI Desktop y debe reflejar los cambios en tiempo real: apenas un ETL termina de cargar, los datos nuevos aparecen en el dashboard.

El dashboard debe mostrar:

- KPIs claros según las necesidades del negocio (por definir).
- Un resumen de los algoritmos de recomendación: qué se recomienda con otros productos y qué se vende junto.

**Cómo se logra el tiempo real:** Power BI Desktop se conecta al warehouse en modo DirectQuery, que consulta la base en cada visual en vez de copiar los datos. Además se activa Automatic page refresh, que vuelve a consultar cada pocos segundos. En modo Import el dashboard solo cambiaría al refrescar a mano.

## Frontend CRUD

Un frontend sencillo opera las 3 bases OLTP. En cada base permite:

- Crear, editar y eliminar productos (eliminar aplica soft delete). El sku no se puede editar una vez creado el producto.
- Crear facturas y sus líneas de factura.

Crear una factura simula una compra: al añadir productos, se actualizan sus recomendaciones.

## CI/CD

Un pipeline de CI/CD prueba que cualquier ETL editado siga funcionando. Usa tests de integración con Testcontainers: en cada corrida levanta instancias temporales de PostgreSQL, SQL Server y MongoDB con datos semilla, ejecuta los ETL y valida lo que llega al warehouse.

## Por definir

- [ ] KPIs del dashboard según las necesidades del negocio
- [ ] Transformación para descartar recomendaciones inconsistentes entre bases
- [ ] Fuente del item-based: bases OLTP o warehouse
