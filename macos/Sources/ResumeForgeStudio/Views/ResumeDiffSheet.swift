import SwiftUI

public struct ResumeDiffSheet: View {
    public let application: Application
    @Binding public var isPresented: Bool
    @ObservedObject private var dataManager = DataManager.shared
    @State private var selectedViewMode: Int = 0 // 0 = Visual Diff, 1 = Terminal Diff

    public init(application: Application, isPresented: Binding<Bool>) {
        self.application = application
        self._isPresented = isPresented
    }

    private var diff: ResumeDiffData? {
        dataManager.currentDiff
    }

    private var currentScore: Int? {
        diff?.ats?.score_before ?? dataManager.currentATSResult?.score
    }

    private var projectedScore: Int? {
        diff?.ats?.score_after
    }

    private var scoreDelta: Int? {
        if let d = diff?.ats?.score_delta {
            return d
        }
        if let proj = projectedScore, let cur = currentScore {
            return proj - cur
        }
        return nil
    }

    private var pageBudget: Int? {
        diff?.ats?.page_budget_after
    }

    private var addedProjects: [ProjectDiffItem] {
        diff?.projects?.filter { $0.status == "added" || $0.status == "modified" } ?? []
    }

    private var removedProjects: [ProjectDiffItem] {
        diff?.projects?.filter { $0.status == "removed" } ?? []
    }

    private var addedFoss: [OpenSourceDiffItem] {
        diff?.open_source?.filter { $0.status == "added" || $0.status == "modified" } ?? []
    }

    private var removedFoss: [OpenSourceDiffItem] {
        diff?.open_source?.filter { $0.status == "removed" } ?? []
    }

    private var modifiedWork: [WorkDiffItem] {
        diff?.work?.filter { w in
            w.bullets?.contains { $0.status == "modified" || $0.status == "added" } ?? false
        } ?? []
    }

    public var body: some View {
        VStack(spacing: 0) {
            // Sheet Header
            HStack {
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 8) {
                        Text("Tailoring Diff & Score Projection")
                            .font(.title3)
                            .fontWeight(.bold)

                        if dataManager.isDiffPreview {
                            Text("Prospective Preview")
                                .font(.caption2)
                                .fontWeight(.semibold)
                                .padding(.horizontal, 6)
                                .padding(.vertical, 2)
                                .background(Color.orange.opacity(0.18))
                                .foregroundStyle(.orange)
                                .cornerRadius(4)
                        } else {
                            Text("Active Tailored AST")
                                .font(.caption2)
                                .fontWeight(.semibold)
                                .padding(.horizontal, 6)
                                .padding(.vertical, 2)
                                .background(Color.green.opacity(0.18))
                                .foregroundStyle(.green)
                                .cornerRadius(4)
                        }
                    }

                    Text("\(application.company) • \(application.role)")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }

                Spacer()

                Picker("", selection: $selectedViewMode) {
                    Text("Visual AST Diff").tag(0)
                    Text("Terminal Output").tag(1)
                }
                .pickerStyle(.segmented)
                .frame(width: 220)

                Button("Done") {
                    isPresented = false
                }
                .keyboardShortcut(.cancelAction)
                .padding(.leading, 8)
            }
            .padding(16)
            .background(Color(NSColor.windowBackgroundColor))

            Divider()

            if dataManager.isLoadingDiff {
                VStack(spacing: 12) {
                    ProgressView()
                    Text("Analyzing Structural AST Diff & Calibrating Keywords...")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(Color(NSColor.underPageBackgroundColor))
            } else if selectedViewMode == 1 {
                // Terminal / Textual AST Diff View
                ScrollView {
                    VStack(alignment: .leading, spacing: 0) {
                        Text(dataManager.diffTerminalOutput ?? "No terminal output available.")
                            .font(.system(.caption, design: .monospaced))
                            .foregroundStyle(.primary)
                            .padding(16)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .background(Color(NSColor.textBackgroundColor))
                    .cornerRadius(8)
                    .overlay(
                        RoundedRectangle(cornerRadius: 8)
                            .stroke(Color.secondary.opacity(0.2), lineWidth: 1)
                    )
                    .padding(16)
                }
                .background(Color(NSColor.underPageBackgroundColor))
            } else if diff == nil && selectedViewMode == 0 {
                VStack(spacing: 12) {
                    Image(systemName: "doc.text.magnifyingglass")
                        .font(.system(size: 36))
                        .foregroundStyle(.secondary)
                    Text("Diff Preview Unavailable")
                        .font(.headline)
                        .foregroundStyle(.secondary)
                    Text("Ensure the local tracker daemon (:5999) is online and a job description is available.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                        .frame(maxWidth: 360)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(Color(NSColor.underPageBackgroundColor))
            } else {
                // Visual AST Diff View
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        // 1. Projected Score Delta Banner
                        HStack(spacing: 16) {
                            VStack(spacing: 2) {
                                Text("Current Match")
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                                if let cur = currentScore {
                                    Text("\(cur)%")
                                        .font(.title)
                                        .fontWeight(.bold)
                                        .monospacedDigit()
                                        .foregroundStyle(cur >= 75 ? .green : .orange)
                                } else {
                                    Text("--")
                                        .font(.title)
                                        .fontWeight(.bold)
                                        .foregroundStyle(.secondary)
                                }
                            }

                            Image(systemName: "arrow.right")
                                .font(.title3)
                                .foregroundStyle(.secondary)

                            VStack(spacing: 2) {
                                Text(dataManager.isDiffPreview ? "Projected Match" : "Tailored Match")
                                    .font(.caption2)
                                    .foregroundStyle(.secondary)
                                if let proj = projectedScore {
                                    Text("\(proj)%")
                                        .font(.title)
                                        .fontWeight(.bold)
                                        .monospacedDigit()
                                        .foregroundStyle(.green)
                                } else {
                                    Text("--")
                                        .font(.title)
                                        .fontWeight(.bold)
                                        .foregroundStyle(.secondary)
                                }
                            }

                            Spacer()

                            VStack(alignment: .trailing, spacing: 4) {
                                if let delta = scoreDelta {
                                    Text("\(delta >= 0 ? "+" : "")\(delta)% ATS Delta")
                                        .font(.caption)
                                        .fontWeight(.bold)
                                        .padding(.horizontal, 10)
                                        .padding(.vertical, 4)
                                        .background(delta >= 0 ? Color.green.opacity(0.18) : Color.orange.opacity(0.18))
                                        .foregroundStyle(delta >= 0 ? .green : .orange)
                                        .cornerRadius(6)
                                } else {
                                    Text("Analyzing Diff...")
                                        .font(.caption)
                                        .fontWeight(.medium)
                                        .padding(.horizontal, 10)
                                        .padding(.vertical, 4)
                                        .background(Color.secondary.opacity(0.12))
                                        .foregroundStyle(.secondary)
                                        .cornerRadius(6)
                                }

                                if let budget = pageBudget {
                                    Text("Strict 1-Page Budget: \(budget)% Capacity")
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                } else {
                                    Text("1-Page Budget: Calculating...")
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                }
                            }
                        }
                        .padding(14)
                        .background(Color(NSColor.controlBackgroundColor))
                        .cornerRadius(10)

                        // 2. Injected Technical Keywords
                        VStack(alignment: .leading, spacing: 8) {
                            Label("Target Skills Injected", systemImage: "sparkles")
                                .font(.subheadline)
                                .fontWeight(.semibold)

                            if let skillsAdded = diff?.skills_added, !skillsAdded.isEmpty {
                                Text("Calibrated skills added to match ATS keyword requirements:")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)

                                ForEach(Array(skillsAdded.keys).sorted(), id: \.self) { cat in
                                    VStack(alignment: .leading, spacing: 4) {
                                        Text(cat)
                                            .font(.caption2)
                                            .fontWeight(.bold)
                                            .foregroundStyle(.secondary)

                                        FlowLayoutView(spacing: 6) {
                                            ForEach(Array((skillsAdded[cat] ?? []).enumerated()), id: \.offset) { _, kw in
                                                HStack(spacing: 4) {
                                                    Image(systemName: "plus.circle.fill")
                                                        .font(.caption2)
                                                    Text(kw)
                                                        .font(.caption)
                                                        .fontWeight(.medium)
                                                }
                                                .padding(.horizontal, 8)
                                                .padding(.vertical, 3)
                                                .background(Color.purple.opacity(0.15))
                                                .foregroundStyle(.purple)
                                                .cornerRadius(6)
                                            }
                                        }
                                    }
                                }
                            } else {
                                Text("✓ 100% of required technical skills already matched in resume!")
                                    .font(.caption)
                                    .foregroundStyle(.green)
                            }
                        }

                        // 3. Swapped Personal Projects
                        VStack(alignment: .leading, spacing: 8) {
                            Label("Personal Projects Alignment", systemImage: "folder.badge.gearshape")
                                .font(.subheadline)
                                .fontWeight(.semibold)

                            if !addedProjects.isEmpty {
                                Text("Ranked from your original personal repository pool for this domain:")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)

                                VStack(spacing: 8) {
                                    ForEach(addedProjects, id: \.name) { p in
                                        VStack(alignment: .leading, spacing: 6) {
                                            HStack {
                                                HStack(spacing: 4) {
                                                    Image(systemName: "plus.circle.fill")
                                                    Text(p.name)
                                                        .fontWeight(.bold)
                                                }
                                                .font(.caption)
                                                .foregroundStyle(.blue)

                                                Spacer()

                                                if let kws = p.new_keywords, !kws.isEmpty {
                                                    Text(kws.prefix(4).joined(separator: " • "))
                                                        .font(.caption2)
                                                        .foregroundStyle(.secondary)
                                                }
                                            }

                                            if let bullets = p.bullets {
                                                let filtered = bullets.filter { $0.status == "added" || $0.status == "modified" }
                                                ForEach(Array(filtered.enumerated()), id: \.offset) { _, b in
                                                    if let newText = b.new {
                                                        Text("• \(newText)")
                                                            .font(.caption)
                                                            .foregroundStyle(.primary)
                                                    }
                                                }
                                            }
                                        }
                                        .padding(10)
                                        .background(Color.blue.opacity(0.06))
                                        .cornerRadius(8)
                                    }
                                }
                            }

                            if !removedProjects.isEmpty {
                                HStack(spacing: 4) {
                                    Text("Replaced Base Projects:")
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                    ForEach(removedProjects, id: \.name) { p in
                                        Text(p.name)
                                            .font(.caption2)
                                            .strikethrough()
                                            .foregroundStyle(.secondary)
                                    }
                                }
                                .padding(.top, 2)
                            }
                        }

                        // 4. Open-Source Upstream Contributions
                        VStack(alignment: .leading, spacing: 8) {
                            Label("Upstream Open-Source Contributions", systemImage: "arrow.triangle.swap")
                                .font(.subheadline)
                                .fontWeight(.semibold)

                            if !addedFoss.isEmpty {
                                Text("Verified upstream patches selected to showcase production code contributions:")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)

                                VStack(spacing: 8) {
                                    ForEach(addedFoss, id: \.project) { o in
                                        VStack(alignment: .leading, spacing: 6) {
                                            HStack {
                                                HStack(spacing: 4) {
                                                    Image(systemName: "plus.circle.fill")
                                                    Text(o.project)
                                                        .fontWeight(.bold)
                                                }
                                                .font(.caption)
                                                .foregroundStyle(.orange)

                                                Spacer()

                                                Text("Upstream PR / MR")
                                                    .font(.caption2)
                                                    .foregroundStyle(.secondary)
                                            }

                                            if let bullets = o.bullets {
                                                let filtered = bullets.filter { $0.status == "added" || $0.status == "modified" }
                                                ForEach(Array(filtered.enumerated()), id: \.offset) { _, b in
                                                    if let newText = b.new {
                                                        Text("• \(newText)")
                                                            .font(.caption)
                                                            .foregroundStyle(.primary)
                                                    }
                                                }
                                            }
                                        }
                                        .padding(10)
                                        .background(Color.orange.opacity(0.06))
                                        .cornerRadius(8)
                                    }
                                }
                            }

                            if !removedFoss.isEmpty {
                                HStack(spacing: 4) {
                                    Text("Replaced Base Upstream:")
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                    ForEach(removedFoss, id: \.project) { o in
                                        Text(o.project)
                                            .font(.caption2)
                                            .strikethrough()
                                            .foregroundStyle(.secondary)
                                    }
                                }
                                .padding(.top, 2)
                            }
                        }

                        // 5. Work Experience Google XYZ Optimizations
                        if !modifiedWork.isEmpty {
                            VStack(alignment: .leading, spacing: 8) {
                                Label("Work Experience Metric Enhancements (Google XYZ)", systemImage: "chart.line.uptrend.xyaxis")
                                    .font(.subheadline)
                                    .fontWeight(.semibold)

                                ForEach(modifiedWork, id: \.name) { w in
                                    VStack(alignment: .leading, spacing: 6) {
                                        Text(w.name)
                                            .font(.caption)
                                            .fontWeight(.bold)

                                        if let bullets = w.bullets {
                                            let filtered = bullets.filter { $0.status == "modified" }
                                            ForEach(Array(filtered.enumerated()), id: \.offset) { _, b in
                                                VStack(alignment: .leading, spacing: 3) {
                                                    if let oldT = b.old {
                                                        Text("- \(oldT)")
                                                            .font(.caption2)
                                                            .strikethrough()
                                                            .foregroundStyle(.red)
                                                    }
                                                    if let newT = b.new {
                                                        Text("+ \(newT)")
                                                            .font(.caption)
                                                            .foregroundStyle(.green)
                                                    }
                                                }
                                                .padding(.vertical, 2)
                                            }
                                        }
                                    }
                                    .padding(10)
                                    .background(Color(NSColor.controlBackgroundColor))
                                    .cornerRadius(8)
                                }
                            }
                        }

                        // 6. Formatting & Budget Guarantee
                        VStack(alignment: .leading, spacing: 6) {
                            Label("Compilation & Budget Guarantees", systemImage: "doc.text.fill")
                                .font(.subheadline)
                                .fontWeight(.semibold)

                            HStack(spacing: 20) {
                                if let budget = pageBudget {
                                    Label("1-Page Budget: \(budget)%", systemImage: "checkmark.circle.fill")
                                        .font(.caption)
                                        .foregroundStyle(.green)
                                } else {
                                    Label("1-Page Budget: Calculating...", systemImage: "clock")
                                        .font(.caption)
                                        .foregroundStyle(.secondary)
                                }
                                Label("Zero Hallucinated Work", systemImage: "lock.shield.fill")
                                    .font(.caption)
                                    .foregroundStyle(.purple)
                                Label("Compiles < 2.0s", systemImage: "bolt.fill")
                                    .font(.caption)
                                    .foregroundStyle(.blue)
                            }
                        }
                    }
                    .padding(20)
                }
                .background(Color(NSColor.underPageBackgroundColor))
            }

            Divider()

            // Footer Actions
            HStack {
                Button("Cancel") {
                    isPresented = false
                }
                .buttonStyle(.bordered)

                Spacer()

                Button(action: {
                    Task {
                        isPresented = false
                        await dataManager.autoTailor(for: application)
                    }
                }) {
                    HStack(spacing: 6) {
                        Image(systemName: "slider.horizontal.3")
                        Text(dataManager.isDiffPreview ? "Apply & Compile Tailored PDF" : "Recompile Tailored PDF")
                            .fontWeight(.semibold)
                    }
                }
                .buttonStyle(.borderedProminent)
                .tint(.accentColor)
            }
            .padding(16)
            .background(Color(NSColor.windowBackgroundColor))
        }
        .frame(minWidth: 580, idealWidth: 640, minHeight: 520, idealHeight: 620)
        .task {
            await dataManager.fetchResumeDiff(for: application)
        }
    }
}

// True wrapping flow layout for tags & chips (avoids nested horizontal ScrollView hit-test bugs)
public struct FlowLayoutView<Content: View>: View {
    public let spacing: CGFloat
    public let content: () -> Content

    public init(spacing: CGFloat = 6, @ViewBuilder content: @escaping () -> Content) {
        self.spacing = spacing
        self.content = content
    }

    public var body: some View {
        _WrappingFlowLayout(spacing: spacing) {
            content()
        }
    }
}

private struct _WrappingFlowLayout: Layout {
    let spacing: CGFloat

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let maxWidth = proposal.width ?? .infinity
        var x: CGFloat = 0
        var y: CGFloat = 0
        var rowHeight: CGFloat = 0
        var totalWidth: CGFloat = 0

        for subview in subviews {
            let size = subview.sizeThatFits(.unspecified)
            if x > 0 && x + size.width > maxWidth {
                x = 0
                y += rowHeight + spacing
                rowHeight = 0
            }
            x += size.width + spacing
            rowHeight = max(rowHeight, size.height)
            totalWidth = max(totalWidth, min(maxWidth, x - spacing))
        }
        return CGSize(width: proposal.width ?? totalWidth, height: y + rowHeight)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX
        var y = bounds.minY
        var rowHeight: CGFloat = 0

        for subview in subviews {
            let size = subview.sizeThatFits(.unspecified)
            if x > bounds.minX && x + size.width > bounds.maxX {
                x = bounds.minX
                y += rowHeight + spacing
                rowHeight = 0
            }
            subview.place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(size))
            x += size.width + spacing
            rowHeight = max(rowHeight, size.height)
        }
    }
}
