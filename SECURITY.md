# Security Policy

## Reporting a Vulnerability or PII Exposure

If you discover a security vulnerability, hardcoded secret, or accidental personal data (PII) exposure in ResumeForge:

1. **Do not open a public issue** with exploit details, leaked credentials, or sensitive personal information.
2. Report privately via [GitHub Security Advisories](https://github.com/kanishk-upadhyay/resume-forge/security/advisories/new).
3. Include affected file paths, steps to reproduce, and any suggested remediation.

## Local-Only Architecture & Threat Model

ResumeForge is designed to run **100% locally** with zero cloud accounts or telemetry:

- **Core CLI & Web Studio (`resume-forge serve`):** Runs locally on `127.0.0.1` (loopback only) and compiles resumes in-house using headless Chrome or Tectonic. Sample endpoints serve synthetic placeholder data.
- **macOS SwiftUI Studio (`macos/`):** Communicates only with local state/services and reads optional candidate profile settings from `~/.config/resume-forge/preferences.json`, falling back to neutral defaults when absent.
- **Optional Local Daemons (`~/.config/resume-forge/`):**
  - Background tracker, Telegram bridge, scout, and mail hooks are optional user-managed local processes that live outside the source repository.
  - Sensitive credentials (`config.json` for LLM keys, `telegram_config.json` for bot tokens) and personal runtime state (`applications.db`, `preferences.json`, `applications.json`, `seen_jobs.json`, `inbox_feed.json`, `github_highlights.json`, `thunderbird_state.json`, `*.log`) must remain in `~/.config/resume-forge/` with restrictive file permissions (`chmod 600` for secret configs).
  - Local HTTP services bind strictly to `127.0.0.1` with localhost-scoped CORS.

## Repository Protections

`.gitignore` blocks accidental commits of databases (`*.db`, `*.db-*`, `*.sqlite*`), logs (`*.log`), environment files (`.env`, `.env.*`), PDFs (`*.pdf`), generated test artifacts (`examples/test_resume.json`), and local daemon configs (`config.json`, `telegram_config.json`, `preferences.json`, `applications.json`, `seen_jobs.json`, `inbox_feed.json`, `github_highlights.json`, `thunderbird_state.json`).
