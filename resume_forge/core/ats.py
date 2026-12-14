"""ATS Keyword Scanner, Readability Analyzer, and Multi-Factor Score Inspector.

Powered by:
- YAKE (Yet Another Keyword Extractor) for multi-word engineering keyphrases
- scikit-learn TF-IDF Vectorizer & Cosine Similarity for true document overlap
- Canonical Technical Ontology (curated technology families and aliases)
- Google XYZ formula & single-page budget compliance
"""

import re
from typing import Dict, List, Any, Optional, Set, Tuple

try:
    import yake
    HAS_YAKE = True
except ImportError:
    yake = None
    HAS_YAKE = False

try:
    from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
    from sklearn.metrics.pairwise import cosine_similarity
    HAS_SKLEARN = True
except ImportError:
    TfidfVectorizer = None
    cosine_similarity = None
    ENGLISH_STOP_WORDS = set()
    HAS_SKLEARN = False

from .schema import ResumeData

STRONG_ACTION_VERBS = {
    "accelerated", "achieved", "analyzed", "architected", "audited", "authored", "automated",
    "benchmarked", "boosted", "built", "centralized", "championed", "co-authored", "co-founded",
    "collaborated", "compiled", "conducted", "configured", "constructed", "containerized", "created",
    "cut", "debugged", "decreased", "decoupled", "delivered", "deployed", "designed", "developed",
    "diagnosed", "directed", "drove", "earned", "engineered", "enhanced", "established",
    "executed", "formulated", "founded", "generated", "guided", "headed",
    "implemented", "improved", "increased", "indexed", "initiated", "installed", "instrumented",
    "integrated", "isolated", "launched", "led", "maintained", "managed", "mentored",
    "migrated", "modeled", "modernized", "monitored", "negotiated", "optimized",
    "orchestrated", "overhauled", "parallelized", "partitioned", "patched", "profiled", "provisioned",
    "published", "quantified", "re-architected", "reduced", "refactored", "reproduced", "resolved",
    "restructured", "revamped", "saved", "scaled", "secured", "sharded", "standardized",
    "streamlined", "strengthened", "synthesized", "tested", "trained", "triaged", "validated", "virtualized"
}

SHORT_TECH_TERMS = {
    "c", "go", "r", "js", "ts", "ai", "ml", "ui", "ux", "ci", "cd", "os", "ip", "db", "qa", "ar", "vr"
}

SPECIAL_TECH_TOKENS = {
    "c++", "c#", ".net", "node.js", "vue.js", "react.js", "next.js", "nest.js", "three.js"
}

STOP_WORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but", "by",
    "can", "cannot", "could", "did", "do", "does", "doing", "down", "during", "each", "few", "for",
    "from", "further", "had", "has", "have", "having", "he", "her", "here", "hers", "him", "his",
    "how", "i", "if", "in", "into", "is", "it", "its", "me", "more", "most", "my", "no", "nor",
    "not", "of", "off", "on", "once", "only", "or", "other", "our", "ours", "out", "over", "own",
    "same", "she", "should", "so", "some", "such", "than", "that", "the", "their", "theirs", "them",
    "then", "there", "these", "they", "this", "those", "through", "to", "too", "under", "until", "up",
    "very", "was", "we", "were", "what", "when", "where", "which", "while", "who", "whom", "why",
    "with", "would", "you", "your", "yours", "seeking", "looking", "experienced", "required",
    "requirements", "preferred", "years", "role", "work", "candidate", "responsibilities", "qualifications", "experience"
}

AI_CLICHE_WORDS = {
    "spearheaded", "synergized", "leveraged", "pioneered", "passionate",
    "results-driven", "hardworking", "detail-oriented", "team-player",
    "self-starter", "dynamic", "thought-leader", "utilized", "assisted with",
    "helped to", "responsible for", "seasoned"
}

# Canonical Ontology: Alias mapping -> Display Canonical Name
CANONICAL_TECH_ONTOLOGY: Dict[str, str] = {
    # Systems, Low-Level, Drivers & OS
    "c++": "C++", "c++23": "C++", "c++20": "C++", "c++17": "C++", "c++14": "C++", "c++11": "C++",
    "c": "C", "linux": "Linux", "posix": "POSIX Systems", "ubuntu": "Linux (Ubuntu)",
    "kernel": "Kernel Architecture", "driver": "Device Drivers", "drivers": "Device Drivers",
    "rndis": "RNDIS Drivers", "libusb": "libusb", "usb": "USB Protocols",
    "systemd": "systemd", "multithreading": "Multithreading", "multithreaded": "Multithreading",
    "concurrency": "Concurrency", "concurrent": "Concurrency",
    "real time": "Real-Time Systems", "real-time": "Real-Time Systems", "rtos": "Real-Time Systems",
    "low latency": "Low Latency", "low-latency": "Low Latency", "lock-free": "Lock-Free Queues",
    "can bus": "CAN Bus", "telemetry": "Telemetry Protocols", "socket": "Socket Programming",
    "sockets": "Socket Programming", "memory management": "Memory Management",
    "gdb": "GDB Debugging", "valgrind": "Valgrind Profiling", "perf": "Perf Profiling",
    "ipc": "IPC Communication", "hardware-in-the-loop": "HIL Simulation", "hil": "HIL Simulation",
    "embedded": "Embedded Systems",

    # Programming Languages
    "python": "Python", "swift": "Swift", "rust": "Rust", "go": "Go", "golang": "Go",
    "typescript": "TypeScript", "javascript": "JavaScript", "sql": "SQL", "bash": "Bash",
    "shell": "Shell Scripting", "java": "Java", "kotlin": "Kotlin", "c#": "C#",
    ".net": ".NET", "html": "HTML", "css": "CSS",

    # Backend, Databases & Distributed Systems
    "docker": "Docker", "container": "Docker Containers", "containers": "Docker Containers",
    "kubernetes": "Kubernetes", "k8s": "Kubernetes", "git": "Git", "gitlab": "GitLab CI/CD",
    "github actions": "GitHub Actions", "ci/cd": "CI/CD Pipelines", "cicd": "CI/CD Pipelines",
    "nginx": "Nginx", "redis": "Redis", "postgresql": "PostgreSQL", "postgres": "PostgreSQL",
    "mysql": "MySQL", "sqlite": "SQLite", "mongodb": "MongoDB", "mongo": "MongoDB",
    "fastapi": "FastAPI", "flask": "Flask", "graphql": "GraphQL", "kafka": "Kafka",
    "aws": "AWS", "gcp": "GCP", "azure": "Azure", "terraform": "Terraform",
    "grpc": "gRPC", "rest": "REST APIs", "restful": "REST APIs", "api": "REST APIs", "apis": "REST APIs",
    "microservices": "Microservices", "distributed systems": "Distributed Systems",
    "distributed": "Distributed Systems", "high throughput": "High-Throughput I/O",
    "sqlalchemy": "SQLAlchemy", "orm": "ORM Architecture", "redux": "Redux",

    # AI / ML & Data
    "pytorch": "PyTorch", "tensorflow": "TensorFlow", "cuda": "CUDA",
    "llm": "LLMs", "llms": "LLMs", "rag": "RAG",

    # Web & Native macOS/iOS
    "react": "React", "vue": "Vue.js", "vue.js": "Vue.js", "next.js": "Next.js", "nextjs": "Next.js",
    "nest.js": "Nest.js", "nestjs": "Nest.js", "three.js": "Three.js", "threejs": "Three.js", "vite": "Vite",
    "node.js": "Node.js", "nodejs": "Node.js", "swiftui": "SwiftUI", "appkit": "AppKit",
    "cocoa": "Cocoa", "instruments": "Instruments Profiling", "xctest": "XCTest",
    "apple silicon": "Apple Silicon Optimization", "pwa": "PWA Architecture",
    "service worker": "Service Workers", "service workers": "Service Workers",
    "tailwind": "Tailwind CSS", "tailwind css": "Tailwind CSS", "tailwindcss": "Tailwind CSS",
    "tailwind-css": "Tailwind CSS", "web performance": "Web Performance", "spa": "SPA Architecture",

    # Core CS & Quality
    "algorithms": "Algorithms", "data structures": "Data Structures",
    "automated testing": "Automated Testing", "unit testing": "Unit Testing", "unit tests": "Unit Testing",
    "integration testing": "Integration Testing", "performance optimization": "Performance Optimization",
    "optimization": "Performance Optimization", "profiling": "Performance Profiling",
    "system architecture": "System Architecture"
}

SPECIAL_TOKEN_PATTERNS = {
    "c++": r"(?<![a-zA-Z0-9])c\+\+(?![a-zA-Z0-9])",
    "c#": r"(?<![a-zA-Z0-9])c#(?![a-zA-Z0-9])",
    ".net": r"(?<![a-zA-Z0-9])\.net(?![a-zA-Z0-9])",
    "node.js": r"(?<![a-zA-Z0-9])node\.js(?![a-zA-Z0-9])",
    "vue.js": r"(?<![a-zA-Z0-9])vue\.js(?![a-zA-Z0-9])",
    "next.js": r"(?<![a-zA-Z0-9])next\.js(?![a-zA-Z0-9])",
    "c": r"(?<![a-zA-Z0-9-])c(?![a-zA-Z0-9+#-])",
    "js": r"(?<![a-zA-Z0-9.])js(?![a-zA-Z0-9])",
    "ts": r"(?<![a-zA-Z0-9.])ts(?![a-zA-Z0-9])",
    "r": r"(?<![a-zA-Z0-9])r(?![a-zA-Z0-9])",
    "go": r"(?<![a-zA-Z0-9])go(?![a-zA-Z0-9])",
}


def match_tech_token(token: str, text_lower: str) -> bool:
    """Accurately checks for special characters like C++, C#, .NET, Node.js and word boundaries."""
    if token in SPECIAL_TOKEN_PATTERNS:
        return bool(re.search(SPECIAL_TOKEN_PATTERNS[token], text_lower))
    return bool(re.search(r'\b' + re.escape(token) + r'\b', text_lower))


class ATSAnalyzer:
    """Analyzes resume data against job descriptions using YAKE keyphrases, TF-IDF, and 4-pillar scoring."""

    def __init__(self, data: ResumeData):
        self.data = data

    def _extract_canonical_skills(self, text: str) -> List[str]:
        text_lower = text.lower()
        matched: List[str] = []
        for token, canonical in CANONICAL_TECH_ONTOLOGY.items():
            if match_tech_token(token, text_lower):
                if canonical not in matched:
                    matched.append(canonical)
        return matched

    @staticmethod
    def _split_jd_sections(job_description: str) -> Tuple[str, str, str]:
        """Partition a job description into (required_text, preferred_text, general_text)."""
        req_chunks: List[str] = []
        pref_chunks: List[str] = []
        gen_chunks: List[str] = []

        current = "general"
        req_re = re.compile(
            r'^\s*(?:#+|>|\*|-)?\s*(?:minimum\s+qualifications|basic\s+qualifications|required(?:\s+skills|\s+qualifications)?|requirements|what\s+you(?:\'ll|\s+will)?\s+need|must\s+have|who\s+you\s+are)\b',
            re.IGNORECASE,
        )
        pref_re = re.compile(
            r'^\s*(?:#+|>|\*|-)?\s*(?:preferred(?:\s+qualifications|\s+skills)?|nice\s+to\s+have|bonus(?:\s+points)?|good\s+to\s+have|plus(?:es)?|desired\s+skills)\b',
            re.IGNORECASE,
        )
        gen_re = re.compile(
            r'^\s*(?:#+|>|\*|-)?\s*(?:about\s+(?:us|the\s+role)|responsibilities|what\s+you(?:\'ll|\s+will)\s+do|benefits|compensation|equal\s+opportunity)\b',
            re.IGNORECASE,
        )

        for line in job_description.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            is_header_shape = (
                not re.match(r'^[-*•]\s+', stripped)
                and (len(stripped) <= 65 or stripped.endswith(":") or stripped.startswith("#"))
            )
            if is_header_shape:
                if pref_re.search(stripped):
                    current = "preferred"
                elif req_re.search(stripped):
                    current = "required"
                elif gen_re.search(stripped):
                    current = "general"

            if current == "required":
                req_chunks.append(stripped)
            elif current == "preferred":
                pref_chunks.append(stripped)
            else:
                gen_chunks.append(stripped)

        return "\n".join(req_chunks), "\n".join(pref_chunks), "\n".join(gen_chunks)

    @staticmethod
    def _compute_pure_tfidf_cosine(doc_a: str, doc_b: str) -> float:
        """Pure-Python sublinear-TF + domain-IDF cosine similarity over unigrams and bigrams."""
        import math
        from collections import Counter

        stop = {
            "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has",
            "have", "in", "is", "it", "of", "on", "or", "that", "the", "to", "was",
            "were", "will", "with", "you", "your", "our", "we", "this", "their",
        }

        def _ngrams(text: str) -> List[str]:
            toks = [t for t in re.findall(r'[a-z0-9\+\#\.]{2,}|(?<![a-z0-9-])(?:c|r)(?![a-z0-9+#-])', text.lower()) if t not in stop]
            bigrams = [f"{toks[i]}_{toks[i + 1]}" for i in range(len(toks) - 1)]
            return toks + bigrams

        tf_a = Counter(_ngrams(doc_a))
        tf_b = Counter(_ngrams(doc_b))
        if not tf_a or not tf_b:
            return 0.0

        # Use sublinear TF and boost technical/bigram terms instead of 2-doc IDF inversion
        tech_terms = set(CANONICAL_TECH_ONTOLOGY.keys())
        vocab = set(tf_a.keys()) | set(tf_b.keys())
        dot = 0.0
        norm_a = 0.0
        norm_b = 0.0
        for term in vocab:
            weight = 2.0 if (term in tech_terms or "_" in term) else 1.0
            ca = tf_a.get(term, 0)
            cb = tf_b.get(term, 0)
            wa = (1.0 + math.log(ca)) * weight if ca > 0 else 0.0
            wb = (1.0 + math.log(cb)) * weight if cb > 0 else 0.0
            dot += wa * wb
            norm_a += wa * wa
            norm_b += wb * wb

        if norm_a <= 0.0 or norm_b <= 0.0:
            return 0.0
        return dot / (math.sqrt(norm_a) * math.sqrt(norm_b))

    def analyze(self, job_description: str = "") -> Dict[str, Any]:
        """Runs a complete calibrated 4-pillar ATS audit."""
        base_hygiene_score = 100
        suggestions: List[str] = []
        strengths: List[str] = []

        # 1. Contact & Section Hygiene
        b = self.data.basics
        if not b.name:
            base_hygiene_score -= 20
            suggestions.append("Missing candidate name.")
        if not b.email:
            base_hygiene_score -= 15
            suggestions.append("Missing email address.")
        if not b.phone:
            base_hygiene_score -= 10
            suggestions.append("Missing phone number.")
        if not b.profiles:
            base_hygiene_score -= 5
            suggestions.append("Consider adding GitHub or LinkedIn profile links.")
        else:
            strengths.append(f"Contains {len(b.profiles)} active profile links.")

        if not self.data.work:
            base_hygiene_score -= 15
            suggestions.append("No work experience or internships detected.")
        else:
            strengths.append(f"{len(self.data.work)} experience roles listed.")

        if not self.data.education:
            base_hygiene_score -= 10
            suggestions.append("No education section detected.")
        else:
            strengths.append("Education section clearly specified.")

        if not self.data.skills:
            base_hygiene_score -= 10
            suggestions.append("No categorized skills section detected.")
        else:
            total_skills = sum(len(s.keywords) for s in self.data.skills)
            strengths.append(f"{total_skills} technical skills categorized across {len(self.data.skills)} domains.")

        # 2. Action Verbs & Google XYZ Quantified Metrics
        all_bullets: List[str] = []
        for w in self.data.work:
            all_bullets.extend(w.highlights)
        for p in self.data.projects:
            all_bullets.extend(p.highlights)
        for os_item in self.data.open_source:
            all_bullets.extend(os_item.highlights)

        action_verb_count = 0
        metric_count = 0

        metric_pattern = re.compile(
            r'(?:'
            r'\b\d+(?:\.\d+)?%(?!\w)'
            r'|[\$€£₹]\s*\d+(?:\.\d+)?[kKmMbB]?'
            r'|\b\d+(?:\.\d+)?\s*(?:x|X|-fold)\b'
            r'|\bO\([1nN\^log\s\+\*]+\)'
            r'|\b(?:zero|0)\s+(?:crashes|leaks|downtime|regressions|defects|errors|vulnerabilities|outages)\b'
            r'|\b\d+(?:\.\d+)?(?:,\d+)*\s*[kKmMbB]?\+?\s*(?:'
            r'users|requests|qps|rps|tps|req/s|ops/s|ms|ns|µs|us|seconds|secs?|'
            r'minutes|mins?|hours|hrs?|days|lines|stars|commits|prs|mrs|issues|'
            r'endpoints|daemons|services|nodes|clusters|containers|microservices|'
            r'tables|records|events|queries|downloads|clients|subscribers|tests|'
            r'benchmarks|cores|threads|vcpus|bytes|kb|mb|gb|tb|pb'
            r')\b)',
            re.IGNORECASE
        )

        for bullet in all_bullets:
            clean_b = re.sub(r'\\(?:textbf|textit|emph|textsc|texttt|underline)\s*\{((?:[^{}]|\{[^{}]*\})*)\}', r'\1', bullet)
            clean_b = re.sub(r'\\[a-zA-Z]+(?:\*|\b)(?:\[[^\]]*\])?(?:\{[^{}]*\})?', '', clean_b)
            clean_b = clean_b.replace('**', '').replace('__', '').replace('*', '')
            words = re.findall(r'\b[a-zA-Z]+(?:-[a-zA-Z]+)?\b', clean_b.lower())
            if words and words[0] in STRONG_ACTION_VERBS:
                action_verb_count += 1
            if metric_pattern.search(bullet):
                metric_count += 1

        total_bullets = max(1, len(all_bullets))
        verb_pct = min(100.0, (action_verb_count / total_bullets) * 100)
        metric_pct = min(100.0, (metric_count / total_bullets) * 100)

        if verb_pct >= 60:
            strengths.append(f"{int(verb_pct)}% of bullet points start with strong action verbs.")
        else:
            suggestions.append("Improve action verb density in bullet points.")

        if metric_count >= 1:
            strengths.append(f"{metric_count} bullets contain quantifiable impact metrics.")
        else:
            suggestions.append("Add more quantifiable outcomes (e.g. latency, throughput, scale).")

        # 3. Anti-AI Cliche Audit
        found_cliches = []
        for bullet in all_bullets:
            bullet_lower = bullet.lower()
            for cliche in AI_CLICHE_WORDS:
                if re.search(rf'\b{re.escape(cliche)}\b', bullet_lower):
                    if cliche not in found_cliches:
                        found_cliches.append(cliche)

        if found_cliches:
            base_hygiene_score -= min(10, len(found_cliches) * 2)
            suggestions.append(f"Detected weak buzzwords: {', '.join(found_cliches)}.")
        else:
            strengths.append("Zero AI clichés detected.")

        # 4. Page Budget Estimation (assuming letter size, 10pt font)
        estimated_lines = 4  # Header
        estimated_lines += len(self.data.education) * 3 + sum(len(e.highlights) for e in self.data.education)
        estimated_lines += len(self.data.work) * 3 + sum(len(w.highlights) for w in self.data.work)
        estimated_lines += len(self.data.open_source) * 2 + sum(len(o.highlights) for o in self.data.open_source)
        estimated_lines += len(self.data.projects) * 3 + sum(len(p.highlights) for p in self.data.projects)
        estimated_lines += len(self.data.skills) * 2

        page_budget_pct = min(150, int((estimated_lines / 50.0) * 100))
        page_status = "Optimal (Single Page)"
        page_budget_score = 100
        if page_budget_pct > 105:
            page_status = "Warning: Likely overflowing to Page 2"
            page_budget_score = max(50, 100 - (page_budget_pct - 100) * 2)
            suggestions.append(f"Content volume is at {page_budget_pct}%. Trim bullets to fit 1 page.")
        elif page_budget_pct < 70:
            page_status = "Spare Room: Space for additional projects or metrics"

        # 5. Technical Skills Extraction (Required vs Preferred weighting + Semantic Similarity)
        matched_keywords: List[str] = []
        unverified_matched: List[str] = []
        missing_keywords: List[str] = []
        required_missing: List[str] = []
        preferred_missing: List[str] = []
        semantic_similarity_pct = 0
        has_jd = bool(job_description and job_description.strip())
        # Without a JD there is nothing to align against, so the alignment pillars
        # are "not evaluated" (0) instead of silently perfect (100/80).
        core_tech_score = 100 if has_jd else 0
        domain_relevance_score = 80 if has_jd else 0
        impact_score = int(verb_pct * 0.5 + min(100.0, metric_pct * 1.5) * 0.5)

        # Include every section that is printed on the PDF. Project tech tags and
        # open-source context are visible to a human/ATS reader, so scoring the
        # resume without them made project-importance changes invisible to the
        # score. Bullets alone are not the whole document.
        project_text = " ".join(
            " ".join(part for part in (p.name, p.description, ", ".join(p.keywords)) if part)
            for p in self.data.projects
        )
        open_source_text = " ".join(
            " ".join(part for part in (o.project, o.role) if part)
            for o in self.data.open_source
        )
        resume_full_text = " ".join([
            b.name, b.summary,
            " ".join(all_bullets),
            project_text,
            open_source_text,
            " ".join([f"{s.name}: {', '.join(s.keywords)}" for s in self.data.skills])
        ])
        skill_text = " ".join([f"{s.name}: {', '.join(s.keywords)}" for s in self.data.skills])
        evidence_text = " ".join([
            b.summary,
            " ".join(all_bullets),
            project_text,
            open_source_text,
        ])
        candidate_skills = self._extract_canonical_skills(resume_full_text)
        evidence_skills = self._extract_canonical_skills(evidence_text)

        if has_jd:
            jd_clean = job_description.strip()
            req_text, pref_text, gen_text = self._split_jd_sections(jd_clean)
            req_skills = self._extract_canonical_skills(req_text) if req_text else []
            pref_skills = self._extract_canonical_skills(pref_text) if pref_text else []
            all_jd_skills = self._extract_canonical_skills(jd_clean)

            # Extract dynamic multi-word phrases using YAKE
            if HAS_YAKE and yake is not None:
                try:
                    kw_extractor = yake.KeywordExtractor(lan="en", n=3, dedupLim=0.7, top=10)
                    yake_kws = kw_extractor.extract_keywords(jd_clean)
                    for yk, score in yake_kws:
                        y_lower = yk.lower()
                        for tok, canonical in CANONICAL_TECH_ONTOLOGY.items():
                            if match_tech_token(tok, y_lower) and canonical not in all_jd_skills:
                                all_jd_skills.append(canonical)
                except Exception:
                    pass

            if all_jd_skills:
                req_set = set(req_skills)
                pref_set = set(pref_skills) - req_set
                total_weight = 0.0
                matched_weight = 0.0

                for skill in all_jd_skills:
                    if skill in req_set:
                        w = 2.0
                    elif skill in pref_set:
                        w = 0.5
                    else:
                        w = 1.0
                    total_weight += w
                    if skill in evidence_skills:
                        matched_keywords.append(skill)
                        matched_weight += w
                    elif skill in candidate_skills:
                        matched_keywords.append(skill)
                        unverified_matched.append(skill)
                        matched_weight += w * 0.65
                    else:
                        if skill in pref_set:
                            preferred_missing.append(skill)
                        else:
                            required_missing.append(skill)

                missing_keywords = required_missing + preferred_missing
                core_tech_score = min(100, int((matched_weight / max(0.5, total_weight)) * 100))

            # Unified sublinear-TF + domain-IDF cosine similarity (preserves C++, C#, .NET, C, R)
            raw_sim = self._compute_pure_tfidf_cosine(resume_full_text, jd_clean)
            semantic_similarity_pct = min(100, max(0, int(raw_sim * 100)))
            domain_relevance_score = min(100, max(15, int(raw_sim * 220 + 20)))

        # 6. Composite 4-Pillar Score Calculation
        if has_jd:
            # Pillar Weights: Tech (40%), Domain (30%), Impact (20%), Budget/Hygiene (10%)
            composite_score = int(
                0.40 * core_tech_score +
                0.30 * domain_relevance_score +
                0.20 * impact_score +
                0.10 * (base_hygiene_score * 0.5 + page_budget_score * 0.5)
            )
            composite_score = max(20, min(100, composite_score))
        else:
            composite_score = max(0, min(100, base_hygiene_score))

        if has_jd and matched_keywords and core_tech_score >= 80:
            strengths.append(f"High technical alignment: {len(matched_keywords)} core skills matched.")
        if missing_keywords:
            suggestions.append(f"Missing core competencies: {', '.join(missing_keywords[:4])}.")

        return {
            "score": composite_score,
            "match_rate_percent": composite_score,
            "pillars": {
                "core_tech": core_tech_score,
                "domain_relevance": domain_relevance_score,
                "impact_metrics": impact_score,
                "page_budget": page_budget_score
            },
            "page_budget_percent": page_budget_pct,
            "page_status": page_status,
            "estimated_lines": estimated_lines,
            "strengths": strengths,
            "suggestions": suggestions,
            "cliches_detected": found_cliches,
            "matched_keywords": matched_keywords[:20],
            "unverified_matched_keywords": unverified_matched[:20],
            "missing_keywords": missing_keywords[:12],
            "required_missing": required_missing[:12],
            "preferred_missing": preferred_missing[:12],
            "semantic_similarity_percent": semantic_similarity_pct,
            "jd_evaluated": has_jd
        }

    @property
    def experience_count(self) -> int:
        return len(self.data.work)
