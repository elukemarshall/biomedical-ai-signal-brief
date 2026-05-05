"""Ranking, action labels, and editorial-status assignment.

Implements the spec's explicit formula with v0.1 numeric pinnings:

    final_signal_score =
        0.28 * biomedical_relevance
      + 0.22 * technical_novelty
      + 0.20 * evidence_strength
      + 0.12 * translational_proximity
      + 0.12 * personal_relevance
      + 0.04 * continuity_bonus
      + 0.02 * artifact_completeness
      + 0.02 * frontier_bonus
      - hype_penalty

Sub-scores are 0-5; bonuses/completeness are 0-1; hype_penalty is 0-2.

Editorial status thresholds (committed for v0.1):
    final >= 2.8                                 -> core
    2.0 <= final < 2.8                           -> watchlist
    frontier_bonus >= 0.5 and final >= 1.5       -> frontier_radar
    otherwise                                    -> discarded

Action label decision is precedence-ordered; the first match wins.
"""
from __future__ import annotations

from typing import Iterable

RANKER_VERSION = "weights.v1"

WEIGHTS = {
    "biomedical_relevance_score": 0.28,
    "technical_novelty_score": 0.22,
    "evidence_strength_score": 0.20,
    "translational_proximity_score": 0.12,
    "personal_relevance_score": 0.12,
    "continuity_bonus": 0.04,
    "artifact_completeness": 0.02,
    "frontier_bonus": 0.02,
}

CORE_THRESHOLD = 2.8
WATCHLIST_THRESHOLD = 2.0
FRONTIER_FLOOR = 1.5
FRONTIER_BONUS_FLOOR = 0.5

# Hard cap on items in the brief (spec: never exceed 7 core).
MAX_CORE_ITEMS = 7
SOFT_TARGET_CORE = 5


def compute_final_score(scored: dict) -> float:
    """Apply the weighted formula to a scored-signal dict."""
    raw = sum(WEIGHTS[k] * float(scored.get(k, 0)) for k in WEIGHTS)
    raw -= float(scored.get("hype_penalty", 0.0))
    return round(raw, 4)


def assign_editorial_status(scored: dict) -> str:
    f = scored["final_score"]
    if f >= CORE_THRESHOLD:
        return "core"
    if f >= WATCHLIST_THRESHOLD:
        return "watchlist"
    if scored.get("frontier_bonus", 0.0) >= FRONTIER_BONUS_FLOOR and f >= FRONTIER_FLOOR:
        return "frontier_radar"
    return "discarded"


def assign_action_label(scored: dict, candidate: dict | None = None) -> tuple[str, str]:
    """Return (action_label, action_reason). Highest-priority match wins."""
    f = scored["final_score"]
    pr = scored["personal_relevance_score"]
    ev = scored["evidence_strength_score"]
    nov = scored["technical_novelty_score"]
    has_bench = bool(candidate and candidate.get("has_benchmark")) or scored.get("evidence_tier") == "benchmark_validated"
    status = scored["editorial_status"]

    if status == "discarded":
        return "Ignore", "below editorial thresholds"

    if f >= 3.6 and pr >= 4 and ev >= 3:
        return "Build around", "high personal relevance + strong evidence; should influence design"
    if has_bench and pr >= 3 and ev >= 2:
        return "Benchmark", "benchmark-grade artifact maps to current priorities"
    if status == "core" and nov >= 3:
        return "Learn", "method or capability shift worth studying"
    if status == "frontier_radar":
        return "Track", "frontier signal; below core threshold but worth following"
    if status == "watchlist":
        return "Track", "promising but not yet strong enough for top section"
    return "Track", "default for non-discarded items"


def rank(scored_list: Iterable[dict], candidates_by_id: dict[str, dict] | None = None) -> list[dict]:
    """Compute final_score, action_label, and editorial_status for each scored signal.

    Returns a new list sorted by final_score desc. Caps `core` items at
    MAX_CORE_ITEMS by demoting overflow to `watchlist`.
    """
    by_id = candidates_by_id or {}
    out: list[dict] = []
    for scored in scored_list:
        s = dict(scored)
        s["final_score"] = compute_final_score(s)
        s["editorial_status"] = assign_editorial_status(s)
        action, reason = assign_action_label(s, by_id.get(s["signal_id"]))
        s["action_label"] = action
        s["action_reason"] = reason
        s["ranker_version"] = RANKER_VERSION
        out.append(s)

    out.sort(key=lambda x: (x["final_score"], x["evidence_strength_score"]), reverse=True)

    # Enforce MAX_CORE_ITEMS cap: demote excess core to watchlist
    core_count = 0
    for s in out:
        if s["editorial_status"] == "core":
            core_count += 1
            if core_count > MAX_CORE_ITEMS:
                s["editorial_status"] = "watchlist"
                s["action_reason"] += " (demoted: core cap reached)"
                if s["action_label"] == "Build around":
                    s["action_label"] = "Track"

    return out


def split_by_status(ranked: list[dict]) -> dict[str, list[dict]]:
    """Group a ranked list into core / watchlist / frontier_radar / discarded buckets."""
    buckets: dict[str, list[dict]] = {
        "core": [], "watchlist": [], "frontier_radar": [], "discarded": [],
    }
    for s in ranked:
        buckets[s["editorial_status"]].append(s)
    return buckets
