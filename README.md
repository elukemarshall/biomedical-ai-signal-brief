# Biomedical AI Signal Brief

A small, deterministic editorial pipeline that turns a list of
biomedical-AI candidate items (papers, repos, benchmarks, releases)
into a ranked, reviewable markdown brief.

The product principle is **intake wide, brief narrow**: cast a broad net
across AI-for-medicine work, then compress hard into 3–7 high-signal
items per day with explicit categories, evidence tiers, and action
labels (`Learn` / `Benchmark` / `Track` / `Ignore` / `Build around`).

This repository is the **Phase A v0.1 MVP**: frozen-input, stdlib-only,
$0/run, fully offline, with a swappable scorer interface so an LLM-based
scorer can drop into the same JSON shape later.

## Why

Generic AI feeds and broad research digests have three recurring failure
modes for technical biomedical readers:

1. **Volume overload** — too many papers, blogs, repos, and announcements.
2. **Weak signal discrimination** — "AI in healthcare" framing without
   benchmarks, validation, or artifacts.
3. **No personal action layer** — feeds tell you what happened, not
   whether to learn it, benchmark it, track it, or skip it.

This pipeline is opinionated about all three: it ranks by significance
(not recency), demands artifact-anchored evidence, and emits an explicit
action label for every promoted item.

## Layout

```
brief/
  schemas.py     pinned shapes for candidate / scored signal / active context
  dedup.py       DOI / arXiv / PMID / PMCID / repo identity merge + Jaccard title similarity
  scorer.py      rule-based deterministic scorer (LLM-swappable interface)
  ranker.py      weighted formula -> editorial_status + action_label
  writer.py      markdown brief renderer (sections 1-4)
  pipeline.py    end-to-end glue
  cli.py         python -m brief.cli ...
fixtures/
  active_context.json   personal-context input (active_context.v1)
  candidates.json       12 frozen candidates spanning all signal categories
  seed_expected.json    hand-graded expectations for ranking sanity tests
tests/
  test_dedup.py    test_scorer.py    test_ranker.py
  test_writer.py   test_pipeline.py
examples/
  sample_brief.md       a curated sample of CLI output for the bundled fixtures
docs/
  NOTES.md              implementation notes and risk register
```

## Install

The package is stdlib-only at runtime; `pip install` is optional.

```bash
git clone https://github.com/elukemarshall/biomedical-ai-signal-brief.git
cd biomedical-ai-signal-brief
# optional editable install for the signal-brief CLI script:
pip install -e .
```

Requires Python 3.10+.

## Run

Against the bundled fixtures:

```bash
python -m brief.cli \
    --candidates fixtures/candidates.json \
    --context    fixtures/active_context.json \
    --out        out/brief.md \
    --scored-out out/scored.json \
    --date       2026-05-04
```

The CLI writes the markdown brief to `--out`, optionally writes the
ranked scored-signal list to `--scored-out`, and prints a one-line
JSON run summary to stdout.

A pre-rendered example is included at
[`examples/sample_brief.md`](examples/sample_brief.md).

## Test

```bash
python -m unittest discover -v tests
```

48 deterministic tests cover parsing, dedup, scorer monotonicity, ranker
formula and thresholds, action-label assignment, markdown sections, and
end-to-end seed expectations.

## Design summary

### Inputs

A **candidate** describes one possibly-promotable item:

```json
{
  "id": "synthemol-rl-2026",
  "title": "...",
  "summary": "...",
  "source_type": "peer_reviewed",
  "source_links": ["https://..."],
  "source_date": "2026-04-29",
  "signal_category": "drug_discovery",
  "doi": "10.1038/s41589-026-01234-5",
  "repo_url": "https://github.com/owner/repo",
  "has_code": true, "has_benchmark": true,
  "has_wet_lab_validation": true, "has_in_vivo_validation": true
}
```

`active_context.json` describes the reader's current focus — projects,
priorities, consulting domains, and topics to deprioritize. It drives
the **personal relevance** sub-score.

### Scoring

Each candidate gets eight inspectable sub-scores plus reasoning strings:

- **biomedical_relevance** (0–5)
- **technical_novelty** (0–5)
- **evidence_strength** (0–5)
- **translational_proximity** (0–5)
- **personal_relevance** (0–5)
- **hype_penalty** (0.0–2.0, subtractive)
- **continuity_bonus** (0.0–1.0)
- **frontier_bonus** (0.0–1.0)
- **artifact_completeness** (0.0–1.0)

### Ranking

Final score uses an explicit formula (weights tunable; pinned for v0.1):

```
final = 0.28 * biomedical_relevance
      + 0.22 * technical_novelty
      + 0.20 * evidence_strength
      + 0.12 * translational_proximity
      + 0.12 * personal_relevance
      + 0.04 * continuity_bonus
      + 0.02 * artifact_completeness
      + 0.02 * frontier_bonus
      - hype_penalty
```

Editorial status is then assigned by threshold:

| Status | Condition |
|---|---|
| `core` | `final >= 2.8` |
| `watchlist` | `2.0 <= final < 2.8` |
| `frontier_radar` | `frontier_bonus >= 0.5 AND final >= 1.5` (and below core) |
| `discarded` | otherwise |

Core items are capped at 7 per brief; overflow is demoted to the
watchlist.

### Anti-duplication

Items are merged into a single signal bundle when any of the following
match across two candidates:

- normalized DOI
- normalized arXiv id
- PMID / PMCID
- canonicalized GitHub repo URL (`owner/repo`)
- token-set Jaccard similarity over filtered title tokens >= 0.85

When a duplicate is detected, the surviving record is the one with the
strongest source type (peer-reviewed > preprint > benchmark > repo >
launch > blog) and, on ties, the most artifact flags set. Source links
and identity fields are union-merged.

## Pinned numerics for v0.1

| Quantity | Range / Value |
|---|---|
| Sub-scores A–E | 0–5 integer |
| `hype_penalty` | 0.0–2.0 (raw subtraction) |
| `continuity_bonus` | 0.0–1.0 |
| `frontier_bonus` | 0.0–1.0 |
| `artifact_completeness` | 0.0–1.0 (0.25 each: paper / code / benchmark / validation) |
| Core threshold | `final >= 2.8` |
| Watchlist band | `2.0 <= final < 2.8` |
| Frontier Radar gate | `frontier_bonus >= 0.5 AND final >= 1.5` and below core |
| Title-similarity dedup cutoff | `0.85` Jaccard (filtered tokens) |
| Core cap | 7 (overflow demoted to watchlist) |

## Deferred to later phases

- LLM-based scorer integration (current scorer is rule-based; emits the
  same JSON shape an LLM scorer must produce)
- Builder Note section (per-item project mapping)
- Change Log section (requires longitudinal memory)
- Tracked-entity registry (labs, model families, benchmark families)
- Live ingestion (current input is frozen JSON fixtures)
- Dashboard panel
- Delivery channels (Telegram, email, etc.)
- Feedback capture surface (`more_like_this`, `good_call`, etc.)

## License

No license is currently bundled. Decide and add one before public use.
