import SwiftUI
import AppKit

public struct RecruiterEmailSheet: View {
    public let application: Application
    public let isFollowUp: Bool
    @Binding public var isPresented: Bool

    @ObservedObject private var dataManager = DataManager.shared
    @State private var recipientEmail: String = ""
    @State private var isGuessApplied: Bool = false

    public init(application: Application, isFollowUp: Bool, isPresented: Binding<Bool>) {
        self.application = application
        self.isFollowUp = isFollowUp
        self._isPresented = isPresented
        if let existing = application.extractedContactEmail {
            self._recipientEmail = State(initialValue: existing)
        }
    }

    private var emailSubject: String {
        if isFollowUp {
            return application.followUpEmailSubject()
        } else {
            return application.recruiterEmailSubject()
        }
    }

    public var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            // Header
            HStack {
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 8) {
                        Image(systemName: isFollowUp ? "paperplane.fill" : "envelope.badge.fill")
                            .font(.title3)
                            .foregroundStyle(isFollowUp ? .orange : .blue)
                        Text(isFollowUp ? "Draft Follow-Up Email" : "Draft Recruiter Pitch Email")
                            .font(.headline)
                            .fontWeight(.bold)
                    }
                    Text("\(application.company) • \(application.role)")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                Spacer()
                Button(action: { isPresented = false }) {
                    Image(systemName: "xmark.circle.fill")
                        .font(.title3)
                        .foregroundStyle(.secondary)
                }
                .buttonStyle(.plain)
                .contentShape(Rectangle())
            }

            Divider()

            // Recipient Section with Explicit Guess Guardrails
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Text("RECIPIENT EMAIL")
                        .font(.caption2)
                        .fontWeight(.bold)
                        .foregroundStyle(.secondary)

                    Spacer()

                    if application.hasVerifiedContactEmail {
                        HStack(spacing: 4) {
                            Image(systemName: "checkmark.seal.fill")
                                .foregroundStyle(.green)
                            Text("Verified from Notes")
                                .font(.caption2)
                                .fontWeight(.semibold)
                                .foregroundStyle(.green)
                        }
                    } else if isGuessApplied {
                        HStack(spacing: 4) {
                            Image(systemName: "questionmark.circle.fill")
                                .foregroundStyle(.orange)
                            Text("Unverified Guessed Address")
                                .font(.caption2)
                                .fontWeight(.semibold)
                                .foregroundStyle(.orange)
                        }
                    } else {
                        Text("No verified contact on file")
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                    }
                }

                HStack(spacing: 8) {
                    TextField("recruiter@\(application.company.lowercased().filter { $0.isLetter }).com or leave blank", text: $recipientEmail)
                        .textFieldStyle(.roundedBorder)
                        .onChange(of: recipientEmail) { _, val in
                            if val != application.guessedCareerEmail {
                                isGuessApplied = false
                            }
                        }

                    if !application.hasVerifiedContactEmail {
                        Button(action: {
                            recipientEmail = application.guessedCareerEmail
                            isGuessApplied = true
                        }) {
                            HStack(spacing: 4) {
                                Image(systemName: "sparkles")
                                Text("Use Guess: \(application.guessedCareerEmail)")
                            }
                            .font(.caption2)
                        }
                        .buttonStyle(.bordered)
                        .help("Insert unverified best-guess email address")
                    }
                }

                if !application.hasVerifiedContactEmail && !isGuessApplied {
                    HStack(alignment: .top, spacing: 6) {
                        Image(systemName: "info.circle")
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                        Text("Leaving this blank opens your email client with subject and body pre-filled, so you can enter the recipient manually without risking sending to a non-existent mailbox.")
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                    }
                    .padding(.top, 2)
                }
            }
            .padding(12)
            .background(Color(NSColor.controlBackgroundColor))
            .cornerRadius(8)

            // Subject & Preview
            VStack(alignment: .leading, spacing: 6) {
                Text("SUBJECT")
                    .font(.caption2)
                    .fontWeight(.bold)
                    .foregroundStyle(.secondary)

                Text(emailSubject)
                    .font(.caption)
                    .fontWeight(.semibold)
                    .padding(8)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Color(NSColor.controlBackgroundColor))
                    .cornerRadius(6)
            }

            // Action Buttons
            HStack {
                Button("Cancel") {
                    isPresented = false
                }
                .keyboardShortcut(.cancelAction)

                Spacer()

                Button(action: {
                    let clean = recipientEmail.trimmingCharacters(in: .whitespacesAndNewlines)
                    let target = clean.isEmpty ? nil : clean
                    if isFollowUp {
                        dataManager.openFollowUp(app: application, recipient: target)
                    } else {
                        dataManager.openMailto(app: application, recipient: target)
                    }
                    isPresented = false
                }) {
                    HStack(spacing: 6) {
                        Image(systemName: "paperplane.fill")
                        Text("Open in Mail Client")
                            .fontWeight(.semibold)
                    }
                }
                .buttonStyle(.borderedProminent)
                .keyboardShortcut(.defaultAction)
            }
        }
        .padding(20)
        .frame(width: 540)
    }
}
