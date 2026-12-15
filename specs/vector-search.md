# Spec: Vector search blended with keyword search

- **Status:** Adopted 2026-12-15 by the keep rule (tuning hit@3 +4, fresh held-out unchanged, tokens +7%); rollout to the owner's vault awaits his approval
- **Date:** 2026-12-15
- **Serves:** journey 2 (ask the AI about your own notes and get a grounded answer); queue 21
- **Door:** one-way for the new dependency rule (I12), the vector store's format and the config key; two-way for the blend's weights and the chunk size, which the test set judges

## Why

Keyword search finds a note only when the query shares its words. On the search test set ([`search.md`](search.md) § Results), ranked keyword search finds 3 of 10 `wording` queries in the top 3, and no keyword change moved that. A throwaway prototype (`eval/vector_proto.py`, 2026-12-15) using a small local embedding model raised top-3 hits from 13 to 17 of 35 tuning queries, `wording` from 3 to 5–6 of 10, and held-out from 3 to 4 of 9: the first search change to pass the keep rule.

Vector-only and an equal blend tied (17 of 35), but failed differently. Vector-only lost exact lookups agents type: `"answer key"` dropped from 4th to not found, and a quoted OR query from 1st to 8th. The equal blend lost some plain questions vector-only found. Agents mostly search with exact terms and syntax, and people mostly ask in plain language, so this spec builds a blend that leans on keyword ranking for syntax queries and on vector ranking for plain ones, and judges it on the test set before it's adopted.

## What

### 1. Switch and model

**Config `search.vectors`:** `auto` (default) or `off`. Under `auto`, vectors are used when everything they need is present, and otherwise nothing changes: a user who never installs the optional libraries sees no vector messages anywhere, the health line included.

**Model:** `all-MiniLM-L6-v2` in ONNX form (384 numbers per text, Apache 2.0). Its folder comes from config `search.vector_model`, default `<data dir>/models/all-MiniLM-L6-v2`. Cairn never downloads it: `docs/vectors.md` gives a pinned download URL and the SHA-256 of `model.onnx` and `tokenizer.json`, and the embedder refuses files whose hashes differ. (The owner's hub points the setting at a copy ChromaDB already cached; that path lives in his config, not the repo.)

### 2. The embedder (`cairn/okf_embed.py`)

Turns texts into vectors with only `onnxruntime`, `tokenizers` and `numpy`: tokenize with truncation at 256 tokens and padding within a batch, run the model, mean-pool over the attention mask, normalize to length 1. No ChromaDB, no PyTorch. It sets the Hugging Face offline switches and never opens a network connection.

### 3. The vector store and its builder (`cairn/okf_vectors.py`)

A separate SQLite file in the data folder, `okf_vectors.db`:
- `chunks`: note path, chunk number, the note's `content_hash` from the `files` table, the chunk's first 25 words (for display), and the vector as a 1,536-byte float32 blob;
- `meta`: model name, model file hash, chunk size, build time.

**Chunks:** about 150 words each, the note title in front. Text comes from `files_fts` (images already stripped), never from the vault directly. Longer chunks are cut at 256 tokens by the embedder.

**Building:** `okf_vectors.py` opens the main index read-only and reads each note's path, `content_hash` and text in one read transaction (retrying briefly if the database is busy), so a hash is never paired with text from a different moment. It re-embeds notes whose hash changed or that have no vectors, and drops notes no longer indexed. It writes a copy of the store under a unique temporary name, then renames it into place, so a search never sees a half-built store. A lock file in the data folder keeps two builds from overlapping: a second build that finds the lock held skips and logs it.

Run by its own cron line after the 6-hourly daemon run, with a Python that has the three libraries. `init.py` and `docs/vectors.md` show the line; the starter cron stays without it.

### 4. Blended search in `okf_search.py`

`search()` gains a `vectors` argument: a path to a vector store, or `None` for keyword-only. The CLI passes the data folder's store unless `--no-vectors` is given or `search.vectors` is `off`.

**Vector side:** the query, with quotes, parentheses, `*` and the words AND/OR/NOT/NEAR removed, is embedded and compared with every chunk; a note scores its best chunk. Vector hits are joined to the `files` table: a note that's gone, or whose `content_hash` differs from the chunk's, is dropped from the vector ranking (keyword ranking still finds it). Archives are left out unless `--all`, as for keyword hits.

**Blend:** the top 50 notes of each ranking merge by weighted reciprocal rank fusion: `score = w_kw / (60 + keyword rank) + w_vec / (60 + vector rank)`, a note missing from one ranking getting nothing from it.

**Query kind:** a query is a **syntax** query when `okf_search` runs it as given (the `how` value `as given`); otherwise it's **plain**, including a query that had syntax but fell back to plain words.

**Weights:** pre-registered default, syntax 2:1 (keyword:vector), plain 1:2. Alternatives (syntax 1:1, 3:1, keyword only; plain 1:1, 1:3) are scored and recorded, but a different pair replaces the default only if it beats the default by 2 or more tuning queries at hit@3 and doesn't lose on the fresh held-out set. This limits overfitting the 35 tuning queries.

**How many:** 8 results by default when vectors are blended in (10 for keyword only), decided by the owner 2026-12-15 after the token results below. When more notes match the query's words than are shown, a last line says how many and suggests `--limit` (`(14 more notes match; for a broad question try --limit 22)`), and `--json` gives the count as `more`, so a broad question can ask for more.

**Output:** hits found only by vectors show their chunk's first 12 words as the snippet (as long as a keyword snippet). The first line, and `--json`'s `mode` field, say `keyword + vector` or `keyword only (<reason>)`. `how` keeps its three values (`as given`, `all words`, `any word`), and the JSON adds `mode` and `reason`.

**Falling back** to keyword-only, with the reason, when `search.vectors` is `off` or `--no-vectors` is given, a library is missing, the model folder is missing or its hashes differ, `okf_vectors.db` is missing, its `meta` names another model or chunk size, or it was built more than 7 days before the main index's last full run. Under `auto`, the missing-library and missing-store reasons print only with `--json`, so a user without vectors doesn't see them on every search.

### 5. The health line

When `okf_vectors.db` exists and `search.vectors` isn't `off`, the daemon's health line adds `vectors <age>` and the count of indexed notes with no current vectors. The daemon reads the store with the standard library only (no `numpy`), so cron's Python can write this. The old ChromaDB layer went five months stale unnoticed; this makes the same failure visible within a day.

### 6. Measuring it

**The frozen copy gets vectors too:** `search_bench.py freeze` (and `derive`) build a vector store for the frozen copy beside it, from the frozen text, and `run` passes that store to `search()`. A blend run that reports `keyword only` fails instead of being scored.

**A fresh held-out set:** the 9 held-out queries were looked at once for the prototype, so they don't count as unseen for this step. Before tuning starts, at least 10 new queries are made the same way as the first (`search.md` §1): the labeling agent labels board-card and transcript candidates not used yet, the owner spot-checks, and he may add up to 5 questions of his own. They carry `held_out: "v2"`; `split` leaves existing flags alone and marks only new queries. Scored once, at the end.

**Keep rule:** the same as `search.md` (tuning hit@3 +2 or more; held-out hit@3 falls by at most 1; result tokens rise by at most 10%), against ranked keyword search on the same frozen copy, checked on the fresh held-out set. `compare` also lists every quoted-phrase query that keyword search had in its top 3 and the blend doesn't, so a lost exact lookup is seen. That list is reported, not a hard gate, because there are only a few such queries.

## Contracts and invariants

- **Reads:** the main index (read-only), the model folder, config. Never the vault directly.
- **Writes:** `okf_vectors.db` and its lock file in the data folder only. Never the vault (I1), never the main index.
- **Search stays a reader:** `okf_search.py` opens both databases read-only and makes no network or model-API calls. Running the local model is computation on the hub, not a call.
- **No network, ever:** the embedder refuses to fetch anything and fails with a message naming what's missing.
- **I12 changes** to: "Standard library on Python 3.7+ (PyYAML only in the indexer). Optional vector search uses `numpy`, `onnxruntime` and `tokenizers`; everything else works without them, and search falls back to keyword-only."
- **Runs on the hub only** (design §1).
- **Design doc changes in the same commits:** the non-goal "No semantic or vector search yet" is replaced by what this spec adds; §3.2 (search), §4.1 (`search.vectors`, `search.vector_model`), §4.5 (the vector store), §4.6 (CLI rows for `okf_vectors.py` and `--no-vectors`), §5 (I12), §6 (the decision that rejected embeddings gets a dated follow-up citing the test set), §7 (failure-mode rows: stale vectors, missing model), §8 (vector tests skip where the libraries are missing; CI keeps 3.8 and 3.12 without them).
- **Privacy:** no owner paths, devices or test-set content in the repo; `docs/vectors.md` passes the privacy scan.

## Rollout

**For a new Cairn user:** `docs/vectors.md`: install the three libraries, download and check the model, add the cron line, then search as before. The starter `AGENTS.md` already calls `okf_search.py`, so nothing else changes.

**For the owner's vault,** which runs its own copies of the scripts and searches with a raw `sqlite3` command in `AGENTS.md`:
1. copy `okf_search.py`, `okf_embed.py` and `okf_vectors.py` into `AI/Scripts/`;
2. add the cron line for `okf_vectors.py`;
3. change the vault `AGENTS.md` search step to `python3 AI/Scripts/okf_search.py "<query>"`, keeping the raw command as the fallback.

Each step is the owner's to approve (instruction files, his crontab). The retired ChromaDB folder (`<data>/vectors/`, 8 MB) stays until he says to delete it.

## Non-goals

- No other models, no GPU, no paid embedding API.
- No re-ranking with Claude: it would spend the subscription on every search.
- No vectors for sections: section search wasn't adopted (`search.md`).
- No always-running search server. A cold search takes about 2 seconds on the hub (1.5 s importing the libraries, 0.5 s loading the model, under 0.1 s for the search itself), which is fine for agents. Revisit only if that's measured as a problem.
- No re-embedding in `okf_daemon.py --file` (queue 15): a just-written note is found by keyword search until the next vector build.

## Acceptance criteria

Embedder and store:
- [ ] WHEN `okf_embed` embeds the fixture texts (including one longer than 256 tokens) THE SYSTEM SHALL match the committed reference vectors to within 1e-4 per number
- [ ] IF a library is missing, the model folder is missing, or a model file's SHA-256 differs THEN `okf_embed` SHALL fail with a message naming what's wrong, and open no network connection
- [ ] WHEN `okf_vectors.py` builds THE SYSTEM SHALL split notes into chunks of about 150 words with the title in front, embed only notes whose `content_hash` changed or that have no vectors, drop notes no longer indexed, and leave other rows alone
- [ ] WHEN `okf_vectors.py` reads the index THE SYSTEM SHALL read each note's hash and text in one read transaction
- [ ] WHEN `okf_vectors.py` writes THE SYSTEM SHALL write a uniquely named temporary file and rename it into place, writing neither the main index nor the vault
- [ ] IF another build holds the lock THEN `okf_vectors.py` SHALL skip without writing and log it
- [ ] WHEN `okf_vectors.py` finishes THE SYSTEM SHALL record the model name, model hash, chunk size and build time in `meta`

Search:
- [ ] WHEN `okf_search.py` runs with a usable store THE SYSTEM SHALL merge the top 50 of each ranking by weighted reciprocal rank fusion (k = 60), with the weights for the query's kind, and report `keyword + vector`
- [ ] WHEN a query runs as given THE SYSTEM SHALL treat it as a syntax query; otherwise as plain
- [ ] WHEN the vector side embeds a query THE SYSTEM SHALL remove quotes, parentheses, `*` and AND/OR/NOT/NEAR first
- [ ] WHEN a vector hit's note is no longer indexed, or its `content_hash` differs from the chunk's THE SYSTEM SHALL drop it from the vector ranking
- [ ] WHEN `--all` isn't given THE SYSTEM SHALL leave archived notes out of the vector ranking too
- [ ] WHEN a hit comes only from vectors THE SYSTEM SHALL show its chunk's first words as the snippet
- [ ] IF `search.vectors` is `off`, `--no-vectors` is given, a library or the model is missing, the store is missing, its `meta` names another model or chunk size, or it's more than 7 days behind the index THEN `okf_search.py` SHALL return keyword-only results, with `mode` `keyword only` and the reason in `--json`
- [ ] WHEN `search.vectors` is `auto` and the libraries or store are missing THE SYSTEM SHALL print no fallback line in plain output

Health line:
- [ ] WHEN the store exists and `search.vectors` isn't `off` THE SYSTEM SHALL add its age and the count of notes without current vectors to the health line, using the standard library only
- [ ] WHEN the store doesn't exist or `search.vectors` is `off` THE SYSTEM SHALL say nothing about vectors in the health line

Measuring:
- [ ] WHEN `search_bench.py freeze` or `derive` runs with the libraries present THE SYSTEM SHALL build a vector store for that copy, and `run` SHALL use it
- [ ] IF a blend run reports `keyword only` THEN `search_bench.py run` SHALL fail instead of scoring it
- [ ] WHEN `split` runs on a set with existing held-out flags THE SYSTEM SHALL leave them alone and mark only new queries
- [ ] WHEN `compare` runs THE SYSTEM SHALL list quoted-phrase queries the baseline had in its top 3 and the variant doesn't
- [ ] WHEN weights are tuned THE SYSTEM SHALL score and record every pair in the grid, and replace the default only under the rule in §4

## Test mapping

| Criterion | Test file / case |
|---|---|
| Matches reference vectors | `tests/test_vectors.py::test_matches_reference` (skipped without the model) |
| Missing or wrong model, no network | `tests/test_vectors.py::test_missing_model_message`, `::test_no_network` (socket patched to raise) |
| Chunks, incremental build | `tests/test_vectors.py::test_chunks`, `::test_only_changed_notes` |
| One read transaction | `tests/test_vectors.py::test_hash_and_text_read_together` |
| Atomic write, lock | `tests/test_vectors.py::test_build_is_atomic`, `::test_skips_when_locked` |
| Meta recorded | `tests/test_vectors.py::test_meta_written` |
| Blend and query kind | `tests/test_vectors.py::test_blend_by_query_kind` (stub embedder, no model) |
| Query cleaned for vectors | `tests/test_vectors.py::test_query_stripped` |
| Stale and archived vector hits dropped | `tests/test_vectors.py::test_stale_hits_dropped`, `::test_archives_left_out` |
| Vector-only snippet | `tests/test_vectors.py::test_vector_hit_snippet` |
| Fallbacks and quiet `auto` | `tests/test_vectors.py::test_falls_back_and_says_why`, `::test_auto_is_quiet` |
| Health line on and off | `tests/test_okf.py::test_health_shows_vectors`, `::test_health_silent_without_vectors` |
| Frozen copy gets vectors | `tests/test_search.py::test_freeze_builds_vectors` (skipped without the libraries) |
| Blend run can't fall back | `tests/test_search.py::test_blend_run_refuses_keyword_only` |
| `split` keeps flags | `tests/test_search.py::test_split_keeps_existing_flags` |
| Lost phrase list | `tests/test_search.py::test_compare_lists_lost_phrases` |
| Weight grid recorded | `tests/test_search.py::test_weight_grid_recorded` |

Tests that need the libraries or the model are skipped, not failed, where they aren't installed, so the suite still runs on plain Python.

## Results

**2026-12-15, tuning queries (35), frozen index 2026-12-14 with images skipped,** against ranked keyword search (hit@3 13, 633 tokens):

Weight grid (`search_bench.py grid`), hit@3 / hit@1: every pair scored 15–17 / 6–9. The pre-registered default (syntax 2:1, plain 1:2) tied for best on hit@3, hit@1 and MRR (17, 9, 0.404), so it stays.

| Blend (default weights) | hit@1 | hit@3 | wording hit@3 | MRR | tokens | Keep rule |
|---|---|---|---|---|---|---|
| 10 results, snippets as built | 9 | 17 | 5 of 10 | 0.404 | 896 | fails on tokens (+42%) |
| 10 results, 12-word snippets | 9 | 17 | 5 of 10 | 0.404 | 844 | fails on tokens (+33%) |
| 8 results, 12-word snippets | 9 | 17 | 5 of 10 | 0.404 | 673 | passes (+6%) |
| 7 results, 12-word snippets | 9 | 17 | 5 of 10 | 0.401 | 590 | passes (−7%) |

Hits rise by 4 (the rule needs 2). The tokens rose because the blend always fills 10 results, where keyword search averaged 7.3 (an AND query often matches few notes); per result the cost is the same (about 90 tokens). The 12-word snippet is adopted, and the owner chose 8 results by default with a "more notes match" line pointing at `--limit`.

**With both (and the hint line counted for both):** keyword 13 hit@3, 641 tokens; blend 17 hit@3, 9 hit@1, 685 tokens (+7%): **keep** on tuning queries.

**Fresh held-out check (2026-12-15, scored once):** the labeling agent labeled 8 of 42 fresh candidates (most board cards were chores or had no note beyond the card). The owner waived his spot check; a second fresh agent checked the labels instead and agreed with 4 of 8, under the 80% bar. Its three corrections were verified (each note is in the frozen index and holds the query's text) and adopted; v03 was dropped (only its own card holds it). On the remaining 7 (`held_out: "v2"`; 4 words, 2 section, 1 wording), keyword and blend rank every query identically: hit@3 3 of 7, hit@1 2. The old held-out 9: hit@3 3 and 3. **Verdict: keep** (tuning +4; held-out may fall by 1 and didn't fall). The fresh set shows no gain either: it has one `wording` query, where the tuning gains came from, and 7 queries can't show a difference of the size seen in tuning. `compare` listed one exact lookup that fell out of the top 3: a08 (`FAIR OR "three lines" OR COSO OR "risk appetite"`), 1st → 4th.

**Lesson for the next test set:** board cards make poor queries (most have no wiki home), and the first labeler's labels needed checking. The owner's own questions labeled best.

## Open questions

- None.
