from sqlalchemy import text

from src.db.db import db_test, engine
from src.db.settings import settings


def uses_test_db() -> bool:
    """
    Tool 1 reads AND writes the test database whenever TEST_DB_* is configured,
    so production cannot be touched by accident. A half-filled TEST_DB_* setup
    raises instead of silently falling back to production.
    """
    if db_test is not None:
        return True
    if any(
        (
            settings.TEST_DB_SERVER_URL,
            settings.TEST_DB_SERVER_PORT,
            settings.TEST_DB_SERVER_DATABASE,
            settings.TEST_DB_LOGIN,
            settings.TEST_DB_PASSWORD,
        )
    ):
        raise RuntimeError(
            "TEST_DB_* is only partly configured -- set both TEST_DB_SERVER_URL and "
            "TEST_DB_SERVER_DATABASE, or remove every TEST_DB_* line to use production"
        )
    return False


def _engine():
    return db_test if uses_test_db() else engine


def fetch_pending_altas(id_estatus: int) -> list[dict]:
    """
    Runs dbo.usp_Tool1_FetchPendingAltas to get the
    ALTAS_SARA_FP rows at id_estatus (14, pendiente de validación). Oldest first.
    """
    query = text("EXEC dbo.usp_Tool1_FetchPendingAltas @IdEstatus = :id_estatus")
    with _engine().connect() as conn:
        rows = conn.execute(query, {"id_estatus": id_estatus}).mappings().all()
    return [dict(row) for row in rows]


def update_alta(
    id_altas_sara_fp: int,
    id_estatus_nuevo: int,
    inicio_ms: int | None = None,
    duracion_s: int | None = None,
    version: str | None = None,
) -> None:
    """
    Runs dbo.usp_Tool1_UpdateAlta: sets the new status and, when given, the
    detected spot's start (ms into the wav), duration (s) and title. NULL
    arguments leave the column untouched, so a clip with no detected spot only
    changes the status. The row is addressed by ID_ALTAS_SARA_FP because INICIO
    (part of the primary key) can change here.
    """
    query = text(
        """
        EXEC dbo.usp_Tool1_UpdateAlta
            @ID_ALTAS_SARA_FP = :id_altas_sara_fp, @ID_ESTATUS_ALTA = :id_estatus_nuevo,
            @INICIO = :inicio, @DURACION = :duracion, @VERSION = :version
        """
    )
    with _engine().connect() as conn:
        conn.execute(
            query,
            {
                "id_altas_sara_fp": id_altas_sara_fp,
                "id_estatus_nuevo": id_estatus_nuevo,
                "inicio": inicio_ms,
                "duracion": duracion_s,
                "version": version,
            },
        )
        conn.commit()
