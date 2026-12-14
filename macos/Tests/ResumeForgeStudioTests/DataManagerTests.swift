import XCTest
@testable import ResumeForgeStudioCore

@MainActor
final class DataManagerTests: XCTestCase {

    private func dateString(daysFromToday offset: Int) -> String {
        let cal = Calendar.current
        let target = cal.date(byAdding: .day, value: offset, to: Date())!
        let df = DateFormatter()
        df.dateFormat = "yyyy-MM-dd"
        return df.string(from: target)
    }

    private func makeSampleManager() -> DataManager {
        let dm = DataManager(autoStart: false)
        dm.applications = [
            Application(
                id: "redbull_1",
                company: "Red Bull Racing",
                role: "Systems Simulation Intern",
                url: "https://redbullracing.com/1",
                location: "Milton Keynes, UK",
                status: "OA_PENDING",
                date_discovered: "2026-11-10",
                oa_deadline: dateString(daysFromToday: 2)
            ),
            Application(
                id: "canonical_1",
                company: "Canonical",
                role: "Software Engineer Intern",
                url: "https://canonical.com/1",
                location: "Remote",
                status: "DISCOVERED",
                date_discovered: "2026-11-20",
                deadline: dateString(daysFromToday: 12)
            ),
            Application(
                id: "cern_1",
                company: "CERN",
                role: "Technical Student",
                url: "https://careers.cern/1",
                location: "Geneva, Switzerland",
                status: "REJECTED",
                date_discovered: "2026-11-01"
            ),
            Application(
                id: "databricks_1",
                company: "Databricks",
                role: "Distributed Systems Intern",
                url: "https://databricks.com/1",
                location: "Amsterdam",
                status: "DISCOVERED",
                date_discovered: "2026-11-25"
            )
        ]
        return dm
    }

    func testFilteringByStatusCategoryAndSearch() {
        let dm = makeSampleManager()

        XCTAssertEqual(dm.filteredApplications.count, 4)

        // Status filter
        dm.selectedFilter = "DISCOVERED"
        XCTAssertEqual(Set(dm.filteredApplications.map(\.id)), ["canonical_1", "databricks_1"])

        // Category filter + status filter
        dm.selectedCategory = "FOSS First"
        XCTAssertEqual(dm.filteredApplications.map(\.id), ["canonical_1"])

        // Reset filters and test search on location
        dm.selectedFilter = "ALL"
        dm.selectedCategory = "ALL"
        dm.searchText = "geneva"
        XCTAssertEqual(dm.filteredApplications.map(\.id), ["cern_1"])

        // Search by role
        dm.searchText = "simulation"
        XCTAssertEqual(dm.filteredApplications.map(\.id), ["redbull_1"])
    }

    func testSortingPlacesUrgentDeadlinesFirstThenNewestDiscovered() {
        let dm = makeSampleManager()
        let ordered = dm.filteredApplications.map(\.id)
        // redbull_1 (due in 2d) -> canonical_1 (due in 12d) -> databricks_1 (no deadline, 2026-11-25) -> cern_1 (no deadline, 2026-11-01)
        XCTAssertEqual(ordered, ["redbull_1", "canonical_1", "databricks_1", "cern_1"])
    }

    func testApplyLocalRepoPreferenceUpdatesSortingSelectedRepoAndIgnoreState() throws {
        let json = """
        {
          "status": "ok",
          "data": {
            "projects": [
              {
                "repo": "alpha-tool",
                "url": "https://github.com/example/alpha-tool",
                "is_original": true,
                "importance": 50,
                "ignored": false,
                "last_pushed": "2026-12-01T00:00:00Z"
              },
              {
                "repo": "beta-fork",
                "url": "https://github.com/example/beta-fork",
                "is_original": false,
                "is_fork": true,
                "importance": 50,
                "ignored": false,
                "pr_status": "merged",
                "has_upstream_pr": true,
                "last_pushed": "2026-11-20T00:00:00Z"
              },
              {
                "repo": "gamma-fork",
                "url": "https://github.com/example/gamma-fork",
                "is_original": false,
                "is_fork": true,
                "importance": 50,
                "ignored": false,
                "pr_status": "none",
                "has_upstream_pr": false,
                "last_pushed": "2026-12-05T00:00:00Z"
              }
            ]
          }
        }
        """.data(using: .utf8)!

        let decoded = try JSONDecoder().decode(GitHubReposResponse.self, from: json)
        let dm = DataManager(autoStart: false)
        dm.githubRepos = decoded.data.projects
        dm.selectedRepo = decoded.data.projects.first

        // Pin alpha-tool to 100 -> stays first and updates selectedRepo
        dm.applyLocalRepoPreference(repo: "alpha-tool", importance: 100, ignored: false)
        XCTAssertEqual(dm.githubRepos.first?.repo, "alpha-tool")
        XCTAssertEqual(dm.selectedRepo?.effectiveImportance, 100)
        XCTAssertEqual(dm.selectedRepo?.importanceLabel, "Pinned")

        // Ignore alpha-tool -> moves to end below active repos
        dm.applyLocalRepoPreference(repo: "alpha-tool", ignored: true)
        XCTAssertEqual(dm.githubRepos.last?.repo, "alpha-tool")
        XCTAssertEqual(dm.selectedRepo?.isIgnored, true)
        XCTAssertEqual(dm.githubRepos.first?.repo, "beta-fork")

        // Restore alpha-tool -> returns to top because importance == 100
        dm.applyLocalRepoPreference(repo: "alpha-tool", ignored: false)
        XCTAssertEqual(dm.githubRepos.first?.repo, "alpha-tool")
        XCTAssertEqual(dm.githubRepos.first?.isIgnored, false)
    }
}
