"""Unit tests for BulletTailor engine."""

import unittest
from unittest.mock import patch
from resume_forge.core.tailor import BulletTailor
from resume_forge.core.schema import ResumeData, Basics, WorkItem, ProjectItem, OpenSourceItem


class TestOpenSourceRewriteGuard(unittest.TestCase):
    def test_rejects_ownership_raw_ids_and_unsupported_metrics(self):
        from resume_forge.core.tailor import is_safe_open_source_rewrite

        original = "Cut helper daemon idle CPU from 100.5% to ~0.1%."
        self.assertFalse(is_safe_open_source_rewrite(original, "Architected the TetherKit project and cut CPU 200%."))
        self.assertFalse(is_safe_open_source_rewrite(original, "Fixed LIBUSB_ERROR_PIPE stalls in TetherKit."))
        self.assertFalse(is_safe_open_source_rewrite(original, "Cut helper daemon idle CPU by 200%."))
        self.assertTrue(is_safe_open_source_rewrite(original, "Cut helper daemon idle CPU from 100.5% to ~0.1%."))


class TestBulletTailor(unittest.TestCase):

    def setUp(self):
        self.data = ResumeData(
            basics=Basics(name="Candidate"),
            work=[
                WorkItem(
                    name="Startup Inc",
                    position="Junior Dev",
                    highlights=[
                        "Responsible for maintaining legacy Python servers.",
                        "Helped with building React interfaces."
                    ]
                )
            ],
            projects=[
                ProjectItem(
                    name="API Engine",
                    highlights=[
                        "Engineered high-throughput service handling 50,000 requests per second."
                    ]
                )
            ]
        )
        self.tailor = BulletTailor(self.data)

    def test_weak_phrase_replacement(self):
        result = self.tailor.tailor(job_description="Looking for Python and React developers.")
        suggestions = result["suggestions"]
        self.assertGreaterEqual(len(suggestions), 2)

        # First bullet should replace "Responsible for" with "Engineered"
        s0 = suggestions[0]
        self.assertIn("Engineered", s0["improved"])
        self.assertNotIn("Responsible for", s0["improved"])

        # Second bullet should replace "Helped with building" with "Built"
        s1 = suggestions[1]
        self.assertIn("Built", s1["improved"])
        self.assertNotIn("Helped with", s1["improved"])

    def test_already_strong_bullet_with_metric(self):
        result = self.tailor.tailor(job_description="Distributed systems")
        suggestions = result["suggestions"]
        # The project bullet already has "Engineered" + "50,000 requests per second" metric
        proj_suggestions = [s for s in suggestions if s["section"] == "projects"]
        self.assertEqual(len(proj_suggestions), 0)

    def test_apply_improvements(self):
        result = self.tailor.tailor(job_description="Python React")
        suggestions = result["suggestions"]
        self.tailor.apply_improvements(suggestions[:1])

        # Work bullet 0 should now be updated
        self.assertIn("Engineered", self.data.work[0].highlights[0])

    def test_open_source_bullet_enhancement_and_apply(self):
        self.data.open_source.append(
            OpenSourceItem(
                project="GitLab Core",
                role="Contributor",
                highlights=["Worked on Vue components in merge requests."]
            )
        )
        result = self.tailor.tailor(job_description="Vue.js frontend developer")
        os_suggestions = [s for s in result["suggestions"] if s["section"] == "open_source"]
        self.assertEqual(len(os_suggestions), 1)
        self.assertIn("Developed", os_suggestions[0]["improved"])
        self.tailor.apply_improvements(os_suggestions)
        self.assertIn("Developed", self.data.open_source[0].highlights[0])

    def test_missing_metric_guidance_never_persisted(self):
        """Guidance text must stay in `reasons`, not in the rewritten bullet."""
        data = ResumeData(
            basics=Basics(name="Candidate"),
            work=[WorkItem(name="Corp", position="Dev", highlights=["Built an API using Python."])]
        )
        result = BulletTailor(data).tailor(job_description="Python API developer")
        for suggestion in result["suggestions"]:
            self.assertNotIn("[e.g.", suggestion["improved"])
            self.assertNotIn("improving query throughput", suggestion["improved"])

    @patch("resume_forge.core.tailor.urllib.request.urlopen", side_effect=OSError("Connection refused"))
    def test_ollama_provider_falls_back_gracefully(self, _mock_urlopen):
        result = self.tailor.tailor(job_description="Python Linux", provider="ollama")
        self.assertEqual(result["provider"], "rule_based (fallback)")
        self.assertGreaterEqual(len(result["suggestions"]), 2)

    def test_gerund_rewrite_grammar(self):
        data = ResumeData(
            basics=Basics(name="Candidate"),
            work=[WorkItem(name="Corp", position="Dev", highlights=["Helped with building REST APIs and assisted in optimizing queries."])]
        )
        result = BulletTailor(data).tailor(job_description="Python REST API")
        rewritten = result["suggestions"][0]["improved"]
        self.assertTrue(rewritten.startswith("Built REST APIs"), msg=rewritten)
        self.assertNotIn("Accelerated building", rewritten)

    def test_apply_improvements_rejects_negative_bool_and_empty_text(self):
        original = list(self.data.work[0].highlights)
        self.tailor.apply_improvements([
            {"section": "work", "item_index": -1, "bullet_index": 0, "improved": "Bad negative"},
            {"section": "work", "item_index": True, "bullet_index": 0, "improved": "Bad bool"},
            {"section": "work", "item_index": 0, "bullet_index": -1, "improved": "Bad neg bullet"},
            {"section": "work", "item_index": 0, "bullet_index": 0, "improved": "   "},
        ])
        self.assertEqual(self.data.work[0].highlights, original)


if __name__ == "__main__":
    unittest.main()
