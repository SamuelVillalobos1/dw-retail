-- =====================================================================
-- Tabla de hechos: UNA FILA POR LÍNEA DE VENTA (producto dentro de una venta).
-- Esa granularidad es la que necesita Apriori (qué productos van en la misma venta).
-- =====================================================================
CREATE TABLE IF NOT EXISTS dw.fact_venta_linea (
    venta_linea_sk      BIGSERIAL PRIMARY KEY,

    -- llaves a las dimensiones
    fecha_sk            INT NOT NULL REFERENCES dw.dim_fecha(fecha_sk),
    cadena_sk           INT NOT NULL REFERENCES dw.dim_cadena(cadena_sk),
    tienda_sk           INT NOT NULL REFERENCES dw.dim_tienda(tienda_sk),
    canal_sk            INT NOT NULL REFERENCES dw.dim_canal(canal_sk),
    cliente_sk          INT NOT NULL DEFAULT -1 REFERENCES dw.dim_cliente(cliente_sk),
    producto_sk         INT NOT NULL REFERENCES dw.dim_producto(producto_sk),
    proveedor_sk        INT NOT NULL REFERENCES dw.dim_proveedor(proveedor_sk),

    -- dimensiones degeneradas: identifican la venta en el origen (agrupan las líneas de una venta)
    venta_id_origen     TEXT NOT NULL,
    linea_id_origen     TEXT NOT NULL,
    fecha_hora_venta    TIMESTAMPTZ NOT NULL,

    -- medidas (en colones)
    cantidad            INT NOT NULL CHECK (cantidad > 0),
    precio_unitario_crc NUMERIC(14,2) NOT NULL,
    costo_unitario_crc  NUMERIC(14,2) NOT NULL,
    monto_crc           NUMERIC(16,2) GENERATED ALWAYS AS (cantidad * precio_unitario_crc) STORED,
    costo_total_crc     NUMERIC(16,2) GENERATED ALWAYS AS (cantidad * costo_unitario_crc) STORED,
    margen_crc          NUMERIC(16,2) GENERATED ALWAYS AS (cantidad * (precio_unitario_crc - costo_unitario_crc)) STORED,

    es_anulada          BOOLEAN NOT NULL DEFAULT FALSE,   -- venta borrada (soft delete) en el origen
    cargado_en          TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- permite reenviar un lote sin duplicar (upsert por llave natural + cadena)
    UNIQUE (cadena_sk, venta_id_origen, linea_id_origen)
);
CREATE INDEX IF NOT EXISTS ix_fact_fecha    ON dw.fact_venta_linea (fecha_sk);
CREATE INDEX IF NOT EXISTS ix_fact_producto ON dw.fact_venta_linea (producto_sk);
CREATE INDEX IF NOT EXISTS ix_fact_cliente  ON dw.fact_venta_linea (cliente_sk);
CREATE INDEX IF NOT EXISTS ix_fact_tienda   ON dw.fact_venta_linea (cadena_sk, tienda_sk);
CREATE INDEX IF NOT EXISTS ix_fact_venta    ON dw.fact_venta_linea (cadena_sk, venta_id_origen);

-- ---------- Tipo de cambio diario (lo llena el job del BCCR) ----------
CREATE TABLE IF NOT EXISTS dw.tipo_cambio (
    fecha      DATE PRIMARY KEY REFERENCES dw.dim_fecha(fecha),
    compra     NUMERIC(10,4) NOT NULL,
    venta      NUMERIC(10,4) NOT NULL,
    fuente     VARCHAR(20) NOT NULL DEFAULT 'BCCR',
    cargado_en TIMESTAMPTZ NOT NULL DEFAULT now()
);
