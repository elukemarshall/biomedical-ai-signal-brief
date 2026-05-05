"""Tests for anti-dup heuristics."""
from __future__ import annotations

import unittest

from brief.dedup import (
    deduplicate,
    identity_keys,
    title_similarity,
    _norm_doi,
    _norm_arxiv,
    _norm_repo,
)


class TestNormalizers(unittest.TestCase):
    def test_doi_strips_prefix_and_lowers(self):
        self.assertEqual(_norm_doi("https://doi.org/10.1038/Foo"), "10.1038/foo")
        self.assertEqual(_norm_doi("doi:10.1038/foo"), "10.1038/foo")
        self.assertEqual(_norm_doi(None), None)
        self.assertEqual(_norm_doi(""), None)

    def test_arxiv_strips_prefix_and_version(self):
        self.assertEqual(_norm_arxiv("arXiv:2604.01234v3"), "2604.01234")
        self.assertEqual(_norm_arxiv("2604.01234"), "2604.01234")

    def test_repo_canonical(self):
        self.assertEqual(_norm_repo("https://github.com/Foo/Bar"), "foo/bar")
        self.assertEqual(_norm_repo("https://github.com/foo/bar.git"), "foo/bar")
        self.assertEqual(_norm_repo("https://www.github.com/foo/bar/issues/1"), "foo/bar")
        self.assertEqual(_norm_repo("https://gitlab.com/foo/bar"), None)


class TestIdentityKeys(unittest.TestCase):
    def test_keys_collected(self):
        keys = identity_keys({
            "doi": "10.1/X", "arxiv_id": "1234.5678",
            "pmid": 999, "repo_url": "https://github.com/o/r",
        })
        self.assertIn("doi:10.1/x", keys)
        self.assertIn("arxiv:1234.5678", keys)
        self.assertIn("pmid:999", keys)
        self.assertIn("github:o/r", keys)


class TestTitleSimilarity(unittest.TestCase):
    def test_identical_is_one(self):
        self.assertEqual(
            title_similarity("Foo Bar Baz", "foo bar baz"), 1.0
        )

    def test_disjoint_is_zero(self):
        self.assertEqual(
            title_similarity("alpha beta", "gamma delta"), 0.0
        )

    def test_high_overlap_above_threshold(self):
        a = "SyntheMol-RL: synthesis-aware antibiotic discovery via reinforcement learning"
        b = "SyntheMol-RL synthesis-aware antibiotic discovery using reinforcement learning"
        self.assertGreaterEqual(title_similarity(a, b), 0.85)


class TestDeduplicate(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(deduplicate([]), [])

    def test_passthrough_when_no_dups(self):
        items = [
            {"id": "a", "title": "alpha paper", "doi": "10.1/A",
             "source_type": "preprint", "source_links": ["x"], "source_date": "2026-01-01",
             "signal_category": "drug_discovery"},
            {"id": "b", "title": "beta paper", "doi": "10.1/B",
             "source_type": "preprint", "source_links": ["y"], "source_date": "2026-01-02",
             "signal_category": "drug_discovery"},
        ]
        out = deduplicate(items)
        self.assertEqual(len(out), 2)
        self.assertEqual({c["id"] for c in out}, {"a", "b"})

    def test_merge_on_shared_doi(self):
        items = [
            {"id": "paper-A", "title": "Method paper",
             "source_type": "peer_reviewed", "doi": "10.1/SHARED",
             "source_links": ["doi://x"], "source_date": "2026-01-01",
             "signal_category": "drug_discovery"},
            {"id": "press-A", "title": "Press release about Method",
             "source_type": "blog", "doi": "10.1/SHARED",
             "source_links": ["press://y"], "source_date": "2026-01-02",
             "signal_category": "drug_discovery"},
        ]
        out = deduplicate(items)
        self.assertEqual(len(out), 1)
        survivor = out[0]
        # Peer-reviewed should win the merge
        self.assertEqual(survivor["id"], "paper-A")
        self.assertIn("press://y", survivor["source_links"])
        self.assertIn("doi://x", survivor["source_links"])
        self.assertEqual(survivor["merged_from"], ["press-A"])

    def test_merge_on_repo_url(self):
        items = [
            {"id": "repo-1", "title": "Foo project", "repo_url": "https://github.com/Owner/Repo",
             "source_type": "repo", "source_links": ["x"], "source_date": "2026-01-01",
             "signal_category": "infrastructure_shifts"},
            {"id": "repo-2", "title": "Foo project mirror", "repo_url": "https://github.com/owner/repo.git",
             "source_type": "blog", "source_links": ["y"], "source_date": "2026-01-02",
             "signal_category": "infrastructure_shifts"},
        ]
        out = deduplicate(items)
        self.assertEqual(len(out), 1)

    def test_merge_on_title_similarity(self):
        items = [
            {"id": "a", "title": "BioMedRAG-Eval benchmark for biomedical retrieval QA faithfulness",
             "source_type": "preprint", "source_links": ["x"], "source_date": "2026-01-01",
             "signal_category": "scientific_retrieval_agents"},
            {"id": "b", "title": "BioMedRAG-Eval benchmark biomedical retrieval QA faithfulness",
             "source_type": "blog", "source_links": ["y"], "source_date": "2026-01-02",
             "signal_category": "scientific_retrieval_agents"},
        ]
        out = deduplicate(items)
        self.assertEqual(len(out), 1)


if __name__ == "__main__":
    unittest.main()
