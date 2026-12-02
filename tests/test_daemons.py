"""Comprehensive unit & integration tests for ResumeForge Studio daemons & pipelines.

Tests cover:
- ledger.py (SQLite WAL ledger, schema, deadlines, custom keywords, state transitions)
- thunderbird_hook.py (MIME decoding, SimpleLogin reverse-alias extraction, mbox scanning & cache)
- github_scanner.py (live GitLab API fetch, verified offline fallback, original vs fork separation)
- tracker.py (ATS match, structural AST diff preview, auto-tailor, HTTP REST handler)
- telegram_bridge.py (URL scraping, slash commands, ATS tailoring pipeline integration)
- scout.py (recruiter mailto without speculative recipient addresses)

All tests use temporary isolated directories and mocked network calls so production
~/.config/resume-forge/applications.db and live daemon state are never modified.
Tests skip gracefully on CI environments where ~/.config/resume-forge/ is not installed.
"""

import email.message
import json
import mailbox
import os
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

CONFIG_DIR = Path.home() / ".config" / "resume-forge"
DAEMONS_AVAILABLE = (CONFIG_DIR / "tracker.py").exists() and (CONFIG_DIR / "ledger.py").exists()

if DAEMONS_AVAILABLE and str(CONFIG_DIR) not in sys.path:
    sys.path.insert(0, str(CONFIG_DIR))


@unittest.skipUnless(DAEMONS_AVAILABLE, "Local ~/.config/resume-forge daemon scripts not present")
class DaemonTestBase(unittest.TestCase):
    """Provides an isolated temporary SQLite DB, resumes dir, and config artifacts."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmpdir.name)

        import ledger
        import tracker
        import thunderbird_hook
        import github_scanner
        import telegram_bridge

        self.ledger = ledger
        self.tracker = tracker
        self.thunderbird_hook = thunderbird_hook
        self.github_scanner = github_scanner
        self.telegram_bridge = telegram_bridge

        self._patches = [
            patch.object(ledger, "CONFIG_DIR", self.tmp_path),
            patch.object(ledger, "DB_PATH", self.tmp_path / "applications.db"),
            patch.object(ledger, "JSON_PATH", self.tmp_path / "applications.json"),
            patch.object(tracker, "CONFIG_DIR", self.tmp_path),
            patch.object(tracker, "RESUMES_DIR", self.tmp_path / "resumes"),
            patch.object(tracker, "GITHUB_CACHE_FILE", self.tmp_path / "github_highlights.json"),
            patch.object(thunderbird_hook, "CONFIG_DIR", self.tmp_path),
            patch.object(thunderbird_hook, "STATE_FILE", self.tmp_path / "thunderbird_state.json"),
            patch.object(thunderbird_hook, "INBOX_FEED_FILE", self.tmp_path / "inbox_feed.json"),
            patch.object(github_scanner, "CONFIG_DIR", self.tmp_path),
            patch.object(github_scanner, "GITHUB_CACHE_FILE", self.tmp_path / "github_highlights.json"),
            patch.object(telegram_bridge, "CONFIG_DIR", self.tmp_path),
            patch.object(telegram_bridge, "RESUMES_DIR", self.tmp_path / "resumes"),
            patch.object(telegram_bridge, "CONFIG_FILE", self.tmp_path / "telegram_config.json"),
        ]
        for p in self._patches:
            p.start()

        # Write a realistic GitHub/GitLab context cache inside tmp_path
        (self.tmp_path / "github_highlights.json").write_text(
            json.dumps({
                "last_scanned": "2026-12-01T02:51:00",
                "username": "alexmorgan",
                "total_projects": 3,
                "projects": [
                    {
                        "repo": "usb-net-driver",
                        "url": "https://github.com/alexmorgan/usb-net-driver",
                        "is_original": False,
                        "is_fork": True,
                        "role": "Upstream Contributor",
                        "category": "systems_software",
                        "primary_language": "C++",
                        "topics": ["c++", "libusb", "rndis", "macos"],
                        "stars": 140,
                        "ats_bullets": [
                            "Slashed idle CPU utilization from 100.5% to 0.1% with adaptive polling.",
                            "Eliminated USB backpressure stalls via 16-slot asynchronous libusb transfers."
                        ]
                    },
                    {
                        "repo": "GitLab Core",
                        "url": "https://gitlab.com/gitlab-org/gitlab",
                        "is_original": False,
                        "is_fork": True,
                        "role": "Upstream Monorepo Contributor (Vue.js)",
                        "category": "open_source_contributions",
                        "primary_language": "Vue.js",
                        "topics": ["vue", "gitlab", "frontend", "ci-cd"],
                        "stars": 6216,
                        "ats_bullets": [
                            "Merged upstream MRs (!179636, !179628) in core GitLab monorepo."
                        ]
                    },
                    {
                        "repo": "resume-forge",
                        "url": "https://github.com/alexmorgan/resume-forge",
                        "is_original": True,
                        "is_fork": False,
                        "role": "Author & Lead Developer",
                        "category": "compilers_tooling",
                        "primary_language": "Python",
                        "topics": ["python", "ast", "pdf", "latex"],
                        "stars": 25,
                        "ats_bullets": [
                            "Engineered AST LaTeX resume parser and single-page PDF compiler with unit tests."
                        ]
                    }
                ]
            }),
            encoding="utf-8"
        )
        ledger.init_db()

    def tearDown(self):
        for p in reversed(self._patches):
            p.stop()
        self.tmpdir.cleanup()


class TestLedgerOperations(DaemonTestBase):

    def test_upsert_preserves_higher_priority_status(self):
        self.ledger.upsert_application(
            app_id="cern_1",
            company="CERN",
            role="Technical Student",
            url="https://careers.cern/1",
            status="APPLIED",
            date_applied="2026-11-01"
        )
        # Re-discovering the same job must NOT downgrade APPLIED back to DISCOVERED
        self.ledger.upsert_application(
            app_id="cern_1",
            company="CERN",
            role="Technical Student",
            url="https://careers.cern/1",
            status="DISCOVERED"
        )
        row = self.ledger.get_application("cern_1")
        self.assertEqual(row["status"], "APPLIED")
        self.assertEqual(row["date_applied"], "2026-11-01")

    def test_set_deadline_and_custom_keywords(self):
        self.ledger.upsert_application(
            app_id="rb_1",
            company="Red Bull Racing",
            role="Simulator Engineer",
            url="https://rb.com/1",
            status="OA_PENDING"
        )
        # Verify set_deadline succeeds and writes valid payload event
        ok = self.ledger.set_deadline("rb_1", "2027-01-15", deadline_type="oa")
        self.assertTrue(ok)
        row = self.ledger.get_application("rb_1")
        self.assertEqual(row["oa_deadline"], "2027-01-15")

        # Update JD and custom keywords
        self.assertTrue(self.ledger.update_job_description("rb_1", "C++ real-time Linux simulator"))
        kws = self.ledger.add_custom_keyword("rb_1", "POSIX")
        self.assertEqual(kws, ["POSIX"])
        kws = self.ledger.add_custom_keyword("rb_1", "CMake")
        self.assertEqual(kws, ["POSIX", "CMake"])
        kws = self.ledger.remove_custom_keyword("rb_1", "POSIX")
        self.assertEqual(kws, ["CMake"])


class TestThunderbirdHook(DaemonTestBase):

    def test_decode_header_normalizes_multiline_folding(self):
        folded = "=?utf-8?q?Motorola_Solutions?= -\r\n   Workday\t <noreply@simplelogin.co>"
        decoded = self.thunderbird_hook.decode_header_str(folded)
        self.assertNotIn("\r", decoded)
        self.assertNotIn("\n", decoded)
        self.assertEqual(decoded, "Motorola Solutions - Workday <noreply@simplelogin.co>")

    def test_extract_company_from_simplelogin_and_subjects(self):
        self.assertEqual(
            self.thunderbird_hook.extract_company_from_email(
                '"Airbus Human Resources (Do Not Reply) - ag at myworkday.com" <airbus@simplelogin.co>',
                "Application update"
            ),
            "Airbus"
        )
        self.assertEqual(
            self.thunderbird_hook.extract_company_from_email(
                "CERN Hiring Team <notifications@smartrecruiters.com>",
                "Your CERN application"
            ),
            "CERN"
        )
        self.assertEqual(
            self.thunderbird_hook.extract_company_from_email(
                '"AICTE Internship" <no-reply@aicte-india.org>',
                "Internship Application Status",
                "Thank you for applying to the Indian Army research programme."
            ),
            "Indian Army"
        )

    def test_scan_mbox_detects_events_and_caches_unchanged_mbox(self):
        mbox_path = self.tmp_path / "INBOX"
        box = mailbox.mbox(str(mbox_path))

        msg1 = email.message.EmailMessage()
        msg1["Message-ID"] = "<msg-oa-1@stripe.com>"
        msg1["From"] = "Stripe Recruiting <recruiting@stripe.com>"
        msg1["Subject"] = "Stripe Online Assessment Invitation (CodeSignal)"
        msg1["Date"] = "Mon, 30 Nov 2026 10:00:00 +0000"
        msg1.set_content("Please complete your CodeSignal coding challenge within 7 days.")
        box.add(msg1)

        msg2 = email.message.EmailMessage()
        msg2["Message-ID"] = "<msg-rej-2@ibm.com>"
        msg2["From"] = '"IBM Talent Acquisition - talent at ibm.com" <ibm@simplelogin.co>'
        msg2["Subject"] = "Update on your IBM Back-end Developer Intern application"
        msg2["Date"] = "Tue, 01 Dec 2026 09:30:00 +0000"
        msg2.set_content("<html><body><p>We regret to inform you that we will not be moving forward.</p></body></html>", subtype="html")
        box.add(msg2)

        # Noise / newsletter should be skipped
        msg3 = email.message.EmailMessage()
        msg3["Message-ID"] = "<noise-1@substack.com>"
        msg3["From"] = "Swelist Jobs <swelist@substack.com>"
        msg3["Subject"] = "Application confirmation digest"
        msg3.set_content("Thank you for applying newsletter")
        box.add(msg3)
        box.flush()
        box.close()

        with patch.object(self.thunderbird_hook, "find_thunderbird_mboxes", return_value=[mbox_path]):
            res1 = self.thunderbird_hook.scan_thunderbird_inbox(force=False)
            self.assertEqual(res1["status"], "updated")
            self.assertEqual(res1["events_count"], 2)

            feed = self.thunderbird_hook.get_inbox_feed()
            by_company = {e["company"]: e for e in feed}
            self.assertEqual(by_company["Stripe"]["status"], "OA_PENDING")
            self.assertEqual(by_company["IBM"]["status"], "REJECTED")

            # Verify ledger records were auto-created with correct statuses
            apps = {a["company"]: a for a in self.ledger.list_applications()}
            self.assertEqual(apps["Stripe"]["status"], "OA_PENDING")
            self.assertEqual(apps["IBM"]["status"], "REJECTED")

            # Second scan with unmodified mbox should return cached result
            res2 = self.thunderbird_hook.scan_thunderbird_inbox(force=False)
            self.assertEqual(res2["status"], "cached")
            self.assertEqual(res2["events_count"], 2)


class TestGitHubScanner(DaemonTestBase):

    @patch("github_scanner.urllib.request.urlopen")
    def test_fetch_gitlab_core_uses_live_api_metadata(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps({
            "name": "GitLab",
            "star_count": 7123,
            "last_activity_at": "2026-11-30T18:00:00.000Z"
        }).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        entry = self.github_scanner.fetch_gitlab_core_contribution()
        self.assertEqual(entry["repo"], "GitLab Core")
        self.assertFalse(entry["is_original"])
        self.assertTrue(entry["is_fork"])
        self.assertEqual(entry["stars"], 7123)
        self.assertEqual(entry["last_pushed"], "2026-11-30T18:00:00.000Z")
        self.assertTrue(any("MR !179636" in b for b in entry["ats_bullets"]))

    @patch("github_scanner.urllib.request.urlopen", side_effect=OSError("Offline"))
    def test_fetch_gitlab_core_offline_uses_verified_timestamp_not_now(self, _mock_urlopen):
        entry = self.github_scanner.fetch_gitlab_core_contribution()
        self.assertEqual(entry["stars"], 6216)
        self.assertEqual(entry["last_pushed"], "2025-03-18T17:11:54.830Z")


class TestTrackerEngineAndAPI(DaemonTestBase):

    def _make_handler(self, path: str, body: dict = None):
        class DummyTrackerHandler(self.tracker.TrackerHTTPHandler):
            def __init__(self_h):
                raw = json.dumps(body).encode("utf-8") if body is not None else b""
                self_h.rfile = BytesIO(raw)
                self_h.wfile = BytesIO()
                self_h.headers = {"Content-Length": str(len(raw))}
                self_h.path = path
                self_h._status = None
                self_h._headers = {}

            def send_response(self_h, code, message=None):
                self_h._status = code

            def send_header(self_h, key, value):
                self_h._headers[key] = value

            def end_headers(self_h):
                pass

            def log_message(self_h, format, *args):
                pass

        return DummyTrackerHandler()

    def test_compute_ats_match_and_diff_preview_end_to_end(self):
        self.ledger.upsert_application(
            app_id="rb_test",
            company="Red Bull Racing",
            role="Systems Engineer Intern",
            url="https://redbull.com/jobs/1",
            status="DISCOVERED"
        )
        self.ledger.update_job_description(
            "rb_test",
            "Looking for C++, Linux, POSIX, libusb device drivers, algorithms, Git, CI/CD."
        )

        ats = self.tracker.compute_ats_match("rb_test")
        self.assertEqual(ats["status"], "ok")
        self.assertIn("pillars", ats)
        self.assertIn("match_rate_percent", ats)

        # Before running auto-tailor, compute_resume_diff returns prospective preview
        diff_res = self.tracker.compute_resume_diff("rb_test")
        self.assertEqual(diff_res["status"], "ok")
        self.assertTrue(diff_res["is_preview"])
        self.assertIn("ats", diff_res["diff"])
        self.assertIn("score_before", diff_res["diff"]["ats"])
        self.assertIn("score_after", diff_res["diff"]["ats"])
        self.assertIn("STRUCTURAL AST COMPARISON", diff_res["terminal"])

    def test_http_endpoints_diff_deadline_and_keywords(self):
        self.ledger.upsert_application(
            app_id="acme_1",
            company="Acme Systems",
            role="Backend Intern",
            url="https://acme.com/1",
            status="DISCOVERED"
        )

        # GET /api/applications
        h_apps = self._make_handler("/api/applications")
        h_apps.do_GET()
        self.assertEqual(h_apps._status, 200)
        apps_payload = json.loads(h_apps.wfile.getvalue().decode("utf-8"))
        self.assertEqual(len(apps_payload["applications"]), 1)

        # POST /api/deadline
        h_dl = self._make_handler("/api/deadline", {"id": "acme_1", "deadline": "2027-03-01", "type": "oa"})
        h_dl.do_POST()
        self.assertEqual(h_dl._status, 200)
        self.assertEqual(self.ledger.get_application("acme_1")["oa_deadline"], "2027-03-01")

        # POST /api/resume/diff
        h_diff = self._make_handler("/api/resume/diff", {"id": "acme_1"})
        h_diff.do_POST()
        self.assertEqual(h_diff._status, 200)
        diff_payload = json.loads(h_diff.wfile.getvalue().decode("utf-8"))
        self.assertEqual(diff_payload["status"], "ok")
        self.assertTrue(diff_payload["is_preview"])

        # POST /applied persists confirmation_url and candidate_id
        h_app = self._make_handler("/applied", {
            "id": "acme_1",
            "company": "Acme Systems",
            "status": "APPLIED",
            "confirmation_url": "https://acme.com/receipt/123",
            "candidate_id": "ACME-9988"
        })
        h_app.do_POST()
        self.assertEqual(h_app._status, 200)
        updated = self.ledger.get_application("acme_1")
        self.assertEqual(updated["status"], "APPLIED")
        self.assertEqual(updated["confirmation_url"], "https://acme.com/receipt/123")
        self.assertEqual(updated["candidate_id"], "ACME-9988")

    def test_tracker_cors_policy_allows_local_extensions_and_blocks_external(self):
        for origin in (
            "http://localhost:8080",
            "http://127.0.0.1:5999",
            "null",
            "moz-extension://1234-abcd",
            "chrome-extension://abcd1234",
        ):
            h = self._make_handler("/health")
            h.headers = {"Origin": origin}
            h.do_GET()
            self.assertEqual(h._status, 200)
            self.assertEqual(h._headers.get("Access-Control-Allow-Origin"), origin)

        # Untrusted external web origin must not get ACAO
        h_evil = self._make_handler("/api/applications")
        h_evil.headers = {"Origin": "https://evil.example"}
        h_evil.do_GET()
        self.assertEqual(h_evil._status, 200)
        self.assertNotIn("Access-Control-Allow-Origin", h_evil._headers)

        # Untrusted OPTIONS preflight rejected
        h_opt = self._make_handler("/api/applications")
        h_opt.headers = {"Origin": "https://evil.example"}
        h_opt.do_OPTIONS()
        self.assertEqual(h_opt._status, 403)

    def test_execute_auto_tailor_enforces_canonical_email(self):
        (self.tmp_path / "preferences.json").write_text(
            json.dumps({"candidate": {"email": "canonical.alias@example.com"}}),
            encoding="utf-8"
        )
        self.ledger.upsert_application(
            app_id="email_test_1",
            company="TestCo",
            role="Backend Intern",
            url="https://testco.example/1",
            status="DISCOVERED"
        )
        with patch("resume_forge.core.compiler.ResumeCompiler.compile_resume", return_value=True) as mock_compile, \
             patch("resume_forge.core.tailor.BulletTailor.tailor", return_value={"suggestions": []}):
            res = self.tracker.execute_auto_tailor("email_test_1", job_description="Python Linux")
            self.assertEqual(res["status"], "ok")
            compiled_data = mock_compile.call_args[0][0]
            self.assertEqual(compiled_data.basics.email, "canonical.alias@example.com")


class TestTelegramBridgeAndScout(DaemonTestBase):

    def test_extract_job_details_from_ats_urls(self):
        with patch("telegram_bridge.urllib.request.urlopen", side_effect=OSError("Offline")):
            gh = self.telegram_bridge.extract_job_details_from_url("https://boards.greenhouse.io/databricks/jobs/12345")
            self.assertEqual(gh["company"], "Databricks")

            lever = self.telegram_bridge.extract_job_details_from_url("https://jobs.lever.co/palantir/uuid-1")
            self.assertEqual(lever["company"], "Palantir")

            pin = self.telegram_bridge.extract_job_details_from_url("https://canonical.pinpointhq.com/postings/1")
            self.assertEqual(pin["company"], "Canonical")

    def test_telegram_commands_and_url_ingestion_pipeline(self):
        self.ledger.upsert_application(
            app_id="existing_1",
            company="Figma",
            role="SWE Intern",
            url="https://figma.com/1",
            status="OA_PENDING"
        )
        self.ledger.set_deadline("existing_1", "2027-02-10", deadline_type="oa")

        sent_messages = []
        sent_docs = []

        def fake_send_msg(token, chat_id, text, reply_to_message_id=None):
            sent_messages.append((chat_id, text))
            return {"ok": True}

        def fake_send_doc(token, chat_id, file_path, caption="", reply_to_message_id=None):
            sent_docs.append((chat_id, str(file_path), caption))
            return {"ok": True}

        cfg = {"bot_token": "test_token", "bot_username": "linkingesterbot", "allowed_user_ids": [999]}

        with patch.object(self.telegram_bridge, "send_message", side_effect=fake_send_msg), \
             patch.object(self.telegram_bridge, "send_document", side_effect=fake_send_doc):

            # Unauthorized user must be blocked
            self.telegram_bridge.handle_update(
                {"message": {"chat": {"id": 111}, "message_id": 1, "from": {"id": 111}, "text": "/status"}},
                "test_token", cfg
            )
            self.assertIn("Access restricted", sent_messages[-1][1])

            # Authorized /status
            self.telegram_bridge.handle_update(
                {"message": {"chat": {"id": 999}, "message_id": 2, "from": {"id": 999}, "text": "/status"}},
                "test_token", cfg
            )
            self.assertIn("Total Tracked:* 1", sent_messages[-1][1])

            # Authorized /deadlines
            self.telegram_bridge.handle_update(
                {"message": {"chat": {"id": 999}, "message_id": 3, "from": {"id": 999}, "text": "/deadlines"}},
                "test_token", cfg
            )
            self.assertIn("Figma", sent_messages[-1][1])
            self.assertIn("2027-02-10", sent_messages[-1][1])

            # Authorized /recent
            self.telegram_bridge.handle_update(
                {"message": {"chat": {"id": 999}, "message_id": 4, "from": {"id": 999}, "text": "/recent"}},
                "test_token", cfg
            )
            self.assertIn("Recent Pipeline Openings", sent_messages[-1][1])

            # URL ingestion with mocked JD fetch + fake compiled PDF
            fake_pdf = self.tmp_path / "resumes" / "Candidate_fake.pdf"
            fake_pdf.parent.mkdir(parents=True, exist_ok=True)
            fake_pdf.write_bytes(b"%PDF-1.4\n%%EOF")

            with patch.object(self.telegram_bridge, "extract_job_details_from_url", return_value={
                "url": "https://boards.greenhouse.io/ramp/jobs/777",
                "company": "Ramp",
                "role": "Backend Intern",
                "location": "Remote",
                "description": "Python FastAPI PostgreSQL"
            }), patch.object(self.telegram_bridge, "fetch_job_description", return_value="Python FastAPI PostgreSQL Distributed Systems"), \
               patch.object(self.telegram_bridge, "compile_pdf_for_application", return_value=(fake_pdf, {"status": "ok", "match_rate_percent": 88, "tailored_projects": ["resume-forge"]})):

                self.telegram_bridge.handle_update(
                    {"message": {"chat": {"id": 999}, "message_id": 5, "from": {"id": 999}, "text": "https://boards.greenhouse.io/ramp/jobs/777"}},
                    "test_token", cfg
                )

            self.assertTrue(any("ATS Match:* 88%" in m[1] for m in sent_messages))
            self.assertEqual(len(sent_docs), 1)
            self.assertIn("Ramp", sent_docs[0][2])

            # Confirm saved in ledger with scraped JD
            ramp_apps = [a for a in self.ledger.list_applications() if a["company"] == "Ramp"]
            self.assertEqual(len(ramp_apps), 1)
            self.assertIn("FastAPI", ramp_apps[0]["job_description"])

    def test_scout_mailto_never_fabricates_recipient_email(self):
        import scout
        blank_mailto = scout.generate_mailto("CERN", "Technical Student")
        self.assertTrue(blank_mailto.startswith("mailto:?"))
        self.assertNotIn("careers@cern.com", blank_mailto)

        verified_mailto = scout.generate_mailto("CERN", "Technical Student", contact_email="recruiting@cern.ch")
        self.assertTrue(verified_mailto.startswith("mailto:recruiting@cern.ch?"))

    def test_leak_detector_scans_tex_helper_and_repo_cleanliness(self):
        import leak_detector

        fake_repo = self.tmp_path / "repo"
        fake_repo.mkdir()
        (fake_repo / "config.json").write_text("{}", encoding="utf-8")
        (fake_repo / "telegram_config.json").write_text("{}", encoding="utf-8")
        (fake_repo / "applications.db").write_text("", encoding="utf-8")
        (fake_repo / "inbox_feed.json").write_text("{}", encoding="utf-8")
        (fake_repo / "github_highlights.json").write_text("{}", encoding="utf-8")
        (fake_repo / "thunderbird_state.json").write_text("{}", encoding="utf-8")
        (fake_repo / "daemon.log").write_text("log", encoding="utf-8")
        (fake_repo / ".env").write_text("SECRET=1", encoding="utf-8")

        resumes_dir = self.tmp_path / "resumes"
        resumes_dir.mkdir(exist_ok=True)
        (resumes_dir / "leaked.tex").write_text("Email: leaked.personal@gmail.com", encoding="utf-8")
        (self.tmp_path / "zen_autofill_helper.html").write_text("<p>other.user@gmail.com</p>", encoding="utf-8")
        (self.tmp_path / "base_resume.tex").write_text("Email: base.leak@gmail.com", encoding="utf-8")

        report = leak_detector.LeakReport()
        with patch.object(leak_detector, "CONFIG_DIR", self.tmp_path), \
             patch.object(leak_detector, "PREFS_FILE", self.tmp_path / "preferences.json"), \
             patch.object(leak_detector, "RESUME_DIR", resumes_dir), \
             patch.object(leak_detector, "REPO_DIR", fake_repo):
            leak_detector.audit_privacy_and_emails(report)
            leak_detector.audit_repository_cleanliness(report)

        joined = "\n".join(report.details)
        self.assertIn("leaked.tex", joined)
        self.assertIn("zen_autofill_helper.html", joined)
        self.assertIn("base_resume.tex", joined)
        for artifact in ("config.json", "telegram_config.json", "applications.db", "inbox_feed.json", "github_highlights.json", "thunderbird_state.json", "daemon.log", ".env"):
            self.assertIn(artifact, joined)


if __name__ == "__main__":
    unittest.main()
