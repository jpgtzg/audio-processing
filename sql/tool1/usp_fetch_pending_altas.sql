-- Deploy against the client's SQL Server 2008 database (same DB as ALTAS_SARA_FP).
-- Run once as a login with CREATE PROCEDURE rights, then:
--     GRANT EXECUTE ON dbo.usp_Tool1_FetchPendingAltas TO <tool1_app_login>;
--
-- Returns the ALTAS_SARA_FP rows Tool 1 has to process: those at @IdEstatus
-- (14, pendiente de validación), oldest first. DETALLE carries the wav's UNC path.

IF OBJECT_ID('dbo.usp_Tool1_FetchPendingAltas', 'P') IS NOT NULL
    DROP PROCEDURE dbo.usp_Tool1_FetchPendingAltas;
GO

CREATE PROCEDURE dbo.usp_Tool1_FetchPendingAltas
    @IdEstatus INT
AS
BEGIN
    SET NOCOUNT ON;

    SELECT ID_ALTAS_SARA_FP, ID_TESTIGO, INICIO, DURACION, VERSION, DETALLE,
           ID_SEGMENTO, ID_ESTATUS_ALTA, FECHA_ALTA
    FROM ALTAS_SARA_FP
    WHERE ID_ESTATUS_ALTA = @IdEstatus
    ORDER BY FECHA_ALTA, ID_ALTAS_SARA_FP;
END
GO
