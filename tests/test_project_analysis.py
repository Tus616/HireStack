import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend.models import CandidateProject, CandidateProjectAnalysis, ProjectAnalysisNarrative
from backend.services.database import DatabaseService
from backend.services.project_analyzer import ProjectAnalyzer
from backend.services.project_storage import ProjectStorageError, ProjectStorageService


def make_project(owner="550e8400-e29b-41d4-a716-446655440000", project_id="project-1"):
    return CandidateProject(
        id=project_id,
        owner_session_id=owner,
        name="Fixture",
        source_type="zip",
        storage_key="a" * 32,
        status="READY_FOR_ANALYSIS",
    )


class ScannerSecurityTests(unittest.TestCase):
    def test_project_root_containment(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = ProjectStorageService(storage_dir=tmp)
            with self.assertRaises(ProjectStorageError):
                service.get_project_root("../outside")

    def test_symbolic_links_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("print('safe')", encoding="utf-8")
            outside = root.parent / "outside-symlink-target.txt"
            outside.write_text("outside", encoding="utf-8")
            try:
                link = root / "linked.txt"
                try:
                    link.symlink_to(outside)
                except OSError:
                    self.skipTest("Symlink creation is unavailable on this system.")
                analyzer = ProjectAnalyzer()
                warnings = []
                files = analyzer._collect_files(root, warnings)
                self.assertNotIn(link, files)
                self.assertTrue(any("symbolic link" in warning.lower() for warning in warnings))
            finally:
                if outside.exists():
                    outside.unlink()

    def test_sensitive_files_are_not_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text("SECRET_KEY=super-secret", encoding="utf-8")
            (root / "app.py").write_text("print('safe')", encoding="utf-8")
            analyzer = ProjectAnalyzer()
            warnings = []
            files = analyzer._collect_files(root, warnings)
            texts, _ = analyzer._read_safe_texts(root, files, warnings)
            self.assertNotIn(".env", texts)
            self.assertIn("app.py", texts)

    def test_binary_and_oversized_files_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "image.bin").write_bytes(b"\x00\x01\x02")
            (root / "huge.py").write_text("x" * 200, encoding="utf-8")
            analyzer = ProjectAnalyzer(max_file_bytes=50)
            warnings = []
            files = analyzer._collect_files(root, warnings)
            texts, _ = analyzer._read_safe_texts(root, files, warnings)
            self.assertNotIn("image.bin", texts)
            self.assertNotIn("huge.py", texts)
            self.assertTrue(any("Oversized file skipped" in warning for warning in warnings))

    def test_ignored_dependency_folders_are_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "node_modules").mkdir()
            (root / "node_modules" / "dep.js").write_text("ignored", encoding="utf-8")
            (root / "src").mkdir()
            (root / "src" / "app.js").write_text("console.log('safe')", encoding="utf-8")
            analyzer = ProjectAnalyzer()
            files = analyzer._collect_files(root, [])
            rels = [file.relative_to(root).as_posix() for file in files]
            self.assertIn("src/app.js", rels)
            self.assertNotIn("node_modules/dep.js", rels)


class DeterministicAnalysisTests(unittest.IsolatedAsyncioTestCase):
    async def test_language_stack_entries_routes_tree_and_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "frontend" / "src").mkdir(parents=True)
            (root / "backend").mkdir()
            (root / "package.json").write_text('{"dependencies":{"react":"latest","vite":"latest","axios":"latest","react-router-dom":"latest"}}', encoding="utf-8")
            (root / "frontend" / "src" / "main.jsx").write_text("import React from 'react'; createRoot(document.getElementById('root')).render(<App />)", encoding="utf-8")
            (root / "backend" / "main.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n@app.get('/health')\ndef health(): return {}", encoding="utf-8")
            (root / "backend" / "db.py").write_text("from motor.motor_asyncio import AsyncIOMotorClient\n# mongodb", encoding="utf-8")
            analyzer = ProjectAnalyzer()
            with patch("backend.services.project_analyzer.LLMService.generate_structured", side_effect=Exception("no ai")):
                analysis = await analyzer.analyze(make_project(), root, use_ai=True)
            tech_names = {tech.name for tech in analysis.technologies}
            self.assertEqual(analysis.status, "COMPLETED_WITHOUT_AI")
            self.assertEqual(analysis.primary_language, "Python")
            self.assertIn("React", tech_names)
            self.assertIn("Vite", tech_names)
            self.assertIn("FastAPI", tech_names)
            self.assertIn("MongoDB", tech_names)
            self.assertTrue(any(entry.relative_path.endswith("main.jsx") for entry in analysis.entry_points))
            self.assertTrue(any(endpoint.route == "/health" for endpoint in analysis.api_endpoints))
            self.assertTrue(analysis.important_files)
            self.assertEqual(analyzer.compute_current_fingerprint(root), analyzer.compute_current_fingerprint(root))

    async def test_express_and_spring_route_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "server.js").write_text("const express=require('express'); const app=express(); app.post('/api/items', handler);", encoding="utf-8")
            (root / "Demo.java").write_text("@SpringBootApplication class Demo { @GetMapping(\"/api/demo\") public String demo(){return \"\";} }", encoding="utf-8")
            analyzer = ProjectAnalyzer()
            analysis = await analyzer.analyze(make_project(), root, use_ai=False)
            routes = {(endpoint.method, endpoint.route) for endpoint in analysis.api_endpoints}
            self.assertIn(("POST", "/api/items"), routes)
            self.assertIn(("GET", "/api/demo"), routes)

    async def test_tree_node_limit_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index in range(10):
                (root / f"file{index}.py").write_text("print('x')", encoding="utf-8")
            analyzer = ProjectAnalyzer(max_tree_nodes=3)
            analysis = await analyzer.analyze(make_project(), root, use_ai=False)
            self.assertTrue(any("tree node limit" in warning.lower() for warning in analysis.warnings))


class AIFallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_successful_structured_ai_explanation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("from fastapi import FastAPI\napp=FastAPI()", encoding="utf-8")
            narrative = ProjectAnalysisNarrative(
                overview="Overview",
                problem_solved="Problem",
                target_users="Users",
                architecture_explanation="Architecture",
                main_module_explanations=["Module"],
                key_feature_explanations=["Feature"],
                important_technical_decisions=["Decision"],
                likely_interview_talking_points=["Point"],
                project_limitations=["Limit"],
                recommended_learning_order=["Order"],
            )
            with patch("backend.services.project_analyzer.LLMService.generate_structured", return_value=narrative):
                analysis = await ProjectAnalyzer().analyze(make_project(), root, use_ai=True)
            self.assertEqual(analysis.status, "COMPLETED")
            self.assertEqual(analysis.ai_narrative.overview, "Overview")

    async def test_malformed_ai_output_keeps_deterministic_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("print('safe')", encoding="utf-8")
            with patch("backend.services.project_analyzer.LLMService.generate_structured", side_effect=Exception("bad json")):
                analysis = await ProjectAnalyzer().analyze(make_project(), root, use_ai=True)
            self.assertEqual(analysis.status, "COMPLETED_WITHOUT_AI")
            self.assertTrue(analysis.project_summary)

    async def test_ai_timeout_keeps_deterministic_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("from fastapi import FastAPI\napp=FastAPI()", encoding="utf-8")

            async def slow_generate(prompt, response_model, system_instruction=None):
                await asyncio.sleep(2)
                return None

            with patch("backend.services.project_analyzer.LLMService.generate_structured", side_effect=slow_generate):
                with patch("backend.services.project_analyzer.settings.PROJECT_ANALYSIS_AI_TIMEOUT_SECONDS", 1):
                    analysis = await ProjectAnalyzer().analyze(make_project(), root, use_ai=True)

            self.assertEqual(analysis.status, "COMPLETED_WITHOUT_AI")
            self.assertTrue(analysis.project_summary)

    async def test_sensitive_values_not_in_llm_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("API_KEY=12345\nprint('safe')", encoding="utf-8")
            seen_prompt = {}

            async def fake_generate(prompt, response_model, system_instruction=None):
                seen_prompt["prompt"] = prompt
                raise Exception("stop")

            with patch("backend.services.project_analyzer.LLMService.generate_structured", side_effect=fake_generate):
                await ProjectAnalyzer().analyze(make_project(), root, use_ai=True)
            self.assertNotIn("12345", seen_prompt["prompt"])


class FakeAnalysisCollection:
    def __init__(self, docs):
        self.docs = docs

    async def find_one(self, query, sort=None):
        matches = [doc for doc in self.docs if all(doc.get(key) == value for key, value in query.items())]
        return dict(matches[0]) if matches else None

    async def delete_many(self, query):
        before = len(self.docs)
        self.docs[:] = [doc for doc in self.docs if not all(doc.get(key) == value for key, value in query.items())]
        return SimpleNamespace(deleted_count=before - len(self.docs))


class AnalysisOwnershipTests(unittest.TestCase):
    def test_session_cannot_read_foreign_analysis(self):
        owner = "550e8400-e29b-41d4-a716-446655440000"
        other = "550e8400-e29b-41d4-a716-446655440001"
        analysis = CandidateProjectAnalysis(project_id="p1", owner_session_id=owner, project_name="Owned")
        doc = analysis.model_dump(exclude={"id"})
        doc["_id"] = "a1"
        service = DatabaseService()
        service.db = SimpleNamespace(candidate_project_analyses=FakeAnalysisCollection([doc]))
        self.assertIsNotNone(asyncio.run(service.get_project_analysis(owner, "p1", "a1")))
        self.assertIsNone(asyncio.run(service.get_project_analysis(other, "p1", "a1")))

    def test_delete_project_analyses_for_project(self):
        owner = "550e8400-e29b-41d4-a716-446655440000"
        docs = [
            {"_id": "a1", "owner_session_id": owner, "project_id": "p1", "project_name": "A", "status": "QUEUED", "analysis_version": "project-analysis-v1", "created_at": CandidateProjectAnalysis(project_id="p1", owner_session_id=owner, project_name="A").created_at, "updated_at": CandidateProjectAnalysis(project_id="p1", owner_session_id=owner, project_name="A").updated_at},
            {"_id": "a2", "owner_session_id": owner, "project_id": "p2", "project_name": "B", "status": "QUEUED", "analysis_version": "project-analysis-v1", "created_at": CandidateProjectAnalysis(project_id="p2", owner_session_id=owner, project_name="B").created_at, "updated_at": CandidateProjectAnalysis(project_id="p2", owner_session_id=owner, project_name="B").updated_at},
        ]
        service = DatabaseService()
        service.db = SimpleNamespace(candidate_project_analyses=FakeAnalysisCollection(docs))
        deleted = asyncio.run(service.delete_project_analyses_for_project(owner, "p1"))
        self.assertEqual(deleted, 1)
        self.assertEqual(len(docs), 1)


if __name__ == "__main__":
    unittest.main()
