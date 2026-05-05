"""Command-line entry point.

Usage:
    python -m brief.cli \\
        --candidates fixtures/candidates.json \\
        --context fixtures/active_context.json \\
        --out out/brief.md

Writes the rendered markdown brief to `--out` and prints a JSON
summary line to stdout for piping. Cost-free; no network calls.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import pipeline


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="brief", description="Biomedical AI Signal Brief Phase A v0.1")
    p.add_argument("--candidates", required=True, type=Path,
                   help="path to candidate fixture JSON file")
    p.add_argument("--context", required=True, type=Path,
                   help="path to active_context JSON file")
    p.add_argument("--out", required=True, type=Path,
                   help="output markdown path")
    p.add_argument("--scored-out", type=Path, default=None,
                   help="optional: write the ranked scored signals JSON here")
    p.add_argument("--date", default=None,
                   help="ISO date for the brief header (default: today)")
    args = p.parse_args(argv)

    cands = json.loads(args.candidates.read_text())
    ctx = json.loads(args.context.read_text())

    result = pipeline.run(cands, ctx, brief_date=args.date)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(result["markdown"])

    if args.scored_out:
        args.scored_out.parent.mkdir(parents=True, exist_ok=True)
        args.scored_out.write_text(json.dumps(result["scored"], indent=2))

    summary = {
        "candidates_in": result["candidates_in"],
        "candidates_kept": result["candidates_kept"],
        "by_status": {
            "core": sum(1 for s in result["scored"] if s["editorial_status"] == "core"),
            "watchlist": sum(1 for s in result["scored"] if s["editorial_status"] == "watchlist"),
            "frontier_radar": sum(1 for s in result["scored"] if s["editorial_status"] == "frontier_radar"),
            "discarded": sum(1 for s in result["scored"] if s["editorial_status"] == "discarded"),
        },
        "out": str(args.out),
    }
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
