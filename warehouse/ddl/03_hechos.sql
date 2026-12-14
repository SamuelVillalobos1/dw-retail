-- =====================================================================
-- Estrella 1: ventas
-- Una fila = lo que un cliente compró de una versión de producto,
-- en un día, una tienda y un canal. Montos siempre en dólares (R2).
-- =====================================================================
CREATE TABLE IF NOT EXISTS fact_ventas (
    id_fecha           INT NOT NULL REFERENCES dim_fecha(id_fecha),
    id_cliente         INT NOT NULL REFERENCES dim_cliente(id_cliente),   -- -1 = cliente no identificado
    id_tienda          INT NOT NULL REFERENCES dim_tienda(id_tienda),
    id_canal           INT NOT NULL REFERENCES dim_canal(id_canal),
    id_producto        INT NOT NULL REFERENCES dim_producto(id_producto),
    unidades           INT NOT NULL CHECK (unidades > 0),
    monto_total_ventas NUMERIC(14,2) NOT NULL CHECK (monto_total_ventas >= 0),  -- dólares, sumable
    -- En cuántas facturas aparece este producto en el grano de la fila (ticket por producto).
    -- Sumada NO da el total de facturas del día: una factura con 2 productos cuenta 2 veces.
    cantidad_facturas  INT NOT NULL CHECK (cantidad_facturas > 0),
    PRIMARY KEY (id_fecha, id_cliente, id_tienda, id_canal, id_producto)
);
CREATE INDEX IF NOT EXISTS ix_fact_ventas_cliente  ON fact_ventas (id_cliente);
CREATE INDEX IF NOT EXISTS ix_fact_ventas_tienda   ON fact_ventas (id_tienda);
CREATE INDEX IF NOT EXISTS ix_fact_ventas_canal    ON fact_ventas (id_canal);
CREATE INDEX IF NOT EXISTS ix_fact_ventas_producto ON fact_ventas (id_producto);

-- =====================================================================
-- Estrella 2: metas
-- Una fila = la meta de ventas en dólares de un producto, en una tienda,
-- por un canal, en un mes. Los niveles más altos se obtienen sumando.
-- =====================================================================
CREATE TABLE IF NOT EXISTS fact_metas (
    id_fecha    INT NOT NULL REFERENCES dim_fecha(id_fecha)
                CHECK (id_fecha % 100 = 1),          -- primer día del mes (yyyymm01)
    id_tienda   INT NOT NULL REFERENCES dim_tienda(id_tienda),
    id_canal    INT NOT NULL REFERENCES dim_canal(id_canal),
    id_producto INT NOT NULL REFERENCES dim_producto(id_producto),  -- versión vigente el primer día del mes
    meta_venta  NUMERIC(14,2) NOT NULL CHECK (meta_venta >= 0),     -- dólares, comparable con monto_total_ventas
    PRIMARY KEY (id_fecha, id_tienda, id_canal, id_producto)
);
CREATE INDEX IF NOT EXISTS ix_fact_metas_tienda   ON fact_metas (id_tienda);
CREATE INDEX IF NOT EXISTS ix_fact_metas_canal    ON fact_metas (id_canal);
CREATE INDEX IF NOT EXISTS ix_fact_metas_producto ON fact_metas (id_producto);
