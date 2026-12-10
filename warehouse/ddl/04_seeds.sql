-- =====================================================================
-- Datos iniciales (fijos y repetibles)
-- =====================================================================
INSERT INTO dw.dim_cadena (cadena_codigo, nombre, motor_origen, moneda) VALUES
    ('C1', 'Cadena 1', 'PostgreSQL', 'CRC'),
    ('C2', 'Cadena 2', 'SQL Server', 'CRC'),
    ('C3', 'Cadena 3', 'MongoDB',    'USD')
ON CONFLICT (cadena_codigo) DO NOTHING;

-- Canales estándar: el ETL traduce el nombre de cada cadena a uno de estos
INSERT INTO dw.dim_canal (nombre_canal) VALUES
    ('Tienda física'), ('En línea'), ('App móvil')
ON CONFLICT (nombre_canal) DO NOTHING;

-- Miembro "desconocido": ventas sin cliente identificado apuntan aquí
INSERT INTO dw.dim_cliente (cliente_sk, cadena_codigo, cliente_id_origen, nombre)
VALUES (-1, 'N/A', 'N/A', 'Cliente no identificado')
ON CONFLICT (cliente_sk) DO NOTHING;

-- Un watermark inicial por pipeline ("todavía no he leído nada")
INSERT INTO ctl.etl_watermark (pipeline, ultimo_valor) VALUES
    ('etl_postgres',  '1970-01-01T00:00:00+00:00'),
    ('etl_sqlserver', '0'),
    ('etl_mongodb',   '1970-01-01T00:00:00+00:00')
ON CONFLICT (pipeline) DO NOTHING;

-- Calendario: 2025-2027
INSERT INTO dw.dim_fecha
SELECT to_char(d, 'YYYYMMDD')::int,
       d::date,
       EXTRACT(year FROM d)::int,
       EXTRACT(quarter FROM d)::int,
       EXTRACT(month FROM d)::int,
       (ARRAY['Enero','Febrero','Marzo','Abril','Mayo','Junio','Julio','Agosto',
              'Setiembre','Octubre','Noviembre','Diciembre'])[EXTRACT(month FROM d)::int],
       EXTRACT(day FROM d)::int,
       EXTRACT(isodow FROM d)::int,
       (ARRAY['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'])[EXTRACT(isodow FROM d)::int],
       EXTRACT(isodow FROM d) IN (6, 7)
FROM generate_series('2025-01-01'::date, '2027-12-31'::date, interval '1 day') AS d
ON CONFLICT (fecha_sk) DO NOTHING;
