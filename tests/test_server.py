"""Unit tests for the ResumeForge local Web Studio request handler (in-memory, no socket required)."""

import unittest
import json
from io import BytesIO
from unittest.mock import MagicMock, patch
from pathlib import Path

from resume_forge.web.server import StudioRequestHandler


class DummyStudioHandler(StudioRequestHandler):
    """Subclass that bypasses TCP socket init for pure in-memory testing."""

    def __init__(self):
        self.rfile = BytesIO()
        self.wfile = BytesIO()
        self.headers = {}
        self.path = ""
        self._response_status = None
        self._response_headers = {}

    def send_response(self, code, message=None):
        self._response_status = code

    def send_header(self, keyword, value):
        self._response_headers[keyword] = value

    def end_headers(self):
        pass

    def send_error(self, code, message=None, explain=None):
        self._response_status = code
        self.wfile.write(json.dumps({"error": message or "Error"}).encode("utf-8"))


class TestStudioServer(unittest.TestCase):

    def test_get_sample_endpoint(self):
        handler = DummyStudioHandler()
        handler.path = "/api/sample"
        handler.do_GET()

        self.assertEqual(handler._response_status, 200)
        resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertIn("latex", resp_data)
        self.assertIn("resume", resp_data)
        self.assertEqual(resp_data["resume"]["basics"]["name"], "Alex Morgan")
        self.assertEqual(resp_data["resume"]["basics"]["email"], "alex.morgan@example.com")
        self.assertNotIn("gmail.com", resp_data["latex"])
        self.assertNotIn("kanishk", resp_data["latex"].lower())

    def test_cors_restricted_to_localhost(self):
        # Localhost origin allowed
        h_local = DummyStudioHandler()
        h_local.headers = {"Origin": "http://localhost:8080"}
        h_local.path = "/api/templates"
        h_local.do_GET()
        self.assertEqual(h_local._response_status, 200)
        self.assertEqual(h_local._response_headers.get("Access-Control-Allow-Origin"), "http://localhost:8080")

        # External origin must not receive ACAO header
        h_evil = DummyStudioHandler()
        h_evil.headers = {"Origin": "https://evil.example"}
        h_evil.path = "/api/templates"
        h_evil.do_GET()
        self.assertEqual(h_evil._response_status, 200)
        self.assertNotIn("Access-Control-Allow-Origin", h_evil._response_headers)

        # Preflight from external origin rejected
        h_opt = DummyStudioHandler()
        h_opt.headers = {"Origin": "https://evil.example"}
        h_opt.path = "/api/parse"
        h_opt.do_OPTIONS()
        self.assertEqual(h_opt._response_status, 403)

    def test_run_server_binds_loopback(self):
        import resume_forge.web.server as srv
        mock_httpd = MagicMock()
        mock_httpd.__enter__.return_value = mock_httpd
        mock_httpd.serve_forever.side_effect = KeyboardInterrupt()
        with patch("http.server.ThreadingHTTPServer", return_value=mock_httpd) as mock_tcp:
            srv.run_server(port=8765, open_browser=False)
            mock_tcp.assert_called_once_with(("127.0.0.1", 8765), srv.StudioRequestHandler)

    def test_post_parse_endpoint(self):
        sample_tex = r"""
        \documentclass{article}
        \begin{document}
        \textbf{\Huge John Doe} \\
        john@example.com
        \section{Experience}
        \resumeSubheading{Software Engineer}{2024}{Tech Corp}{San Francisco}
        \resumeItemListStart
        \resumeItem{Built cloud services}
        \resumeItemListEnd
        \end{document}
        """
        payload = json.dumps({"latex": sample_tex}).encode("utf-8")
        handler = DummyStudioHandler()
        handler.path = "/api/parse"
        handler.headers = {"Content-Length": str(len(payload))}
        handler.rfile = BytesIO(payload)

        handler.do_POST()

        self.assertEqual(handler._response_status, 200)
        resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertEqual(resp_data["resume"]["basics"]["name"], "John Doe")
        self.assertEqual(resp_data["resume"]["basics"]["email"], "john@example.com")
        self.assertEqual(len(resp_data["resume"]["work"]), 1)

    def test_post_generate_tex_endpoint(self):
        resume_obj = {
            "basics": {"name": "Alice Smith", "email": "alice@example.com"},
            "work": [{"name": "Innovate Co", "position": "Lead Architect", "highlights": ["Designed architecture"]}]
        }
        payload = json.dumps({"resume": resume_obj}).encode("utf-8")
        handler = DummyStudioHandler()
        handler.path = "/api/generate-tex"
        handler.headers = {"Content-Length": str(len(payload))}
        handler.rfile = BytesIO(payload)

        handler.do_POST()

        self.assertEqual(handler._response_status, 200)
        resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertIn(r"\begin{document}", resp_data["latex"])
        self.assertIn("Alice Smith", resp_data["latex"])

    def test_post_audit_endpoint(self):
        resume_obj = {
            "basics": {"name": "Bob Taylor", "email": "bob@example.com", "phone": "1234567890"},
            "work": [{"name": "Acme", "position": "Engineer", "highlights": ["Engineered distributed cache reducing latency by 40%"]}],
            "skills": [{"name": "Languages", "keywords": ["Go", "Python"]}]
        }
        payload = json.dumps({"resume": resume_obj, "job_description": "Go engineer needed"}).encode("utf-8")
        handler = DummyStudioHandler()
        handler.path = "/api/audit"
        handler.headers = {"Content-Length": str(len(payload))}
        handler.rfile = BytesIO(payload)

        handler.do_POST()

        self.assertEqual(handler._response_status, 200)
        resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertLessEqual(resp_data["score"], 70)
        self.assertIn("go", [k.lower() for k in resp_data["matched_keywords"]])
        self.assertIn("go", [k.lower() for k in resp_data.get("unverified_matched_keywords", [])])

    def test_post_compile_pdf_endpoint(self):
        import tempfile
        import resume_forge.web.server as srv
        resume_obj = {
            "basics": {"name": "Carol Danvers", "email": "carol@example.com"},
            "work": [{"name": "Starforce", "position": "Pilot", "highlights": ["Led flight operations"]}],
            "education": [{"institution": "Air Force Academy", "study_type": "B.S."}],
            "skills": [{"name": "Abilities", "keywords": ["Flight", "Navigation"]}]
        }
        payload = json.dumps({
            "resume": resume_obj,
            "paper_size": "a4",
            "font_size": 9.5,
            "line_height": 1.2,
            "margin": 0.4
        }).encode("utf-8")
        handler = DummyStudioHandler()
        handler.path = "/api/compile-pdf"
        handler.headers = {"Content-Length": str(len(payload))}
        handler.rfile = BytesIO(payload)

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(srv, "STATIC_DIR", Path(tmpdir)):
                handler.do_POST()
                self.assertTrue((Path(tmpdir) / "latest_resume.pdf").exists())

        self.assertEqual(handler._response_status, 200)
        resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertTrue(resp_data["success"])
        self.assertIn("pdf_url", resp_data)

    def test_post_compile_cover_letter_pdf_endpoint(self):
        import tempfile
        import resume_forge.web.server as srv
        resume_obj = {
            "basics": {"name": "Carol Danvers", "email": "carol@example.com"},
            "work": [{"name": "Starforce", "position": "Pilot", "highlights": ["Led flight operations"]}]
        }
        payload = json.dumps({
            "resume": resume_obj,
            "doc_type": "cover_letter",
            "company": "Avengers",
            "role": "Cosmic Defender",
            "template": "harvard"
        }).encode("utf-8")
        handler = DummyStudioHandler()
        handler.path = "/api/compile-pdf"
        handler.headers = {"Content-Length": str(len(payload))}
        handler.rfile = BytesIO(payload)

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(srv, "STATIC_DIR", Path(tmpdir)):
                handler.do_POST()
                self.assertTrue((Path(tmpdir) / "latest_resume.pdf").exists())

        self.assertEqual(handler._response_status, 200)
        resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertTrue(resp_data["success"])
        self.assertIn("pdf_url", resp_data)

    def test_post_parse_json_direct(self):
        """Verify server /api/parse handles raw JSON resume payload seamlessly."""
        json_resume = {
            "basics": {"name": "Grace Hopper", "email": "hopper@navy.mil"},
            "work": [{"name": "US Navy", "position": "Rear Admiral", "startDate": "1943", "endDate": "1986", "highlights": ["Pioneered compilers"]}]
        }
        payload = json.dumps({"raw": json.dumps(json_resume)}).encode("utf-8")
        handler = DummyStudioHandler()
        handler.path = "/api/parse"
        handler.headers = {"Content-Length": str(len(payload))}
        handler.rfile = BytesIO(payload)

        handler.do_POST()

        self.assertEqual(handler._response_status, 200)
        resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertEqual(resp_data["resume"]["basics"]["name"], "Grace Hopper")
        self.assertEqual(len(resp_data["resume"]["work"]), 1)
        self.assertEqual(resp_data["resume"]["work"][0]["start_date"], "1943")

    def test_get_templates_endpoint(self):
        handler = DummyStudioHandler()
        handler.path = "/api/templates"
        handler.do_GET()

        self.assertEqual(handler._response_status, 200)
        resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertIn("templates", resp_data)
        tmpl_names = [t["name"] for t in resp_data["templates"]]
        self.assertIn("harvard", tmpl_names)
        self.assertIn("jakes", tmpl_names)
        self.assertIn("minimalist", tmpl_names)
        self.assertIn("quant", tmpl_names)
        self.assertIn("awesome", tmpl_names)
        self.assertIn("academic", tmpl_names)

    def test_get_sample_harvard_endpoint(self):
        handler = DummyStudioHandler()
        handler.path = "/api/sample?template=harvard"
        handler.do_GET()

        self.assertEqual(handler._response_status, 200)
        resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertIn("latex", resp_data)
        self.assertIn("harvard", resp_data["latex"].lower())

    def test_fetch_jd_endpoint(self):
        handler = DummyStudioHandler()
        handler.path = "/api/fetch-jd"
        payload = json.dumps({"url": "Seeking fullstack engineer with React and Python."}).encode("utf-8")
        handler.rfile = BytesIO(payload)
        handler.headers = {"Content-Length": str(len(payload))}
        handler.do_POST()

        self.assertEqual(handler._response_status, 200)
        resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertIn("text", resp_data)
        self.assertIn("React and Python", resp_data["text"])

    def test_cover_letter_endpoint(self):
        handler = DummyStudioHandler()
        handler.path = "/api/cover-letter"
        payload = json.dumps({
            "resume": {
                "basics": {"name": "Grace Hopper", "email": "grace@usnavy.mil"},
                "work": [{"name": "US Navy", "position": "Rear Admiral", "highlights": ["Pioneered COBOL compiler"]}]
            },
            "company": "DARPA",
            "role": "Chief Scientist",
            "template": "harvard"
        }).encode("utf-8")
        handler.rfile = BytesIO(payload)
        handler.headers = {"Content-Length": str(len(payload))}
        handler.do_POST()

        self.assertEqual(handler._response_status, 200)
        resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertIn("latex", resp_data)
        self.assertIn("Grace Hopper", resp_data["latex"])
        self.assertIn("DARPA", resp_data["latex"])

    def test_diff_endpoint(self):
        handler = DummyStudioHandler()
        handler.path = "/api/diff"
        payload = json.dumps({
            "old_resume": {"basics": {"name": "Grace Hopper", "email": "old@navy.mil"}},
            "new_resume": {"basics": {"name": "Grace Hopper", "email": "new@navy.mil"}}
        }).encode("utf-8")
        handler.rfile = BytesIO(payload)
        handler.headers = {"Content-Length": str(len(payload))}
        handler.do_POST()

        self.assertEqual(handler._response_status, 200)
        resp_data = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertIn("basics_changed", resp_data)
        self.assertIn("email", resp_data["basics_changed"])

    def test_cross_origin_post_rejected(self):
        handler = DummyStudioHandler()
        handler.path = "/api/parse"
        payload = b"{}"
        handler.rfile = BytesIO(payload)
        handler.headers = {
            "Content-Length": str(len(payload)),
            "Origin": "https://evil.example",
        }
        handler.do_POST()
        self.assertEqual(handler._response_status, 403)

    def test_oversized_post_body_rejected(self):
        import resume_forge.web.server as srv
        handler = DummyStudioHandler()
        handler.path = "/api/parse"
        handler.rfile = BytesIO(b"")
        handler.headers = {"Content-Length": str(srv.MAX_BODY_BYTES + 1)}
        handler.do_POST()
        self.assertEqual(handler._response_status, 413)

    def test_404_not_found(self):
        h_404 = DummyStudioHandler()
        h_404.path = "/api/nonexistent_endpoint"
        h_404.do_POST()
        self.assertEqual(h_404._response_status, 404)
        err = json.loads(h_404.wfile.getvalue().decode("utf-8"))
        self.assertIn("error", err)

        h_get_404 = DummyStudioHandler()
        h_get_404.path = "/api/nonexistent_endpoint"
        h_get_404.do_GET()
        self.assertEqual(h_get_404._response_status, 404)
        self.assertIn("error", json.loads(h_get_404.wfile.getvalue().decode("utf-8")))

    def test_error_responses_always_return_json(self):
        handler = DummyStudioHandler()
        handler.path = "/api/parse"
        handler.rfile = BytesIO(b"")
        handler.headers = {"Content-Length": "-5"}
        handler.do_POST()
        self.assertEqual(handler._response_status, 400)
        self.assertEqual(handler._response_headers.get("Content-Type"), "application/json; charset=utf-8")
        err = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertIn("error", err)


if __name__ == "__main__":
    unittest.main()
