-- =====================================================================
-- Vista para Power BI: hechos en USD + equivalente en colones.
-- Los colones se obtienen con el tipo de cambio que se guardó en cada línea.
-- Excluye las ventas borradas. Las que no son ingreso (PENDIENTE, ANULADA, DEVUELTA)
-- se mantienen y se marcan con cuenta_como_ingreso para que cada KPI decida.
-- =====================================================================
CREATE OR REPLACE VIEW dw.vw_fact_venta AS
SELECT f.*,
       d.fecha,
       ROUND(f.monto_usd       * f.tipo_cambio_aplicado, 2) AS monto_crc,
       ROUND(f.costo_total_usd * f.tipo_cambio_aplicado, 2) AS costo_total_crc,
       ROUND(f.margen_usd      * f.tipo_cambio_aplicado, 2) AS margen_crc,
       (f.estado_venta = 'PAGADA') AS cuenta_como_ingreso
FROM dw.fact_venta_linea f
JOIN dw.dim_fecha d ON d.fecha_sk = f.fecha_sk
WHERE NOT f.es_anulada;
