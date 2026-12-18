-- =====================================================================
-- Cadena 1 (PostgreSQL) - Sistema OLTP normalizado
-- Corre solo la primera vez que se crea el contenedor.
-- =====================================================================

-- ---------- Trigger: marca cada cambio para el ETL incremental ----------
-- clock_timestamp() es la hora real al ejecutar (now() es la del inicio de la transacción).
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at := clock_timestamp();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- ---------- Catálogos ----------
CREATE TABLE canal_venta (
    canal_id    SERIAL PRIMARY KEY,
    nombre      VARCHAR(50) NOT NULL UNIQUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    is_deleted  BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE categoria (
    categoria_id SERIAL PRIMARY KEY,
    nombre       VARCHAR(80) NOT NULL UNIQUE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    is_deleted   BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE proveedor (
    proveedor_id SERIAL PRIMARY KEY,
    nombre       VARCHAR(120) NOT NULL,
    pais         VARCHAR(60),
    contacto     VARCHAR(120),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    is_deleted   BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE tienda (
    tienda_id  SERIAL PRIMARY KEY,
    nombre     VARCHAR(100) NOT NULL,
    provincia  VARCHAR(40)  NOT NULL,
    canton     VARCHAR(60),
    direccion  VARCHAR(200),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE cliente (
    cliente_id     SERIAL PRIMARY KEY,
    nombre         VARCHAR(120) NOT NULL,
    email          VARCHAR(120) NOT NULL,   -- obligatorio: el warehouse empareja clientes por correo
    provincia      VARCHAR(40),
    fecha_registro DATE NOT NULL DEFAULT CURRENT_DATE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    is_deleted     BOOLEAN NOT NULL DEFAULT FALSE
);

-- ---------- Productos (costo y precio actuales; el historial lo guarda el DW con SCD2) ----------
CREATE TABLE producto (
    producto_id  SERIAL PRIMARY KEY,
    sku          VARCHAR(30) UNIQUE,   -- puede ser NULO (como en la especificación); UNIQUE permite varios NULL
    nombre       VARCHAR(150) NOT NULL,
    categoria_id INT NOT NULL REFERENCES categoria(categoria_id),
    proveedor_id INT NOT NULL REFERENCES proveedor(proveedor_id),
    costo        NUMERIC(12,2) NOT NULL CHECK (costo >= 0),
    precio       NUMERIC(12,2) NOT NULL CHECK (precio >= 0),
    activo       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    is_deleted   BOOLEAN NOT NULL DEFAULT FALSE
);

-- ---------- Ventas ----------
CREATE TABLE venta (
    venta_id    BIGSERIAL PRIMARY KEY,
    fecha_venta TIMESTAMPTZ NOT NULL,
    tienda_id   INT NOT NULL REFERENCES tienda(tienda_id),
    canal_id    INT NOT NULL REFERENCES canal_venta(canal_id),
    cliente_id  INT REFERENCES cliente(cliente_id),
    total       NUMERIC(14,2) NOT NULL CHECK (total >= 0),   -- en colones
    created_at  TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    is_deleted  BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE detalle_venta (
    detalle_id      BIGSERIAL PRIMARY KEY,
    venta_id        BIGINT NOT NULL REFERENCES venta(venta_id),
    producto_id     INT NOT NULL REFERENCES producto(producto_id),
    cantidad        INT NOT NULL CHECK (cantidad > 0),
    precio_unitario NUMERIC(12,2) NOT NULL CHECK (precio_unitario >= 0),  -- precio al momento de la venta
    created_at      TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE
);

-- Un correo por cliente, sin importar mayúsculas (igual que lower(correo) en dim_cliente)
CREATE UNIQUE INDEX ux_cliente_email ON cliente (lower(email));

-- ---------- Índices: el ETL filtra y ordena por updated_at ----------
CREATE INDEX ix_canal_updated    ON canal_venta (updated_at);
CREATE INDEX ix_categoria_updated ON categoria (updated_at);
CREATE INDEX ix_proveedor_updated ON proveedor (updated_at);
CREATE INDEX ix_tienda_updated   ON tienda (updated_at);
CREATE INDEX ix_cliente_updated  ON cliente (updated_at);
CREATE INDEX ix_producto_updated ON producto (updated_at);
CREATE INDEX ix_venta_updated    ON venta (updated_at);
CREATE INDEX ix_detalle_updated  ON detalle_venta (updated_at);
-- Índices de apoyo para los joins
CREATE INDEX ix_detalle_venta    ON detalle_venta (venta_id);
CREATE INDEX ix_venta_fecha      ON venta (fecha_venta);

-- ---------- Triggers: uno por tabla ----------
DO $$
DECLARE t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['canal_venta','categoria','proveedor','tienda','cliente',
                             'producto','venta','detalle_venta']
    LOOP
        EXECUTE format(
          'CREATE TRIGGER trg_%I_updated_at BEFORE INSERT OR UPDATE ON %I
           FOR EACH ROW EXECUTE FUNCTION set_updated_at()', t, t);
    END LOOP;
END $$;
