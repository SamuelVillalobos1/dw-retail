-- =====================================================================
-- Dimensiones (según warehouse.dbml)
-- Convención: minúsculas, sin tildes, guion bajo. Llaves: id_<nombre>.
-- =====================================================================

-- Una fila = un día del calendario, con su tipo de cambio.
CREATE TABLE IF NOT EXISTS dim_fecha (
    id_fecha          INT PRIMARY KEY,               -- yyyymmdd, ej. 20261205
    fecha             DATE NOT NULL UNIQUE,
    dia               INT NOT NULL,
    mes               INT NOT NULL,
    anio              INT NOT NULL,
    -- Tipo de cambio del día. Permite ver cualquier KPI en colones: monto * colones_por_dolar (R2).
    -- Lo llena el job del BCCR; completar_colones_por_dolar() repite el último en fines de semana y feriados.
    colones_por_dolar NUMERIC(12,4) CHECK (colones_por_dolar > 0)
);

-- Una fila por persona real, aunque compre en varias cadenas (se empareja por correo).
CREATE TABLE IF NOT EXISTS dim_cliente (
    id_cliente       SERIAL PRIMARY KEY,
    nombre           VARCHAR(120) NOT NULL,
    correo           VARCHAR(120),
    fecha_afiliacion DATE
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_dim_cliente_correo
    ON dim_cliente (lower(correo)) WHERE correo IS NOT NULL;

CREATE TABLE IF NOT EXISTS dim_tienda (
    id_tienda SERIAL PRIMARY KEY,
    nombre    VARCHAR(100) NOT NULL,
    ubicacion VARCHAR(150),
    cadena    VARCHAR(30) NOT NULL,                  -- evita unir otras tablas (R6)
    UNIQUE (cadena, nombre)
);

-- web, tienda, app o marketplace. El ETL unifica los textos de cada base (WEB, web, TIENDA...).
CREATE TABLE IF NOT EXISTS dim_canal (
    id_canal SERIAL PRIMARY KEY,
    medio    VARCHAR(20) NOT NULL UNIQUE
             CHECK (medio IN ('web','tienda','app','marketplace'))
);

-- Tabla de apoyo (NO es una dimensión): una fila = un producto real.
-- Muestra por cuál código se emparejó cada producto (auditoría de R4).
CREATE TABLE IF NOT EXISTS equivalencias (
    id_equivalencias SERIAL PRIMARY KEY,
    sku              VARCHAR(50),                    -- código común; en PostgreSQL puede venir nulo
    codigo_mongo     VARCHAR(50),                    -- codigo_variante de MongoDB
    codigo_alt       VARCHAR(50)                     -- código alterno de MongoDB (opcional)
);
-- Un mismo código no puede pertenecer a dos productos reales
CREATE UNIQUE INDEX IF NOT EXISTS ux_equiv_sku          ON equivalencias (sku)          WHERE sku IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_equiv_codigo_mongo ON equivalencias (codigo_mongo) WHERE codigo_mongo IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ux_equiv_codigo_alt   ON equivalencias (codigo_alt)   WHERE codigo_alt IS NOT NULL;

-- Una fila = una versión de un producto en una cadena. Si cambia precio, costo o moneda: fila nueva.
-- El fin de una versión es el inicio de la siguiente (ver vw_producto_historial).
CREATE TABLE IF NOT EXISTS dim_producto (
    id_producto      SERIAL PRIMARY KEY,
    id_equivalencias INT NOT NULL REFERENCES equivalencias(id_equivalencias),
    nombre           VARCHAR(150) NOT NULL,          -- mismo nombre en todas las filas del mismo id_equivalencias (R4)
    categorias       VARCHAR(80)[] NOT NULL DEFAULT '{}',
    cadena_origen    VARCHAR(20) NOT NULL CHECK (cadena_origen IN ('PostgreSQL','SQL Server','MongoDB')),
    precio           NUMERIC(12,2) NOT NULL CHECK (precio >= 0),   -- en su moneda original (R2)
    costo            NUMERIC(12,2) NOT NULL CHECK (costo >= 0),    -- en su moneda original (R2)
    moneda           VARCHAR(3) NOT NULL CHECK (moneda IN ('CRC','USD')),
    vigente_desde    DATE NOT NULL,                  -- única columna de historial (R5)
    UNIQUE (id_equivalencias, cadena_origen, vigente_desde)
);
CREATE INDEX IF NOT EXISTS ix_dim_producto_equiv ON dim_producto (id_equivalencias);
