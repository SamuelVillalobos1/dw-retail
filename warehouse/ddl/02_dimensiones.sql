-- =====================================================================
-- Dimensiones (esquema estrella: cada dimensión es una sola tabla plana)
-- Llave sustituta (_sk) = id propio del warehouse.
-- Llave natural (_origen) = id en el sistema de la cadena. Va como TEXT porque
-- Postgres/SQL Server usan números y MongoDB usa ObjectId.
-- =====================================================================

-- ---------- Fecha ----------
CREATE TABLE IF NOT EXISTS dw.dim_fecha (
    fecha_sk         INT PRIMARY KEY,            -- formato yyyymmdd, ej. 20261205
    fecha            DATE NOT NULL UNIQUE,
    anio             INT NOT NULL,
    trimestre        INT NOT NULL,
    mes              INT NOT NULL,
    nombre_mes       VARCHAR(12) NOT NULL,
    dia              INT NOT NULL,
    dia_semana       INT NOT NULL,               -- 1 = lunes ... 7 = domingo
    nombre_dia       VARCHAR(12) NOT NULL,
    es_fin_de_semana BOOLEAN NOT NULL
);

-- ---------- Cadena ----------
CREATE TABLE IF NOT EXISTS dw.dim_cadena (
    cadena_sk     SERIAL PRIMARY KEY,
    cadena_codigo VARCHAR(5) NOT NULL UNIQUE,    -- C1, C2, C3
    nombre        VARCHAR(60) NOT NULL,
    motor_origen  VARCHAR(30) NOT NULL,
    moneda        CHAR(3) NOT NULL CHECK (moneda IN ('CRC','USD'))   -- moneda en que vende la cadena
);

-- ---------- Tienda (sin historial: si cambia, se sobrescribe) ----------
CREATE TABLE IF NOT EXISTS dw.dim_tienda (
    tienda_sk        SERIAL PRIMARY KEY,
    cadena_codigo    VARCHAR(5) NOT NULL,
    tienda_id_origen TEXT NOT NULL,
    nombre           VARCHAR(100) NOT NULL,
    provincia        VARCHAR(40) NOT NULL,
    canton           VARCHAR(60),
    direccion        VARCHAR(200),
    actualizado_en   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (cadena_codigo, tienda_id_origen)
);

-- ---------- Canal de venta (conformado: nombres estándar para las 3 cadenas) ----------
CREATE TABLE IF NOT EXISTS dw.dim_canal (
    canal_sk     SERIAL PRIMARY KEY,
    nombre_canal VARCHAR(50) NOT NULL UNIQUE
);

-- ---------- Cliente (necesario para el filtrado item-based) ----------
CREATE TABLE IF NOT EXISTS dw.dim_cliente (
    cliente_sk        SERIAL PRIMARY KEY,
    cadena_codigo     VARCHAR(5) NOT NULL,
    cliente_id_origen TEXT NOT NULL,
    nombre            VARCHAR(120),
    email             VARCHAR(120),
    provincia         VARCHAR(40),
    fecha_registro    DATE,
    actualizado_en    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (cadena_codigo, cliente_id_origen)
);

-- ---------- Proveedor (SCD tipo 2) ----------
CREATE TABLE IF NOT EXISTS dw.dim_proveedor (
    proveedor_sk        SERIAL PRIMARY KEY,
    cadena_codigo       VARCHAR(5) NOT NULL,
    proveedor_id_origen TEXT NOT NULL,
    nombre              VARCHAR(120) NOT NULL,
    pais                VARCHAR(60),
    contacto            VARCHAR(120),
    hash_atributos      CHAR(32) NOT NULL,       -- md5 de los atributos; si cambia, hay nueva versión
    fecha_inicio        DATE NOT NULL,
    fecha_fin           DATE NOT NULL DEFAULT '9999-12-31',
    es_actual           BOOLEAN NOT NULL DEFAULT TRUE
);
-- Garantiza una sola versión vigente por proveedor
CREATE UNIQUE INDEX IF NOT EXISTS ux_dim_proveedor_actual
    ON dw.dim_proveedor (cadena_codigo, proveedor_id_origen) WHERE es_actual;

-- ---------- Productos maestros y equivalencias entre cadenas ----------
CREATE TABLE IF NOT EXISTS dw.producto_maestro (
    producto_maestro_id SERIAL PRIMARY KEY,
    nombre_estandar     VARCHAR(150) NOT NULL UNIQUE,
    categoria_estandar  VARCHAR(80) NOT NULL
);

-- Traduce (cadena, SKU de la cadena) -> producto maestro
CREATE TABLE IF NOT EXISTS dw.producto_equivalencia (
    equivalencia_id     SERIAL PRIMARY KEY,
    cadena_codigo       VARCHAR(5) NOT NULL,
    sku_origen          TEXT NOT NULL,
    producto_maestro_id INT NOT NULL REFERENCES dw.producto_maestro(producto_maestro_id),
    metodo_match        VARCHAR(20) NOT NULL DEFAULT 'manual'
                        CHECK (metodo_match IN ('manual','sku','nombre')),
    UNIQUE (cadena_codigo, sku_origen)
);

-- ---------- Producto (SCD tipo 2): una fila por producto de cadena y por versión ----------
CREATE TABLE IF NOT EXISTS dw.dim_producto (
    producto_sk         SERIAL PRIMARY KEY,
    cadena_codigo       VARCHAR(5) NOT NULL,
    producto_id_origen  TEXT NOT NULL,           -- llave natural (la que usan las líneas de venta)
    sku_origen          TEXT NOT NULL,
    nombre_origen       VARCHAR(150) NOT NULL,
    categoria_origen    VARCHAR(80),
    -- precio y costo van en la MONEDA ORIGINAL de la cadena (no en USD): si se convirtieran con
    -- el tipo de cambio de cada día, el hash cambiaría a diario y SCD2 crearía versiones falsas.
    moneda              CHAR(3) NOT NULL CHECK (moneda IN ('CRC','USD')),
    precio_lista        NUMERIC(14,2) NOT NULL,
    costo               NUMERIC(14,2) NOT NULL,
    proveedor_id_origen TEXT,
    -- atributos estándar, copiados desde producto_maestro (permiten comparar entre cadenas)
    producto_maestro_id INT REFERENCES dw.producto_maestro(producto_maestro_id),
    nombre_estandar     VARCHAR(150),
    categoria_estandar  VARCHAR(80),
    hash_atributos      CHAR(32) NOT NULL,
    fecha_inicio        DATE NOT NULL,
    fecha_fin           DATE NOT NULL DEFAULT '9999-12-31',
    es_actual           BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_dim_producto_actual
    ON dw.dim_producto (cadena_codigo, producto_id_origen) WHERE es_actual;
CREATE INDEX IF NOT EXISTS ix_dim_producto_maestro ON dw.dim_producto (producto_maestro_id);
