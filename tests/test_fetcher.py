"""Unit tests for JobDescriptionFetcher and HTML cleaning."""

import unittest
from unittest.mock import patch, MagicMock
from pathlib import Path
import tempfile

from resume_forge.core.fetcher import (
    fetch_job_description, clean_html_to_text, fetch_lever_job, fetch_greenhouse_job,
    parse_deadline_value, extract_deadline_from_html, fetch_job_deadline,
)


class TestJobDescriptionFetcher(unittest.TestCase):

    def test_fetch_raw_string(self):
        text = "Looking for Senior Distributed Systems Engineer with Go and Linux."
        res = fetch_job_description(text)
        self.assertEqual(res, text)

    def test_fetch_local_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("Role: Backend Engineer\nRequirements: Python, C++")
            p = f.name
        res = fetch_job_description(p)
        self.assertIn("Backend Engineer", res)
        self.assertIn("Python, C++", res)

    def test_clean_html_to_text(self):
        html = """
        <html>
            <head><title>Job</title><script>alert('xss');</script></head>
            <body>
                <nav><a href="/">Home</a></nav>
                <h1>Software Engineer</h1>
                <p>We are hiring a <strong>Systems Engineer</strong>.</p>
                <ul>
                    <li>5+ years with Linux</li>
                    <li>Experience with C and Rust</li>
                </ul>
                <footer>Copyright 2026</footer>
            </body>
        </html>
        """
        cleaned = clean_html_to_text(html)
        self.assertNotIn("alert", cleaned)
        self.assertNotIn("Home", cleaned)
        self.assertNotIn("Copyright 2026", cleaned)
        self.assertIn("Software Engineer", cleaned)
        self.assertIn("5+ years with Linux", cleaned)
        self.assertIn("Experience with C and Rust", cleaned)

    @patch("resume_forge.core.fetcher.urllib.request.urlopen")
    def test_lever_api_mock(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"text": "Distributed Systems Engineer", "descriptionPlain": "Build large scale infra", "lists": [{"text": "Requirements", "content": "Linux, Kubernetes"}]}'
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        res = fetch_lever_job("https://jobs.lever.co/stripe/abc-123")
        self.assertIsNotNone(res)
        self.assertIn("Distributed Systems Engineer", res)
        self.assertIn("Linux, Kubernetes", res)

    @patch("resume_forge.core.fetcher.urllib.request.urlopen")
    def test_greenhouse_api_mock(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"title": "Kernel Engineer", "content": "<p>Deep familiarity with eBPF, TCP/IP, and kernel modules.</p>"}'
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        res = fetch_greenhouse_job("https://boards.greenhouse.io/canonical/jobs/456789")
        self.assertIsNotNone(res)
        self.assertIn("Kernel Engineer", res)
        self.assertIn("eBPF", res)

    @patch("resume_forge.core.fetcher._open_url")
    def test_generic_url_mock(self, mock_open_url):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'<html><body><h1>Platform Engineer</h1><p>Kubernetes and Go</p></body></html>'
        mock_resp.geturl.return_value = "https://careers.google.com/jobs/123"
        mock_resp.__enter__.return_value = mock_resp
        mock_open_url.return_value = mock_resp

        res = fetch_job_description("https://careers.google.com/jobs/123")
        self.assertIn("Platform Engineer", res)
        self.assertIn("Kubernetes and Go", res)

    def test_empty_input_returns_empty_string(self):
        self.assertEqual(fetch_job_description(""), "")
        self.assertEqual(fetch_job_description("   \n  "), "")

    def test_parse_deadline_value_formats(self):
        self.assertEqual(parse_deadline_value("2026-10-15T07:00:00.000Z"), "2026-10-15")
        self.assertEqual(parse_deadline_value("October 15, 2026"), "2026-10-15")
        self.assertEqual(parse_deadline_value("Oct 15, 2026"), "2026-10-15")
        self.assertEqual(parse_deadline_value("15 October 2026"), "2026-10-15")
        self.assertEqual(parse_deadline_value("15th Oct 2026"), "2026-10-15")
        self.assertIsNone(parse_deadline_value("rolling basis"))
        self.assertIsNone(parse_deadline_value(""))
        self.assertIsNone(parse_deadline_value("2026-13-45"))

    def test_extract_deadline_from_ashby_markup(self):
        html = (
            '<script>window.__APOLLO_STATE__={"x":'
            '{"applicationDeadline":"2026-10-15T07:00:00.000Z"}}</script>'
        )
        self.assertEqual(extract_deadline_from_html(html), "2026-10-15")
        self.assertIsNone(extract_deadline_from_html('"applicationDeadline":null'))

    def test_extract_deadline_from_json_ld(self):
        html = (
            '<script type="application/ld+json">'
            '{"@type":"JobPosting","validThrough":"2026-11-01"}</script>'
        )
        self.assertEqual(extract_deadline_from_html(html), "2026-11-01")

    def test_extract_deadline_from_visible_text(self):
        self.assertEqual(
            extract_deadline_from_html("<p>Applications close on October 15, 2026.</p>"),
            "2026-10-15",
        )
        self.assertEqual(
            extract_deadline_from_html("<p>Apply by 15 October 2026</p>"),
            "2026-10-15",
        )
        self.assertIsNone(
            extract_deadline_from_html("<p>Applications are reviewed on a rolling basis.</p>")
        )

    @patch("resume_forge.core.fetcher._validate_public_url")
    @patch("resume_forge.core.fetcher._open_url")
    def test_fetch_job_deadline_reads_posting_page(self, mock_open_url, _mock_validate):
        body = b'<html><script>{"applicationDeadline":"2026-10-15T07:00:00.000Z"}</script></html>'
        mock_resp = MagicMock()
        mock_resp.read.return_value = body
        mock_resp.headers = {}
        mock_resp.geturl.return_value = "https://jobs.ashbyhq.com/acme/abc-123"
        mock_resp.__enter__.return_value = mock_resp
        mock_open_url.return_value = mock_resp

        self.assertEqual(
            fetch_job_deadline("https://jobs.ashbyhq.com/acme/abc-123"), "2026-10-15"
        )

    def test_fetch_job_deadline_rejects_non_http(self):
        self.assertIsNone(fetch_job_deadline("file:///etc/passwd"))
        self.assertIsNone(fetch_job_deadline(""))

    @patch("resume_forge.core.fetcher._validate_public_url")
    @patch("resume_forge.core.fetcher._get_json")
    def test_fetch_job_deadline_uses_greenhouse_api(self, mock_get_json, _mock_validate):
        mock_get_json.return_value = {"application_deadline": "2026-10-15T07:00:00.000Z"}
        self.assertEqual(
            fetch_job_deadline("https://boards.greenhouse.io/acme/jobs/42"), "2026-10-15"
        )

    @patch("resume_forge.core.fetcher.urllib.request.urlopen")
    def test_modern_greenhouse_job_boards_domain(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"title": "Systems Intern", "content": "<p>C++ and POSIX threads.</p>"}'
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        res = fetch_greenhouse_job("https://job-boards.greenhouse.io/figma/jobs/6143238004")
        self.assertIsNotNone(res)
        self.assertIn("Systems Intern", res)
        self.assertIn("POSIX", res)

    @patch("resume_forge.core.fetcher._open_url", side_effect=OSError("DNS failed"))
    def test_unreachable_url_raises_runtime_error(self, _mock_open_url):
        with self.assertRaises(RuntimeError):
            fetch_job_description("https://nonexistent.invalid/job")

    def test_ssrf_private_and_loopback_targets_blocked(self):
        """Generic URL fetching must not reach localhost or private ranges."""
        blocked = [
            "http://127.0.0.1:8080/admin",
            "http://localhost/admin",
            "http://169.254.169.254/latest/meta-data",
            "http://[::1]/admin",
            "http://10.0.0.1/internal",
            "http://192.168.1.1/router",
        ]
        for url in blocked:
            with self.subTest(url=url):
                with self.assertRaises(RuntimeError):
                    fetch_job_description(url)

    def test_redirect_to_private_address_is_rejected(self):
        """A public URL redirecting to a private range must not be followed."""
        from resume_forge.core.fetcher import _PublicOnlyRedirectHandler
        handler = _PublicOnlyRedirectHandler()
        with self.assertRaises(ValueError):
            handler.redirect_request(
                None, None, 302, "Found", {}, "http://127.0.0.1/secret"
            )


if __name__ == "__main__":
    unittest.main()
