# Spec: Search that finds the right section, measured

- **Status:** Agreed 2026-12-14 (labeling by a separate agent with owner spot-checks, at the owner's request)
- **Date:** 2026-12-14
- **Serves:** journey 2 (ask the AI about your own notes and get a current, grounded answer); queue 15, 16, the rest of 17, and 20
- **Door:** one-way for the database schema and the search command agents rely on (design §3.2, §4.5, §4.6); two-way for ranking weights, which the test set judges

## Why

The 2026-12-14 evaluation ([`docs/evaluation.md`](../docs/evaluation.md)) found agents reading a lot (about 230k tokens per run), losing points on stale facts, and missing notes written since the last 6-hourly index run. Until that day the search command wasn't even ranked. Search changes so far have been judged by eye; this spec makes search measurable first, then improves it one step at a time, keeping only what the measurements support. Omnisearch stays the owner's own search inside Obsidian: it runs only while Obsidian is open, so the hub's scheduled jobs and agents can't rely on it.

## What

### 1. A search test set, built first

Before any search change, a private test set of real queries, each with the note (and, where it matters, the section) that should come back, and a scorer that runs in seconds with no model calls.

**The file** (`searchset.json` in the data folder, never in the repo, like the evaluation's task file): for each query an id, the query text, one or more expected answers (`path` or `path#Heading`), a **kind**, where the query came from, and a `held_out` flag.

**Kinds**, so a change that helps one kind and hurts another shows:
- `words`: the query shares words with the answer;
- `wording`: the answer says it differently (the case vectors would help);
- `section`: the answer is one part of a long note;
- `current`: an older and a newer note disagree, and the newer one is right.

Freshness (a note written since the last index run) isn't a test-set kind: it's a property of when the index was built, so a frozen query set can't keep testing it. It's covered by tests and one end-to-end check instead (step 4).

**Where the queries come from**, about 80 in all, no fewer than 12 per kind:
- **Board cards** (about 30): the text of task-board cards, the owner's own words written before this test existed, paired with the wiki note and section each belongs to, where one exists. A natural source of `wording` cases. (The planned source was Thought cards already filed, but on 2026-12-14 the filing flow had filed none.)
- **Evaluation tasks** (about 10): the first 13 tasks' search needs, labeled from the owner's answer keys; never the held-out tasks.
- **Real agent searches** (about 30): full-text queries agents actually ran, taken from Claude Code session transcripts on the hub. Only the query text is kept; transcripts are read locally and never leave the machine.
- **The owner** (5): questions written the way he'd ask them, without looking at the notes, each with the note that answers it.

**Labeling:** the agent searches, board cards and any query without a label go to a **labeling agent**: a fresh session on a different model from the one tuning search, which names the right note and section by reading folders and notes directly. It never uses `okf_search.py` or the FTS index, so its labels can't just echo what search already finds. The owner then checks a random 10 of its labels (fixed seed): if he agrees with at least 8, its labels stand; if not, the misses are reviewed and the labeling prompt fixed before any are used.

**Held out:** a fifth of the queries, chosen at random within each kind (fixed seed) when the file is made, so each kind has at least 2 or 3. They are scored only once per step below, at its end, never while trying weights.

**A frozen index:** the scorer runs against a copy of the database taken when the baseline is recorded (`search_bench/<date>/okf_brain.db`), never the live index, so a change is never confused with notes changing. Every variant in a step is scored on the same copy; a new copy starts a new baseline.

**The scorer** (`eval/search_bench.py`): runs every query through `okf_search.search` against the real index, read-only, and reports hit@1, hit@3 and mean reciprocal rank, overall, per kind, and tuning vs held-out. It also reports the size of the result text in tokens (characters ÷ 4), since a hit buried in a long answer still costs the agent. It prints counts, not just rates ("31 of 64"), because the samples are small. Results are saved, dated, beside the test set, so each change is compared with the last.

**Baselines, recorded before anything changes:** the old unranked command, and `okf_search.py` as recorded on 2026-12-14 (after it learned to cut plain-language queries to their distinctive words: searching every word of a long card took up to 65 seconds). First reading, 44 queries (35 tuning, 9 held out): old command hit@3 4 of 35; ranked 14 of 35, held out 3 of 9. Labels: 39 by the labeling agent (owner agreed with 10 of 10 checked), 5 by the owner.

**Rule for every later step,** fixed before any step is tried: a change is kept only if, on the frozen index,
- hit@3 on the tuning queries rises by at least 2 queries;
- held-out hit@3, checked once at the end of the step, falls by at most 1 query;
- mean result tokens rise by at most 10%.

Per-kind changes are reported but don't decide, since a kind has only about 10 tuning queries. Otherwise the change is reverted, and the result is still recorded.

### 2. Results by section (queue 16)

A second FTS table with one row per heading section: the note's path, the heading path (`Shooting › Free throws`), the note title, and the section text. A note without headings is one section. `okf_search.py` searches sections, groups hits by note (best section first, other matching headings listed), and gains `--read N`, which prints just hit N's section. The whole-note table stays, so existing commands keep working.

### 3. Better ranking signals, each judged on the test set

Tried one at a time, kept only by the rule above:
- field weights: title, then headings, then description, tags and `aliases`, then body;
- the owner's own writing above `author: ai` notes, the wiki above board cards;
- a preference for the newer note when two scores are within 10% of each other (for `current`);
- the `wording` kind's result decides whether vector search gets its own spec. This spec adds no embeddings.

### 4. Fresh within minutes (queue 15)

`okf_daemon.py --file <path>...` re-indexes the given notes only: mechanical, no AI calls, so it's quick. The edit checker's hook calls it for the notes an agent just wrote. The health line shows the age of the last full run as before. The 6-hourly full run stays as the backstop.

**One writer at a time:** the database switches to WAL mode (readers never block), and every writer takes a lock file in the data folder. The full run waits for the lock; a `--file` run that can't get it within 5 seconds skips and logs it, since the full run will pick the note up.

### 5. Embedded images skipped (queue 20)

`data:` URIs (images pasted as base64 text) are stripped from note text before it reaches either FTS table or an AI description. The wiki lint lists notes that contain them, so the owner can move the images out when he chooses.

## Contracts and invariants

- **Reads:** notes (I-series: notes are the source of truth), Claude Code transcripts on the hub (test-set building only, read-only, local; only query strings are kept, and those go to the labeling agent's session on the subscription like any other session).
- **Writes:** the database in the data folder (new `sections_fts` table and WAL mode, design §4.5; the lock overlaps queue 8, one writer at a time, and is the same mechanism); `searchset.json` and bench results in the data folder. Never the vault (I1).
- **Search stays a reader:** `okf_search.py` opens the database read-only and makes no model or network calls.
- **Runs on the hub only** (design §1); Python 3.7 standard library and SQLite's FTS5, like everything else.
- Design doc changes in the same commits: §3.2 (search), §4.5 (schema), §4.6 (CLI rows for `search_bench.py`, `--read`, `--file`).

## Non-goals

- No vector search or embeddings (a separate spec, only if the `wording` kind shows the need).
- No search interface inside Obsidian; Omnisearch covers that.
- No typo tolerance: agents don't misspell, and fuzzy matches add noise to what they read.
- No search on devices other than the hub.

## Acceptance criteria

- [ ] WHEN `search_bench.py` runs THE SYSTEM SHALL report hit@1, hit@3, MRR (as counts and rates) and result tokens, overall, per kind, and for tuning and held-out queries apart, against a frozen copy of the database, and save them with the date
- [ ] WHEN a variant is compared with a baseline THE SYSTEM SHALL refuse if they were scored on different database copies
- [ ] WHEN the keep rule is applied THE SYSTEM SHALL keep a change only if tuning hit@3 rises by 2 or more, held-out hit@3 falls by at most 1, and result tokens rise by at most 10%
- [ ] WHEN an expected answer names a section (`path#Heading`) THE SYSTEM SHALL count a hit only if that section is returned, not just the note
- [ ] WHEN the proposer reads transcripts THE SYSTEM SHALL keep only full-text query strings, write them as unlabeled candidates (never into the test set directly), and make no network or model calls
- [ ] WHEN labels come from the labeling agent THE SYSTEM SHALL pick 10 at random (fixed seed) for the owner, and mark them usable only if he agrees with at least 8
- [ ] WHEN the test set is made THE SYSTEM SHALL mark a random fifth of each kind held out, with a fixed seed
- [ ] WHEN the index is built THE SYSTEM SHALL write one `sections_fts` row per heading section, with its heading path, and one row for a note with no headings
- [ ] WHEN `okf_search.py` returns hits THE SYSTEM SHALL group them by note, best section first, with the matching heading path shown
- [ ] WHEN `okf_search.py --read N` runs THE SYSTEM SHALL print only hit N's section text
- [ ] WHEN `okf_daemon.py --file <paths>` runs THE SYSTEM SHALL re-index only those notes, make no AI calls, and leave other rows alone
- [ ] WHEN an agent writes a note and the edit checker's hook runs THE SYSTEM SHALL re-index that note, so a search a minute later finds it
- [ ] IF another writer holds the index lock for more than 5 seconds THEN `--file` SHALL skip without writing and log it
- [ ] WHEN note text contains a `data:` URI THE SYSTEM SHALL index the note without it, and the wiki lint SHALL list the note
- [ ] IF the sections table doesn't exist yet (an old index) THEN `okf_search.py` SHALL fall back to whole-note search and say so

## Test mapping

| Criterion | Test file / case |
|---|---|
| Bench report | `tests/test_search.py::test_bench_report` |
| Same database copy | `tests/test_search.py::test_compare_needs_same_copy` |
| Keep rule | `tests/test_search.py::test_keep_rule` |
| Section-level hits | `tests/test_search.py::test_section_expected` |
| Queries only, local | `tests/test_search.py::test_transcript_queries` |
| Spot-check gate | `tests/test_search.py::test_spot_check_gate` |
| Held-out split | `tests/test_search.py::test_held_out_seed` |
| Section rows | `tests/test_okf.py::test_sections_indexed` |
| Grouped results | `tests/test_okf.py::Search::test_grouped_by_note` |
| `--read` | `tests/test_okf.py::Search::test_read_section` |
| `--file` re-index | `tests/test_okf.py::test_reindex_files_only` |
| Hook re-index | `tests/test_okf.py::test_guard_hook_reindexes` |
| Lock skip | `tests/test_okf.py::test_reindex_skips_when_locked` |
| `data:` stripped | `tests/test_okf.py::test_data_uri_stripped` |
| Old index fallback | `tests/test_okf.py::Search::test_no_sections_table` |

## Results

**2026-12-15, frozen index 2026-12-14, 35 tuning queries** (hit@3 = right note in the top 3):

| Variant | hit@1 | hit@3 | wording hit@3 | section hit@3 | tokens | Keep rule |
|---|---|---|---|---|---|---|
| Old command (unranked) | 0 | 4 | 1 of 10 | 0 of 6 | 180 | (baseline) |
| Ranked, whole notes | 5 | 14 | 3 of 10 | 0 of 6 | 639 | (baseline) |
| Step 5, images skipped | 5 | 13 | 3 of 10 | 0 of 6 | 633 | revert (−1) |
| Step 2, ranked by section | 7 | 14 | 0 of 10 | 1 of 6 | 670 | revert (+0) |
| Step 2, notes ranked, best section shown | 6 | 15 | 3 of 10 | 1 of 6 | 761 | revert (+1, tokens +19%) |
| Steps 5 + 2, ranked by section | 7 | 15 | 0 of 10 | 2 of 6 | 649 | revert (+1) |

**Vector prototype (queue 21, 2026-12-15),** `eval/vector_proto.py`: the local `all-MiniLM-L6-v2` model (already cached by ChromaDB; no download, no paid API), 1,733 notes as 7,324 chunks of about 150 words, a note scored by its best chunk. Compared with keyword search on the kept index (images skipped):

| Variant | hit@1 | hit@3 | wording hit@3 | held-out hit@3 | Keep rule |
|---|---|---|---|---|---|
| Keyword (ranked, images skipped) | 5 | 13 | 3 of 10 | 3 of 9 | (baseline) |
| Vector only | 8 | 17 | 6 of 10 | 4 of 9 | keep (+4, held out +1) |
| Blend (reciprocal rank fusion, k = 60) | 6 | 17 | 5 of 10 | 4 of 9 | keep (+4, held out +1) |

The first changes to clear the rule. The prototype prints paths without snippets, so its result-token numbers aren't comparable; a real version shows snippets like keyword search. Section queries stay at 0 of 6 for every variant.

**Owner's decisions (2026-12-15):** keep image skipping despite the rule: the index shrinks from 154 MB to 9.3 MB, and the one-query loss comes from BM25 length statistics shifting when 36 MB of image text leaves the corpus. Section search stays on branch `search-sections`, not adopted. The `wording` kind (3 of 10 at best, and no keyword change moved it) is the evidence for testing vector search next (queue 21).

## Decisions (settled 2026-12-14)

- **Transcripts:** the proposer reads only full-text query strings from Claude Code transcripts on the hub; nothing else is kept and nothing leaves the machine.
- **Size:** about 80 queries; add one whenever an agent misses something in daily use.
- **Order:** step 5 (images) → 2 (sections) → 4 (freshness) → 3 (signals), each benchmarked.
- **Owner's work:** 10 spot checks of the labeling agent and 5 questions of his own, about 15 minutes.

## Open questions

None.
