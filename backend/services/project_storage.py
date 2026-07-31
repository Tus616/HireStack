import io
import logging
import os
import re
import shutil
import stat
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Dict, List, Optional
from urllib.parse import urlparse

import httpx

from backend.config import BASE_DIR, settings

logger = logging.getLogger(__name__)


class ProjectStorageError(Exception):
    status_code = 400
    public_message = "Project storage error."
    code = "ARCHIVE_EXTRACTION_FAILED"

    def __init__(self, public_message: Optional[str] = None, code: Optional[str] = None):
        if public_message:
            self.public_message = public_message
        if code:
            self.code = code
        super().__init__(self.public_message)


class UnsupportedProjectFileError(ProjectStorageError):
    status_code = 415
    code = "UNSUPPORTED_ARCHIVE"


class ProjectSizeLimitError(ProjectStorageError):
    status_code = 413
    code = "ZIP_TOO_LARGE"


class GitHubImportError(ProjectStorageError):
    status_code = 502


@dataclass
class GitHubRepository:
    owner: str
    repo: str
    normalized_url: str


@dataclass
class GitHubRepositoryMetadata:
    owner: str
    repo: str
    name: str
    description: Optional[str]
    default_branch: str
    primary_language: Optional[str]
    archived: bool
    fork: bool
    size_kb: Optional[int]
    normalized_url: str


@dataclass
class StoredProjectMetadata:
    storage_key: str
    file_count: int
    total_size_bytes: int
    primary_language: Optional[str]
    common_files: List[str]


IGNORED_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    "target",
    ".next",
    "coverage",
    "__pycache__",
    ".venv",
    "venv",
    "vendor",
    ".idea",
    ".vscode",
}

IGNORED_FILES = {".DS_Store", "Thumbs.db"}

LANGUAGE_BY_EXTENSION = {
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".py": "Python",
    ".java": "Java",
    ".kt": "Kotlin",
    ".go": "Go",
    ".rs": "Rust",
    ".cs": "C#",
    ".cpp": "C++",
    ".cxx": "C++",
    ".cc": "C++",
    ".c": "C",
    ".php": "PHP",
    ".rb": "Ruby",
    ".swift": "Swift",
    ".dart": "Dart",
    ".html": "HTML",
    ".css": "CSS",
}

COMMON_PROJECT_FILES = {"readme", "package.json", "requirements.txt", "pom.xml", "build.gradle"}


def parse_github_repository_url(repository_url: str) -> GitHubRepository:
    parsed = urlparse(repository_url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise ProjectStorageError("Only public GitHub HTTPS URLs are supported.")
    if parsed.username or parsed.password:
        raise ProjectStorageError("GitHub URLs containing credentials are not allowed.")
    if parsed.netloc.lower() != "github.com":
        raise ProjectStorageError("Only github.com repository URLs are supported.")

    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) != 2:
        raise ProjectStorageError("Provide a GitHub repository URL in the format https://github.com/owner/repository.")
    if parts[0].lower() in {"issues", "pull", "tree", "blob"} or parts[1].lower() in {"issues", "pull", "tree", "blob"}:
        raise ProjectStorageError("GitHub issue, pull request, tree, and blob URLs are not supported.")

    owner, repo = parts
    repo = repo[:-4] if repo.endswith(".git") else repo
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", owner) or not re.fullmatch(r"[A-Za-z0-9_.-]+", repo):
        raise ProjectStorageError("GitHub owner or repository name contains unsupported characters.")
    if not owner or not repo:
        raise ProjectStorageError("GitHub repository URL is incomplete.")

    return GitHubRepository(owner=owner, repo=repo, normalized_url=f"https://github.com/{owner}/{repo}")


class ProjectStorageService:
    def __init__(
        self,
        storage_dir: Optional[str] = None,
        max_upload_mb: Optional[int] = None,
        max_extracted_mb: Optional[int] = None,
        max_extracted_file_mb: Optional[int] = None,
        max_file_count: Optional[int] = None,
        max_compression_ratio: Optional[int] = None,
    ):
        configured_dir = storage_dir or settings.PROJECT_STORAGE_DIR
        root = Path(configured_dir)
        self.storage_root = root if root.is_absolute() else BASE_DIR / root
        self.max_upload_bytes = (max_upload_mb or settings.MAX_PROJECT_ZIP_SIZE_MB or settings.MAX_PROJECT_UPLOAD_MB) * 1024 * 1024
        self.max_extracted_bytes = (max_extracted_mb or settings.MAX_PROJECT_EXTRACTED_MB) * 1024 * 1024
        self.max_extracted_file_bytes = (max_extracted_file_mb or settings.MAX_PROJECT_EXTRACTED_FILE_MB) * 1024 * 1024
        self.max_file_count = max_file_count or settings.MAX_PROJECT_FILE_COUNT
        self.max_compression_ratio = max_compression_ratio or settings.MAX_PROJECT_COMPRESSION_RATIO

    def ensure_ready(self) -> None:
        try:
            self.storage_root.mkdir(parents=True, exist_ok=True)
        except Exception:
            logger.exception("Candidate project storage directory could not be prepared.")
            raise ProjectStorageError("Project storage is unavailable.")

    def get_project_root(self, storage_key: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{32}", storage_key or ""):
            raise ProjectStorageError("Project storage reference is invalid.")
        root_path = self.storage_root.resolve()
        project_path = (self.storage_root / storage_key).resolve()
        try:
            project_path.relative_to(root_path)
        except ValueError:
            raise ProjectStorageError("Project storage reference is invalid.")
        if not project_path.exists() or not project_path.is_dir():
            raise ProjectStorageError("Project source storage is unavailable.")
        return project_path

    async def fetch_github_metadata(self, repository_url: str) -> GitHubRepositoryMetadata:
        repo_ref = parse_github_repository_url(repository_url)
        headers = {"Accept": "application/vnd.github+json"}
        if settings.GITHUB_TOKEN:
            headers["Authorization"] = f"Bearer {settings.GITHUB_TOKEN}"

        url = f"https://api.github.com/repos/{repo_ref.owner}/{repo_ref.repo}"
        try:
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                response = await client.get(url, headers=headers)
        except httpx.HTTPError:
            logger.warning("GitHub metadata request failed for %s/%s", repo_ref.owner, repo_ref.repo)
            raise GitHubImportError("Could not contact GitHub for repository metadata.")

        if response.status_code in {401, 403, 404}:
            raise GitHubImportError("Repository is inaccessible, private, or unavailable.")
        if response.status_code >= 400:
            raise GitHubImportError("GitHub returned an error while reading repository metadata.")

        data = response.json()
        if data.get("private"):
            raise GitHubImportError("Private repositories are not supported.")

        default_branch = data.get("default_branch") or "main"
        return GitHubRepositoryMetadata(
            owner=repo_ref.owner,
            repo=repo_ref.repo,
            name=data.get("name") or repo_ref.repo,
            description=data.get("description"),
            default_branch=default_branch,
            primary_language=data.get("language"),
            archived=bool(data.get("archived")),
            fork=bool(data.get("fork")),
            size_kb=data.get("size"),
            normalized_url=repo_ref.normalized_url,
        )

    async def download_github_archive(self, metadata: GitHubRepositoryMetadata) -> bytes:
        headers = {"Accept": "application/vnd.github+json"}
        if settings.GITHUB_TOKEN:
            headers["Authorization"] = f"Bearer {settings.GITHUB_TOKEN}"

        url = f"https://api.github.com/repos/{metadata.owner}/{metadata.repo}/zipball/{metadata.default_branch}"
        try:
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                async with client.stream("GET", url, headers=headers) as response:
                    if response.status_code in {401, 403, 404}:
                        raise GitHubImportError("Repository archive is inaccessible or unavailable.")
                    if response.status_code >= 400:
                        raise GitHubImportError("GitHub returned an error while downloading the repository archive.")

                    chunks = []
                    total = 0
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > self.max_upload_bytes:
                            raise ProjectSizeLimitError("Repository archive exceeds the configured download size limit.")
                        chunks.append(chunk)
                    if total == 0:
                        raise GitHubImportError("Repository archive download was empty.")
                    return b"".join(chunks)
        except ProjectStorageError:
            raise
        except httpx.HTTPError:
            logger.warning("GitHub archive download failed for %s/%s", metadata.owner, metadata.repo)
            raise GitHubImportError("Could not download the GitHub repository archive.")

    def store_zip_bytes(self, zip_bytes: bytes, source_filename: str = "project.zip") -> StoredProjectMetadata:
        if not source_filename.lower().endswith(".zip"):
            raise UnsupportedProjectFileError("Only .zip project files are supported.")
        if not zip_bytes:
            raise ProjectStorageError("Uploaded project ZIP is empty.")
        if len(zip_bytes) > self.max_upload_bytes:
            raise ProjectSizeLimitError("Project ZIP exceeds the configured upload size limit.")

        self.ensure_ready()
        storage_key = uuid.uuid4().hex
        target_dir = self.storage_root / storage_key

        try:
            target_dir.mkdir(parents=False, exist_ok=False)
            metadata = self._extract_zip(zip_bytes, target_dir, storage_key)
            return metadata
        except ProjectStorageError:
            self.delete_storage_key(storage_key)
            raise
        except zipfile.BadZipFile:
            self.delete_storage_key(storage_key)
            raise ProjectStorageError("Uploaded file is not a valid ZIP archive.")
        except Exception:
            logger.exception("Unexpected project ZIP extraction failure.")
            self.delete_storage_key(storage_key)
            raise ProjectStorageError("Project ZIP could not be processed.", "ARCHIVE_EXTRACTION_FAILED")

    def store_zip_file(self, zip_path: Path, source_filename: str = "project.zip") -> StoredProjectMetadata:
        if not source_filename.lower().endswith(".zip"):
            raise UnsupportedProjectFileError("Only .zip project files are supported.")
        if not zip_path.exists() or zip_path.stat().st_size == 0:
            raise ProjectStorageError("Uploaded project ZIP is empty.", "UNSUPPORTED_ARCHIVE")
        if zip_path.stat().st_size > self.max_upload_bytes:
            raise ProjectSizeLimitError("Project ZIP exceeds the configured 500 MB upload limit.", "ZIP_TOO_LARGE")

        self.ensure_ready()
        storage_key = uuid.uuid4().hex
        target_dir = self.storage_root / storage_key

        try:
            target_dir.mkdir(parents=False, exist_ok=False)
            metadata = self._extract_zip_file(zip_path, target_dir, storage_key)
            return StoredProjectMetadata(
                storage_key=storage_key,
                file_count=metadata.file_count,
                total_size_bytes=metadata.total_size_bytes,
                primary_language=metadata.primary_language,
                common_files=metadata.common_files,
            )
        except ProjectStorageError:
            self.delete_storage_key(storage_key)
            raise
        except zipfile.BadZipFile:
            self.delete_storage_key(storage_key)
            raise ProjectStorageError("Uploaded file is not a valid ZIP archive.", "UNSUPPORTED_ARCHIVE")
        except Exception:
            logger.exception("Unexpected project ZIP extraction failure.")
            self.delete_storage_key(storage_key)
            raise ProjectStorageError("Project ZIP could not be processed.", "ARCHIVE_EXTRACTION_FAILED")

    def delete_storage_key(self, storage_key: str) -> None:
        if not re.fullmatch(r"[a-f0-9]{32}", storage_key or ""):
            logger.warning("Rejected invalid project storage key during delete.")
            return
        storage_path = (self.storage_root / storage_key).resolve()
        root_path = self.storage_root.resolve()
        try:
            storage_path.relative_to(root_path)
        except ValueError:
            logger.warning("Rejected project storage delete outside configured root.")
            return
        if storage_path.exists():
            shutil.rmtree(storage_path)

    def _extract_zip(self, zip_bytes: bytes, target_dir: Path, storage_key: str) -> StoredProjectMetadata:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
            return self._extract_archive(archive, target_dir, storage_key)

    def _extract_zip_file(self, zip_path: Path, target_dir: Path, storage_key: str) -> StoredProjectMetadata:
        with zipfile.ZipFile(zip_path) as archive:
            return self._extract_archive(archive, target_dir, storage_key)

    def _extract_archive(self, archive: zipfile.ZipFile, target_dir: Path, storage_key: str) -> StoredProjectMetadata:
        members = archive.infolist()
        compressed_size = sum(max(info.compress_size, 0) for info in members) or 1
        uncompressed_size = sum(max(info.file_size, 0) for info in members)
        if uncompressed_size > self.max_extracted_bytes:
            raise ProjectSizeLimitError("Project exceeds the configured extracted size limit.", "EXTRACTED_SIZE_TOO_LARGE")
        if uncompressed_size / compressed_size > self.max_compression_ratio:
            raise ProjectSizeLimitError("Project archive compression ratio is too high.", "ARCHIVE_EXTRACTION_FAILED")
        free_bytes = shutil.disk_usage(self.storage_root).free
        if free_bytes < min(uncompressed_size * 2, self.max_extracted_bytes + self.max_upload_bytes):
            raise ProjectStorageError("Insufficient disk space to extract this project safely.", "INSUFFICIENT_DISK_SPACE")

        meaningful_paths = [self._validated_parts(info) for info in members]
        meaningful_paths = [parts for parts in meaningful_paths if parts]
        wrapper = self._single_wrapper_dir(meaningful_paths)

        file_count = 0
        total_size = 0
        extension_counts: Dict[str, int] = {}
        common_files = set()

        nested_archive_suffixes = {".zip", ".7z", ".rar", ".tar", ".gz", ".bz2", ".xz"}
        for info in members:
            parts = self._validated_parts(info)
            if not parts or info.is_dir():
                continue
            if wrapper and parts[0] == wrapper:
                parts = parts[1:]
            if not parts:
                continue

            file_count += 1
            if file_count > self.max_file_count:
                raise ProjectSizeLimitError("Project contains too many files.", "TOO_MANY_FILES")
            if info.file_size > self.max_extracted_file_bytes:
                raise ProjectSizeLimitError("Project contains an extracted file that is too large.", "FILE_TOO_LARGE")
            if Path(parts[-1]).suffix.lower() in nested_archive_suffixes:
                raise ProjectStorageError("Nested archives are not supported inside project ZIP files.", "UNSUPPORTED_ARCHIVE")

            total_size += info.file_size
            if total_size > self.max_extracted_bytes:
                raise ProjectSizeLimitError("Project exceeds the configured extracted size limit.", "EXTRACTED_SIZE_TOO_LARGE")

            destination = (target_dir / Path(*parts)).resolve()
            try:
                destination.relative_to(target_dir.resolve())
            except ValueError:
                raise ProjectStorageError("Project ZIP contains an unsafe file path.", "UNSAFE_ARCHIVE_PATH")

            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, open(destination, "wb") as output:
                shutil.copyfileobj(source, output)

            suffix = destination.suffix.lower()
            if suffix in LANGUAGE_BY_EXTENSION:
                extension_counts[suffix] = extension_counts.get(suffix, 0) + 1

            lower_name = destination.name.lower()
            if lower_name in COMMON_PROJECT_FILES or lower_name.startswith("readme."):
                common_files.add(destination.name)

        if file_count == 0:
            raise ProjectStorageError("Project ZIP did not contain any supported project files.", "UNSUPPORTED_ARCHIVE")

        primary_language = self._primary_language(extension_counts)
        return StoredProjectMetadata(
            storage_key=storage_key,
            file_count=file_count,
            total_size_bytes=total_size,
            primary_language=primary_language,
            common_files=sorted(common_files),
        )

    def _validated_parts(self, info: zipfile.ZipInfo) -> Optional[List[str]]:
        raw_name = info.filename.replace("\\", "/")
        path = PurePosixPath(raw_name)

        if raw_name.startswith("/") or path.is_absolute() or re.match(r"^[A-Za-z]:", raw_name):
            raise ProjectStorageError("Project ZIP contains an absolute or drive-based path.", "UNSAFE_ARCHIVE_PATH")
        if any(part in {"", ".", ".."} for part in path.parts):
            raise ProjectStorageError("Project ZIP contains a path traversal entry.", "UNSAFE_ARCHIVE_PATH")
        if self._is_symlink(info):
            return None

        parts = list(path.parts)
        if not parts:
            return None
        if any(part in IGNORED_DIRS for part in parts[:-1]):
            return None
        if parts[-1] in IGNORED_FILES:
            return None
        if parts[-1] in IGNORED_DIRS:
            return None
        return parts

    def _single_wrapper_dir(self, paths: List[List[str]]) -> Optional[str]:
        top_levels = {parts[0] for parts in paths if parts}
        if len(top_levels) != 1:
            return None
        wrapper = next(iter(top_levels))
        if any(len(parts) == 1 for parts in paths):
            return None
        return wrapper

    def _is_symlink(self, info: zipfile.ZipInfo) -> bool:
        mode = info.external_attr >> 16
        return stat.S_IFMT(mode) == stat.S_IFLNK

    def _primary_language(self, extension_counts: Dict[str, int]) -> Optional[str]:
        if not extension_counts:
            return None
        extension = max(extension_counts.items(), key=lambda item: item[1])[0]
        return LANGUAGE_BY_EXTENSION.get(extension)


def sanitize_filename(filename: str) -> str:
    name = os.path.basename((filename or "project.zip").replace("\\", "/")).strip()
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name)
    return name[:120] or "project.zip"
