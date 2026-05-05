"""Tests for the rule-based scorer.

These check shape and basic monotonicity, not specific numeric truth.
"""
from __future__ import annotations

import unittest

from brief import schemas, scorer


def _ctx():
    return {
        "version": "test.v1",
        "current_curriculum_phase": "test",
        "active_projects": [],
        "active_priorities": ["scientific retrieval", "drug discovery AI"],
        "consulting_domains": [],
        "deprioritized_topics": ["consumer AI assistants"],
    }


def _base_candidate(**overrides):
    base = {
        "id": "x",
        "title": "Example",
        "summary": "An example.",
        "source_type": "preprint",
        "source_links": ["https://example.com"],
        "source_date": "2026-04-01",
        "signal_category": "drug_discovery",
    }
    base.update(overrides)
    return base


class TestScorerShape(unittest.TestCase):
    def test_returns_full_schema(self):
        out = scorer.score(_base_candidate(), _ctx())
        for key in (
            "biomedical_relevance_score", "technical_novelty_score",
            "evidence_strength_score", "translational_proximity_score",
            "personal_relevance_score", "hype_penalty",
            "continuity_bonus", "frontier_bonus", "artifact_completeness",
            "evidence_tier", "scoring_reasoning", "scoring_confidence",
            "synopsis", "scorer_version",
        ):
            self.assertIn(key, out, msg=f"missing {key}")
        self.assertEqual(out["scorer_version"], scorer.SCORER_VERSION)

    def test_invalid_candidate_raises(self):
        bad = _base_candidate(); bad.pop("title")
        with self.assertRaises(schemas.SchemaError):
            scorer.score(bad, _ctx())


class TestScorerMonotonicity(unittest.TestCase):
    def test_peer_reviewed_beats_blog_on_evidence(self):
        peer = scorer.score(_base_candidate(source_type="peer_reviewed"), _ctx())
        blog = scorer.score(_base_candidate(source_type="blog"), _ctx())
        self.assertGreater(peer["evidence_strength_score"], blog["evidence_strength_score"])

    def test_clinical_validation_lifts_translational(self):
        plain = scorer.score(_base_candidate(), _ctx())
        clin = scorer.score(_base_candidate(has_clinical_validation=True), _ctx())
        self.assertGreater(clin["translational_proximity_score"],
                           plain["translational_proximity_score"])

    def test_active_priority_lifts_personal_relevance(self):
        relevant = scorer.score(
            _base_candidate(title="Scientific retrieval system",
                            tags=["scientific retrieval"]),
            _ctx())
        unrelated = scorer.score(
            _base_candidate(title="Toy demo"), _ctx())
        self.assertGreater(relevant["personal_relevance_score"],
                           unrelated["personal_relevance_score"])

    def test_deprioritized_topic_does_not_lift(self):
        cand = _base_candidate(title="Consumer AI Assistants Demo",
                               tags=["consumer AI assistants"])
        out = scorer.score(cand, _ctx())
        self.assertLessEqual(out["personal_relevance_score"], 1)

    def test_hype_keywords_apply_penalty(self):
        cand = _base_candidate(
            source_type="blog",
            title="Revolutionary AI-Powered Cure — World-First Breakthrough")
        out = scorer.score(cand, _ctx())
        self.assertGreater(out["hype_penalty"], 0.0)

    def test_followup_grants_continuity_bonus(self):
        cand = _base_candidate(followup_to_signal_id="prior-id-123")
        out = scorer.score(cand, _ctx())
        self.assertGreaterEqual(out["continuity_bonus"], 0.5)

    def test_frontier_hint_grants_frontier_bonus(self):
        cand = _base_candidate(frontier_hint=True,
                               signal_category="emerging_cross_disciplinary")
        out = scorer.score(cand, _ctx())
        self.assertGreaterEqual(out["frontier_bonus"], 0.5)

    def test_artifact_completeness_caps_at_one(self):
        cand = _base_candidate(
            source_type="peer_reviewed",
            has_code=True, has_benchmark=True,
            has_wet_lab_validation=True, has_in_vivo_validation=True,
            has_clinical_validation=True,
            artifact_types=["paper", "repo", "benchmark", "dataset"])
        out = scorer.score(cand, _ctx())
        self.assertLessEqual(out["artifact_completeness"], 1.0)
        self.assertGreaterEqual(out["artifact_completeness"], 0.99)


class TestEvidenceTier(unittest.TestCase):
    def test_clinical_wins(self):
        out = scorer.score(_base_candidate(has_clinical_validation=True), _ctx())
        self.assertEqual(out["evidence_tier"], "clinical_validated")

    def test_announcement_only(self):
        out = scorer.score(_base_candidate(source_type="blog"), _ctx())
        self.assertEqual(out["evidence_tier"], "announcement_only")


if __name__ == "__main__":
    unittest.main()
