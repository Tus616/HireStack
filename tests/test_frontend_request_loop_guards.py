import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read_frontend(relative_path: str) -> str:
    return (ROOT / "frontend" / "src" / relative_path).read_text(encoding="utf-8")


class FrontendRequestLoopGuardTests(unittest.TestCase):
    def test_project_details_does_not_use_unbounded_interval_polling(self):
        source = read_frontend("pages/candidate/ProjectDetails.jsx")
        self.assertNotIn("setInterval", source)
        self.assertIn("setTimeout(poll, 2500)", source)
        self.assertIn("clearAnalysisPoll", source)

    def test_analysis_missing_is_normal_and_stops_polling(self):
        source = read_frontend("pages/candidate/ProjectDetails.jsx")
        self.assertIn("ANALYSIS_NOT_GENERATED", source)
        self.assertIn("setAnalysis(null)", source)
        self.assertIn("if (!next || ['FAILED', 'COMPLETED', 'COMPLETED_WITHOUT_AI'].includes(next.status))", source)
        self.assertIn("clearAnalysisPoll();", source)

    def test_analysis_polling_only_starts_for_pollable_statuses(self):
        source = read_frontend("pages/candidate/ProjectDetails.jsx")
        self.assertIn("['QUEUED', 'ANALYZING', 'IN_PROGRESS'].includes(analysisStatus)", source)
        self.assertIn("pollInFlightRef", source)

    def test_running_analysis_does_not_show_ready_next_phase(self):
        source = read_frontend("pages/candidate/ProjectDetails.jsx")
        self.assertIn("analysisRunning ? 'Analysis in Progress' : analysisUsable ? 'Ready for the Next Phase'", source)
        self.assertIn("analysisElapsedMinutes >= 2", source)

    def test_project_details_cleans_polling_on_unmount_or_project_change(self):
        source = read_frontend("pages/candidate/ProjectDetails.jsx")
        self.assertIn("return () => {", source)
        self.assertIn("cancelled = true", source)
        self.assertIn("clearAnalysisPoll();", source)

    def test_learning_missing_is_normal_and_load_does_not_generate(self):
        source = read_frontend("pages/candidate/ProjectLearning.jsx")
        start = source.index("const load = useCallback")
        end = source.index("useEffect(() =>", start)
        load_body = source[start:end]
        self.assertIn("LEARNING_NOT_GENERATED", load_body)
        self.assertNotIn("generateLearningPath", load_body)

    def test_learning_generation_has_inflight_guard(self):
        source = read_frontend("pages/candidate/ProjectLearning.jsx")
        self.assertIn("generatingRef", source)
        self.assertIn("if (generatingRef.current) return;", source)
        self.assertIn("disabled={generating}", source)

    def test_api_helper_dedupes_strict_mode_gets_and_posts(self):
        source = read_frontend("lib/candidateProjectsApi.js")
        self.assertIn("const inflight = new Map()", source)
        self.assertIn("GET:analysis:", source)
        self.assertIn("GET:learning:", source)
        self.assertIn("POST:learning:", source)
        self.assertIn("POST:analysis:", source)

    def test_api_helper_normalizes_database_503_message(self):
        source = read_frontend("lib/api.js")
        self.assertIn("error.response?.status === 503", source)
        self.assertIn("DATABASE_UNAVAILABLE", source)
        self.assertIn("Database temporarily unavailable", source)

    def test_general_mock_interview_uses_single_mode_aware_page(self):
        app = read_frontend("App.jsx")
        setup = read_frontend("pages/candidate/GeneralInterviewSetup.jsx")
        session = read_frontend("pages/candidate/GeneralInterviewSession.jsx")
        self.assertIn('path="/candidate/interviews/mock"', app)
        self.assertNotIn('path="/candidate/interviews/mock/voice"', app)
        self.assertIn("interviewModes", setup)
        self.assertIn("TEXT", setup)
        self.assertIn("VOICE", setup)
        self.assertIn("VIDEO", setup)
        self.assertIn("navigator.mediaDevices.getUserMedia", session)
        self.assertIn("new MediaRecorder", session)
        self.assertIn("Corrected transcript", session)
        self.assertIn("transcribeGeneralInterviewMedia", session)

    def test_general_mock_interview_media_safety_copy_is_present(self):
        session = read_frontend("pages/candidate/GeneralInterviewSession.jsx")
        self.assertIn("The evaluation uses this transcript", session)
        self.assertIn("protected traits", session)
        self.assertIn("hiring verdicts", session)

    def test_ai_mentor_general_and_project_modes_are_isolated(self):
        mentor = read_frontend("pages/candidate/ProjectMentor.jsx")
        app = read_frontend("App.jsx")
        components = read_frontend("components/candidate/CandidatePortalComponents.jsx")

        self.assertIn("AI Mentor", components)
        self.assertNotIn("AI Project Mentor", components)
        self.assertIn('path="/candidate/mentor"', app)
        self.assertIn("LegacyProjectMentorRedirect", app)
        self.assertIn("General Chat", mentor)
        self.assertIn("Project Mentor", mentor)
        self.assertIn("getGeneralMentorConversations", mentor)
        self.assertIn("getProjectMentorConversations", mentor)
        self.assertIn("No project required", mentor)
        self.assertIn("Select project", mentor)
        self.assertIn("candidate_ai_mentor_project_id", mentor)

    def test_login_signup_and_onboarding_redirect_guards(self):
        login = read_frontend("pages/Login.jsx")
        app = read_frontend("App.jsx")
        hr_auth = read_frontend("pages/hr/HrAuth.jsx")
        settings = read_frontend("pages/candidate/CandidateSettings.jsx")
        auth_context = read_frontend("context/AuthContext.jsx")
        settings_api = read_frontend("lib/candidateSettingsApi.js")
        portal = read_frontend("context/CandidatePortalContext.jsx")

        self.assertIn("mode === 'register'", login)
        self.assertIn("navigate('/candidate/settings?onboarding=1&section=profile')", login)
        self.assertIn("navigate('/candidate')", login)
        self.assertIn("Continue with Google", login)
        self.assertIn("loginWithGoogle", auth_context)
        self.assertIn("GoogleAuthProvider", auth_context)
        self.assertIn('path="/hr/login"', app)
        self.assertIn('path="/hr/signup"', app)
        self.assertIn("Login to HireStack", hr_auth)
        self.assertIn("Create Your HireStack Recruiter Account", hr_auth)
        self.assertIn("Login as Recruiter", hr_auth)
        self.assertIn("This account is not registered as an HR account. Please use Candidate Login or create an HR account.", hr_auth)
        self.assertIn("Incorrect email or password. Please use the correct credentials.", hr_auth)
        self.assertIn("refreshAppUser", hr_auth)
        self.assertIn("Complete your profile to get started", settings)
        self.assertIn("Save and Continue", settings)
        self.assertIn("Skip optional fields", settings)
        self.assertIn("Complete Profile", settings)
        self.assertIn("refreshAppUser", auth_context)
        self.assertIn("View Resume", settings)
        self.assertIn("Download", settings)
        self.assertIn("window.open(url, '_blank'", settings)
        self.assertIn("URL.revokeObjectURL", settings)
        self.assertIn("responseType: 'blob'", settings_api)
        self.assertIn("/candidate/settings/resume/view", settings_api)
        self.assertIn("/candidate/settings/resume/download", settings_api)
        self.assertIn("/candidate/settings/profile-picture/view", settings_api)
        self.assertIn("getCandidateProfilePictureBlob", portal)

    def test_header_profile_and_theme_state_are_shared(self):
        menu = read_frontend("components/AuthUserMenu.jsx")
        nav = read_frontend("components/candidate/CandidatePortalComponents.jsx")
        provider = read_frontend("context/CandidatePortalContext.jsx")
        theme = read_frontend("lib/candidateTheme.js")
        main = read_frontend("main.jsx")

        self.assertIn("candidateName", menu)
        self.assertIn("candidateEmail", menu)
        self.assertNotIn("uid", menu.lower())
        self.assertIn("toggleHeaderTheme", nav)
        self.assertIn("Switch to light mode", nav)
        self.assertIn("Switch to dark mode", nav)
        self.assertIn("applyCandidateTheme", provider)
        self.assertIn("localStorage.setItem(STORAGE_THEME", theme)
        self.assertIn("applyCandidateTheme()", main)

    def test_hirestack_branding_metadata_and_navigation_are_present(self):
        index = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        manifest = (ROOT / "frontend" / "public" / "site.webmanifest").read_text(encoding="utf-8")
        candidate_nav = read_frontend("components/candidate/CandidatePortalComponents.jsx")
        hr_nav = read_frontend("components/hr/HRShell.jsx")
        login = read_frontend("pages/Login.jsx")
        hr_auth = read_frontend("pages/hr/HrAuth.jsx")
        landing = read_frontend("pages/Landing.jsx")
        theme = read_frontend("lib/candidateTheme.js")

        self.assertIn("HireStack — AI Mentor and Recruitment Platform", index)
        self.assertIn("/favicon.svg", index)
        self.assertIn("/site.webmanifest", index)
        self.assertIn('"name": "HireStack"', manifest)
        self.assertIn('"short_name": "HireStack"', manifest)
        self.assertIn("HireStack Candidate", candidate_nav)
        self.assertIn("HireStack Recruiter", hr_nav)
        self.assertIn("BrandLogo", login)
        self.assertIn("BrandLogo", hr_auth)
        self.assertIn("Learn Better. Prove Skills. Hire Smarter.", landing)
        self.assertIn("redrob_theme_preference", theme)

    def test_guided_learning_layout_is_bounded(self):
        learning = read_frontend("pages/candidate/ProjectLearning.jsx")
        components = read_frontend("components/candidate/learning/LearningComponents.jsx")
        styles = read_frontend("index.css")

        self.assertIn("guided-learning-page", learning)
        self.assertIn("candidate-fixed-workspace", learning)
        self.assertIn("guided-learning-workspace", learning)
        self.assertIn("candidate_guided_learning_panel_widths", learning)
        self.assertIn("guided-learning-scroll-panel", learning)
        self.assertIn("min-w-0 overflow-hidden", components)
        self.assertIn("break-words", components)
        self.assertIn("overflow-x-auto", components)
        self.assertIn(".guided-learning-workspace", styles)

    def test_voice_video_spoken_interviewer_controls(self):
        setup = read_frontend("pages/candidate/GeneralInterviewSetup.jsx")
        session = read_frontend("pages/candidate/GeneralInterviewSession.jsx")

        self.assertIn("speech_rate", setup)
        self.assertIn("speech_pitch", setup)
        self.assertIn("speech_volume", setup)
        self.assertIn("voice_name", setup)
        self.assertIn("item.id === 'TEXT' ? current.auto_read_questions : true", setup)
        self.assertIn("window.speechSynthesis.cancel()", session)
        self.assertIn("new SpeechSynthesisUtterance(questionText)", session)
        self.assertIn("Pause", session)
        self.assertIn("Resume", session)
        self.assertIn("Replay", session)
        self.assertIn("speechUnlocked", session)
        self.assertIn("Interviewer is speaking", session)


if __name__ == "__main__":
    unittest.main()
