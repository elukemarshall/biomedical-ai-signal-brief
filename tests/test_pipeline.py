"""End-to-end pipeline test, validated against the hand-graded seed expectations."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from brief import pipeline


FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _load(name):
    return json.loads((FIXTURES / name).read_text())


class TestEndToEnd(unittest.TestCase):
    def setUp(self):
        self.candidates = _load("candidates.json")
        self.context = _load("active_context.json")
        self.expected = _load("seed_expected.json")
        self.result = pipeline.run(
            self.candidates, self.context, brief_date="2026-05-04"
        )

    def test_dedup_collapses_press_into_paper(self):
        # The press release shares a DOI with the SyntheMol-RL paper.
        ids = {c["id"] for c in self.result["candidates_by_id"].values()}
        self.assertIn("synthemol-rl-2026", ids)
        self.assertNotIn("synthemol-rl-mirror-press", ids)
        survivor = self.result["candidates_by_id"]["synthemol-rl-2026"]
        self.assertIn("synthemol-rl-mirror-press", survivor.get("merged_from", []))

    def test_count_matches_expectation(self):
        # 12 input -> 11 after dedup
        self.assertEqual(self.result["candidates_in"], 12)
        self.assertEqual(self.result["candidates_kept"], 11)

    def test_seed_status_expectations(self):
        scored_by_id = {s["signal_id"]: s for s in self.result["scored"]}
        for entry in self.expected["expectations"]:
            sig = scored_by_id.get(entry["id"])
            self.assertIsNotNone(sig, f"signal {entry['id']!r} missing from output")
            if "expected_status" in entry:
                self.assertEqual(
                    sig["editorial_status"], entry["expected_status"],
                    msg=f"id={entry['id']} got status {sig['editorial_status']}"
                )
            if "expected_status_in" in entry:
                self.assertIn(
                    sig["editorial_status"], entry["expected_status_in"],
                    msg=f"id={entry['id']} status {sig['editorial_status']} "
                        f"not in {entry['expected_status_in']}"
                )

    def test_seed_action_expectations(self):
        scored_by_id = {s["signal_id"]: s for s in self.result["scored"]}
        for entry in self.expected["expectations"]:
            sig = scored_by_id[entry["id"]]
            if "expected_action" in entry:
                self.assertEqual(sig["action_label"], entry["expected_action"],
                                 msg=f"id={entry['id']}")
            if "expected_action_in" in entry:
                self.assertIn(sig["action_label"], entry["expected_action_in"],
                              msg=f"id={entry['id']} got {sig['action_label']}")

    def test_synthemol_rl_is_top_signal(self):
        top = self.result["scored"][0]
        self.assertEqual(top["signal_id"], "synthemol-rl-2026")
        self.assertEqual(top["editorial_status"], "core")

    def test_hype_item_discarded(self):
        scored_by_id = {s["signal_id"]: s for s in self.result["scored"]}
        s = scored_by_id["hype-medical-foundation-2026"]
        self.assertEqual(s["editorial_status"], "discarded")
        self.assertGreater(s["hype_penalty"], 0.0)

    def test_no_core_overflow(self):
        from brief.ranker import MAX_CORE_ITEMS
        core = [s for s in self.result["scored"] if s["editorial_status"] == "core"]
        self.assertLessEqual(len(core), MAX_CORE_ITEMS)

    def test_markdown_lists_top_signal_in_one_thing(self):
        md = self.result["markdown"]
        self.assertIn("SyntheMol-RL", md)
        self.assertIn("## 1. The One Thing", md)


if __name__ == "__main__":
    unittest.main()
