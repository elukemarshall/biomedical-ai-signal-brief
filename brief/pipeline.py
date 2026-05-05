"""End-to-end pipeline: candidates -> dedup -> score -> rank -> render.

Pure functions for testability. No I/O lives here. The CLI handles file I/O.
"""
from __future__ import annotations

from typing import Any

from . import dedup as dedup_mod
from . import ranker as ranker_mod
from . import scorer as scorer_mod
from . import schemas
from . import writer as writer_mod


def run(
    candidates: list[dict],
    active_context: dict,
    *,
    brief_date: str | None = None,
) -> dict[str, Any]:
    """Run the full pipeline on a list of raw candidates.

    Returns a dict with:
        - candidates_in:    raw input count
        - candidates_kept:  count after dedup
        - scored:           list of scored signals (post-rank, ordered)
        - markdown:         rendered brief string
        - candidates_by_id: post-dedup candidates keyed by id
    """
    if not isinstance(candidates, list):
        raise TypeError("candidates must be a list of dicts")
    schemas.validate_active_context(active_context)
    for c in candidates:
        schemas.validate_candidate(c)

    deduped = dedup_mod.deduplicate(candidates)

    scored = scorer_mod.score_all(deduped, active_context)
    by_id = {c["id"]: c for c in deduped}
    ranked = ranker_mod.rank(scored, candidates_by_id=by_id)
    md = writer_mod.render_brief(
        ranked,
        candidates_by_id=by_id,
        brief_date=brief_date,
        scorer_version=scorer_mod.SCORER_VERSION,
    )

    return {
        "candidates_in": len(candidates),
        "candidates_kept": len(deduped),
        "scored": ranked,
        "markdown": md,
        "candidates_by_id": by_id,
    }
