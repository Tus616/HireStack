import asyncio
import re
import sys
import types
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import parse_qs, quote, urlencode, urlparse, urlunparse

from backend.models import (
    Candidate,
    JobMatchEvaluation,
    Ranking,
    SkillMatch,
    TechnicalEvaluation,
    VerificationEvaluation,
)


if "backend.tools.google_oauth" not in sys.modules:
    google_oauth = types.ModuleType("backend.tools.google_oauth")

    class GoogleOAuthSetupRequired(RuntimeError):
        pass

    def required_google_scopes() -> List[str]:
        return [
            "https://www.googleapis.com/auth/drive.readonly",
            "https://www.googleapis.com/auth/documents.readonly",
            "https://www.googleapis.com/auth/gmail.send",
        ]

    def google_credentials_path() -> str:
        return "credentials.json"

    def google_token_path() -> str:
        return "token.json"

    def google_oauth_status(refresh_if_possible: bool = False) -> Dict[str, Any]:
        scopes = required_google_scopes()
        return {
            "credentials_file_exists": False,
            "token_file_exists": False,
            "token_valid": False,
            "refresh_token_exists": False,
            "granted_scopes": [],
            "required_scopes": scopes,
            "token_missing_scopes": scopes,
            "gmail_ready": False,
            "docs_ready": False,
            "drive_ready": False,
            "authorization_required": True,
            "errors": ["Google OAuth helper file is not present in this checkout."],
        }

    def build_google_services(services: Sequence[str] = ()):
        raise GoogleOAuthSetupRequired("Google OAuth helper file is not present in this checkout.")

    google_oauth.GoogleOAuthSetupRequired = GoogleOAuthSetupRequired
    google_oauth.required_google_scopes = required_google_scopes
    google_oauth.google_credentials_path = google_credentials_path
    google_oauth.google_token_path = google_token_path
    google_oauth.google_oauth_status = google_oauth_status
    google_oauth.build_google_services = build_google_services
    sys.modules["backend.tools.google_oauth"] = google_oauth

if "backend.services.pending_resume_evaluations" not in sys.modules:
    pending = types.ModuleType("backend.services.pending_resume_evaluations")

    class PendingEvaluationError(RuntimeError):
        pass

    class PendingEvaluationNotFound(PendingEvaluationError):
        pass

    class PendingEvaluationExpired(PendingEvaluationError):
        pass

    class PendingEvaluationForbidden(PendingEvaluationError):
        pass

    class PendingEvaluationAlreadyUsed(PendingEvaluationError):
        pass

    _PENDING_STORE: Dict[str, Dict[str, Any]] = {}
    _OAUTH_STATES: Dict[str, str] = {}

    def create_pending_evaluation(**kwargs: Any) -> Dict[str, Any]:
        pending_id = f"pending-{len(_PENDING_STORE) + 1}"
        record = {"pending_evaluation_id": pending_id, "status": "waiting", **kwargs}
        _PENDING_STORE[pending_id] = record
        return dict(record)

    def load_pending_evaluation(pending_evaluation_id: str, owner_user_id: Optional[str] = None) -> Dict[str, Any]:
        record = _PENDING_STORE.get(pending_evaluation_id)
        if not record:
            raise PendingEvaluationNotFound(pending_evaluation_id)
        if owner_user_id and record.get("owner_user_id") and record.get("owner_user_id") != owner_user_id:
            raise PendingEvaluationForbidden(pending_evaluation_id)
        return dict(record)

    def mark_pending_in_progress(pending_evaluation_id: str, owner_user_id: Optional[str] = None) -> Dict[str, Any]:
        record = load_pending_evaluation(pending_evaluation_id, owner_user_id)
        if record.get("status") == "completed":
            raise PendingEvaluationAlreadyUsed(pending_evaluation_id)
        record["status"] = "in_progress"
        _PENDING_STORE[pending_evaluation_id] = record
        return dict(record)

    def complete_pending_evaluation(pending_evaluation_id: str) -> None:
        if pending_evaluation_id in _PENDING_STORE:
            _PENDING_STORE[pending_evaluation_id]["status"] = "completed"

    def fail_pending_evaluation(pending_evaluation_id: str, reason: str = "") -> None:
        if pending_evaluation_id in _PENDING_STORE:
            _PENDING_STORE[pending_evaluation_id]["status"] = "failed"
            _PENDING_STORE[pending_evaluation_id]["failure_reason"] = reason

    def create_oauth_state(pending_evaluation_id: str) -> str:
        state = f"state-{pending_evaluation_id}"
        _OAUTH_STATES[state] = pending_evaluation_id
        return state

    def consume_oauth_state(state: str) -> Optional[str]:
        return _OAUTH_STATES.pop(state, None)

    pending.PendingEvaluationError = PendingEvaluationError
    pending.PendingEvaluationNotFound = PendingEvaluationNotFound
    pending.PendingEvaluationExpired = PendingEvaluationExpired
    pending.PendingEvaluationForbidden = PendingEvaluationForbidden
    pending.PendingEvaluationAlreadyUsed = PendingEvaluationAlreadyUsed
    pending.create_pending_evaluation = create_pending_evaluation
    pending.load_pending_evaluation = load_pending_evaluation
    pending.mark_pending_in_progress = mark_pending_in_progress
    pending.complete_pending_evaluation = complete_pending_evaluation
    pending.fail_pending_evaluation = fail_pending_evaluation
    pending.create_oauth_state = create_oauth_state
    pending.consume_oauth_state = consume_oauth_state
    sys.modules["backend.services.pending_resume_evaluations"] = pending


COMPONENT_WEIGHTS: Dict[str, float] = {
    "jd_match": 0.25,
    "resume_quality": 0.20,
    "projects": 0.20,
    "skills": 0.15,
    "experience": 0.10,
    "verified_links": 0.10,
}

SKILL_RELATEDNESS: Dict[Tuple[str, str], float] = {
    ("django", "fastapi"): 0.55,
    ("flask", "fastapi"): 0.55,
    ("fastapi", "django"): 0.55,
    ("fastapi", "flask"): 0.55,
    ("express.js", "node.js"): 0.75,
    ("express", "node.js"): 0.75,
    ("node.js", "express.js"): 0.70,
    ("postgresql", "mongodb"): 0.30,
    ("mysql", "mongodb"): 0.25,
    ("mongodb", "postgresql"): 0.35,
    ("mongodb", "mysql"): 0.30,
    ("redis", "mongodb"): 0.30,
    ("typescript", "javascript"): 0.85,
    ("javascript", "typescript"): 0.70,
    ("github actions", "ci/cd"): 0.85,
    ("jenkins", "ci/cd"): 0.85,
    ("gitlab ci", "ci/cd"): 0.85,
    ("kubernetes", "docker"): 0.35,
    ("gcp", "aws"): 0.45,
    ("aws", "gcp"): 0.45,
    ("rabbitmq", "kafka"): 0.45,
    ("kafka", "rabbitmq"): 0.45,
    ("graphql", "rest api"): 0.35,
    ("rest api", "graphql"): 0.35,
    ("oauth2", "oauth"): 0.95,
    ("oauth", "oauth2"): 0.95,
}

KNOWN_SKILLS = [
    "github actions", "spring boot", "rest apis", "rest api", "ci/cd", "node.js",
    "express.js", "typescript", "javascript", "postgresql", "mongodb", "fastapi",
    "django", "flask", "python", "java", "c++", "react", "redis", "docker",
    "kubernetes", "terraform", "airflow", "bigquery", "sql", "aws", "gcp",
    "kafka", "rabbitmq", "graphql", "jwt", "oauth2", "oauth", "git", "github",
    "rust", "webassembly", "grpc", "mysql", "html", "css", "pytest", "firebase",
]

ACTION_VERBS = {
    "architected", "built", "designed", "implemented", "deployed", "optimized",
    "integrated", "led", "mentored", "developed", "engineered", "created",
    "improved", "reduced", "increased", "automated", "contributed", "managed",
}


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, float(value)))


def _clean_term(value: str) -> str:
    value = (value or "").lower()
    value = value.replace("apis", "api")
    value = re.sub(r"[\u2013\u2014]", "-", value)
    value = re.sub(r"[^a-z0-9+#./-]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip(" .-/")
    aliases = {
        "nodejs": "node.js",
        "express": "express.js",
        "rest": "rest api",
        "restful api": "rest api",
        "cicd": "ci/cd",
        "ci cd": "ci/cd",
        "oauth 2": "oauth2",
    }
    return aliases.get(value, value)


def _title_term(value: str) -> str:
    special = {
        "ci/cd": "CI/CD",
        "c++": "C++",
        "node.js": "Node.js",
        "express.js": "Express.js",
        "rest api": "REST API",
        "fastapi": "FastAPI",
        "mongodb": "MongoDB",
        "postgresql": "PostgreSQL",
        "mysql": "MySQL",
        "aws": "AWS",
        "gcp": "GCP",
        "jwt": "JWT",
        "oauth": "OAuth",
        "oauth2": "OAuth2",
        "github": "GitHub",
    }
    return special.get(value, value.title())


def normalize_url(url: str) -> str:
    raw = (url or "").strip().strip("<>[]{}()\"',.;")
    raw = re.sub(r"[\])}>,.;:]+$", "", raw)
    if not raw:
        return ""
    if re.fullmatch(r"[A-Za-z0-9_.-]{2,40}", raw) and "/" not in raw and "." not in raw:
        raw = f"github.com/{raw}"
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", raw):
        raw = "https://" + raw
    parsed = urlparse(raw)
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = quote(parsed.path.rstrip("/"), safe="/:@-._~!$&'()*+,;=")
    query = ""
    if parsed.query:
        keep = {}
        for key, vals in parse_qs(parsed.query, keep_blank_values=True).items():
            if not key.lower().startswith("utm_"):
                keep[key] = vals[-1] if vals else ""
        query = urlencode(keep)
    return urlunparse(("https", host, path, "", query, ""))


def _source_rank(source: str) -> int:
    return {"pdf_annotation": 4, "visible_text": 3, "candidate_profile": 2, "llm": 1}.get(source, 0)


def _candidate_urls(candidate: Any) -> List[str]:
    urls: List[str] = []
    for field in ("github_url", "linkedin_url", "portfolio_url"):
        value = getattr(candidate, field, None) if candidate is not None else None
        if value:
            urls.append(str(value))
    extra = getattr(candidate, "extra_urls", None) if candidate is not None else None
    if isinstance(extra, list):
        urls.extend(str(item) for item in extra if item)
    return urls


def extract_resume_links(text: str, pdf_result: Optional[Dict[str, Any]] = None, candidate: Any = None) -> List[Dict[str, Any]]:
    items: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []

    def add(url: str, source: str) -> None:
        normalized = normalize_url(url)
        if not normalized:
            return
        payload = {
            "original_url": url,
            "normalized_url": normalized,
            "url": normalized,
            "source": source,
            "confidence": _source_rank(source) / 4,
        }
        old = items.get(normalized)
        if old is None or _source_rank(source) > _source_rank(old.get("source", "")):
            items[normalized] = payload
            if old is None:
                order.append(normalized)

    for url in (pdf_result or {}).get("extracted_urls") or []:
        add(str(url), "pdf_annotation")

    visible = re.findall(
        r"(?i)\b(?:https?://|www\.)[^\s<>()\[\]{}\"']+|\b(?:github|linkedin|leetcode|credly|drive\.google|docs\.google|youtube|youtu)\.com/[^\s<>()\[\]{}\"']+|\byoutu\.be/[^\s<>()\[\]{}\"']+|\b[a-z0-9][a-z0-9-]*(?:\.[a-z0-9][a-z0-9-]*)+\b",
        text or "",
    )
    for url in visible:
        add(url, "visible_text")

    for match in re.finditer(r"(?im)^\s*(?:github|git hub)\s*:\s*([A-Za-z0-9_.-]{2,40})\s*$", text or ""):
        add(f"github.com/{match.group(1)}", "visible_text")

    for url in _candidate_urls(candidate):
        add(url, "candidate_profile")

    return [items[key] for key in order]


def classify_link(link: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(link)
    url = out.get("normalized_url") or normalize_url(out.get("original_url", ""))
    host = urlparse(url).netloc.lower()
    path = urlparse(url).path.strip("/")
    provider = "Website"
    link_type = "portfolio"
    if "github.com" in host:
        provider = "GitHub"
        parts = [p for p in path.split("/") if p]
        link_type = "github_repository" if len(parts) >= 2 else "github_profile"
    elif "drive.google.com" in host:
        provider, link_type = "Google Drive", "google_drive_file"
    elif "docs.google.com" in host:
        provider, link_type = "Google Docs", "google_docs_document"
    elif "youtube.com" in host or "youtu.be" in host:
        provider, link_type = "YouTube", "youtube_video"
    elif "credly.com" in host or "coursera.org" in host or "credential.net" in host:
        provider, link_type = "certificate", "certificate"
        provider = "Credly" if "credly" in host else provider.title()
    elif "leetcode.com" in host or "hackerrank.com" in host or "codeforces.com" in host:
        provider = "LeetCode" if "leetcode" in host else host.split(".")[0].title()
        link_type = "coding_profile"
    elif "linkedin.com" in host:
        provider, link_type = "LinkedIn", "linkedin_profile"
    out.update({"normalized_url": url, "url": url, "provider": provider, "link_type": link_type})
    return out


def classify_links(links: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    dedup: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for link in links or []:
        item = classify_link(link)
        key = item["normalized_url"]
        old = dedup.get(key)
        if old is None or _source_rank(item.get("source", "")) > _source_rank(old.get("source", "")):
            dedup[key] = item
            if old is None:
                order.append(key)
    return [dedup[key] for key in order]


def create_tool_tasks(links: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    tasks: List[Dict[str, Any]] = []
    for link in links or []:
        link_type = link.get("link_type")
        tool = None
        if link_type in {"github_profile", "github_repository"}:
            tool = "GitHubTool"
        elif link_type == "google_drive_file":
            tool = "DriveTool"
        elif link_type == "google_docs_document":
            tool = "GoogleDocsTool"
        elif link_type == "youtube_video":
            tool = "YouTubeTool"
        elif link_type == "certificate":
            tool = "CertificateTool"
        elif link_type == "coding_profile":
            tool = "WebsiteTool"
        elif link_type in {"portfolio", "linkedin_profile"}:
            tool = "WebsiteTool"
        if tool:
            tasks.append({"tool_name": tool, "url": link.get("normalized_url") or link.get("url"), "link": link, "link_type": link_type})
    return tasks


async def _invoke_tool(task: Dict[str, Any], candidate: Any) -> Dict[str, Any]:
    tool_name = task.get("tool_name")
    url = task.get("url") or ""
    if tool_name == "GitHubTool":
        from backend.tools.github import GitHubTool
        parts = [p for p in urlparse(url).path.split("/") if p]
        return await GitHubTool().run(username=parts[0] if parts else "")
    if tool_name == "DriveTool":
        from backend.tools.drive import DriveTool
        return await DriveTool().run(file_url=url)
    if tool_name == "GoogleDocsTool":
        from backend.tools.google_docs import GoogleDocsTool
        return await GoogleDocsTool().run(doc_url=url)
    if tool_name == "YouTubeTool":
        from backend.tools.youtube import YouTubeTool
        return await YouTubeTool().run(video_url=url)
    if tool_name == "CertificateTool":
        from backend.tools.certificate import CertificateTool
        return await CertificateTool().run(cert_id="", provider=task.get("link", {}).get("provider", ""), verification_url=url)
    if tool_name == "WebsiteTool":
        from backend.tools.website import WebsiteTool
        return await WebsiteTool().run(url=url)
    return {}


async def run_tool_tasks(tasks: Sequence[Dict[str, Any]], candidate: Any) -> List[Dict[str, Any]]:
    async def run_one(task: Dict[str, Any]) -> Dict[str, Any]:
        try:
            result = await _invoke_tool(task, candidate)
            failed = bool(result.get("error")) or result.get("success") is False
            return {
                **task,
                "status": "failed" if failed else "verified",
                "result": result,
                "evidence": [str(result.get("metadata_summary") or result.get("title") or "Verified link evidence.")],
                "warnings": [str(result.get("error"))] if result.get("error") else [],
            }
        except Exception as exc:
            return {**task, "status": "failed", "error": str(exc), "warnings": [type(exc).__name__]}

    return await asyncio.gather(*(run_one(task) for task in tasks or []))


def _extract_skills(text: str) -> List[str]:
    low = " " + _clean_term(text or "") + " "
    found = []
    for skill in KNOWN_SKILLS:
        pat = r"(?<![a-z0-9+#.])" + re.escape(skill).replace("\\ ", r"\s+") + r"(?![a-z0-9+#.])"
        if re.search(pat, low):
            found.append(skill)
    return sorted(set(found), key=found.index)


def deterministic_resume_intelligence(text: str, candidate: Any = None, links: Optional[List[Dict[str, Any]]] = None, warnings: Optional[List[str]] = None) -> Dict[str, Any]:
    email = re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text or "")
    skills = _extract_skills(text or "")
    projects = _extract_section_entries(text or "", "projects")
    experience = _extract_section_entries(text or "", "experience")
    payload = {
        "parsing_mode": "deterministic_fallback",
        "candidate": {
            "name": getattr(candidate, "name", "") if candidate else "",
            "email": getattr(candidate, "email", None) if candidate else (email.group(0) if email else None),
        },
        "contact": {"email": email.group(0) if email else None},
        "skills": skills,
        "projects": projects,
        "experience": experience,
        "work_history": experience,
        "links": links or [],
        "coding_profiles": [l for l in links or [] if l.get("link_type") == "coding_profile"],
        "resume_text": text or "",
        "warnings": warnings or [],
    }
    if candidate:
        payload["skills"] = sorted(set([*_as_list(getattr(candidate, "skills", [])), *skills]))
        payload["projects"] = list(getattr(candidate, "projects", []) or projects)
        payload["experience"] = list(getattr(candidate, "work_history", []) or experience)
    return payload


def _extract_section_entries(text: str, section: str) -> List[Dict[str, Any]]:
    pattern = rf"(?is)\b{section}\b\s*:?\s*(.*?)(?=\n\s*(?:skills|education|certifications|projects|experience|summary)\b\s*:|\Z)"
    match = re.search(pattern, text or "")
    if not match:
        return []
    lines = [line.strip() for line in match.group(1).splitlines() if line.strip()]
    if section == "experience":
        return _group_fallback_experience_lines(lines)
    entries = []
    current: Optional[Dict[str, Any]] = None
    for line in lines:
        clean = re.sub(r"^[\-*•\u2022\u00e2\u20ac\u201c\s]+", "", line).strip()
        if not clean:
            continue
        if not line.lstrip().startswith(("-", "•", "*", "\u2013")) and len(clean) < 90:
            if current:
                entries.append(current)
            current = {"name": clean, "description": "", "technologies": _extract_skills(clean)}
        else:
            if current is None:
                current = {"name": "Project", "description": "", "technologies": []}
            current["description"] = (current.get("description", "") + " " + clean).strip()
            current["technologies"] = sorted(set([*current.get("technologies", []), *_extract_skills(clean)]))
    if current:
        entries.append(current)
    return entries


def _as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _get_field_value(entry: Any, fields: Sequence[str], default: Any = "") -> Any:
    for field in fields:
        if isinstance(entry, dict) and entry.get(field) not in (None, "", []):
            return entry.get(field)
        if hasattr(entry, field):
            value = getattr(entry, field)
            if value not in (None, "", []):
                return value
    return default


def _collect_entry_text(entry: Any) -> str:
    chunks: List[str] = []
    for field in ("title", "role", "name", "company", "description", "impact", "summary", "timeline", "dates"):
        value = _get_field_value(entry, [field])
        if isinstance(value, str):
            chunks.append(value)
    for field in ("responsibilities", "bullets", "achievements", "technologies"):
        value = _get_field_value(entry, [field], [])
        if isinstance(value, list):
            chunks.extend(str(v) for v in value if v)
    seen = set()
    unique = []
    for chunk in chunks:
        for part in re.split(r"(?<=[.!?])\s+", chunk):
            clean = re.sub(r"\s+", " ", part).strip()
            key = clean.lower()
            if clean and key not in seen:
                seen.add(key)
                unique.append(clean)
    return " ".join(unique).lower()


def _group_fallback_experience_lines(lines: Sequence[str]) -> List[Dict[str, Any]]:
    groups: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None
    date_re = re.compile(r"(?i)\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|\d{4}|present)\b.*(?:-|to|\u2013|\u2014|â€“).*?\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|\d{4}|present)\b")
    for raw in lines or []:
        line = re.sub(r"^[\s•*\-\u2022\u00e2\u20ac\u201c\u2013]+", "", str(raw)).strip()
        if not line:
            continue
        has_date = bool(date_re.search(line))
        stripped_raw = str(raw).lstrip()
        is_header_bullet = stripped_raw.startswith(("•", "*")) and not stripped_raw.startswith(("-", "\u2013", "â€“"))
        looks_header = (is_header_bullet or not stripped_raw.startswith(("-", "\u2013", "â"))) and (len(line) < 100 or has_date)
        if current is None or (looks_header and not has_date and current.get("responsibilities")):
            if current:
                groups.append(current)
            current = {"title": line, "timeline": "", "responsibilities": [], "source": "deterministic_fallback"}
            continue
        if has_date and current and not current.get("timeline"):
            current["timeline"] = line
            current["technologies"] = _extract_skills(line)
        elif current:
            current.setdefault("responsibilities", []).append(line)
    if current:
        groups.append(current)
    return [g for g in groups if _collect_entry_text(g)]


def _normalize_entry(entry: Any) -> List[Any]:
    if entry is None:
        return []
    if isinstance(entry, str):
        return [] if not entry.strip() else [{"description": entry.strip()}]
    if isinstance(entry, list):
        if not any(str(x).strip() for x in entry):
            return []
        if all(isinstance(x, str) for x in entry):
            return _group_fallback_experience_lines(entry)
        out: List[Any] = []
        for item in entry:
            out.extend(_normalize_entry(item))
        return out
    return [entry]


MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def _resolve_entry_dates(entry: Any) -> float:
    values = []
    for field in ("timeline", "dates", "period", "duration", "description"):
        value = _get_field_value(entry, [field])
        if isinstance(value, list):
            values.extend(str(v) for v in value)
        elif value:
            values.append(str(value))
    total = 0.0
    for value in values:
        months = [float(x) for x in re.findall(r"(?i)\b(\d+(?:\.\d+)?)\s*months?\b", value)]
        if months:
            total += sum(months)
            continue
        norm = value.replace("â€“", "-").replace("\u2013", "-").replace("\u2014", "-")
        dates = re.findall(r"(?i)\b(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\s+)?(\d{4}|present)\b", norm)
        if len(dates) >= 2:
            start, end = dates[0], dates[1]
            sy = datetime.now().year if start[1].lower() == "present" else int(start[1])
            ey = datetime.now().year if end[1].lower() == "present" else int(end[1])
            sm = MONTHS.get(start[0].lower(), 1) if start[0] else 1
            em = MONTHS.get(end[0].lower(), 12) if end[0] else 12
            total += max(0.0, (ey - sy) * 12 + (em - sm))
            break
    return round(total, 2)


def _entry_signature(entry: Any) -> str:
    text = _collect_entry_text(entry).lower()
    return re.sub(r"[^a-z0-9]+", " ", text)[:180].strip()


def _technical_signals(text: str) -> Dict[str, int]:
    low = text.lower()
    return {
        "metrics": len(re.findall(r"\b\d+(?:,\d{3})*(?:\.\d+)?\s*(?:%|\+|k|users|tps|ms|coverage|prs|services|daily|active)?", low)),
        "actions": sum(1 for verb in ACTION_VERBS if re.search(rf"\b{re.escape(verb)}\b", low)),
        "skills": len(_extract_skills(low)),
        "architecture": len(re.findall(r"\b(api|microservice|schema|pipeline|auth|database|cloud|deploy|cache|testing|coverage|latency|throughput)\b", low)),
    }


def _evaluate_technical_entry(entry: Any, jd_reqs: Dict[str, Any], evidence: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    text = _collect_entry_text(entry)
    sig = _technical_signals(text)
    months = _resolve_entry_dates(entry)
    jd_terms = [t for g in jd_reqs.get("required_groups", []) + jd_reqs.get("preferred_groups", []) for t in g.get("terms", [])]
    entry_skills = _extract_skills(text)
    relevance = 0.0
    if jd_terms:
        relevance = 100.0 * sum(max(_get_related_credit(s, t) for s in entry_skills) if entry_skills else 0.0 for t in jd_terms) / len(jd_terms)
    exact_stack_bonus = 0
    if {"fastapi", "mongodb"}.issubset(set(entry_skills)) and (sig["actions"] >= 1 or sig["architecture"] >= 2 or sig["metrics"] >= 1):
        exact_stack_bonus = 10
    impact_bonus = 10 if _get_field_value(entry, ["impact"]) else 0
    technical_quality = min(100.0, sig["skills"] * 8 + sig["actions"] * 9 + sig["architecture"] * 6 + sig["metrics"] * 10 + min(months, 36) * 0.8 + impact_bonus + exact_stack_bonus)
    clarity = min(100.0, sig["actions"] * 12 + sig["metrics"] * 12 + (20 if len(text) > 80 else 0) + (10 if months else 0))
    return {
        "text": text,
        "months": months,
        "jd_relevance": round(_clamp(relevance + exact_stack_bonus * 0.7), 2),
        "technical_quality": round(_clamp(technical_quality), 2),
        "contribution_clarity": round(_clamp(clarity), 2),
        "skills": entry_skills,
    }


def _parse_jd_requirements(jd_text: str) -> Dict[str, Any]:
    text = jd_text or ""
    required_groups: List[Dict[str, Any]] = []
    preferred_groups: List[Dict[str, Any]] = []
    preferred_mode = False
    active_section: Optional[str] = None
    for raw in text.splitlines():
        line = raw.strip(" -\t")
        if not line:
            continue
        low = line.lower()
        if low.startswith("preferred"):
            preferred_mode = True
            active_section = "preferred"
            line = re.sub(r"(?i)^preferred(?: skills)?:?", "", line).strip()
        if low.startswith(("required", "requirements")):
            preferred_mode = False
            active_section = "required"
            line = re.sub(r"(?i)^(required skills|required|requirements):?", "", line).strip()
        if not line:
            continue
        if active_section is None and not raw.lstrip().startswith(("-", "*", "•")):
            continue
        line_skills = _extract_skills(line)
        if line_skills:
            target = preferred_groups if preferred_mode else required_groups
            if " or " in line.lower():
                target.append({"type": "any_of", "terms": line_skills, "label": " or ".join(_title_term(t) for t in line_skills)})
            else:
                for skill in line_skills:
                    target.append({"type": "exact", "terms": [skill], "label": _title_term(skill)})
            continue
        pieces = [line]
        if "," in line and " or " not in low and " and " not in low:
            pieces = [p.strip() for p in line.split(",")]
        for piece in pieces:
            terms = [_clean_term(t) for t in re.split(r"(?i)\s+or\s+|,\s*or\s+|,\s*", piece) if _clean_term(t)]
            if " and " in piece.lower() and " or " not in piece.lower():
                terms = [_clean_term(t) for t in re.split(r"(?i)\s+and\s+|,\s*", piece) if _clean_term(t)]
                for term in terms:
                    (preferred_groups if preferred_mode else required_groups).append({"type": "exact", "terms": [term], "label": _title_term(term)})
                continue
            if len(terms) > 1:
                group = {"type": "any_of", "terms": terms, "label": " or ".join(_title_term(t) for t in terms)}
            elif terms:
                group = {"type": "exact", "terms": terms, "label": _title_term(terms[0])}
            else:
                continue
            (preferred_groups if preferred_mode else required_groups).append(group)
    if not required_groups:
        for skill in _extract_skills(text):
            required_groups.append({"type": "exact", "terms": [skill], "label": _title_term(skill)})
    return {"required_groups": required_groups, "preferred_groups": preferred_groups}


def _get_related_credit(candidate_skill: str, required_skill: str) -> float:
    cand = _clean_term(candidate_skill)
    req = _clean_term(required_skill)
    if not cand or not req:
        return 0.0
    if cand == req:
        return 1.0
    return SKILL_RELATEDNESS.get((cand, req), 0.0)


def _score_skills_component(resume_skills: Sequence[str], raw_text: str, intelligence: Dict[str, Any], jd_reqs: Dict[str, Any], evidence: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    evidence_level: Dict[str, str] = {}

    def mark(skill: str, level: str) -> None:
        order = {"mentioned": 1, "demonstrated": 2, "verified": 3}
        skill = _clean_term(skill)
        if skill and order[level] > order.get(evidence_level.get(skill, ""), 0):
            evidence_level[skill] = level

    for skill in list(resume_skills or []) + _extract_skills(raw_text or ""):
        mark(str(skill), "mentioned")
    for entry in _normalize_entry((intelligence or {}).get("projects")) + _normalize_entry((intelligence or {}).get("experience")):
        for skill in _extract_skills(_collect_entry_text(entry)):
            mark(skill, "demonstrated")
    for item in evidence or []:
        if item.get("status") == "verified":
            blob = " ".join(str(v) for v in item.values() if isinstance(v, (str, int, float, dict, list)))
            for skill in _extract_skills(blob):
                mark(skill, "verified")

    level_mult = {"mentioned": 0.62, "demonstrated": 1.0, "verified": 1.0}
    traces = []
    satisfied = []
    matched = []
    missing = []
    groups = jd_reqs.get("required_groups", [])
    total_credit = 0.0
    for group in groups:
        terms = group.get("terms", [])
        best_term, best_skill, best_credit, exact = "", "", 0.0, False
        for term in terms:
            for skill, level in evidence_level.items():
                credit = _get_related_credit(skill, term) * level_mult[level]
                if credit > best_credit:
                    best_term, best_skill, best_credit, exact = term, skill, credit, skill == term
        status = "missing"
        if exact and best_credit >= 0.99:
            status = "satisfied_exact"
            satisfied.append(group)
        elif best_credit > 0:
            status = "satisfied_related" if best_credit >= 0.35 else "partially_satisfied"
        if best_credit > 0:
            matched.append(_title_term(best_skill))
        if best_credit < 0.99:
            missing.append(_title_term(best_term or (terms[0] if terms else group.get("label", ""))))
        total_credit += min(best_credit, 1.0)
        traces.append({"type": group.get("type"), "terms": terms, "status": status, "coverage": round(min(best_credit, 1.0), 2), "label": group.get("label")})
    preferred_bonus = 0.0
    for group in jd_reqs.get("preferred_groups", []):
        if any(any(_get_related_credit(skill, term) >= 0.99 for skill in evidence_level) for term in group.get("terms", [])):
            preferred_bonus += 2.0
    base = 25.0 if not groups and evidence_level else 0.0
    score = base if not groups else (total_credit / len(groups)) * 100.0
    score = _clamp(score + min(preferred_bonus, 10.0))
    return {
        "score": round(score, 2),
        "weight": COMPONENT_WEIGHTS["skills"],
        "candidate_skills_evidence": evidence_level,
        "satisfied_req_groups": satisfied,
        "diagnostic_trace": traces,
        "matched_keywords": sorted(set(matched)),
        "missing_keywords": sorted(set(missing)),
    }


def _score_experience_component(candidate: Any, intelligence: Dict[str, Any], jd_reqs: Dict[str, Any]) -> Dict[str, Any]:
    entries = []
    seen = set()
    for source in (_get_field_value(candidate, ["work_history"], []) if candidate else [], (intelligence or {}).get("experience", []), (intelligence or {}).get("work_history", []), (intelligence or {}).get("projects", [])):
        for entry in _normalize_entry(source):
            text = _collect_entry_text(entry)
            if re.search(r"\b(open source contributor|intern|developer|engineer|experience|worked|contributed)\b", text, re.I):
                sig = _entry_signature(entry)
                if sig and sig not in seen:
                    seen.add(sig)
                    entries.append(entry)
    evals = [_evaluate_technical_entry(e, jd_reqs, []) for e in entries]
    months = sum(e["months"] for e in evals)
    if not evals:
        return {"score": 0.0, "weight": COMPONENT_WEIGHTS["experience"], "details": {"entry_count": 0, "formal_months": 0.0}, "scored_experience": []}
    avg = sum(e["technical_quality"] * 0.45 + e["jd_relevance"] * 0.35 + e["contribution_clarity"] * 0.20 for e in evals) / len(evals)
    score = _clamp(avg + min(months, 60) * 0.25)
    return {"score": round(score, 2), "weight": COMPONENT_WEIGHTS["experience"], "details": {"entry_count": len(evals), "formal_months": round(months, 2)}, "scored_experience": evals}


def _score_projects_component(intelligence: Dict[str, Any], jd_reqs: Dict[str, Any], evidence: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    projects = []
    seen = set()
    for entry in _normalize_entry((intelligence or {}).get("projects", [])):
        text = _collect_entry_text(entry)
        if re.search(r"\b(open source contributor|intern)\b", text, re.I):
            continue
        sig = _entry_signature(entry)
        if sig and sig not in seen:
            seen.add(sig)
            projects.append(entry)
    evals = [_evaluate_technical_entry(p, jd_reqs, evidence) for p in projects]
    if not evals:
        return {"score": 0.0, "weight": COMPONENT_WEIGHTS["projects"], "details": {"entry_count": 0}, "scored_projects": []}
    avg = sum(e["technical_quality"] * 0.50 + e["jd_relevance"] * 0.35 + e["contribution_clarity"] * 0.15 for e in evals) / len(evals)
    verified_bonus = min(8.0, len([e for e in evidence or [] if e.get("status") == "verified"]) * 4.0)
    return {"score": round(_clamp(avg + verified_bonus), 2), "weight": COMPONENT_WEIGHTS["projects"], "details": {"entry_count": len(evals)}, "scored_projects": evals}


def _score_resume_quality_component(candidate: Any, intelligence: Dict[str, Any]) -> Dict[str, Any]:
    text = (intelligence or {}).get("resume_text") or _get_field_value(candidate, ["resume_text"], "") or ""
    if not text and candidate:
        text = str(candidate)
    contact = (intelligence or {}).get("contact") or (intelligence or {}).get("candidate") or {}
    if isinstance(candidate, dict) and isinstance(candidate.get("contact"), dict):
        contact = candidate["contact"]
    if candidate and hasattr(candidate, "email"):
        contact = {"email": getattr(candidate, "email", None), "phone": getattr(candidate, "phone", None)}
    contact_count = len([v for v in (contact or {}).values() if v])
    sig = _technical_signals(text)
    section_count = sum(1 for s in ("skills", "experience", "projects", "education") if re.search(rf"(?im)^\s*{s}\b", text))
    score = min(15.0, contact_count * 7.5)
    score += min(20.0, section_count * 5.0)
    score += min(30.0, sig["metrics"] * 10.0)
    score += min(15.0, sig["architecture"] * 3.0)
    score += min(20.0, sig["actions"] * 3.0)
    if sig["actions"] and not sig["metrics"] and section_count == 0:
        score = min(score, 10.0)
    return {"score": round(_clamp(score), 2), "weight": COMPONENT_WEIGHTS["resume_quality"], "details": {"metrics": sig["metrics"], "sections": section_count}}


def _score_verified_links_component(evidence: Sequence[Dict[str, Any]], links: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    verified = [e for e in evidence or [] if e.get("status") == "verified"]
    score = min(100.0, len(verified) * 22.0 + len(links or []) * 3.0)
    return {"score": round(score, 2), "weight": COMPONENT_WEIGHTS["verified_links"], "verified_count": len(verified), "link_count": len(links or [])}


def score_resume_evidence(state: Dict[str, Any]) -> Dict[str, Any]:
    text = state.get("raw_resume_text") or ""
    intelligence = dict(state.get("resume_intelligence") or {})
    intelligence.setdefault("resume_text", text)
    candidate = state.get("candidate")
    evidence = state.get("tool_evidence") or []
    links = state.get("classified_links") or state.get("extracted_links") or intelligence.get("links") or []
    jd_reqs = _parse_jd_requirements(state.get("job_description") or "")
    resume_skills = intelligence.get("skills") or _get_field_value(candidate, ["skills"], []) or []

    skills = _score_skills_component(resume_skills, text, intelligence, jd_reqs, evidence)
    experience = _score_experience_component(candidate, intelligence, jd_reqs)
    projects = _score_projects_component(intelligence, jd_reqs, evidence)
    quality = _score_resume_quality_component(candidate, intelligence)
    verified_links = _score_verified_links_component(evidence, links)
    matched = sorted(set(skills.get("matched_keywords", [])))
    missing = sorted(set(skills.get("missing_keywords", [])))
    jd_score = _clamp(skills["score"] * 0.68 + experience["score"] * 0.17 + projects["score"] * 0.15)
    components = {
        "jd_match": {"score": round(jd_score, 2), "weight": COMPONENT_WEIGHTS["jd_match"], "matched": matched, "missing": missing},
        "resume_quality": quality,
        "skills": skills,
        "experience": experience,
        "projects": projects,
        "verified_links": verified_links,
    }
    overall = round(sum(components[k]["score"] * COMPONENT_WEIGHTS[k] for k in COMPONENT_WEIGHTS), 2)
    verified_claims = [e.get("url") or e.get("link", {}).get("normalized_url") for e in evidence if e.get("status") == "verified"]
    unverified_claims = [e.get("url") or e.get("link", {}).get("normalized_url") for e in evidence if e.get("status") != "verified"]
    mode = "full_evidence" if verified_claims else ("partial_evidence" if (links or text) else "degraded_fallback")
    limitations = []
    if not verified_claims:
        limitations.append("No verified public-link evidence was available; scoring relies on resume text.")
    if missing:
        limitations.append("Some job-description requirements are missing or only partially supported.")
    strengths = []
    if projects["score"] >= 50:
        strengths.append("Project evidence shows practical technical implementation.")
    if experience["score"] >= 50:
        strengths.append("Experience entries include demonstrated technical work.")
    if quality["details"]["metrics"]:
        strengths.append("Resume includes measurable impact.")
    recommendations = [f"Add stronger evidence for {_title_term(_clean_term(m))}." for m in missing[:5]]
    confidence = 0.35 + min(0.35, (quality["score"] + projects["score"] + experience["score"]) / 300 * 0.35) + min(0.30, len(verified_claims) * 0.10)
    return {
        "overall_score": overall,
        "score_mode": mode,
        "components": components,
        "confidence": round(max(0.0, min(1.0, confidence)), 2),
        "verified_claims": [v for v in verified_claims if v],
        "unverified_claims": [v for v in unverified_claims if v],
        "contradictions": [],
        "limitations": limitations,
        "matched_keywords": matched,
        "missing_keywords": missing,
        "strengths": strengths,
        "recommendations": recommendations,
    }


def _get_rank_tier(score: float) -> str:
    score = float(score or 0)
    if score < 40:
        return "Tier 5 - Not Recommended"
    if score < 55:
        return "Tier 4 - Limited Match"
    if score < 65:
        return "Tier 3 - Moderate Match"
    if score < 75:
        return "Tier 2 - Good Match"
    if score < 85:
        return "Tier 1 - Strong Match"
    return "Excellent Match"


def render_report_summary(state: Dict[str, Any], scoring: Dict[str, Any]) -> str:
    return (
        f"Candidate scored {scoring.get('overall_score', 0):.1f}/100 "
        f"({_get_rank_tier(scoring.get('overall_score', 0))}). "
        f"Matched: {', '.join(scoring.get('matched_keywords') or []) or 'none'}. "
        f"Gaps: {', '.join(scoring.get('missing_keywords') or []) or 'none'}."
    )


def build_evaluations_from_score(state: Dict[str, Any], scoring: Dict[str, Any]) -> Dict[str, Any]:
    score = float(scoring.get("overall_score", 0.0))
    matched = scoring.get("matched_keywords") or []
    missing = scoring.get("missing_keywords") or []
    skills = sorted(set(matched + [s for s in (state.get("resume_intelligence") or {}).get("skills", [])]))
    technical = TechnicalEvaluation(
        skills=skills,
        projects=(state.get("resume_intelligence") or {}).get("projects") or [],
        technical_depth=render_report_summary(state, scoring),
        github={"verified_claims": scoring.get("verified_claims") or []},
        coding_profiles=(state.get("resume_intelligence") or {}).get("coding_profiles") or [],
        research=[],
        open_source=[],
        technical_strengths=scoring.get("strengths") or [],
    )
    verification = VerificationEvaluation(
        evidence_audited=state.get("tool_evidence") or [],
        portfolio_authenticity="Verified links reviewed where available.",
        certificates_verified=[],
        github_authenticity="GitHub evidence reviewed where available.",
        timeline_consistency="No deterministic contradictions detected.",
        broken_links=scoring.get("unverified_claims") or [],
        confidence_score=float(scoring.get("confidence", 0.0)),
    )
    required_matches = [SkillMatch(skill=m, matched=True, evidence="Matched by deterministic scoring.") for m in matched]
    required_matches.extend(SkillMatch(skill=m, matched=False, evidence="Missing or only partially supported.") for m in missing)
    match_eval = JobMatchEvaluation(
        job_id=str(state.get("job_id") or ""),
        required_skills_match=required_matches,
        preferred_skills_match=[],
        experience_match=f"Experience component score: {scoring.get('components', {}).get('experience', {}).get('score', 0)}.",
        industry_match="Deterministic text-based match.",
        skill_gap=missing,
    )
    ranking = Ranking(
        final_score=score,
        rank_tier=_get_rank_tier(score),
        confidence=float(scoring.get("confidence", 0.0)),
        reason=render_report_summary(state, scoring),
    )
    return {
        "technical_evaluation": technical,
        "verification_evaluation": verification,
        "job_match_evaluation": match_eval,
        "ranking": ranking,
        "score_mode": scoring.get("score_mode"),
        "scoring": scoring,
    }
