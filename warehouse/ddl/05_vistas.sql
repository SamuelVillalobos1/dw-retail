-- =====================================================================
-- Vista para Power BI: hechos + conversión a dólares.
-- Si una fecha no tiene tipo de cambio (fin de semana, feriado), usa el último
-- disponible anterior a ese día.
-- Se usa el tipo de cambio de VENTA del BCCR (decisión pendiente de confirmar).
-- =====================================================================
CREATE OR REPLACE VIEW dw.vw_fact_venta AS
SELECT f.*,
       d.fecha,
       tc.fecha AS fecha_tipo_cambio,
       tc.venta AS tipo_cambio_venta,
       ROUND(f.monto_crc  / tc.venta, 2) AS monto_usd,
       ROUND(f.margen_crc / tc.venta, 2) AS margen_usd
FROM dw.fact_venta_linea f
JOIN dw.dim_fecha d ON d.fecha_sk = f.fecha_sk
LEFT JOIN LATERAL (
    SELECT t.fecha, t.venta
    FROM dw.tipo_cambio t
    WHERE t.fecha <= d.fecha
    ORDER BY t.fecha DESC
    LIMIT 1
) tc ON TRUE
WHERE NOT f.es_anulada;
