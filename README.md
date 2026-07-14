# Content & Social Engine (SM-Creator)

An **approval-gated content agent**: it mines an operator's real work — their Claude Code
chat transcripts, their git history, and their commits/PRs across a whole GitHub org — plus
the team's finished long-form pieces, and turns them into ready-to-post X and LinkedIn
drafts in the operator's voice. It drafts everything and **publishes nothing**: every post
is DM'd to the operator for a yes / tweak / no, and even an approved post is pasted live by
a human.

Built as a worker agent for a larger agent-fleet GTM system; this repo is the engine
extracted on its own.

## How it works — the daily pipeline

```
1 HARVEST     chats + local git + gh org-wide  →  ranked, postability-scored candidates
2 REPURPOSE   the team's finished pieces (Drive tracker)  →  eligible, never-repeated set
3 IDEAS       pool → de-dupe (calendar · drafts · ledgers) → the day's capped slate
4 PRODUCTION  draft each slate item in the operator's voice (X + LinkedIn), verify claims
5 APPROVAL    DM the drafts → yes / tweak / no   (nothing new = no DM, no noise)
6 LEARN       capture every approve/edit/skip → sharpen the voice from real edits
```

The split is strict: **judgment lives in the brain** ([`agents/sm-creator.md`](agents/sm-creator.md)
— angle-picking, drafting, the approval protocol), **mechanics live in code**
([`tools/creator/`](tools/creator/README.md) — mining, scoring, filtering, de-dupe ledgers,
the calendar). The code layer is stdlib-only, fully offline-testable (32 hermetic tests),
with every subprocess call behind an injectable seam.

## Layout

```
agents/sm-creator.md      the agent brain — the full process, rules, and learning loop
tools/creator/            the deterministic code layer + its own README (contract + RTM)
  harvest.py                stage 1: three sources → scored candidates + seen-ledger
  source.py                 stage 2: tracker eligibility + the processed ledger
  ideas.py                  stage 3: pool / de-dupe / cap the slate
  queue.py                  the content calendar (approved queue → published log)
  cli.py                    python3 -m tools.creator <command>
  tests/                    32 hermetic tests (no network, no credentials)
skills/                   /content-harvest + /content-source — on-demand wrappers
content/                  the working workspace: ideas, drafts, calendar, ledgers, swipe-file
```

## Quickstart

```bash
# mine the last 7 days of work into ranked idea candidates
python3 -m tools.creator harvest --repo . --since-days 7

# build the day's slate from those candidates (de-duped, capped at 5)
python3 -m tools.creator ideas --candidates content/ideas/<date>-candidates.md --max 5

# after the operator approves a draft
python3 -m tools.creator queue-add --piece "Post title" --draft content/drafts/<file>.md

# when it goes live
python3 -m tools.creator queue-publish --piece "Post title" --link <live-url>

# run the test suite
python3 -m pytest tools/creator/tests -q
```

Requires Python 3.10+ (stdlib only). The GitHub-org source needs an authed
[`gh`](https://cli.github.com/) CLI; set your org/login via `--github-org` /
`--github-author` (defaults are placeholders in `tools/creator/harvest.py`).

## Configuration placeholders

This is a public extraction, so instance-specific values are placeholders you set for
your own deployment:

| Placeholder | Where | What it is |
|---|---|---|
| `<OPERATOR_SLACK_DM_ID>` | `agents/sm-creator.md` | the operator's personal Slack DM channel id (drafts go ONLY here) |
| `<CONTENT_TRACKER_SHEET_ID>` | `tools/creator/source.py` | the Google Sheet id of the team's content tracker |
| `your-org` / `operator-login` | `tools/creator/harvest.py` | the GitHub org to mine + the operator's login |

## Host integration (what the brain points at but this repo doesn't ship)

The brain follows its host fleet's conventions. If you run it standalone, these are the
seams you either wire to your own equivalents or ignore:

- **`core.resolve` / `core.learn` / `core.apply_lesson` / `core.graduation`** — the host's
  shared learning loop: capture every operator decision, diff edits, propose voice-file
  changes (write only on approval), derive autonomy counters. Without them, keep the
  habit manually: log approvals, diff edits, update your voice notes.
- **`voice/` + `playbooks/`** — the operator's voice registers (X / LinkedIn / Reddit) and
  content pillars. Bring your own; the brain tells you where they plug in.
- **`db.py` (runs/decisions telemetry)** — the host's state store. Optional; the engine
  runs without it.
- **The cloud routine** — one daily scheduled run whose whole prompt is:
  `git pull → read agents/sm-creator.md → follow it exactly`.

## The invariants (non-negotiable by design)

1. **Propose, never publish.** The run ends at the DM. A human pastes approved posts live.
2. **DM only** — never a team or public channel.
3. **Privacy excludes** — transcript folders matching `personal, private, finance` are
   never mined (and the transcripts source only runs in the operator's own environment).
4. **Never fabricate** — every claim in a draft traces to a harvested moment or a sourced
   piece; unverifiable claims get cut or flagged.
5. **De-dupe everywhere** — committed ledgers guarantee nothing is pitched, drafted, or
   repurposed twice.
