# Delivery Progress

Status tracker: what is done, what is in flight, and what is next. For architecture, schema and design decisions, see `docs/handoff.md`; this file is deliberately just the status.

Last updated: 2026-11-24.

## Summary

| | State |
|---|---|
| **Tool 2** (brand-spot detection in discarded segments) | **Deployed and running** on SaraAlt against the client's production DB. Only client-driven tuning and a short backlog remain. |
| **Tool 1** (process `ALTAS_SARA_FP` rows at status 14) | **Built (2026-11-24), not yet validated or deployed.** DB loop, stored procedures and CI build exist; needs a test-DB run and client confirmation of the columns it updates. |
| **Access** | Production DB, a test DB with the same schema, and the capture/backup shares are all available. **Nothing is blocking development.** |

## Tool 1 — `ALTAS_SARA_FP` processing

**Flow (confirmed 2026-11-24):** read `ALTAS_SARA_FP` rows at status 14 (pendiente de validación, created for stations opted in to transcription), find the advertiser and the mention's start/end, update the row and set status 4 for the capturistas. Architecture in `docs/handoff.md`, "Tool 1 — architecture".

### Done
- `src/tool1/` package (DB loop, thread pool, polling service, `--debug` against the test DB, file logging), stored procedures in `sql/tool1/`, `tool1.exe` back in the CI build.
- Earlier work: Whisper truncation fix, LLM extraction, untrimmed-clip decision.

### Next (in order)
1. **Deploy the two procedures** in `sql/tool1/` on the test DB (then production) and `GRANT EXECUTE` to the Tool 1 login.
2. **Run `run_tool1.py --debug`** against test-DB rows at status 14; check by ear that the start/end and advertiser are right.
3. **Confirm with the client** which `ALTAS_SARA_FP` columns should receive the start/end and the title (current assumption: `INICIO`/`DURACION`/`VERSION`; `INICIO` is part of the primary key).
4. **Confirm wav access** from SaraAlt (the `\\SARA<n>\AltasFP\wavs\...` path in `DETALLE`, or `TOOL1_WAV_DIR`) and whether the cropped wavs isolate one station's channel (Tool 2 needed a stereo fix).
5. **Failure policy:** failed rows stay at 14 and are retried every cycle; decide if a permanently failing row needs a cap or an error status.
6. Deploy on SaraAlt; validate against rows with human-assigned advertisers. Dedup of repeated audio is out of scope for now.

## Tool 2 — brand-spot detection (deployed)

Running as an hourly self-resuming service on SaraAlt against production, for stations opted in through `EMISORAS_MENCION`. The detections were checked by ear against real audio and by a rerun against the client's own manual review of XHLUPE for 2026-09-11 (70 of 90 segments now carry a spot, up from 26; offline, about 44 of the 46 segments judged to hold a real spot). Architecture, scope, stored procedures, prompt rules and failure behavior are in `docs/handoff.md`.

### Milestones
- 2026-08-17: work started; discard codes confirmed.
- 2026-09-03/05: file access over SaraAlt, stereo-channel fix, service loop, first false positives reviewed and the prompt hardened.
- 2026-09-08: advertiser/brand resolved to catalog IDs, snippet transcript plus full transcript.
- 2026-09-09: deployed to production; prompt reframed around "spot, not mention"; by-ear validation on 2026-09-10.
- 2026-09-17: client rework: 10 discard codes, `EMISORAS_MENCION` opt-in, backup-storage file source; confirmed live on the XHLUPE pilot.
- 2026-09-18/19: concurrent processing, per-segment skip check, per-segment checkpointing.
- 2026-09-29/10-04: move to stored procedures (deployed), date-literal pitfall found, debug mode added, prompt rewritten from the client's manual review.
- 2026-10-16: placeholder rows for segments with no spot, file logging with rotation.

### Backlog (none blocking)
- **Phonetic matching of brand names** (`docs/phonetic_matching_plan.md`, planned, not started). Whisper mishears names (IZZI as "Easy", "Bodega Sumerka"), and catalog titles carry descriptor suffixes; in the 2026-09-11 run only 47 of 80 spot rows got a `NUM_ANUNC` and 1 of 80 a `NUM_MARCA`.
- **Make a failed save non-fatal.** `save_mentions` sits outside the per-segment `try/except`, so one failed insert aborts the batch, and the segment is still marked done so the checkpoint can move past it. Failed and unreachable segments are not retried either.
- **Placeholder rows in production.** Code writes `TITULO = 'NO MENTION'` rows in production too. Confirm the production `INICIO_MENCION`/`FIN_MENCION` columns are nullable and that whoever reads `MENCIONES_COMERCIALES` filters them.
- **Label cleanup**: a few odd `marca`/`anunciante` values remain (`Walmart Park`, `Legislación Penal 33, y Ley 97`, `expertos en pensamiento`).
- **Mention spans** (start/end times) were not reviewed by ear in the latest rerun; transcripts are cut on 4 s boundaries, which may affect them.
- **Client follow-ups**: switch the live fetch procedure's date literals to `YYYYMMDD`; the deferred `TITULO` discussion (raised 2026-09-08); whether the large share of `CANCION` discards is expected or a SARA classifier problem (it is set upstream, not by Tool 2); whether to keep the raw catalog text as the `MOTIVO_DESCARTE` label for the newer codes.
- **Operations**: confirm the share credentials hold when the exe runs as a service rather than from an interactive login. `scripts/bench_local_whisper.py` exists to compare self-hosted Whisper, with no recorded outcome. `src/tool2/__init__.py` still has a stale docstring that mentions re-exports and `python -m src.tool2`.
