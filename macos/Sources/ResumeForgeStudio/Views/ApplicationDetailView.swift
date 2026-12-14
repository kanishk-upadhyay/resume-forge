import SwiftUI
import AppKit

public struct ApplicationDetailView: View {
    public let app: Application?

    @ObservedObject private var dataManager = DataManager.shared
    @ObservedObject private var calendarManager = CalendarManager.shared
    @State private var showingDeadlineSheet = false
    @State private var showingEmailSheet = false
    @State private var isFollowUpEmail = false

    public init(app: Application?) {
        self.app = app
    }

    public var body: some View {
        if let app = app {
            HStack(spacing: 0) {
                VStack(spacing: 0) {
                    // Top Control Pane
                VStack(alignment: .leading, spacing: 10) {
                    // 1. Header Bar: Identity + Status Dropdown + Primary Portal Action
                    HStack(alignment: .center) {
                        VStack(alignment: .leading, spacing: 3) {
                            HStack(spacing: 8) {
                                Image(systemName: app.categoryIcon)
                                    .font(.title3)
                                    .foregroundStyle(.blue)
                                Text(app.company)
                                    .font(.title2)
                                    .fontWeight(.bold)
                            }
                            HStack(spacing: 8) {
                                Text(app.role)
                                    .font(.subheadline)
                                    .fontWeight(.medium)
                                    .foregroundStyle(.primary)

                                if let loc = app.location, !loc.isEmpty {
                                    Text("•")
                                        .foregroundStyle(.secondary)
                                    Label(loc, systemImage: "mappin.and.ellipse")
                                        .font(.caption)
                                        .foregroundStyle(.secondary)
                                }
                            }
                        }

                        Spacer()

                        // Status Picker + Primary "Open Portal" Action
                        HStack(spacing: 10) {
                            Menu {
                                ForEach(["DISCOVERED", "APPLIED", "OA_PENDING", "INTERVIEWING", "OFFER", "REJECTED", "EXPIRED"], id: \.self) { st in
                                    Button(action: {
                                        Task { await dataManager.transitionStatus(app: app, to: st) }
                                    }) {
                                        HStack {
                                            Text(st.replacingOccurrences(of: "_", with: " "))
                                            if app.status == st {
                                                Image(systemName: "checkmark")
                                            }
                                        }
                                    }
                                }
                            } label: {
                                HStack(spacing: 6) {
                                    Circle().fill(app.statusColor).frame(width: 8, height: 8)
                                    Text(app.status.replacingOccurrences(of: "_", with: " "))
                                        .fontWeight(.semibold)
                                    Image(systemName: "chevron.down")
                                        .font(.caption2)
                                }
                                .padding(.horizontal, 10)
                                .padding(.vertical, 6)
                                .background(app.statusColor.opacity(0.15))
                                .foregroundStyle(app.statusColor)
                                .cornerRadius(6)
                            }
                            .menuStyle(.borderlessButton)

                            // Primary Call-To-Action Button
                            Button(action: { dataManager.openInZen(url: app.url) }) {
                                Label("Open ATS Portal", systemImage: "arrow.up.right.square.fill")
                                    .fontWeight(.semibold)
                            }
                            .buttonStyle(.borderedProminent)
                        }
                    }

                    // 2. Unified Context & Quick Actions Bar
                    HStack(spacing: 8) {
                        // Live OA Countdown Pill (if OA_PENDING)
                        if app.isOAPending {
                            TimelineView(.periodic(from: .now, by: 1.0)) { _ in
                                HStack(spacing: 5) {
                                    Circle().fill(Color.red).frame(width: 7, height: 7)
                                    Text("OA · \(app.oaCountdownFormatted)")
                                        .font(.caption2)
                                        .fontWeight(.bold)
                                        .monospacedDigit()
                                        .foregroundStyle(.red)

                                    if let d = app.effectiveDeadlineDate {
                                        Button(action: {
                                            Task {
                                                do {
                                                    _ = try await calendarManager.addToAppleCalendar(application: app, deadlineDate: d, isOA: true)
                                                } catch {
                                                    dataManager.errorMessage = "Apple Calendar sync failed: \(error.localizedDescription)"
                                                }
                                            }
                                        }) {
                                            Image(systemName: "bell.badge.fill")
                                                .font(.system(size: 9))
                                                .foregroundStyle(.red)
                                        }
                                        .buttonStyle(.plain)
                                        .contentShape(Rectangle())
                                        .help("Sync 48h/2h alerts to Apple Calendar")
                                    }
                                }
                                .padding(.horizontal, 8)
                                .padding(.vertical, 4)
                                .background(Color.red.opacity(0.12))
                                .cornerRadius(6)
                            }
                        }

                        // Ghosting Sentinel Pill (if APPLIED >= 7 days)
                        if app.isGhosting {
                            HStack(spacing: 5) {
                                Image(systemName: "clock.badge.exclamationmark")
                                    .font(.system(size: 10))
                                    .foregroundStyle(.orange)
                                if let days = app.daysSinceApplied {
                                    Text("Follow-up · \(days)d")
                                        .font(.caption2)
                                        .fontWeight(.semibold)
                                        .monospacedDigit()
                                        .foregroundStyle(.orange)
                                } else {
                                    Text("Follow-up due")
                                        .font(.caption2)
                                        .fontWeight(.semibold)
                                        .foregroundStyle(.orange)
                                }

                                Button(action: {
                                    isFollowUpEmail = true
                                    showingEmailSheet = true
                                }) {
                                    Image(systemName: "paperplane.fill")
                                        .font(.system(size: 9))
                                        .foregroundStyle(.orange)
                                }
                                .buttonStyle(.plain)
                                .contentShape(Rectangle())
                                .help("Draft follow-up email")
                            }
                            .padding(.horizontal, 8)
                            .padding(.vertical, 4)
                            .background(Color.orange.opacity(0.12))
                            .cornerRadius(6)
                        }

                        // Deadline Badge / Editor
                        Button(action: { showingDeadlineSheet = true }) {
                            HStack(spacing: 4) {
                                Image(systemName: "calendar")
                                    .font(.caption2)
                                    .foregroundStyle(app.deadlineColor)
                                Text(app.deadlineText)
                                    .font(.caption2)
                                    .fontWeight(.medium)
                                    .foregroundStyle(app.deadlineColor)
                                Image(systemName: "pencil")
                                    .font(.system(size: 8))
                                    .foregroundStyle(.secondary)
                            }
                            .padding(.horizontal, 8)
                            .padding(.vertical, 4)
                            .background(Color.secondary.opacity(0.1))
                            .cornerRadius(6)
                        }
                        .buttonStyle(.plain)
                        .contentShape(Rectangle())
                        .help("Set or edit application / assessment deadline")

                        // Persisted Confirmation Receipt & Candidate ID (from Browser Hook)
                        if let conf = app.confirmation_url, !conf.isEmpty {
                            Button(action: { dataManager.openInZen(url: conf) }) {
                                HStack(spacing: 4) {
                                    Image(systemName: "checkmark.seal")
                                        .font(.caption2)
                                    Text("Receipt")
                                        .font(.caption2)
                                        .fontWeight(.medium)
                                }
                                .padding(.horizontal, 7)
                                .padding(.vertical, 4)
                                .background(Color.green.opacity(0.12))
                                .foregroundStyle(.green)
                                .cornerRadius(6)
                            }
                            .buttonStyle(.plain)
                            .contentShape(Rectangle())
                            .help("Open confirmation receipt in browser")
                        }

                        if let cid = app.candidate_id, !cid.isEmpty {
                            Button(action: {
                                NSPasteboard.general.clearContents()
                                NSPasteboard.general.setString(cid, forType: .string)
                            }) {
                                HStack(spacing: 4) {
                                    Image(systemName: "number")
                                        .font(.system(size: 9))
                                    Text(cid)
                                        .font(.system(size: 10, design: .monospaced))
                                        .lineLimit(1)
                                }
                                .padding(.horizontal, 7)
                                .padding(.vertical, 4)
                                .background(Color.secondary.opacity(0.1))
                                .foregroundStyle(.secondary)
                                .cornerRadius(6)
                            }
                            .buttonStyle(.plain)
                            .contentShape(Rectangle())
                            .help("Copy candidate ID to clipboard")
                        }

                        Spacer()

                        // Secondary Action Buttons Group
                        HStack(spacing: 6) {
                            Button(action: {
                                isFollowUpEmail = false
                                showingEmailSheet = true
                            }) {
                                Label("Pitch Email", systemImage: "paperplane")
                                    .font(.caption)
                            }
                            .buttonStyle(.bordered)
                            .help("Draft recruiter pitch email with verified recipient check")

                            if let pdf = app.resume_used, !pdf.isEmpty {
                                Button(action: { dataManager.revealPDF(path: pdf) }) {
                                    Label(app.isResumeStale ? "Reveal Old PDF" : "Reveal PDF", systemImage: "folder")
                                        .font(.caption)
                                }
                                .buttonStyle(.bordered)
                                .disabled(app.isResumeStale)
                                .help(app.isResumeStale
                                    ? "PDF is stale. Tailor & Compile before using or revealing it."
                                    : "Reveal compiled 1-page PDF in macOS Finder")
                            }

                            // Calendar Quick-Sync Menu
                            Menu {
                                Button("Sync to Apple Calendar") {
                                    let targetDate = app.effectiveDeadlineDate ?? Calendar.current.date(byAdding: .day, value: 3, to: Date())!
                                    Task {
                                        do {
                                            _ = try await calendarManager.addToAppleCalendar(application: app, deadlineDate: targetDate, isOA: app.isOAPending || app.oa_deadline != nil)
                                        } catch {
                                            dataManager.errorMessage = "Apple Calendar sync failed: \(error.localizedDescription)"
                                        }
                                    }
                                }
                                Button("Sync to Google Calendar") {
                                    let targetDate = app.effectiveDeadlineDate ?? Calendar.current.date(byAdding: .day, value: 3, to: Date())!
                                    calendarManager.openInGoogleCalendar(application: app, deadlineDate: targetDate, isOA: app.isOAPending || app.oa_deadline != nil)
                                }
                                Divider()
                                Button("Export .ics File") {
                                    let targetDate = app.effectiveDeadlineDate ?? Calendar.current.date(byAdding: .day, value: 3, to: Date())!
                                    _ = calendarManager.exportICS(application: app, deadlineDate: targetDate, isOA: app.isOAPending || app.oa_deadline != nil)
                                }
                            } label: {
                                Image(systemName: "calendar.badge.plus")
                                    .font(.caption)
                            }
                            .menuStyle(.borderlessButton)
                            .frame(width: 24, height: 24)
                            .help("Add deadline to Apple Calendar, Google Calendar, or export .ics")
                        }
                    }

                    if let calMsg = calendarManager.lastSyncMessage {
                        HStack(spacing: 6) {
                            Image(systemName: "calendar.badge.checkmark")
                                .font(.caption2)
                                .foregroundStyle(.green)
                            Text(calMsg)
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                            Spacer()
                            Button(action: { calendarManager.lastSyncMessage = nil }) {
                                Image(systemName: "xmark")
                                    .font(.system(size: 9))
                                    .foregroundStyle(.secondary)
                            }
                            .buttonStyle(.plain)
                            .contentShape(Rectangle())
                        }
                        .padding(.horizontal, 8)
                        .padding(.vertical, 4)
                        .background(Color.green.opacity(0.08))
                        .cornerRadius(6)
                    }
                }
                .padding(14)
                .background(Color(NSColor.windowBackgroundColor))

                Divider()

                // 3. Embedded Interactive PDFKit Canvas or Inbound Email Reader
                ZStack {
                    let relatedEmails = dataManager.inboxFeed.filter {
                        $0.app_id == app.id || $0.company.lowercased() == app.company.lowercased()
                    }
                    if app.isResumeStale {
                        VStack(spacing: 10) {
                            Image(systemName: "exclamationmark.triangle.fill")
                                .font(.system(size: 32))
                                .foregroundStyle(.orange)
                            Text("Resume is stale")
                                .font(.headline)
                            Text("The previous PDF is preserved, but JD, keywords, or repo preferences changed since it was compiled.")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                                .multilineTextAlignment(.center)
                                .frame(maxWidth: 430)
                            Text("Open the ATS Inspector and choose Tailor & Compile.")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                        .background(Color(NSColor.underPageBackgroundColor))
                    } else if let pdf = app.resume_used, !pdf.isEmpty, FileManager.default.fileExists(atPath: pdf) {
                        PDFPreviewView(pdfPath: pdf)
                    } else if !relatedEmails.isEmpty {
                        ScrollView {
                            VStack(alignment: .leading, spacing: 12) {
                                HStack {
                                    Label("INBOUND EMAIL THREAD (\(relatedEmails.count))", systemImage: "envelope.open.fill")
                                        .font(.caption)
                                        .fontWeight(.bold)
                                        .foregroundStyle(.blue)
                                    Spacer()
                                    Text("No PDF compiled for this stage")
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                }

                                ForEach(relatedEmails, id: \.id) { email in
                                    VStack(alignment: .leading, spacing: 8) {
                                        HStack {
                                            Text(email.status.replacingOccurrences(of: "_", with: " "))
                                                .font(.caption2)
                                                .fontWeight(.bold)
                                                .padding(.horizontal, 6)
                                                .padding(.vertical, 2)
                                                .background((email.status.uppercased() == "REJECTED" ? Color.red : Color.blue).opacity(0.15))
                                                .foregroundStyle(email.status.uppercased() == "REJECTED" ? .red : .blue)
                                                .cornerRadius(4)
                                            Text(email.subject)
                                                .font(.subheadline)
                                                .fontWeight(.semibold)
                                            Spacer()
                                            Text(email.date)
                                                .font(.caption2)
                                                .foregroundStyle(.secondary)
                                        }

                                        HStack(spacing: 8) {
                                            Text("From: \(email.sender)")
                                                .font(.caption2)
                                                .foregroundStyle(.secondary)
                                            if let reason = email.reason, !reason.isEmpty {
                                                Text("• \(reason)")
                                                    .font(.caption2)
                                                    .foregroundStyle(.secondary)
                                            }
                                        }

                                        if let bodyText = email.body_preview, !bodyText.isEmpty {
                                            Divider()
                                            Text(bodyText)
                                                .font(.callout)
                                                .lineSpacing(3)
                                                .textSelection(.enabled)
                                        }
                                    }
                                    .padding(14)
                                    .background(Color(NSColor.controlBackgroundColor))
                                    .cornerRadius(8)
                                }
                            }
                            .padding(16)
                        }
                        .background(Color(NSColor.underPageBackgroundColor))
                    } else {
                        VStack(spacing: 12) {
                            Image(systemName: "doc.text.fill")
                                .font(.system(size: 48))
                                .foregroundStyle(.secondary)
                            Text("Tailored 1-Page PDF Not Found")
                                .font(.headline)
                                .foregroundStyle(.secondary)
                            Text("Click 'Tailor & Compile' in the ATS Inspector (⌘I) to generate a 1-page PDF for this role.")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                        .background(Color(NSColor.underPageBackgroundColor))
                    }
                }
            }
                if dataManager.showInspector {
                    Divider()
                    ATSInspectorView(app: app)
                        .frame(minWidth: 300, idealWidth: 340, maxWidth: 380)
                }
            }
            .sheet(isPresented: $showingDeadlineSheet) {
                DeadlinePickerSheet(application: app, isPresented: $showingDeadlineSheet)
            }
            .sheet(isPresented: $showingEmailSheet) {
                RecruiterEmailSheet(application: app, isFollowUp: isFollowUpEmail, isPresented: $showingEmailSheet)
            }
        } else {
            VStack(spacing: 12) {
                Image(systemName: "cursorarrow.and.square.on.square.dashed")
                    .font(.system(size: 48))
                    .foregroundStyle(.secondary)
                Text("Select an Application")
                    .font(.title2)
                    .fontWeight(.medium)
                    .foregroundStyle(.secondary)
                Text("Choose an opening from the list to preview the tailored 1-page resume and audit ATS match keywords.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                    .frame(maxWidth: 320)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
    }
}
