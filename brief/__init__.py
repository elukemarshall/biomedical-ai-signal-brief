"""Biomedical AI Signal Brief — Phase A v0.1 MVP.

A small editorial pipeline that turns a frozen candidate set into a
ranked daily brief. Stdlib-only, deterministic, with a swappable
scorer interface.

Public modules:
    schemas    — versioned shapes for candidate, scored signal, active context
    dedup      — anti-duplication heuristics (DOI/arXiv/PMID/repo/title)
    scorer     — rule-based scorer (LLM-swappable interface)
    ranker     — weighted formula -> editorial_status + action_label
    writer     — markdown brief renderer
    pipeline   — end-to-end: candidates -> dedup -> score -> rank -> render
"""
__version__ = "0.1.0"
PHASE = "A.v0.1"
