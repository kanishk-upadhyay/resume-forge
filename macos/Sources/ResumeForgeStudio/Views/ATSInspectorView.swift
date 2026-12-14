import SwiftUI

public struct ATSInspectorView: View {
    public let app: Application
    @ObservedObject private var dataManager = DataManager.shared
    @State private var showingJDSheet = false
    @State private var showingDiffSheet = false
    @State private var newKeywordInput = ""

    public init(app: Application) {
        self.app = app
    }

    private var atsResult: ATSResult? {
        dataManager.currentATSResult
    }

    private var activeCustomKeywords: [String] {
        if let sel = dataManager.selectedApp, sel.id == app.id {
            return sel.customKeywordsList
        }
        if let kws = atsResult?.custom_keywords {
            return kws
        }
        return app.customKeywordsList
    }

    private var matchScore: Int? {
        atsResult?.match_rate_percent
    }

    private var scoreGrade: String {
        guard let score = matchScore else { return "Awaiting Audit" }
        if score >= 85 { return "A+ Match" }
        if score >= 70 { return "A Solid" }
        if score >= 50 { return "B Average" }
        return "C Needs Tuning"
    }

    private var scoreColor: Color {
        guard let score = matchScore else { return .secondary }
        if score >= 75 { return .green }
        if score >= 50 { return .orange }
        return .red
    }

    public var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                // Error Alert Banner
                if let err = dataManager.errorMessage {
                    HStack(alignment: .top, spacing: 8) {
                        Image(systemName: "exclamationmark.triangle.fill")
                            .foregroundStyle(.red)
                            .padding(.top, 2)
                        VStack(alignment: .leading, spacing: 2) {
                            Text("ATS Pipeline Notice")
                                .font(.caption)
                                .fontWeight(.bold)
                                .foregroundStyle(.red)
                            Text(err)
                                .font(.caption2)
                                .foregroundStyle(.primary)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        Spacer()
                        Button(action: { dataManager.errorMessage = nil }) {
                            Image(systemName: "xmark")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                    }
                    .padding(10)
                    .background(Color.red.opacity(0.12))
                    .cornerRadius(8)
                    .overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.red.opacity(0.3), lineWidth: 1))
                }

                // Daemon Offline Warning
                if !dataManager.daemonOnline {
                    HStack(spacing: 8) {
                        Image(systemName: "bolt.slash.fill")
                            .foregroundStyle(.yellow)
                        VStack(alignment: .leading, spacing: 2) {
                            Text("Daemon Offline")
                                .font(.caption)
                                .fontWeight(.bold)
                            Text("Tracker daemon (:5999) disconnected.")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }
                        Spacer()
                        Button("Reconnect") {
                            Task {
                                await dataManager.fetchApplications()
                                await dataManager.fetchATSScore(for: app)
                            }
                        }
                        .buttonStyle(.bordered)
                        .controlSize(.small)
                    }
                    .padding(10)
                    .background(Color.yellow.opacity(0.12))
                    .cornerRadius(8)
                    .overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.yellow.opacity(0.3), lineWidth: 1))
                }

                // Page Budget Overflow Warning
                if let budget = atsResult?.page_budget_percent, budget > 105 {
                    HStack(alignment: .top, spacing: 8) {
                        Image(systemName: "doc.badge.ellipsis")
                            .font(.headline)
                            .foregroundStyle(.orange)
                        VStack(alignment: .leading, spacing: 2) {
                            Text("Page Overflow Warning (\(budget)%)")
                                .font(.caption)
                                .fontWeight(.bold)
                                .foregroundStyle(.orange)
                            Text("Content volume is at \(budget)%. Trim 2-3 bullets to ensure strict 1-page compliance.")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                    .padding(10)
                    .background(Color.orange.opacity(0.12))
                    .cornerRadius(8)
                    .overlay(RoundedRectangle(cornerRadius: 8).stroke(Color.orange.opacity(0.3), lineWidth: 1))
                }

                // Loading State when no ATS result is available yet
                if dataManager.isATSLoading && atsResult == nil {
                    VStack(spacing: 10) {
                        ProgressView()
                            .controlSize(.regular)
                        Text("Auditing ATS Keywords...")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(24)
                    .background(Color(NSColor.controlBackgroundColor))
                    .cornerRadius(10)
                }

                // 1. Radar Score Header Card
                VStack(spacing: 12) {
                    HStack(spacing: 14) {
                        // Circular Composite Gauge
                        ZStack {
                            Circle()
                                .stroke(Color.secondary.opacity(0.18), lineWidth: 6)
                                .frame(width: 58, height: 58)

                            if let score = matchScore {
                                Circle()
                                    .trim(from: 0, to: CGFloat(score) / 100.0)
                                    .stroke(scoreColor, style: StrokeStyle(lineWidth: 6, lineCap: .round))
                                    .rotationEffect(.degrees(-90))
                                    .frame(width: 58, height: 58)

                                Text("\(score)%")
                                    .font(.system(size: 15, weight: .bold, design: .rounded))
                                    .monospacedDigit()
                                    .foregroundStyle(scoreColor)
                            } else {
                                Text("--")
                                    .font(.system(size: 15, weight: .bold, design: .rounded))
                                    .foregroundStyle(.secondary)
                            }
                        }

                        VStack(alignment: .leading, spacing: 4) {
                            HStack(spacing: 6) {
                                Text("ATS Match Radar")
                                    .font(.headline)
                                    .fontWeight(.bold)

                                Text(scoreGrade)
                                    .font(.caption2)
                                    .fontWeight(.semibold)
                                    .padding(.horizontal, 6)
                                    .padding(.vertical, 1.5)
                                    .background(scoreColor.opacity(0.15))
                                    .foregroundStyle(scoreColor)
                                    .cornerRadius(4)
                            }

                            HStack(spacing: 6) {
                                if let timeMs = atsResult?.compilation_time_ms {
                                    Text("\(Double(timeMs) / 1000.0, specifier: "%.1f")s")
                                        .font(.caption2)
                                        .fontWeight(.semibold)
                                        .monospacedDigit()
                                        .foregroundStyle(.green)
                                    Text("·")
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                }
                                Text(atsResult?.jd_evaluated == false
                                    ? "JD not evaluated"
                                    : (atsResult?.page_status ?? "Pending Audit"))
                                    .font(.caption2)
                                    .foregroundStyle(atsResult?.jd_evaluated == false ? .orange : .secondary)
                                    .lineLimit(1)
                            }
                        }

                        Spacer()
                    }

                    // 2. Primary Action Cluster: Resume Format Picker & Auto-Tailor + Compile
                    VStack(spacing: 8) {
                        HStack {
                            Label("Format", systemImage: "doc.richtext")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                            Spacer()
                            Picker("Format", selection: $dataManager.selectedTemplate) {
                                Text("CERN (Default)").tag("cern")
                                Text("Jake's Resume").tag("jakes")
                                Text("Harvard Classic").tag("harvard")
                                Text("Minimalist").tag("minimalist")
                                Text("Quant").tag("quant")
                                Text("Awesome CV").tag("awesome")
                                Text("Academic CV").tag("academic")
                            }
                            .pickerStyle(.menu)
                            .labelsHidden()
                            .controlSize(.small)
                            .disabled(dataManager.isTailoring)
                            .onChange(of: dataManager.selectedTemplate) { _, newTemplate in
                                if let pdf = app.resume_used, !pdf.isEmpty, FileManager.default.fileExists(atPath: pdf) {
                                    Task { await dataManager.autoTailor(for: app, template: newTemplate) }
                                } else {
                                    dataManager.needsRecompile = true
                                }
                            }
                        }

                        let isStale = dataManager.needsRecompile || atsResult?.resume_status == "stale"
                        Button(action: {
                            Task { await dataManager.autoTailor(for: app, template: dataManager.selectedTemplate) }
                        }) {
                            HStack(spacing: 6) {
                                if dataManager.isTailoring {
                                    ProgressView().controlSize(.small)
                                    Text("Tailoring & Compiling...")
                                } else {
                                    Image(systemName: "slider.horizontal.3")
                                    Text(isStale ? "Recompile PDF (\(dataManager.selectedTemplate))" : "Tailor & Compile")
                                        .fontWeight(.semibold)
                                }
                            }
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 6)
                        }
                        .buttonStyle(.borderedProminent)
                        .tint(isStale ? .orange : .accentColor)
                        .disabled(dataManager.isTailoring)
                        .help("Align GitHub projects, inject missing skills, and compile a 1-page PDF using the selected format")

                        HStack(spacing: 8) {
                            Button(action: {
                                showingDiffSheet = true
                            }) {
                                HStack(spacing: 4) {
                                    Image(systemName: "arrow.triangle.swap")
                                    Text("Review Diff")
                                }
                                .font(.caption)
                                .frame(maxWidth: .infinity)
                            }
                            .buttonStyle(.bordered)
                            .help("Preview structural AST changes and score deltas")

                            Button(action: { showingJDSheet = true }) {
                                HStack(spacing: 4) {
                                    Image(systemName: "doc.text.magnifyingglass")
                                    Text("Custom JD")
                                }
                                .font(.caption)
                                .frame(maxWidth: .infinity)
                            }
                            .buttonStyle(.bordered)
                            .help("Paste target job description or choose domain presets")
                        }
                    }
                }
                .padding(14)
                .background(Color(NSColor.controlBackgroundColor))
                .cornerRadius(10)

                // 3. Four-Pillar Calibrated Breakdown
                VStack(alignment: .leading, spacing: 10) {
                    Text("4-PILLAR CALIBRATION")
                        .font(.caption2)
                        .fontWeight(.bold)
                        .foregroundStyle(.secondary)

                    VStack(spacing: 8) {
                        let pillars = atsResult?.pillars
                        PillarProgressRow(
                            title: "Core Tech Match (40%)",
                            value: pillars?.core_tech,
                            icon: "cpu"
                        )
                        PillarProgressRow(
                            title: "Domain Vector Fit (30%)",
                            value: pillars?.domain_relevance,
                            icon: "chart.line.uptrend.xyaxis"
                        )
                        PillarProgressRow(
                            title: "Google XYZ Metrics (20%)",
                            value: pillars?.impact_metrics,
                            icon: "target"
                        )
                        PillarProgressRow(
                            title: "Page Budget (10%)",
                            value: pillars?.page_budget,
                            icon: "doc.plaintext"
                        )
                    }
                }
                .padding(12)
                .background(Color(NSColor.controlBackgroundColor).opacity(0.6))
                .cornerRadius(8)

                // 4. Missing Keywords (Interactive 1-Click Injection Chips)
                if atsResult?.jd_evaluated != false,
                   let missing = atsResult?.missing_keywords,
                   !missing.isEmpty {
                    VStack(alignment: .leading, spacing: 8) {
                        HStack {
                            Text("MISSING COMPETENCIES (\(missing.count))")
                                .font(.caption2)
                                .fontWeight(.bold)
                                .foregroundStyle(.orange)
                            Spacer()
                            Text("Click to inject")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }

                        FlowLayoutView(spacing: 6) {
                            let reqSet = Set(atsResult?.required_missing ?? [])
                            let prefSet = Set(atsResult?.preferred_missing ?? [])
                            ForEach(Array(missing.enumerated()), id: \.offset) { _, kw in
                                let isPending = dataManager.mutatingKeywords.contains(kw)
                                let isReq = reqSet.contains(kw)
                                let isPref = prefSet.contains(kw) && !isReq
                                let chipColor: Color = isReq ? .red : (isPref ? .secondary : .orange)
                                Button(action: {
                                    Task { await dataManager.injectKeyword(app: app, keyword: kw) }
                                }) {
                                    HStack(spacing: 4) {
                                        if isPending {
                                            ProgressView().controlSize(.mini)
                                        } else {
                                            Image(systemName: "plus")
                                                .font(.system(size: 8, weight: .bold))
                                        }
                                        Text(kw)
                                            .font(.system(size: 10.5, weight: .medium))
                                            .lineLimit(1)
                                        if isReq {
                                            Text("REQ")
                                                .font(.system(size: 7.5, weight: .bold))
                                                .padding(.horizontal, 3)
                                                .background(Color.red.opacity(0.18))
                                                .cornerRadius(3)
                                        } else if isPref {
                                            Text("NICE")
                                                .font(.system(size: 7.5, weight: .bold))
                                                .padding(.horizontal, 3)
                                                .background(Color.secondary.opacity(0.18))
                                                .cornerRadius(3)
                                        }
                                    }
                                    .padding(.horizontal, 8)
                                    .padding(.vertical, 4)
                                    .background(chipColor.opacity(isPending ? 0.25 : 0.14))
                                    .foregroundStyle(chipColor)
                                    .cornerRadius(6)
                                }
                                .buttonStyle(ChipButtonStyle())
                                .disabled(isPending)
                                .help(isReq ? "Required skill missing — click to stage '\(kw)'" : "Stage '\(kw)' into skills and update ATS match immediately")
                            }
                        }
                    }
                    .padding(12)
                    .background(Color(NSColor.controlBackgroundColor).opacity(0.6))
                    .cornerRadius(8)
                }

                // 5. Custom Injected Keywords (Add & Remove)
                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        Text("CUSTOM KEYWORDS (\(activeCustomKeywords.count))")
                            .font(.caption2)
                            .fontWeight(.bold)
                            .foregroundStyle(.blue)
                        Spacer()
                        if !activeCustomKeywords.isEmpty {
                            Text("Click × to remove")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }
                    }

                    HStack(spacing: 6) {
                        TextField("Add custom skill (e.g. gRPC, Go)...", text: $newKeywordInput)
                            .textFieldStyle(.roundedBorder)
                            .font(.caption)
                            .onSubmit {
                                let kw = newKeywordInput.trimmingCharacters(in: .whitespacesAndNewlines)
                                guard !kw.isEmpty else { return }
                                newKeywordInput = ""
                                Task { await dataManager.injectKeyword(app: app, keyword: kw) }
                            }
                        Button("Add") {
                            let kw = newKeywordInput.trimmingCharacters(in: .whitespacesAndNewlines)
                            guard !kw.isEmpty else { return }
                            newKeywordInput = ""
                            Task { await dataManager.injectKeyword(app: app, keyword: kw) }
                        }
                        .buttonStyle(.bordered)
                        .controlSize(.small)
                        .contentShape(Rectangle())
                        .disabled(newKeywordInput.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    }

                    if !activeCustomKeywords.isEmpty {
                        FlowLayoutView(spacing: 6) {
                            ForEach(Array(activeCustomKeywords.enumerated()), id: \.offset) { _, kw in
                                let isPending = dataManager.mutatingKeywords.contains(kw)
                                Button(action: {
                                    Task { await dataManager.removeKeyword(app: app, keyword: kw) }
                                }) {
                                    HStack(spacing: 5) {
                                        Text(kw)
                                            .font(.system(size: 10.5, weight: .medium))
                                            .lineLimit(1)
                                        if isPending {
                                            ProgressView().controlSize(.mini)
                                        } else {
                                            Image(systemName: "xmark")
                                                .font(.system(size: 8, weight: .bold))
                                        }
                                    }
                                    .padding(.horizontal, 8)
                                    .padding(.vertical, 4)
                                    .background(Color.blue.opacity(isPending ? 0.24 : 0.14))
                                    .foregroundStyle(.blue)
                                    .cornerRadius(6)
                                }
                                .buttonStyle(ChipButtonStyle())
                                .disabled(isPending)
                                .help("Remove '\(kw)' and update ATS match immediately")
                            }
                        }
                    }
                }
                .padding(12)
                .background(Color(NSColor.controlBackgroundColor).opacity(0.6))
                .cornerRadius(8)

                // 6. Matched Keywords (Read-Only Badges)
                if let matched = atsResult?.matched_keywords, !matched.isEmpty {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("VERIFIED MATCHES (\(matched.count))")
                            .font(.caption2)
                            .fontWeight(.bold)
                            .foregroundStyle(.green)

                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 90), spacing: 6)], spacing: 6) {
                            ForEach(Array(matched.enumerated()), id: \.offset) { _, kw in
                                HStack(spacing: 3) {
                                    Image(systemName: "checkmark")
                                        .font(.system(size: 8, weight: .bold))
                                    Text(kw)
                                        .font(.system(size: 10, weight: .medium))
                                        .lineLimit(1)
                                }
                                .padding(.horizontal, 6)
                                .padding(.vertical, 3)
                                .frame(maxWidth: .infinity)
                                .background(Color.green.opacity(0.12))
                                .foregroundStyle(.green)
                                .cornerRadius(5)
                            }
                        }
                    }
                    .padding(12)
                    .background(Color(NSColor.controlBackgroundColor).opacity(0.6))
                    .cornerRadius(8)
                }

                // 6. Tailoring Trace
                if let trace = atsResult?.tailoring_trace {
                    VStack(alignment: .leading, spacing: 8) {
                        HStack {
                            Text("TAILORING TRACE")
                                .font(.caption2)
                                .fontWeight(.bold)
                                .foregroundStyle(.secondary)
                            Spacer()
                            if let domain = trace.domain {
                                Text(domain.uppercased())
                                    .font(.caption2)
                                    .fontWeight(.bold)
                                    .foregroundStyle(.purple)
                            }
                        }

                        ForEach((trace.projects ?? []).filter(\.selected).prefix(3), id: \.repo) { item in
                            HStack(spacing: 6) {
                                Image(systemName: "folder.fill")
                                    .font(.caption2)
                                    .foregroundStyle(.blue)
                                Text(item.repo)
                                    .font(.caption)
                                    .fontWeight(.medium)
                                Spacer()
                                Text("Rank \(item.rank) · JD \(item.jd_overlap) · Score \(item.score)")
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                            }
                        }

                        ForEach((trace.open_source ?? []).filter(\.selected).prefix(3), id: \.repo) { item in
                            HStack(spacing: 6) {
                                Image(systemName: "arrow.triangle.branch")
                                    .font(.caption2)
                                    .foregroundStyle(.purple)
                                Text(item.repo)
                                    .font(.caption)
                                    .fontWeight(.medium)
                                Spacer()
                                Text("Rank \(item.rank) · JD \(item.jd_overlap) · Score \(item.score)")
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                            }
                        }
                    }
                    .padding(12)
                    .background(Color(NSColor.controlBackgroundColor).opacity(0.6))
                    .cornerRadius(8)
                }

                // 7. Tailored Original Projects
                if let projs = atsResult?.tailored_projects, !projs.isEmpty {
                    VStack(alignment: .leading, spacing: 8) {
                        HStack {
                            Text("PERSONAL PROJECTS (ORIGINAL)")
                                .font(.caption2)
                                .fontWeight(.bold)
                                .foregroundStyle(.blue)
                            Spacer()
                            Text("Independent Work")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }

                        ForEach(Array(projs.enumerated()), id: \.offset) { _, p in
                            HStack {
                                Image(systemName: "folder.fill")
                                    .font(.caption2)
                                    .foregroundStyle(.blue)
                                Text(p)
                                    .font(.caption)
                                    .fontWeight(.medium)
                                Spacer()
                                Text("Author")
                                    .font(.system(size: 9, weight: .semibold))
                                    .padding(.horizontal, 5)
                                    .padding(.vertical, 1.5)
                                    .background(Color.blue.opacity(0.12))
                                    .foregroundStyle(.blue)
                                    .cornerRadius(3)
                            }
                            .padding(.horizontal, 8)
                            .padding(.vertical, 4)
                            .background(Color.blue.opacity(0.08))
                            .cornerRadius(5)
                        }
                    }
                    .padding(12)
                    .background(Color(NSColor.controlBackgroundColor).opacity(0.6))
                    .cornerRadius(8)
                }

                // 7. Open-Source Upstream Contributions (Forks)
                if let foss = atsResult?.tailored_open_source, !foss.isEmpty {
                    VStack(alignment: .leading, spacing: 8) {
                        HStack {
                            Text("OPEN-SOURCE CONTRIBUTIONS (UPSTREAM FORKS)")
                                .font(.caption2)
                                .fontWeight(.bold)
                                .foregroundStyle(.purple)
                            Spacer()
                            Text("Upstream PRs / Patches")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }

                        ForEach(Array(foss.enumerated()), id: \.offset) { _, item in
                            HStack {
                                Image(systemName: "arrow.triangle.branch")
                                    .font(.caption2)
                                    .foregroundStyle(.purple)
                                Text(item)
                                    .font(.caption)
                                    .fontWeight(.medium)
                                Spacer()
                                Text("Contributor")
                                    .font(.system(size: 9, weight: .semibold))
                                    .padding(.horizontal, 5)
                                    .padding(.vertical, 1.5)
                                    .background(Color.purple.opacity(0.12))
                                    .foregroundStyle(.purple)
                                    .cornerRadius(3)
                            }
                            .padding(.horizontal, 8)
                            .padding(.vertical, 4)
                            .background(Color.purple.opacity(0.08))
                            .cornerRadius(5)
                        }
                    }
                    .padding(12)
                    .background(Color(NSColor.controlBackgroundColor).opacity(0.6))
                    .cornerRadius(8)
                }

                // 7. Actionable Recommendations
                if let suggestions = atsResult?.suggestions, !suggestions.isEmpty {
                    VStack(alignment: .leading, spacing: 6) {
                        Text("RECOMMENDATIONS")
                            .font(.caption2)
                            .fontWeight(.bold)
                            .foregroundStyle(.secondary)

                        ForEach(Array(suggestions.enumerated()), id: \.offset) { _, sug in
                            HStack(alignment: .top, spacing: 6) {
                                Image(systemName: "lightbulb.fill")
                                    .font(.system(size: 9))
                                    .foregroundStyle(.yellow)
                                    .padding(.top, 2)
                                Text(sug)
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                            }
                        }
                    }
                    .padding(12)
                    .background(Color(NSColor.controlBackgroundColor).opacity(0.4))
                    .cornerRadius(8)
                }
            }
            .padding(14)
        }
        .frame(minWidth: 280, idealWidth: 320, maxWidth: 380)
        .background(Color(NSColor.windowBackgroundColor))
        .sheet(isPresented: $showingJDSheet) {
            CustomJDSheet(application: app, isPresented: $showingJDSheet)
        }
        .sheet(isPresented: $showingDiffSheet) {
            ResumeDiffSheet(application: app, isPresented: $showingDiffSheet)
        }
        .onChange(of: app.id) { _, _ in
            newKeywordInput = ""
        }
    }
}

// Mini progress row for the 4-pillar breakdown
private struct ChipButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .contentShape(RoundedRectangle(cornerRadius: 6))
            .opacity(configuration.isPressed ? 0.72 : 1.0)
            .scaleEffect(configuration.isPressed ? 0.97 : 1.0)
            .animation(.easeOut(duration: 0.1), value: configuration.isPressed)
    }
}

private struct PillarProgressRow: View {
    let title: String
    let value: Int?
    let icon: String

    private var barColor: Color {
        guard let val = value else { return .secondary }
        if val >= 80 { return .green }
        if val >= 60 { return .blue }
        if val >= 40 { return .orange }
        return .red
    }

    var body: some View {
        VStack(spacing: 3) {
            HStack {
                Label(title, systemImage: icon)
                    .font(.system(size: 10, weight: .medium))
                    .foregroundStyle(.primary)
                Spacer()
                if let val = value {
                    Text("\(val)%")
                        .font(.system(size: 10, weight: .bold, design: .rounded))
                        .foregroundStyle(barColor)
                } else {
                    Text("--")
                        .font(.system(size: 10, weight: .bold, design: .rounded))
                        .foregroundStyle(.secondary)
                }
            }

            GeometryReader { geo in
                ZStack(alignment: .leading) {
                    RoundedRectangle(cornerRadius: 3)
                        .fill(Color.secondary.opacity(0.15))
                        .frame(height: 5)

                    if let val = value {
                        RoundedRectangle(cornerRadius: 3)
                            .fill(barColor)
                            .frame(width: geo.size.width * CGFloat(min(100, max(0, val))) / 100.0, height: 5)
                    }
                }
            }
            .frame(height: 5)
        }
    }
}
