"""tools/creator/cli.py — the command-line face of the CONTENT-ENGINE's code layer.

    python3 -m tools.creator harvest        [--since-days 7] [--max 20] [--no-prompts]
                                            [--no-github] [--repo .] [--source DIR]
                                            [--exclude a,b,c] [--out content/ideas]
                                            [--reset-seen]
    python3 -m tools.creator ideas          --candidates content/ideas/<date>-candidates.md
                                            [--source-csv rows.csv] [--max 5] [--json]
    python3 -m tools.creator source-filter  --csv rows.csv [--json]
    python3 -m tools.creator source-stamp   --doc-id ID --title T --status S
                                            [--draft-file F] [--drafted DATE] [--approved DATE]
    python3 -m tools.creator queue-list
    python3 -m tools.creator queue-add      --piece P --draft F [--channels "LinkedIn + X"]
    python3 -m tools.creator queue-publish  --piece P --link URL [--channel LinkedIn]

Every command prints a one-line receipt (JSON on --json) so the brain can quote it.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys

from . import harvest as _harvest
from . import ideas as _ideas
from . import queue as _queue
from . import source as _source


def _read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tools.creator",
                                 description="CONTENT-ENGINE deterministic stages")
    sub = ap.add_subparsers(dest="cmd", required=True)

    h = sub.add_parser("harvest", help="mine chats + git + the GitHub org for candidates")
    h.add_argument("--source", default=None, help="transcripts dir (default ~/.claude/projects)")
    h.add_argument("--repo", default=".")
    h.add_argument("--since-days", type=int, default=7)
    h.add_argument("--exclude", default=",".join(_harvest.DEFAULT_EXCLUDE))
    h.add_argument("--out", default="content/ideas")
    h.add_argument("--max", type=int, default=20)
    h.add_argument("--no-prompts", action="store_true")
    h.add_argument("--no-github", action="store_true")
    h.add_argument("--github-org", default=_harvest.DEFAULT_ORG)
    h.add_argument("--github-author", default=_harvest.DEFAULT_AUTHOR)
    h.add_argument("--reset-seen", action="store_true")

    i = sub.add_parser("ideas", help="pool + de-dupe + cap the day's slate")
    i.add_argument("--candidates", required=True)
    i.add_argument("--source-csv", default=None,
                   help="tracker rows CSV (already fetched via the Drive connector)")
    i.add_argument("--max", type=int, default=_ideas.DEFAULT_MAX)
    i.add_argument("--json", action="store_true")

    sf = sub.add_parser("source-filter", help="eligible tracker rows (writer+status+ledger)")
    sf.add_argument("--csv", required=True)
    sf.add_argument("--json", action="store_true")

    ss = sub.add_parser("source-stamp", help="record a piece repurposed in the ledger")
    ss.add_argument("--doc-id", required=True)
    ss.add_argument("--title", required=True)
    ss.add_argument("--status", required=True)
    ss.add_argument("--draft-file", default=None)
    ss.add_argument("--drafted", default=None)
    ss.add_argument("--approved", default=None)

    sub.add_parser("queue-list", help="pieces on the calendar (approved + published)")

    qa = sub.add_parser("queue-add", help="append an approved draft to the calendar")
    qa.add_argument("--piece", required=True)
    qa.add_argument("--draft", required=True)
    qa.add_argument("--channels", default="LinkedIn + X")

    qp = sub.add_parser("queue-publish", help="move a queued piece to Published")
    qp.add_argument("--piece", required=True)
    qp.add_argument("--link", required=True)
    qp.add_argument("--channel", default="LinkedIn")

    args = ap.parse_args(argv)

    if args.cmd == "harvest":
        res = _harvest.harvest_all(
            source=args.source, repo=args.repo, since_days=args.since_days,
            exclude=args.exclude.split(","), out_dir=args.out, max_candidates=args.max,
            use_prompts=not args.no_prompts, github_org=args.github_org,
            github_author=args.github_author, use_github=not args.no_github,
            reset_seen=args.reset_seen)
        top = res["top"]
        print("creator harvest: %d candidates → %s" % (res["written"], res["out_path"]))
        print("  excluded folders (privacy): %s" % (", ".join(res["excluded"]) or "none"))
        if top:
            print("  top: [%.2f] %s — %s" % (top["score"], top["kind"],
                                             _harvest.title_of(top["text"])[:70]))
        return 0

    if args.cmd == "ideas":
        cands = _ideas.parse_candidates(args.candidates)
        pieces = (_source.eligible_rows(_read_csv(args.source_csv))
                  if args.source_csv else [])
        res = _ideas.build_slate(cands, pieces, max_items=args.max)
        if args.json:
            print(json.dumps(res, indent=2, default=str))
        else:
            print("creator ideas: %d on the slate · %d dropped"
                  % (len(res["slate"]), len(res["dropped"])))
            for n, e in enumerate(res["slate"], 1):
                lead = "finished piece" if e["priority"] == 0 else e.get("kind", "moment")
                print("  %d. [%s] %s" % (n, lead, e["title"]))
            for d in res["dropped"]:
                print("  dropped: %s (%s)" % (d["item"], d["why"]))
        return 0

    if args.cmd == "source-filter":
        rows = _source.eligible_rows(_read_csv(args.csv))
        if args.json:
            print(json.dumps(rows, indent=2, default=str))
        else:
            print("creator source-filter: %d eligible row(s)" % len(rows))
            for r in rows:
                low = {str(k).strip().lower(): v for k, v in r.items()}
                print("  - %s (%s)" % (low.get("title", "(untitled)"), r["doc_id"]))
        return 0

    if args.cmd == "source-stamp":
        entry = _source.stamp(args.doc_id, args.title, args.status,
                              draft_file=args.draft_file, drafted=args.drafted,
                              approved=args.approved)
        print("creator source-stamp: %s" % json.dumps(entry))
        return 0

    if args.cmd == "queue-list":
        cal = _queue.load()
        print("creator queue: %d approved · %d published"
              % (len(cal["approved"]), len(cal["published"])))
        for r in cal["approved"]:
            print("  queued: %s" % (r[1] if len(r) > 1 else r))
        for r in cal["published"]:
            print("  live:   %s" % (r[1] if len(r) > 1 else r))
        return 0

    if args.cmd == "queue-add":
        ok = _queue.add_approved(args.piece, args.draft, channels=args.channels)
        print("creator queue-add: %s" % ("added" if ok else "already queued — no-op"))
        return 0

    if args.cmd == "queue-publish":
        ok = _queue.mark_published(args.piece, args.link, channel=args.channel)
        print("creator queue-publish: %s" % ("moved to Published" if ok else "NOT FOUND in queue"))
        return 0 if ok else 1

    return 2


if __name__ == "__main__":
    sys.exit(main())
