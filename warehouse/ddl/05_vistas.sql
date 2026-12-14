-- =====================================================================
-- Historial de productos: agrega el fin de cada versión (el inicio de la siguiente).
-- =====================================================================
CREATE OR REPLACE VIEW vw_producto_historial AS
SELECT p.*,
       LEAD(p.vigente_desde) OVER (PARTITION BY p.id_equivalencias, p.cadena_origen
                                   ORDER BY p.vigente_desde) AS vigente_hasta,
       (LEAD(p.vigente_desde) OVER (PARTITION BY p.id_equivalencias, p.cadena_origen
                                    ORDER BY p.vigente_desde) IS NULL) AS es_vigente
FROM dim_producto p;

-- =====================================================================
-- Vista para Power BI: ventas en USD + colones + costo y margen.
-- Los colones salen del tipo de cambio de ese día (dim_fecha).
-- El costo del producto está en su moneda original: si es CRC se convierte con el
-- tipo de cambio del día de la venta.
-- =====================================================================
CREATE OR REPLACE VIEW vw_ventas AS
SELECT f.id_fecha,
       d.fecha,
       f.id_cliente,
       f.id_tienda,
       t.nombre   AS tienda,
       t.cadena,
       f.id_canal,
       c.medio,
       f.id_producto,
       p.id_equivalencias,
       p.nombre   AS producto,
       f.unidades,
       f.cantidad_facturas,
       f.monto_total_ventas AS monto_usd,
       ROUND(f.monto_total_ventas * d.colones_por_dolar, 2) AS monto_crc,
       ROUND(f.unidades * CASE p.moneda WHEN 'CRC' THEN p.costo / d.colones_por_dolar ELSE p.costo END, 2)
           AS costo_total_usd,
       ROUND(f.monto_total_ventas
             - f.unidades * CASE p.moneda WHEN 'CRC' THEN p.costo / d.colones_por_dolar ELSE p.costo END, 2)
           AS margen_usd
FROM fact_ventas f
JOIN dim_fecha    d ON d.id_fecha    = f.id_fecha
JOIN dim_tienda   t ON t.id_tienda   = f.id_tienda
JOIN dim_canal    c ON c.id_canal    = f.id_canal
JOIN dim_producto p ON p.id_producto = f.id_producto;
