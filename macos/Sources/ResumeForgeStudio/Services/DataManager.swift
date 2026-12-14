import Foundation
import AppKit
import SwiftUI

@MainActor
public final class DataManager: ObservableObject {
    public static let shared = DataManager()

    @Published public var applications: [Application] = []
    @Published public var selectedApp: Application? = nil
    @Published public var selectedFilter: String = "ALL"
    @Published public var selectedCategory: String = "ALL"
    @Published public var selectedTab: String = "APPLICATIONS" // "APPLICATIONS", "INBOX", or "GITHUB"
    @Published public var searchText: String = ""
    @Published public var showInspector: Bool = true
    @Published public var isScouting: Bool = false
    @Published public var isTailoring: Bool = false
    @Published public var isATSLoading: Bool = false
    @Published public var mutatingKeywords: Set<String> = []
    @Published public var needsRecompile: Bool = false
    @Published public var selectedTemplate: String = UserDefaults.standard.string(forKey: "ResumeForgeSelectedTemplate") ?? "cern" {
        didSet {
            UserDefaults.standard.set(selectedTemplate, forKey: "ResumeForgeSelectedTemplate")
        }
    }
    @Published public var isSyncingGitHub: Bool = false
    @Published public var daemonOnline: Bool = false
    @Published public var stats: [String: Int] = [:]
    @Published public var statusMessage: String? = nil
    @Published public var errorMessage: String? = nil
    @Published public var currentATSResult: ATSResult? = nil
    @Published public var currentDiff: ResumeDiffData? = nil
    @Published public var isDiffPreview: Bool = false
    @Published public var isLoadingDiff: Bool = false
    @Published public var diffTerminalOutput: String? = nil
    @Published public var inboxFeed: [InboxEmail] = []
    @Published public var selectedInboxEmail: InboxEmail? = nil
    @Published public var githubRepos: [GitHubRepo] = []
    @Published public var selectedRepo: GitHubRepo? = nil
    @Published public var githubLastScanned: String? = nil
    @Published public var qaAnswers: [QAAnswer] = []
    @Published public var customBoards: [String: [String]] = [:]
    @Published public var availableProviders: [String] = []

    private let baseURL = URL(string: "http://127.0.0.1:5999")!
    private var pollTimer: Timer?
    private var pollTickCount: Int = 0
    private var atsFetchTask: Task<Void, Never>?
    private var diffFetchTask: Task<Void, Never>?

    private func makeRequest(
        path: String,
        method: String = "GET",
        timeout: TimeInterval = 12,
        jsonBody: Any? = nil
    ) -> URLRequest {
        var request = URLRequest(url: baseURL.appendingPathComponent(path))
        request.httpMethod = method
        request.timeoutInterval = timeout
        if let jsonBody = jsonBody {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try? JSONSerialization.data(withJSONObject: jsonBody)
        }
        return request
    }

    public init(autoStart: Bool = true) {
        guard autoStart else { return }
        Task {
            await fetchApplications()
            await fetchInboxFeed()
            await fetchGitHubRepos()
        }
        startPolling()
    }

    public func startPolling() {
        pollTimer?.invalidate()
        pollTimer = Timer.scheduledTimer(withTimeInterval: 4.0, repeats: true) { [weak self] _ in
            Task { @MainActor [weak self] in
                guard let self = self else { return }
                self.pollTickCount += 1
                if self.mutatingKeywords.isEmpty && !self.isTailoring {
                    await self.fetchApplications(silent: true)
                }
                if self.selectedTab == "INBOX" || self.pollTickCount % 3 == 0 {
                    await self.fetchInboxFeed()
                }
            }
        }
    }

    // MARK: - API Calls

    public func fetchApplications(silent: Bool = false) async {
        let request = makeRequest(path: "api/applications", timeout: 10)
        do {
            let (data, response) = try await URLSession.shared.data(for: request)
            guard let httpResp = response as? HTTPURLResponse, httpResp.statusCode == 200 else {
                self.daemonOnline = false
                return
            }
            self.daemonOnline = true

            struct ResponseData: Codable {
                let status: String
                let applications: [Application]
                let stats: StatsData
            }
            struct StatsData: Codable {
                let total: Int
                let by_status: [String: Int]
            }

            let decoded = try JSONDecoder().decode(ResponseData.self, from: data)
            if silent && (!self.mutatingKeywords.isEmpty || self.isTailoring) {
                return
            }
            if decoded.applications != self.applications {
                self.applications = decoded.applications
            }
            if decoded.stats.by_status != self.stats {
                self.stats = decoded.stats.by_status
            }
            
            if self.selectedApp == nil && !self.applications.isEmpty {
                self.selectApplication(self.applications.first)
            } else if let sel = self.selectedApp,
                      let updated = self.applications.first(where: { $0.id == sel.id }),
                      updated != sel {
                self.selectedApp = updated
            }
        } catch {
            if !silent {
                print("Failed to fetch from daemon: \(error)")
            }
            self.daemonOnline = false
        }
    }

    public func selectApplication(_ app: Application?) {
        atsFetchTask?.cancel()
        diffFetchTask?.cancel()
        self.selectedApp = app
        self.currentATSResult = nil
        self.currentDiff = nil
        self.diffTerminalOutput = nil
        self.needsRecompile = false
        if let app = app {
            atsFetchTask = Task { [weak self] in
                await self?.fetchATSScore(for: app)
            }
        } else {
            self.isATSLoading = false
            self.isLoadingDiff = false
        }
    }

    public func fetchATSScore(for app: Application) async {
        guard !Task.isCancelled else { return }
        self.isATSLoading = true
        self.errorMessage = nil
        let request = makeRequest(
            path: "api/ats_match",
            method: "POST",
            timeout: 15,
            jsonBody: ["id": app.id]
        )

        do {
            let (data, resp) = try await URLSession.shared.data(for: request)
            guard !Task.isCancelled, self.selectedApp?.id == app.id else { return }
            if let http = resp as? HTTPURLResponse {
                if http.statusCode == 200 {
                    let decoded = try JSONDecoder().decode(ATSResult.self, from: data)
                    if self.selectedApp?.id == app.id {
                        self.currentATSResult = decoded
                    }
                } else {
                    if let errDict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                       let msg = errDict["message"] as? String ?? errDict["error"] as? String {
                        self.errorMessage = msg
                    } else {
                        self.errorMessage = "Failed to calculate ATS match (HTTP \(http.statusCode))"
                    }
                }
            }
        } catch {
            if Task.isCancelled || (error as? URLError)?.code == .cancelled {
                self.isATSLoading = false
                return
            }
            print("Error fetching ATS match: \(error)")
            self.errorMessage = "Daemon unreachable: \(error.localizedDescription)"
        }
        if self.selectedApp?.id == app.id {
            self.isATSLoading = false
        }
    }

    public func autoTailor(for app: Application, injectKeywords: [String]? = nil, customJD: String? = nil, template: String? = nil) async {
        self.isTailoring = true
        self.errorMessage = nil
        let activeTemplate = template ?? self.selectedTemplate
        self.statusMessage = "Tailoring & compiling 1-page PDF (\(activeTemplate))..."
        var payload: [String: Any] = ["id": app.id, "template": activeTemplate]
        if let kws = injectKeywords, !kws.isEmpty {
            payload["inject_keywords"] = kws
        }
        if let jd = customJD, !jd.isEmpty {
            payload["job_description"] = jd
        }
        let request = makeRequest(path: "api/auto_tailor", method: "POST", timeout: 30, jsonBody: payload)

        do {
            let (data, resp) = try await URLSession.shared.data(for: request)
            if let http = resp as? HTTPURLResponse {
                if http.statusCode == 200 {
                    let decoded = try JSONDecoder().decode(ATSResult.self, from: data)
                    if self.selectedApp?.id == app.id {
                        self.currentATSResult = decoded
                        self.needsRecompile = false
                    }
                    let timeMs = decoded.compilation_time_ms ?? 0
                    self.statusMessage = String(format: "Tailored (%@) to %d%% in %.1fs", activeTemplate, decoded.match_rate_percent, Double(timeMs) / 1000.0)
                    await fetchApplications(silent: true)
                } else {
                    if let errDict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                       let msg = errDict["message"] as? String ?? errDict["error"] as? String {
                        self.errorMessage = msg
                        self.statusMessage = "Tailoring failed: \(msg)"
                    } else {
                        self.errorMessage = "Auto-tailor compile failed (HTTP \(http.statusCode))"
                        self.statusMessage = "Tailoring failed (HTTP \(http.statusCode))"
                    }
                }
            }
        } catch {
            self.errorMessage = "Network error: \(error.localizedDescription)"
            self.statusMessage = "Error: \(error.localizedDescription)"
        }
        self.isTailoring = false
    }

    private func syncLocalCustomKeywords(appId: String, keywords: [String], resumeStatus: String? = nil) {
        guard let encodedData = try? JSONEncoder().encode(keywords),
              let encodedStr = String(data: encodedData, encoding: .utf8) else { return }
        if let idx = self.applications.firstIndex(where: { $0.id == appId }) {
            self.applications[idx].custom_keywords = encodedStr
            if let st = resumeStatus {
                self.applications[idx].resume_status = st
            }
        }
        if var sel = self.selectedApp, sel.id == appId {
            sel.custom_keywords = encodedStr
            if let st = resumeStatus {
                sel.resume_status = st
            }
            self.selectedApp = sel
        }
    }

    public func injectKeyword(app: Application, keyword: String) async {
        let trimmed = keyword.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, !self.mutatingKeywords.contains(trimmed) else { return }
        self.mutatingKeywords.insert(trimmed)
        defer { self.mutatingKeywords.remove(trimmed) }

        self.errorMessage = nil
        self.statusMessage = "Adding '\(trimmed)'..."

        let currentKeywords = self.applications.first(where: { $0.id == app.id })?.customKeywordsList ?? app.customKeywordsList
        var optimistic = currentKeywords
        if !optimistic.contains(where: { $0.caseInsensitiveCompare(trimmed) == .orderedSame }) {
            optimistic.append(trimmed)
        }
        syncLocalCustomKeywords(appId: app.id, keywords: optimistic)

        let previousATS = (self.selectedApp?.id == app.id) ? self.currentATSResult : nil
        if var optATS = previousATS {
            optATS.custom_keywords = optimistic
            optATS.missing_keywords = optATS.missing_keywords?.filter { $0.caseInsensitiveCompare(trimmed) != .orderedSame }
            optATS.required_missing = optATS.required_missing?.filter { $0.caseInsensitiveCompare(trimmed) != .orderedSame }
            optATS.preferred_missing = optATS.preferred_missing?.filter { $0.caseInsensitiveCompare(trimmed) != .orderedSame }
            var matched = optATS.matched_keywords ?? []
            if !matched.contains(where: { $0.caseInsensitiveCompare(trimmed) == .orderedSame }) {
                matched.append(trimmed)
            }
            optATS.matched_keywords = matched
            self.currentATSResult = optATS
        }

        let endpoint = baseURL.appendingPathComponent("api/ats_inject_keyword")
        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.timeoutInterval = 12
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        let payload: [String: Any] = [
            "id": app.id,
            "keyword": trimmed,
            "template": self.selectedTemplate,
            "compile": false
        ]
        do {
            request.httpBody = try JSONSerialization.data(withJSONObject: payload)
            let (data, resp) = try await URLSession.shared.data(for: request)
            if let http = resp as? HTTPURLResponse {
                if http.statusCode == 200 {
                    let decoded = try JSONDecoder().decode(ATSResult.self, from: data)
                    if self.selectedApp?.id == app.id {
                        self.currentATSResult = decoded
                        self.needsRecompile = true
                    }
                    syncLocalCustomKeywords(
                        appId: app.id,
                        keywords: decoded.custom_keywords ?? optimistic,
                        resumeStatus: decoded.resume_status
                    )
                    self.statusMessage = "Added '\(trimmed)' · Match \(decoded.match_rate_percent)% (Click Tailor & Compile to update PDF)"
                } else {
                    syncLocalCustomKeywords(appId: app.id, keywords: currentKeywords)
                    if let prev = previousATS, self.selectedApp?.id == app.id {
                        self.currentATSResult = prev
                    }
                    if let errDict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                       let msg = errDict["message"] as? String ?? errDict["error"] as? String {
                        self.errorMessage = msg
                        self.statusMessage = "Failed adding keyword: \(msg)"
                    } else {
                        self.errorMessage = "Failed to inject keyword (HTTP \(http.statusCode))"
                        self.statusMessage = "Failed adding keyword (HTTP \(http.statusCode))"
                    }
                }
            }
        } catch {
            syncLocalCustomKeywords(appId: app.id, keywords: currentKeywords)
            if let prev = previousATS, self.selectedApp?.id == app.id {
                self.currentATSResult = prev
            }
            self.errorMessage = "Network error: \(error.localizedDescription)"
            self.statusMessage = "Failed adding keyword: \(error.localizedDescription)"
        }
    }

    public func removeKeyword(app: Application, keyword: String) async {
        let trimmed = keyword.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, !self.mutatingKeywords.contains(trimmed) else { return }
        self.mutatingKeywords.insert(trimmed)
        defer { self.mutatingKeywords.remove(trimmed) }

        self.errorMessage = nil
        self.statusMessage = "Removing '\(trimmed)'..."

        let currentKeywords = self.applications.first(where: { $0.id == app.id })?.customKeywordsList ?? app.customKeywordsList
        let optimistic = currentKeywords.filter { $0.caseInsensitiveCompare(trimmed) != .orderedSame }
        syncLocalCustomKeywords(appId: app.id, keywords: optimistic)

        let previousATS = (self.selectedApp?.id == app.id) ? self.currentATSResult : nil
        if var optATS = previousATS {
            optATS.custom_keywords = optimistic
            optATS.matched_keywords = optATS.matched_keywords?.filter { $0.caseInsensitiveCompare(trimmed) != .orderedSame }
            self.currentATSResult = optATS
        }

        let endpoint = baseURL.appendingPathComponent("api/ats_remove_keyword")
        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.timeoutInterval = 12
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        let payload: [String: Any] = [
            "id": app.id,
            "keyword": trimmed,
            "template": self.selectedTemplate,
            "compile": false
        ]
        do {
            request.httpBody = try JSONSerialization.data(withJSONObject: payload)
            let (data, resp) = try await URLSession.shared.data(for: request)
            if let http = resp as? HTTPURLResponse {
                if http.statusCode == 200 {
                    let decoded = try JSONDecoder().decode(ATSResult.self, from: data)
                    if self.selectedApp?.id == app.id {
                        self.currentATSResult = decoded
                        self.needsRecompile = true
                    }
                    syncLocalCustomKeywords(
                        appId: app.id,
                        keywords: decoded.custom_keywords ?? optimistic,
                        resumeStatus: decoded.resume_status
                    )
                    self.statusMessage = "Removed '\(trimmed)' · Match \(decoded.match_rate_percent)% (Click Tailor & Compile to update PDF)"
                } else {
                    syncLocalCustomKeywords(appId: app.id, keywords: currentKeywords)
                    if let prev = previousATS, self.selectedApp?.id == app.id {
                        self.currentATSResult = prev
                    }
                    if let errDict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                       let msg = errDict["message"] as? String ?? errDict["error"] as? String {
                        self.errorMessage = msg
                        self.statusMessage = "Failed removing keyword: \(msg)"
                    } else {
                        self.errorMessage = "Failed to remove keyword (HTTP \(http.statusCode))"
                        self.statusMessage = "Failed removing keyword (HTTP \(http.statusCode))"
                    }
                }
            }
        } catch {
            syncLocalCustomKeywords(appId: app.id, keywords: currentKeywords)
            if let prev = previousATS, self.selectedApp?.id == app.id {
                self.currentATSResult = prev
            }
            self.errorMessage = "Network error: \(error.localizedDescription)"
            self.statusMessage = "Failed removing keyword: \(error.localizedDescription)"
        }
    }

    @discardableResult
    public func updateJobDescription(app: Application, jd: String) async -> Bool {
        self.isTailoring = true
        self.errorMessage = nil
        self.statusMessage = "Applying JD & recalculating match..."
        let payload: [String: Any] = ["id": app.id, "job_description": jd, "template": self.selectedTemplate]
        let request = makeRequest(path: "api/application/update_jd", method: "POST", timeout: 30, jsonBody: payload)
        var succeeded = false
        do {
            let (data, resp) = try await URLSession.shared.data(for: request)
            if let http = resp as? HTTPURLResponse {
                if http.statusCode == 200 {
                    let decoded = try JSONDecoder().decode(ATSResult.self, from: data)
                    if self.selectedApp?.id == app.id {
                        self.currentATSResult = decoded
                        self.needsRecompile = false
                    }
                    self.statusMessage = "Custom JD applied · Match \(decoded.match_rate_percent)%"
                    await fetchApplications(silent: true)
                    succeeded = true
                } else {
                    if let errDict = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                       let msg = errDict["message"] as? String ?? errDict["error"] as? String {
                        self.errorMessage = msg
                        self.statusMessage = "Custom JD failed: \(msg)"
                    } else {
                        self.errorMessage = "Failed to update JD (HTTP \(http.statusCode))"
                        self.statusMessage = "Custom JD failed (HTTP \(http.statusCode))"
                    }
                }
            }
        } catch {
            self.errorMessage = "Network error: \(error.localizedDescription)"
            self.statusMessage = "Update failed: \(error.localizedDescription)"
        }
        self.isTailoring = false
        return succeeded
    }

    public func fetchInboxFeed() async {
        let request = makeRequest(path: "api/inbox", timeout: 10)
        do {
            let (data, response) = try await URLSession.shared.data(for: request)
            guard let httpResp = response as? HTTPURLResponse, httpResp.statusCode == 200 else { return }

            struct InboxResponse: Codable {
                let status: String
                let feed: [InboxEmail]
            }

            let decoded = try JSONDecoder().decode(InboxResponse.self, from: data)
            if decoded.feed != self.inboxFeed {
                self.inboxFeed = decoded.feed
            }
            if let currentId = self.selectedInboxEmail?.id,
               let refreshed = decoded.feed.first(where: { $0.id == currentId }),
               refreshed != self.selectedInboxEmail {
                self.selectedInboxEmail = refreshed
            } else if self.selectedInboxEmail == nil {
                self.selectedInboxEmail = decoded.feed.first
            }
        } catch {
            // Non-critical
        }
    }

    public func fetchResumeDiff(for app: Application) async {
        diffFetchTask?.cancel()
        let task = Task<Void, Never> { [weak self] in
            guard let self = self, !Task.isCancelled else { return }
            self.isLoadingDiff = true
            defer {
                if self.selectedApp?.id == app.id || self.selectedApp == nil {
                    self.isLoadingDiff = false
                }
            }
            let request = self.makeRequest(path: "api/resume/diff", method: "POST", timeout: 12, jsonBody: ["id": app.id])

            do {
                let (data, response) = try await URLSession.shared.data(for: request)
                guard !Task.isCancelled, self.selectedApp?.id == app.id else { return }
                guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                    let code = (response as? HTTPURLResponse)?.statusCode ?? 0
                    self.errorMessage = "Failed to load resume diff (HTTP \(code))"
                    return
                }
                let decoded = try JSONDecoder().decode(ResumeDiffResponse.self, from: data)
                if self.selectedApp?.id == app.id {
                    self.currentDiff = decoded.diff
                    self.isDiffPreview = decoded.is_preview ?? false
                    self.diffTerminalOutput = decoded.terminal
                }
            } catch {
                if Task.isCancelled || (error as? URLError)?.code == .cancelled {
                    return
                }
                self.errorMessage = "Failed to fetch resume diff: \(error.localizedDescription)"
                print("Failed to fetch resume diff: \(error)")
            }
        }
        diffFetchTask = task
        await task.value
    }

    public func fetchGitHubRepos() async {
        let request = makeRequest(path: "api/github/repos", timeout: 10)
        do {
            let (data, response) = try await URLSession.shared.data(for: request)
            guard let httpResp = response as? HTTPURLResponse, httpResp.statusCode == 200 else { return }
            let decoded = try JSONDecoder().decode(GitHubReposResponse.self, from: data)
            self.githubRepos = decoded.data.projects
            self.githubLastScanned = decoded.data.last_scanned
            if let sel = self.selectedRepo,
               let updated = self.githubRepos.first(where: { $0.repo == sel.repo }) {
                self.selectedRepo = updated
            } else {
                self.selectedRepo = self.githubRepos.first
            }
        } catch {
            print("Error fetching github repos: \(error)")
        }
    }

    public func triggerGitHubScan(fetchAll: Bool = true) async {
        self.isSyncingGitHub = true
        self.errorMessage = nil
        self.statusMessage = fetchAll
            ? "🔍 Fetching all GitHub repositories & checking upstream PRs..."
            : "🔍 Scanning GitHub account for new projects & commits..."
        let request = makeRequest(
            path: "api/github/scan",
            method: "POST",
            timeout: 30,
            jsonBody: ["fetch_all": fetchAll]
        )
        do {
            let (data, resp) = try await URLSession.shared.data(for: request)
            if let http = resp as? HTTPURLResponse {
                if http.statusCode == 200 {
                    self.statusMessage = "✓ GitHub repositories synced!"
                    await fetchGitHubRepos()
                    if let sel = self.selectedApp {
                        await fetchATSScore(for: sel)
                    }
                } else {
                    let msg = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["error"] as? String
                        ?? "GitHub sync failed (HTTP \(http.statusCode))"
                    self.errorMessage = msg
                    self.statusMessage = "GitHub sync failed: \(msg)"
                }
            }
        } catch {
            print("Error triggering github scan: \(error)")
            self.errorMessage = "GitHub sync failed: \(error.localizedDescription)"
            self.statusMessage = "GitHub sync failed: \(error.localizedDescription)"
        }
        self.isSyncingGitHub = false
    }

    public func applyLocalRepoPreference(repo: String, importance: Int? = nil, ignored: Bool? = nil) {
        guard let idx = self.githubRepos.firstIndex(where: { $0.repo == repo }) else { return }
        var updated = self.githubRepos[idx]
        if let importance = importance {
            updated.importance = max(0, min(100, importance))
        }
        if let ignored = ignored {
            updated.ignored = ignored
        }
        self.githubRepos[idx] = updated
        if self.selectedRepo?.repo == repo {
            self.selectedRepo = updated
        }
        self.githubRepos.sort { lhs, rhs in
            if lhs.isIgnored != rhs.isIgnored { return !lhs.isIgnored }
            if lhs.effectiveImportance != rhs.effectiveImportance {
                return lhs.effectiveImportance > rhs.effectiveImportance
            }
            if lhs.isContributedFork != rhs.isContributedFork {
                return lhs.isContributedFork
            }
            return (lhs.last_pushed ?? "") > (rhs.last_pushed ?? "")
        }
    }

    public func updateRepoPreference(repo: String, importance: Int? = nil, ignored: Bool? = nil) async {
        let previousRepos = self.githubRepos
        let previousSelected = self.selectedRepo
        applyLocalRepoPreference(repo: repo, importance: importance, ignored: ignored)

        var body: [String: Any] = ["repo": repo]
        if let importance = importance { body["importance"] = max(0, min(100, importance)) }
        if let ignored = ignored { body["ignored"] = ignored }
        let request = makeRequest(path: "api/github/preferences", method: "POST", timeout: 12, jsonBody: body)

        do {
            let (data, resp) = try await URLSession.shared.data(for: request)
            if let http = resp as? HTTPURLResponse, http.statusCode == 200 {
                if let ignored = ignored {
                    self.statusMessage = ignored ? "Ignored \(repo) from tailoring" : "Restored \(repo) to active repos"
                } else if let importance = importance {
                    self.statusMessage = "Updated \(repo) importance to \(max(0, min(100, importance)))"
                }
                await fetchApplications(silent: true)
                if let sel = self.selectedApp {
                    await fetchATSScore(for: sel)
                }
            } else {
                self.githubRepos = previousRepos
                self.selectedRepo = previousSelected
                let msg = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["error"] as? String
                    ?? "Failed to save repo preference"
                self.errorMessage = msg
                self.statusMessage = "Preference update failed: \(msg)"
            }
        } catch {
            self.githubRepos = previousRepos
            self.selectedRepo = previousSelected
            self.errorMessage = "Failed to save repo preference: \(error.localizedDescription)"
            self.statusMessage = "Preference update failed: \(error.localizedDescription)"
            print("Error updating repo preference: \(error)")
        }
    }

    public func transitionStatus(app: Application, to newStatus: String) async {
        let payload: [String: Any] = [
            "id": app.id,
            "url": app.url,
            "company": app.company,
            "role": app.role,
            "status": newStatus.uppercased()
        ]
        let request = makeRequest(path: "api/transition", method: "POST", timeout: 12, jsonBody: payload)

        do {
            let (data, resp) = try await URLSession.shared.data(for: request)
            if let http = resp as? HTTPURLResponse {
                if http.statusCode == 200 {
                    self.statusMessage = "✓ Marked as \(newStatus.uppercased())"
                    await fetchApplications()
                } else {
                    let msg = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["error"] as? String
                        ?? "Status transition failed (HTTP \(http.statusCode))"
                    self.errorMessage = msg
                    self.statusMessage = msg
                }
            }
        } catch {
            self.errorMessage = "Error transitioning status: \(error.localizedDescription)"
            self.statusMessage = "Status update failed"
            print("Error transitioning status: \(error)")
        }
    }

    @discardableResult
    public func setDeadline(app: Application, dateString: String, isOA: Bool) async -> Bool {
        let payload: [String: Any] = [
            "id": app.id,
            "deadline": dateString,
            "type": isOA ? "oa" : "application"
        ]
        let request = makeRequest(path: "api/deadline", method: "POST", timeout: 12, jsonBody: payload)

        do {
            let (data, resp) = try await URLSession.shared.data(for: request)
            if let http = resp as? HTTPURLResponse {
                if http.statusCode == 200 {
                    self.statusMessage = "✓ Deadline saved for \(app.company)"
                    await fetchApplications()
                    return true
                } else {
                    let msg = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["error"] as? String
                        ?? "Failed to save deadline (HTTP \(http.statusCode))"
                    self.errorMessage = msg
                    self.statusMessage = msg
                }
            }
        } catch {
            self.errorMessage = "Error saving deadline: \(error.localizedDescription)"
            self.statusMessage = "Failed to save deadline"
            print("Error saving deadline: \(error)")
        }
        return false
    }

    public func triggerScout() async {
        self.isScouting = true
        self.errorMessage = nil
        self.statusMessage = "⚡ Scouring ATS feeds & compiling PDFs..."
        let request = makeRequest(path: "api/scout", method: "POST", timeout: 45)

        do {
            let (data, resp) = try await URLSession.shared.data(for: request)
            if let http = resp as? HTTPURLResponse {
                if http.statusCode == 200 {
                    try await Task.sleep(nanoseconds: 4_000_000_000)
                    await fetchApplications()
                    self.statusMessage = "✓ Scout complete!"
                } else {
                    let msg = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["error"] as? String
                        ?? "Scout failed (HTTP \(http.statusCode))"
                    self.errorMessage = msg
                    self.statusMessage = msg
                }
            }
        } catch {
            self.errorMessage = "Scout error: \(error.localizedDescription)"
            self.statusMessage = "Scout failed: \(error.localizedDescription)"
            print("Error triggering scout: \(error)")
        }
        self.isScouting = false
    }

    // MARK: - Filtering

    public var filteredApplications: [Application] {
        var list = applications

        // Status Filter
        if selectedFilter != "ALL" {
            list = list.filter { $0.status.uppercased() == selectedFilter.uppercased() }
        }

        // Category Filter
        if selectedCategory != "ALL" {
            list = list.filter { $0.category == selectedCategory }
        }

        // Search Filter
        if !searchText.isEmpty {
            let q = searchText.lowercased()
            list = list.filter {
                $0.company.lowercased().contains(q) ||
                $0.role.lowercased().contains(q) ||
                ($0.location?.lowercased().contains(q) ?? false)
            }
        }

        // Sort: Urgent deadlines first, then newest
        return list.sorted { a, b in
            if let da = a.daysUntilDeadline, let db = b.daysUntilDeadline {
                return da < db
            }
            if a.daysUntilDeadline != nil { return true }
            if b.daysUntilDeadline != nil { return false }
            return (a.date_discovered ?? "") > (b.date_discovered ?? "")
        }
    }

    public func openInZen(url: String) {
        guard let u = URL(string: url) else { return }
        NSWorkspace.shared.open(u)
    }

    public func openMailto(app: Application, recipient: String? = nil) {
        guard let u = app.mailtoURL(recipient: recipient) else { return }
        NSWorkspace.shared.open(u)
    }

    public func openFollowUp(app: Application, recipient: String? = nil) {
        guard let u = app.followUpMailtoURL(recipient: recipient) else { return }
        NSWorkspace.shared.open(u)
    }

    public func revealPDF(path: String) {
        guard !path.isEmpty && FileManager.default.fileExists(atPath: path) else { return }
        NSWorkspace.shared.selectFile(path, inFileViewerRootedAtPath: "")
    }

    // MARK: - Q&A Bank & Custom Job Boards

    public func fetchQAAnswers() async {
        let req = makeRequest(path: "api/qa", timeout: 10)
        do {
            let (data, resp) = try await URLSession.shared.data(for: req)
            guard let http = resp as? HTTPURLResponse, http.statusCode == 200 else { return }
            struct QAResp: Codable { let answers: [QAAnswer]? }
            let decoded = try JSONDecoder().decode(QAResp.self, from: data)
            self.qaAnswers = decoded.answers ?? []
        } catch {}
    }

    public func saveQAAnswer(key: String, pattern: String, answer: String, category: String = "general") async {
        let req = makeRequest(
            path: "api/qa",
            method: "POST",
            timeout: 10,
            jsonBody: ["question_key": key, "pattern": pattern, "answer": answer, "category": category]
        )
        do {
            let (_, resp) = try await URLSession.shared.data(for: req)
            if let http = resp as? HTTPURLResponse, http.statusCode == 200 {
                await fetchQAAnswers()
                self.statusMessage = "Saved Q&A rule '\(key)'"
            }
        } catch {
            self.errorMessage = "Failed saving Q&A: \(error.localizedDescription)"
        }
    }

    public func deleteQAAnswer(key: String) async {
        let req = makeRequest(path: "api/qa/delete", method: "POST", timeout: 10, jsonBody: ["question_key": key])
        do {
            let (_, resp) = try await URLSession.shared.data(for: req)
            if let http = resp as? HTTPURLResponse, http.statusCode == 200 {
                await fetchQAAnswers()
            }
        } catch {
            self.errorMessage = "Failed deleting Q&A: \(error.localizedDescription)"
        }
    }

    public func fetchBoards() async {
        let req = makeRequest(path: "api/boards", timeout: 10)
        do {
            let (data, resp) = try await URLSession.shared.data(for: req)
            guard let http = resp as? HTTPURLResponse, http.statusCode == 200 else { return }
            if let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                if let provs = obj["providers"] as? [String] {
                    self.availableProviders = provs
                }
                if let rawBoards = obj["boards"] as? [String: [Any]] {
                    var mapped: [String: [String]] = [:]
                    for (k, arr) in rawBoards {
                        mapped[k] = arr.map { item in
                            if let s = item as? String { return s }
                            if let d = item as? [String: Any] {
                                return (d["name"] as? String) ?? (d["company"] as? String) ?? (d["id"] as? String) ?? (d["token"] as? String) ?? (d["url"] as? String) ?? "\(d)"
                            }
                            return "\(item)"
                        }
                    }
                    self.customBoards = mapped
                }
            }
        } catch {}
    }

    public func addBoard(provider: String, slug: String) async {
        let req = makeRequest(path: "api/boards", method: "POST", timeout: 10, jsonBody: ["provider": provider, "slug": slug])
        do {
            let (_, resp) = try await URLSession.shared.data(for: req)
            if let http = resp as? HTTPURLResponse, http.statusCode == 200 {
                await fetchBoards()
                self.statusMessage = "Added \(provider) board '\(slug)'"
            }
        } catch {
            self.errorMessage = "Failed adding board: \(error.localizedDescription)"
        }
    }

    public func removeBoard(provider: String, slug: String) async {
        let req = makeRequest(path: "api/boards/delete", method: "POST", timeout: 10, jsonBody: ["provider": provider, "slug": slug])
        do {
            let (_, resp) = try await URLSession.shared.data(for: req)
            if let http = resp as? HTTPURLResponse, http.statusCode == 200 {
                await fetchBoards()
            }
        } catch {
            self.errorMessage = "Failed removing board: \(error.localizedDescription)"
        }
    }
}
