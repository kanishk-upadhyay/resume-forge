"""Typst renderer for ResumeData: fast, zero-TeX-Live single-page typesetting."""

import re
from typing import List
from .schema import ResumeData


def escape_typst(text: str) -> str:
    """Escape special Typst markup characters while preserving readable prose."""
    if not text:
        return ""
    clean = re.sub(r'\\(?:textbf|textit|emph|textsc|texttt|underline)\s*\{([^{}]*)\}', r'\1', text)
    clean = re.sub(r'\\href\{[^}]*\}\{([^{}]*)\}', r'\1', clean)
    for ch, rep in (
        ("\\", "\\\\"),
        ("#", "\\#"),
        ("$", "\\$"),
        ("@", "\\@"),
        ("*", "\\*"),
        ("_", "\\_"),
        ("<", "\\<"),
        (">", "\\>"),
    ):
        clean = clean.replace(ch, rep)
    return clean


def escape_typst_string(value: str) -> str:
    """Escape a value for safe interpolation inside a Typst double-quoted string literal."""
    if not value:
        return ""
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", " ")
        .replace("\n", " ")
    )


class TypstRenderer:
    """Converts a ResumeData AST into clean, ATS-friendly Typst source."""

    def __init__(self, data: ResumeData):
        self.data = data

    def to_typst(
        self,
        font_size_pt: float = 10.0,
        line_height: float = 1.25,
        margin_in: float = 0.45,
        paper_size: str = "letter",
    ) -> str:
        paper = "a4" if paper_size.lower() == "a4" else "us-letter"
        leading_em = max(0.35, round(line_height - 0.75, 2))
        b = self.data.basics

        lines: List[str] = [
            f'#set page(paper: "{paper}", margin: {margin_in:.2f}in)',
            f'#set text(font: ("Inter", "Liberation Sans", "Helvetica"), size: {font_size_pt:.1f}pt)',
            f'#set par(leading: {leading_em:.2f}em, spacing: 0.45em)',
            '#show heading.where(level: 2): it => [',
            '  #v(5pt)',
            '  #text(weight: "bold", size: 1.05em)[#upper(it.body)]',
            '  #v(-4pt)',
            '  #line(length: 100%, stroke: 0.6pt + black)',
            '  #v(2pt)',
            ']',
            "",
        ]

        # Header
        lines.append("#align(center)[")
        lines.append(f'  #text(size: 1.8em, weight: "bold")[{escape_typst(b.name)}]')
        contact_parts: List[str] = []
        if b.phone:
            contact_parts.append(escape_typst(b.phone))
        if b.email:
            contact_parts.append(f'#link("mailto:{escape_typst_string(b.email)}")[{escape_typst(b.email)}]')
        loc_str = ", ".join(p for p in (b.location.city, b.location.region, b.location.country_code) if p)
        if loc_str:
            contact_parts.append(escape_typst(loc_str))
        for prof in b.profiles:
            label = prof.url.replace("https://", "").replace("http://", "").rstrip("/") if prof.url else prof.network
            if prof.url:
                contact_parts.append(f'#link("{escape_typst_string(prof.url)}")[{escape_typst(label)}]')
            elif label:
                contact_parts.append(escape_typst(label))
        if contact_parts:
            lines.append("  \\ ")
            lines.append("  " + " | ".join(contact_parts))
        lines.append("]")
        lines.append("")

        if b.summary:
            lines.append("== Summary")
            lines.append(escape_typst(b.summary))
            lines.append("")

        if self.data.education:
            lines.append("== Education")
            for edu in self.data.education:
                dates = " -- ".join(d for d in (edu.start_date, edu.end_date) if d)
                lines.append(f'*{escape_typst(edu.institution)}* #h(1fr) {escape_typst(dates)}')
                degree = " in ".join(p for p in (edu.study_type, edu.area) if p)
                if degree or edu.score:
                    right = f"GPA: {escape_typst(edu.score)}" if edu.score else ""
                    lines.append(f'_{escape_typst(degree)}_ #h(1fr) _{right}_')
                for h in edu.highlights:
                    lines.append(f'- {escape_typst(h)}')
                lines.append("")

        if self.data.work:
            lines.append("== Experience")
            for w in self.data.work:
                dates = " -- ".join(d for d in (w.start_date, w.end_date) if d)
                lines.append(f'*{escape_typst(w.position)}* #h(1fr) {escape_typst(dates)}')
                lines.append(f'_{escape_typst(w.name)}_ #h(1fr) _{escape_typst(w.location)}_')
                for h in w.highlights:
                    lines.append(f'- {escape_typst(h)}')
                lines.append("")

        if self.data.open_source:
            lines.append("== Open-Source Contributions")
            for os_item in self.data.open_source:
                dates = escape_typst(getattr(os_item, "date", ""))
                pr = getattr(os_item, "pr_url", "")
                pr_ref = escape_typst(getattr(os_item, "pr_ref", "") or "PR")
                link = f' #link("{escape_typst_string(pr)}")[{pr_ref}]' if pr else ""
                lines.append(f'*{escape_typst(os_item.project)}* ({escape_typst(os_item.role)}){link} #h(1fr) {dates}')
                for h in os_item.highlights:
                    lines.append(f'- {escape_typst(h)}')
                lines.append("")

        if self.data.projects:
            lines.append("== Projects")
            for proj in self.data.projects:
                dates = " -- ".join(d for d in (proj.start_date, proj.end_date) if d)
                kw = f' | _{escape_typst(", ".join(proj.keywords))}_' if proj.keywords else ""
                lines.append(f'*{escape_typst(proj.name)}*{kw} #h(1fr) {escape_typst(dates)}')
                for h in proj.highlights:
                    lines.append(f'- {escape_typst(h)}')
                lines.append("")

        if self.data.skills:
            lines.append("== Technical Skills")
            for sk in self.data.skills:
                lines.append(f'*{escape_typst(sk.name)}*: {escape_typst(", ".join(sk.keywords))} \\ ')
            lines.append("")

        return "\n".join(lines).strip() + "\n"
