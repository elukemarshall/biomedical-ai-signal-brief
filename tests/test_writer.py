"""Tests for the markdown writer."""
from __future__ import annotations

import unittest

from brief import pipeline, writer


CTX = {
    "version": "test.v1",
    "current_curriculum_phase": "test",
    "active_projects": [],
    "active_priorities": ["scientific retrieval"],
    "consulting_domains": [],
    "deprioritized_topics": [],
}


def _cand(_id, **overrides):
    base = {
        "id": _id,
        "title": f"Title for {_id}",
        "summary": f"Summary for {_id}.",
        "source_type": "preprint",
        "source_links": [f"https://example.com/{_id}"],
        "source_date": "2026-04-01",
        "signal_category": "drug_discovery",
    }
    base.update(overrides)
    return base


class TestRenderHeaders(unittest.TestCase):
    def test_required_sections_present(self):
        cands = [
            _cand("a", source_type="peer_reviewed", has_code=True, has_benchmark=True,
                  has_wet_lab_validation=True, has_in_vivo_validation=True,
                  signal_category="drug_discovery",
                  tags=["scientific retrieval", "drug discovery AI"]),
            _cand("b", signal_category="emerging_cross_disciplinary",
                  frontier_hint=True, has_code=True),
        ]
        result = pipeline.run(cands, CTX, brief_date="2026-05-04")
        md = result["markdown"]
        for marker in (
            "# Biomedical AI Signal Brief — 2026-05-04",
            "## 1. The One Thing",
            "## 2. Core Signals",
            "## 3. Watchlist",
            "## 4. Strategic Take",
            "LLM-rated briefing",
        ):
            self.assertIn(marker, md, msg=f"missing: {marker}")

    def test_quiet_day_renders_gracefully(self):
        cands = [_cand("low", source_type="blog", signal_category="organizations_people")]
        result = pipeline.run(cands, CTX, brief_date="2026-05-04")
        md = result["markdown"]
        self.assertIn("## 1. The One Thing", md)
        self.assertIn("No item cleared the core threshold", md)


class TestRenderDeterminism(unittest.TestCase):
    def test_same_input_same_output(self):
        cands = [
            _cand("a", source_type="peer_reviewed", has_code=True, has_benchmark=True),
            _cand("b", source_type="repo", has_code=True),
        ]
        r1 = pipeline.run(cands, CTX, brief_date="2026-05-04")["markdown"]
        r2 = pipeline.run(cands, CTX, brief_date="2026-05-04")["markdown"]
        self.assertEqual(r1, r2)


class TestRenderSafetyOnEmpty(unittest.TestCase):
    def test_no_candidates_does_not_crash(self):
        # writer is invoked through pipeline; empty list still emits a brief
        result = pipeline.run([], CTX, brief_date="2026-05-04")
        self.assertIn("Biomedical AI Signal Brief", result["markdown"])


if __name__ == "__main__":
    unittest.main()
