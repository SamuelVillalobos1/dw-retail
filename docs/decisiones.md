# Registro de decisiones
| Fecha | Decisión | Motivo |
|---|---|---|
| 2026-12-08 | Modelo en esquema estrella | Mejor rendimiento en Power BI |
| 2026-12-08 | Carga incremental por watermark | Más simple que CDC para el plazo |
| 2026-12-09 | Cadena 3 en MongoDB Atlas en vez de Docker | El esquema se crea con un script que corre desde Docker contra Atlas |
| 2026-12-09 | Mongo usa `isDeleted` y `updatedAt` (camelCase) | Mantener la convención de nombres de Mongo; los llenan el generador y el frontend |
| 2026-12-09 | Colección `inventory` aparte de `products` | Que los cambios de stock no disparen la re-extracción del producto en el ETL |
