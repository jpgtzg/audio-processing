import os

# Client flow (confirmed 2026-11-24): altas of stations opted in to transcription
# are created at 14 (pendiente de validación); Tool 1 sets 4 (visible to
# capturistas) once it has added the spot details.
STATUS_PENDING = int(os.environ.get("TOOL1_STATUS_PENDING", "14"))
STATUS_DONE = int(os.environ.get("TOOL1_STATUS_DONE", "4"))

POLL_INTERVAL_SECONDS = int(os.environ.get("TOOL1_POLL_INTERVAL_SECONDS", "300"))
MAX_WORKERS = int(os.environ.get("TOOL1_MAX_WORKERS", "5"))

# Optional folder holding the wavs. When set, only the filename from
# ALTAS_SARA_FP.DETALLE is used (e.g. a different mapped drive or share);
# when unset, the UNC path stored in DETALLE is opened as is.
WAV_DIR = os.environ.get("TOOL1_WAV_DIR") or None

# ALTAS_SARA_FP.VERSION is VARCHAR(50)
VERSION_MAX_LENGTH = 50
