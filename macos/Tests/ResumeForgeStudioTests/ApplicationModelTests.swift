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
            "username": "kanishk-upadhyay",
            "total_projects": 2,
            "projects": [
              {
                "repo": "resume-forge",
                "url": "https://github.com/kanishk-upadhyay/resume-forge",
                "is_original": true,
                "category": "compilers_tooling",
                "primary_language": "Python",
                "topics": ["python", "latex"],
                "stars": 12,
                "ats_bullets": ["Built AST compiler"]
              },
              {
                "repo": "TetherKit",
                "url": "https://github.com/kanishk-upadhyay/TetherKit",
                "is_original": false,
                "category": "systems_software",
                "primary_language": "C++",
                "topics": ["libusb", "rndis"],
                "stars": 140,
                "ats_bullets": ["Slashed CPU from 100.5% to 0.1%"]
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
          "tailored_open_source": ["TetherKit (Upstream Contributor)"]
        }
        """.data(using: .utf8)!

        let full = try JSONDecoder().decode(ATSResult.self, from: fullJSON)
        XCTAssertEqual(full.pillars?.core_tech, 95)
        XCTAssertEqual(full.tailored_open_source?.first, "TetherKit (Upstream Contributor)")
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
                "name": "OZ Media",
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
                "project": "GitLab Core",
                "status": "added",
                "bullets": [{"status": "added", "new": "Merged MR !179636"}]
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
        XCTAssertEqual(resp.diff?.open_source?.first?.project, "GitLab Core")
    }
}
