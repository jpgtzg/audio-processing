-- Deploy against the client's SQL Server 2008 database (same DB as SEGMENTO_SARA).
-- Run once as a login with CREATE PROCEDURE rights on the target schema (dbo below),
-- then grant EXECUTE to the login Tool 2 connects with:
--     GRANT EXECUTE ON dbo.usp_Tool2_FetchDiscardedSegments TO <tool2_app_login>;
--
-- Replaces the filtering previously done client-side in
-- src/tool2/queries.py::fetch_discarded_segments(). The status-code lists are
-- hardcoded here (SQL Server 2008 has no STRING_SPLIT/OPENJSON to accept them
-- as a parameter), and this procedure is their only source -- the Python
-- constants that used to hold them were removed. If the client ever changes
-- these codes, edit and redeploy this procedure.
--
-- Always pass @IdSegmentoMin: SEGMENTO_SARA is 100M+ rows. Results are ordered by
-- ID_SEGMENTO ascending, which service.py's BatchProgress relies on to checkpoint
-- safely segment-by-segment.
--
-- Mirrors the version the client deployed and edits on the server (extra FINGERPRINT join,
-- status 5 for ID_ANUNCIANTE 9959, a date range and a minimum DURACION). The date range
-- literals below are placeholders tthe client changes; see the note on their format.
--
-- mm.CANAL = 1 below only picks one of the two identical MULTIMEDIA rows per
-- archive file (one per stereo channel) so segments aren't doubled; the returned
-- TESTIGO_SARA.CANAL is what tells the app which channel to isolate.

IF OBJECT_ID('dbo.usp_Tool2_FetchDiscardedSegments', 'P') IS NOT NULL
    DROP PROCEDURE dbo.usp_Tool2_FetchDiscardedSegments;
GO

CREATE PROCEDURE dbo.usp_Tool2_FetchDiscardedSegments
    @IdSegmentoMin INT = NULL
AS
BEGIN
    SET NOCOUNT ON;

    -- ID_ESTATUS_SEGMENTO: 10 locutor, 11 noticiero, 12 cancion, 13 inconsistencia,
    -- 14 duracion minima, 15 generico, 16 auditoria, 17 nac, 18 altas automaticas, 21 regla.
    -- ID_ESTATUS_TESTIGO: 10 terminado, 20 borrado (SARA has finished archiving to backup).
    SELECT s.ID_SEGMENTO, s.ID_TESTIGO, s.ID_ESTATUS_SEGMENTO, s.INICIO, s.DURACION,
           t.CANAL,
           '\\' + ho.NOM_HOST + '\' + mm.RUTA + '\' + mm.ARCHIVO AS RUTA
    FROM SEGMENTO_SARA s
    JOIN TESTIGO_SARA t ON s.ID_TESTIGO = t.ID_TESTIGO
    JOIN EMISORAS_MENCION ee ON ee.ID_EMISORA = t.ID_EMISORA
    JOIN MULTIMEDIA_ARCHIVO mua ON t.ID_MULTIMEDIA_ARCHIVO = mua.ID_MULTIMEDIA_ARCHIVO
    JOIN MULTIMEDIA mm ON mm.ID_MULTIMEDIA_ARCHIVO = mua.ID_MULTIMEDIA_ARCHIVO AND mm.CANAL = 1
    JOIN HOST ho ON mm.ID_HOST = ho.ID_HOST
    LEFT OUTER JOIN FINGERPRINT fp ON fp.ID_FP = s.ID_FP
    WHERE (s.ID_ESTATUS_SEGMENTO IN (10, 11, 12, 13, 14, 15, 16, 17, 18, 21)
           OR (s.ID_ESTATUS_SEGMENTO = 5 AND fp.ID_ANUNCIANTE = 9959))
      AND t.ID_ESTATUS_TESTIGO IN (10, 20)
      AND ee.MENCIONES = 1
      AND ee.FECHA_MENCION IS NOT NULL
      AND ee.FECHA_MENCION <= t.FECHA_INICIO
      AND (@IdSegmentoMin IS NULL OR s.ID_SEGMENTO >= @IdSegmentoMin)
      -- rango de fechas: edited by the client directly on the server. Always write these as
      -- 'YYYYMMDD' (or 'YYYY-MM-DDThh:mm:ss'): 'YYYY-MM-DD hh:mm:ss' is read as yyyy-dd-mm
      -- under dmy sessions and yyyy-mm-dd under others, which silently returned 0 rows via the exe.
      AND t.FECHA_INICIO BETWEEN '2026-11-09 00:00:00.000' AND '2026-11-09 23:59:59.000'
      AND s.DURACION >= 16 -- rango de duracion
    ORDER BY s.ID_SEGMENTO ASC
    OPTION (RECOMPILE);  -- the (@IdSegmentoMin IS NULL OR ...) predicate needs a per-call plan on 100M+ rows
END
GO
