"""Anti-duplication heuristics for the Phase A v0.1 brief.

Spec rule (Layer 4):
    A single development should not appear three times because it exists as
    a paper, a GitHub repo, and a press release.

v0.1 strategy (cheap and inspectable):
    1. Build a canonical identity tuple per candidate
       (DOI, arXiv id, PMID, PMCID, normalized GitHub repo URL).
    2. If any element of the tuple matches another candidate, merge them.
    3. Otherwise, compute token-set Jaccard similarity on the title.
       If >= TITLE_SIM_THRESHOLD, treat as duplicate.

When duplicates are merged, the surviving candidate is the one with the
strongest evidence (peer-reviewed > preprint > repo > launch > blog) and,
on ties, the most artifact flags set.
"""
from __future__ import annotations

import re
from typing import Iterable

TITLE_SIM_THRESHOLD = 0.85

_SOURCE_RANK = {
    "peer_reviewed": 5,
    "preprint": 4,
    "benchmark": 3,
    "repo": 2,
    "launch": 1,
    "blog": 0,
}

# Common words that drown out title similarity
_STOPWORDS = frozenset({
    "a", "an", "the", "of", "for", "and", "or", "with", "to", "in", "on",
    "by", "at", "from", "via", "using", "based", "towards", "toward",
    "is", "are", "as", "be", "this", "that", "these", "those",
    "new", "novel", "method", "methods", "model", "models", "system",
    "systems", "approach", "approaches", "study", "paper", "report",
})

_GITHUB_RE = re.compile(r"^https?://(?:www\.)?github\.com/([^/]+/[^/?#]+)", re.IGNORECASE)
_ARXIV_RE = re.compile(r"^(\d{4}\.\d{4,5})(v\d+)?$")


def _norm_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    s = doi.strip().lower()
    s = s.removeprefix("https://doi.org/").removeprefix("http://doi.org/")
    s = s.removeprefix("doi:").strip()
    return s or None


def _norm_arxiv(aid: str | None) -> str | None:
    if not aid:
        return None
    s = aid.strip().lower().removeprefix("arxiv:")
    m = _ARXIV_RE.match(s)
    return m.group(1) if m else s or None


def _norm_pmid(pmid: str | int | None) -> str | None:
    if pmid in (None, ""):
        return None
    return str(pmid).strip().lower().removeprefix("pmid:") or None


def _norm_pmcid(pmcid: str | None) -> str | None:
    if not pmcid:
        return None
    s = str(pmcid).strip().upper()
    if not s.startswith("PMC"):
        s = "PMC" + s
    return s


def _norm_repo(url: str | None) -> str | None:
    """Canonicalize a GitHub repo URL to 'owner/repo' (lowercase)."""
    if not url:
        return None
    m = _GITHUB_RE.match(url.strip())
    if not m:
        return None
    repo = m.group(1).removesuffix(".git").strip("/").lower()
    return repo or None


def identity_keys(candidate: dict) -> set[str]:
    """Return the set of strong-identity keys for a candidate.

    A duplicate is detected when two candidates share *any* key.
    """
    keys: set[str] = set()
    if v := _norm_doi(candidate.get("doi")):
        keys.add(f"doi:{v}")
    if v := _norm_arxiv(candidate.get("arxiv_id")):
        keys.add(f"arxiv:{v}")
    if v := _norm_pmid(candidate.get("pmid")):
        keys.add(f"pmid:{v}")
    if v := _norm_pmcid(candidate.get("pmcid")):
        keys.add(f"pmcid:{v}")
    if v := _norm_repo(candidate.get("repo_url")):
        keys.add(f"github:{v}")
    return keys


def _title_tokens(title: str) -> set[str]:
    toks = re.findall(r"[a-z0-9][a-z0-9\-]*", (title or "").lower())
    return {t for t in toks if t not in _STOPWORDS and len(t) > 1}


def title_similarity(a: str, b: str) -> float:
    """Jaccard similarity over filtered alphanumeric title tokens."""
    ta, tb = _title_tokens(a), _title_tokens(b)
    if not ta or not tb:
        return 0.0
    inter = ta & tb
    union = ta | tb
    return len(inter) / len(union)


def _candidate_strength(c: dict) -> tuple[int, int]:
    """Sort key for which candidate to keep when merging duplicates."""
    src_rank = _SOURCE_RANK.get(c.get("source_type", ""), -1)
    artifact_flags = sum(1 for k in (
        "has_code", "has_benchmark", "has_wet_lab_validation",
        "has_in_vivo_validation", "has_clinical_validation",
    ) if c.get(k))
    return (src_rank, artifact_flags)


def _merge_pair(keep: dict, drop: dict) -> dict:
    """Merge `drop` into `keep`, preserving stronger fields and union-ing links."""
    merged = dict(keep)
    # union source_links
    links = list(dict.fromkeys((keep.get("source_links") or []) + (drop.get("source_links") or [])))
    merged["source_links"] = links
    # carry over identity fields if missing
    for key in ("doi", "arxiv_id", "pmid", "pmcid", "repo_url"):
        if not merged.get(key) and drop.get(key):
            merged[key] = drop[key]
    # OR artifact flags
    for flag in ("has_code", "has_benchmark", "has_wet_lab_validation",
                 "has_in_vivo_validation", "has_clinical_validation"):
        merged[flag] = bool(merged.get(flag) or drop.get(flag))
    # union artifact_types
    at = list(dict.fromkeys((keep.get("artifact_types") or []) + (drop.get("artifact_types") or [])))
    if at:
        merged["artifact_types"] = at
    # track merge lineage so the brief can show "consolidated from N sources"
    sources = merged.get("merged_from", [])
    sources.append(drop["id"])
    merged["merged_from"] = sources
    return merged


def deduplicate(candidates: Iterable[dict]) -> list[dict]:
    """Collapse duplicate candidates into bundled signals.

    Returns the kept list, in original order, with `merged_from` populated
    on any candidate that absorbed others.
    """
    items = list(candidates)
    survivors: list[dict] = []
    survivor_keys: list[set[str]] = []

    for cand in items:
        cand_keys = identity_keys(cand)
        match_idx = -1

        # 1. strong identity match
        for i, keys in enumerate(survivor_keys):
            if cand_keys & keys:
                match_idx = i
                break

        # 2. fuzzy title match if no strong match
        if match_idx == -1:
            for i, surv in enumerate(survivors):
                if title_similarity(cand.get("title", ""), surv.get("title", "")) >= TITLE_SIM_THRESHOLD:
                    match_idx = i
                    break

        if match_idx == -1:
            survivors.append(dict(cand))
            survivor_keys.append(set(cand_keys))
            continue

        existing = survivors[match_idx]
        # decide which becomes the surviving record
        if _candidate_strength(cand) > _candidate_strength(existing):
            merged = _merge_pair(cand, existing)
        else:
            merged = _merge_pair(existing, cand)
        survivors[match_idx] = merged
        survivor_keys[match_idx] = identity_keys(merged)

    return survivors
