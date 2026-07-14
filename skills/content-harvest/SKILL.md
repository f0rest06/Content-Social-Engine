---
type: Skill
name: content-harvest
description: >
  Mine the operator's real work — Claude chat transcripts + local git + their commits/PRs
  across the whole GitHub org — into ranked, postability-scored content idea candidates.
  Stage 1 of the CONTENT-ENGINE (SM-Creator). Use when the operator says "harvest my work",
  "what's postable this week", "refresh the content ideas", or before a content drafting
  session. Also /content-harvest.
---

# /content-harvest — the operator's work → ranked idea candidates

A standalone utility wrapping the engine at `tools/creator/` (the one home for the code +
its contract). Run:

```bash
python3 -m tools.creator harvest --repo . --since-days 7
```

- Output: `content/ideas/<date>-candidates.md` (ranked; OKF-frontmattered) + the committed
  seen-ledger `content/ideas/harvested.json` (nothing gets re-pitched next run).
- Sources, each fail-soft: chat transcripts (`--source`, default `~/.claude/projects` —
  absent in the cloud → skipped), the local repo's git log, the GitHub org
  (`--github-author <operator-login>`, needs an authed `gh`).
- **Privacy:** folders matching `personal, private, finance` are excluded by default
  (`--exclude`). PRODUCTION RUNS IN THE OPERATOR'S ENV — it mines whoever's environment
  it runs in, so never run the transcript source on a teammate's machine for his content.
- Useful flags: `--max 20` · `--no-prompts` (skip chats) · `--no-github` · `--reset-seen`.

Scoring, the tracker contract, and the RTM live in `tools/creator/README.md`. The daily
pipeline this feeds is `agents/sm-creator.md` (Steps 1 → 3).
