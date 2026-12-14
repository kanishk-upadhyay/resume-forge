"""Unit tests for ATSAnalyzer."""

import unittest
from resume_forge.core.ats import ATSAnalyzer, match_tech_token
from resume_forge.core.schema import ResumeData, Basics, WorkItem, EducationItem, SkillItem, ProjectItem, OpenSourceItem


class TestATSAnalyzer(unittest.TestCase):

    def setUp(self):
        self.data = ResumeData(
            basics=Basics(
                name="Alex Morgan",
                email="alex@example.com",
                phone="+1 (555) 019-2834"
            ),
            work=[
                WorkItem(
                    name="CloudScale Technologies",
                    position="Software Developer Intern",
                    start_date="06/2025",
                    end_date="12/2025",
                    highlights=[
                        "Engineered full-stack responsive web applications utilizing React and Redux.",
                        "Optimized queries with SQLAlchemy and MySQL, reducing API response times by 35%."
                    ]
                )
            ],
            education=[
                EducationItem(
                    institution="University of California, Berkeley",
                    study_type="Bachelor of Engineering in Computer Science",
                    start_date="2023",
                    end_date="2027"
                )
            ],
            skills=[
                SkillItem(name="Languages", keywords=["Python", "C", "JavaScript"]),
                SkillItem(name="Frameworks", keywords=["React", "Flask", "Vue.js"])
            ]
        )
        self.analyzer = ATSAnalyzer(self.data)

    def test_basic_audit_score(self):
        report = self.analyzer.analyze()
        self.assertGreaterEqual(report["score"], 80)
        self.assertIn("strengths", report)
        self.assertIn("suggestions", report)
        self.assertIn("page_budget_percent", report)

    def test_empty_resume_penalties(self):
        empty_data = ResumeData()
        analyzer = ATSAnalyzer(empty_data)
        report = analyzer.analyze()
        self.assertLess(report["score"], 60)
        self.assertTrue(any("name" in s.lower() for s in report["suggestions"]))
        self.assertTrue(any("email" in s.lower() for s in report["suggestions"]))
        self.assertTrue(any("phone" in s.lower() for s in report["suggestions"]))

    def test_quantifiable_metrics_detection(self):
        report = self.analyzer.analyze()
        # "reducing API response times by 35%" contains metric
        self.assertTrue(any("quantifiable impact metrics" in s for s in report["strengths"]))

    def test_action_verbs_detection(self):
        report = self.analyzer.analyze()
        # "Engineered" and "Optimized" are strong action verbs
        self.assertTrue(any("action verbs" in s for s in report["strengths"]))

    def test_job_description_keyword_matching(self):
        jd = "Seeking a Software Developer with experience in Python, React, Flask, and Docker for scalable services."
        report = self.analyzer.analyze(job_description=jd)
        matched = [k.lower() for k in report["matched_keywords"]]
        self.assertIn("python", matched)
        self.assertIn("react", matched)
        self.assertIn("flask", matched)
        
        # Stop words like "with", "and", "for" should NOT be counted as target keywords
        self.assertNotIn("with", matched)
        self.assertNotIn("and", matched)
        self.assertNotIn("for", matched)


    def test_advanced_metrics_and_verbs(self):
        adv_data = ResumeData(
            basics=Basics(name="Developer", email="dev@example.com", phone="1234567890"),
            work=[
                WorkItem(
                    name="Infra Corp",
                    position="Systems Engineer",
                    highlights=[
                        "Benchmarked IPC latency down to O(1) complexity across 16 cores.",
                        "Refactored microservices to guarantee zero downtime and 0 memory leaks across 50+ daemons.",
                        "Merged 30+ MRs to streamline CI pipelines achieving a 3x speedup."
                    ]
                )
            ]
        )
        report = ATSAnalyzer(adv_data).analyze()
        self.assertTrue(any("quantifiable impact metrics" in s for s in report["strengths"]))
        self.assertTrue(any("action verbs" in s for s in report["strengths"]))
        self.assertEqual(report["cliches_detected"], [])

    def test_tailwind_aliases_resolve_to_same_canonical_skill(self):
        from resume_forge.core.ats import CANONICAL_TECH_ONTOLOGY

        for alias in ("tailwind", "tailwind css", "tailwindcss", "tailwind-css"):
            self.assertEqual(CANONICAL_TECH_ONTOLOGY[alias], "Tailwind CSS")

    def test_special_tech_token_boundaries(self):
        text = "built kernel drivers in c++, c++23, c, node.js, and vue.js with ci/cd"
        self.assertTrue(match_tech_token("c++", text))
        self.assertTrue(match_tech_token("c++23", text))
        self.assertTrue(match_tech_token("c", text))
        self.assertTrue(match_tech_token("node.js", text))
        self.assertTrue(match_tech_token("vue.js", text))
        # Ensure "c" does NOT falsely match inside CSS or CI/CD alone, and "go" does not match "google"
        self.assertFalse(match_tech_token("c", "styled with css and ci/cd only"))
        self.assertFalse(match_tech_token("go", "worked at google cloud"))
        self.assertFalse(match_tech_token("c++", "experienced in c programming"))

    def test_four_pillars_and_page_overflow_penalty(self):
        # Construct an overflowing resume (> 52 estimated lines) with AI cliches
        bloated = ResumeData(
            basics=Basics(name="Dev", email="dev@example.com", phone="123456"),
            work=[
                WorkItem(
                    name=f"Company {i}",
                    position="Engineer",
                    highlights=[
                        "Spearheaded leveraged dynamic systems with Python and Linux.",
                        "Built microservices and REST APIs."
                    ] * 3,
                )
                for i in range(6)
            ],
            skills=[SkillItem(name="Tech", keywords=["Python", "Linux", "Docker"])]
        )
        jd = "Python, Linux, Docker, Kubernetes, Rust systems engineer"
        report = ATSAnalyzer(bloated).analyze(job_description=jd)

        self.assertIn("pillars", report)
        pillars = report["pillars"]
        self.assertEqual(set(pillars.keys()), {"core_tech", "domain_relevance", "impact_metrics", "page_budget"})
        self.assertGreater(report["page_budget_percent"], 105)
        self.assertLess(pillars["page_budget"], 100)
        self.assertIn("spearheaded", report["cliches_detected"])
        self.assertIn("leveraged", report["cliches_detected"])
        self.assertIn("Kubernetes", report["missing_keywords"])
        self.assertIn("Python", report["matched_keywords"])

    def test_evidence_match_outweighs_skills_only_match(self):
        skill_only = ResumeData(
            basics=Basics(name="Alex", email="alex@example.com", phone="123"),
            skills=[SkillItem(name="Languages", keywords=["Python", "Docker"])],
        )
        evidence = ResumeData(
            basics=Basics(name="Alex", email="alex@example.com", phone="123"),
            work=[WorkItem(name="CloudScale", position="Engineer", highlights=["Built Python services with Docker."])],
            skills=[SkillItem(name="Languages", keywords=["Python", "Docker"])],
        )
        jd = "Requirements: Python and Docker systems engineer."
        skill_report = ATSAnalyzer(skill_only).analyze(job_description=jd)
        evidence_report = ATSAnalyzer(evidence).analyze(job_description=jd)
        skill_score = skill_report["pillars"]["core_tech"]
        evidence_score = evidence_report["pillars"]["core_tech"]
        self.assertGreaterEqual(evidence_score, skill_score)
        self.assertEqual(evidence_report["pillars"]["core_tech"], 100)
        self.assertIn("Python", evidence_report["matched_keywords"])
        self.assertIn("Docker", evidence_report["matched_keywords"])

    def test_project_tags_and_open_source_context_count_toward_match(self):
        """Visible project/OSS metadata must be scored, not only bullet prose.

        Otherwise pinning a repo (importance) changes which projects are printed
        but cannot change the ATS result, because the score ignores their tags.
        """
        data = ResumeData(
            basics=Basics(name="Alex Morgan", email="alex@example.com", phone="123"),
            skills=[SkillItem(name="Languages", keywords=["Python"])],
            projects=[
                ProjectItem(
                    name="Data Mesh",
                    description="Internal analytics platform",
                    keywords=["Kubernetes", "Docker"],
                    highlights=["Built a data platform."],
                )
            ],
            open_source=[
                OpenSourceItem(
                    project="TetherKit",
                    role="Upstream Contributor",
                    highlights=["Opened upstream pull requests."],
                )
            ],
        )
        report = ATSAnalyzer(data).analyze(
            job_description="Requirements: Kubernetes and Docker for the platform team."
        )
        matched = [k.lower() for k in report["matched_keywords"]]
        self.assertIn("kubernetes", matched)
        self.assertIn("docker", matched)

    def test_no_job_description_does_not_claim_technical_alignment(self):
        """Without a JD, alignment pillars are un-evaluated rather than perfect."""
        report = ATSAnalyzer(self.data).analyze()
        self.assertEqual(report["matched_keywords"], [])
        self.assertFalse(report["jd_evaluated"])
        self.assertFalse(
            any("technical alignment" in s.lower() for s in report["strengths"]),
            report["strengths"],
        )

    def test_ats_type_hints_resolve_at_runtime(self):
        import typing
        hints = typing.get_type_hints(ATSAnalyzer._split_jd_sections)
        self.assertIn("return", hints)

    def test_usbc_no_false_positive_and_unverified_skills_and_midlist_plus(self):
        from resume_forge.core.schema import Basics, SkillItem, WorkItem

        data = ResumeData(
            basics=Basics(name="Alex Morgan", email="alex@example.com"),
            work=[WorkItem(name="Corp", position="Eng", highlights=["Built USB-C telemetry firmware in Python."])],
            skills=[SkillItem(name="Infra", keywords=["Docker", "Kubernetes"])],
        )
        jd = """
        Requirements:
        - Strong Python and C programming skills
        - Plus experience with Docker and Terraform
        Preferred Qualifications:
        - Rust systems knowledge
        """
        report = ATSAnalyzer(data).analyze(job_description=jd)
        # USB-C must NOT satisfy "C"
        self.assertIn("C", report["required_missing"])
        # "- Plus experience..." is a long bullet under Requirements, not a section flip
        self.assertIn("Terraform", report["required_missing"])
        self.assertIn("Rust", report["preferred_missing"])
        # Docker is only in skills section, not bullets -> unverified_matched_keywords
        self.assertIn("Docker", report["unverified_matched_keywords"])

    def test_required_vs_preferred_weighting_and_pure_tfidf_similarity(self):
        jd_missing_req = """
        Requirements:
        - Strong Kubernetes and Terraform production experience
        Preferred Qualifications:
        - Python scripting
        """
        jd_missing_pref = """
        Requirements:
        - Strong Python and PostgreSQL experience
        Preferred Qualifications:
        - Kubernetes and Terraform
        """
        r_req = ATSAnalyzer(self.data).analyze(job_description=jd_missing_req)
        r_pref = ATSAnalyzer(self.data).analyze(job_description=jd_missing_pref)

        self.assertIn("Kubernetes", r_req["required_missing"])
        self.assertIn("Kubernetes", r_pref["preferred_missing"])
        self.assertGreater(r_pref["pillars"]["core_tech"], r_req["pillars"]["core_tech"])
        self.assertIn("semantic_similarity_percent", r_pref)
        self.assertGreaterEqual(r_pref["semantic_similarity_percent"], 0)


if __name__ == "__main__":
    unittest.main()
