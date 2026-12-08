# Data Warehouse Retail

Data warehouse (esquema estrella) alimentado por 3 pipelines ETL incrementales desde
PostgreSQL, SQL Server y MongoDB, a través de una API de ingesta (HTTPS + API key).
Incluye SCD tipo 2, tipo de cambio diario (BCCR), recomendaciones (Apriori e item-based)
y dashboards en Power BI.

## Autores
- Samuel: Cadena 1 (PostgreSQL), Cadena 2 (SQL Server), ETL y tests de esas fuentes
- Isaac: Cadena 3 (MongoDB), warehouse, API de ingesta, recomendaciones y Power BI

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
Cada computadora levanta su parte:
```bash
cp .env.example .env
docker compose -f docker-compose.samuel.yml up -d   # Postgres + SQL Server
docker compose -f docker-compose.isaac.yml up -d    # MongoDB + warehouse + API
```

## Flujo de trabajo
- `main` está protegida: solo entra por pull request.
- Ramas: `feat/samuel-<tema>`, `feat/isaac-<tema>`.
- Commits cortos y claros (ej. `feat(etl-postgres): lectura por watermark`).
