# Implementation Notes — Phase A v0.1

## Spec deviations / commitments

The product spec left several quantities soft. This MVP commits the
following so the formula is deterministic and the tests are meaningful:

- **`hype_penalty`** scaled to 0.0–2.0 (subtractive, raw).
- **`continuity_bonus`** scaled to 0.0–1.0.
- **`frontier_bonus`** scaled to 0.0–1.0.
- **`artifact_completeness`** scaled to 0.0–1.0 with 0.25-each contribution
  for paper / code / benchmark / validation.
- **Core threshold** at `final >= 2.8`.
- **Watchlist band** `2.0 <= final < 2.8`.
- **Frontier Radar gate** `frontier_bonus >= 0.5 AND final >= 1.5` (only
  applies to items below the core threshold).
- **Title-similarity dedup** uses token-set Jaccard with a `0.85` cutoff
  on filtered alphanumeric tokens (stopwords removed).

These pinnings are tunable. Adjust the constants in `brief/ranker.py`
(or the threshold in `brief/dedup.py`) and rerun the test suite. Seed
expectations are deliberately loose enough to survive small re-tunings
without false failures.

## Why a rule-based scorer for v0.1

A live LLM scorer cannot be tested deterministically without API keys
and a fixture cache. Phase A v0.1 ships a rule-based scorer that emits
the **exact same scored-signal JSON shape** the LLM scorer will produce,
so:

1. The pipeline, ranker, writer, dedup, and tests are validated today
   without any external dependency or cost.
2. Swapping in an LLM scorer is a one-file change — replace
   `brief/scorer.py:score(candidate, context)` with an implementation
   that posts to the LLM and parses its JSON response.
3. The seed expectations and pipeline tests provide a regression net
   for the LLM scorer once it lands.

## ID-normalization conventions

Identity-key construction follows the standard precedence used in
biomedical research pipelines:

1. DOI (lowercased, prefix-stripped)
2. arXiv id (version-stripped)
3. PMID
4. PMCID
5. canonicalized GitHub repo URL (`owner/repo`, lowercased)

Any one of these matching across two candidates triggers a merge.

## Cost

Phase A v0.1 cost per run = $0. No API calls; no network access. When
the LLM scorer lands, the per-run target is $0.30 with a $10 monthly
ceiling.

## Risk register

- **Personal-relevance scoring is keyword-overlap only.** An LLM scorer
  will be more nuanced. Expect some score drift on swap; tune weights
  against the seed set when that happens.
- **Hype keyword list is small and English-only.** A determined press
  release could currently slip through if it avoids those exact tokens.
- **Title-similarity dedup at 0.85 Jaccard** can over-merge two distinct
  papers covering the same topic with similar phrasing. The test suite
  picks a clear case; in production, consider lifting the cutoff to
  0.90 if false merges appear.
- **Core cap demotion** demotes the *lowest-scoring* core overflow to
  the watchlist. If the demoted item carried a `Build around` action,
  it falls back to `Track`. This is intentional but conservative.
- **No tracked-entity memory yet.** Continuity bonuses currently rely
  on the candidate carrying an explicit `followup_to_signal_id`. Real
  longitudinal continuity needs the entity registry described in the
  spec's Phase C.
