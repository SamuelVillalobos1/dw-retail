# ETL postgres
Extrae cambios con watermark, transforma y envía lotes de 500 a la API de ingesta.
Mientras se acuerda el contrato de la API, los lotes se guardan como JSON en `etl/output/etl_postgres/`.

| Archivo | Qué hace |
|---|---|
| `extraer.py` | Lee de PostgreSQL lo que cambió desde el watermark |
| `transformar.py` | Unifica canales, convierte las ventas a dólares y da el formato del warehouse |
| `etl_postgres.py` | Ejecuta los pasos en orden y guarda el watermark al final |

## Uso
Requiere `postgres_cadena1` encendido, el `.env` lleno y `pip install psycopg2-binary python-dotenv`.
```bash
python etl/postgres/etl_postgres.py --tipo-cambio-fijo 510                # lo nuevo desde la última vez
python etl/postgres/etl_postgres.py --tipo-cambio-fijo 510 --dry-run      # muestra, sin enviar nada
python etl/postgres/etl_postgres.py --tipo-cambio-fijo 510 --reiniciar    # vuelve a leer todo
```
`--tipo-cambio-fijo` es solo para pruebas; `--tipo-cambio-archivo` lee un JSON con el valor de cada fecha.

## Reglas
- Las ventas se agrupan por cliente, día, tienda, canal y producto. Si algo cambia, se reenvía el grupo
  completo para que la API reemplace la fila, no la sume.
- Una fila con `unidades = 0` significa que todas sus ventas se anularon: hay que borrarla del warehouse.
- Si falta el tipo de cambio de una fecha, el ETL se detiene y el watermark no avanza.
- Supuesto: una venta no cambia de fecha, cliente, tienda, canal ni producto; solo se anula. Si cambiara,
  la fila vieja quedaría en el warehouse.
