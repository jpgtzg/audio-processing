-- Deploy against the client's SQL Server 2008 database (same DB as ALTAS_SARA_FP).
-- Run once as a login with CREATE PROCEDURE rights, then:
--     GRANT EXECUTE ON dbo.usp_Tool1_UpdateAlta TO <tool1_app_login>;
--
-- Sets the new status (4, visible to capturistas) on one alta and, when passed,
-- the detected spot's start (INICIO, ms into the wav), duration (DURACION, s)
-- and title (VERSION, max 50 chars). A NULL parameter leaves its column as is.
--
-- ASSUMPTION TO CONFIRM WITH THE CLIENT: that the mention start/end belong in
-- INICIO/DURACION and the title in VERSION. INICIO is part of the table's
-- primary key (ID_TESTIGO, INICIO), so this updates by ID_ALTAS_SARA_FP and can
-- fail on a key collision; change the SET list here if the client wants other
-- columns (e.g. OFFSET_INI/OFFSET_FIN).

IF OBJECT_ID('dbo.usp_Tool1_UpdateAlta', 'P') IS NOT NULL
    DROP PROCEDURE dbo.usp_Tool1_UpdateAlta;
GO

CREATE PROCEDURE dbo.usp_Tool2_UpdateAlta
    @ID_ALTAS_SARA_FP INT,
    @ID_ESTATUS_ALTA INT,
    @INICIO INT = NULL,
    @DURACION INT = NULL,
    @VERSION VARCHAR(50) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    UPDATE ALTAS_SARA_FP
    SET ID_ESTATUS_ALTA = @ID_ESTATUS_ALTA,
        FECHA_ESTATUS = GETDATE(),
        INICIO = COALESCE(@INICIO, INICIO),
        DURACION = COALESCE(@DURACION, DURACION),
        VERSION = COALESCE(@VERSION, VERSION)
    WHERE ID_ALTAS_SARA_FP = @ID_ALTAS_SARA_FP;
END
GO
