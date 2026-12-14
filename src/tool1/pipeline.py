import math
import ntpath
import os
import re

from src.audio import transcribe_timestamped_segments
from src.extraction import extract_brand_mentions
from src.tool1.constants import STATUS_DONE, VERSION_MAX_LENGTH, WAV_DIR
from src.tool1.logging_setup import format_exception_detail, logger
from src.tool1.queries import update_alta


def resolve_wav_path(detalle: str | None) -> str:
    """
    ALTAS_SARA_FP.DETALLE is a log sentence with the wav's UNC path in brackets:
    "Se subio el wav [\\\\SARA2\\AltasFP\\wavs\\XHFTI_01-09-2026_234005_5.wav] a la BD
    de FP's de Altas". A bare path is accepted too. With TOOL1_WAV_DIR set, only
    the filename is kept and joined to that folder.
    """
    if not detalle or not detalle.strip():
        raise FileNotFoundError("row has no DETALLE, so no wav path")
    bracketed = re.search(r"\[([^\]]+)\]", detalle)
    path = (bracketed.group(1) if bracketed else detalle).strip()
    if WAV_DIR:
        return os.path.join(WAV_DIR, ntpath.basename(path))
    return path


def _pick_spot(mentions: list[dict]) -> dict | None:
    """One alta is one cropped clip, so a single spot is reported: the longest
    detected one."""
    if not mentions:
        return None
    return max(mentions, key=lambda m: m["end"] - m["start"])


# Debug mode writes nothing, so rows stay pending: remember the ones already
# logged, to avoid transcribing them again every cycle (cleared on restart).
_debug_seen: set[int] = set()


def process_one_alta(alta: dict, total: int, counter: dict, debug: bool) -> None:
    """
    Transcribes one pending alta, finds the spot and its start/end, then updates
    the row and moves it to STATUS_DONE. Any failure is logged and the row stays
    pending, so the next cycle retries it.
    """
    with counter["lock"]:
        counter["done"] += 1
        done = counter["done"]

    label = f"ID_ALTAS_SARA_FP={alta['ID_ALTAS_SARA_FP']}"

    try:
        if debug and alta["ID_ALTAS_SARA_FP"] in _debug_seen:
            return

        wav_path = resolve_wav_path(alta.get("DETALLE"))
        if not os.path.exists(wav_path):
            raise FileNotFoundError(wav_path)

        logger.info(f"[{done}/{total}] Processing alta: {label} ({wav_path})")
        segments = transcribe_timestamped_segments(wav_path)
        spot = _pick_spot(extract_brand_mentions(segments))
    except FileNotFoundError as e:
        logger.info(f"[{done}/{total}] {label}: wav not reachable ({e}), left pending")
        return
    except Exception as e:  # noqa: BLE001
        logger.error(
            f"[{done}/{total}] {label}: processing failed ({format_exception_detail(e)}), left pending",
            exc_info=True,
        )
        return

    changes = {}
    if spot is not None:
        changes = {
            "inicio_ms": int(spot["start"] * 1000),
            "duracion_s": max(1, math.ceil(spot["end"] - spot["start"])),
            "version": (spot["titulo"] or "")[:VERSION_MAX_LENGTH] or None,
        }

    if debug:
        _debug_seen.add(alta["ID_ALTAS_SARA_FP"])
        spotted = (
            f"{spot['anunciante']} / {spot['marca']} ({spot['start']:.2f}s-{spot['end']:.2f}s)"
            if spot
            else "no spot detected"
        )
        logger.info(
            f"[{done}/{total}] {label}: DEBUG, nothing written. {spotted}. "
            f"Would set status {STATUS_DONE}; "
            f"INICIO {alta.get('INICIO')} -> {changes.get('inicio_ms', 'unchanged')}, "
            f"DURACION {alta.get('DURACION')} -> {changes.get('duracion_s', 'unchanged')}, "
            f"VERSION {alta.get('VERSION')!r} -> {changes.get('version', 'unchanged')!r}. "
            f"Transcript: {' '.join(s['text'] for s in segments)}"
        )
        return

    try:
        update_alta(alta["ID_ALTAS_SARA_FP"], STATUS_DONE, **changes)
    except Exception as e:  # noqa: BLE001
        logger.error(
            f"[{done}/{total}] {label}: DB write failed ({format_exception_detail(e)}), left pending",
            exc_info=True,
        )
        return

    outcome = f"moved to status {STATUS_DONE}"
    if spot is None:
        logger.info(f"[{done}/{total}] {label}: no spot detected, {outcome} unchanged")
        return
    logger.info(
        f"[{done}/{total}] {label}: {spot['titulo']} ({spot['anunciante']} / {spot['marca']}) "
        f"({spot['start']:.2f}s-{spot['end']:.2f}s), {outcome}"
    )
