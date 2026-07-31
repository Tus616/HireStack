import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read_frontend(relative_path: str) -> str:
    return (ROOT / "frontend" / "src" / relative_path).read_text(encoding="utf-8")


class CandidateUILayoutGuardTests(unittest.TestCase):
    def test_candidate_shell_tracks_expanded_and_collapsed_widths(self):
        components = read_frontend("components/candidate/CandidatePortalComponents.jsx")
        styles = read_frontend("index.css")

        self.assertIn("candidate-shell-expanded", components)
        self.assertIn("candidate-shell-collapsed", components)
        self.assertIn("body:has(.candidate-shell-expanded)", styles)
        self.assertIn("body:has(.candidate-shell-collapsed)", styles)
        self.assertIn("width: calc(100vw - 18rem)", styles)
        self.assertIn("width: calc(100vw - 5.5rem)", styles)
        self.assertIn("lg:w-[5.5rem]", components)
        self.assertIn("lg:left-[5.5rem]", components)

    def test_sidebar_footer_logout_is_absent_and_top_profile_menu_remains(self):
        components = read_frontend("components/candidate/CandidatePortalComponents.jsx")
        menu = read_frontend("components/AuthUserMenu.jsx")

        self.assertNotIn("Signed in</p>", components)
        self.assertNotIn("AuthUserMenu compact={collapsed}", components)
        self.assertIn("role=\"menuitem\"", menu)
        self.assertIn("Logout", menu)
        self.assertIn("Open profile menu", menu)
        self.assertIn("Settings", menu)
        self.assertIn("to=\"/candidate/settings\"", menu)

    def test_collapsed_sidebar_icons_do_not_render_labels(self):
        components = read_frontend("components/candidate/CandidatePortalComponents.jsx")

        self.assertIn("title={collapsed ? label : undefined}", components)
        self.assertIn("{!collapsed && <span className=\"truncate\">{label}</span>}", components)
        self.assertIn("justify-center px-2", components)
        self.assertIn("key: 'settings'", components)

    def test_sidebar_uses_ordered_active_route_matcher(self):
        components = read_frontend("components/candidate/CandidatePortalComponents.jsx")

        self.assertIn("function getCandidateActiveNavKey", components)
        self.assertIn("const routeMatchers = [", components)
        self.assertLess(components.index("['understanding', /^\\/candidate\\/projects\\/understanding"), components.index("['projects', /^\\/candidate\\/projects\\/?$/"))
        self.assertIn("activeNavKey === key", components)
        self.assertIn("aria-current={isActive ? 'page' : undefined}", components)

    def test_sidebar_active_route_mappings_are_complete(self):
        components = read_frontend("components/candidate/CandidatePortalComponents.jsx")

        expected_patterns = [
            "['dashboard', /^\\/candidate\\/?$/]",
            "['projects', /^\\/candidate\\/projects\\/?$/]",
            "['projects', /^\\/candidate\\/projects\\/[^/]+\\/?$/]",
            "['architecture', /^\\/candidate\\/projects\\/architecture\\/?$/]",
            "['architecture', /^\\/candidate\\/projects\\/[^/]+\\/architecture\\/?$/]",
            "['codebaseSearch', /^\\/candidate\\/projects\\/codebase-search\\/?$/]",
            "['codebaseSearch', /^\\/candidate\\/projects\\/[^/]+\\/codebase-search\\/?$/]",
            "['interviewQuestions', /^\\/candidate\\/projects\\/interview-questions\\/?$/]",
            "['interviewQuestions', /^\\/candidate\\/projects\\/[^/]+\\/interview-questions\\/?$/]",
            "['resumeOptimizer', /^\\/candidate\\/projects\\/resume-optimizer\\/?$/]",
            "['resumeOptimizer', /^\\/candidate\\/projects\\/[^/]+\\/resume-optimizer\\/?$/]",
            "['understanding', /^\\/candidate\\/projects\\/understanding\\/?$/]",
            "['understanding', /^\\/candidate\\/projects\\/[^/]+\\/understanding\\/?$/]",
            "['learning', /^\\/candidate\\/projects\\/learning\\/?$/]",
            "['learning', /^\\/candidate\\/projects\\/[^/]+\\/learn(?:\\/[^/]+)?\\/?$/]",
            "['mentor', /^\\/candidate\\/mentor\\/?$/]",
            "['mentor', /^\\/candidate\\/projects\\/mentor\\/?$/]",
            "['mentor', /^\\/candidate\\/projects\\/[^/]+\\/mentor\\/?$/]",
            "['projectInterview', /^\\/candidate\\/interviews\\/project\\/?$/]",
            "['projectInterview', /^\\/candidate\\/projects\\/[^/]+\\/interviews(?:\\/[^/]+)?\\/?$/]",
            "['mockInterview', /^\\/candidate\\/interviews\\/mock(?:\\/history|\\/[^/]+)?\\/?$/]",
            "['performance', /^\\/candidate\\/interviews\\/performance\\/?$/]",
            "['apply', /^\\/candidate\\/apply\\/?$/]",
            "['playground', /^\\/candidate\\/playground\\/?$/]",
            "['settings', /^\\/candidate\\/settings\\/?$/]",
        ]
        for pattern in expected_patterns:
            self.assertIn(pattern, components)

    def test_generic_project_dependent_routes_render_selector(self):
        app = read_frontend("App.jsx")

        self.assertIn('path="/candidate/projects/understanding" element={<CandidateRoute><ProjectSelectionPage type="understanding" /></CandidateRoute>}', app)
        self.assertIn('path="/candidate/projects/architecture" element={<CandidateRoute><ProjectSelectionPage type="architecture" /></CandidateRoute>}', app)
        self.assertIn('path="/candidate/projects/codebase-search" element={<CandidateRoute><ProjectSelectionPage type="codebaseSearch" /></CandidateRoute>}', app)
        self.assertIn('path="/candidate/projects/interview-questions" element={<CandidateRoute><ProjectSelectionPage type="interviewQuestions" /></CandidateRoute>}', app)
        self.assertIn('path="/candidate/projects/resume-optimizer" element={<CandidateRoute><ProjectSelectionPage type="resumeOptimizer" /></CandidateRoute>}', app)
        self.assertIn('path="/candidate/projects/learning" element={<CandidateRoute><ProjectSelectionPage type="learning" /></CandidateRoute>}', app)
        self.assertIn('path="/candidate/mentor" element={<CandidateRoute><ProjectMentor /></CandidateRoute>}', app)
        self.assertIn('path="/candidate/projects/mentor" element={<CandidateRoute><LegacyProjectMentorRedirect /></CandidateRoute>}', app)
        self.assertIn('path="/candidate/interviews/project" element={<CandidateRoute><ProjectSelectionPage type="interview" /></CandidateRoute>}', app)
        self.assertNotIn('<Navigate to="/candidate/projects" replace />', app)
        self.assertIn('path="/candidate/settings" element={<CandidateRoute><CandidateSettings /></CandidateRoute>}', app)
        self.assertIn('path="/candidate/projects/:projectId/architecture" element={<CandidateRoute><ProjectArchitecture /></CandidateRoute>}', app)
        self.assertIn('path="/candidate/projects/:projectId/codebase-search" element={<CandidateRoute><CodebaseSearch /></CandidateRoute>}', app)
        self.assertIn('path="/candidate/projects/:projectId/interview-questions" element={<CandidateRoute><ProjectInterviewQuestions /></CandidateRoute>}', app)
        self.assertIn('path="/candidate/projects/:projectId/resume-optimizer" element={<CandidateRoute><ResumeProjectOptimizer /></CandidateRoute>}', app)

    def test_project_selector_destinations_and_empty_state(self):
        source = read_frontend("pages/candidate/ProjectSelectionPage.jsx")

        self.assertIn("No projects available", source)
        self.assertIn("Go to My Projects", source)
        self.assertIn("`/candidate/projects/${projectId}/understanding`", source)
        self.assertIn("`/candidate/projects/${projectId}/architecture`", source)
        self.assertIn("`/candidate/projects/${projectId}/codebase-search`", source)
        self.assertIn("`/candidate/projects/${projectId}/interview-questions`", source)
        self.assertIn("`/candidate/projects/${projectId}/resume-optimizer`", source)
        self.assertIn("`/candidate/projects/${projectId}/learn`", source)
        self.assertIn("`/candidate/mentor?mode=project&projectId=${projectId}`", source)
        self.assertIn("`/candidate/projects/${projectId}/interview`", source)
        self.assertIn("Complete Analysis First", source)
        self.assertIn("listCandidateProjects", source)

    def test_invalid_project_routes_offer_safe_fallbacks(self):
        details = read_frontend("pages/candidate/ProjectDetails.jsx")
        understanding = read_frontend("pages/candidate/ProjectUnderstanding.jsx")
        learning = read_frontend("pages/candidate/ProjectLearning.jsx")

        self.assertIn("Choose Another Project", details)
        self.assertIn("Choose Another Project", understanding)
        self.assertIn("Choose Another Project", learning)

    def test_project_mentor_uses_bounded_chat_workspace(self):
        source = read_frontend("pages/candidate/ProjectMentor.jsx")

        self.assertIn("candidate-ai-mentor-page", source)
        self.assertIn("candidate-scrollable-workspace", source)
        self.assertIn("General Chat", source)
        self.assertIn("Project Mentor", source)
        self.assertIn("listCandidateProjects", source)
        self.assertIn("getGeneralMentorConversations", source)
        self.assertIn("ResizablePanelGroup", source)
        self.assertIn("candidate_ai_mentor_panel_widths", source)
        self.assertIn("flex-1 gap-3 overflow-hidden", source)
        self.assertIn("hidden h-full min-h-0 flex-col overflow-hidden", source)
        self.assertIn("flex h-full min-h-0 min-w-0 flex-col overflow-hidden", source)
        self.assertIn("min-h-0 flex-1 overflow-y-auto", source)
        self.assertIn("shrink-0 border-t", source)
        self.assertIn("lg:hidden", source)
        self.assertIn("sendingRef", source)

    def test_project_mentor_empty_state_and_scroll_are_not_locked(self):
        source = read_frontend("pages/candidate/ProjectMentor.jsx")

        self.assertIn("candidate-scrollable-workspace", source)
        self.assertIn("relative min-h-0 flex-1 overflow-y-auto px-4 py-5", source)
        self.assertIn("flex flex-col items-start justify-start", source)
        self.assertIn("StatusBadge status=\"Available\"", source)
        self.assertNotIn("flex min-h-full flex-col justify-center", source)
        self.assertNotIn("overscroll-contain px-4 py-5", source)
        self.assertIn("mt-3 shrink-0 border-t", source)
        self.assertIn("shrink-0 border-t border-zinc-800", source)

    def test_project_mentor_does_not_render_extra_desktop_column(self):
        source = read_frontend("pages/candidate/ProjectMentor.jsx")

        self.assertIn("lg:grid-cols-[280px_minmax(0,1fr)]", source)
        self.assertNotIn("lg:col-start-1", source)
        self.assertNotIn("grid-rows-[auto_minmax(0,1fr)_auto]", source)

    def test_project_tree_has_bounded_searchable_scroll_panel(self):
        source = read_frontend("pages/candidate/ProjectUnderstanding.jsx")

        self.assertIn("Expand all", source)
        self.assertIn("Collapse all", source)
        self.assertIn("max-h-[60vh]", source)
        self.assertIn("overflow-auto", source)
        self.assertIn("highlightLabel", source)
        self.assertIn("truncate", source)

    def test_project_understanding_uses_bounded_resizable_workspace(self):
        source = read_frontend("pages/candidate/ProjectUnderstanding.jsx")

        self.assertIn("project-understanding-page", source)
        self.assertIn("candidate-fixed-workspace", source)
        self.assertIn("ResizablePanelGroup", source)
        self.assertIn("candidate_project_understanding_panel_widths", source)
        self.assertIn("min-h-0 flex-1 gap-3 overflow-hidden", source)
        self.assertIn("min-h-0 min-w-0 space-y-3 overflow-y-auto", source)
        self.assertIn("min-h-0 min-w-0 space-y-5 overflow-y-auto", source)
        self.assertIn("min-h-0 min-w-0 space-y-4 overflow-y-auto", source)
        self.assertIn("max-h-[44vh] list-disc space-y-2 overflow-y-auto", source)
        self.assertIn("{ default: 320, min: 260, max: 430 }", source)
        self.assertIn("{ default: 680, min: 480, fluid: true }", source)
        self.assertIn("{ default: 300, min: 280, max: 440 }", source)

    def test_architecture_page_has_bounded_interactive_canvas(self):
        source = read_frontend("pages/candidate/ProjectArchitecture.jsx")

        self.assertIn("architecture-diagram-page", source)
        self.assertIn("candidate-scrollable-workspace", source)
        self.assertIn("ResizablePanelGroup", source)
        self.assertIn("candidate_architecture_panel_widths", source)
        self.assertIn("min-h-[640px] flex-1 gap-3 overflow-hidden", source)
        self.assertIn("architecture-graph-canvas min-h-[560px] flex-1 overflow-auto", source)
        self.assertIn("glass-card h-full min-h-0 min-w-0 overflow-y-auto", source)
        self.assertIn("architecture-diagram-tabs", source)
        self.assertIn("architecture-diagram-tab", source)
        self.assertIn("ZoomIn", source)
        self.assertIn("ZoomOut", source)
        self.assertIn("Search nodes", source)
        self.assertIn("Node Details", source)
        self.assertIn("Generate Architecture", source)
        self.assertIn("Complete Project Analysis First", source)

    def test_architecture_graph_canvas_uses_padded_bounds_and_live_fit(self):
        source = read_frontend("pages/candidate/ProjectArchitecture.jsx")
        styles = read_frontend("index.css")

        self.assertIn("const NODE_WIDTH = 190", source)
        self.assertIn("const NODE_HEIGHT = 86", source)
        self.assertIn("const GRAPH_PADDING = 96", source)
        self.assertIn("function graphBounds(nodes, edges = [])", source)
        self.assertIn("node.x + NODE_WIDTH", source)
        self.assertIn("node.y + NODE_HEIGHT", source)
        self.assertIn("ResizeObserver", source)
        self.assertIn("fitFullGraph", source)
        self.assertIn("canvas.clientWidth", source)
        self.assertIn("canvas.clientHeight", source)
        self.assertIn("graphSurfaceWidth", source)
        self.assertIn("graphSurfaceHeight", source)
        self.assertIn("viewBox={graphViewBox}", source)
        self.assertNotIn("minWidth: '900px'", source)
        self.assertIn("onPointerMove", source)
        self.assertIn("scrollLeft", source)
        self.assertIn(".architecture-graph-canvas", styles)
        self.assertIn("scrollbar-gutter: stable both-edges", styles)
        self.assertIn(".architecture-graph-svg", styles)
        self.assertIn("overflow: visible", styles)

    def test_architecture_node_child_exploration_uses_stored_edges(self):
        source = read_frontend("pages/candidate/ProjectArchitecture.jsx")

        self.assertIn("outgoingEdges", source)
        self.assertIn("edge.source === selectedNode.id", source)
        self.assertIn("directChildNodes", source)
        self.assertIn("selectedRelatedIds", source)
        self.assertIn("Show children", source)
        self.assertIn("Collapse branch", source)
        self.assertIn("Show full graph", source)
        self.assertIn("Focus selected node", source)
        self.assertIn("No directly connected child nodes were detected.", source)
        self.assertNotIn("fake", source.lower())

    def test_resizable_panel_group_has_bounded_accessible_dividers(self):
        source = read_frontend("components/candidate/ResizablePanelGroup.jsx")
        styles = read_frontend("index.css")

        self.assertIn("clamp(", source)
        self.assertIn("localStorage.setItem(storageKey", source)
        self.assertIn("onPointerDown", source)
        self.assertIn("pointermove", source)
        self.assertIn("pointerup", source)
        self.assertIn("pointercancel", source)
        self.assertIn("blur", source)
        self.assertIn("dragCleanupRef", source)
        self.assertIn("document.body.classList.remove('is-resizing-panels')", source)
        self.assertIn("onDoubleClick={reset}", source)
        self.assertIn("ArrowLeft", source)
        self.assertIn("ArrowRight", source)
        self.assertIn("aria-label=\"Resize section\"", source)
        self.assertIn("cursor: col-resize", styles)
        self.assertIn(".is-resizing-panels", styles)

    def test_shared_fixed_workspace_height_and_scrollbar_rules_exist(self):
        styles = read_frontend("index.css")

        self.assertIn("--candidate-workspace-extra-height: 100px", styles)
        self.assertIn("--candidate-fixed-workspace-height", styles)
        self.assertIn(".candidate-fixed-workspace", styles)
        self.assertIn(".candidate-scrollable-workspace", styles)
        self.assertIn("overflow-y: auto", styles)
        self.assertIn("scrollbar-color", styles)
        self.assertIn("*::-webkit-scrollbar", styles)
        self.assertNotIn("scrollbar-width: none", styles)

    def test_architecture_tabs_are_non_overlapping_horizontal_scroller(self):
        styles = read_frontend("index.css")

        self.assertIn(".architecture-diagram-tabs", styles)
        self.assertIn("gap: 12px", styles)
        self.assertIn("overflow-x: auto", styles)
        self.assertIn("overflow-y: hidden", styles)
        self.assertIn("scroll-behavior: smooth", styles)
        self.assertIn("padding: 0 0 12px", styles)
        self.assertIn(".architecture-diagram-tab", styles)
        self.assertIn("flex: 0 0 auto", styles)
        self.assertIn("white-space: nowrap", styles)
        self.assertIn("min-height: 40px", styles)

    def test_codebase_search_uses_bounded_chat_workspace_and_request_guard(self):
        source = read_frontend("pages/candidate/CodebaseSearch.jsx")
        api = read_frontend("lib/codebaseSearchApi.js")

        self.assertIn("h-[calc(100vh-1rem)]", source)
        self.assertIn("lg:grid-cols-[260px_minmax(0,1fr)]", source)
        self.assertIn("flex min-h-0 min-w-0 flex-col overflow-hidden", source)
        self.assertIn("min-h-0 flex-1 overflow-y-auto", source)
        self.assertIn("sendingRef", source)
        self.assertIn("if (!trimmed || sendingRef.current) return", source)
        self.assertIn("Enter sends. Shift+Enter adds a line.", source)
        self.assertIn("Evidence used", source)
        self.assertIn("submitCodebaseSearchFeedback", source)
        self.assertIn("deleteCodebaseSearchConversation", source)
        self.assertIn("/codebase-search/history", api)

    def test_interview_questions_route_and_practice_guards_exist(self):
        source = read_frontend("pages/candidate/ProjectInterviewQuestions.jsx")
        api = read_frontend("lib/projectInterviewQuestionsApi.js")

        self.assertIn("Quick Project Revision", source)
        self.assertIn("Architecture Round", source)
        self.assertIn("Hard Follow-Up Round", source)
        self.assertIn("generatingRef", source)
        self.assertIn("submittingRef", source)
        self.assertIn("Model answer after submission", source)
        self.assertIn("EvidenceList", source)
        self.assertIn("max-h-[68vh]", source)
        self.assertIn("/interview-questions", api)
        self.assertIn("dedupe(`generate", api)
        self.assertIn("dedupe(`answer", api)

    def test_resume_project_optimizer_route_and_safety_guards_exist(self):
        source = read_frontend("pages/candidate/ResumeProjectOptimizer.jsx")
        api = read_frontend("lib/resumeProjectOptimizerApi.js")

        self.assertIn("Resume Project Optimizer", source)
        self.assertIn("Candidate Contribution", source)
        self.assertIn("Confirmed Metrics", source)
        self.assertIn("Copy to Resume Playground", source)
        self.assertIn("generatingRef", source)
        self.assertIn("candidate_confirmed", source)
        self.assertIn("Copy Full Section", source)
        self.assertIn("/resume-optimizer/generate", api)
        self.assertIn("dedupe(`resume-generate", api)

    def test_apply_job_uses_real_open_roles_contract_and_visible_states(self):
        source = read_frontend("pages/candidate/ApplyJob.jsx")
        api = read_frontend("lib/candidateJobsApi.js")
        styles = read_frontend("index.css")

        self.assertIn('className="candidate-page mx-auto"', source)
        self.assertNotIn('candidate-page max-w-3xl', source)
        self.assertIn("getCandidateOpenJobs", source)
        self.assertIn("submitCandidateApplication", source)
        self.assertIn("AbortController", source)
        self.assertIn("Loading open roles...", source)
        self.assertIn("No open roles are available right now.", source)
        self.assertIn("Retry", source)
        self.assertIn("candidate-job-select", source)
        self.assertIn("canSubmit", source)
        self.assertIn("selectedJob && file && !fileError", source)
        self.assertIn("Please upload a PDF smaller than 5MB.", source)
        self.assertIn("/api/v1/candidate/jobs", api)
        self.assertIn("/api/v1/recruitment/evaluate", api)
        self.assertIn("payload?.jobs", api)
        self.assertIn("payload?.items", api)
        self.assertIn("payload?.data", api)
        self.assertIn("formData.append('job_id', jobId)", api)
        self.assertIn(".candidate-job-select option", styles)
        self.assertIn("html.theme-light .candidate-job-select option", styles)

    def test_resume_playground_normalizes_scoring_result_without_zero_fallback(self):
        source = read_frontend("pages/candidate/Playground.jsx")
        helper = read_frontend("lib/resumeEvaluationResult.js")

        self.assertIn("normalizeResumeEvaluationResult(response.data)", source)
        self.assertIn("PLAYGROUND_REQUEST_TIMEOUT_MS", source)
        self.assertIn("AbortController", source)
        self.assertIn("abortRef.current?.abort()", source)
        self.assertIn("inFlightRef.current", source)
        self.assertIn("finally", source)
        self.assertIn("setLoading(false)", source)
        self.assertIn("Evaluation took too long. Please retry.", source)
        self.assertIn("Reading resume", source)
        self.assertIn("Matching against job description", source)
        self.assertIn("Generating score", source)
        self.assertIn("result.matchTier", source)
        self.assertIn("Math.round(result.score)", source)
        self.assertIn("result.feedback", source)
        self.assertNotIn("result.ranking?.final_score ? Math.round(result.ranking.final_score) : 0", source)
        self.assertNotIn("Workflow completed without generating score.", source)
        self.assertIn("data?.ranking?.final_score", helper)
        self.assertIn("data?.output", helper)
        self.assertIn("data?.result", helper)
        self.assertIn("current.data?.output", helper)
        self.assertIn("```", helper)
        self.assertIn("throw new Error", helper)


if __name__ == "__main__":
    unittest.main()
