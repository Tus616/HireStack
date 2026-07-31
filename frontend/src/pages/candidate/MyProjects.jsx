import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, FileArchive, FolderGit2, Loader2, Plus, Trash2 } from 'lucide-react';
import { CandidateNavigation, CandidatePageHeader, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import {
  MAX_PROJECT_ZIP_SIZE_BYTES,
  MAX_PROJECT_ZIP_SIZE_MB,
  deleteCandidateProject,
  importGitHubProject,
  listCandidateProjects,
  uploadZipProject,
} from '../../lib/candidateProjectsApi';

function statusLabel(status) {
  if (status === 'IMPORTING') return 'Importing';
  if (status === 'READY_FOR_ANALYSIS') return 'Ready for Analysis';
  if (status === 'ANALYZING') return 'Analyzing';
  if (status === 'ANALYZED') return 'Analyzed';
  if (status === 'ANALYSIS_FAILED') return 'Analysis Failed';
  if (status === 'FAILED') return 'Failed';
  return status || 'Unknown';
}

function formatBytes(bytes = 0) {
  if (!bytes) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  let value = bytes;
  let unitIndex = 0;
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024;
    unitIndex += 1;
  }
  return `${value.toFixed(value >= 10 || unitIndex === 0 ? 0 : 1)} ${units[unitIndex]}`;
}

function formatDate(value) {
  if (!value) return 'Unknown';
  return new Intl.DateTimeFormat(undefined, { year: 'numeric', month: 'short', day: 'numeric' }).format(new Date(value));
}

export default function MyProjects() {
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [pageError, setPageError] = useState('');
  const [githubUrl, setGithubUrl] = useState('');
  const [githubDescription, setGithubDescription] = useState('');
  const [githubLoading, setGithubLoading] = useState(false);
  const [githubError, setGithubError] = useState('');
  const [zipFile, setZipFile] = useState(null);
  const [zipProjectName, setZipProjectName] = useState('');
  const [zipDescription, setZipDescription] = useState('');
  const [zipLoading, setZipLoading] = useState(false);
  const [zipError, setZipError] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState('');
  const [deleteLoadingId, setDeleteLoadingId] = useState('');

  const loadProjects = async () => {
    setPageError('');
    try {
      const data = await listCandidateProjects();
      setProjects(Array.isArray(data) ? data : []);
    } catch (error) {
      setPageError(error.response?.data?.detail || 'Unable to load projects right now.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadProjects();
  }, []);

  const handleGitHubImport = async (event) => {
    event.preventDefault();
    setGithubError('');
    setGithubLoading(true);
    try {
      await importGitHubProject({
        repository_url: githubUrl,
        description: githubDescription || undefined,
      });
      setGithubUrl('');
      setGithubDescription('');
      await loadProjects();
    } catch (error) {
      setGithubError(error.message);
    } finally {
      setGithubLoading(false);
    }
  };

  const handleZipUpload = async (event) => {
    event.preventDefault();
    setZipError('');
    if (!zipFile) {
      setZipError('Choose a .zip file before uploading.');
      return;
    }
    if (!zipFile.name.toLowerCase().endsWith('.zip')) {
      setZipError('Upload a standard .zip project archive.');
      return;
    }
    if (zipFile.size > MAX_PROJECT_ZIP_SIZE_BYTES) {
      setZipError(`Project ZIP is too large. The compressed upload limit is ${MAX_PROJECT_ZIP_SIZE_MB} MB.`);
      return;
    }

    const formData = new FormData();
    formData.append('file', zipFile);
    if (zipProjectName.trim()) formData.append('project_name', zipProjectName.trim());
    if (zipDescription.trim()) formData.append('description', zipDescription.trim());

    setZipLoading(true);
    try {
      await uploadZipProject(formData);
      setZipFile(null);
      setZipProjectName('');
      setZipDescription('');
      event.target.reset();
      await loadProjects();
    } catch (error) {
      setZipError(error.message);
    } finally {
      setZipLoading(false);
    }
  };

  const handleDelete = async (projectId) => {
    setDeleteLoadingId(projectId);
    setPageError('');
    try {
      await deleteCandidateProject(projectId);
      setProjects((current) => current.filter((project) => project.id !== projectId));
      setConfirmDeleteId('');
    } catch (error) {
      setPageError(error.message);
    } finally {
      setDeleteLoadingId('');
    }
  };

  return (
    <div className="mx-auto max-w-6xl p-6">
      <CandidateNavigation />
      <CandidatePageHeader
        title="My Projects"
        subtitle="Add a GitHub repository or upload a project ZIP to prepare it for guided understanding and project-based interviews."
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={handleGitHubImport} className="glass-card p-6">
          <div className="mb-5 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-brand-500/20 bg-brand-500/10 text-brand-400">
              <FolderGit2 className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-white">Import from GitHub</h2>
              <p className="text-sm text-zinc-500">Public repositories only.</p>
            </div>
          </div>
          {githubError && <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{githubError}</div>}
          <label className="mb-2 block text-sm font-medium text-zinc-300">Public GitHub repository URL</label>
          <input
            required
            type="url"
            value={githubUrl}
            onChange={(event) => setGithubUrl(event.target.value)}
            placeholder="https://github.com/owner/repository"
            className="mb-4 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-4 py-3 text-white transition-colors focus:border-brand-500 focus:outline-none"
          />
          <label className="mb-2 block text-sm font-medium text-zinc-300">Description (optional)</label>
          <textarea
            rows={3}
            value={githubDescription}
            onChange={(event) => setGithubDescription(event.target.value)}
            className="mb-5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-4 py-3 text-white transition-colors focus:border-brand-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={githubLoading}
            className="inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white shadow-lg shadow-brand-500/20 transition-colors hover:bg-brand-600 disabled:opacity-50"
          >
            {githubLoading ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Plus className="mr-2 h-4 w-4" />}
            Import Repository
          </button>
        </form>

        <form onSubmit={handleZipUpload} className="glass-card p-6">
          <div className="mb-5 flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-purple-500/20 bg-purple-500/10 text-purple-300">
              <FileArchive className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-white">Upload ZIP</h2>
              <p className="text-sm text-zinc-500">Allowed format: .zip, up to {MAX_PROJECT_ZIP_SIZE_MB} MB compressed.</p>
            </div>
          </div>
          {zipError && <div className="mb-4 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{zipError}</div>}
          <label className="mb-2 block text-sm font-medium text-zinc-300">Project ZIP file</label>
          <input
            required
            type="file"
            accept=".zip,application/zip"
            onChange={(event) => setZipFile(event.target.files?.[0] || null)}
            className="mb-2 w-full rounded-lg border border-dashed border-zinc-700 bg-zinc-900 px-4 py-3 text-sm text-zinc-300 file:mr-4 file:rounded-md file:border-0 file:bg-zinc-800 file:px-3 file:py-2 file:text-zinc-200 hover:border-purple-500"
          />
          <p className="mb-4 text-xs text-zinc-500">
            {zipLoading ? 'Uploading -> validating archive -> extracting safely -> scanning project -> ready for analysis.' : zipFile ? `Selected: ${zipFile.name} (${formatBytes(zipFile.size)})` : 'Choose a project archive from your computer. Generated folders and unsafe paths are ignored or rejected.'}
          </p>
          <label className="mb-2 block text-sm font-medium text-zinc-300">Project name (optional)</label>
          <input
            type="text"
            value={zipProjectName}
            onChange={(event) => setZipProjectName(event.target.value)}
            className="mb-4 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-4 py-3 text-white transition-colors focus:border-purple-500 focus:outline-none"
          />
          <label className="mb-2 block text-sm font-medium text-zinc-300">Description (optional)</label>
          <textarea
            rows={3}
            value={zipDescription}
            onChange={(event) => setZipDescription(event.target.value)}
            className="mb-5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-4 py-3 text-white transition-colors focus:border-purple-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={zipLoading}
            className="inline-flex w-full items-center justify-center rounded-lg bg-purple-600 px-5 py-3 text-sm font-medium text-white shadow-lg shadow-purple-500/20 transition-colors hover:bg-purple-700 disabled:opacity-50"
          >
            {zipLoading ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Plus className="mr-2 h-4 w-4" />}
            Upload Project
          </button>
        </form>
      </div>

      <section className="mt-10">
        <div className="mb-4 flex items-center justify-between gap-4">
          <h2 className="text-xl font-semibold text-white">Added Projects</h2>
          <span className="text-sm text-zinc-500">{projects.length} total</span>
        </div>

        {pageError && <div className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{pageError}</div>}

        {loading ? (
          <div className="glass-card flex h-48 items-center justify-center">
            <Loader2 className="h-7 w-7 animate-spin text-brand-400" />
          </div>
        ) : projects.length === 0 ? (
          <div className="glass-card p-10 text-center">
            <FolderGit2 className="mx-auto mb-4 h-12 w-12 text-zinc-600" />
            <h3 className="text-lg font-semibold text-zinc-200">No projects added yet</h3>
            <p className="mx-auto mt-2 max-w-lg text-sm leading-6 text-zinc-500">
              Import a public GitHub repository or upload a ZIP file to prepare your project for future guided understanding and interviews.
            </p>
          </div>
        ) : (
          <div className="grid gap-5 lg:grid-cols-2">
            {projects.map((project) => (
              <article key={project.id} className="glass-card p-6">
                <div className="mb-5 flex items-start justify-between gap-4">
                  <div>
                    <h3 className="text-lg font-semibold text-white">{project.name}</h3>
                    <p className="mt-1 text-xs uppercase tracking-wide text-zinc-500">{project.source_type}</p>
                  </div>
                  <StatusBadge status={statusLabel(project.status)} />
                </div>

                {project.description && <p className="mb-5 text-sm leading-6 text-zinc-400">{project.description}</p>}
                {project.github_owner && (
                  <p className="mb-4 text-sm text-zinc-400">
                    GitHub: <span className="text-zinc-200">{project.github_owner}/{project.github_repo}</span>
                  </p>
                )}

                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div className="rounded-lg bg-zinc-900/70 p-3">
                    <p className="text-zinc-500">Language</p>
                    <p className="mt-1 font-medium text-zinc-200">{project.primary_language || 'Unknown'}</p>
                  </div>
                  <div className="rounded-lg bg-zinc-900/70 p-3">
                    <p className="text-zinc-500">Files</p>
                    <p className="mt-1 font-medium text-zinc-200">{project.file_count}</p>
                  </div>
                  <div className="rounded-lg bg-zinc-900/70 p-3">
                    <p className="text-zinc-500">Size</p>
                    <p className="mt-1 font-medium text-zinc-200">{formatBytes(project.total_size_bytes)}</p>
                  </div>
                  <div className="rounded-lg bg-zinc-900/70 p-3">
                    <p className="text-zinc-500">Created</p>
                    <p className="mt-1 font-medium text-zinc-200">{formatDate(project.created_at)}</p>
                  </div>
                </div>

                <div className="mt-5 flex flex-col gap-3 sm:flex-row">
                  <Link
                    to={`/candidate/projects/${project.id}`}
                    className="inline-flex flex-1 items-center justify-center rounded-lg bg-zinc-800 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-zinc-700"
                  >
                    View Project
                    <ArrowRight className="ml-2 h-4 w-4" />
                  </Link>
                  {confirmDeleteId === project.id ? (
                    <div className="flex flex-1 gap-2">
                      <button
                        type="button"
                        onClick={() => handleDelete(project.id)}
                        disabled={deleteLoadingId === project.id}
                        className="inline-flex flex-1 items-center justify-center rounded-lg bg-red-600 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-red-700 disabled:opacity-50"
                      >
                        {deleteLoadingId === project.id ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Confirm'}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId('')}
                        className="rounded-lg bg-zinc-900 px-4 py-2.5 text-sm font-medium text-zinc-300 transition-colors hover:bg-zinc-800"
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(project.id)}
                      className="inline-flex flex-1 items-center justify-center rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2.5 text-sm font-medium text-red-300 transition-colors hover:bg-red-500/20"
                    >
                      <Trash2 className="mr-2 h-4 w-4" />
                      Delete
                    </button>
                  )}
                </div>

                <Link
                  to={`/candidate/projects/${project.id}`}
                  className="mt-3 inline-flex w-full items-center justify-center rounded-lg border border-brand-500/20 bg-brand-500/10 px-4 py-2.5 text-sm font-medium text-brand-300 transition-colors hover:bg-brand-500/20"
                >
                  {project.status === 'ANALYZED' ? 'Open analysis from project details' : 'Analysis starts from project details'}
                </Link>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
