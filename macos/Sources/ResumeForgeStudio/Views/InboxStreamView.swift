import SwiftUI
import AppKit

public struct InboxStreamView: View {
    @ObservedObject private var dataManager = DataManager.shared

    public init() {}

    public var body: some View {
        VStack(spacing: 0) {
            // Header Bar
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    HStack(spacing: 8) {
                        Image(systemName: "tray.full.fill")
                            .foregroundStyle(.blue)
                        Text("Thunderbird Inbound Stream")
                            .font(.title2)
                            .fontWeight(.bold)
                    }
                    Text("Passive local Mbox audit • Receipts, OAs, and Interview stages synced automatically")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }

                Spacer()

                Button(action: {
                    Task {
                        await dataManager.fetchInboxFeed()
                    }
                }) {
                    Label("Refresh Feed", systemImage: "arrow.clockwise")
                }
                .buttonStyle(.bordered)
            }
            .padding(16)
            .background(Color(NSColor.windowBackgroundColor))

            Divider()

            // Feed List
            if dataManager.inboxFeed.isEmpty {
                VStack(spacing: 12) {
                    Image(systemName: "tray")
                        .font(.system(size: 48))
                        .foregroundStyle(.secondary)
                    Text("No Inbound Emails Detected Yet")
                        .font(.headline)
                        .foregroundStyle(.secondary)
                    Text("As application confirmations and OA test invitations arrive in Mozilla Thunderbird, they will appear here.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                        .frame(maxWidth: 360)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(Color(NSColor.underPageBackgroundColor))
            } else {
                ScrollView {
                    LazyVStack(spacing: 10) {
                        ForEach(dataManager.inboxFeed, id: \.id) { email in
                            InboxEmailCard(email: email)
                        }
                    }
                    .padding(16)
                }
                .background(Color(NSColor.underPageBackgroundColor))
            }
        }
    }
}

struct InboxEmailCard: View {
    let email: InboxEmail
    @ObservedObject private var dataManager = DataManager.shared

    private var statusColor: Color {
        switch email.status.uppercased() {
        case "DISCOVERED": return .blue
        case "APPLIED": return .purple
        case "OA_PENDING": return .orange
        case "INTERVIEWING": return .green
        case "OFFER": return .yellow
        case "REJECTED": return .red
        default: return .secondary
        }
    }

    private var statusIcon: String {
        switch email.status.uppercased() {
        case "OA_PENDING": return "bolt.badge.clock.fill"
        case "INTERVIEWING": return "person.2.wave.2.fill"
        case "REJECTED": return "xmark.circle.fill"
        case "APPLIED": return "checkmark.circle.fill"
        default: return "envelope.fill"
        }
    }

    private var isSelected: Bool {
        dataManager.selectedInboxEmail?.id == email.id
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .top) {
                // Status Badge
                HStack(spacing: 4) {
                    Image(systemName: statusIcon)
                    Text(email.status.replacingOccurrences(of: "_", with: " "))
                        .fontWeight(.bold)
                }
                .font(.caption)
                .padding(.horizontal, 8)
                .padding(.vertical, 3)
                .background(statusColor.opacity(0.15))
                .foregroundStyle(statusColor)
                .cornerRadius(4)

                Text(email.company)
                    .font(.headline)
                    .fontWeight(.bold)

                Spacer()

                Text(email.date)
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Text(email.subject)
                .font(.subheadline)
                .fontWeight(.medium)
                .foregroundStyle(.primary)

            HStack {
                Label(email.sender, systemImage: "paperplane")
                    .font(.caption2)
                    .foregroundStyle(.secondary)

                if let reason = email.reason {
                    Text("•")
                        .foregroundStyle(.secondary)
                    Text(reason)
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }

                Spacer()

                if let matched = email.app_id.flatMap({ id in dataManager.applications.first(where: { $0.id == id }) })
                    ?? dataManager.applications.first(where: { $0.company.lowercased() == email.company.lowercased() }) {
                    Button(action: {
                        dataManager.selectedFilter = "ALL"
                        dataManager.selectedCategory = "ALL"
                        dataManager.searchText = ""
                        dataManager.selectApplication(matched)
                        dataManager.selectedTab = "APPLICATIONS"
                    }) {
                        HStack(spacing: 4) {
                            Text("View Job")
                            Image(systemName: "arrow.right")
                        }
                        .font(.caption)
                        .fontWeight(.medium)
                    }
                    .buttonStyle(.borderedProminent)
                    .controlSize(.small)
                }
            }
        }
        .padding(12)
        .background(isSelected ? Color.blue.opacity(0.08) : Color(NSColor.controlBackgroundColor))
        .cornerRadius(8)
        .overlay(
            RoundedRectangle(cornerRadius: 8)
                .stroke(isSelected ? Color.blue.opacity(0.6) : Color.secondary.opacity(0.15), lineWidth: isSelected ? 1.5 : 1)
        )
        .contentShape(Rectangle())
        .onTapGesture {
            dataManager.selectedInboxEmail = email
        }
    }
}

public struct InboxEmailDetailView: View {
    public let email: InboxEmail?
    @ObservedObject private var dataManager = DataManager.shared

    public init(email: InboxEmail?) {
        self.email = email
    }

    private func statusColor(_ status: String) -> Color {
        switch status.uppercased() {
        case "DISCOVERED": return .blue
        case "APPLIED": return .purple
        case "OA_PENDING": return .orange
        case "INTERVIEWING": return .green
        case "OFFER": return .yellow
        case "REJECTED": return .red
        default: return .secondary
        }
    }

    public var body: some View {
        if let email = email {
            VStack(spacing: 0) {
                HStack(alignment: .top, spacing: 12) {
                    VStack(alignment: .leading, spacing: 6) {
                        HStack(spacing: 8) {
                            Text(email.status.replacingOccurrences(of: "_", with: " "))
                                .font(.caption)
                                .fontWeight(.bold)
                                .padding(.horizontal, 8)
                                .padding(.vertical, 3)
                                .background(statusColor(email.status).opacity(0.15))
                                .foregroundStyle(statusColor(email.status))
                                .cornerRadius(4)

                            Text(email.company)
                                .font(.title2)
                                .fontWeight(.bold)

                            Spacer()

                            Text(email.date)
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }

                        Text(email.subject)
                            .font(.headline)
                            .textSelection(.enabled)

                        HStack(spacing: 10) {
                            Label(email.sender, systemImage: "paperplane")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                                .textSelection(.enabled)

                            if let reason = email.reason, !reason.isEmpty {
                                Text("•")
                                    .foregroundStyle(.secondary)
                                Text(reason)
                                    .font(.caption)
                                    .foregroundStyle(statusColor(email.status))
                            }
                        }
                    }
                }
                .padding(16)
                .background(Color(NSColor.windowBackgroundColor))

                Divider()

                ScrollView {
                    VStack(alignment: .leading, spacing: 12) {
                        if let bodyText = email.body_preview, !bodyText.isEmpty {
                            Text(bodyText)
                                .font(.body)
                                .lineSpacing(4)
                                .textSelection(.enabled)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .padding(16)
                                .background(Color(NSColor.controlBackgroundColor))
                                .cornerRadius(8)
                        } else {
                            Text("Email body preview unavailable. Click 'Refresh Feed' in Thunderbird Inbound Stream to extract email content.")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                                .padding(16)
                        }

                        if let matched = email.app_id.flatMap({ id in dataManager.applications.first(where: { $0.id == id }) })
                            ?? dataManager.applications.first(where: { $0.company.lowercased() == email.company.lowercased() }) {
                            HStack {
                                Text("Linked Application: \(matched.role) (\(matched.status))")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)
                                Spacer()
                                Button("Open in Applications") {
                                    dataManager.selectedFilter = "ALL"
                                    dataManager.selectedCategory = "ALL"
                                    dataManager.searchText = ""
                                    dataManager.selectApplication(matched)
                                    dataManager.selectedTab = "APPLICATIONS"
                                }
                                .buttonStyle(.bordered)
                                .controlSize(.small)
                            }
                            .padding(.top, 4)
                        }
                    }
                    .padding(16)
                }
                .background(Color(NSColor.underPageBackgroundColor))
            }
        } else {
            VStack(spacing: 12) {
                Image(systemName: "envelope.open")
                    .font(.system(size: 48))
                    .foregroundStyle(.secondary)
                Text("Select an Email to Read")
                    .font(.headline)
                    .foregroundStyle(.secondary)
                Text("Inbound confirmations, rejections, and OA invitations from Thunderbird appear here without needing a PDF.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                    .frame(maxWidth: 320)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Color(NSColor.underPageBackgroundColor))
        }
    }
}
