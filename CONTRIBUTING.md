# Contributing to ResumeForge

Thank you for contributing to ResumeForge!

## Development Setup

```bash
git clone https://github.com/kanishk-upadhyay/resume-forge.git
cd resume-forge
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Optional pre-commit hooks (uses `ruff` configured in `pyproject.toml`):

```bash
pip install pre-commit
pre-commit install
```

## Running Tests

### Python Core, CLI & Web Studio

```bash
python3 -m unittest discover tests
```

Quick CLI smoke checks:

```bash
./bin/resume-forge parse examples/kanishk_cern_fullstack_resume.tex
./bin/resume-forge audit examples/kanishk_cern_fullstack_resume.tex
./bin/resume-forge template list
```

### macOS SwiftUI Studio (`macos/`)

On macOS 14+ with Swift 6.0+:

```bash
cd macos
swift test
swift build -c release
```

## Privacy & Leak-Proof Guidelines

ResumeForge handles sensitive candidate data, so all contributions must follow strict repository hygiene:

1. **No Personal PII in Commits:** Never commit real phone numbers, personal email addresses, private home paths (e.g., `/Users/<name>/...`), or real personal resumes. Use fictional identities (such as `Alex Morgan`, `alex.morgan@example.com`, `+1 (555) 019-2834`) in examples and test fixtures.
2. **No Secrets or Local Daemon State:** Never commit API keys, bot tokens, `.env` files, `*.db` / `*.sqlite*` databases, `*.log` files, `config.json`, `telegram_config.json`, `preferences.json`, `applications.json`, or compiled `*.pdf` outputs.
3. **Local-Only Architecture:** Web Studio (`resume_forge/web/server.py`) and optional local daemons must bind strictly to `127.0.0.1` (`localhost`) and store runtime data outside the repository under `~/.config/resume-forge/`.

## Pull Request Checklist

- Follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `ci:`).
- Ensure `python3 -m unittest discover tests` passes (and `swift test` if modifying `macos/`).
- Verify `git status` and `git diff` contain zero PII, secrets, or generated artifacts.
