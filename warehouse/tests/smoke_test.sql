-- Prueba de humo del modelo. Todo ocurre dentro de una transacción
-- que termina en ROLLBACK: no deja ningún dato en el warehouse.
BEGIN;

-- ---------- Datos de apoyo: una cadena en colones (C1) y una en dólares (C3) ----------
INSERT INTO dw.producto_maestro (nombre_estandar, categoria_estandar) VALUES ('Arroz 1 kg', 'Granos');
INSERT INTO dw.dim_proveedor (cadena_codigo, proveedor_id_origen, nombre, hash_atributos, fecha_inicio)
    VALUES ('C1', '1', 'Proveedor C1', 'x', '2026-01-01'), ('C3', 'u-1', 'Proveedor C3', 'x', '2026-01-01');
INSERT INTO dw.dim_tienda (cadena_codigo, tienda_id_origen, nombre, provincia)
    VALUES ('C1', '1', 'Tienda C1', 'San Jose'), ('C3', 'u-1', 'Tienda C3', 'Heredia');
INSERT INTO dw.dim_producto (cadena_codigo, producto_id_origen, sku_origen, nombre_origen, categoria_origen,
                             moneda, precio_lista, costo, proveedor_id_origen, producto_maestro_id,
                             nombre_estandar, categoria_estandar, hash_atributos, fecha_inicio)
    SELECT 'C1', '1', 'A-55', 'Arroz 1kg', 'Granos', 'CRC', 1350, 1000, '1', producto_maestro_id,
           nombre_estandar, categoria_estandar, 'x', DATE '2026-01-01'
    FROM dw.producto_maestro WHERE nombre_estandar = 'Arroz 1 kg'
    UNION ALL
    SELECT 'C3', 'u-1', 'RICE-1', 'Rice 1kg', 'Grains', 'USD', 10, 6, 'u-1', producto_maestro_id,
           nombre_estandar, categoria_estandar, 'x', DATE '2026-01-01'
    FROM dw.producto_maestro WHERE nombre_estandar = 'Arroz 1 kg';

-- Tipo de cambio del viernes 4 dic; las ventas son del sábado 5 dic (debe usar el del viernes)
INSERT INTO dw.tipo_cambio (fecha, compra, venta) VALUES ('2026-12-04', 500, 510);

-- ---------- Lo que hará la API: buscar el tipo de cambio y convertir a USD ----------
-- Venta en colones (C1): 2 unidades a 1350, costo 1000
INSERT INTO dw.fact_venta_linea (fecha_sk, cadena_sk, tienda_sk, canal_sk, producto_sk, proveedor_sk,
        venta_id_origen, linea_id_origen, fecha_hora_venta, estado_venta, moneda_origen,
        tipo_cambio_aplicado, tipo_cambio_fecha, cantidad, precio_unitario_usd, costo_unitario_usd, descuento_usd)
    SELECT 20261205, c.cadena_sk, t.tienda_sk, (SELECT MIN(canal_sk) FROM dw.dim_canal), p.producto_sk, pr.proveedor_sk,
           '1001', '1', '2026-12-05 10:30:00-06', 'PAGADA', 'CRC',
           tc.tipo_cambio_venta, tc.fecha_tipo_cambio, 2, 1350 / tc.tipo_cambio_venta, 1000 / tc.tipo_cambio_venta, 0
    FROM dw.dim_cadena c, dw.dim_tienda t, dw.dim_producto p, dw.dim_proveedor pr,
         LATERAL dw.tipo_cambio_vigente('2026-12-05') tc
    WHERE c.cadena_codigo = 'C1' AND t.nombre = 'Tienda C1' AND p.sku_origen = 'A-55' AND pr.nombre = 'Proveedor C1';

-- Venta en dólares (C3): 1 unidad a 10 USD, descuento de 1 USD, costo 6 (ya viene en USD)
INSERT INTO dw.fact_venta_linea (fecha_sk, cadena_sk, tienda_sk, canal_sk, producto_sk, proveedor_sk,
        venta_id_origen, linea_id_origen, fecha_hora_venta, estado_venta, moneda_origen,
        tipo_cambio_aplicado, tipo_cambio_fecha, cantidad, precio_unitario_usd, costo_unitario_usd, descuento_usd)
    SELECT 20261205, c.cadena_sk, t.tienda_sk, (SELECT MIN(canal_sk) FROM dw.dim_canal), p.producto_sk, pr.proveedor_sk,
           'uuid-9', '0', '2026-12-05 11:00:00-06', 'PAGADA', 'USD',
           tc.tipo_cambio_venta, tc.fecha_tipo_cambio, 1, 10, 6, 1
    FROM dw.dim_cadena c, dw.dim_tienda t, dw.dim_producto p, dw.dim_proveedor pr,
         LATERAL dw.tipo_cambio_vigente('2026-12-05') tc
    WHERE c.cadena_codigo = 'C3' AND t.nombre = 'Tienda C3' AND p.sku_origen = 'RICE-1' AND pr.nombre = 'Proveedor C3';

-- Si no se insertaron las dos líneas, la prueba falla con un error claro
DO $$
BEGIN
    IF (SELECT COUNT(*) FROM dw.fact_venta_linea) <> 2 THEN
        RAISE EXCEPTION 'PRUEBA FALLIDA: se esperaban 2 líneas de venta';
    END IF;
END $$;

-- Sin ningún tipo de cambio anterior, la función debe fallar
DO $$
BEGIN
    PERFORM * FROM dw.tipo_cambio_vigente('2026-01-01');
    RAISE EXCEPTION 'PRUEBA FALLIDA: debía fallar sin tipo de cambio';
EXCEPTION WHEN raise_exception THEN
    IF SQLERRM LIKE 'PRUEBA FALLIDA%' THEN RAISE; END IF;
END $$;

-- Esperado:
--   1001 (C1, colones): monto_usd 5.294118 | monto_crc 2700.00 | margen_crc 700.00 | tipo_cambio_aplicado 510.0000 | fecha 2026-12-04
--   uuid-9 (C3, dólares): monto_usd 9.000000 (10 - 1 de descuento) | margen_usd 3.000000 | monto_crc 4590.00
SELECT venta_id_origen, moneda_origen, monto_usd, margen_usd, monto_crc, margen_crc,
       tipo_cambio_aplicado, tipo_cambio_fecha
FROM dw.vw_fact_venta
ORDER BY venta_id_origen;

ROLLBACK;
