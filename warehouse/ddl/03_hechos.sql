-- =====================================================================
-- Tipo de cambio diario (lo llena el job del BCCR)
-- =====================================================================
CREATE TABLE IF NOT EXISTS dw.tipo_cambio (
    fecha      DATE PRIMARY KEY REFERENCES dw.dim_fecha(fecha),
    compra     NUMERIC(10,4) NOT NULL,
    venta      NUMERIC(10,4) NOT NULL,
    fuente     VARCHAR(20) NOT NULL DEFAULT 'BCCR',
    cargado_en TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Tipo de cambio vigente para una fecha: el de ese día o, si no hay (fin de semana,
-- feriado), el último anterior. La API lo usa al insertar cada línea de venta.
-- Falla si no existe ninguno: hay que cargar antes el histórico del BCCR.
CREATE OR REPLACE FUNCTION dw.tipo_cambio_vigente(p_fecha DATE)
RETURNS TABLE (fecha_tipo_cambio DATE, tipo_cambio_venta NUMERIC) AS $$
BEGIN
    RETURN QUERY
        SELECT t.fecha, t.venta
        FROM dw.tipo_cambio t
        WHERE t.fecha <= p_fecha
        ORDER BY t.fecha DESC
        LIMIT 1;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'No hay tipo de cambio para % ni fechas anteriores', p_fecha;
    END IF;
END;
$$ LANGUAGE plpgsql STABLE;

-- =====================================================================
-- Tabla de hechos: UNA FILA POR LÍNEA DE VENTA (producto dentro de una venta).
-- Todos los montos se guardan en DÓLARES; la API convierte al insertar
-- (las cadenas en colones se dividen entre el tipo de cambio del día).
-- Se guarda el tipo de cambio aplicado para poder volver a colones.
-- =====================================================================
CREATE TABLE IF NOT EXISTS dw.fact_venta_linea (
    venta_linea_sk       BIGSERIAL PRIMARY KEY,

    -- llaves a las dimensiones
    fecha_sk             INT NOT NULL REFERENCES dw.dim_fecha(fecha_sk),
    cadena_sk            INT NOT NULL REFERENCES dw.dim_cadena(cadena_sk),
    tienda_sk            INT NOT NULL REFERENCES dw.dim_tienda(tienda_sk),
    canal_sk             INT NOT NULL REFERENCES dw.dim_canal(canal_sk),
    cliente_sk           INT NOT NULL DEFAULT -1 REFERENCES dw.dim_cliente(cliente_sk),
    producto_sk          INT NOT NULL REFERENCES dw.dim_producto(producto_sk),
    proveedor_sk         INT NOT NULL REFERENCES dw.dim_proveedor(proveedor_sk),

    -- dimensiones degeneradas: identifican la venta en el origen
    -- (linea_id_origen en Mongo = posición dentro de items[])
    venta_id_origen      TEXT NOT NULL,
    linea_id_origen      TEXT NOT NULL,
    fecha_hora_venta     TIMESTAMPTZ NOT NULL,
    estado_venta         VARCHAR(10) NOT NULL DEFAULT 'PAGADA'
                         CHECK (estado_venta IN ('PAGADA','PENDIENTE','ANULADA','DEVUELTA')),

    -- conversión de moneda
    moneda_origen        CHAR(3) NOT NULL CHECK (moneda_origen IN ('CRC','USD')),
    tipo_cambio_aplicado NUMERIC(10,4) NOT NULL,      -- colones por dólar usado ese día
    tipo_cambio_fecha    DATE NOT NULL REFERENCES dw.tipo_cambio(fecha),  -- día de ese tipo de cambio

    -- medidas en USD (6 decimales para que la conversión desde colones no pierda precisión)
    cantidad             INT NOT NULL CHECK (cantidad > 0),
    precio_unitario_usd  NUMERIC(18,6) NOT NULL,
    costo_unitario_usd   NUMERIC(18,6) NOT NULL,
    descuento_usd        NUMERIC(18,6) NOT NULL DEFAULT 0 CHECK (descuento_usd >= 0),  -- monto de la línea
    monto_usd            NUMERIC(18,6) GENERATED ALWAYS AS
                         (cantidad * precio_unitario_usd - descuento_usd) STORED,       -- venta neta
    costo_total_usd      NUMERIC(18,6) GENERATED ALWAYS AS (cantidad * costo_unitario_usd) STORED,
    margen_usd           NUMERIC(18,6) GENERATED ALWAYS AS
                         (cantidad * precio_unitario_usd - descuento_usd - cantidad * costo_unitario_usd) STORED,

    es_anulada           BOOLEAN NOT NULL DEFAULT FALSE,   -- borrado lógico en el origen
    cargado_en           TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- permite reenviar un lote sin duplicar (upsert por llave natural + cadena)
    UNIQUE (cadena_sk, venta_id_origen, linea_id_origen)
);
CREATE INDEX IF NOT EXISTS ix_fact_fecha    ON dw.fact_venta_linea (fecha_sk);
CREATE INDEX IF NOT EXISTS ix_fact_producto ON dw.fact_venta_linea (producto_sk);
CREATE INDEX IF NOT EXISTS ix_fact_cliente  ON dw.fact_venta_linea (cliente_sk);
CREATE INDEX IF NOT EXISTS ix_fact_tienda   ON dw.fact_venta_linea (cadena_sk, tienda_sk);
CREATE INDEX IF NOT EXISTS ix_fact_venta    ON dw.fact_venta_linea (cadena_sk, venta_id_origen);
