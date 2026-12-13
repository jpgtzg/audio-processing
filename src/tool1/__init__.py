"""Tool 1: processes ALTAS_SARA_FP rows the client's SARA program leaves at
status 14 (pendiente de validación) for stations opted in to transcription.
For each row it transcribes the cropped wav, finds the advertised spot and its
start/end, updates the row, and sets status 4 so capturistas see it.

Import from the submodules (constants, queries, pipeline, service); the entry
point is run_tool1.py."""
