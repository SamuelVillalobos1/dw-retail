-- =====================================================================
-- Data warehouse - esquemas y tablas de control
--   dw  : modelo estrella (dimensiones, hechos, soporte)
--   ctl : control de los ETL (watermarks y bitácora)
-- =====================================================================
CREATE SCHEMA IF NOT EXISTS dw;
CREATE SCHEMA IF NOT EXISTS ctl;

-- Hasta dónde leyó cada pipeline la última vez (un valor por pipeline).
-- Es TEXT porque cada fuente usa un tipo distinto (fecha, número rowversion, fecha).
CREATE TABLE IF NOT EXISTS ctl.etl_watermark (
    pipeline       VARCHAR(50) PRIMARY KEY,
    ultimo_valor   TEXT NOT NULL,
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Bitácora: una fila por corrida de cada pipeline.
CREATE TABLE IF NOT EXISTS ctl.etl_run_log (
    run_id             BIGSERIAL PRIMARY KEY,
    pipeline           VARCHAR(50) NOT NULL,
    inicio             TIMESTAMPTZ NOT NULL DEFAULT now(),
    fin                TIMESTAMPTZ,
    estado             VARCHAR(15) NOT NULL DEFAULT 'en_curso'
                       CHECK (estado IN ('en_curso','exitoso','fallido')),
    filas_leidas       INT NOT NULL DEFAULT 0,
    filas_insertadas   INT NOT NULL DEFAULT 0,
    filas_actualizadas INT NOT NULL DEFAULT 0,
    filas_rechazadas   INT NOT NULL DEFAULT 0,
    mensaje            TEXT
);
