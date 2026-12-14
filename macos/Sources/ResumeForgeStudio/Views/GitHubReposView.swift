import SwiftUI
import AppKit

// MARK: - Column 2: Repositories List
public struct GitHubRepoListView: View {
    @ObservedObject private var dataManager = DataManager.shared
    @State private var searchFilter: String = ""
    @State private var selectedCategory: String = "ALL"

    public init() {}

    private var ignoredCount: Int {
        dataManager.githubRepos.filter { $0.isIgnored }.count
    }

    private var filteredRepos: [GitHubRepo] {
        var list = dataManager.githubRepos

        switch selectedCategory {
        case "IGNORED":
            list = list.filter { $0.isIgnored }
        case "ALL_FORKS":
            list = list.filter { !$0.isIgnored && $0.isFork }
        case "CONTRIBUTED_PRS":
            list = list.filter { !$0.isIgnored && $0.isContributedFork }
        case "ORIGINALS":
            list = list.filter { !$0.isIgnored && !$0.isFork }
        case "SYSTEMS":
            list = list.filter { repo in
                guard !repo.isIgnored && (!repo.isFork || repo.isContributedFork || repo.effectiveImportance >= 75) else { return false }
                let cat = (repo.category ?? "").lowercased()
                let name = repo.repo.lowercased()
                return cat.contains("system") || cat.contains("driver") || cat.contains("kernel") || cat.contains("embedded") || name.contains("driver") || name.contains("kernel") || name.contains("core")
            }
        case "APPS":
            list = list.filter { repo in
                guard !repo.isIgnored && (!repo.isFork || repo.isContributedFork || repo.effectiveImportance >= 75) else { return false }
                let cat = (repo.category ?? "").lowercased()
                let name = repo.repo.lowercased()
                return cat.contains("app") || cat.contains("fullstack") || cat.contains("web") || name.contains("web") || name.contains("app") || name.contains("resume")
            }
        default: // "ALL"
            list = list.filter { repo in
                !repo.isIgnored && (!repo.isFork || repo.isContributedFork || repo.effectiveImportance >= 75)
            }
        }

        if !searchFilter.isEmpty {
            let q = searchFilter.lowercased()
            list = list.filter { repo in
                repo.repo.lowercased().contains(q) ||
                (repo.primary_language?.lowercased().contains(q) ?? false) ||
                (repo.category?.lowercased().contains(q) ?? false) ||
                (repo.upstream_repo?.lowercased().contains(q) ?? false) ||
                (repo.ats_bullets?.contains(where: { $0.lowercased().contains(q) }) ?? false)
            }
        }

        return list
    }

    public var body: some View {
        VStack(spacing: 0) {
            // Header Bar & Search
            VStack(spacing: 8) {
                HStack {
                    HStack(spacing: 6) {
                        Image(systemName: "curlybraces.square.fill")
                            .foregroundStyle(.purple)
                        VStack(alignment: .leading, spacing: 1) {
                            Text("GitHub Context Repos")
                                .font(.headline)
                                .fontWeight(.bold)
                            if let scanned = dataManager.githubLastScanned, !scanned.isEmpty {
                                Text("Synced \(formatGitHubDate(scanned))")
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                            }
                        }
                    }
                    Spacer()
                    Button(action: {
                        Task { await dataManager.triggerGitHubScan(fetchAll: true) }
                    }) {
                        HStack(spacing: 4) {
                            if dataManager.isSyncingGitHub {
                                ProgressView().controlSize(.mini)
                            } else {
                                Image(systemName: "arrow.triangle.2.circlepath")
                                    .font(.caption2)
                            }
                            Text(dataManager.isSyncingGitHub ? "Syncing..." : "Fetch All")
                                .font(.caption2)
                                .fontWeight(.semibold)
                        }
                    }
                    .buttonStyle(.bordered)
                    .controlSize(.small)
                    .disabled(dataManager.isSyncingGitHub)
                    .help("Fetch all repositories from GitHub and inspect fork PR statuses")

                    Text("\(filteredRepos.count)")
                        .font(.caption2)
                        .fontWeight(.bold)
                        .monospacedDigit()
                        .padding(.horizontal, 6)
                        .padding(.vertical, 2)
                        .background(Capsule().fill(Color.purple.opacity(0.15)))
                        .foregroundStyle(.purple)
                }

                // Search field
                HStack(spacing: 6) {
                    Image(systemName: "magnifyingglass")
                        .foregroundStyle(.secondary)
                    TextField("Filter repos, languages...", text: $searchFilter)
                        .textFieldStyle(.plain)
                    if !searchFilter.isEmpty {
                        Button(action: { searchFilter = "" }) {
                            Image(systemName: "xmark.circle.fill")
                                .foregroundStyle(.secondary)
                        }
                        .buttonStyle(.plain)
                        .contentShape(Rectangle())
                    }
                }
                .padding(.horizontal, 8)
                .padding(.vertical, 5)
                .background(Color(NSColor.controlBackgroundColor))
                .cornerRadius(6)

                // Category filter chips
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 5) {
                        RepoCategoryPill(title: "All", isSelected: selectedCategory == "ALL") {
                            selectedCategory = "ALL"
                        }
                        RepoCategoryPill(title: "Originals", isSelected: selectedCategory == "ORIGINALS") {
                            selectedCategory = "ORIGINALS"
                        }
                        RepoCategoryPill(title: "Contributed PRs", isSelected: selectedCategory == "CONTRIBUTED_PRS") {
                            selectedCategory = "CONTRIBUTED_PRS"
                        }
                        RepoCategoryPill(title: "All Forks", isSelected: selectedCategory == "ALL_FORKS") {
                            selectedCategory = "ALL_FORKS"
                        }
                        RepoCategoryPill(title: "Systems", isSelected: selectedCategory == "SYSTEMS") {
                            selectedCategory = "SYSTEMS"
                        }
                        RepoCategoryPill(title: "Apps", isSelected: selectedCategory == "APPS") {
                            selectedCategory = "APPS"
                        }
                        if ignoredCount > 0 || selectedCategory == "IGNORED" {
                            RepoCategoryPill(title: "Ignored (\(ignoredCount))", isSelected: selectedCategory == "IGNORED") {
                                selectedCategory = "IGNORED"
                            }
                        }
                    }
                }
            }
            .padding(10)
            .background(Color(NSColor.windowBackgroundColor))

            Divider()

            // Repos list
            if filteredRepos.isEmpty {
                VStack(spacing: 10) {
                    Spacer()
                    Image(systemName: "tray")
                        .font(.system(size: 36))
                        .foregroundStyle(.secondary)
                    Text("No Repositories Found")
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                    if dataManager.githubRepos.isEmpty {
                        Button(action: {
                            Task { await dataManager.triggerGitHubScan() }
                        }) {
                            Label(dataManager.isSyncingGitHub ? "Scanning..." : "Scan GitHub Now", systemImage: "arrow.triangle.2.circlepath")
                                .font(.caption)
                        }
                        .buttonStyle(.bordered)
                        .disabled(dataManager.isSyncingGitHub)
                    } else if selectedCategory != "ALL" || !searchFilter.isEmpty {
                        Button("Show All Active Repos") {
                            selectedCategory = "ALL"
                            searchFilter = ""
                        }
                        .font(.caption)
                        .buttonStyle(.bordered)
                    } else {
                        Button("Browse All Forks") {
                            selectedCategory = "ALL_FORKS"
                        }
                        .font(.caption)
                        .buttonStyle(.bordered)
                    }
                    Spacer()
                }
            } else {
                List(filteredRepos, id: \.id, selection: Binding(
                    get: { dataManager.selectedRepo },
                    set: { dataManager.selectedRepo = $0 }
                )) { repo in
                    RepoRowView(repo: repo)
                        .tag(repo)
                        .padding(.vertical, 3)
                        .contextMenu {
                            Button("Pin to Top (100)") {
                                Task { await dataManager.updateRepoPreference(repo: repo.repo, importance: 100, ignored: false) }
                            }
                            Button("High Importance (75)") {
                                Task { await dataManager.updateRepoPreference(repo: repo.repo, importance: 75, ignored: false) }
                            }
                            Button("Normal Importance (50)") {
                                Task { await dataManager.updateRepoPreference(repo: repo.repo, importance: 50) }
                            }
                            Button("Low Importance (25)") {
                                Task { await dataManager.updateRepoPreference(repo: repo.repo, importance: 25) }
                            }
                            Divider()
                            Button(repo.isIgnored ? "Restore to Active Repos" : "Ignore from Tailoring") {
                                Task { await dataManager.updateRepoPreference(repo: repo.repo, ignored: !repo.isIgnored) }
                            }
                        }
                }
                .listStyle(.plain)
            }
        }
        .frame(minWidth: 260, idealWidth: 300)
    }
}

// Compact row for the list view
private struct RepoRowView: View {
    let repo: GitHubRepo

    private var repoIcon: String {
        let cat = (repo.category ?? "").lowercased()
        if cat.contains("driver") || cat.contains("system") || cat.contains("kernel") {
            return "cpu.fill"
        }
        if repo.isFork || cat.contains("foss") || cat.contains("open_source") {
            return "shippingbox.fill"
        }
        return "laptopcomputer"
    }

    private var repoIconColor: Color {
        let cat = (repo.category ?? "").lowercased()
        if cat.contains("driver") || cat.contains("system") || cat.contains("kernel") { return .blue }
        if repo.isFork || cat.contains("foss") || cat.contains("open_source") { return .orange }
        return .purple
    }

    private var badgeColor: Color {
        if !repo.isFork { return .green }
        switch (repo.pr_status ?? "").lowercased() {
        case "merged": return .green
        case "open": return .blue
        case "closed", "none": return .secondary
        default: return .purple
        }
    }

    private var displayStars: Int {
        if repo.isFork, let upStars = repo.upstream_stars, upStars > 0 {
            return upStars
        }
        return repo.stars ?? 0
    }

    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: repoIcon)
                .font(.headline)
                .foregroundStyle(repo.isIgnored ? .secondary : repoIconColor)

            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 6) {
                    Text(repo.repo)
                        .font(.subheadline)
                        .fontWeight(.semibold)
                        .foregroundStyle(repo.isIgnored ? .secondary : .primary)
                        .lineLimit(1)

                    Text(repo.repoBadgeTitle)
                        .font(.system(size: 8.5, weight: .semibold))
                        .padding(.horizontal, 4.5)
                        .padding(.vertical, 1.5)
                        .background(badgeColor.opacity(0.14))
                        .foregroundStyle(badgeColor)
                        .cornerRadius(3)

                    if !repo.isIgnored && repo.effectiveImportance != 50 {
                        Text(repo.importanceLabel)
                            .font(.system(size: 8, weight: .bold))
                            .padding(.horizontal, 4)
                            .padding(.vertical, 1)
                            .background((repo.effectiveImportance >= 75 ? Color.orange : Color.secondary).opacity(0.15))
                            .foregroundStyle(repo.effectiveImportance >= 75 ? .orange : .secondary)
                            .cornerRadius(3)
                    }
                }

                HStack(spacing: 6) {
                    if let lang = repo.primary_language, !lang.isEmpty {
                        Text(lang)
                            .font(.caption2)
                            .foregroundStyle(.blue)
                    }

                    if let bullets = repo.ats_bullets, !bullets.isEmpty {
                        Text("•")
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                        Text("\(bullets.count) XYZ bullets")
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                    }
                }
            }

            Spacer()

            if displayStars > 0 {
                HStack(spacing: 2) {
                    Image(systemName: "star.fill")
                        .font(.system(size: 8))
                        .foregroundStyle(.yellow)
                    Text("\(displayStars)")
                        .font(.caption2)
                }
                .foregroundStyle(.secondary)
            }
        }
    }
}

private struct RepoCategoryPill: View {
    let title: String
    let isSelected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.caption2)
                .fontWeight(isSelected ? .bold : .medium)
                .padding(.horizontal, 8)
                .padding(.vertical, 3)
                .background(isSelected ? Color.purple : Color.secondary.opacity(0.12))
                .foregroundStyle(isSelected ? Color.white : Color.primary)
                .cornerRadius(5)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

// MARK: - Column 3: Repository Detail View
public struct GitHubRepoDetailView: View {
    public let repo: GitHubRepo?
    @ObservedObject private var dataManager = DataManager.shared
    @State private var copiedBulletIndex: Int? = nil
    @State private var importanceDebounceTask: Task<Void, Never>? = nil

    public init(repo: GitHubRepo?) {
        self.repo = repo
    }

    private var repoIcon: String {
        guard let repo = repo else { return "laptopcomputer" }
        let cat = (repo.category ?? "").lowercased()
        if cat.contains("driver") || cat.contains("system") || cat.contains("kernel") {
            return "cpu.fill"
        }
        if repo.isFork || cat.contains("foss") || cat.contains("open_source") {
            return "shippingbox.fill"
        }
        return "laptopcomputer"
    }

    private var repoIconColor: Color {
        guard let repo = repo else { return .purple }
        let cat = (repo.category ?? "").lowercased()
        if cat.contains("driver") || cat.contains("system") || cat.contains("kernel") { return .blue }
        if repo.isFork || cat.contains("foss") || cat.contains("open_source") { return .orange }
        return .purple
    }

    private var originalProjectAttribution: String {
        if let owner = CandidateProfile.load().nonEmptyName {
            return "Original Personal Project — Authored & Maintained by \(owner)"
        }
        return "Original Personal Project — Authored & Maintained by Repository Owner"
    }

    public var body: some View {
        if let repo = repo {
            VStack(spacing: 0) {
                // Header Bar
                HStack(alignment: .center, spacing: 14) {
                    Image(systemName: repoIcon)
                        .font(.system(size: 36))
                        .foregroundStyle(repoIconColor)

                    VStack(alignment: .leading, spacing: 3) {
                        HStack(spacing: 8) {
                            Text(repo.repo)
                                .font(.title2)
                                .fontWeight(.bold)

                            Button(action: { dataManager.openInZen(url: repo.url) }) {
                                HStack(spacing: 4) {
                                    Text("Open on GitHub")
                                    Image(systemName: "arrow.up.right.square")
                                }
                                .font(.caption)
                            }
                            .buttonStyle(.bordered)
                        }

                        HStack(spacing: 8) {
                            if let cat = repo.category, !cat.isEmpty {
                                Text(cat.replacingOccurrences(of: "_", with: " ").capitalized)
                                    .font(.caption)
                                    .fontWeight(.medium)
                                    .foregroundStyle(.secondary)
                            }

                            if let lang = repo.primary_language, !lang.isEmpty {
                                Text("•")
                                    .foregroundStyle(.secondary)
                                Text(lang)
                                    .font(.caption)
                                    .fontWeight(.semibold)
                                    .foregroundStyle(.blue)
                            }

                            if let pushed = repo.last_pushed {
                                Text("•")
                                    .foregroundStyle(.secondary)
                                Text("Last pushed: \(formatGitHubDate(pushed))")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)
                            }
                        }
                    }

                    Spacer()

                    // Fetch All Repos Button
                    Button(action: {
                        Task { await dataManager.triggerGitHubScan(fetchAll: true) }
                    }) {
                        HStack(spacing: 5) {
                            if dataManager.isSyncingGitHub {
                                ProgressView().controlSize(.small)
                            } else {
                                Image(systemName: "arrow.triangle.2.circlepath")
                            }
                            Text("Fetch All Repos")
                                .fontWeight(.medium)
                        }
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(.purple)
                    .disabled(dataManager.isSyncingGitHub)
                }
                .padding(16)
                .background(Color(NSColor.windowBackgroundColor))

                Divider()

                // Importance & Visibility Bar
                HStack(spacing: 10) {
                    Label("Importance", systemImage: "star.leadinghalf.filled")
                        .font(.caption)
                        .fontWeight(.semibold)
                        .foregroundStyle(.secondary)

                    ForEach([("Pinned", 100), ("High", 75), ("Normal", 50), ("Low", 25)], id: \.1) { label, score in
                        let imp = repo.effectiveImportance
                        let isActive = !repo.isIgnored && (
                            (score == 100 && imp >= 95) ||
                            (score == 75 && imp >= 75 && imp < 95) ||
                            (score == 50 && imp > 30 && imp < 75) ||
                            (score == 25 && imp <= 30)
                        )
                        Button(label) {
                            importanceDebounceTask?.cancel()
                            Task { await dataManager.updateRepoPreference(repo: repo.repo, importance: score, ignored: false) }
                        }
                        .font(.caption2)
                        .fontWeight(isActive ? .bold : .medium)
                        .padding(.horizontal, 8)
                        .padding(.vertical, 3)
                        .background(isActive ? Color.orange : Color.secondary.opacity(0.12))
                        .foregroundStyle(isActive ? Color.white : Color.primary)
                        .cornerRadius(5)
                        .contentShape(Rectangle())
                        .buttonStyle(.plain)
                    }

                    Text("\(repo.effectiveImportance)/100")
                        .font(.caption2)
                        .monospacedDigit()
                        .foregroundStyle(.secondary)

                    Stepper("", value: Binding(
                        get: { repo.effectiveImportance },
                        set: { newVal in
                            dataManager.applyLocalRepoPreference(repo: repo.repo, importance: newVal, ignored: false)
                            importanceDebounceTask?.cancel()
                            let repoName = repo.repo
                            importanceDebounceTask = Task {
                                try? await Task.sleep(nanoseconds: 300_000_000)
                                guard !Task.isCancelled else { return }
                                await dataManager.updateRepoPreference(repo: repoName, importance: newVal, ignored: false)
                            }
                        }
                    ), in: 0...100, step: 5)
                    .labelsHidden()
                    .controlSize(.small)

                    Spacer()

                    Button(action: {
                        importanceDebounceTask?.cancel()
                        Task { await dataManager.updateRepoPreference(repo: repo.repo, ignored: !repo.isIgnored) }
                    }) {
                        Label(repo.isIgnored ? "Restore Repo" : "Ignore Repo", systemImage: repo.isIgnored ? "eye" : "eye.slash")
                            .font(.caption2)
                            .fontWeight(.semibold)
                    }
                    .buttonStyle(.bordered)
                    .tint(repo.isIgnored ? .green : .red)
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 8)
                .background(Color(NSColor.controlBackgroundColor).opacity(0.6))

                Divider()

                // Attribution Banner
                HStack(spacing: 8) {
                    Image(systemName: repo.isFork ? "arrow.triangle.branch" : "sparkles")
                        .font(.caption)
                        .foregroundStyle(repo.isFork ? .purple : .green)
                    Text(repo.isFork ? "Open-Source Upstream Contribution (Fork) — Author of Upstream PRs & Patches" : originalProjectAttribution)
                        .font(.caption)
                        .fontWeight(.semibold)
                        .foregroundStyle(repo.isFork ? .purple : .green)
                    Spacer()
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 7)
                .background(repo.isFork ? Color.purple.opacity(0.08) : Color.green.opacity(0.08))

                Divider()
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        if repo.isFork {
                            VStack(alignment: .leading, spacing: 8) {
                                HStack {
                                    Label("UPSTREAM PULL REQUESTS", systemImage: "arrow.triangle.pull")
                                        .font(.caption)
                                        .fontWeight(.bold)
                                        .foregroundStyle(repo.isContributedFork ? .green : .secondary)

                                    Spacer()

                                    if let upstream = repo.upstream_repo, !upstream.isEmpty {
                                        Button(action: {
                                            if let url = repo.upstream_url { dataManager.openInZen(url: url) }
                                        }) {
                                            HStack(spacing: 4) {
                                                Text(upstream)
                                                if let upStars = repo.upstream_stars, upStars > 0 {
                                                    Text("★ \(upStars)")
                                                }
                                            }
                                            .font(.caption2)
                                        }
                                        .buttonStyle(.link)
                                    }
                                }

                                if let prs = repo.prs, !prs.isEmpty {
                                    VStack(spacing: 6) {
                                        ForEach(prs) { pr in
                                            HStack(spacing: 8) {
                                                Text(pr.isMerged ? "MERGED" : pr.state.uppercased())
                                                    .font(.system(size: 9, weight: .bold))
                                                    .padding(.horizontal, 6)
                                                    .padding(.vertical, 2)
                                                    .background((pr.isMerged ? Color.green : (pr.state.lowercased() == "open" ? Color.blue : Color.secondary)).opacity(0.15))
                                                    .foregroundStyle(pr.isMerged ? .green : (pr.state.lowercased() == "open" ? .blue : .secondary))
                                                    .cornerRadius(4)

                                                Text("#\(pr.number) \(pr.title)")
                                                    .font(.caption)
                                                    .lineLimit(1)

                                                Spacer()

                                                Button("Open") {
                                                    dataManager.openInZen(url: pr.url)
                                                }
                                                .font(.caption2)
                                                .buttonStyle(.bordered)
                                                .controlSize(.mini)
                                            }
                                        }
                                    }
                                } else {
                                    Text(repo.pr_status == "none"
                                         ? "No upstream PRs found for this fork. Hidden from default resume tailoring unless pinned."
                                         : "Upstream PR status: \(repo.pr_status ?? "unknown"). Click Fetch All Repos to refresh.")
                                        .font(.caption)
                                        .foregroundStyle(.secondary)
                                }
                            }
                            .padding(12)
                            .background(Color(NSColor.controlBackgroundColor))
                            .cornerRadius(8)
                            .overlay(
                                RoundedRectangle(cornerRadius: 8)
                                    .stroke((repo.isContributedFork ? Color.green : Color.secondary).opacity(0.2), lineWidth: 1)
                            )
                        }

                        // Extracted Google XYZ Bullets Section
                        VStack(alignment: .leading, spacing: 10) {
                            HStack {
                                Label("EXTRACTED GOOGLE XYZ ATS BULLETS", systemImage: "sparkles")
                                    .font(.caption)
                                    .fontWeight(.bold)
                                    .foregroundStyle(.purple)

                                Spacer()

                                Text("Google XYZ: Accomplished [X] as measured by [Y] by doing [Z]")
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                            }

                            if let bullets = repo.ats_bullets, !bullets.isEmpty {
                                VStack(spacing: 10) {
                                    ForEach(Array(bullets.enumerated()), id: \.offset) { index, bullet in
                                        HStack(alignment: .top, spacing: 10) {
                                            Text("\(index + 1)")
                                                .font(.caption2)
                                                .fontWeight(.bold)
                                                .padding(5)
                                                .background(Circle().fill(Color.purple.opacity(0.12)))
                                                .foregroundStyle(.purple)
                                                .frame(width: 24, height: 24)

                                            Text(bullet)
                                                .font(.subheadline)
                                                .lineSpacing(3)
                                                .foregroundStyle(.primary)

                                            Spacer()

                                            Button(action: {
                                                NSPasteboard.general.clearContents()
                                                NSPasteboard.general.setString(bullet, forType: .string)
                                                copiedBulletIndex = index
                                                DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
                                                    copiedBulletIndex = nil
                                                }
                                            }) {
                                                Image(systemName: copiedBulletIndex == index ? "checkmark" : "doc.on.doc")
                                                    .font(.caption)
                                                    .foregroundStyle(copiedBulletIndex == index ? .green : .secondary)
                                                    .contentShape(Rectangle())
                                            }
                                            .buttonStyle(.plain)
                                            .help("Copy bullet to clipboard")
                                        }
                                        .padding(12)
                                        .background(Color(NSColor.controlBackgroundColor))
                                        .cornerRadius(8)
                                        .overlay(
                                            RoundedRectangle(cornerRadius: 8)
                                                .stroke(Color.secondary.opacity(0.1), lineWidth: 1)
                                        )
                                    }
                                }
                            } else {
                                Text("No automated bullets extracted for this repository yet.")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)
                            }
                        }

                        // Strategic Context Card
                        VStack(alignment: .leading, spacing: 8) {
                            Label("ATS TAILORING ALIGNMENT", systemImage: "target")
                                .font(.caption)
                                .fontWeight(.bold)
                                .foregroundStyle(.blue)

                            Text(alignmentDescription(for: repo))
                                .font(.caption)
                                .foregroundStyle(.secondary)
                                .lineSpacing(2)
                        }
                        .padding(14)
                        .background(Color.blue.opacity(0.06))
                        .cornerRadius(8)
                    }
                    .padding(20)
                }
                .background(Color(NSColor.underPageBackgroundColor))
            }
            .onChange(of: repo.id) { _, _ in
                copiedBulletIndex = nil
                importanceDebounceTask?.cancel()
            }
        } else {
            VStack(spacing: 12) {
                Image(systemName: "curlybraces.square")
                    .font(.system(size: 48))
                    .foregroundStyle(.secondary)
                Text("Select a Repository")
                    .font(.title2)
                    .fontWeight(.medium)
                    .foregroundStyle(.secondary)
                Text("Choose a project from the left pane to view its extracted Google XYZ metrics, commit history, and ATS alignment.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                    .frame(maxWidth: 320)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Color(NSColor.underPageBackgroundColor))
        }
    }

    private func alignmentDescription(for repo: GitHubRepo) -> String {
        let cat = (repo.category ?? "").lowercased()
        let name = repo.repo.lowercased()
        if repo.isFork {
            return "This upstream contribution is prioritized by the ATS Tailor Engine when target roles emphasize production-scale monorepo collaboration, code reviews, and enterprise CI/CD workflows."
        }
        if cat.contains("system") || cat.contains("driver") || cat.contains("kernel") || cat.contains("embedded") || name.contains("driver") || name.contains("kernel") || name.contains("core") {
            return "This systems project is dynamically prioritized when target roles require low-level C++, device driver architecture, POSIX concurrency, or performance optimization within the strict 1-page budget."
        }
        if cat.contains("fullstack") || cat.contains("web") || cat.contains("app") || name.contains("web") || name.contains("app") {
            return "This web and full-stack repository is prioritized when openings demand reactive TypeScript/React architectures, API design, database schemas, and responsive user interfaces."
        }
        if cat.contains("vision") || cat.contains("ai") || cat.contains("ml") {
            return "This computer vision & AI project is prioritized when postings call for machine learning inference, real-time spatial pipelines, telemetry streams, and edge deployment."
        }
        if cat.contains("backend") || cat.contains("tool") || cat.contains("compiler") || name.contains("resume") || name.contains("cli") {
            return "This backend and compiler tooling repository is prioritized when roles require high-throughput service design, parsing engines, automated testing, and developer infrastructure."
        }
        return "This repository is dynamically evaluated by the ATS Tailor Engine against active job descriptions to match relevant technical keywords and proven production accomplishments."
    }
}

private func formatGitHubDate(_ dateStr: String) -> String {
    let prefix = String(dateStr.prefix(19))
    let df = DateFormatter()
    df.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
    if let d = df.date(from: prefix) {
        let out = DateFormatter()
        out.dateStyle = .medium
        return out.string(from: d)
    }
    return dateStr
}
