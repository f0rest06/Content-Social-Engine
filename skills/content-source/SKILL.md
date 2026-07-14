---
type: Skill
name: content-source
description: >
  Repurpose the team's finished long-form pieces (the Drive content tracker) into social
  drafts — stage 2 of the CONTENT-ENGINE (SM-Creator). Filters tracker rows to the eligible
  set, de-dupes against the processed ledger, and stamps pieces so nothing is repurposed
  twice. Use when the operator says "repurpose the tracker", "turn the new articles into
  posts", or when a piece hits Ready for Publishing. Also /content-source.
---

# /content-source — finished pieces → repurposable set

A standalone utility wrapping `tools/creator/` (the one home for the tracker contract —
sheet id, eligibility, ledger — see its README §"The tracker contract").

1. Fetch the tracker rows via the **Drive connector** (the sheet id is in the tool README;
   there is no Drive API key in this repo) and save them as a CSV.
2. Filter to the eligible set:
   ```bash
   python3 -m tools.creator source-filter --csv <rows.csv> --json
   ```
3. Read each eligible row's Google Doc via the connector, draft per
   `voice/ameet.md` § Social register (the drafting itself is `agents/sm-creator.md`
   Step 4 — finished pieces LEAD the slate).
4. Stamp the ledger the moment a draft is written, and again on approval:
   ```bash
   python3 -m tools.creator source-stamp --doc-id <id> --title "<t>" --status "<s>" \
       --draft-file content/drafts/<f>.md --drafted <date> [--approved <date>]
   ```

The ledger (`content/source/processed.json`) is law: a doc id in it is NEVER repurposed
again — remove an entry by hand to force a fresh take.
