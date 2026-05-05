"""Rule-based deterministic scorer for Phase A v0.1.

The spec calls for an LLM-driven structured scorer. v0.1 ships a
*deterministic rule-based scorer* that emits the exact same JSON shape the
future LLM scorer will produce. This unlocks tests offline and lets the
brief run with $0 cost. The interface (`score(candidate, context) -> dict`)
is the contract; swapping in an LLM implementation is a drop-in change.

Heuristics encode the spec's intent without trying to be clever:
  - source_type drives evidence_strength baseline
  - explicit artifact flags add evidence
  - signal_category drives biomedical_relevance baseline
  - active_context terms boost personal_relevance
  - artifact richness drives technical_novelty baseline
  - frontier_hint or emerging_cross_disciplinary drives frontier_bonus
  - hype keywords in title drive hype_penalty
  - followup_to_signal_id drives continuity_bonus
"""
from __future__ import annotations

import re
from typing import Any

from . import schemas

SCORER_VERSION = "rule-based.v0.1"

# --- evidence baselines per source ----------------------------------------
_EVIDENCE_BY_SOURCE = {
    "peer_reviewed": 3,
    "preprint": 2,
    "benchmark": 2,
    "repo": 1,
    "launch": 1,
    "blog": 1,
}

# --- biomedical relevance baseline per signal category --------------------
_BIOMED_BY_CATEGORY = {
    "drug_discovery": 5,
    "biomedical_foundation_models": 5,
    "clinical_translational": 5,
    "scientific_retrieval_agents": 4,
    "neurotech_brain_ai": 4,
    "benchmark_dataset": 4,
    "infrastructure_shifts": 3,
    "emerging_cross_disciplinary": 3,
    "organizations_people": 2,
}

# --- hype keyword set: subtract penalty when present in title -------------
_HYPE_PATTERNS = (
    r"\brevolutioniz",
    r"\bgame[- ]?chang",
    r"\bgroundbreak",
    r"\bunprecedented",
    r"\bworld[- ]?first",
    r"\bbest[- ]ever",
    r"\bAI[- ]?powered\b",
    r"\bdisrupt",
    r"\bend[- ]of\b",
    r"\bcures?\b",
)
_HYPE_RE = re.compile("|".join(_HYPE_PATTERNS), re.IGNORECASE)


def _personal_relevance(candidate: dict, context: dict) -> tuple[int, str]:
    """Score 0-5 by counting overlap between candidate text and active context.

    Active priorities, projects, and consulting domains all contribute. Hits in
    `deprioritized_topics` reduce the score.
    """
    blob_parts = [
        candidate.get("title", ""),
        candidate.get("summary", ""),
        candidate.get("abstract", "") or "",
        candidate.get("readme_excerpt", "") or "",
        " ".join(candidate.get("tags") or []),
        candidate.get("signal_category", ""),
    ]
    blob = " ".join(blob_parts).lower()

    positive_pools = (
        context.get("active_projects", []),
        context.get("active_priorities", []),
        context.get("consulting_domains", []),
    )
    hits = 0
    matched: list[str] = []
    for pool in positive_pools:
        for term in pool:
            t = term.strip().lower()
            if t and t in blob:
                hits += 1
                matched.append(term)

    deprio_hits = 0
    for term in context.get("deprioritized_topics", []):
        if term.strip().lower() in blob:
            deprio_hits += 1

    raw = hits - deprio_hits
    score = max(0, min(5, raw))
    if matched:
        reason = f"matches {hits} active-context term(s): {matched[:3]}"
    else:
        reason = "no active-context overlap"
    if deprio_hits:
        reason += f"; {deprio_hits} deprioritized hit(s)"
    return score, reason


def _evidence_strength(candidate: dict) -> tuple[int, str]:
    base = _EVIDENCE_BY_SOURCE.get(candidate.get("source_type", ""), 0)
    bumps = []
    if candidate.get("has_clinical_validation"):
        base = max(base, 5); bumps.append("clinical")
    elif candidate.get("has_in_vivo_validation"):
        base = max(base, 4); bumps.append("in_vivo")
    elif candidate.get("has_wet_lab_validation"):
        base = max(base, 4); bumps.append("wet_lab")
    elif candidate.get("has_benchmark"):
        base = max(base, base + 1 if base < 3 else base); bumps.append("benchmark")
    base = min(5, base)
    reason = f"source={candidate.get('source_type')}"
    if bumps:
        reason += f" + validation:{','.join(bumps)}"
    return base, reason


def _biomedical_relevance(candidate: dict) -> tuple[int, str]:
    base = _BIOMED_BY_CATEGORY.get(candidate.get("signal_category", ""), 0)
    return base, f"category={candidate.get('signal_category')}"


def _technical_novelty(candidate: dict) -> tuple[int, str]:
    """Heuristic: artifact richness + benchmark/wet-lab presence approximates novelty.

    LLM scorer will refine this, but the heuristic prevents 0-novelty defaults
    on solid candidates and avoids over-rewarding pure announcements.
    """
    artifact_count = sum(1 for k in (
        "has_code", "has_benchmark", "has_wet_lab_validation",
        "has_in_vivo_validation", "has_clinical_validation",
    ) if candidate.get(k))

    base = {0: 0, 1: 2, 2: 3, 3: 3, 4: 4, 5: 4}[min(5, artifact_count)]

    src = candidate.get("source_type")
    if src == "blog" and artifact_count == 0:
        base = max(0, base - 1)
    if src == "peer_reviewed":
        base = min(5, base + 1)
    if candidate.get("signal_category") == "organizations_people":
        base = min(base, 2)

    return base, f"artifacts={artifact_count}, source={src}"


def _translational_proximity(candidate: dict) -> tuple[int, str]:
    if candidate.get("has_clinical_validation"):
        return 5, "clinical validation present"
    if candidate.get("has_in_vivo_validation"):
        return 4, "in vivo validation"
    if candidate.get("has_wet_lab_validation"):
        return 4, "wet lab validation"
    if candidate.get("has_code") and candidate.get("has_benchmark"):
        return 3, "reproducible artifact + benchmark"
    if candidate.get("has_code"):
        return 2, "code released, not yet benchmarked here"
    if candidate.get("source_type") == "preprint":
        return 1, "preprint without artifact"
    if candidate.get("source_type") == "blog":
        return 0, "marketing-only"
    return 1, "default"


def _artifact_completeness(candidate: dict) -> float:
    score = 0.0
    artifact_types = candidate.get("artifact_types") or []
    if "paper" in artifact_types or candidate.get("source_type") in ("peer_reviewed", "preprint"):
        score += 0.25
    if candidate.get("has_code") or "repo" in artifact_types:
        score += 0.25
    if candidate.get("has_benchmark") or "benchmark" in artifact_types:
        score += 0.25
    if (candidate.get("has_wet_lab_validation")
            or candidate.get("has_in_vivo_validation")
            or candidate.get("has_clinical_validation")):
        score += 0.25
    return min(1.0, score)


def _frontier_bonus(candidate: dict) -> tuple[float, str]:
    if candidate.get("frontier_hint"):
        return 0.7, "frontier_hint flagged at discovery"
    if candidate.get("signal_category") == "emerging_cross_disciplinary":
        return 0.5, "emerging/cross-disciplinary category"
    if candidate.get("signal_category") == "neurotech_brain_ai":
        return 0.3, "neurotech category"
    return 0.0, ""


def _continuity_bonus(candidate: dict) -> tuple[float, str]:
    if candidate.get("followup_to_signal_id"):
        return 0.8, f"follow-up to {candidate['followup_to_signal_id']}"
    if candidate.get("source_type") == "peer_reviewed" and (
            candidate.get("has_code") or candidate.get("has_benchmark")):
        return 0.4, "peer-reviewed with shipping artifact"
    return 0.0, ""


def _hype_penalty(candidate: dict) -> tuple[float, str]:
    title = candidate.get("title", "")
    summary = candidate.get("summary", "")
    text = f"{title}\n{summary}"
    matches = _HYPE_RE.findall(text)
    if not matches:
        return 0.0, ""
    has_validation = any(candidate.get(k) for k in (
        "has_wet_lab_validation", "has_in_vivo_validation",
        "has_clinical_validation", "has_benchmark",
    ))
    base = 0.5 * min(2, len(matches))
    if not has_validation:
        base += 0.5
    base = min(2.0, base)
    return base, f"hype keywords: {len(matches)}; validation_present={has_validation}"


def _evidence_tier(candidate: dict) -> str:
    if candidate.get("has_clinical_validation"):
        return "clinical_validated"
    if candidate.get("has_in_vivo_validation"):
        return "in_vivo_validated"
    if candidate.get("has_wet_lab_validation"):
        return "wet_lab_validated"
    if candidate.get("has_benchmark"):
        return "benchmark_validated"
    if candidate.get("source_type") == "peer_reviewed":
        return "peer_reviewed"
    if candidate.get("source_type") == "preprint":
        return "preprint"
    if candidate.get("has_code"):
        return "code_released"
    return "announcement_only"


def _confidence(candidate: dict, sub_scores: dict) -> float:
    """Confidence is high when source is trustworthy AND artifacts back the score."""
    base = 0.5
    src = candidate.get("source_type")
    if src == "peer_reviewed":
        base += 0.25
    elif src == "preprint":
        base += 0.10
    elif src == "blog":
        base -= 0.15
    if candidate.get("has_code") or candidate.get("has_benchmark"):
        base += 0.10
    if any(candidate.get(k) for k in (
            "has_wet_lab_validation", "has_in_vivo_validation",
            "has_clinical_validation")):
        base += 0.10
    return max(0.0, min(1.0, base))


def score(candidate: dict, context: dict) -> dict[str, Any]:
    """Score a single candidate. Returns the scored-signal dict.

    Pure function; no I/O. Same signature the future LLM scorer must honor.
    """
    schemas.validate_candidate(candidate)
    schemas.validate_active_context(context)

    out = schemas.empty_scored_signal(candidate["id"])
    out["signal_category"] = candidate["signal_category"]
    out["scorer_version"] = SCORER_VERSION
    out["active_context_version"] = context.get("version")

    bm, bm_r = _biomedical_relevance(candidate)
    tn, tn_r = _technical_novelty(candidate)
    es, es_r = _evidence_strength(candidate)
    tp, tp_r = _translational_proximity(candidate)
    pr, pr_r = _personal_relevance(candidate, context)

    hp, hp_r = _hype_penalty(candidate)
    cb, cb_r = _continuity_bonus(candidate)
    fb, fb_r = _frontier_bonus(candidate)
    ac = _artifact_completeness(candidate)

    out["biomedical_relevance_score"] = bm
    out["technical_novelty_score"] = tn
    out["evidence_strength_score"] = es
    out["translational_proximity_score"] = tp
    out["personal_relevance_score"] = pr
    out["hype_penalty"] = hp
    out["continuity_bonus"] = cb
    out["frontier_bonus"] = fb
    out["artifact_completeness"] = ac
    out["evidence_tier"] = _evidence_tier(candidate)

    out["scoring_reasoning"] = {
        "biomedical_relevance": bm_r,
        "technical_novelty": tn_r,
        "evidence_strength": es_r,
        "translational_proximity": tp_r,
        "personal_relevance": pr_r,
        "hype_penalty": hp_r,
        "continuity_bonus": cb_r,
        "frontier_bonus": fb_r,
    }

    # Synopsis: one-line; LLM scorer will replace this with a real one-liner.
    out["synopsis"] = candidate.get("summary", candidate.get("title", ""))[:280]
    out["scoring_confidence"] = _confidence(candidate, out)

    return out


def score_all(candidates: list[dict], context: dict) -> list[dict]:
    """Convenience wrapper to score a list. Order preserved."""
    return [score(c, context) for c in candidates]
