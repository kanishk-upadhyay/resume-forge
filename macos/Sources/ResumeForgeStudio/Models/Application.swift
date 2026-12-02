import Foundation
import SwiftUI

public struct Application: Identifiable, Codable, Hashable {
    public let id: String
    public let company: String
    public let role: String
    public let url: String
    public let location: String?
    public var status: String
    public let date_discovered: String?
    public var date_applied: String?
    public var confirmation_url: String?
    public var candidate_id: String?
    public var oa_deadline: String?
    public var deadline: String?
    public var resume_used: String?
    public var notes: String?
    public var job_description: String?
    public var custom_keywords: String?

    public init(
        id: String,
        company: String,
        role: String,
        url: String,
        location: String? = nil,
        status: String = "DISCOVERED",
        date_discovered: String? = nil,
        date_applied: String? = nil,
        confirmation_url: String? = nil,
        candidate_id: String? = nil,
        oa_deadline: String? = nil,
        deadline: String? = nil,
        resume_used: String? = nil,
        notes: String? = nil,
        job_description: String? = nil,
        custom_keywords: String? = nil
    ) {
        self.id = id
        self.company = company
        self.role = role
        self.url = url
        self.location = location
        self.status = status
        self.date_discovered = date_discovered
        self.date_applied = date_applied
        self.confirmation_url = confirmation_url
        self.candidate_id = candidate_id
        self.oa_deadline = oa_deadline
        self.deadline = deadline
        self.resume_used = resume_used
        self.notes = notes
        self.job_description = job_description
        self.custom_keywords = custom_keywords
    }

    // MARK: - Computed Properties

    public var effectiveDeadlineString: String? {
        oa_deadline ?? deadline
    }

    public var effectiveDeadlineDate: Date? {
        guard let s = effectiveDeadlineString, !s.isEmpty else { return nil }
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withFullDate]
        if let d = formatter.date(from: s) { return d }
        
        let standard = DateFormatter()
        standard.dateFormat = "yyyy-MM-dd"
        if let d = standard.date(from: s) { return d }
        
        standard.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
        return standard.date(from: s)
    }

    public var daysUntilDeadline: Int? {
        guard let date = effectiveDeadlineDate else { return nil }
        let calendar = Calendar.current
        let startOfToday = calendar.startOfDay(for: Date())
        let startOfTarget = calendar.startOfDay(for: date)
        let components = calendar.dateComponents([.day], from: startOfToday, to: startOfTarget)
        return components.day
    }

    public var deadlineText: String {
        guard let days = daysUntilDeadline, let date = effectiveDeadlineDate else {
            return "No deadline set"
        }
        let df = DateFormatter()
        df.dateFormat = "MMM d"
        let dateStr = df.string(from: date)

        if days < 0 {
            return "Expired (\(dateStr))"
        } else if days == 0 {
            return "Due today!"
        } else if days == 1 {
            return "Due tomorrow"
        } else if days <= 3 {
            return "\(days) days left (\(dateStr))"
        } else {
            return "\(dateStr) (\(days)d left)"
        }
    }

    public var deadlineColor: Color {
        guard let days = daysUntilDeadline else { return .secondary }
        if days < 0 { return .gray }
        if days <= 2 { return .red }
        if days <= 5 { return .orange }
        return .green
    }

    public var isOAPending: Bool {
        status.uppercased() == "OA_PENDING"
    }

    public var oaCountdownFormatted: String {
        guard let target = effectiveDeadlineDate else {
            return "Pending assessment"
        }
        let now = Date()
        let diff = target.timeIntervalSince(now)
        if diff <= 0 {
            return "Assessment Expired"
        }
        let hours = Int(diff) / 3600
        let minutes = (Int(diff) % 3600) / 60
        let seconds = Int(diff) % 60
        if hours >= 24 {
            let days = hours / 24
            let remHours = hours % 24
            return "\(days)d \(remHours)h left"
        } else {
            return String(format: "%02dh %02dm %02ds left", hours, minutes, seconds)
        }
    }

    public var daysSinceApplied: Int? {
        guard let s = date_applied, !s.isEmpty else { return nil }
        let standard = DateFormatter()
        standard.dateFormat = "yyyy-MM-dd"
        guard let d = standard.date(from: s) else { return nil }
        let calendar = Calendar.current
        let startOfApp = calendar.startOfDay(for: d)
        let startOfToday = calendar.startOfDay(for: Date())
        return calendar.dateComponents([.day], from: startOfApp, to: startOfToday).day
    }

    public var isGhosting: Bool {
        guard status.uppercased() == "APPLIED" else { return false }
        guard let days = daysSinceApplied else { return false }
        return days >= 7
    }

    public var category: String {
        let c = company.lowercased()
        if c.contains("red bull") || c.contains("williams") || c.contains("aston martin") ||
           c.contains("mclaren") || c.contains("ferrari") || c.contains("mercedes") || c.contains("racing") {
            return "F1 / Motorsports"
        }
        if c.contains("canonical") || c.contains("gitlab") || c.contains("mozilla") ||
           c.contains("wikimedia") || c.contains("foss") || c.contains("redhat") {
            return "FOSS First"
        }
        return "General Tech"
    }

    public var categoryIcon: String {
        switch category {
        case "F1 / Motorsports": return "flag.checkered.2.crossed"
        case "FOSS First": return "shippingbox.fill"
        default: return "laptopcomputer"
        }
    }

    public var statusColor: Color {
        switch status.uppercased() {
        case "DISCOVERED": return .blue
        case "APPLIED": return .purple
        case "OA_PENDING": return .orange
        case "INTERVIEWING": return .green
        case "OFFER": return .yellow
        case "REJECTED": return .red
        case "EXPIRED": return .gray
        default: return .secondary
        }
    }

    public var customKeywordsList: [String] {
        guard let raw = custom_keywords, !raw.isEmpty,
              let data = raw.data(using: .utf8),
              let arr = try? JSONDecoder().decode([String].self, from: data) else {
            return []
        }
        return arr.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }.filter { !$0.isEmpty }
    }

    public var extractedContactEmail: String? {
        if let n = notes, !n.isEmpty {
            let pattern = "[A-Z0-9a-z._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}"
            if let regex = try? NSRegularExpression(pattern: pattern) {
                let range = NSRange(n.startIndex..<n.endIndex, in: n)
                if let match = regex.firstMatch(in: n, range: range),
                   let r = Range(match.range, in: n) {
                    return String(n[r])
                }
            }
        }
        return nil
    }

    public var guessedCareerEmail: String {
        let clean = company.lowercased().filter { $0.isLetter }
        return "careers@\(clean.isEmpty ? "company" : clean).com"
    }

    public var hasVerifiedContactEmail: Bool {
        extractedContactEmail != nil
    }

    public func recruiterEmailSubject(profile: CandidateProfile = .load()) -> String {
        if let name = profile.nonEmptyName {
            if let headline = profile.nonEmptyHeadline {
                return "\(role) Application — \(name) (\(headline))"
            } else if let gradYear = profile.grad_year {
                return "\(role) Application — \(name) (Class of \(gradYear))"
            } else {
                return "\(role) Application — \(name)"
            }
        }
        if let headline = profile.nonEmptyHeadline {
            return "\(role) Application (\(headline))"
        }
        return "\(role) Application"
    }

    public func followUpEmailSubject(profile: CandidateProfile = .load()) -> String {
        if let name = profile.nonEmptyName {
            return "Following up: \(role) application — \(name)"
        }
        return "Following up: \(role) application"
    }

    public func mailtoURL(recipient: String? = nil, profile: CandidateProfile = .load()) -> URL? {
        let subject = recruiterEmailSubject(profile: profile)
        let highlightsSection: String
        if !profile.nonEmptyHighlights.isEmpty {
            highlightsSection = profile.nonEmptyHighlights.map { "• \($0)" }.joined(separator: "\n")
        } else {
            highlightsSection = "I have attached my tailored 1-page resume highlighting relevant engineering projects and technical experience."
        }
        let availabilityLine = profile.nonEmptyAvailability
            ?? "I would welcome the opportunity to share my 1-page resume or discuss how my background aligns with your team."

        let body = """
        Hi \(company) team,

        I came across your opening for the \(role) role and wanted to reach out directly.

        \(profile.backgroundSentence)

        \(highlightsSection)

        \(availabilityLine)

        \(profile.signatureBlock)
        """

        return buildMailtoURL(recipient: recipient, subject: subject, body: body)
    }

    public func followUpMailtoURL(recipient: String? = nil, profile: CandidateProfile = .load()) -> URL? {
        let subject = followUpEmailSubject(profile: profile)
        let dateAppliedStr = date_applied ?? "recently"
        let updateParagraph: String
        if !profile.nonEmptyHighlights.isEmpty {
            let bullets = profile.nonEmptyHighlights.map { "• \($0)" }.joined(separator: "\n")
            let githubSuffix = profile.nonEmptyGithub.map { " on GitHub (\($0))" } ?? ""
            updateParagraph = "Since applying, I've continued shipping software\(githubSuffix):\n\(bullets)"
        } else if let github = profile.nonEmptyGithub {
            updateParagraph = "Since applying, I've continued actively shipping software and open-source updates on GitHub (\(github))."
        } else {
            updateParagraph = "I remain very interested in the \(role) role and would appreciate the chance to share any updates or additional context."
        }
        let availabilityLine = profile.nonEmptyAvailability
            ?? "I would love to connect for a brief technical chat or answer any questions about my background."

        let body = """
        Hi \(company) recruiting team,

        I hope you are having a productive week!

        I applied for the \(role) position on \(dateAppliedStr) and wanted to follow up briefly on my candidacy.

        \(updateParagraph)

        \(availabilityLine)

        \(profile.signatureBlock)
        """

        return buildMailtoURL(recipient: recipient, subject: subject, body: body)
    }

    private func buildMailtoURL(recipient: String?, subject: String, body: String) -> URL? {
        var components = URLComponents()
        components.scheme = "mailto"
        components.path = recipient ?? extractedContactEmail ?? ""
        components.queryItems = [
            URLQueryItem(name: "subject", value: subject),
            URLQueryItem(name: "body", value: body)
        ]
        return components.url
    }
}

public struct ATSPillars: Codable, Hashable {
    public let core_tech: Int
    public let domain_relevance: Int
    public let impact_metrics: Int
    public let page_budget: Int

    public init(core_tech: Int, domain_relevance: Int, impact_metrics: Int, page_budget: Int) {
        self.core_tech = core_tech
        self.domain_relevance = domain_relevance
        self.impact_metrics = impact_metrics
        self.page_budget = page_budget
    }
}

public struct ATSResult: Codable {
    public let score: Int
    public let match_rate_percent: Int
    public let pillars: ATSPillars?
    public let page_budget_percent: Int?
    public let page_status: String?
    public let matched_keywords: [String]?
    public let missing_keywords: [String]?
    public let strengths: [String]?
    public let suggestions: [String]?
    public let tailored_projects: [String]?
    public let tailored_open_source: [String]?
    public let compilation_time_ms: Int?
    public let job_description: String?
}

public struct GitHubRepo: Identifiable, Codable, Hashable {
    public var id: String { repo }
    public let repo: String
    public let url: String
    public let is_original: Bool?
    public let category: String?
    public let primary_language: String?
    public let topics: [String]?
    public let stars: Int?
    public let ats_bullets: [String]?
    public let last_pushed: String?

    public var isFork: Bool {
        return !(is_original ?? true)
    }

    public var repoBadgeTitle: String {
        return isFork ? "FOSS Fork" : "Original"
    }
}

public struct GitHubReposData: Codable {
    public let last_scanned: String?
    public let username: String?
    public let total_projects: Int?
    public let projects: [GitHubRepo]
}

public struct GitHubReposResponse: Codable {
    public let status: String
    public let data: GitHubReposData
}

public struct InboxEmail: Identifiable, Codable, Hashable {
    public let id: String
    public let app_id: String?
    public let company: String
    public let status: String
    public let subject: String
    public let sender: String
    public let date: String
    public let reason: String?
}

// MARK: - Structural Resume Diff Models

public struct BulletDiffItem: Codable, Hashable {
    public let status: String
    public let old: String?
    public let `new`: String?
}

public struct WorkDiffItem: Codable, Hashable {
    public let name: String
    public let status: String
    public let old_position: String?
    public let new_position: String?
    public let bullets: [BulletDiffItem]?
}

public struct ProjectDiffItem: Codable, Hashable {
    public let name: String
    public let status: String
    public let old_keywords: [String]?
    public let new_keywords: [String]?
    public let bullets: [BulletDiffItem]?
}

public struct OpenSourceDiffItem: Codable, Hashable {
    public let project: String
    public let status: String
    public let bullets: [BulletDiffItem]?
}

public struct ATSDiffMetrics: Codable, Hashable {
    public let score_before: Int?
    public let score_after: Int?
    public let score_delta: Int?
    public let page_budget_before: Int?
    public let page_budget_after: Int?
}

public struct ResumeDiffData: Codable, Hashable {
    public let work: [WorkDiffItem]?
    public let projects: [ProjectDiffItem]?
    public let open_source: [OpenSourceDiffItem]?
    public let skills_added: [String: [String]]?
    public let skills_removed: [String: [String]]?
    public let ats: ATSDiffMetrics?
}

public struct ResumeDiffResponse: Codable {
    public let status: String
    public let is_preview: Bool?
    public let diff: ResumeDiffData?
    public let terminal: String?
    public let message: String?
}
