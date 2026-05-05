"""Versioned schemas for candidate input, active context, and scored signal output.

These are intentionally lightweight (dict shapes + validators) rather than
pydantic models, so v0.1 has zero non-stdlib dependencies and is trivial
to port into a larger research-intelligence runtime.

Schema versions are pinned in CANDIDATE_SCHEMA_VERSION,
ACTIVE_CONTEXT_SCHEMA_VERSION, and SCORED_SIGNAL_SCHEMA_VERSION. Bump
deliberately when the wire format changes.
"""
from __future__ import annotations

from typing import Any

CANDIDATE_SCHEMA_VERSION = "candidate.v1"
ACTIVE_CONTEXT_SCHEMA_VERSION = "active_context.v1"
SCORED_SIGNAL_SCHEMA_VERSION = "scored_signal.v1"

# Allowed values
SIGNAL_CATEGORIES = (
    "drug_discovery",
    "biomedical_foundation_models",
    "scientific_retrieval_agents",
    "clinical_translational",
    "infrastructure_shifts",
    "neurotech_brain_ai",
    "emerging_cross_disciplinary",
    "benchmark_dataset",
    "organizations_people",
)

ARTIFACT_TYPES = ("paper", "repo", "benchmark", "dataset", "release", "blog")
SOURCE_TYPES = ("peer_reviewed", "preprint", "repo", "benchmark", "launch", "blog")
ACTION_LABELS = ("Learn", "Benchmark", "Track", "Ignore", "Build around")
EDITORIAL_STATUS = ("core", "watchlist", "frontier_radar", "discarded")
TRAJECTORY_LABELS = ("emerging", "strengthening", "stable", "fading")

CANDIDATE_REQUIRED_FIELDS = (
    "id",
    "title",
    "summary",
    "source_type",
    "source_links",
    "source_date",
    "signal_category",
)

CANDIDATE_OPTIONAL_FIELDS = (
    "doi",
    "arxiv_id",
    "pmid",
    "pmcid",
    "repo_url",
    "abstract",
    "readme_excerpt",
    "authors",
    "venue",
    "has_code",
    "has_benchmark",
    "has_wet_lab_validation",
    "has_in_vivo_validation",
    "has_clinical_validation",
    "artifact_types",
    "tracked_entity_name",
    "tracked_entity_type",
    "followup_to_signal_id",
    "first_seen_at",
    "frontier_hint",  # bool: discovery layer flagged as unusual/cross-disciplinary
    "tags",
    "notes",
)


class SchemaError(ValueError):
    """Raised when an input dict does not match the expected schema."""


def validate_candidate(item: dict[str, Any]) -> None:
    """Raise SchemaError if `item` is not a well-formed candidate.

    Validation is structural only; semantic correctness is a downstream concern.
    """
    if not isinstance(item, dict):
        raise SchemaError(f"candidate must be a dict, got {type(item).__name__}")
    missing = [k for k in CANDIDATE_REQUIRED_FIELDS if k not in item]
    if missing:
        raise SchemaError(f"candidate {item.get('id', '?')!r} missing fields: {missing}")
    if item["signal_category"] not in SIGNAL_CATEGORIES:
        raise SchemaError(
            f"candidate {item['id']!r} has invalid signal_category "
            f"{item['signal_category']!r}; allowed: {SIGNAL_CATEGORIES}"
        )
    if item["source_type"] not in SOURCE_TYPES:
        raise SchemaError(
            f"candidate {item['id']!r} has invalid source_type "
            f"{item['source_type']!r}; allowed: {SOURCE_TYPES}"
        )
    if not isinstance(item["source_links"], list) or not item["source_links"]:
        raise SchemaError(f"candidate {item['id']!r} source_links must be non-empty list")


def validate_active_context(ctx: dict[str, Any]) -> None:
    """Raise SchemaError on a malformed active_context."""
    if not isinstance(ctx, dict):
        raise SchemaError("active_context must be a dict")
    required = ("version", "active_projects", "current_curriculum_phase",
                "active_priorities", "consulting_domains", "deprioritized_topics")
    missing = [k for k in required if k not in ctx]
    if missing:
        raise SchemaError(f"active_context missing fields: {missing}")
    for list_key in ("active_projects", "active_priorities",
                     "consulting_domains", "deprioritized_topics"):
        if not isinstance(ctx[list_key], list):
            raise SchemaError(f"active_context.{list_key} must be a list")


def empty_scored_signal(candidate_id: str) -> dict[str, Any]:
    """Return a fresh scored-signal dict pre-populated with safe defaults.

    All sub-scores start at 0; bonuses at 0.0; hype_penalty at 0.0.
    Final score, action label, and editorial status are filled by the ranker.
    """
    return {
        "schema_version": SCORED_SIGNAL_SCHEMA_VERSION,
        "signal_id": candidate_id,
        "signal_category": None,
        "biomedical_relevance_score": 0,
        "technical_novelty_score": 0,
        "evidence_strength_score": 0,
        "translational_proximity_score": 0,
        "personal_relevance_score": 0,
        "hype_penalty": 0.0,
        "continuity_bonus": 0.0,
        "frontier_bonus": 0.0,
        "artifact_completeness": 0.0,
        "evidence_tier": None,
        "action_label": None,
        "action_reason": "",
        "synopsis": "",
        "scoring_confidence": 0.0,
        "scoring_reasoning": {},
        "final_score": 0.0,
        "editorial_status": "discarded",
        "scorer_version": None,
        "ranker_version": None,
        "active_context_version": None,
    }
