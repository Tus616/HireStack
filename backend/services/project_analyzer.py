import hashlib
import asyncio
import json
import logging
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from backend.config import settings
from backend.models import (
    ArchitectureComponent,
    CandidateProject,
    CandidateProjectAnalysis,
    DetectedApiEndpoint,
    DetectedEntryPoint,
    DetectedTechnology,
    ProjectAnalysisNarrative,
    ProjectFeatureFlow,
    ProjectFileNode,
)
from backend.services.llm import LLMService

logger = logging.getLogger(__name__)

ANALYSIS_VERSION = "project-analysis-v1"

IGNORED_DIRS = {
    ".git", ".github", "node_modules", "dist", "build", "target", ".next", ".nuxt",
    "coverage", ".coverage", "__pycache__", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", ".venv", "venv", "env", "vendor", ".idea", ".vscode", "bin",
    "obj", ".gradle", ".terraform", "Pods", "DerivedData",
}
SYSTEM_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}
TEXT_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".c", ".cpp", ".cc",
    ".cxx", ".h", ".hpp", ".cs", ".go", ".rs", ".php", ".rb", ".html", ".css",
    ".scss", ".sql", ".graphql", ".gql", ".json", ".yaml", ".yml", ".toml",
    ".xml", ".md", ".sh", ".bash", ".ps1", ".dockerfile", ".gradle",
}
TEXT_FILENAMES = {"Dockerfile", "Makefile", "package.json", "requirements.txt", "pom.xml", "build.gradle", "vite.config.js", "vite.config.ts"}
LANGUAGE_BY_EXTENSION = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".java": "Java", ".kt": "Kotlin", ".go": "Go",
    ".rs": "Rust", ".cs": "C#", ".cpp": "C++", ".cc": "C++", ".cxx": "C++",
    ".c": "C", ".php": "PHP", ".rb": "Ruby", ".html": "HTML", ".css": "CSS",
    ".scss": "SCSS", ".sql": "SQL",
}


class ProjectAnalysisError(Exception):
    pass


class ProjectAnalyzer:
    def __init__(
        self,
        max_files: Optional[int] = None,
        max_file_bytes: Optional[int] = None,
        max_total_text_bytes: Optional[int] = None,
        max_tree_nodes: Optional[int] = None,
        max_llm_chars: Optional[int] = None,
    ):
        self.max_files = max_files or settings.PROJECT_ANALYSIS_MAX_FILES
        self.max_file_bytes = max_file_bytes or settings.PROJECT_ANALYSIS_MAX_FILE_BYTES
        self.max_total_text_bytes = max_total_text_bytes or settings.PROJECT_ANALYSIS_MAX_TOTAL_TEXT_BYTES
        self.max_tree_nodes = max_tree_nodes or settings.PROJECT_ANALYSIS_MAX_TREE_NODES
        self.max_llm_chars = max_llm_chars or settings.PROJECT_ANALYSIS_MAX_LLM_CHARS

    async def analyze(self, project: CandidateProject, project_root: Path, use_ai: bool = True) -> CandidateProjectAnalysis:
        root = project_root.resolve()
        if not root.exists() or not root.is_dir():
            raise ProjectAnalysisError("Project source is unavailable.")

        warnings: List[str] = []
        files = self._collect_files(root, warnings)
        texts, text_bytes = self._read_safe_texts(root, files, warnings)
        fingerprint = self.source_fingerprint(root, files, texts)
        languages = self._detect_languages(files)
        primary_language = self._primary_language(languages) or project.primary_language
        technologies = self._detect_technologies(texts)
        entry_points = self._detect_entry_points(texts)
        api_endpoints = self._detect_api_endpoints(texts)
        important_files = self._detect_important_files(texts)
        database_technologies = sorted({t.name for t in technologies if t.category == "Database"})
        external_services = sorted({t.name for t in technologies if t.category in {"External Services", "AI/ML"}})
        project_type, project_type_confidence = self._detect_project_type(technologies, files)
        architecture_components = self._build_architecture(technologies, important_files)
        feature_flows = self._build_feature_flows(api_endpoints, technologies, entry_points)
        file_tree = self._build_tree(root, files, important_files, warnings)
        statistics = {
            "analysed_files": len(files),
            "read_text_files": len(texts),
            "total_text_bytes": text_bytes,
            "api_endpoint_count": len(api_endpoints),
            "technology_count": len(technologies),
        }
        project_summary = self._deterministic_summary(
            project.name,
            project_type,
            primary_language,
            languages,
            technologies,
            entry_points,
            api_endpoints,
            database_technologies,
            external_services,
            warnings,
        )

        analysis = CandidateProjectAnalysis(
            project_id=project.id or "",
            owner_session_id=project.owner_session_id,
            status="COMPLETED_WITHOUT_AI",
            analysis_version=ANALYSIS_VERSION,
            source_fingerprint=fingerprint,
            project_name=project.name,
            project_type=project_type,
            project_type_confidence=project_type_confidence,
            project_summary=project_summary,
            primary_language=primary_language,
            languages=languages,
            technologies=technologies,
            important_files=important_files,
            entry_points=entry_points,
            api_endpoints=api_endpoints,
            database_technologies=database_technologies,
            external_services=external_services,
            architecture_components=architecture_components,
            feature_flows=feature_flows,
            file_tree=file_tree,
            statistics=statistics,
            warnings=warnings,
            completed_at=datetime.now(timezone.utc),
        )

        if use_ai:
            narrative = await self._try_ai_narrative(analysis)
            if narrative:
                analysis.ai_narrative = narrative
                analysis.status = "COMPLETED"
            else:
                analysis.warnings.append(
                    "Codebase analysis completed. AI-generated explanations are unavailable, but the detected structure and technology analysis are ready."
                )
        return analysis

    def compute_current_fingerprint(self, project_root: Path) -> str:
        warnings: List[str] = []
        root = project_root.resolve()
        files = self._collect_files(root, warnings)
        texts, _ = self._read_safe_texts(root, files, warnings)
        return self.source_fingerprint(root, files, texts)

    def source_fingerprint(self, root: Path, files: List[Path], texts: Optional[Dict[str, str]] = None) -> str:
        hasher = hashlib.sha256()
        for file_path in sorted(files, key=lambda item: self._relative(root, item)):
            rel = self._relative(root, file_path)
            stat = file_path.stat()
            hasher.update(rel.encode("utf-8"))
            hasher.update(str(stat.st_size).encode("utf-8"))
            if texts and rel in texts:
                hasher.update(hashlib.sha256(texts[rel].encode("utf-8", errors="ignore")).hexdigest().encode("utf-8"))
            else:
                hasher.update(str(int(stat.st_mtime)).encode("utf-8"))
        return hasher.hexdigest()

    def _collect_files(self, root: Path, warnings: List[str]) -> List[Path]:
        files: List[Path] = []
        for current, dirs, filenames in root.walk(follow_symlinks=False):
            dirs[:] = sorted([d for d in dirs if d not in IGNORED_DIRS])
            for filename in sorted(filenames):
                if filename in SYSTEM_FILES:
                    continue
                file_path = current / filename
                if file_path.is_symlink():
                    warnings.append("A symbolic link was ignored during analysis.")
                    continue
                try:
                    file_path.resolve().relative_to(root)
                except ValueError:
                    raise ProjectAnalysisError("Project traversal attempted to leave storage root.")
                files.append(file_path)
                if len(files) >= self.max_files:
                    warnings.append("Project file limit reached; analysis is partial.")
                    return files
        return files

    def _read_safe_texts(self, root: Path, files: List[Path], warnings: List[str]) -> Tuple[Dict[str, str], int]:
        texts: Dict[str, str] = {}
        total = 0
        for file_path in files:
            rel = self._relative(root, file_path)
            if self._is_sensitive(rel):
                warnings.append("Sensitive configuration file detected and excluded from analysis.")
                continue
            if not self._is_text_file(file_path):
                continue
            size = file_path.stat().st_size
            if size > self.max_file_bytes:
                warnings.append(f"Oversized file skipped: {rel}")
                continue
            if total + size > self.max_total_text_bytes:
                warnings.append("Total text analysis limit reached; analysis is partial.")
                break
            try:
                data = file_path.read_bytes()
                if b"\x00" in data[:2048]:
                    continue
                text = data.decode("utf-8", errors="replace")
            except Exception:
                continue
            texts[rel] = self._redact_secrets(text[: self.max_file_bytes])
            total += size
        return texts, total

    def _detect_languages(self, files: List[Path]) -> Dict[str, Dict[str, int]]:
        stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {"file_count": 0, "bytes": 0})
        for file_path in files:
            language = LANGUAGE_BY_EXTENSION.get(file_path.suffix.lower())
            if not language:
                continue
            stats[language]["file_count"] += 1
            stats[language]["bytes"] += file_path.stat().st_size
        return dict(stats)

    def _primary_language(self, languages: Dict[str, Dict[str, int]]) -> Optional[str]:
        if not languages:
            return None
        return max(languages.items(), key=lambda item: item[1].get("bytes", 0))[0]

    def _detect_technologies(self, texts: Dict[str, str]) -> List[DetectedTechnology]:
        detections: Dict[str, DetectedTechnology] = {}

        def add(name: str, category: str, confidence: str, path: str, reason: str):
            existing = detections.get(name)
            if existing:
                if path not in existing.evidence_paths:
                    existing.evidence_paths.append(path)
                return
            detections[name] = DetectedTechnology(
                name=name,
                category=category,
                confidence=confidence,
                evidence_paths=[path],
                reason=reason,
            )

        for path, text in texts.items():
            lower = text.lower()
            name = Path(path).name.lower()
            if name == "package.json":
                deps = lower
                package_checks = [
                    ("react", "React", "Frontend"), ("next", "Next.js", "Frontend"), ("vue", "Vue", "Frontend"),
                    ("nuxt", "Nuxt", "Frontend"), ("@angular/core", "Angular", "Frontend"),
                    ("svelte", "Svelte", "Frontend"), ("vite", "Vite", "Frontend"),
                    ("tailwindcss", "Tailwind CSS", "Frontend"), ("bootstrap", "Bootstrap", "Frontend"),
                    ("@mui/material", "Material UI", "Frontend"), ("axios", "Axios", "Frontend"),
                    ("redux", "Redux", "Frontend"), ("zustand", "Zustand", "Frontend"),
                    ("react-router", "React Router", "Frontend"), ("express", "Express", "Backend"),
                    ("@nestjs", "NestJS", "Backend"), ("mongoose", "Mongoose", "Database"),
                    ("sequelize", "Sequelize", "Database"), ("typeorm", "TypeORM", "Database"),
                    ("firebase", "Firebase", "Database"), ("@supabase", "Supabase", "Database"),
                    ("openai", "OpenAI", "AI/ML"), ("langchain", "LangChain", "AI/ML"),
                ]
                for needle, tech, category in package_checks:
                    if needle in deps:
                        add(tech, category, "HIGH", path, f"Detected dependency '{needle}' in package manifest.")
            if name == "requirements.txt" or path.endswith(".py"):
                py_checks = [
                    ("fastapi", "FastAPI", "Backend"), ("flask", "Flask", "Backend"), ("django", "Django", "Backend"),
                    ("motor", "Motor", "Database"), ("pymongo", "MongoDB", "Database"), ("sqlalchemy", "SQLAlchemy", "Database"),
                    ("redis", "Redis", "Database"), ("google-generativeai", "Gemini", "AI/ML"), ("groq", "Groq", "AI/ML"),
                    ("langgraph", "LangGraph", "AI/ML"), ("langchain", "LangChain", "AI/ML"), ("torch", "PyTorch", "AI/ML"),
                    ("tensorflow", "TensorFlow", "AI/ML"), ("sklearn", "scikit-learn", "AI/ML"), ("pandas", "pandas", "AI/ML"),
                    ("numpy", "NumPy", "AI/ML"),
                ]
                for needle, tech, category in py_checks:
                    if needle in lower:
                        add(tech, category, "HIGH" if name == "requirements.txt" else "MEDIUM", path, f"Detected '{needle}' in Python source or requirements.")
            if name == "pom.xml" or path.endswith(".java"):
                if "spring-boot" in lower or "@springbootapplication" in lower:
                    add("Spring Boot", "Backend", "HIGH", path, "Detected Spring Boot dependency or annotation.")
                if "hibernate" in lower:
                    add("Hibernate", "Database", "HIGH", path, "Detected Hibernate usage.")
            if name == "dockerfile" or path.endswith("Dockerfile"):
                add("Docker", "Infrastructure", "HIGH", path, "Detected Dockerfile.")
            if ".github/workflows/" in path.replace("\\", "/"):
                add("GitHub Actions", "Infrastructure", "HIGH", path, "Detected GitHub Actions workflow.")
            for needle, tech in [("mongodb", "MongoDB"), ("postgres", "PostgreSQL"), ("mysql", "MySQL"), ("sqlite", "SQLite")]:
                if needle in lower:
                    add(tech, "Database", "MEDIUM", path, f"Detected {tech} reference in source/config.")
            for needle, tech in [("vercel", "Vercel"), ("netlify", "Netlify"), ("render.com", "Render"), ("railway", "Railway"), ("cloud run", "Cloud Run"), ("aws", "AWS"), ("azure", "Azure"), ("gcp", "GCP")]:
                if needle in lower:
                    add(tech, "Infrastructure", "LOW", path, f"Detected {tech} reference.")
        return sorted(detections.values(), key=lambda item: (item.category, item.name))

    def _detect_entry_points(self, texts: Dict[str, str]) -> List[DetectedEntryPoint]:
        entries: List[DetectedEntryPoint] = []
        for path, text in texts.items():
            normalized = path.replace("\\", "/")
            basename = Path(path).name
            if re.search(r"createRoot\(|ReactDOM\.render", text) and basename in {"main.jsx", "main.tsx", "index.jsx", "index.tsx"}:
                entries.append(DetectedEntryPoint(relative_path=path, component_type="Frontend", explanation="React render entry point.", confidence="HIGH"))
            if "FastAPI(" in text:
                entries.append(DetectedEntryPoint(relative_path=path, component_type="Backend API", explanation="FastAPI application is created here.", confidence="HIGH"))
            if "Flask(" in text:
                entries.append(DetectedEntryPoint(relative_path=path, component_type="Backend API", explanation="Flask application is created here.", confidence="HIGH"))
            if "express()" in text:
                entries.append(DetectedEntryPoint(relative_path=path, component_type="Backend API", explanation="Express server bootstrap appears here.", confidence="HIGH"))
            if basename == "manage.py" or normalized.endswith("/wsgi.py") or normalized.endswith("/asgi.py"):
                entries.append(DetectedEntryPoint(relative_path=path, component_type="Backend API", explanation="Django entry point.", confidence="HIGH"))
            if "@SpringBootApplication" in text:
                entries.append(DetectedEntryPoint(relative_path=path, component_type="Backend API", explanation="Spring Boot application entry point.", confidence="HIGH"))
            if basename == "main.go" or normalized.endswith("src/main.rs") or re.search(r"\bint\s+main\s*\(", text):
                entries.append(DetectedEntryPoint(relative_path=path, component_type="Application", explanation="Language-level main entry point.", confidence="MEDIUM"))
            if basename == "package.json":
                try:
                    scripts = json.loads(text).get("scripts", {})
                    if any(key in scripts for key in ["start", "dev"]):
                        entries.append(DetectedEntryPoint(relative_path=path, component_type="Package Scripts", explanation="Start/dev scripts are declared as metadata only.", confidence="MEDIUM"))
                except Exception:
                    pass
        return entries

    def _detect_api_endpoints(self, texts: Dict[str, str]) -> List[DetectedApiEndpoint]:
        endpoints: List[DetectedApiEndpoint] = []
        fastapi = re.compile(r"@(?:app|router)\.(get|post|put|delete|patch)\(\s*[furbFURB]*[\"']([^\"']+)[\"']")
        flask = re.compile(r"@(?:app|blueprint)\.route\(\s*[\"']([^\"']+)[\"'](?:.*?methods\s*=\s*\[([^\]]+)])?", re.DOTALL)
        express = re.compile(r"\b(?:app|router)\.(get|post|put|delete|patch)\(\s*[\"']([^\"']+)[\"']")
        spring = re.compile(r"@(GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping|RequestMapping)\s*\(\s*(?:value\s*=\s*)?[\"']([^\"']+)[\"']")
        nest_controller = re.compile(r"@(Get|Post|Put|Delete|Patch)\(\s*[\"']?([^\"')]*)[\"']?\s*\)")
        method_map = {"GetMapping": "GET", "PostMapping": "POST", "PutMapping": "PUT", "DeleteMapping": "DELETE", "PatchMapping": "PATCH", "RequestMapping": "ANY"}
        for path, text in texts.items():
            for method, route in fastapi.findall(text):
                endpoints.append(DetectedApiEndpoint(method=method.upper(), route=route, source_file=path, handler=self._next_function_name(text, route), authentication="Depends" if "Depends(" in text else None, confidence="HIGH"))
            for route, methods in flask.findall(text):
                method = "GET"
                if methods:
                    method = methods.replace("\"", "").replace("'", "").split(",")[0].strip().upper()
                endpoints.append(DetectedApiEndpoint(method=method, route=route, source_file=path, handler=None, confidence="MEDIUM"))
            for method, route in express.findall(text):
                endpoints.append(DetectedApiEndpoint(method=method.upper(), route=route, source_file=path, handler=None, confidence="HIGH"))
            for annotation, route in spring.findall(text):
                endpoints.append(DetectedApiEndpoint(method=method_map.get(annotation, "ANY"), route=route, source_file=path, handler=None, confidence="HIGH"))
            for method, route in nest_controller.findall(text):
                endpoints.append(DetectedApiEndpoint(method=method.upper(), route="/" + route.strip("/"), source_file=path, handler=None, confidence="MEDIUM"))
        return endpoints

    def _detect_important_files(self, texts: Dict[str, str]) -> List[Dict[str, str]]:
        important = []
        for path, text in texts.items():
            basename = Path(path).name.lower()
            category = None
            reason = None
            if basename.startswith("readme"):
                category, reason = "README", "Explains the project purpose and setup."
            elif basename in {"package.json", "requirements.txt", "pom.xml", "build.gradle", "cargo.toml", "pyproject.toml"}:
                category, reason = "Dependency Manifest", "Defines dependencies or build metadata."
            elif "FastAPI(" in text or "express()" in text or "@SpringBootApplication" in text:
                category, reason = "Application Entry Point", "Creates or boots the application."
            elif re.search(r"@(?:app|router)\.(get|post|put|delete|patch)|router\.(get|post|put|delete|patch)\(", text):
                category, reason = "API Routes", "Declares HTTP API endpoints."
            elif any(word in basename for word in ["model", "schema", "entity"]):
                category, reason = "Model/Schema", "Likely defines data structures."
            elif any(word in basename for word in ["service", "repository"]):
                category, reason = "Service Layer", "Likely contains business or data access logic."
            elif any(word in basename for word in ["auth", "security"]):
                category, reason = "Authentication/Security", "Likely handles authentication or security."
            elif basename in {"dockerfile", "docker-compose.yml"}:
                category, reason = "Deployment", "Contains container/deployment configuration."
            elif "test" in path.lower() or "spec" in path.lower():
                category, reason = "Tests", "Contains test code."
            elif basename.startswith(".env.example"):
                category, reason = "Environment Example", "Documents configuration variables."
            if category:
                important.append({"relative_path": path, "category": category, "reason": reason})
        return important[:200]

    def _detect_project_type(self, technologies: List[DetectedTechnology], files: List[Path]) -> Tuple[str, str]:
        categories = {tech.category for tech in technologies}
        names = {tech.name for tech in technologies}
        has_frontend = "Frontend" in categories
        has_backend = "Backend" in categories
        if has_frontend and has_backend:
            return "full-stack application", "HIGH"
        if has_frontend:
            return "frontend application", "HIGH"
        if has_backend:
            return "backend API", "HIGH"
        if any(name in names for name in ["TensorFlow", "PyTorch", "scikit-learn", "pandas", "NumPy"]):
            return "machine learning project", "MEDIUM"
        if any(file.name in {"Cargo.toml", "pyproject.toml", "package.json"} for file in files):
            return "library/package", "MEDIUM"
        return "unknown", "LOW"

    def _build_architecture(self, technologies: List[DetectedTechnology], important_files: List[Dict[str, str]]) -> List[ArchitectureComponent]:
        components: List[ArchitectureComponent] = []
        cats = defaultdict(list)
        paths = defaultdict(list)
        for tech in technologies:
            cats[tech.category].append(tech.name)
            paths[tech.category].extend(tech.evidence_paths[:2])
        if cats.get("Frontend"):
            components.append(ArchitectureComponent(id="frontend", name="Frontend", category="Client", description="User interface layer detected from frontend framework or routing dependencies.", detected_technologies=sorted(set(cats["Frontend"])), evidence_paths=sorted(set(paths["Frontend"])), connects_to=["backend"] if cats.get("Backend") else []))
        if cats.get("Backend"):
            components.append(ArchitectureComponent(id="backend", name="Backend/API", category="API", description="Server-side API layer detected from backend framework usage.", detected_technologies=sorted(set(cats["Backend"])), evidence_paths=sorted(set(paths["Backend"])), connects_to=["database"] if cats.get("Database") else []))
        if cats.get("Database"):
            components.append(ArchitectureComponent(id="database", name="Database", category="Data", description="Persistence layer detected from database libraries or configuration references.", detected_technologies=sorted(set(cats["Database"])), evidence_paths=sorted(set(paths["Database"])), connects_to=[]))
        if cats.get("AI/ML"):
            components.append(ArchitectureComponent(id="ai", name="AI/ML Layer", category="AI", description="AI or data-processing libraries detected.", detected_technologies=sorted(set(cats["AI/ML"])), evidence_paths=sorted(set(paths["AI/ML"])), connects_to=[]))
        if cats.get("Infrastructure"):
            components.append(ArchitectureComponent(id="infrastructure", name="Infrastructure", category="Deployment", description="Deployment or infrastructure metadata detected.", detected_technologies=sorted(set(cats["Infrastructure"])), evidence_paths=sorted(set(paths["Infrastructure"])), connects_to=[]))
        if any(item["category"] == "Authentication/Security" for item in important_files):
            components.append(ArchitectureComponent(id="auth", name="Authentication", category="Security", description="Authentication or security-related files were detected.", evidence_paths=[item["relative_path"] for item in important_files if item["category"] == "Authentication/Security"][:5], connects_to=["backend"] if cats.get("Backend") else []))
        return components

    def _build_feature_flows(self, endpoints: List[DetectedApiEndpoint], technologies: List[DetectedTechnology], entries: List[DetectedEntryPoint]) -> List[ProjectFeatureFlow]:
        flows = []
        if any(tech.category == "Frontend" for tech in technologies) and endpoints:
            flows.append(ProjectFeatureFlow(name="Frontend to API request flow", confidence="MEDIUM", steps=["User interacts with the frontend", "Frontend route/component calls an HTTP API", f"Backend handles one of {len(endpoints)} detected endpoints", "Backend returns a response to update the UI"]))
        if any(endpoint.method == "POST" for endpoint in endpoints):
            flows.append(ProjectFeatureFlow(name="Form or data submission flow", confidence="MEDIUM", steps=["User submits data", "Frontend or client sends POST request", "Backend handler validates/processes input", "Application returns success or error response"]))
        if any(tech.category == "Database" for tech in technologies):
            flows.append(ProjectFeatureFlow(name="Persistence flow", confidence="MEDIUM", steps=["Backend receives a request", "Service/data layer uses detected database technology", "Data is saved or fetched", "Response is returned to the caller"]))
        if any(tech.category == "AI/ML" for tech in technologies):
            flows.append(ProjectFeatureFlow(name="AI/data processing flow", confidence="LOW", steps=["Application collects input", "AI or data-processing library is invoked", "Generated or processed output is returned"]))
        if not flows and entries:
            flows.append(ProjectFeatureFlow(name="Application startup flow", confidence="LOW", steps=["Runtime starts from detected entry point", "Application initializes modules", "User or system interacts with the running app"]))
        return flows[:8]

    def _build_tree(self, root: Path, files: List[Path], important_files: List[Dict[str, str]], warnings: List[str]) -> List[ProjectFileNode]:
        important_map = {item["relative_path"]: item for item in important_files}
        tree: Dict[str, dict] = {}
        nodes = 0
        for file_path in sorted(files, key=lambda item: self._relative(root, item)):
            rel = self._relative(root, file_path)
            parts = rel.split("/")
            current = tree
            built = []
            for part in parts[:-1]:
                built.append(part)
                current = current.setdefault(part, {"type": "folder", "children": {}, "path": "/".join(built)})
            info = important_map.get(rel)
            current[parts[-1]] = {"type": "file", "children": {}, "path": rel, "info": info, "extension": file_path.suffix.lower() or None}
            nodes += len(parts)
            if nodes > self.max_tree_nodes:
                warnings.append("Project tree node limit reached; tree is partial.")
                break

        def to_nodes(items: Dict[str, dict]) -> List[ProjectFileNode]:
            result = []
            for name, data in sorted(items.items(), key=lambda item: (item[1]["type"] == "file", item[0].lower())):
                info = data.get("info") or {}
                result.append(ProjectFileNode(
                    name=name,
                    relative_path=data["path"],
                    node_type="folder" if data["type"] == "folder" else "file",
                    file_category=info.get("category"),
                    extension=data.get("extension"),
                    important=bool(info),
                    reason=info.get("reason"),
                    children=to_nodes(data["children"]) if data["type"] == "folder" else [],
                ))
            return result
        return to_nodes(tree)

    async def _try_ai_narrative(self, analysis: CandidateProjectAnalysis) -> Optional[ProjectAnalysisNarrative]:
        packet = {
            "project_name": analysis.project_name,
            "project_type": analysis.project_type,
            "project_summary": analysis.project_summary,
            "primary_language": analysis.primary_language,
            "languages": analysis.languages,
            "technologies": [tech.model_dump() for tech in analysis.technologies],
            "important_files": analysis.important_files[:80],
            "entry_points": [entry.model_dump() for entry in analysis.entry_points[:40]],
            "api_endpoints": [endpoint.model_dump() for endpoint in analysis.api_endpoints[:80]],
            "architecture_components": [component.model_dump() for component in analysis.architecture_components],
            "feature_flows": [flow.model_dump() for flow in analysis.feature_flows],
            "warnings": analysis.warnings[:20],
        }
        packet_text = json.dumps(packet, ensure_ascii=True)[: self.max_llm_chars]
        prompt = (
            "Create beginner-friendly project understanding notes from only the supplied deterministic evidence. "
            "Do not invent features, APIs, databases, metrics, or deployment details. Clearly mark uncertainty. "
            "Do not include secrets, credentials, source contents, absolute paths, or internal IDs.\n\n"
            f"Evidence packet:\n{packet_text}"
        )
        try:
            return await asyncio.wait_for(
                LLMService.generate_structured(prompt, response_model=ProjectAnalysisNarrative),
                timeout=max(settings.PROJECT_ANALYSIS_AI_TIMEOUT_SECONDS, 1),
            )
        except TimeoutError:
            logger.warning("AI project narrative timed out; deterministic analysis will be used.")
            return None
        except Exception as exc:
            logger.warning("AI project narrative unavailable: %s", exc)
            return None

    def _deterministic_summary(self, project_name, project_type, primary_language, languages, technologies, entries, endpoints, dbs, services, warnings) -> str:
        tech_names = ", ".join(tech.name for tech in technologies[:12]) or "no major framework detected"
        entry_count = len(entries)
        return (
            f"{project_name} appears to be a {project_type}. "
            f"Primary language: {primary_language or 'unknown'}. "
            f"Detected technologies include {tech_names}. "
            f"The scanner found {entry_count} likely entry point(s), {len(endpoints)} API endpoint(s), "
            f"{len(dbs)} database technology reference(s), and {len(services)} AI/external service reference(s). "
            f"{'Some limits or exclusions were applied during analysis.' if warnings else 'No scanner warnings were recorded.'}"
        )

    def _next_function_name(self, text: str, route: str) -> Optional[str]:
        index = text.find(route)
        if index == -1:
            return None
        match = re.search(r"(?:async\s+def|def)\s+([A-Za-z_][A-Za-z0-9_]*)", text[index:index + 500])
        return match.group(1) if match else None

    def _is_text_file(self, path: Path) -> bool:
        return path.suffix.lower() in TEXT_EXTENSIONS or path.name in TEXT_FILENAMES

    def _is_sensitive(self, rel: str) -> bool:
        name = Path(rel).name.lower()
        if name == ".env" or name.startswith(".env."):
            return True
        if name in {"credentials.json", "token.json", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}:
            return True
        if name.endswith((".pem", ".key", ".p12", ".pfx")):
            return True
        return any(word in name for word in ["secret", "credential", "private", "token"])

    def _redact_secrets(self, text: str) -> str:
        text = re.sub(r"(?i)(api[_-]?key|secret|token|password|credential)\s*[:=]\s*['\"]?[^'\"\n\r]+", r"\1=<redacted>", text)
        text = re.sub(r"-----BEGIN [A-Z ]+PRIVATE KEY-----.*?-----END [A-Z ]+PRIVATE KEY-----", "<redacted-private-key>", text, flags=re.DOTALL)
        return text

    def _relative(self, root: Path, path: Path) -> str:
        return path.resolve().relative_to(root).as_posix()
