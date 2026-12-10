# Data Warehouse Retail

Data warehouse (esquema estrella) alimentado por 3 pipelines ETL incrementales desde
PostgreSQL, SQL Server y MongoDB Atlas, a través de una API de ingesta (HTTPS + API key).
Incluye SCD tipo 2, tipo de cambio diario (BCCR), recomendaciones (Apriori e item-based)
y dashboards en Power BI.

## Autores
- Samuel: Cadena 1 (PostgreSQL), Cadena 2 (SQL Server), ETL y tests de esas fuentes
- Isaac: Cadena 3 (MongoDB Atlas), warehouse, API de ingesta, recomendaciones y Power BI

## Estructura
| Carpeta | Contenido |
|---|---|
| `warehouse/` | DDL del data warehouse y seeds |
| `api/` | API de ingesta (FastAPI) |
| `etl/postgres`, `etl/sqlserver`, `etl/mongodb` | Un pipeline por fuente |
| `etl/common/` | Código compartido (cliente de la API, watermark, lotes) |
| `data-gen/` | Catálogo maestro y generador de datos sintéticos |
| `recommender/` | Apriori e item-based |
| `airflow/dags/` | DAGs de orquestación |
| `tests/integration/` | Tests de integración (Testcontainers) |
| `powerbi/` | Archivo .pbix y capturas |
| `docs/` | Especificación, diagramas, decisiones |

## Levantar el entorno
Cada computadora levanta su parte. Primero copia y llena el `.env`:
```bash
cp .env.example .env
```

**Samuel** (PostgreSQL + SQL Server):
```bash
docker compose -f docker-compose.samuel.yml up -d
```

**Isaac** (MongoDB Atlas): la Cadena 3 vive en Atlas, así que no se levanta ningún Mongo local.
Llena `MONGODB_URI` y `MONGODB_DB` en el `.env`, agrega tu IP en *Network Access* de Atlas y crea el esquema:
```bash
docker compose -f docker-compose.isaac.yml run --rm mongo_cadena3_init
```
Detalles en [etl/mongodb/README.md](etl/mongodb/README.md). El warehouse y la API de ingesta se agregan a
`docker-compose.isaac.yml` cuando estén listos.

## Flujo de trabajo
- `main` está protegida: solo entra por pull request, con 1 aprobación y el CI en verde.
- Cada persona trabaja en su propia rama: `samuel` o `isaac`.
- Un solo PR abierto por persona a la vez, de su rama hacia `main` (Squash and merge).
- Después de que se mezcla un PR, sincronizar la rama personal con `main`:
  `git fetch origin && git reset --hard origin/main && git push --force-with-lease origin samuel`
  (solo cuando no hay cambios sin mezclar).
- Al empezar el día: `git checkout <rama> && git fetch origin && git merge origin/main`.
- Commits cortos y claros (ej. `feat(etl-postgres): lectura por watermark`).
