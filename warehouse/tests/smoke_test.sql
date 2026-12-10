-- Prueba de humo del modelo. Todo ocurre dentro de una transacción
-- que termina en ROLLBACK: no deja ningún dato en el warehouse.
BEGIN;

INSERT INTO dw.producto_maestro (nombre_estandar, categoria_estandar) VALUES ('Arroz 1 kg', 'Granos');
INSERT INTO dw.dim_proveedor (cadena_codigo, proveedor_id_origen, nombre, hash_atributos, fecha_inicio)
    VALUES ('C1', '1', 'Proveedor Prueba', 'x', '2026-01-01');
INSERT INTO dw.dim_tienda (cadena_codigo, tienda_id_origen, nombre, provincia)
    VALUES ('C1', '1', 'Tienda Prueba', 'San Jose');
INSERT INTO dw.dim_producto (cadena_codigo, producto_id_origen, sku_origen, nombre_origen, categoria_origen,
                             precio_lista, costo, proveedor_id_origen, producto_maestro_id,
                             nombre_estandar, categoria_estandar, hash_atributos, fecha_inicio)
    SELECT 'C1', '1', 'A-55', 'Arroz 1kg', 'Granos', 1350, 1000, '1', producto_maestro_id,
           nombre_estandar, categoria_estandar, 'x', '2026-01-01'
    FROM dw.producto_maestro WHERE nombre_estandar = 'Arroz 1 kg';

-- Tipo de cambio del viernes 4 dic; la venta es del sábado 5 dic (debe usar el del viernes)
INSERT INTO dw.tipo_cambio (fecha, compra, venta) VALUES ('2026-12-04', 500, 510);

INSERT INTO dw.fact_venta_linea (fecha_sk, cadena_sk, tienda_sk, canal_sk, producto_sk, proveedor_sk,
                                 venta_id_origen, linea_id_origen, fecha_hora_venta,
                                 cantidad, precio_unitario_crc, costo_unitario_crc)
    SELECT 20261205, c.cadena_sk, t.tienda_sk, ca.canal_sk, p.producto_sk, pr.proveedor_sk,
           '1001', '1', '2026-12-05 10:30:00-06', 2, 1350, 1000
    FROM dw.dim_cadena c, dw.dim_tienda t, dw.dim_canal ca, dw.dim_producto p, dw.dim_proveedor pr
    WHERE c.cadena_codigo = 'C1' AND t.nombre = 'Tienda Prueba' AND ca.canal_sk = (SELECT MIN(canal_sk) FROM dw.dim_canal)
      AND p.sku_origen = 'A-55' AND pr.nombre = 'Proveedor Prueba';

-- Si la línea de venta no se insertó, la prueba falla con un error claro
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dw.fact_venta_linea) THEN
        RAISE EXCEPTION 'PRUEBA FALLIDA: no se insertó la línea de venta';
    END IF;
END $$;

-- Esperado: monto_crc 2700.00 | margen_crc 700.00 | fecha_tipo_cambio 2026-12-04 | tipo_cambio_venta 510 | monto_usd 5.29
SELECT venta_id_origen, monto_crc, margen_crc, fecha_tipo_cambio, tipo_cambio_venta, monto_usd
FROM dw.vw_fact_venta;

ROLLBACK;