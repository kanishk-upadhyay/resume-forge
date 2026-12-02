import Foundation

/// Candidate identity and pitch metadata loaded from `~/.config/resume-forge/preferences.json`.
/// Falls back to clean, neutral open-source defaults when no preferences file is present.
public struct CandidateProfile: Codable, Equatable, Sendable {
    public var name: String?
    public var email: String?
    public var phone: String?
    public var city: String?
    public var state: String?
    public var country: String?
    public var university: String?
    public var degree: String?
    public var major: String?
    public var grad_year: Int?
    public var github: String?
    public var gitlab: String?
    public var linkedin: String?
    public var portfolio: String?
    public var headline: String?
    public var highlights: [String]?
    public var availability: String?

    public static let neutralDefault = CandidateProfile()

    public init(
        name: String? = nil,
        email: String? = nil,
        phone: String? = nil,
        city: String? = nil,
        state: String? = nil,
        country: String? = nil,
        university: String? = nil,
        degree: String? = nil,
        major: String? = nil,
        grad_year: Int? = nil,
        github: String? = nil,
        gitlab: String? = nil,
        linkedin: String? = nil,
        portfolio: String? = nil,
        headline: String? = nil,
        highlights: [String]? = nil,
        availability: String? = nil
    ) {
        self.name = name
        self.email = email
        self.phone = phone
        self.city = city
        self.state = state
        self.country = country
        self.university = university
        self.degree = degree
        self.major = major
        self.grad_year = grad_year
        self.github = github
        self.gitlab = gitlab
        self.linkedin = linkedin
        self.portfolio = portfolio
        self.headline = headline
        self.highlights = highlights
        self.availability = availability
    }

    public static var defaultPreferencesURL: URL {
        FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent(".config", isDirectory: true)
            .appendingPathComponent("resume-forge", isDirectory: true)
            .appendingPathComponent("preferences.json", isDirectory: false)
    }

    /// Loads `candidate` from a `preferences.json` file, returning `neutralDefault`
    /// when the file does not exist, cannot be decoded, or lacks a `candidate` object.
    public static func load(from url: URL = defaultPreferencesURL) -> CandidateProfile {
        guard let data = try? Data(contentsOf: url) else {
            return .neutralDefault
        }
        return decode(from: data)
    }

    /// Decodes `candidate` from raw `preferences.json` data, returning `neutralDefault` on failure.
    public static func decode(from data: Data) -> CandidateProfile {
        struct PreferencesEnvelope: Decodable {
            let candidate: CandidateProfile?
        }
        guard let envelope = try? JSONDecoder().decode(PreferencesEnvelope.self, from: data),
              let candidate = envelope.candidate else {
            return .neutralDefault
        }
        return candidate
    }

    private static func trimmed(_ value: String?) -> String? {
        guard let value = value?.trimmingCharacters(in: .whitespacesAndNewlines), !value.isEmpty else {
            return nil
        }
        return value
    }

    public var nonEmptyName: String? { Self.trimmed(name) }
    public var nonEmptyEmail: String? { Self.trimmed(email) }
    public var nonEmptyPhone: String? { Self.trimmed(phone) }
    public var nonEmptyUniversity: String? { Self.trimmed(university) }
    public var nonEmptyDegree: String? { Self.trimmed(degree) }
    public var nonEmptyMajor: String? { Self.trimmed(major) }
    public var nonEmptyGithub: String? { Self.trimmed(github) }
    public var nonEmptyGitlab: String? { Self.trimmed(gitlab) }
    public var nonEmptyLinkedin: String? { Self.trimmed(linkedin) }
    public var nonEmptyPortfolio: String? { Self.trimmed(portfolio) }
    public var nonEmptyHeadline: String? { Self.trimmed(headline) }
    public var nonEmptyAvailability: String? { Self.trimmed(availability) }

    public var nonEmptyHighlights: [String] {
        (highlights ?? []).compactMap { Self.trimmed($0) }
    }

    public var backgroundSentence: String {
        var parts: [String] = []
        if let major = nonEmptyMajor {
            parts.append("a \(major) student")
        } else if let degree = nonEmptyDegree {
            parts.append("a \(degree) candidate")
        } else {
            parts.append("a software engineer")
        }
        if let university = nonEmptyUniversity {
            parts.append("at \(university)")
        }
        if let gradYear = grad_year {
            parts.append("(Class of \(gradYear))")
        }
        return "I am \(parts.joined(separator: " ")) with strong software engineering and systems foundations."
    }

    public var signatureBlock: String {
        var lines: [String] = [
            "Best regards,",
            nonEmptyName ?? "Your Name"
        ]
        if let github = nonEmptyGithub {
            lines.append("GitHub: \(github)")
        }
        if let gitlab = nonEmptyGitlab {
            lines.append("GitLab: \(gitlab)")
        }
        if let linkedin = nonEmptyLinkedin {
            lines.append("LinkedIn: \(linkedin)")
        }
        if let portfolio = nonEmptyPortfolio {
            lines.append("Portfolio: \(portfolio)")
        }
        let contactParts = [
            nonEmptyEmail.map { "Email: \($0)" },
            nonEmptyPhone.map { "Phone: \($0)" }
        ].compactMap { $0 }
        if !contactParts.isEmpty {
            lines.append(contactParts.joined(separator: " | "))
        }
        return lines.joined(separator: "\n")
    }
}
