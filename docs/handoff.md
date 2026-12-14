# Audio Processing Project — Architecture & Handoff

> Living architecture reference: what the system is, how it is built, and the decisions behind it. For current status and what is left to do, see `docs/progress.md`.

## Client context

The client operates in media monitoring: they keep databases of advertisers and brands plus traditional media (radio, open TV). Their business is recording and extracting commercials and selling that data, including competitive intelligence. Known commercials are recognized by their existing SARA fingerprint (FP) system. Anything new, or a segment that is probably a commercial but is not recognized, has to be reviewed and registered by hand. The system shown in the first meeting is only a viewer; identification runs on several other tools they already own.

Two standalone tools automate that manual work. They are deliberately decoupled from the client's server/API framing: each is a Python program that reads from and writes to the client's SQL Server and runs on a client machine (SaraAlt).

| | Purpose | State |
|---|---|---|
| **Tool 1** | Process `ALTAS_SARA_FP` rows at status 14 (pendiente de validación): transcribe, find the advertiser and the mention's start/end, update the row and set status 4 so capturistas see it | **Built, pending test-DB validation and deploy** |
| **Tool 2** | Find embedded commercial "spots" inside segments SARA discarded as non-commercial (song, locutor, newscast, ...) and record them in `MENCIONES_COMERCIALES` | **Deployed** on SaraAlt against production |

Raw client conversations live in `docs/raw-notes/` (traceability only, not current documentation). Superseded scope docs live in `docs/archive/`.

## Requirements changes (kept for context)

- **Original scope (`docs/archive/requirements.md`)**: Tool 1 would take raw, uncropped audio, find the ad's start/end boundaries by topic shift, and slice it. Tool 2 would scan the full broadcast stream, strip music, and detect sponsored sections.
- **Tool 1, mid-project (2026-08)**: the clips arrive **already cropped** by SARA's own pipeline, so no boundary detection or slicing is needed. Tool 1 only transcribes, extracts, and dedupes. The old `segmentation.py`/`slicing.py` were deleted (2026-08-30).
- **Tool 2, mid-project (2026-08)**: instead of scanning the whole stream, it only looks at segments SARA already discarded.
- **Tool 1 flow, final (2026-11-24, client WhatsApp)**: stations opted in to transcription get altas created at status **14** (pendiente de validación) instead of 4 (the client already deployed this). Tool 1 reads status 14, finds the advertiser and the start/end of the mention, updates `ALTAS_SARA_FP` and sets status **4**. This supersedes the two versions below. Dedup of repeated audio is out of scope for now.
- **Tool 1 flow, corrected (2026-10-29, superseded)**: read `ALTAS_SARA_FP` rows in the "pendientes por procesar" status, process them, and set a status **defined by the client** so the client can start inputting them into the fingerprint process. That is the entire flow. This supersedes two earlier versions: the original "write to `ALTAS_SARA_FP` as Pendiente de Validación for a capturista" (`docs/archive/new_requirements.md`) and the 2026-08-17 "read status 2, write status 4" reading. Neither status 2 nor 4 should be assumed.
- **Tool 2 scope growth (2026-09)**: 3 discard codes became 10 (plus one fingerprint-based case), then scope narrowed to stations opted in through `EMISORAS_MENCION`, and the file source moved from the live capture share to SARA's backup storage. See "Tool 2 — architecture".

## Repository layout

```
src/
  audio.py          Whisper transcription (shared by both tools)
  extraction.py     LLM extraction + catalog matching (shared)
  tool1/            Tool 1 package: constants, logging_setup, queries, pipeline, service
  db/               engine(s), settings, freetds.conf, ALTAS_SARA_FP ORM model
  tool2/            Tool 2 package (see below)
sql/tool1/, sql/tool2/   stored procedures the tools depend on (deployed by hand)
run_tool1.py        PyInstaller entry point for Tool 1
run_tool2.py        PyInstaller entry point for Tool 2 (--debug flag)
run_bench_local_whisper.py  entry point for scripts/bench_local_whisper.py
scripts/bench_local_whisper.py   faster-whisper benchmark on real Tool 2 segments
.github/workflows/build-windows.yml   builds the Windows exes
docs/               this documentation
client_data/, output/, share/, log/   local only, gitignored
```

Runtime requirements: Python 3.13, `uv` for dependencies (`pyproject.toml`), `ffmpeg` on `PATH` (pydub needs it; installed on SaraAlt with `winget install ffmpeg`), and a `.env` (see below).

## Shared components

### Database access

SQL Server 2008. `pymssql` (FreeTDS, with `tds version = 7.0` forced through `src/db/freetds.conf`) is the only driver that connects: modern ODBC drivers fail TLS negotiation against a server this old. `src/db/db.py` builds two SQLAlchemy engines from `.env` (loaded by `src/db/settings.py`):

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` | Whisper and `gpt-4.1-mini` |
| `DB_SERVER_URL`, `DB_SERVER_DATABASE`, `DB_LOGIN`, `DB_PASSWORD` | The client's **production** database (`engine`) |
| `DB_SERVER_PORT` | Optional; unset falls back to 1433 |
| `TEST_DB_SERVER_URL`, `TEST_DB_SERVER_DATABASE`, optional `TEST_DB_SERVER_PORT`/`TEST_DB_LOGIN`/`TEST_DB_PASSWORD` | A test database with the same schema (`db_test`, `None` if unset). Login/password fall back to the production ones |

Table-by-table reference diagram, published as an artifact: https://claude.ai/code/artifact/cf443bc9-0dce-4fe2-b6e5-d5cef9a31932. Tables the code relies on:

- **`TESTIGO_SARA`**: 2-hour station recordings (a "testigo"). `CANAL` says which stereo channel the row is (see "Stereo capture").
- **`SEGMENTO_SARA`**: segments cut from a testigo. `ID_ESTATUS_SEGMENTO` is the discard/recognition status (catalog `CAT_ESTATUS_SEGMENTO`); `INICIO`/`DURACION` are **seconds** into the testigo.
- **`ALTAS_SARA_FP`**: SARA's new-commercial alta queue and Tool 1's entry point (see "Tool 1").
- **`ANUNCIANTES`** (15k rows, `NUM_ANUNC`/`TIT_ANUNC`/`ABREV_ANUNC`) and **`MARCAS`** (581 rows, `NUM_MARCA`/`TIT_MARCA`): catalogs used for matching. The client says the two table names are historically swapped relative to their meaning, and `ANUNCIANTES.NUM_MARCA` is not a reliable link (88% of rows share one placeholder value), so advertiser and brand are matched independently.
- **`SUBCAT3`** (`TIT_SUB3`, 639 rows): the bottom level of the `CATEGORIAS` taxonomy; Tool 1's `categoria` is chosen from it.
- **`SPOTS2`/`SPOTS_TV`/`COMERCIALES`**: where recognized commercials end up. Not touched by either tool.
- **`MENCIONES_COMERCIALES`**: Tool 2's output table.
- Tool 2 only: `EMISORAS_MENCION`, `MULTIMEDIA_ARCHIVO`, `MULTIMEDIA`, `HOST`, `FINGERPRINT`.
- The client also pointed out two stored procedures, `SaraOpGrabaFP` and `SaraOpGrabaComercial`, used to register a new unidentified commercial or its second version (see Tool 1 open questions).

### Transcription (`src/audio.py`)

Whisper through the OpenAI API (`whisper-1`); self-hosting was dropped on 2026-07-30 (`faster-whisper` is back in `pyproject.toml` only for the benchmark script).

- `transcribe_full_text(path)` (Tool 1): plain text of a clip. Uses overlapping windows and fuzzy stitching (below).
- `transcribe_timestamped_segments(path)` (Tool 2): `verbose_json` segments with start/end times. It goes through `_iter_audio_chunks`, which cuts files under the 25 MB upload limit into consecutive **4 s windows with no overlap and no stitching** (a clip of 4 s or less is sent whole) and files over the limit into 20-minute mono chunks; segment times are offset-corrected per chunk. So Tool 2 transcripts are cut on 4 s boundaries, unlike Tool 1's overlapped, stitched text.

**The truncation problem.** `whisper-1` sometimes stops transcribing partway through a non-silent clip (an internal end-of-transcript decision, often around a topic shift, station tag or music bed). The hosted API exposes none of the decoding parameters that would fix it, and `gpt-4o-transcribe` was evaluated and rejected (different failure mode, non-deterministic). Research is in `docs/transcript_research.md`. The fix in `transcribe_full_text`:

1. `_make_windows` splits the whole untrimmed clip into overlapping windows (`WINDOW_DURATION_MS = 4000`, `WINDOW_OVERLAP_MS = 1500`; smaller windows gave noticeably better results). Each window is a fresh request, so an early stop costs one window instead of the rest of the clip. A partial trailing window is folded into the previous one, which is extended to the clip's true end (short tail windows hallucinate filler, and capping the last window used to silently drop the final seconds).
2. `_stitch_transcripts` merges consecutive windows with a fuzzy character-level match (`difflib.SequenceMatcher`) at each boundary, since Whisper does not transcribe the same audio identically in two windows.

Validated on about 30 files with mostly clean, complete results. Accepted limitations (client decision): a phrase genuinely repeated close together can make the stitcher match the wrong occurrence and drop content, and very short quiet clips can still hallucinate. Tool 2 does not use the overlap-and-stitch fix (see above); its by-ear validation showed clean transcripts without it.

**Hallucinations.** On music or low-confidence audio Whisper emits stock phrases (`www.alimmenta.com`, "Subtítulos realizados por la comunidad de Amara.org", foreign-language credits). Both extraction prompts must be able to ignore them.

### Extraction and catalog matching (`src/extraction.py`)

Both functions call `gpt-4.1-mini` with `response_format={"type": "json_object"}`.

- `extract_spot_details(transcript)` (Tool 1): returns `categoria` (chosen from the live `SUBCAT3` list, cached per process), `anunciante`, `marca`, `marca_corto`, `version` (`<MARCA_CORTO> / <highlight>`), `vigencia` (only when a date is spoken), `keywords`. The prompt separates the advertiser from product brands the spot merely lists (a store reading out weekly discounts is the advertiser, the listed products go to `keywords`), and returns all nulls for empty or garbled transcripts.
- `extract_brand_mentions(segments)` (Tool 2): see "Tool 2 — architecture".
- `match_anunciante()` / `match_marca()`: fuzzy-match detected text against the catalogs with `rapidfuzz`, returning `(id, score)` or `(None, None)`. Pitfalls already solved, so the next change does not undo them:
  - rapidfuzz scorers are case-sensitive per character, so a custom key (`_fuzzy_match_key`) uppercases and strips punctuation without inserting spaces (its default replaces punctuation with spaces, which hurts `H.E.B` vs `HEB`).
  - `fuzz.WRatio` was too permissive against 15k advertisers (a fictitious phrase scored 85 off one shared word), so `match_anunciante` uses plain `fuzz.ratio`, threshold 88 (`ANUNCIANTE_MATCH_THRESHOLD`).
  - plain `ratio` was too strict for `MARCAS` (many titles carry a "GRUPO X" prefix), so `match_marca` uses `fuzz.partial_ratio`, threshold 90 (`MARCA_MATCH_THRESHOLD`). Safe there only because the table is small with no very short candidates.
  - Below threshold is normal (many real advertisers are not catalogued); the raw detected text is always kept next to the IDs.
  - Matching quality is limited by Whisper mishearing names and by catalog titles carrying descriptor suffixes; the planned improvement is `docs/phonetic_matching_plan.md`.

## Tool 1 — architecture

**Flow** (confirmed 2026-11-24):

```
EXEC usp_Tool1_FetchPendingAltas @IdEstatus = 14        -- TOOL1_STATUS_PENDING
  -> for each: resolve the wav from DETALLE, transcribe with timestamps,
     extract_brand_mentions (same extractor as Tool 2), pick the longest spot
  -> EXEC usp_Tool1_UpdateAlta: status 4 (TOOL1_STATUS_DONE) and, if a spot was found,
     INICIO (ms) / DURACION (s) / VERSION (title)
```

Both status IDs are env-configurable (`src/tool1/constants.py`). The status change is the claim: there is no checkpoint file, a restart just re-fetches what is still at 14. Any failure (wav unreachable, OpenAI or DB error) leaves the row at 14, so the next cycle retries it. A clip with no detected spot still moves to 4, unchanged, so it reaches the capturistas.

**Package `src/tool1/`:** `queries.py` (the two procedures; the database is the test one whenever `TEST_DB_*` is set, production otherwise; `--debug` only logs what it would write (old and new values, advertiser, transcript); rows stay at 14), `pipeline.py` (`resolve_wav_path`, `process_one_alta`), `service.py` (`main()` batch in a thread pool, `run()` polling loop, default 300 s via `TOOL1_POLL_INTERVAL_SECONDS`), `logging_setup.py` (`log/tool1.log`, `TOOL1_LOG_DIR`). Entry point `run_tool1.py` (`--debug`). Env: `TOOL1_WAV_DIR` (use only the filename from `DETALLE`, joined to this folder), `TOOL1_MAX_WORKERS`.

**Unconfirmed assumption:** which columns receive the mention start/end and title. `sql/tool1/usp_update_alta.sql` writes `INICIO`/`DURACION`/`VERSION`. `INICIO` is part of the primary key `(ID_TESTIGO, INICIO)`, so the update is by `ID_ALTAS_SARA_FP`. Confirm with the client before running against production. `extract_spot_details` (categoria, keywords) is no longer called by Tool 1, since the table has nowhere to store those.

**`ALTAS_SARA_FP` facts the build can rely on:**

- Key columns: `ID_ALTAS_SARA_FP`, `ID_TESTIGO`, `INICIO`, `DURACION`, `ID_ESTATUS_ALTA`, `ID_TIPO_ALTA` (`2`, automated pipeline, in every status-4 row sampled), `DETALLE`, `VERSION`, `OFFSET_INI`/`OFFSET_FIN`, `ID_ALTAS_SARA_FP_PADRE`, `ID_SEGMENTO`, `FECHA_ALTA`, `FECHA_ESTATUS`.
- `DETALLE` embeds the wav's original UNC path (e.g. `\\SARA22\AltasFP\wavs\XHWK_02-08-2026_103021_31.wav`). The trailing filename is an exact-match key against the wav files the client shared (2,450 of 4,359 files in `client_data/wav2` matched a row in the test DB at the time).
- The wavs live on the capture hosts (`C:\Sara\AltasFp\wav`), not centrally. How Tool 1 reaches them from SaraAlt (for example a `\\sara<n>\...` share like Tool 2's) still has to be settled.
- `VERSION` is an auto-label `<station> - <DD/MM/YYYY> - <HH:MM:SS> - <duration>`, not a commercial title.
- `INICIO` is the alta's position in **seconds within the parent testigo** and part of the primary key; `DURACION` is in seconds; `OFFSET_INI`/`OFFSET_FIN` were 5/5 on the 94 test rows (checked 2026-12-14). `DETALLE` holds the wav path inside brackets. **Known bug:** `usp_Tool1_UpdateAlta` would overwrite `INICIO` with a millisecond offset within the wav, so do not run without `--debug` against production until that is fixed.
- `ID_ALTAS_SARA_FP_PADRE` looks meant for parent/duplicate linking but was `NULL` in every sample.

**Decision: transcribe the untrimmed clip.** Cropping to the DB's `INICIO`/`DURACION` was built, tested and removed. `DURACION` often undercuts the real ad (one file: the DB said 10 s, the ad ran about 18 s), so cropping cut real content. Use `INICIO`/`DURACION` only as reference.

**Open design points for the build** (also listed in `docs/progress.md`):

1. The real input and output status IDs, and whether extracted fields are written onto the row, into another table, or only the status changes.
2. Whether the output goes through `SaraOpGrabaFP`/`SaraOpGrabaComercial` or something else, since the goal is feeding the fingerprint process.
3. Dedup: "spots that repeat more than once, and nothing already registered" has no concrete matching strategy yet.
4. Failure handling and idempotency: what happens to a row whose wav is missing or whose processing fails, and how to avoid two runs claiming the same row.
5. Stereo: Tool 2 had to isolate one channel of a two-station stereo capture (below). Whether SARA's cropped wavs already isolate the right channel, or can carry two stations mixed together, is unconfirmed.
6. Whether `ALTAS_SARA_FP.DURACION` undercutting is expected upstream (no longer load-bearing, but worth telling the client).

## Tool 2 — architecture

Tool 2 finds embedded brand "spots" hiding in content SARA already discarded as non-commercial. It is not the `ALTAS_SARA_FP` queue. Deployed on SaraAlt against production.

**Package `src/tool2/`** (import from the submodules, for example `from src.tool2.queries import ...`; there is no `python -m src.tool2`, use `run_tool2.py`):

| Module | Role |
|---|---|
| `constants.py` | `LAST_ID_SEGMENTO_FILE` (`tool2_last_id_segmento.txt`), `POLL_INTERVAL_SECONDS` (3600), `MAX_WORKERS` (`TOOL2_MAX_WORKERS`, default 5) |
| `logging_setup.py` | Logger (console + `log/tool2.log`, rotated every 3 days, 10 files kept, `TOOL2_LOG_DIR`), and `format_exception_detail()` which duck-types status code, request ID and response body off any exception |
| `queries.py` | All DB access: `fetch_discarded_segments()`, `segment_already_recorded()`, `save_mentions()`/`save_mentions_test()`, `current_max_id_segmento()` |
| `crop.py` | `crop_segment()`: crop the segment out of the testigo file and isolate the right stereo channel |
| `pipeline.py` | `_process()` (per segment) and `process_one_segment()` (skip check, error handling, save, checkpoint) |
| `progress.py` | The `ID_SEGMENTO` checkpoint file and `BatchProgress` (per-segment completion tracking for one batch) |
| `service.py` | `main()` (one batch, thread pool) and `run()` (hourly loop, the CLI entry) |

**Scope and source rows.** Only stations opted in through `EMISORAS_MENCION` (`MENCIONES = 1`), from that station's `FECHA_MENCION` onward ("a partir de esa fecha tiene que tomar los testigos"); to backfill history, backdate `FECHA_MENCION`. Segments are those discarded under 10 `ID_ESTATUS_SEGMENTO` codes (10 locutor, 11 noticiero, 12 canción, 13 inconsistencia, 14 duración mínima, 15 genérico, 16 auditoría, 17 nac, 18 altas automáticas, 21 regla), plus status 5 when `FINGERPRINT.ID_ANUNCIANTE = 9959`, whose parent testigo has finished archiving (`ID_ESTATUS_TESTIGO IN (10, 20)`). The "oversized segments" case from the original notes was dropped by the client.

**Stored procedures** (source in `sql/tool2/`, deployed by hand; SQL Server 2008 has no `STRING_SPLIT`/`OPENJSON`, and pymssql/FreeTDS has no table-valued parameters). The Tool 2 login needs `GRANT EXECUTE` on both.

- `dbo.usp_Tool2_FetchDiscardedSegments @IdSegmentoMin`: all row filtering. **The status-code lists live only here**; there are no Python copies, so a code change means editing and redeploying the procedure. Uses `OPTION (RECOMPILE)` because of the `@IdSegmentoMin IS NULL OR ...` predicate on a 100M+ row table, so always pass a min ID. The live version also filters `t.FECHA_INICIO BETWEEN <day range>` (edited by the client on the server) and `s.DURACION >= 16`. The repo copy carries placeholder date literals; the live one is what counts.
- `dbo.usp_Tool2_InsertMencionComercial`: one call per mention row. Looks up `MOTIVO_DESCARTE` from `CAT_ESTATUS_SEGMENTO.DESCRIPCION` itself (so the label is the raw catalog text, for example "Descartado por Cancion").
- **Date-literal pitfall.** `'YYYY-MM-DD hh:mm:ss'` is session-dependent in SQL Server: a Spanish/`dmy` session (DBeaver, SSMS) reads it as yyyy-dd-mm and a manual `EXEC` returns 0 rows while the exe returns data. Use `'YYYYMMDD'` / `'YYYYMMDD hh:mm:ss'` / `'YYYY-MM-DDThh:mm:ss'`, or `SET DATEFORMAT ymd;` before a manual `EXEC`.

**File resolution.** The audio is on SARA's backup storage (for example `\\Dbackup04\backup\...`), not the live capture share. The fetch procedure builds `RUTA` in SQL from `MULTIMEDIA_ARCHIVO`/`MULTIMEDIA`/`HOST` (`'\\' + NOM_HOST + '\' + RUTA + '\' + ARCHIVO`); build it in SQL, since reassembling it in Python once doubled a path segment. `MULTIMEDIA` has two rows per archive (one per channel) with identical paths, so the join keeps `CANAL = 1` only to avoid doubling segments. Only opted-in stations get archived this way, so the opt-in join is part of making the file source work, not an optional narrowing. A `\\DBackup07` network-credential failure surfaced as `OSError: [Errno 22]`; it was a share credential problem, not data.

**Stereo capture.** Each backup file is a stereo recording of two unrelated station emissions, one per channel (`TESTIGO_SARA.CANAL`: 1 = left, 2 = right). Feeding the mix to Whisper produced garbled, looping transcripts. `crop_segment()` takes a required `canal`, isolates that channel with `pydub.split_to_mono()` and then crops (`INICIO`/`DURACION` in seconds).

**Per-segment pipeline** (`_process`): crop, transcribe with timestamps, run `extract_brand_mentions`, fuzzy-match advertiser/brand to the catalogs, and return one row per spot. A segment with no spot returns one placeholder row: `TITULO = 'NO MENTION'`, `INICIO_MENCION`/`FIN_MENCION` NULL, full transcript in `TRANSCRIPCION_COMPLETA`. As the code stands (commit `7b47c97`) placeholders are written in **production as well as debug**, so anything reading `MENCIONES_COMERCIALES` must filter them.

**Runtime.** `run()` loops forever: `main()` reads the checkpoint (seeded from `MAX(ID_SEGMENTO)` on first run), fetches the batch, processes segments in a `ThreadPoolExecutor` (the work is almost all I/O: OpenAI calls, network file reads, DB writes), then sleeps `POLL_INTERVAL_SECONDS`. A batch error is logged and retried next cycle. `BatchProgress` advances the checkpoint segment by segment (segments are fetched in ascending order), so a restart only re-touches segments that were in flight. `segment_already_recorded()` skips a segment that already has a row, which prevents duplicate inserts after a restart. To backfill or move the start point, edit `tool2_last_id_segmento.txt`.

**Failure behavior (as written).** `FileNotFoundError` and any other exception during processing are logged and the segment is skipped, and the checkpoint still moves past it, so nothing retries it. `save_mentions` is outside the per-segment `try/except`, so one failed insert propagates out of the batch, and the `finally` still marks that segment done.

**Debug mode** (`run_tool2.py --debug`, default is production): reads from production but writes to the test DB (`db_test`) and checks `segment_already_recorded(..., debug=True)` there. It fails fast at startup if the test DB is not configured. The test DB needs the insert procedure deployed, nullable `INICIO_MENCION`/`FIN_MENCION`, and `MOTIVO_DESCARTE VARCHAR(200)`. Use it to review why segments were or were not detected from the stored transcripts.

**`MENCIONES_COMERCIALES` columns:** `ID_SEGMENTO`, `ID_TESTIGO`, `ID_ESTATUS_SEGMENTO`, `MOTIVO_DESCARTE` (`VARCHAR(200)`), `TITULO`, `ANUNCIANTE`/`MARCA` (raw detected text), `NUM_ANUNC`/`NUM_MARCA` (catalog IDs, NULL without a confident match), `INICIO_MENCION`/`FIN_MENCION` (seconds into the segment clip), `TRANSCRIPCION` (only the sentence(s) of the spot), `TRANSCRIPCION_COMPLETA` (whole clip), `ID_ESTATUS_VALIDACION` (defaults to 1, pending validation). No script creates the table anymore (the old `create_mentions_table` tooling was removed). Be aware that a full snapshot/schema restore of a database has wiped this table before, on the test DB.

**Spot-detection prompt** (`BRAND_MENTION_SYSTEM_PROMPT`, rewritten 2026-10-04 from the client's manual review). The rules, so the next change does not undo them:

- A spot is judged by **promoting vs. informing**: promotion addresses the audience (tú/usted, "ven", "te esperamos", "para obtener tu acceso") with concrete details or a call to action; news narrates facts in the third person. A 15–20 s read is a full spot. Bias is toward recall.
- Counted as spots: locutor reads and cut-out recorded ads (including ones that start or end mid-sentence); events, concerts, festivals, contests and ticket giveaways promoted on the air, **including by the station itself**; live remote broadcasts (control remoto) where hosts talk up a store/brand/promotion, including chatty Tecate remotes (deliberately loose); interview-style sponsored segments; government/public-service announcements and an institution's closing tag (reported alone, without the editorial content before it); several different ads back to back in one segment, one entry per ad. Genuine political spots count; political discussion does not.
- Not spots: bare mentions, news/traffic/weather/sports/entertainment reports (even when they name a concert or company), song titles/artists/lyrics, program credits and editorial content, generic station ID/branding/slogans (also when garbled), and Whisper hallucination stock phrases (a real pitch elsewhere in the same clip still counts).
- First-person wording ("nuestra fiesta") is **not** a disqualifier; the old "first-person means self-promotion" rule caused many missed spots.
- Fields: `marca` is the brand/product/event/venue promoted; `anunciante` is the business or venue being promoted (for example Paseo La Fe), the station only when it organizes the event; a phone, WhatsApp, address, website, handle or promo code is never a brand, advertiser or title.
- History: the first live rows were all false positives (hallucinations, station self-promotion, song titles, garbled station IDs), which led first to exclusion rules and then to the "spot, not mention" reframing. A later review against the client's workbook found the old prompt caught about 7 of 46 real-spot segments; the rewrite caught about 44 offline and 70 of 90 segments in a real rerun. Remaining label problems come from Whisper mishearing names (IZZI heard as "Easy", "Bodega Sumerka").

## Deployment and operations

- **Where it runs:** the SaraAlt machine, which has network access to the capture hosts and the backup shares. Tool 2 runs as a standing service, not under an external scheduler.
- **Build:** GitHub Actions (`.github/workflows/build-windows.yml`) builds `tool1.exe`, `tool2.exe` and `bench_local_whisper.exe` with PyInstaller on every push to `master` and publishes them to the `latest-build` GitHub Release. `src/db/freetds.conf` is bundled with `--add-data` and `pymssql` with `--collect-all`. `tool1.exe` is built too (re-added 2026-11-24).
- **State:** `tool2_last_id_segmento.txt` (the checkpoint) in the working directory the exe is started from, and `log/tool2.log`. The `tool2_last_id_testigo.txt` and `tool2.log` files at the repo root are leftovers from older versions.
- **Credentials:** the service needs the share credentials for each backup host to be usable unattended (a Windows "Escribir credenciales de red" prompt for one host once blocked reads); confirm this holds when it runs as a service rather than from an interactive login.
- **Benchmark:** `scripts/bench_local_whisper.py` (`--limit`, `--model`, `--lookback`, `--id-min`) times self-hosted faster-whisper against real Tool 2 segments and prints the transcripts for comparison with `whisper-1`. No results are recorded in these docs.

## Reference

- `docs/progress.md`: status, next steps, open questions.
- `docs/phonetic_matching_plan.md`: planned (not started) improvement to brand/advertiser matching.
- `docs/transcript_research.md`: research on `whisper-1` truncation and alternatives.
- `docs/archive/`: superseded scope documents. `docs/raw-notes/`: unedited client conversations.
