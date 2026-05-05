"""Markdown brief writer.

Produces the daily editorial artifact described in the spec, sections 1-4
plus the standing LLM-rated caution. Sections 5 (builder note) and 6
(change log) are deferred to v1.

Output is deterministic given identical inputs and is suitable for both
file write and console preview.
"""
from __future__ import annotations

from datetime import date
from typing import Iterable

from . import __version__ as PKG_VERSION
from . import ranker as ranker_mod

CAUTION = (
    "_LLM-rated briefing. Verify important claims via linked primary sources "
    "before acting on them._"
)

_CATEGORY_LABELS = {
    "drug_discovery": "Drug Discovery / Molecular Design",
    "biomedical_foundation_models": "Biomedical Foundation Models",
    "scientific_retrieval_agents": "Scientific Retrieval / Agents",
    "clinical_translational": "Clinical / Translational AI",
    "infrastructure_shifts": "Infrastructure Shifts",
    "neurotech_brain_ai": "Neurotech / Brain-AI",
    "emerging_cross_disciplinary": "Emerging / Cross-Disciplinary",
    "benchmark_dataset": "Benchmark / Dataset",
    "organizations_people": "Orgs / People",
}

_SOURCE_LABELS = {
    "peer_reviewed": "peer-reviewed",
    "preprint": "preprint",
    "repo": "repo",
    "benchmark": "benchmark",
    "launch": "launch",
    "blog": "blog",
}

_EVIDENCE_LABELS = {
    "clinical_validated": "clinical validation",
    "in_vivo_validated": "in vivo validation",
    "wet_lab_validated": "wet-lab validation",
    "benchmark_validated": "benchmark validation",
    "peer_reviewed": "peer-reviewed",
    "preprint": "preprint",
    "code_released": "code released",
    "announcement_only": "announcement only",
}


def _category_label(cat: str) -> str:
    return _CATEGORY_LABELS.get(cat, cat)


def _source_label(src: str) -> str:
    return _SOURCE_LABELS.get(src, src)


def _evidence_label(tier: str) -> str:
    return _EVIDENCE_LABELS.get(tier or "", tier or "unknown")


def _category_mix(items: list[dict]) -> str:
    if not items:
        return "—"
    counts: dict[str, int] = {}
    for it in items:
        cat = it.get("signal_category", "?")
        counts[cat] = counts.get(cat, 0) + 1
    return ", ".join(f"{_category_label(c)} ({n})"
                     for c, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def _evidence_mix(items: list[dict]) -> str:
    if not items:
        return "—"
    counts: dict[str, int] = {}
    for it in items:
        tier = it.get("evidence_tier", "?")
        counts[tier] = counts.get(tier, 0) + 1
    return ", ".join(f"{_evidence_label(t)} ({n})"
                     for t, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def _render_one_thing(top: dict, candidate: dict) -> list[str]:
    out = ["## 1. The One Thing", ""]
    title = candidate.get("title", "(untitled)")
    out.append(f"**{title}**")
    out.append("")
    out.append(
        f"{top['synopsis']} Category: **{_category_label(top['signal_category'])}**. "
        f"Evidence: **{_evidence_label(top['evidence_tier'])}**. "
        f"Action: **{top['action_label']}** — {top['action_reason']}."
    )
    out.append("")
    return out


def _render_signal_block(scored: dict, candidate: dict) -> list[str]:
    title = candidate.get("title", "(untitled)")
    src = _source_label(candidate.get("source_type", ""))
    cat = _category_label(scored["signal_category"])
    ev = _evidence_label(scored["evidence_tier"])
    links = candidate.get("source_links") or []

    lines = [f"### {title}", ""]
    lines.append(
        f"- **Source type**: {src}    **Category**: {cat}    "
        f"**Evidence**: {ev}    **Score**: {scored['final_score']:.2f}    "
        f"**Confidence**: {scored['scoring_confidence']:.2f}"
    )
    summary = candidate.get("summary", "").strip()
    if summary:
        lines.append(f"- **Why it matters**: {summary}")

    delta = candidate.get("notes")
    if delta:
        lines.append(f"- **What changed**: {delta}")
    elif candidate.get("followup_to_signal_id"):
        lines.append(f"- **What changed**: follow-up to `{candidate['followup_to_signal_id']}`")

    lines.append(
        f"- **What to do**: **{scored['action_label']}** — {scored['action_reason']}"
    )

    cautions = []
    if scored["hype_penalty"] >= 1.0:
        cautions.append("hype-penalized framing")
    if scored["evidence_tier"] in ("announcement_only", "code_released") and \
            scored["evidence_strength_score"] <= 1:
        cautions.append("weak / early evidence")
    if candidate.get("source_type") == "preprint":
        cautions.append("preprint, not yet peer-reviewed")
    if cautions:
        lines.append(f"- **Caution**: {'; '.join(cautions)}")

    if scored.get("scoring_reasoning"):
        sub = scored
        lines.append(
            f"- **Sub-scores**: bio={sub['biomedical_relevance_score']} "
            f"nov={sub['technical_novelty_score']} ev={sub['evidence_strength_score']} "
            f"tp={sub['translational_proximity_score']} pr={sub['personal_relevance_score']} "
            f"hype=-{sub['hype_penalty']:.1f} cont=+{sub['continuity_bonus']:.1f} "
            f"front=+{sub['frontier_bonus']:.1f} art={sub['artifact_completeness']:.2f}"
        )

    if links:
        lines.append("- **Links**: " + " · ".join(f"<{u}>" for u in links))

    sd = candidate.get("source_date")
    if sd:
        lines.append(f"- **Source date**: {sd}")

    if candidate.get("merged_from"):
        lines.append(
            f"- **Bundled**: consolidated from {len(candidate['merged_from'])} "
            f"adjacent source(s)"
        )

    lines.append("")
    return lines


def _render_strategic_take(core: list[tuple[dict, dict]]) -> list[str]:
    out = ["## 4. Strategic Take", ""]
    if not core:
        out.append("Quiet day. No items cleared the core threshold; check the watchlist.")
        out.append("")
        return out

    cats = [s["signal_category"] for s, _ in core]
    cat_counts: dict[str, int] = {}
    for c in cats:
        cat_counts[c] = cat_counts.get(c, 0) + 1
    top_cat = max(cat_counts.items(), key=lambda kv: kv[1])[0]

    avg_ev = sum(s["evidence_strength_score"] for s, _ in core) / len(core)
    has_clinical = any(s["evidence_tier"] in ("clinical_validated", "in_vivo_validated", "wet_lab_validated")
                       for s, _ in core)

    sentence = []
    sentence.append(
        f"Today's center of mass is **{_category_label(top_cat)}** "
        f"({cat_counts[top_cat]} of {len(core)} core items)."
    )
    if has_clinical:
        sentence.append("Validation depth is meaningful — multiple items carry wet-lab, in vivo, or clinical evidence.")
    elif avg_ev >= 3.0:
        sentence.append("Evidence quality is solid; most items are peer-reviewed or benchmarked.")
    else:
        sentence.append("Evidence is thinner than usual; treat the core list as leading indicators rather than settled results.")

    actions = [s["action_label"] for s, _ in core]
    if any(a == "Build around" for a in actions):
        sentence.append("At least one item should directly influence current build priorities.")
    elif any(a == "Benchmark" for a in actions):
        sentence.append("At least one item is benchmark-grade and worth measuring against active work.")

    out.append(" ".join(sentence))
    out.append("")
    return out


def render_brief(
    ranked: list[dict],
    candidates_by_id: dict[str, dict],
    *,
    brief_date: str | None = None,
    scorer_version: str = "rule-based.v0.1",
) -> str:
    """Return the markdown brief as a single string.

    `ranked` must already be sorted (output of `ranker.rank`).
    `candidates_by_id` must contain post-dedup candidates keyed by id.
    """
    today = brief_date or date.today().isoformat()
    buckets = ranker_mod.split_by_status(ranked)

    core = [(s, candidates_by_id[s["signal_id"]]) for s in buckets["core"]]
    watch = [(s, candidates_by_id[s["signal_id"]]) for s in buckets["watchlist"]]
    radar = [(s, candidates_by_id[s["signal_id"]]) for s in buckets["frontier_radar"]]

    lines: list[str] = []
    lines.append(f"# Biomedical AI Signal Brief — {today}")
    lines.append("")
    lines.append(
        f"_Phase A v0.1 MVP · pkg=brief@{PKG_VERSION} · scorer={scorer_version} · "
        f"ranker={ranker_mod.RANKER_VERSION}_"
    )
    lines.append("")
    lines.append(
        f"**Run summary**: {len(core)} core · {len(watch)} watchlist · "
        f"{len(radar)} frontier radar · {len(buckets['discarded'])} discarded."
    )
    lines.append("")
    lines.append(f"**Category mix (core)**: {_category_mix([s for s, _ in core])}")
    lines.append(f"**Evidence mix (core)**: {_evidence_mix([s for s, _ in core])}")
    lines.append("")
    lines.append(CAUTION)
    lines.append("")

    if core:
        top_scored, top_candidate = core[0]
        lines.extend(_render_one_thing(top_scored, top_candidate))
    else:
        lines.append("## 1. The One Thing")
        lines.append("")
        lines.append("_No item cleared the core threshold today._")
        lines.append("")

    lines.append("## 2. Core Signals")
    lines.append("")
    if not core:
        lines.append("_No core items today._")
        lines.append("")
    else:
        for scored, cand in core:
            lines.extend(_render_signal_block(scored, cand))

    lines.append("## 3. Watchlist")
    lines.append("")
    if not watch and not radar:
        lines.append("_Empty._")
        lines.append("")
    else:
        for scored, cand in watch:
            title = cand.get("title", "(untitled)")
            lines.append(
                f"- **{title}** — {_category_label(scored['signal_category'])}, "
                f"{_evidence_label(scored['evidence_tier'])}, "
                f"score {scored['final_score']:.2f}. {scored['action_reason']}."
            )
        if radar:
            lines.append("")
            lines.append("**Frontier Radar:**")
            for scored, cand in radar:
                title = cand.get("title", "(untitled)")
                lines.append(
                    f"- **{title}** — {_category_label(scored['signal_category'])}, "
                    f"frontier_bonus {scored['frontier_bonus']:.1f}, "
                    f"score {scored['final_score']:.2f}."
                )
        lines.append("")

    lines.extend(_render_strategic_take(core))

    return "\n".join(lines).rstrip() + "\n"
