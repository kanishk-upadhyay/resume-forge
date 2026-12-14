"""Unit tests for ResumeData schema serialization and round-tripping."""

import unittest
import json
from resume_forge.core.schema import (
    ResumeData, Basics, WorkItem, EducationItem, ProjectItem, SkillItem, OpenSourceItem, Location, Profile
)


class TestResumeSchema(unittest.TestCase):

    def setUp(self):
        self.resume = ResumeData(
            basics=Basics(
                name="Alex Morgan",
                label="Fullstack Systems Engineer",
                email="alex.morgan@example.com",
                phone="+1 (555) 019-2834",
                url="https://alexmorgan.dev/",
                summary="Passionate engineer building high-impact systems.",
                location=Location(city="San Francisco", region="CA", country_code="US"),
                profiles=[
                    Profile(network="GitHub", username="alexmorgan", url="https://github.com/alexmorgan"),
                    Profile(network="GitLab", username="alexmorgan", url="https://gitlab.com/alexmorgan")
                ]
            ),
            work=[
                WorkItem(
                    name="CloudScale Technologies",
                    position="Software Developer Intern",
                    url="https://cloudscale.example.com",
                    start_date="06/2025",
                    end_date="12/2025",
                    location="Remote",
                    highlights=["Engineered React/Flask web applications."]
                )
            ],
            education=[
                EducationItem(
                    institution="University of California, Berkeley",
                    area="San Francisco",
                    study_type="Bachelor of Engineering in Computer Science",
                    start_date="2023",
                    end_date="2027",
                    courses=["Data Structures", "Operating Systems"]
                )
            ],
            projects=[
                ProjectItem(
                    name="Pokédex",
                    description="Offline-first PWA",
                    keywords=["Vanilla JS", "Service Worker"],
                    url="https://pokedex-demo.example.com",
                    highlights=["Levenshtein distance fuzzy search"]
                )
            ],
            skills=[
                SkillItem(name="Languages", keywords=["Python", "C", "Swift", "JavaScript"])
            ],
            open_source=[
                OpenSourceItem(
                    project="GitLab",
                    role="Core Contributor",
                    url="https://gitlab.com/alexmorgan",
                    highlights=["Implemented Vue.js design tokens."]
                )
            ]
        )

    def test_to_dict_and_from_dict_roundtrip(self):
        d = self.resume.to_dict()
        self.assertIsInstance(d, dict)
        self.assertEqual(d["basics"]["name"], "Alex Morgan")
        self.assertEqual(len(d["basics"]["profiles"]), 2)
        self.assertEqual(d["work"][0]["name"], "CloudScale Technologies")
        self.assertEqual(d["education"][0]["courses"], ["Data Structures", "Operating Systems"])

        # Reconstruct
        restored = ResumeData.from_dict(d)
        self.assertEqual(restored.basics.name, self.resume.basics.name)
        self.assertEqual(restored.basics.location.city, "San Francisco")
        self.assertEqual(len(restored.work), 1)
        self.assertEqual(restored.work[0].highlights, ["Engineered React/Flask web applications."])
        self.assertEqual(len(restored.open_source), 1)
        self.assertEqual(restored.open_source[0].project, "GitLab")

    def test_json_serialization(self):
        json_str = self.resume.to_json(indent=2)
        parsed_json = json.loads(json_str)
        self.assertEqual(parsed_json["basics"]["email"], "alex.morgan@example.com")

        restored = ResumeData.from_json(json_str)
        self.assertEqual(restored.basics.email, self.resume.basics.email)
        self.assertEqual(restored.projects[0].keywords, ["Vanilla JS", "Service Worker"])

    def test_resilience_to_missing_and_unknown_fields(self):
        partial_dict = {
            "basics": {
                "name": "Jane Doe",
                "unknown_extra_field": "ignore_me"
            },
            "work": [
                {"name": "Tech Corp", "position": "Senior Dev", "unexpected_attr": 42}
            ],
            "random_top_level": "should_not_crash"
        }
        # Should parse gracefully without raising KeyError or TypeError
        obj = ResumeData.from_dict(partial_dict)
        self.assertEqual(obj.basics.name, "Jane Doe")
        self.assertEqual(obj.basics.email, "")
        self.assertEqual(len(obj.work), 1)
        self.assertEqual(obj.work[0].name, "Tech Corp")

    def test_json_schema_and_typst_renderer(self):
        import dataclasses
        from resume_forge.core.typst_renderer import TypstRenderer, escape_typst_string

        schema = ResumeData.json_schema()
        self.assertEqual(schema["title"], "ResumeData")
        self.assertIn("basics", schema["required"])
        for f in dataclasses.fields(ResumeData):
            self.assertIn(f.name, schema["properties"])

        # Every nested item dataclass field must match json_schema() properties
        from resume_forge.core.schema import WorkItem, EducationItem, OpenSourceItem, ProjectItem, SkillItem
        self.assertEqual(set(schema["properties"]["work"]["items"]["properties"]), {f.name for f in dataclasses.fields(WorkItem)})
        self.assertEqual(set(schema["properties"]["education"]["items"]["properties"]), {f.name for f in dataclasses.fields(EducationItem)})
        self.assertEqual(set(schema["properties"]["open_source"]["items"]["properties"]), {f.name for f in dataclasses.fields(OpenSourceItem)})
        self.assertEqual(set(schema["properties"]["projects"]["items"]["properties"]), {f.name for f in dataclasses.fields(ProjectItem)})
        self.assertEqual(set(schema["properties"]["skills"]["items"]["properties"]), {f.name for f in dataclasses.fields(SkillItem)})

        obj = ResumeData.from_dict({
            "basics": {
                "name": "Alex Morgan",
                "email": 'alex+test@example.com',
                "phone": "+1 555-019-2834",
                "profiles": [
                    {"network": "Web", "url": 'https://site.com/a#sec?x=1&y=2'},
                    {"network": "Inject", "url": 'https://evil.test/"); #panic("x'},
                ],
            },
            "work": [{"name": "Acme #1", "position": "SWE Intern", "highlights": ["Cut p99 by 40% ($100k saved)"]}],
            "open_source": [{"project": "GitLab Core", "role": "Contributor", "highlights": ["Fixed UI tokens"]}],
            "skills": [{"name": "Languages", "keywords": ["Python", "C++"]}],
        })
        typ_src = TypstRenderer(obj).to_typst()
        self.assertIn("Alex Morgan", typ_src)
        self.assertIn("Acme \\#1", typ_src)
        self.assertIn("GitLab Core", typ_src)
        self.assertIn("\\$100k", typ_src)
        self.assertIn('#link("https://site.com/a#sec?x=1&y=2")', typ_src)
        self.assertIn(escape_typst_string('https://evil.test/"); #panic("x'), typ_src)
        self.assertNotIn('"); #panic("x")', typ_src)


if __name__ == "__main__":
    unittest.main()
