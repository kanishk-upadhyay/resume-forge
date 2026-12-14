import XCTest
import SwiftUI
@testable import ResumeForgeStudioCore

final class ApplicationModelTests: XCTestCase {

    private func dateString(daysFromToday offset: Int) -> String {
        let cal = Calendar.current
        let target = cal.date(byAdding: .day, value: offset, to: Date())!
        let df = DateFormatter()
        df.dateFormat = "yyyy-MM-dd"
        return df.string(from: target)
    }

    // MARK: - Deadline & OA Countdown

    func testEffectiveDeadlinePrefersOADeadline() {
        let app = Application(
            id: "test_1",
            company: "CERN",
            role: "Technical Student",
            url: "https://careers.cern",
            oa_deadline: "2027-01-10",
            deadline: "2027-02-01"
        )
        XCTAssertEqual(app.effectiveDeadlineString, "2027-01-10")
        XCTAssertNotNil(app.effectiveDeadlineDate)
    }

    func testDeadlineRelativeFormattingAndColors() {
        let expired = Application(id: "d1", company: "A", role: "R", url: "u", deadline: dateString(daysFromToday: -2))
        XCTAssertTrue(expired.deadlineText.hasPrefix("Expired ("))
        XCTAssertEqual(expired.deadlineColor, .gray)

        let today = Application(id: "d2", company: "A", role: "R", url: "u", deadline: dateString(daysFromToday: 0))
        XCTAssertEqual(today.deadlineText, "Due today!")
        XCTAssertEqual(today.deadlineColor, .red)

        let tomorrow = Application(id: "d3", company: "A", role: "R", url: "u", deadline: dateString(daysFromToday: 1))
        XCTAssertEqual(tomorrow.deadlineText, "Due tomorrow")
        XCTAssertEqual(tomorrow.deadlineColor, .red)

        let soon = Application(id: "d4", company: "A", role: "R", url: "u", deadline: dateString(daysFromToday: 3))
        XCTAssertTrue(soon.deadlineText.hasPrefix("3 days left"))
        XCTAssertEqual(soon.deadlineColor, .orange)

        let comfortable = Application(id: "d5", company: "A", role: "R", url: "u", deadline: dateString(daysFromToday: 10))
        XCTAssertTrue(comfortable.deadlineText.contains("(10d left)"))
        XCTAssertEqual(comfortable.deadlineColor, .green)

        let none = Application(id: "d6", company: "A", role: "R", url: "u")
        XCTAssertEqual(none.deadlineText, "No deadline set")
        XCTAssertEqual(none.deadlineColor, .secondary)
    }

    func testOACountdownStates() {
        let noDeadlineOA = Application(id: "o1", company: "Stripe", role: "SWE", url: "u", status: "OA_PENDING")
        XCTAssertTrue(noDeadlineOA.isOAPending)
        XCTAssertEqual(noDeadlineOA.oaCountdownFormatted, "Pending assessment")

        let expiredOA = Application(
            id: "o2", company: "Stripe", role: "SWE", url: "u",
            status: "OA_PENDING", oa_deadline: dateString(daysFromToday: -1)
        )
        XCTAssertEqual(expiredOA.oaCountdownFormatted, "Assessment Expired")

        let futureOA = Application(
            id: "o3", company: "Stripe", role: "SWE", url: "u",
            status: "OA_PENDING", oa_deadline: dateString(daysFromToday: 5)
        )
        XCTAssertTrue(futureOA.oaCountdownFormatted.contains("d "))
        XCTAssertTrue(futureOA.oaCountdownFormatted.hasSuffix("left"))
    }

    // MARK: - Ghosting Sentinel (No Fake 7d Default)

    func testGhostingSentinelRequiresAppliedStatusAndDate() {
        let noDate = Application(id: "g1", company: "IBM", role: "SWE", url: "u", status: "APPLIED", date_applied: nil)
        XCTAssertNil(noDate.daysSinceApplied)
        XCTAssertFalse(noDate.isGhosting)

        let recent = Application(
            id: "g2", company: "IBM", role: "SWE", url: "u",
            status: "APPLIED", date_applied: dateString(daysFromToday: -3)
        )
        XCTAssertEqual(recent.daysSinceApplied, 3)
        XCTAssertFalse(recent.isGhosting)

        let threshold = Application(
            id: "g3", company: "IBM", role: "SWE", url: "u",
            status: "APPLIED", date_applied: dateString(daysFromToday: -7)
        )
        XCTAssertEqual(threshold.daysSinceApplied, 7)
        XCTAssertTrue(threshold.isGhosting)

        let discoveredOld = Application(
            id: "g4", company: "IBM", role: "SWE", url: "u",
            status: "DISCOVERED", date_applied: dateString(daysFromToday: -30)
        )
        XCTAssertFalse(discoveredOld.isGhosting)
    }

    // MARK: - Verified vs Speculative Email Guardrails

    func testRecruiterEmailGuardrailsNeverAutoSendSpeculativeAddress() {
        let unverified = Application(
            id: "e1",
            company: "Red Bull Racing",
            role: "Systems Intern",
            url: "https://redbullracing.com",
            notes: "Found via scout script"
        )
        XCTAssertFalse(unverified.hasVerifiedContactEmail)
        XCTAssertNil(unverified.extractedContactEmail)
        XCTAssertEqual(unverified.guessedCareerEmail, "careers@redbullracing.com")

        // When no recipient is supplied and none is verified in notes, mailto recipient path must be empty
        let defaultMailto = unverified.mailtoURL()
        XCTAssertNotNil(defaultMailto)
        let components = URLComponents(url: defaultMailto!, resolvingAgainstBaseURL: false)
        XCTAssertEqual(components?.path, "")

        // Explicit user-supplied or verified recipient should populate path
        let explicitMailto = unverified.mailtoURL(recipient: "recruiter@redbull.com")
        let explicitComponents = URLComponents(url: explicitMailto!, resolvingAgainstBaseURL: false)
        XCTAssertEqual(explicitComponents?.path, "recruiter@redbull.com")
    }

    func testVerifiedEmailExtractedFromNotes() {
        let verified = Application(
            id: "e2",
            company: "Canonical",
            role: "Linux Engineer",
            url: "https://canonical.com",
            notes: "Recruiter contact: talent.eu@canonical.com (sent cover letter)"
        )
        XCTAssertTrue(verified.hasVerifiedContactEmail)
        XCTAssertEqual(verified.extractedContactEmail, "talent.eu@canonical.com")

        let url = verified.followUpMailtoURL()
        let components = URLComponents(url: url!, resolvingAgainstBaseURL: false)
        XCTAssertEqual(components?.path, "talent.eu@canonical.com")
    }

    // MARK: - Categories & GitHub Fork Distinction

    func testCategoryClassification() {
        let f1 = Application(id: "c1", company: "Williams Racing", role: "SWE", url: "u")
        XCTAssertEqual(f1.category, "F1 / Motorsports")
        XCTAssertEqual(f1.categoryIcon, "flag.checkered.2.crossed")

        let foss = Application(id: "c2", company: "Mozilla Corporation", role: "SWE", url: "u")
        XCTAssertEqual(foss.category, "FOSS First")
        XCTAssertEqual(foss.categoryIcon, "shippingbox.fill")

        let general = Application(id: "c3", company: "Databricks", role: "SWE", url: "u")
        XCTAssertEqual(general.category, "General Tech")
        XCTAssertEqual(general.categoryIcon, "laptopcomputer")
        XCTAssertEqual(Application(id: "c4", company: "A", role: "R", url: "u", status: "EXPIRED").statusColor, .gray)
    }

    func testCustomKeywordsListParsingAndReceiptFields() {
        let app = Application(
            id: "kw_1",
            company: "CERN",
            role: "Technical Student",
            url: "https://careers.cern",
            confirmation_url: "https://careers.cern/receipt/99",
            candidate_id: "CAND-2027-42",
            custom_keywords: #"["C++", " POSIX ", ""]"#
        )
        XCTAssertEqual(app.customKeywordsList, ["C++", "POSIX"])
        XCTAssertEqual(app.confirmation_url, "https://careers.cern/receipt/99")
        XCTAssertEqual(app.candidate_id, "CAND-2027-42")
    }

    func testGitHubRepoOriginalVsForkDistinction() throws {
        let json = """
        {
          "status": "ok",
          "data": {
            "last_scanned": "2026-12-01T02:51:00",
            "username": "alexmorgan",
            "total_projects": 2,
            "projects": [
              {
                "repo": "resume-forge",
                "url": "https://github.com/alexmorgan/resume-forge",
                "is_original": true,
                "category": "compilers_tooling",
                "primary_language": "Python",
                "topics": ["python", "latex"],
                "stars": 12,
                "ats_bullets": ["Built AST compiler"]
              },
              {
                "repo": "usb-net-driver",
                "url": "https://github.com/alexmorgan/usb-net-driver",
                "is_original": false,
                "category": "systems_software",
                "primary_language": "C++",
                "topics": ["libusb", "rndis"],
                "stars": 140,
                "ats_bullets": ["Reduced idle polling CPU overhead by 90%"]
              }
            ]
          }
        }
        """.data(using: .utf8)!

        let decoded = try JSONDecoder().decode(GitHubReposResponse.self, from: json)
        XCTAssertEqual(decoded.data.projects.count, 2)

        let orig = decoded.data.projects[0]
        XCTAssertFalse(orig.isFork)
        XCTAssertEqual(orig.repoBadgeTitle, "Original")

        let fork = decoded.data.projects[1]
        XCTAssertTrue(fork.isFork)
        XCTAssertEqual(fork.repoBadgeTitle, "FOSS Fork")
    }

    // MARK: - Codable Contracts for ATS & Diff Responses

    func testATSResultDecodesWithAndWithoutPillars() throws {
        let partialJSON = """
        {
          "score": 82,
          "match_rate_percent": 82,
          "matched_keywords": ["C++", "Linux"],
          "missing_keywords": ["Kubernetes"]
        }
        """.data(using: .utf8)!

        let partial = try JSONDecoder().decode(ATSResult.self, from: partialJSON)
        XCTAssertEqual(partial.match_rate_percent, 82)
        XCTAssertNil(partial.pillars)
        XCTAssertNil(partial.page_status)

        let fullJSON = """
        {
          "score": 91,
          "match_rate_percent": 91,
          "pillars": {
            "core_tech": 95,
            "domain_relevance": 88,
            "impact_metrics": 90,
            "page_budget": 100
          },
          "page_budget_percent": 96,
          "page_status": "Optimal (Single Page)",
          "tailored_projects": ["resume-forge"],
          "tailored_open_source": ["example-oss (Upstream Contributor)"]
        }
        """.data(using: .utf8)!

        let full = try JSONDecoder().decode(ATSResult.self, from: fullJSON)
        XCTAssertEqual(full.pillars?.core_tech, 95)
        XCTAssertEqual(full.tailored_open_source?.first, "example-oss (Upstream Contributor)")
    }

    func testResumeDiffResponseDecodesStructuralASTDiff() throws {
        let json = """
        {
          "status": "ok",
          "is_preview": true,
          "terminal": "=== DIFF ===",
          "diff": {
            "work": [
              {
                "name": "Acme Corp",
                "status": "modified",
                "old_position": "SWE Intern",
                "new_position": "SWE Intern",
                "bullets": [
                  {
                    "status": "modified",
                    "old": "Built APIs",
                    "new": "Engineered REST APIs reducing p99 by 35%"
                  }
                ]
              }
            ],
            "projects": [
              {
                "name": "resume-forge",
                "status": "added",
                "new_keywords": ["Python", "AST"],
                "bullets": [{"status": "added", "new": "Built AST parser"}]
              }
            ],
            "open_source": [
              {
                "project": "OpenSource Core",
                "status": "added",
                "bullets": [{"status": "added", "new": "Merged upstream PR #421"}]
              }
            ],
            "skills_added": {"Systems": ["POSIX", "CMake"]},
            "skills_removed": {},
            "ats": {
              "score_before": 68,
              "score_after": 89,
              "score_delta": 21,
              "page_budget_before": 98,
              "page_budget_after": 100
            }
          }
        }
        """.data(using: .utf8)!

        let resp = try JSONDecoder().decode(ResumeDiffResponse.self, from: json)
        XCTAssertEqual(resp.status, "ok")
        XCTAssertEqual(resp.is_preview, true)
        XCTAssertEqual(resp.diff?.ats?.score_delta, 21)
        XCTAssertEqual(resp.diff?.skills_added?["Systems"], ["POSIX", "CMake"])
        XCTAssertEqual(resp.diff?.open_source?.first?.project, "OpenSource Core")
    }

    // MARK: - CandidateProfile & Mailto Generation

    func testCandidateProfileLoadsPreferencesJSONAndFallsBackCleanlyWhenMissing() throws {
        let tempDir = FileManager.default.temporaryDirectory
            .appendingPathComponent("resumeforge-tests-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: tempDir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: tempDir) }

        // Missing file -> neutral default
        let missingURL = tempDir.appendingPathComponent("missing_preferences.json")
        let fallback = CandidateProfile.load(from: missingURL)
        XCTAssertEqual(fallback, .neutralDefault)
        XCTAssertNil(fallback.nonEmptyName)
        XCTAssertNil(fallback.nonEmptyEmail)
        XCTAssertNil(fallback.nonEmptyPhone)
        XCTAssertNil(fallback.nonEmptyGithub)

        // Malformed JSON -> neutral default
        let malformedURL = tempDir.appendingPathComponent("malformed.json")
        try Data("{not valid json".utf8).write(to: malformedURL)
        XCTAssertEqual(CandidateProfile.load(from: malformedURL), .neutralDefault)

        // Valid preferences.json with candidate object
        let prefsURL = tempDir.appendingPathComponent("preferences.json")
        let prefsJSON = """
        {
          "candidate": {
            "name": "Alex Morgan",
            "email": "alex.morgan@example.com",
            "phone": "+1 555-019-2834",
            "university": "Example University",
            "major": "Computer Science",
            "grad_year": 2027,
            "github": "https://github.com/alexmorgan",
            "portfolio": "https://alexmorgan.dev",
            "headline": "Systems & Open Source",
            "highlights": [
              "Built fault-tolerant Raft KV store in Go.",
              "Contributed CI caching optimizations upstream."
            ]
          }
        }
        """
        try Data(prefsJSON.utf8).write(to: prefsURL)

        let loaded = CandidateProfile.load(from: prefsURL)
        XCTAssertEqual(loaded.nonEmptyName, "Alex Morgan")
        XCTAssertEqual(loaded.nonEmptyEmail, "alex.morgan@example.com")
        XCTAssertEqual(loaded.nonEmptyPhone, "+1 555-019-2834")
        XCTAssertEqual(loaded.nonEmptyUniversity, "Example University")
        XCTAssertEqual(loaded.nonEmptyMajor, "Computer Science")
        XCTAssertEqual(loaded.grad_year, 2027)
        XCTAssertEqual(loaded.nonEmptyGithub, "https://github.com/alexmorgan")
        XCTAssertEqual(loaded.nonEmptyPortfolio, "https://alexmorgan.dev")
        XCTAssertEqual(loaded.nonEmptyHighlights.count, 2)
    }

    func testMailtoAndFollowUpURLGenerationWithAndWithoutPreferences() throws {
        let app = Application(
            id: "mail_1",
            company: "Example Labs",
            role: "Systems Intern",
            url: "https://example.com/jobs/1",
            date_applied: "2026-11-28",
            notes: "Recruiter: talent@examplelabs.com"
        )

        // 1) Without preferences.json (neutral defaults)
        let neutralMailto = app.mailtoURL(profile: .neutralDefault)
        XCTAssertNotNil(neutralMailto)
        let neutralComps = try XCTUnwrap(URLComponents(url: neutralMailto!, resolvingAgainstBaseURL: false))
        XCTAssertEqual(neutralComps.scheme, "mailto")
        XCTAssertEqual(neutralComps.path, "talent@examplelabs.com")

        let neutralSubject = neutralComps.queryItems?.first(where: { $0.name == "subject" })?.value ?? ""
        let neutralBody = neutralComps.queryItems?.first(where: { $0.name == "body" })?.value ?? ""
        XCTAssertEqual(neutralSubject, "Systems Intern Application")
        XCTAssertTrue(neutralBody.contains("Hi Example Labs team,"))
        XCTAssertTrue(neutralBody.contains("Systems Intern"))
        XCTAssertTrue(neutralBody.contains("Your Name"))
        XCTAssertFalse(neutralBody.contains("Email:"))
        XCTAssertFalse(neutralBody.contains("Phone:"))
        XCTAssertFalse(neutralBody.contains("GitHub:"))

        let neutralFollowUp = app.followUpMailtoURL(profile: .neutralDefault)
        let neutralFollowComps = try XCTUnwrap(URLComponents(url: neutralFollowUp!, resolvingAgainstBaseURL: false))
        let neutralFollowSubject = neutralFollowComps.queryItems?.first(where: { $0.name == "subject" })?.value ?? ""
        let neutralFollowBody = neutralFollowComps.queryItems?.first(where: { $0.name == "body" })?.value ?? ""
        XCTAssertEqual(neutralFollowSubject, "Following up: Systems Intern application")
        XCTAssertTrue(neutralFollowBody.contains("2026-11-28"))
        XCTAssertTrue(neutralFollowBody.contains("Your Name"))

        // 2) With loaded preferences.json profile
        let tempDir = FileManager.default.temporaryDirectory
            .appendingPathComponent("resumeforge-mailto-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: tempDir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: tempDir) }

        let prefsURL = tempDir.appendingPathComponent("preferences.json")
        let prefsJSON = """
        {
          "candidate": {
            "name": "Alex Morgan",
            "email": "alex.morgan@example.com",
            "phone": "+1 555-019-2834",
            "university": "Example University",
            "major": "Computer Science",
            "grad_year": 2027,
            "github": "https://github.com/alexmorgan",
            "portfolio": "https://alexmorgan.dev",
            "highlights": ["Engineered low-latency telemetry daemon in Rust."]
          }
        }
        """
        try Data(prefsJSON.utf8).write(to: prefsURL)
        let profile = CandidateProfile.load(from: prefsURL)

        let customMailto = app.mailtoURL(recipient: "hiring@examplelabs.com", profile: profile)
        let customComps = try XCTUnwrap(URLComponents(url: customMailto!, resolvingAgainstBaseURL: false))
        XCTAssertEqual(customComps.path, "hiring@examplelabs.com")

        let customSubject = customComps.queryItems?.first(where: { $0.name == "subject" })?.value ?? ""
        let customBody = customComps.queryItems?.first(where: { $0.name == "body" })?.value ?? ""
        XCTAssertEqual(customSubject, "Systems Intern Application — Alex Morgan (Class of 2027)")
        XCTAssertTrue(customBody.contains("Alex Morgan"))
        XCTAssertTrue(customBody.contains("https://github.com/alexmorgan"))
        XCTAssertTrue(customBody.contains("https://alexmorgan.dev"))
        XCTAssertTrue(customBody.contains("Email: alex.morgan@example.com | Phone: +1 555-019-2834"))
        XCTAssertTrue(customBody.contains("Engineered low-latency telemetry daemon in Rust."))

        let customFollowUp = app.followUpMailtoURL(profile: profile)
        let customFollowComps = try XCTUnwrap(URLComponents(url: customFollowUp!, resolvingAgainstBaseURL: false))
        let customFollowSubject = customFollowComps.queryItems?.first(where: { $0.name == "subject" })?.value ?? ""
        let customFollowBody = customFollowComps.queryItems?.first(where: { $0.name == "body" })?.value ?? ""
        XCTAssertEqual(customFollowSubject, "Following up: Systems Intern application — Alex Morgan")
        XCTAssertTrue(customFollowBody.contains("https://github.com/alexmorgan"))
        XCTAssertTrue(customFollowBody.contains("Engineered low-latency telemetry daemon in Rust."))
    }

    func testGitHubRepoPRStatusImportanceAndIgnoredDecoding() throws {
        let json = """
        {
          "status": "ok",
          "data": {
            "last_scanned": "2026-12-06T00:00:00",
            "fork_filter_mode": "pr_or_merged",
            "ignored_count": 1,
            "contributed_forks_count": 1,
            "projects": [
              {
                "repo": "example-core",
                "url": "https://gitlab.com/example-org/example-core",
                "is_original": false,
                "is_fork": true,
                "importance": 95,
                "ignored": false,
                "upstream_repo": "example-org/example-core",
                "upstream_stars": 6200,
                "pr_status": "merged",
                "has_upstream_pr": true,
                "prs": [
                  {
                    "number": 1042,
                    "title": "Design tokens",
                    "state": "merged",
                    "merged": true,
                    "url": "https://gitlab.com/example-org/example-core/-/merge_requests/1042"
                  }
                ]
              },
              {
                "repo": "random-fork",
                "url": "https://github.com/alexmorgan/random-fork",
                "is_original": false,
                "is_fork": true,
                "importance": 50,
                "ignored": false,
                "pr_status": "none",
                "has_upstream_pr": false
              },
              {
                "repo": "valkyrie-rv32i-core",
                "url": "https://github.com/alexmorgan/valkyrie-rv32i-core",
                "is_original": true,
                "importance": 25,
                "ignored": true
              }
            ]
          }
        }
        """.data(using: .utf8)!

        let decoded = try JSONDecoder().decode(GitHubReposResponse.self, from: json)
        XCTAssertEqual(decoded.data.projects.count, 3)

        let gitlab = decoded.data.projects[0]
        XCTAssertTrue(gitlab.isFork)
        XCTAssertTrue(gitlab.isContributedFork)
        XCTAssertFalse(gitlab.isIgnored)
        XCTAssertEqual(gitlab.importanceLabel, "Pinned")
        XCTAssertEqual(gitlab.repoBadgeTitle, "PR Merged")
        XCTAssertEqual(gitlab.prs?.first?.isMerged, true)

        let randomFork = decoded.data.projects[1]
        XCTAssertTrue(randomFork.isFork)
        XCTAssertFalse(randomFork.isContributedFork)
        XCTAssertEqual(randomFork.repoBadgeTitle, "Fork (No PR)")

        let ignoredRepo = decoded.data.projects[2]
        XCTAssertFalse(ignoredRepo.isFork)
        XCTAssertTrue(ignoredRepo.isIgnored)
        XCTAssertEqual(ignoredRepo.importanceLabel, "Low")
    }
}
