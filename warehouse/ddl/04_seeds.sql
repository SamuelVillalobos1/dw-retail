-- =====================================================================
-- Datos iniciales (fijos y repetibles)
-- =====================================================================
INSERT INTO dim_canal (medio) VALUES ('web'), ('tienda'), ('app'), ('marketplace')
ON CONFLICT (medio) DO NOTHING;

-- Miembro "desconocido": ventas sin cliente identificado apuntan aquí.
-- (la llave primaria de fact_ventas incluye id_cliente, así que no puede ser nulo)
INSERT INTO dim_cliente (id_cliente, nombre)
VALUES (-1, 'Cliente no identificado')
ON CONFLICT (id_cliente) DO NOTHING;

-- Un watermark inicial por pipeline ("todavía no he leído nada")
INSERT INTO ctl.etl_watermark (pipeline, ultimo_valor) VALUES
    ('etl_postgres',  '1970-01-01T00:00:00+00:00'),
    ('etl_sqlserver', '0'),
    ('etl_mongodb',   '1970-01-01T00:00:00+00:00')
ON CONFLICT (pipeline) DO NOTHING;

-- Calendario 2024-2027. colones_por_dolar queda vacío: lo llena el job del BCCR.
INSERT INTO dim_fecha (id_fecha, fecha, dia, mes, anio)
SELECT to_char(d, 'YYYYMMDD')::int, d::date,
       EXTRACT(day FROM d)::int, EXTRACT(month FROM d)::int, EXTRACT(year FROM d)::int
FROM generate_series('2024-01-01'::date, '2027-12-31'::date, interval '1 day') AS d
ON CONFLICT (id_fecha) DO NOTHING;
