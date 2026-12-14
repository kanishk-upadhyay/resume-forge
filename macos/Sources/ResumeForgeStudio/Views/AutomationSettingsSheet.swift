import SwiftUI

public struct AutomationSettingsSheet: View {
    @Binding public var isPresented: Bool
    @ObservedObject private var dataManager = DataManager.shared
    @State private var selectedSection: String = "QA"

    // Q&A form
    @State private var qaKey = ""
    @State private var qaPattern = ""
    @State private var qaAnswer = ""
    @State private var qaCategory = "general"

    // Boards form
    @State private var boardProvider = "greenhouse"
    @State private var boardSlug = ""

    public init(isPresented: Binding<Bool>) {
        self._isPresented = isPresented
    }

    public var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Label("Autofill Q&A & Job Sources", systemImage: "slider.horizontal.2.rectangle.and.arrow.triangle.2.circlepath")
                    .font(.headline)
                Spacer()
                Button(action: { isPresented = false }) {
                    Image(systemName: "xmark.circle.fill")
                        .font(.title3)
                        .foregroundStyle(.secondary)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }

            Picker("Section", selection: $selectedSection) {
                Text("Q&A Answer Bank (\(dataManager.qaAnswers.count))").tag("QA")
                Text("Job Boards & ATS (\(totalBoardsCount))").tag("BOARDS")
            }
            .pickerStyle(.segmented)

            if let err = dataManager.errorMessage {
                HStack(spacing: 6) {
                    Image(systemName: "exclamationmark.triangle.fill")
                        .foregroundStyle(.red)
                    Text(err)
                        .font(.caption2)
                        .foregroundStyle(.red)
                    Spacer()
                    Button("Dismiss") { dataManager.errorMessage = nil }
                        .buttonStyle(.borderless)
                        .font(.caption2)
                }
                .padding(8)
                .background(Color.red.opacity(0.1))
                .cornerRadius(6)
            }

            if selectedSection == "QA" {
                qaSection
            } else {
                boardsSection
            }
        }
        .padding(18)
        .frame(width: 640, height: 500)
        .onAppear {
            Task {
                await dataManager.fetchQAAnswers()
                await dataManager.fetchBoards()
            }
        }
    }

    private var totalBoardsCount: Int {
        dataManager.customBoards.values.reduce(0) { $0 + $1.count }
    }

    private var qaSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                TextField("Key (e.g. work_auth)", text: $qaKey)
                    .textFieldStyle(.roundedBorder)
                    .frame(width: 140)
                TextField("Regex / Label match (e.g. authorized.*work)", text: $qaPattern)
                    .textFieldStyle(.roundedBorder)
                TextField("Answer (e.g. Yes)", text: $qaAnswer)
                    .textFieldStyle(.roundedBorder)
                    .frame(width: 130)
                Button("Add") {
                    let k = qaKey.trimmingCharacters(in: .whitespacesAndNewlines)
                    let p = qaPattern.trimmingCharacters(in: .whitespacesAndNewlines)
                    let a = qaAnswer.trimmingCharacters(in: .whitespacesAndNewlines)
                    guard !k.isEmpty, !p.isEmpty, !a.isEmpty else { return }
                    Task {
                        await dataManager.saveQAAnswer(key: k, pattern: p, answer: a, category: qaCategory)
                        qaKey = ""; qaPattern = ""; qaAnswer = ""
                    }
                }
                .buttonStyle(.borderedProminent)
                .disabled(qaKey.isEmpty || qaPattern.isEmpty || qaAnswer.isEmpty)
            }

            List {
                ForEach(dataManager.qaAnswers) { entry in
                    HStack(alignment: .top, spacing: 10) {
                        VStack(alignment: .leading, spacing: 2) {
                            HStack(spacing: 6) {
                                Text(entry.question_key)
                                    .font(.caption)
                                    .fontWeight(.bold)
                                if let cat = entry.category, !cat.isEmpty {
                                    Text(cat)
                                        .font(.system(size: 9))
                                        .padding(.horizontal, 5)
                                        .padding(.vertical, 1)
                                        .background(Color.blue.opacity(0.14))
                                        .foregroundStyle(.blue)
                                        .cornerRadius(4)
                                }
                            }
                            Text("Pattern: \(entry.pattern)")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                            Text("Answer: \(entry.answer)")
                                .font(.caption)
                                .foregroundStyle(.primary)
                        }
                        Spacer()
                        Button(action: {
                            Task { await dataManager.deleteQAAnswer(key: entry.question_key) }
                        }) {
                            Image(systemName: "trash")
                                .font(.caption)
                                .foregroundStyle(.red)
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                    }
                    .padding(.vertical, 2)
                }
            }
            .listStyle(.inset)
        }
    }

    private var boardsSection: some View {
        let providers = dataManager.availableProviders.isEmpty
            ? ["greenhouse", "lever", "ashby", "workday", "smartrecruiters", "recruitee", "personio", "workable", "rippling", "rss"]
            : dataManager.availableProviders

        return VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                Picker("ATS", selection: $boardProvider) {
                    ForEach(providers, id: \.self) { prov in
                        Text(prov).tag(prov)
                    }
                }
                .frame(width: 160)

                TextField("Company slug / board token (e.g. canonical)", text: $boardSlug)
                    .textFieldStyle(.roundedBorder)

                Button("Add Board") {
                    let s = boardSlug.trimmingCharacters(in: .whitespacesAndNewlines)
                    guard !s.isEmpty else { return }
                    Task {
                        await dataManager.addBoard(provider: boardProvider, slug: s)
                        boardSlug = ""
                    }
                }
                .buttonStyle(.borderedProminent)
                .disabled(boardSlug.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }

            List {
                ForEach(dataManager.customBoards.keys.sorted(), id: \.self) { prov in
                    let slugs = dataManager.customBoards[prov] ?? []
                    if !slugs.isEmpty {
                        Section("\(prov.uppercased()) (\(slugs.count))") {
                            ForEach(Array(slugs.enumerated()), id: \.offset) { _, slug in
                                HStack {
                                    Text(slug)
                                        .font(.caption)
                                    Spacer()
                                    Button(action: {
                                        Task { await dataManager.removeBoard(provider: prov, slug: slug) }
                                    }) {
                                        Image(systemName: "xmark.circle")
                                            .font(.caption)
                                            .foregroundStyle(.secondary)
                                            .contentShape(Rectangle())
                                    }
                                    .buttonStyle(.plain)
                                }
                            }
                        }
                    }
                }
            }
            .listStyle(.inset)
        }
    }
}
