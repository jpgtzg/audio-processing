# Phonetic matching of detected brands — plan (not started)

Status: planned 2026-10-04, nothing implemented yet. Context: `docs/progress.md`, "Tool 2 — Backlog"; matching code in `docs/handoff.md`, "Extraction and catalog matching".

## Why
Whisper mishears local or foreign-sounding brand names, so the detected `marca`/`anunciante` text doesn't match the catalogs and `NUM_ANUNC`/`NUM_MARCA` stay NULL or wrong:
- The IZZI ad was transcribed as "Easy" and reported as Easy Mobile.
- "Bodega Sumerka" was reported as a real ad but nothing like it exists in the catalogs (not phonetically close to Aurrerá either; the real name is unknown — phonetic matching cannot recover a brand that isn't catalogued).

## What the catalogs showed (probe of the test DB, 2026-10-04)
- `ANUNCIANTES` (15,079 rows) does contain IZZI (`IZZI TRIPLE PLAY`, `IZZI MOVIL - TELEFONIA MOVIL`). Whisper heard "Easy", the English *sound* of "Izzi", so a Spanish-only phonetic key will not link them.
- Catalog titles carry a descriptor suffix: `PASEO LA FE - CENTRO COMERCIAL`, `TECATE CERVEZA`, `BODEGA AURRERA T- AUTOSERV`, `PROFECO PROC.FEDERAL CONSUMID`. The current whole-string `fuzz.ratio` (threshold 88, `match_anunciante()` in `src/extraction.py`) penalizes a bare "Paseo La Fe" against such titles. In the 11-Sep run only 47 of 80 spot rows got a `NUM_ANUNC` and 1 of 80 got a `NUM_MARCA`, so part of the gap is a matching problem, not only a phonetics problem.
- `MARCAS` (581 rows) does not hold these brands (Tecate, Paseo La Fe, IZZI were not found there).

## Approach
1. **Normalize both sides.** Split each catalog title into a *name* part (before ` - `, ` T- `, or a trailing descriptor) and the descriptor. Uppercase, strip accents and punctuation, collapse repeated letters.
2. **Spanish phonetic key** for the detected text and each catalog name (b/v, c/s/z, ll/y, silent h, qu/k, gu/g, rr/r, x/j); score with `rapidfuzz` on the keys (token-based for multi-word names) alongside the existing string score.
3. **English-style key** (Metaphone-style, e.g. `jellyfish`) as a second pass for cases like Easy → Izzi. Must be prototyped first: it is not verified that any standard algorithm maps Easy to IZZI.
4. **Optional LLM judge** for borderline cases only: the top 3–5 catalog candidates plus the spot's transcript go to `gpt-4.1-mini`, which picks one or "none". Handles Easy → IZZI by context; costs one extra call per borderline spot. Off until the prototype shows what the deterministic stages miss.
5. **Conservative thresholds.** A wrong ID attributes a spot to the wrong company, which is worse than a NULL.

## Output (assumed defaults — to be confirmed)
- `ANUNCIANTE`/`MARCA` keep the heard text, as now; `NUM_ANUNC`/`NUM_MARCA` are filled only on a confident match.
- Reference list: `ANUNCIANTES` + `MARCAS`. Possible later improvement: bias toward advertisers already seen on the same station from past spots.

## Where it goes
- New `src/matching.py` with the keys, a catalog index built once per process (15k rows, about a second), and `match_anunciante`/`match_marca`.
- `extract_brand_mentions` (`src/extraction.py`) calls the new matcher in place of the current ones.
- Unit tests on fixed examples.

## How to test
1. Prototype offline against the test DB (it has the catalogs and the 80 spot rows from the 11-Sep run).
2. Dump each spot's heard `ANUNCIANTE`/`MARCA` with the top 3 candidates and scores; mark the correct one by hand to get a gold list (including Easy → IZZI).
3. Report precision and recall for: the current matcher, the title-name split, Spanish phonetics, and English phonetics added; keep only what helps.

## Decisions still open
1. Fill IDs only and keep the heard text (assumed), versus also writing the canonical catalog name, versus suggestions only for the capturista.
2. Catalogs only (assumed), versus also past spots (`COMERCIALES`/`SPOTS`).
3. LLM judge: off at first (assumed).
4. What "Bodega Sumerka" really is.
