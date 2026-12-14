-- =====================================================================
-- Tipo de cambio
-- =====================================================================

-- Tipo de cambio de una fecha. La API lo usa para convertir a dólares al insertar.
-- Falla (en vez de inventar un valor) si esa fecha no tiene tipo de cambio.
CREATE OR REPLACE FUNCTION colones_por_dolar_de(p_fecha DATE) RETURNS NUMERIC AS $$
DECLARE
    v NUMERIC;
BEGIN
    SELECT colones_por_dolar INTO v FROM dim_fecha WHERE fecha = p_fecha;
    IF v IS NULL THEN
        RAISE EXCEPTION 'Falta el tipo de cambio del %', p_fecha;
    END IF;
    RETURN v;
END;
$$ LANGUAGE plpgsql STABLE;

-- Lo llama el job del BCCR después de guardar los valores oficiales:
-- repite el último tipo de cambio conocido en los días vacíos (fines de semana, feriados)
-- hasta p_hasta. Solo toca días sin valor y devuelve cuántos rellenó.
-- Los días anteriores al primer tipo de cambio conocido quedan vacíos.
CREATE OR REPLACE FUNCTION completar_colones_por_dolar(p_hasta DATE) RETURNS INT AS $$
DECLARE
    n INT;
BEGIN
    WITH grupos AS (
        SELECT id_fecha, colones_por_dolar,
               COUNT(colones_por_dolar) OVER (ORDER BY fecha) AS g   -- sube con cada valor conocido
        FROM dim_fecha
        WHERE fecha <= p_hasta
    ), relleno AS (
        SELECT id_fecha, MAX(colones_por_dolar) OVER (PARTITION BY g) AS valor
        FROM grupos
    )
    UPDATE dim_fecha f
    SET colones_por_dolar = r.valor
    FROM relleno r
    WHERE f.id_fecha = r.id_fecha
      AND f.colones_por_dolar IS NULL
      AND r.valor IS NOT NULL;
    GET DIAGNOSTICS n = ROW_COUNT;
    RETURN n;
END;
$$ LANGUAGE plpgsql;
