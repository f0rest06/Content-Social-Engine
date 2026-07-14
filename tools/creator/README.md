---
type: Readme
title: "creator — the CONTENT-ENGINE's deterministic code layer (SM-Creator's tool)"
owner: the-operator
timestamp: 2026-07-14
tags: [marketing, content, sm-creator, harvest]
---

# creator

**What it does:** the deterministic stages of the CONTENT-ENGINE (SM-Creator). Four
modules, one CLI:

| Module | Stage | Job |
|---|---|---|
| `harvest.py` | 1 HARVEST | mine the operator's chats + local git + **their commits/PRs across the whole GitHub org** into ranked, postability-scored candidates (`content/ideas/<date>-candidates.md`) with a committed seen-ledger |
| `source.py` | 2 REPURPOSE | the Drive content-tracker contract: eligible rows (`Writer == Tushar` AND `Status ∈ {Ready for Publishing, Published}`) + the `content/source/processed.json` de-dupe ledger |
| `ideas.py` | 3 IDEAS | pool candidates + finished pieces, drop anything already on the calendar / in `content/drafts/` / in the ledger, cap the slate (finished pieces lead; never pad) |
| `queue.py` | — | `content/CALENDAR.md`: append approved drafts, move published rows, expose the de-dupe set |

**Why it exists:** brains point to code (ARCHITECTURE §"The code layers"). The judgment
(picking angles, drafting in voice) stays in `agents/sm-creator.md`; everything
mechanical — mining, filtering, de-duping, ledger state — lives here where it is
testable offline.

**Design laws:**
- Stdlib only; no LLM calls. The single subprocess seam (`harvest.run_cmd`) is
  injectable, so the whole suite runs hermetically (no network, no real `git`/`gh`).
- **Privacy:** transcript mining EXCLUDES any folder matching `personal, private,
  finance` (default) and skips silently when the transcripts dir is absent (the cloud
  env). It reads the environment it runs in — production is the operator's env.
- De-dupe state that must survive cloud runs is **committed**, not local:
  `content/ideas/harvested.json` (moments already surfaced) and
  `content/source/processed.json` (pieces already repurposed).
- Idempotent writes: re-stamping a ledger entry updates it; re-adding a queued piece
  is a no-op.

## Public surface

```python
from tools.creator import harvest_all, build_slate, eligible_rows, stamp
from tools.creator.queue import add_approved, mark_published, queued_pieces
```

```bash
python3 -m tools.creator harvest --since-days 7            # → content/ideas/<date>-candidates.md
python3 -m tools.creator ideas --candidates <file> --max 5 # → the day's slate + drop reasons
python3 -m tools.creator source-filter --csv rows.csv      # eligible tracker rows
python3 -m tools.creator source-stamp --doc-id ID --title T --status S [--approved DATE]
python3 -m tools.creator queue-list
python3 -m tools.creator queue-add --piece P --draft F
python3 -m tools.creator queue-publish --piece P --link URL
```

## The tracker contract (one home — cite, never restate)

Sheet `<CONTENT_TRACKER_SHEET_ID>`. Eligible rows:
`Writer == "Tushar"` AND `Status ∈ {"Ready for Publishing", "Published"}`; the Google
Doc URL sits as plain text in the `Article Content Brief` column. Fetching the sheet +
reading each Doc happens in the brain via the operator's Drive connector; this module
filters rows and owns the ledger.

## Postability scoring (issue #13's rule, mechanised)

A moment scores `signals + recency*2` (+1.0 base for git/GitHub sources): one point per
signal present — a **number**, a **decision**, a **story**, a **ship** — plus recency
scaled over the window. Prompts under 25 chars (throwaway) or over 1,500 (pastes) are
skipped; a chat prompt must carry ≥1 signal to qualify.

## Layout

```
tools/creator/
  __init__.py     public surface re-exports
  harvest.py      stage 1 — three sources → candidates + seen-ledger
  source.py       stage 2 — tracker contract + processed ledger
  ideas.py        stage 3 — pool/de-dupe/cap the slate
  queue.py        the calendar (approved queue + published log)
  cli.py          python3 -m tools.creator <cmd>
  tests/          hermetic suite (32 tests, no network)
```

## Run

```bash
python3 -m pytest tools/creator/tests -q
```

## Requirements

<!-- RTM:START -->
| ID | Requirement (testable assertion) | Kind | Verified by | Pass bar | Status |
|----|----|----|----|----|----|
| CRE-R1 | transcript mining EXCLUDES folders matching the privacy terms and keeps only signal-bearing human prompts | CODE | `test_harvest.py::test_harvest_transcripts_excludes_personal_and_finds_signal` | assert green | ✅ PASS |
| CRE-R2 | a missing transcripts dir (the cloud env) is silent — no error, no moments | CODE | `test_harvest.py::test_harvest_transcripts_missing_dir_is_silent` | assert green | ✅ PASS |
| CRE-R3 | postability signals fire on number/decision/story/ship and stay silent on plain chatter | CODE | `test_harvest.py::test_signals_number_decision_story_shipped` | assert green | ✅ PASS |
| CRE-R4 | scoring = postability + recency: a fresh moment outranks the same moment aged out | CODE | `test_harvest.py::test_score_recency_and_postability_add_up` | assert green | ✅ PASS |
| CRE-R5 | local-git mining parses the log format and a failed git call yields [] (fail-soft) | CODE | `test_harvest.py::test_harvest_git_parses_records_and_scores` | assert green | ✅ PASS |
| CRE-R6 | GitHub-org mining surfaces the author's commits AND open PRs via the injected `gh` seam | CODE | `test_harvest.py::test_harvest_github_commits_and_prs` | assert green | ✅ PASS |
| CRE-R7 | within-run pooling de-dupes by id keeping the highest score (local git + GitHub share a sha) | CODE | `test_harvest.py::test_dedupe_pool_keeps_highest_score` | assert green | ✅ PASS |
| CRE-R8 | `harvest_all` writes an OKF-frontmattered candidates file + the seen-ledger; a second run re-surfaces nothing | CODE | `test_harvest.py::test_harvest_all_writes_candidates_and_seen_ledger` | assert green | ✅ PASS |
| CRE-R9 | tracker eligibility = Writer + Status + a parseable Doc id, matched case-insensitively across columns | CODE | `test_source.py::test_eligible_rows_filters_writer_status_and_url` | assert green | ✅ PASS |
| CRE-R10 | a piece stamped in `processed.json` is NEVER eligible again (the repurpose de-dupe law) | CODE | `test_source.py::test_eligible_rows_respects_ledger_dedupe` | assert green | ✅ PASS |
| CRE-R11 | stamping is idempotent and preserves drafted/approved history across calls | CODE | `test_source.py::test_stamp_writes_and_updates_idempotently` | assert green | ✅ PASS |
| CRE-R12 | the calendar round-trips: add-approved is idempotent by piece, publish moves the row with its live link | CODE | `test_queue.py::test_round_trip_preserves_both_tables` | assert green | ✅ PASS |
| CRE-R13 | fuzzy queued-check catches a re-worded duplicate of a queued piece | CODE | `test_queue.py::test_queued_pieces_and_fuzzy_is_queued` | assert green | ✅ PASS |
| CRE-R14 | the slate drops candidates already on the calendar / in drafts / in the ledger / duplicated in-slate, each with its reason | CODE | `test_ideas.py::test_build_slate_drops_calendar_drafts_ledger_and_slate_dupes` | assert green | ✅ PASS |
| CRE-R15 | finished tracker pieces LEAD the slate and the day's cap applies (over-cap items dropped with reason; empty in = empty out, never padded) | CODE | `test_ideas.py::test_build_slate_source_pieces_lead_and_cap_applies` | assert green | ✅ PASS |
<!-- RTM:END -->
