import math
import ntpath
import os

from src.audio import transcribe_timestamped_segments
from src.extraction import extract_brand_mentions
from src.tool1.constants import STATUS_DONE, VERSION_MAX_LENGTH, WAV_DIR
from src.tool1.logging_setup import format_exception_detail, logger
from src.tool1.queries import update_alta


def resolve_wav_path(detalle: str | None) -> str:
    """
    ALTAS_SARA_FP.DETALLE embeds the wav's original UNC path, e.g.
    \\\\SARA22\\AltasFP\\wavs\\XHWK_02-08-2026_103021_31.wav. With TOOL1_WAV_DIR
    set, only its filename is kept and joined to that folder.
    """
    if not detalle or not detalle.strip():
        raise FileNotFoundError("row has no DETALLE, so no wav path")
    detalle = detalle.strip()
    if WAV_DIR:
        return os.path.join(WAV_DIR, ntpath.basename(detalle))
    return detalle


def _pick_spot(mentions: list[dict]) -> dict | None:
    """One alta is one cropped clip, so a single spot is reported: the longest
    detected one."""
    if not mentions:
        return None
    return max(mentions, key=lambda m: m["end"] - m["start"])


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

    try:
        if spot is None:
            # Nothing detected: the row still goes on to the capturistas, untouched.
            update_alta(alta["ID_ALTAS_SARA_FP"], STATUS_DONE, debug=debug)
            logger.info(
                f"[{done}/{total}] {label}: no spot detected, moved to status {STATUS_DONE} unchanged"
            )
            return

        update_alta(
            alta["ID_ALTAS_SARA_FP"],
            STATUS_DONE,
            inicio_ms=int(spot["start"] * 1000),
            duracion_s=max(1, math.ceil(spot["end"] - spot["start"])),
            version=(spot["titulo"] or "")[:VERSION_MAX_LENGTH] or None,
            debug=debug,
        )
        logger.info(
            f"[{done}/{total}] {label}: {spot['titulo']} ({spot['anunciante']} / {spot['marca']}) "
            f"({spot['start']:.2f}s-{spot['end']:.2f}s), moved to status {STATUS_DONE}"
        )
    except Exception as e:  # noqa: BLE001
        logger.error(
            f"[{done}/{total}] {label}: DB update failed ({format_exception_detail(e)}), left pending",
            exc_info=True,
        )
