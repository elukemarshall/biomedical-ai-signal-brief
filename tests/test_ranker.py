"""Tests for the ranker formula, action labels, and editorial-status logic."""
from __future__ import annotations

import unittest

from brief import ranker, schemas


def _scored(**overrides):
    s = schemas.empty_scored_signal("x")
    s["signal_category"] = "drug_discovery"
    s["evidence_tier"] = "preprint"
    s.update(overrides)
    return s


class TestComputeFinalScore(unittest.TestCase):
    def test_zero_inputs_zero_score(self):
        self.assertEqual(ranker.compute_final_score(_scored()), 0.0)

    def test_weights_match_spec(self):
        # Only biomedical_relevance set to 5; expected = 5 * 0.28 = 1.4
        s = _scored(biomedical_relevance_score=5)
        self.assertAlmostEqual(ranker.compute_final_score(s), 1.4, places=4)

    def test_hype_penalty_subtracts(self):
        s1 = _scored(biomedical_relevance_score=5)
        s2 = _scored(biomedical_relevance_score=5, hype_penalty=0.5)
        self.assertAlmostEqual(
            ranker.compute_final_score(s1) - ranker.compute_final_score(s2), 0.5, places=4
        )


class TestEditorialStatus(unittest.TestCase):
    def test_high_score_is_core(self):
        s = _scored(biomedical_relevance_score=5, technical_novelty_score=5,
                    evidence_strength_score=5, translational_proximity_score=4,
                    personal_relevance_score=4)
        s["final_score"] = ranker.compute_final_score(s)
        self.assertEqual(ranker.assign_editorial_status(s), "core")

    def test_mid_score_is_watchlist(self):
        s = _scored(biomedical_relevance_score=4, technical_novelty_score=2,
                    evidence_strength_score=2, translational_proximity_score=2,
                    personal_relevance_score=1)
        s["final_score"] = ranker.compute_final_score(s)
        self.assertEqual(ranker.assign_editorial_status(s), "watchlist")

    def test_frontier_path(self):
        s = _scored(biomedical_relevance_score=2, technical_novelty_score=3,
                    evidence_strength_score=2, translational_proximity_score=2,
                    personal_relevance_score=1, frontier_bonus=0.7)
        s["final_score"] = ranker.compute_final_score(s)
        self.assertGreaterEqual(s["final_score"], ranker.FRONTIER_FLOOR)
        self.assertLess(s["final_score"], ranker.CORE_THRESHOLD)
        self.assertEqual(ranker.assign_editorial_status(s), "frontier_radar")

    def test_low_score_is_discarded(self):
        s = _scored(biomedical_relevance_score=1)
        s["final_score"] = ranker.compute_final_score(s)
        self.assertEqual(ranker.assign_editorial_status(s), "discarded")


class TestActionLabels(unittest.TestCase):
    def test_discarded_is_ignore(self):
        s = _scored()
        s["final_score"] = 0.1
        s["editorial_status"] = "discarded"
        action, _ = ranker.assign_action_label(s)
        self.assertEqual(action, "Ignore")

    def test_high_relevance_high_evidence_is_build_around(self):
        s = _scored(biomedical_relevance_score=5, technical_novelty_score=4,
                    evidence_strength_score=4, translational_proximity_score=4,
                    personal_relevance_score=5)
        s["final_score"] = ranker.compute_final_score(s)
        s["editorial_status"] = ranker.assign_editorial_status(s)
        action, _ = ranker.assign_action_label(s)
        self.assertEqual(action, "Build around")

    def test_benchmark_path(self):
        s = _scored(biomedical_relevance_score=4, technical_novelty_score=3,
                    evidence_strength_score=3, translational_proximity_score=3,
                    personal_relevance_score=4, evidence_tier="benchmark_validated")
        s["final_score"] = ranker.compute_final_score(s)
        s["editorial_status"] = ranker.assign_editorial_status(s)
        action, _ = ranker.assign_action_label(s, candidate={"has_benchmark": True})
        self.assertEqual(action, "Benchmark")


class TestRankOrdering(unittest.TestCase):
    def test_sorted_descending(self):
        a = _scored(biomedical_relevance_score=5)
        b = _scored(biomedical_relevance_score=2)
        c = _scored(biomedical_relevance_score=4)
        out = ranker.rank([a, b, c])
        scores = [s["final_score"] for s in out]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_core_cap_demotes_overflow(self):
        # 9 items, all very high score; cap = 7
        items = [_scored(biomedical_relevance_score=5, technical_novelty_score=5,
                         evidence_strength_score=5, translational_proximity_score=5,
                         personal_relevance_score=5)
                 for _ in range(9)]
        # Give each a unique id so split_by_status doesn't collapse them
        for i, s in enumerate(items):
            s["signal_id"] = f"item-{i}"
        out = ranker.rank(items)
        core = [s for s in out if s["editorial_status"] == "core"]
        self.assertEqual(len(core), ranker.MAX_CORE_ITEMS)


if __name__ == "__main__":
    unittest.main()
