-- Prueba de humo del modelo. Todo ocurre dentro de una transacción
-- que termina en ROLLBACK: no deja ningún dato en el warehouse.
BEGIN;

-- ---------- Tipo de cambio: el viernes 4 dic es oficial y se repite sábado, domingo y lunes ----------
UPDATE dim_fecha SET colones_por_dolar = 500 WHERE fecha = '2026-12-04';
-- Esperado: 3 (5, 6 y 7 de diciembre)
SELECT completar_colones_por_dolar('2026-12-07') AS dias_rellenados;

-- ---------- Un producto real con 3 versiones: 2 en colones (PostgreSQL) y 1 en dólares (MongoDB) ----------
INSERT INTO equivalencias (sku, codigo_mongo) VALUES ('A-55', 'RICE-1');

INSERT INTO dim_producto (id_equivalencias, nombre, categorias, cadena_origen, precio, costo, moneda, vigente_desde)
    SELECT id_equivalencias, 'Arroz 1 kg', ARRAY['Granos','Abarrotes'], 'PostgreSQL', 1200, 900, 'CRC', DATE '2026-01-01'
    FROM equivalencias WHERE sku = 'A-55'
    UNION ALL
    SELECT id_equivalencias, 'Arroz 1 kg', ARRAY['Granos','Abarrotes'], 'PostgreSQL', 1350, 1000, 'CRC', DATE '2026-12-01'
    FROM equivalencias WHERE sku = 'A-55'
    UNION ALL
    SELECT id_equivalencias, 'Arroz 1 kg', ARRAY['Granos'], 'MongoDB', 10, 6, 'USD', DATE '2026-01-01'
    FROM equivalencias WHERE sku = 'A-55';

INSERT INTO dim_tienda (nombre, ubicacion, cadena)
    VALUES ('Tienda C1', 'San Jose', 'Cadena 1'), ('Tienda C3', 'Heredia', 'Cadena 3');
INSERT INTO dim_cliente (nombre, correo, fecha_afiliacion) VALUES ('Ana', 'ana@correo.com', '2026-01-10');

-- ---------- Ventas del sábado 5 dic (la API convierte a dólares con el tipo de cambio del día) ----------
-- Cadena 1, en colones: 2 unidades a 1350 = 2700 colones -> 5.40 dólares. Usa la versión de precio 1350.
INSERT INTO fact_ventas (id_fecha, id_cliente, id_tienda, id_canal, id_producto, unidades, monto_total_ventas, cantidad_facturas)
    SELECT 20261205, cl.id_cliente, t.id_tienda, c.id_canal, p.id_producto,
           2, ROUND(2 * 1350 / colones_por_dolar_de('2026-12-05'), 2), 1
    FROM dim_cliente cl, dim_tienda t, dim_canal c, dim_producto p
    WHERE cl.correo = 'ana@correo.com' AND t.nombre = 'Tienda C1' AND c.medio = 'tienda'
      AND p.cadena_origen = 'PostgreSQL' AND p.precio = 1350;

-- Cadena 3, en dólares: 1 unidad a 10 menos 1 de descuento = 9.00 dólares
INSERT INTO fact_ventas (id_fecha, id_cliente, id_tienda, id_canal, id_producto, unidades, monto_total_ventas, cantidad_facturas)
    SELECT 20261205, cl.id_cliente, t.id_tienda, c.id_canal, p.id_producto, 1, 9.00, 1
    FROM dim_cliente cl, dim_tienda t, dim_canal c, dim_producto p
    WHERE cl.correo = 'ana@correo.com' AND t.nombre = 'Tienda C3' AND c.medio = 'app'
      AND p.cadena_origen = 'MongoDB';

-- Meta de diciembre para la tienda de la Cadena 1 (primer día del mes)
INSERT INTO fact_metas (id_fecha, id_tienda, id_canal, id_producto, meta_venta)
    SELECT 20261201, t.id_tienda, c.id_canal, p.id_producto, 100.00
    FROM dim_tienda t, dim_canal c, dim_producto p
    WHERE t.nombre = 'Tienda C1' AND c.medio = 'tienda' AND p.cadena_origen = 'PostgreSQL' AND p.precio = 1350;

-- ---------- Verificaciones: fallan con un mensaje claro ----------
DO $$
BEGIN
    IF (SELECT COUNT(*) FROM fact_ventas) <> 2 THEN
        RAISE EXCEPTION 'PRUEBA FALLIDA: se esperaban 2 filas de ventas';
    END IF;
    IF (SELECT COUNT(*) FROM fact_metas) <> 1 THEN
        RAISE EXCEPTION 'PRUEBA FALLIDA: se esperaba 1 meta';
    END IF;
END $$;

-- Una fecha sin tipo de cambio debe fallar
DO $$
BEGIN
    PERFORM colones_por_dolar_de('2026-01-01');
    RAISE EXCEPTION 'PRUEBA FALLIDA: debía fallar sin tipo de cambio';
EXCEPTION WHEN raise_exception THEN
    IF SQLERRM LIKE 'PRUEBA FALLIDA%' THEN RAISE; END IF;
END $$;

-- Una meta que no es del primer día del mes debe rechazarse
DO $$
BEGIN
    INSERT INTO fact_metas (id_fecha, id_tienda, id_canal, id_producto, meta_venta)
        SELECT 20261215, id_tienda, 1, (SELECT MIN(id_producto) FROM dim_producto), 1 FROM dim_tienda LIMIT 1;
    RAISE EXCEPTION 'PRUEBA FALLIDA: debía rechazar una meta fuera del primer dia del mes';
EXCEPTION WHEN check_violation THEN NULL;
END $$;

-- Esperado:
--   Cadena 1 | tienda | Arroz 1 kg | 2 | monto_usd 5.40 | monto_crc 2700.00 | costo_total_usd 4.00 | margen_usd 1.40
--   Cadena 3 | app    | Arroz 1 kg | 1 | monto_usd 9.00 | monto_crc 4500.00 | costo_total_usd 6.00 | margen_usd 3.00
SELECT cadena, medio, producto, unidades, monto_usd, monto_crc, costo_total_usd, margen_usd
FROM vw_ventas ORDER BY cadena;

-- Esperado: la versión de 1200 termina el 2026-12-01 (donde empieza la de 1350)
--   MongoDB    | 10   | 2026-01-01 | (vacío)    | t
--   PostgreSQL | 1200 | 2026-01-01 | 2026-12-01 | f
--   PostgreSQL | 1350 | 2026-12-01 | (vacío)    | t
SELECT cadena_origen, precio, vigente_desde, vigente_hasta, es_vigente
FROM vw_producto_historial ORDER BY cadena_origen, vigente_desde;

ROLLBACK;
