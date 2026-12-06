# ⚡ ResumeForge

> **In-House LaTeX Resume Parser, Reactive Web Studio, macOS SwiftUI Studio & Single-Page PDF Compiler.**  
> *Zero cloud dependencies. No accounts. No subscriptions. Never touch Overleaf again.*

[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)]()
[![macOS](https://img.shields.io/badge/macOS-14%2B%20SwiftUI-000000.svg)]()
[![Engine](https://img.shields.io/badge/compiler-headless--chrome%20%7C%20tectonic-purple.svg)]()
[![Privacy](https://img.shields.io/badge/privacy-100%25%20local-success.svg)]()
[![License](https://img.shields.io/badge/license-MIT-informational.svg)](LICENSE)

---

## 💡 Why ResumeForge?

Online resume tools are broken:
- **Overleaf & Cloud Editors:** Force sign-ups, require manual copy-pasting, and take seconds to compile simple `.tex` files.
- **Hosted Resume Builders:** Lock features behind cloud accounts, collect telemetry, or store sensitive PII and contact info on third-party servers.
- **AI Coding Agents:** Often tell users to *"open Overleaf and paste your resume"* because they lack a localized compiler.

**ResumeForge runs entirely in-house on your machine.** It parses LaTeX resumes into standard JSON Resume, provides both a local Reactive Web Studio and a native macOS SwiftUI Studio, audits ATS compatibility, hunts live ATS job feeds, and compiles pixel-perfect, guaranteed single-page PDFs locally.

---

## 🧩 The Open-Source Suite

1. **CLI & Python Core (`resume_forge/`)** — Bi-directional LaTeX ↔ JSON parser, 7 canonical templates (`cern`, `harvard`, `jakes`, `minimalist`, `quant`, `awesome`, `academic`), single-page auto-fit PDF/image compiler, ATS auditor, structural AST diff, cover letter synthesizer, bullet tailor, variant manager, and direct ATS job hunter.
2. **Local Reactive Web Studio (`resume-forge serve`)** — Split-screen browser editor bound strictly to `127.0.0.1` with Visual Form, Raw LaTeX, Design sliders, ATS Scanner, Page Budget Meter, and 1-click PDF/JSON/LaTeX export.
3. **macOS SwiftUI Studio (`macos/`)** — Native macOS 14+ desktop companion (`ResumeForgeStudio`) featuring application tracking, live PDF preview, ATS inspector, structural resume diffing, inbox stream, recruiter follow-up drafts, and optional candidate profile loading from `~/.config/resume-forge/preferences.json`.
4. **Optional Local Daemons (`~/.config/resume-forge/`)** — User-managed local automation (loopback application tracker on `127.0.0.1:5999`, job scout, Telegram bridge, mail hooks) that stores credentials and candidate runtime state strictly outside the repository. See [SECURITY.md](SECURITY.md).

---

## ✨ Key Features

- ⚡ **In-House Single-Page PDF Compiler:** Compiles `.tex` or `.json` resumes locally using headless Chrome and/or Tectonic with automatic font/margin compression (`auto_fit`) to lock output to 1 page.
- 📜 **Bi-directional LaTeX ↔ JSON:** Ingests LaTeX CVs (`cern`, `jakes`, `awesome`, `harvard`, custom environments) and exports validated [JSON Resume (`resume.json`)](https://jsonresume.org/schema/), HTML, Markdown, or LaTeX.
- 📝 **Local Web Studio:** Interactive split-screen web app (`http://127.0.0.1:8080`) with real-time paper preview, Page Budget Meter, and typography controls.
- 🍎 **Native macOS Studio:** SwiftUI app (`macos/`) for managing applications, inspecting ATS alignment, previewing tailored PDFs, and reviewing diffs.
- 🎯 **Local ATS & Keyword Inspector:** Scores action-verb density, quantifiable impact, page budget, and keyword alignment against raw job descriptions or live ATS URLs.
- ✉️ **Matching Cover Letters & AST Diff:** Synthesizes 1-page cover letters matching your resume template and computes structural diffs with ATS score deltas.
- 🔍 **Direct ATS Job Hunter:** Queries official public ATS APIs (Greenhouse, Lever, SmartRecruiters, Ashby, Workday, Amazon, Aikyam, HN/YC, RSS) and optionally compiles paired single-page PDFs.

---

## 🚀 Quick Start

### 1. Installation
Clone and install in editable mode (or invoke `./bin/resume-forge` directly):
```bash
git clone https://github.com/kanishk-upadhyay/resume-forge.git
cd resume-forge
pip install -e .
chmod +x bin/resume-forge
```

Initialize a starter resume and job hunt preferences profile interactively (or pass `--non-interactive`):
```bash
./bin/resume-forge init
```

### 2. Compile LaTeX or JSON to Single-Page PDF
```bash
# Compile example .tex resume to a single-page PDF
./bin/resume-forge compile examples/kanishk_cern_fullstack_resume.tex -o resume.pdf

# Select any canonical template (cern, harvard, jakes, minimalist, quant, awesome, academic)
./bin/resume-forge compile resume.tex -t harvard -o harvard_resume.pdf

# Render high-DPI PNG screenshot for portfolios
./bin/resume-forge compile resume.tex -f png --dpi 300 -o resume.png

# Batch-compile every registered template simultaneously
./bin/resume-forge compile resume.tex --all-templates -o output/dist/
```

List and inspect available templates:
```bash
./bin/resume-forge template list
./bin/resume-forge template info harvard
```

### 3. Generate Matching One-Page Cover Letter
```bash
# Synthesize a tailored 1-page cover letter matching your resume typography
./bin/resume-forge letter create examples/kanishk_cern_fullstack_resume.tex \
  --company "Acme Corp" \
  --role "Systems Engineer" \
  --template harvard \
  -o cover_letter.pdf

# Export matching cover letter LaTeX, HTML, or JSON
./bin/resume-forge letter export examples/kanishk_cern_fullstack_resume.tex \
  --company "Acme Corp" \
  --role "Quant Developer" \
  -t quant \
  -o letter.tex
```

### 4. Structural Resume AST Diff
```bash
# Compare two resumes with colored terminal output and ATS score delta
./bin/resume-forge diff examples/kanishk_cern_fullstack_resume.tex examples/resume.json

# Export machine-readable diff for CI/CD checks
./bin/resume-forge diff v1_resume.tex v2_resume.tex --json
```

### 5. Parse & Export Between Formats
```bash
# Parse LaTeX to standard JSON Resume
./bin/resume-forge parse examples/kanishk_cern_fullstack_resume.tex -o output/resume.json

# Export to Markdown, HTML, LaTeX, or JSON
./bin/resume-forge export examples/kanishk_cern_fullstack_resume.tex -f html -t minimalist -o output/resume.html
```

### 6. Run ATS & Page Budget Audit
```bash
# Audit against raw text
./bin/resume-forge audit examples/kanishk_cern_fullstack_resume.tex \
  --jd "Seeking fullstack engineer with Python, C, React, Vue.js, Linux, Nginx, Docker, Git"

# Audit directly against a live job posting URL (Greenhouse, Lever, Ashby, etc.)
./bin/resume-forge audit resume.tex --jd-url "https://boards.greenhouse.io/stripe/jobs/12345"
```
**Sample Output:**
```text
=======================================================
  RESUME FORGE - ATS & LAYOUT AUDIT: Alex Morgan
=======================================================
ATS Health Score    : 84 / 100
Page Budget         : 100% (Optimal (Single Page))
Estimated Content   : ~50 lines

[+] Strengths:
  ✓ Contains 3 active profile links.
  ✓ 2 experience roles listed.
  ✓ Education section clearly specified.
  ✓ 23 technical skills categorized across 3 domains.
  ✓ 78% of bullet points start with strong action verbs.
  ✓ 2 bullets contain quantifiable impact metrics.
  ✓ Zero AI clichés detected.
  ✓ High technical alignment: 8 core skills matched.

[✓] Matched JD Keywords: C, Linux, Python, Docker, Git, Nginx, React, Vue.js
=======================================================
```

### 7. Tailor Bullets & Manage Variants
```bash
# Interactive rule-based (or optional local Ollama / Gemini) bullet tailoring
./bin/resume-forge tailor examples/kanishk_cern_fullstack_resume.tex \
  --jd "Software Engineer - Distributed Systems, Python, Docker" \
  -i -o output/tailored.tex

# Manage tailored resume variants under variants/
./bin/resume-forge variant list
./bin/resume-forge variant diff canonical systems_lowlevel
./bin/resume-forge variant compile canonical -o output/canonical.pdf
```

### 8. Launch Local Reactive Web Studio
```bash
./bin/resume-forge serve --port 8080
```
Opens `http://127.0.0.1:8080` in your browser. Edit visually or edit raw LaTeX with real-time preview, Page Budget Meter, and 1-click PDF/JSON/LaTeX export.

### 9. Hunt Verified Live Jobs via Direct ATS APIs
Query official public JSON endpoints directly with zero scrapers:
```bash
# Search live postings across configured boards and auto-compile single-page PDFs
./bin/resume-forge hunt --role "software engineer" --location "Remote" --compile

# Target specific company or board
./bin/resume-forge hunt \
  --provider greenhouse \
  --company stripe \
  --role "backend" \
  --location "Remote" \
  --compile

# Export verified listings as JSON
./bin/resume-forge hunt --provider greenhouse --company stripe --json

# Geographic filters: keep India/Remote, reject US-only remote postings
./bin/resume-forge hunt --location "India,Remote,Worldwide" \
  --exclude-location "United States,USA"

# Only explicitly remote postings
./bin/resume-forge hunt --remote-only
```

`hunt` also reads `locations`, `exclude_locations`, `remote_only`, and `custom_boards` from a JSON profile via `--profile preferences.json`, so the same filters apply to scheduled runs.

Shell autocompletion scripts are also available:
```bash
./bin/resume-forge completion zsh
```

---

## 🖥️ Web Studio Architecture

```text
┌─────────────────────────────────────────────────────────────────────────────────┐
│                     IN-HOUSE RESUME STUDIO (127.0.0.1:8080)                     │
├───────────────────────────────┬─────────────────────────────────────────────────┤
│  LEFT PANE: Editor & Engine   │  RIGHT PANE: Live A4/Letter Preview             │
│                               │                                                 │
│  [Visual Form] [Raw LaTeX]    │  ┌───────────────────────────────────────────┐  │
│  [Design]      [ATS Scanner]  │  │ ALEX MORGAN                               │  │
│                               │  │ +1 (555) 019-2834 | alex.morgan@example.com│ │
│  • Contact & Links            │  │ ───────────────────────────────────────── │  │
│  • Experience & Bullets       │  │ EDUCATION                                 │  │
│  • Projects & Tech Stacks     │  │ EXPERIENCE                                │  │
│  • Grouped Skills             │  │ OPEN-SOURCE CONTRIBUTIONS                 │  │
│                               │  │ PROJECTS                                  │  │
│  Page Budget: [100% - 1 Page] │  │ TECHNICAL SKILLS                          │  │
│                               │  └───────────────────────────────────────────┘  │
│  [📥 Import .tex] [💾 Save]   │  [⚡ One-Click In-House Single-Page PDF]         │
│  [📤 Export LaTeX]            │  [📄 Export JSON Resume] [📋 Copy ATS Text]     │
└───────────────────────────────┴─────────────────────────────────────────────────┘
```

---

## 🍎 macOS SwiftUI Studio

On macOS 14+ (Sonoma or newer) with Swift 6.0+:

```bash
cd macos
swift test
./build_app.sh
```

This builds `ResumeForgeStudio` in release mode and bundles `ResumeForge Studio.app` into `/Applications` (or `~/Applications` if `/Applications` is not writable). To customize your local candidate profile for email/follow-up drafts, add a `"candidate"` object in `~/.config/resume-forge/preferences.json`; without it, the app uses neutral open-source defaults.

---

## 🐍 Python API

Import and automate `resume-forge` directly in Python scripts:

```python
from resume_forge.core import LatexResumeParser, ResumeCompiler, ResumeExporter, ATSAnalyzer

# 1. Parse LaTeX
with open("examples/kanishk_cern_fullstack_resume.tex", encoding="utf-8") as f:
    tex_code = f.read()
resume_data = LatexResumeParser(tex_code).parse()

# 2. Inspect ATS & page budget
analyzer = ATSAnalyzer(resume_data)
report = analyzer.analyze(job_description="Software Engineer - Distributed Systems, Python, Docker")
print(f"ATS Score: {report['score']} | Page Budget: {report['page_budget_percent']}%")

# 3. Compile to single-page PDF
compiler = ResumeCompiler()
compiler.compile_resume(
    data=resume_data,
    output_pdf_path="output/tailored_resume.pdf",
    font_size_pt=9.5,
    margin_in=0.35,
)
```

---

## 🤖 AI Agent & Skill Integration

ResumeForge includes an Antigravity Agent Skill in [`.gemini/skills/resume-forge/SKILL.md`](.gemini/skills/resume-forge/SKILL.md).

When registered:
1. AI agents working on `.tex` or `.json` resumes automatically invoke `resume-forge` locally.
2. Agents never prompt you to upload resumes to Overleaf or third-party cloud builders.

---

## 🧪 Testing & Verification

Run the Python unit test suite:
```bash
python3 -m unittest discover tests
```

Run the macOS SwiftUI Studio tests:
```bash
cd macos && swift test
```

---

## 🤝 Contributing & Security

- See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, test commands, and PII hygiene guidelines.
- See [SECURITY.md](SECURITY.md) for reporting vulnerabilities and details on the local-only architecture.

---

## 📜 License

[MIT License](LICENSE). Designed and engineered by [Kanishk Upadhyay](https://github.com/kanishk-upadhyay).
