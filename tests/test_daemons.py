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

    def test_upsert_persists_deadline(self):
        self.ledger.upsert_application(
            app_id="ashby_1",
            company="Human Computer Lab",
            role="Software/ML Engineering Intern",
            url="https://jobs.ashbyhq.com/human-computer-lab/7d13ae27",
            status="DISCOVERED",
            deadline="2026-10-15",
        )
        self.assertEqual(self.ledger.get_application("ashby_1")["deadline"], "2026-10-15")
        # Re-discovery without a deadline must not erase the known deadline.
        self.ledger.upsert_application(
            app_id="ashby_1",
            company="Human Computer Lab",
            role="Software/ML Engineering Intern",
            url="https://jobs.ashbyhq.com/human-computer-lab/7d13ae27",
            status="DISCOVERED",
        )
        self.assertEqual(self.ledger.get_application("ashby_1")["deadline"], "2026-10-15")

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

    def test_github_scanner_detects_frameworks_from_package_json(self):
        import github_scanner

        class _ManifestResponse:
            def __init__(self, payload):
                self.payload = payload

            def read(self):
                return json.dumps(self.payload).encode("utf-8")

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        manifest = {
            "dependencies": {"next": "15.2.4", "tailwindcss": "^4.1.18"},
            "devDependencies": {"typescript": "^5"},
        }

        with patch.object(github_scanner.urllib.request, "urlopen", return_value=_ManifestResponse(manifest)):
            topics = github_scanner.fetch_repo_package_topics("finance-gaze", username="alex")

        self.assertIn("tailwindcss", topics)
        self.assertIn("nextjs", topics)

    def test_github_scanner_pagination_and_fork_pr_detection(self):
        import github_scanner

        class _FakeResp:
            def __init__(self, payload):
                self._data = json.dumps(payload).encode("utf-8")

            def read(self):
                return self._data

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        page1 = [{"name": f"repo-{i}"} for i in range(100)]
        page2 = [{"name": "repo-100"}, {"name": "repo-101"}]

        def fake_urlopen(req, timeout=10):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if url.endswith("page=1"):
                return _FakeResp(page1)
            if url.endswith("page=2"):
                return _FakeResp(page2)
            if "/repos/alex/fork-merged" in url:
                return _FakeResp({"parent": {"full_name": "org/upstream", "html_url": "https://github.com/org/upstream", "stargazers_count": 420}})
            if "repo%3Aorg/upstream" in url or "repo%3Aorg%2Fupstream" in url:
                return _FakeResp({"items": [{"number": 12, "title": "Fix bug", "state": "closed", "pull_request": {"merged_at": "2026-01-01T00:00:00Z"}, "html_url": "https://github.com/org/upstream/pull/12"}]})
            if "/repos/alex/fork-none" in url:
                return _FakeResp({"parent": {"full_name": "org/other", "html_url": "https://github.com/org/other", "stargazers_count": 10}})
            if "repo%3Aorg/other" in url or "repo%3Aorg%2Fother" in url:
                return _FakeResp({"items": []})
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(github_scanner, "_resolve_github_token", return_value=""), \
             patch.object(github_scanner.urllib.request, "urlopen", side_effect=fake_urlopen):
            repos = github_scanner.fetch_user_repos(fetch_all=True, username="alex")
            self.assertEqual(len(repos), 102)

            merged_info = github_scanner.inspect_fork_contributions("alex", "fork-merged")
            self.assertEqual(merged_info["pr_status"], "merged")
            self.assertTrue(merged_info["has_upstream_pr"])
            self.assertEqual(merged_info["upstream_stars"], 420)
            self.assertEqual(merged_info["prs"][0]["number"], 12)

            none_info = github_scanner.inspect_fork_contributions("alex", "fork-none")
            self.assertEqual(none_info["pr_status"], "none")
            self.assertFalse(none_info["has_upstream_pr"])

    def test_tracker_repo_preferences_ranking_ignore_and_fork_filtering(self):
        from resume_forge.core.schema import ResumeData, Basics

        cache_path = self.tmp_path / "github_highlights.json"
        cache_path.write_text(json.dumps({
            "last_scanned": "2026-12-06T00:00:00",
            "projects": [
                {"repo": "valkyrie-rv32i-core", "is_original": True, "category": "low_priority_ai", "topics": ["systems"], "ats_bullets": ["RISC-V core"], "url": "https://github.com/a/v"},
                {"repo": "alpha-systems", "is_original": True, "category": "systems_software", "topics": ["c++"], "ats_bullets": ["Low latency daemon"], "url": "https://github.com/a/alpha"},
                {"repo": "beta-systems", "is_original": True, "category": "systems_software", "topics": ["c++"], "ats_bullets": ["Other daemon"], "url": "https://github.com/a/beta"},
                {"repo": "fork-merged", "is_original": False, "has_upstream_pr": True, "pr_status": "merged", "category": "systems_software", "topics": ["c++"], "ats_bullets": ["Upstream PR merged"], "url": "https://github.com/a/fm"},
                {"repo": "fork-unsubmitted", "is_original": False, "has_upstream_pr": False, "pr_status": "none", "category": "systems_software", "topics": ["c++"], "ats_bullets": ["Unsubmitted fork"], "url": "https://github.com/a/fu"},
            ]
        }), encoding="utf-8")

        with patch.object(self.tracker, "GITHUB_CACHE_FILE", cache_path):
            updated = self.tracker._save_repo_preferences({
                "repo": "alpha-systems",
                "importance": 100,
                "ignored": False,
            })
            self.assertEqual(updated["ranks"]["alpha-systems"], 100)

            updated = self.tracker._save_repo_preferences({
                "repo": "valkyrie-rv32i-core",
                "ignored": True,
            })
            self.assertIn("valkyrie-rv32i-core", updated["ignored"])

            updated = self.tracker._save_repo_preferences({
                "repo": "beta-systems",
                "importance": 20,
            })
            self.assertEqual(updated["ranks"]["beta-systems"], 20)

            base = ResumeData(basics=Basics(name="Alex Morgan", email="alex@example.com"))
            tailored = self.tracker._build_tailored_resume_data(
                base,
                "C++ Systems Software Engineer",
                {"company": "Example", "role": "Systems Intern"},
            )
            proj_names = [p.name for p in tailored.projects]
            self.assertNotIn("valkyrie-rv32i-core", proj_names)
            self.assertEqual(proj_names[0], "alpha-systems")
            oss_names = [o.project for o in tailored.open_source]
            self.assertIn("fork-merged", oss_names)
            self.assertNotIn("fork-unsubmitted", oss_names)

    def test_importance_changes_project_selection_for_same_job_context(self):
        """Pinned versus low-ranked originals must actually change ATS evidence."""
        from resume_forge.core.schema import ResumeData, Basics

        cache_path = self.tmp_path / "github_importance.json"
        cache_path.write_text(json.dumps({
            "projects": [
                {
                    "repo": "PinnedWeb",
                    "is_original": True,
                    "importance": 100,
                    "category": "fullstack_ai",
                    "topics": ["react", "typescript", "fastapi"],
                    "ats_bullets": ["Built a React TypeScript web application."],
                },
                {
                    "repo": "LowWeb",
                    "is_original": True,
                    "importance": 25,
                    "category": "web_performance",
                    "topics": ["javascript", "pwa"],
                    "ats_bullets": ["Built an offline-first PWA."],
                },
            ]
        }), encoding="utf-8")

        base = ResumeData(basics=Basics(name="Alex Morgan", email="alex@example.com"))
        jd = "Frontend React TypeScript web application"
        with patch.object(self.tracker, "GITHUB_CACHE_FILE", cache_path):
            tailored = self.tracker._build_tailored_resume_data(
                base, jd, {"company": "Example", "role": "Web Developer", "notes": ""}
            )

        self.assertEqual(tailored.projects[0].name, "PinnedWeb")
        self.assertIn("LowWeb", [p.name for p in tailored.projects])

    def test_tailwind_evidence_changes_tailored_resume_and_ats_match(self):
        from resume_forge.core.schema import ResumeData, Basics

        cache_path = self.tmp_path / "github_tailwind.json"
        cache_path.write_text(json.dumps({
            "projects": [
                {
                    "repo": "sector-7",
                    "is_original": True,
                    "importance": 100,
                    "category": "web_performance",
                    "topics": ["react", "typescript", "tailwindcss"],
                    "ats_bullets": ["Built the marketplace interface with React, TypeScript, and Tailwind CSS."],
                    "url": "https://github.com/alex/sector-7",
                }
            ]
        }), encoding="utf-8")

        with patch.object(self.tracker, "GITHUB_CACHE_FILE", cache_path):
            tailored = self.tracker._build_tailored_resume_data(
                ResumeData(basics=Basics(name="Alex Morgan", email="alex@example.com")),
                "Frontend engineer with React, TypeScript, and Tailwind CSS",
                {"company": "Example", "role": "Frontend Engineer", "notes": ""},
            )

        self.assertEqual(tailored.projects[0].name, "sector-7")
        report = self.tracker.ATSAnalyzer(tailored).analyze(
            "Frontend engineer with React, TypeScript, and Tailwind CSS"
        )
        self.assertIn("Tailwind CSS", report["matched_keywords"])
        self.assertNotIn("Tailwind CSS", report.get("unverified_matched_keywords", []))

    def test_auto_tailor_only_injects_explicitly_requested_keywords(self):
        """Tailoring must not copy every missing JD keyword into Skills.

        That blanket injection was what manufactured the ATS score: the resume
        was edited and then re-scored against the same JD. Only a chip click or
        a saved custom keyword represents real user intent.
        """
        from resume_forge.core.schema import ResumeData, Basics, SkillItem

        base = ResumeData(
            basics=Basics(name="Alex Morgan", email="alex@example.com"),
            skills=[SkillItem(name="Systems & Tools", keywords=["Python"])],
        )
        jd = "Requirements: Kubernetes, Rust, and Terraform."
        row = {"company": "Example", "role": "Systems Intern"}

        with patch.object(self.tracker, "GITHUB_CACHE_FILE", self.tmp_path / "no-cache.json"):
            auto = self.tracker._build_tailored_resume_data(base, jd, row)
            explicit = self.tracker._build_tailored_resume_data(
                base, jd, row, inject_keywords=["Rust"]
            )
            saved = self.tracker._build_tailored_resume_data(
                base, jd, {**row, "custom_keywords": '["Kubernetes"]'}
            )

        def keywords(data):
            return {kw.lower() for skill in data.skills for kw in skill.keywords}

        self.assertEqual(keywords(auto), {"python"})
        self.assertIn("rust", keywords(explicit))
        self.assertNotIn("kubernetes", keywords(explicit))
        self.assertIn("kubernetes", keywords(saved))
        self.assertNotIn("rust", keywords(saved))

    def test_open_source_bullets_come_from_recorded_prs(self):
        from resume_forge.core.schema import ResumeData, Basics

        cache_path = self.tmp_path / "github_highlights.json"
        cache_path.write_text(json.dumps({
            "projects": [
                {
                    "repo": "widget",
                    "url": "https://github.com/alex/widget",
                    "upstream_repo": "org/widget",
                    "upstream_url": "https://github.com/org/widget",
                    "is_original": False,
                    "has_upstream_pr": True,
                    "pr_status": "merged",
                    "category": "systems_software",
                    "topics": ["c++"],
                    "ats_bullets": [
                        "Authored 7 upstream PRs for the widget runtime.",
                        "Architected and implemented widget with zero runtime bloat.",
                        "Cut idle CPU use from 100.5% to 0.1% with adaptive polling.",
                    ],
                    "prs": [
                        {"number": 32, "title": "fix(core): recover USB stalls", "state": "merged", "merged": True, "url": "https://github.com/org/widget/pull/32"},
                        {"number": 31, "title": "fix(gui): clip footer", "state": "open", "merged": False},
                    ],
                },
                {
                    "repo": "gizmo",
                    "url": "https://github.com/alex/gizmo",
                    "upstream_repo": "org/gizmo",
                    "upstream_url": "https://github.com/org/gizmo",
                    "is_original": False,
                    "has_upstream_pr": True,
                    "pr_status": "merged",
                    "category": "systems_software",
                    "topics": ["c++"],
                    "ats_bullets": ["Hardened execution pipeline against edge-case failures."],
                    "prs": [
                        {"number": 21, "title": "fix(core): drop stale frames", "state": "merged", "merged": True, "url": "https://github.com/org/gizmo/pull/21"},
                        {"number": 20, "title": "test: cover frame expiry", "state": "merged", "merged": True},
                    ],
                }
            ]
        }), encoding="utf-8")

        with patch.object(self.tracker, "GITHUB_CACHE_FILE", cache_path):
            tailored = self.tracker._build_tailored_resume_data(
                ResumeData(basics=Basics(name="Alex Morgan", email="alex@example.com")),
                "C++ Systems",
                {"company": "Example", "role": "Systems Intern"},
            )

        entry = next(o for o in tailored.open_source if o.project == "widget")
        self.assertEqual(entry.url, "https://github.com/org/widget")
        self.assertEqual(entry.pr_url, "https://github.com/org/widget/pull/32")
        self.assertEqual(entry.pr_ref, "PR #32")
        self.assertEqual(
            entry.highlights[0],
            "Merged 1 upstream PR to org/widget covering USB transport.",
        )
        self.assertNotIn("fix(core): recover USB stalls", " ".join(entry.highlights))
        self.assertFalse(any("Authored 7 upstream PRs" in h for h in entry.highlights))
        self.assertFalse(any("zero runtime bloat" in h for h in entry.highlights))
        self.assertIn("Cut idle CPU use", entry.highlights[1])
        for bullet in entry.highlights:
            for token in ("_", "#", '"', "->"):
                self.assertNotIn(token, bullet)

        gizmo = next(o for o in tailored.open_source if o.project == "gizmo")
        self.assertEqual(
            gizmo.highlights[0],
            "Merged 2 upstream PRs to org/gizmo covering core reliability and test coverage.",
        )
        self.assertEqual(len(gizmo.highlights), 1)
        self.assertFalse(any("Hardened execution pipeline" in h for h in gizmo.highlights))

    def test_leak_detector_blocks_placeholder_descriptions_and_clinical_roles(self):
        import leak_detector

        is_leak1, reason1 = leak_detector.audit_job_leak(
            "MAKO Intern",
            "Work Flexibility: Not available Insert job description here. Travel Percentage: None\nMAKO Intern at Stryker (Gurugram, India). Category: other. Source: Sarthzk Internship Tracker (workday)."
        )
        self.assertTrue(is_leak1)

        is_leak2, reason2 = leak_detector.audit_job_leak(
            "Clinical Intern",
            "Work Flexibility: Not available. Build clinical workflows and support hospital trials with cross-functional teams."
        )
        self.assertTrue(is_leak2)
        self.assertIn("Non-technical", reason2)

        is_leak3, reason3 = leak_detector.audit_job_leak(
            "Software Engineer Intern",
            "Work Flexibility: Not available Insert job description here. Travel Percentage: None\nSoftware Engineer Intern at Example (Bengaluru, India)."
        )
        self.assertTrue(is_leak3)
        self.assertIn("Description Quality", reason3)

        is_leak4, reason4 = leak_detector.audit_job_leak(
            "Software Engineer Intern",
            "Software Engineer Intern at PayPal (Bangalore, India). Category: swe. Source: Sarthzk Internship Tracker. eligible_batches: [2028]"
        )
        self.assertTrue(is_leak4)

        is_leak_ok, reason_ok = leak_detector.audit_job_leak(
            "Forward Deployed Software Engineer Intern",
            "Join our Forward Deployed Engineering team to build Python APIs, React dashboards, and PostgreSQL data pipelines directly with enterprise customers."
        )
        self.assertFalse(is_leak_ok, msg=reason_ok)

    def test_scout_liveness_detects_dead_workday_greenhouse_and_closed_text(self):
        import io
        import urllib.error
        import scout

        class _FakeResp:
            def __init__(self, body, status=200):
                self._body = body.encode("utf-8")
                self.status = status

            def read(self, n=-1):
                return self._body[:n] if n and n > 0 else self._body

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(req, timeout=8):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "myworkdayjobs.com" in url:
                raise urllib.error.HTTPError(url, 422, "Unprocessable Entity", {}, io.BytesIO(b""))
            if "boards-api.greenhouse.io" in url:
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, io.BytesIO(b""))
            if "closed.example" in url:
                return _FakeResp("<html><body>Sorry, this job doesn't exist anymore.</body></html>")
            if "live.example" in url:
                return _FakeResp("<html><body>Apply now for Software Engineer Intern</body></html>")
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.object(scout.urllib.request, "urlopen", side_effect=fake_urlopen):
            alive_wd, reason_wd = scout.is_job_url_alive("https://intel.wd1.myworkdayjobs.com/External/job/Hillsboro/Intern_JR123")
            self.assertFalse(alive_wd)
            self.assertEqual(reason_wd, "http_422")

            alive_gh, reason_gh = scout.is_job_url_alive("https://boards.greenhouse.io/acme/jobs/999")
            self.assertFalse(alive_gh)
            self.assertEqual(reason_gh, "http_404")

            alive_closed, reason_closed = scout.is_job_url_alive("https://closed.example/job/1")
            self.assertFalse(alive_closed)
            self.assertEqual(reason_closed, "closed_text")

            alive_ok, _ = scout.is_job_url_alive("https://live.example/job/2")
            self.assertTrue(alive_ok)

    def test_qa_answers_crud_and_matching(self):
        saved = self.ledger.upsert_qa_answer(
            "work_auth",
            r"authorized.*work|visa\s+sponsorship",
            "Yes, eligible to work in India; open to global sponsorship.",
            category="eligibility",
        )
        self.assertEqual(saved["question_key"], "work_auth")
        all_rows = self.ledger.list_qa_answers()
        self.assertEqual(len(all_rows), 1)

        matched = self.ledger.match_qa_answer("Are you legally authorized to work?")
        self.assertIsNotNone(matched)
        self.assertEqual(matched["question_key"], "work_auth")

        self.assertTrue(self.ledger.delete_qa_answer("work_auth"))
        self.assertIsNone(self.ledger.match_qa_answer("Are you legally authorized to work?"))

    def test_hunter_concurrent_dedup_prefers_direct_ats(self):
        from resume_forge.core.hunter import JobHunter, JobPosting

        class _FakeProvider:
            def __init__(self, name, postings):
                self.name = name
                self._postings = postings

            def fetch_jobs(self, role="", location="", limit=20):
                return self._postings

        p_agg = JobPosting(
            id="agg_1", company="Acme", title="Software Engineer Intern",
            location="Remote", url="https://agg.example/1", apply_url="https://agg.example/1",
            ats_type="sarthzk", description="Short stub",
        )
        p_direct = JobPosting(
            id="gh_1", company="Acme", title="Software Engineer Intern",
            location="Remote", url="https://boards.greenhouse.io/acme/jobs/1",
            apply_url="https://boards.greenhouse.io/acme/jobs/1",
            ats_type="greenhouse", description="Full Python and PostgreSQL internship description.",
        )

        hunter = JobHunter(provider="all", role="software engineer intern", seniority="intern")
        with patch.object(hunter, "get_providers", return_value=[_FakeProvider("sarthzk", [p_agg]), _FakeProvider("greenhouse", [p_direct])]):
            results = hunter.hunt(max_workers=2)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].ats_type, "greenhouse")

    def test_ledger_post_commit_json_sync_and_tracker_csrf_and_fork_all(self):
        self.ledger.upsert_application(
            app_id="sync_1",
            company="SyncCo",
            role="Systems Intern",
            url="https://syncco.example/1",
            status="DISCOVERED",
        )
        self.assertTrue(self.ledger.set_deadline("sync_1", "2027-04-01", deadline_type="oa"))
        self.assertTrue(self.ledger.update_job_description("sync_1", "Rust and Linux systems"))
        self.assertEqual(self.ledger.add_custom_keyword("sync_1", "Rust"), ["Rust"])

        synced = json.loads((self.tmp_path / "applications.json").read_text(encoding="utf-8"))["applications"]
        sync_rec = next(a for a in synced if a["id"] == "sync_1")
        self.assertEqual(sync_rec["oa_deadline"], "2027-04-01")
        self.assertEqual(sync_rec["job_description"], "Rust and Linux systems")
        self.assertEqual(json.loads(sync_rec["custom_keywords"]), ["Rust"])

        # Cross-origin POST must be rejected with 403
        class _DummyPost(self.tracker.TrackerHTTPHandler):
            def __init__(self_h):
                raw = b'{"company":"Evil"}'
                self_h.rfile = BytesIO(raw)
                self_h.wfile = BytesIO()
                self_h.headers = {"Origin": "https://evil.example", "Content-Length": str(len(raw))}
                self_h.path = "/applied"
                self_h._status = None
                self_h._headers = {}

            def send_response(self_h, code, message=None):
                self_h._status = code

            def send_header(self_h, k, v):
                self_h._headers[k] = v

            def end_headers(self_h):
                pass

            def log_message(self_h, format, *args):
                pass

        h_evil = _DummyPost()
        h_evil.do_POST()
        self.assertEqual(h_evil._status, 403)

        # fork_filter_mode == "all" includes forks without upstream PRs
        from resume_forge.core.schema import ResumeData, Basics
        cache_path = self.tmp_path / "github_highlights.json"
        cache_path.write_text(json.dumps({
            "projects": [
                {"repo": "fork-merged", "is_original": False, "has_upstream_pr": True, "category": "systems_software", "topics": ["c++"], "ats_bullets": ["Merged PR"], "url": "https://github.com/a/fm"},
                {"repo": "fork-unsubmitted", "is_original": False, "has_upstream_pr": False, "category": "systems_software", "topics": ["c++"], "ats_bullets": ["Local fork"], "url": "https://github.com/a/fu"},
            ]
        }), encoding="utf-8")
        with patch.object(self.tracker, "GITHUB_CACHE_FILE", cache_path):
            self.tracker._save_repo_preferences({"fork_filter_mode": "all"})
            tailored = self.tracker._build_tailored_resume_data(
                ResumeData(basics=Basics(name="Alex Morgan", email="alex@example.com")),
                "C++ Systems",
                {"company": "Example", "role": "Systems Intern"},
            )
            oss_names = [o.project for o in tailored.open_source]
            self.assertIn("fork-unsubmitted", oss_names)


if __name__ == "__main__":
    unittest.main()
