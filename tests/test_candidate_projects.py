import asyncio
import io
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException

from backend.dependencies import get_candidate_session
from backend.models import CandidateProject
from backend.services.database import DatabaseService
from backend.services.project_storage import (
    ProjectSizeLimitError,
    ProjectStorageError,
    ProjectStorageService,
    parse_github_repository_url,
)


def build_zip(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return buffer.getvalue()


class CandidateSessionTests(unittest.TestCase):
    def test_valid_candidate_session_uuid(self):
        session = "550e8400-e29b-41d4-a716-446655440000"
        result = asyncio.run(get_candidate_session(session))
        self.assertEqual(result, session)

    def test_missing_candidate_session(self):
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(get_candidate_session(""))
        self.assertEqual(ctx.exception.status_code, 400)

    def test_invalid_candidate_session(self):
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(get_candidate_session("not-a-uuid"))
        self.assertEqual(ctx.exception.status_code, 400)


class GitHubUrlTests(unittest.TestCase):
    def test_valid_github_repository_url_parsing(self):
        parsed = parse_github_repository_url("https://github.com/openai/codex.git")
        self.assertEqual(parsed.owner, "openai")
        self.assertEqual(parsed.repo, "codex")
        self.assertEqual(parsed.normalized_url, "https://github.com/openai/codex")

    def test_invalid_github_urls(self):
        bad_urls = [
            "https://example.com/owner/repo",
            "https://github.com/owner",
            "https://github.com/owner/repo/issues/1",
            "https://github.com/owner/repo/pull/1",
            "https://github.com/owner/repo/tree/main",
            "https://token@github.com/owner/repo",
        ]
        for url in bad_urls:
            with self.subTest(url=url):
                with self.assertRaises(ProjectStorageError):
                    parse_github_repository_url(url)


class ProjectStorageZipTests(unittest.TestCase):
    def make_service(self, directory, **limits):
        return ProjectStorageService(storage_dir=str(directory), **limits)

    def test_zip_path_traversal_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make_service(tmp)
            with self.assertRaises(ProjectStorageError):
                service.store_zip_bytes(build_zip({"../evil.py": "x"}), "project.zip")

    def test_absolute_path_zip_entry_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make_service(tmp)
            with self.assertRaises(ProjectStorageError):
                service.store_zip_bytes(build_zip({"/evil.py": "x"}), "project.zip")

    def test_windows_drive_path_zip_entry_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make_service(tmp)
            with self.assertRaises(ProjectStorageError):
                service.store_zip_bytes(build_zip({"C:/evil.py": "x"}), "project.zip")

    def test_oversized_extracted_archive_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make_service(tmp, max_extracted_mb=1)
            with self.assertRaises(ProjectSizeLimitError) as ctx:
                service.store_zip_bytes(build_zip({"app/big.txt": "x" * (2 * 1024 * 1024)}), "project.zip")
            self.assertEqual(ctx.exception.code, "EXTRACTED_SIZE_TOO_LARGE")

    def test_excessive_file_count_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make_service(tmp, max_file_count=1)
            with self.assertRaises(ProjectSizeLimitError) as ctx:
                service.store_zip_bytes(build_zip({"app/a.py": "x", "app/b.py": "x"}), "project.zip")
            self.assertEqual(ctx.exception.code, "TOO_MANY_FILES")

    def test_individual_extracted_file_limit_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make_service(tmp, max_extracted_file_mb=1, max_compression_ratio=100000)
            with self.assertRaises(ProjectSizeLimitError) as ctx:
                service.store_zip_bytes(build_zip({"app/big.py": "x" * (2 * 1024 * 1024)}), "project.zip")
            self.assertEqual(ctx.exception.code, "FILE_TOO_LARGE")

    def test_nested_archive_rejection(self):
        nested = build_zip({"inner.py": "print('nested')"})
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make_service(tmp)
            with self.assertRaises(ProjectStorageError) as ctx:
                service.store_zip_bytes(build_zip({"app/nested.zip": nested}), "project.zip")
            self.assertEqual(ctx.exception.code, "UNSUPPORTED_ARCHIVE")

    def test_store_zip_file_uses_disk_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zip_path = root / "project.zip"
            zip_path.write_bytes(build_zip({"app/main.py": "print('safe')"}))
            service = self.make_service(root)
            metadata = service.store_zip_file(zip_path, "project.zip")
            self.assertEqual(metadata.file_count, 1)
            self.assertEqual(metadata.primary_language, "Python")

    def test_ignored_dependency_folder_handling(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make_service(tmp)
            metadata = service.store_zip_bytes(
                build_zip({
                    "project/node_modules/pkg/index.js": "ignored",
                    "project/src/app.py": "print('ok')",
                    "project/.DS_Store": "ignored",
                }),
                "project.zip",
            )
            self.assertEqual(metadata.file_count, 1)
            self.assertEqual(metadata.primary_language, "Python")

    def test_delete_storage_key_cannot_escape_storage_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root.parent / "outside-delete-check.txt"
            outside.write_text("keep", encoding="utf-8")
            try:
                service = self.make_service(root)
                service.delete_storage_key("../outside-delete-check.txt")
                self.assertTrue(outside.exists())
            finally:
                if outside.exists():
                    outside.unlink()


class FakeCollection:
    def __init__(self, documents):
        self.documents = documents

    async def find_one(self, query):
        for doc in self.documents:
            if all(doc.get(key) == value for key, value in query.items()):
                return dict(doc)
        return None

    async def delete_one(self, query):
        for index, doc in enumerate(self.documents):
            if all(doc.get(key) == value for key, value in query.items()):
                self.documents.pop(index)
                return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)

    async def delete_many(self, query):
        return SimpleNamespace(deleted_count=0)


class CandidateProjectOwnershipTests(unittest.TestCase):
    def setUp(self):
        now = datetime.now(timezone.utc)
        self.owner = "550e8400-e29b-41d4-a716-446655440000"
        self.other = "550e8400-e29b-41d4-a716-446655440001"
        self.documents = [
            {
                "_id": "project-a",
                "owner_session_id": self.owner,
                "name": "Owned",
                "source_type": "zip",
                "storage_key": "a" * 32,
                "status": "READY_FOR_ANALYSIS",
                "created_at": now,
                "updated_at": now,
            }
        ]
        self.service = DatabaseService()
        self.service.db = SimpleNamespace(
            candidate_projects=FakeCollection(self.documents),
            candidate_project_analyses=FakeCollection([]),
            candidate_project_learning_paths=FakeCollection([]),
            candidate_project_learning_progress=FakeCollection([]),
            candidate_project_lesson_attempts=FakeCollection([]),
            candidate_project_mentor_conversations=FakeCollection([]),
            candidate_project_interview_sessions=FakeCollection([]),
        )

    def test_project_ownership_isolation(self):
        owned = asyncio.run(self.service.get_candidate_project(self.owner, "project-a"))
        other = asyncio.run(self.service.get_candidate_project(self.other, "project-a"))
        self.assertIsInstance(owned, CandidateProject)
        self.assertIsNone(other)

    def test_project_delete_enforces_owner(self):
        missing = asyncio.run(self.service.delete_candidate_project(self.other, "project-a"))
        self.assertIsNone(missing)
        self.assertEqual(len(self.documents), 1)

        deleted = asyncio.run(self.service.delete_candidate_project(self.owner, "project-a"))
        self.assertIsInstance(deleted, CandidateProject)
        self.assertEqual(len(self.documents), 0)


if __name__ == "__main__":
    unittest.main()
