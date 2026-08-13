import React from 'react';
import { BrowserRouter, Routes, Route, Navigate, useParams } from 'react-router-dom';
import Landing from './pages/Landing';
import Login from './pages/Login';
import VerifyEmail from './pages/VerifyEmail';
import Dashboard from './pages/hr/Dashboard';
import CreateJob from './pages/hr/CreateJob';
import Leaderboard from './pages/hr/Leaderboard';
import AgentChat from './pages/hr/AgentChat';
import HrAuth from './pages/hr/HrAuth';
import HRJobs from './pages/hr/HRJobs';
import HRJobDetails from './pages/hr/HRJobDetails';
import HRJobForm from './pages/hr/HRJobForm';
import HRApplicants from './pages/hr/HRApplicants';
import HRPipeline from './pages/hr/HRPipeline';
import HRCandidateProfile from './pages/hr/HRCandidateProfile';
import HRCandidateComparison from './pages/hr/HRCandidateComparison';
import HRInterviews from './pages/hr/HRInterviews';
import HRMessages from './pages/hr/HRMessages';
import HRAnalytics from './pages/hr/HRAnalytics';
import HRAIMentor from './pages/hr/HRAIMentor';
import HROffers from './pages/hr/HROffers';
import HRSettings from './pages/hr/HRSettings';
import Selection from './pages/candidate/Selection';
import ApplyJob from './pages/candidate/ApplyJob';
import Playground from './pages/candidate/Playground';
import CandidateSettings from './pages/candidate/CandidateSettings';
import CandidateApplications from './pages/candidate/CandidateApplications';
import CandidateApplicationDetails from './pages/candidate/CandidateApplicationDetails';
import CandidateNotifications from './pages/candidate/CandidateNotifications';
import CandidateMessages from './pages/candidate/CandidateMessages';
import CandidateOffers from './pages/candidate/CandidateOffers';
import CandidateOfferDetails from './pages/candidate/CandidateOfferDetails';
import MyProjects from './pages/candidate/MyProjects';
import ProjectDetails from './pages/candidate/ProjectDetails';
import ProjectSelectionPage from './pages/candidate/ProjectSelectionPage';
import ProjectArchitecture from './pages/candidate/ProjectArchitecture';
import CodebaseSearch from './pages/candidate/CodebaseSearch';
import ProjectInterviewQuestions from './pages/candidate/ProjectInterviewQuestions';
import ResumeProjectOptimizer from './pages/candidate/ResumeProjectOptimizer';
import ProjectUnderstanding from './pages/candidate/ProjectUnderstanding';
import ProjectLearning from './pages/candidate/ProjectLearning';
import ProjectMentor from './pages/candidate/ProjectMentor';
import ProjectInterviewSetup from './pages/candidate/ProjectInterviewSetup';
import ProjectInterviewSession from './pages/candidate/ProjectInterviewSession';
import ProjectInterviewHistory from './pages/candidate/ProjectInterviewHistory';
import GeneralInterviewSetup from './pages/candidate/GeneralInterviewSetup';
import GeneralInterviewSession from './pages/candidate/GeneralInterviewSession';
import GeneralInterviewHistory from './pages/candidate/GeneralInterviewHistory';
import InterviewPerformance from './pages/candidate/InterviewPerformance';
import { useAuth } from './context/useAuth';
import { CandidatePortalProvider } from './context/CandidatePortalContext';

// Simple Protected Route wrapper
const ProtectedRoute = ({ children, requireRole }) => {
  const { loading, isAuthenticated, user } = useAuth();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-zinc-400">
        Loading...
      </div>
    );
  }

  if (!isAuthenticated) return <Navigate to={requireRole === 'hr' ? '/hr/login' : '/login'} replace />;
  if (user?.email && (user?.signup_status === 'pending_verification' || user?.email_verified === false)) {
    return <Navigate to="/verify-email" replace state={{ email: user?.email, returnTo: requireRole === 'hr' ? '/hr' : '/candidate/settings?onboarding=1&section=profile' }} />;
  }
  if (requireRole === 'hr' && user?.role === 'candidate') return <Navigate to="/hr/login" replace />;
  if (requireRole && user?.role !== requireRole && !(requireRole === 'hr' && user?.role === 'admin')) {
    return <Navigate to="/login" replace />;
  }
  
  return children;
};

const CandidateRoute = ({ children }) => (
  <ProtectedRoute requireRole="candidate">
    <CandidatePortalProvider>{children}</CandidatePortalProvider>
  </ProtectedRoute>
);

function LegacyProjectMentorRedirect() {
  const { projectId } = useParams();
  return <Navigate to={`/candidate/mentor?mode=project${projectId ? `&projectId=${projectId}` : ''}`} replace />;
}

function App() {
  return (
    <BrowserRouter>
      <div className="min-h-screen bg-[#09090b] text-[#e4e4e7] font-sans">
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/login" element={<Login />} />
          <Route path="/verify-email" element={<VerifyEmail />} />
          <Route path="/hr/login" element={<HrAuth mode="login" />} />
          <Route path="/hr/signup" element={<HrAuth mode="signup" />} />
          
          {/* HR Routes (Protected) */}
          <Route path="/hr" element={<ProtectedRoute requireRole="hr"><Dashboard /></ProtectedRoute>} />
          <Route path="/hr/jobs" element={<ProtectedRoute requireRole="hr"><HRJobs /></ProtectedRoute>} />
          <Route path="/hr/jobs/new" element={<ProtectedRoute requireRole="hr"><HRJobForm /></ProtectedRoute>} />
          <Route path="/hr/jobs/:jobId" element={<ProtectedRoute requireRole="hr"><HRJobDetails /></ProtectedRoute>} />
          <Route path="/hr/jobs/:jobId/edit" element={<ProtectedRoute requireRole="hr"><HRJobForm /></ProtectedRoute>} />
          <Route path="/hr/applicants" element={<ProtectedRoute requireRole="hr"><HRApplicants /></ProtectedRoute>} />
          <Route path="/hr/pipeline" element={<ProtectedRoute requireRole="hr"><HRPipeline /></ProtectedRoute>} />
          <Route path="/hr/jobs/:jobId/pipeline" element={<ProtectedRoute requireRole="hr"><HRPipeline /></ProtectedRoute>} />
          <Route path="/hr/jobs/:jobId/candidates/:applicationId" element={<ProtectedRoute requireRole="hr"><HRCandidateProfile /></ProtectedRoute>} />
          <Route path="/hr/jobs/:jobId/compare" element={<ProtectedRoute requireRole="hr"><HRCandidateComparison /></ProtectedRoute>} />
          <Route path="/hr/compare" element={<ProtectedRoute requireRole="hr"><HRCandidateComparison /></ProtectedRoute>} />
          <Route path="/hr/interviews" element={<ProtectedRoute requireRole="hr"><HRInterviews /></ProtectedRoute>} />
          <Route path="/hr/messages" element={<ProtectedRoute requireRole="hr"><HRMessages /></ProtectedRoute>} />
          <Route path="/hr/templates" element={<ProtectedRoute requireRole="hr"><HRMessages /></ProtectedRoute>} />
          <Route path="/hr/analytics" element={<ProtectedRoute requireRole="hr"><HRAnalytics /></ProtectedRoute>} />
          <Route path="/hr/ai-mentor" element={<ProtectedRoute requireRole="hr"><HRAIMentor /></ProtectedRoute>} />
          <Route path="/hr/offers" element={<ProtectedRoute requireRole="hr"><HROffers /></ProtectedRoute>} />
          <Route path="/hr/settings" element={<ProtectedRoute requireRole="hr"><HRSettings /></ProtectedRoute>} />
          <Route path="/hr/jobs/legacy/new" element={<ProtectedRoute requireRole="hr"><CreateJob /></ProtectedRoute>} />
          <Route path="/hr/jobs/:jobId/leaderboard" element={<ProtectedRoute requireRole="hr"><Leaderboard /></ProtectedRoute>} />
          <Route path="/hr/chat/:candidateId/:jobId" element={<ProtectedRoute requireRole="hr"><AgentChat /></ProtectedRoute>} />
          
          {/* Candidate Routes */}
          <Route path="/candidate" element={<CandidateRoute><Selection /></CandidateRoute>} />
          <Route path="/candidate/apply" element={<CandidateRoute><ApplyJob /></CandidateRoute>} />
          <Route path="/candidate/applications" element={<CandidateRoute><CandidateApplications /></CandidateRoute>} />
          <Route path="/candidate/applications/:applicationId" element={<CandidateRoute><CandidateApplicationDetails /></CandidateRoute>} />
          <Route path="/candidate/notifications" element={<CandidateRoute><CandidateNotifications /></CandidateRoute>} />
          <Route path="/candidate/messages" element={<CandidateRoute><CandidateMessages /></CandidateRoute>} />
          <Route path="/candidate/offers" element={<CandidateRoute><CandidateOffers /></CandidateRoute>} />
          <Route path="/candidate/offers/:offerId" element={<CandidateRoute><CandidateOfferDetails /></CandidateRoute>} />
          <Route path="/candidate/playground" element={<CandidateRoute><Playground /></CandidateRoute>} />
          <Route path="/candidate/settings" element={<CandidateRoute><CandidateSettings /></CandidateRoute>} />
          <Route path="/candidate/projects" element={<CandidateRoute><MyProjects /></CandidateRoute>} />
          <Route path="/candidate/projects/understanding" element={<CandidateRoute><ProjectSelectionPage type="understanding" /></CandidateRoute>} />
          <Route path="/candidate/projects/architecture" element={<CandidateRoute><ProjectSelectionPage type="architecture" /></CandidateRoute>} />
          <Route path="/candidate/projects/codebase-search" element={<CandidateRoute><ProjectSelectionPage type="codebaseSearch" /></CandidateRoute>} />
          <Route path="/candidate/projects/interview-questions" element={<CandidateRoute><ProjectSelectionPage type="interviewQuestions" /></CandidateRoute>} />
          <Route path="/candidate/projects/resume-optimizer" element={<CandidateRoute><ProjectSelectionPage type="resumeOptimizer" /></CandidateRoute>} />
          <Route path="/candidate/mentor" element={<CandidateRoute><ProjectMentor /></CandidateRoute>} />
          <Route path="/candidate/projects/mentor" element={<CandidateRoute><LegacyProjectMentorRedirect /></CandidateRoute>} />
          <Route path="/candidate/projects/learning" element={<CandidateRoute><ProjectSelectionPage type="learning" /></CandidateRoute>} />
          <Route path="/candidate/projects/:projectId/interview" element={<CandidateRoute><ProjectInterviewSetup /></CandidateRoute>} />
          <Route path="/candidate/projects/:projectId/interviews" element={<CandidateRoute><ProjectInterviewHistory /></CandidateRoute>} />
          <Route path="/candidate/projects/:projectId/interviews/:sessionId" element={<CandidateRoute><ProjectInterviewSession /></CandidateRoute>} />
          <Route path="/candidate/projects/:projectId/mentor" element={<CandidateRoute><LegacyProjectMentorRedirect /></CandidateRoute>} />
          <Route path="/candidate/projects/:projectId/learn" element={<CandidateRoute><ProjectLearning /></CandidateRoute>} />
          <Route path="/candidate/projects/:projectId/learn/:lessonId" element={<CandidateRoute><ProjectLearning /></CandidateRoute>} />
          <Route path="/candidate/projects/:projectId/understanding" element={<CandidateRoute><ProjectUnderstanding /></CandidateRoute>} />
          <Route path="/candidate/projects/:projectId/architecture" element={<CandidateRoute><ProjectArchitecture /></CandidateRoute>} />
          <Route path="/candidate/projects/:projectId/codebase-search" element={<CandidateRoute><CodebaseSearch /></CandidateRoute>} />
          <Route path="/candidate/projects/:projectId/interview-questions" element={<CandidateRoute><ProjectInterviewQuestions /></CandidateRoute>} />
          <Route path="/candidate/projects/:projectId/resume-optimizer" element={<CandidateRoute><ResumeProjectOptimizer /></CandidateRoute>} />
          <Route path="/candidate/projects/:projectId" element={<CandidateRoute><ProjectDetails /></CandidateRoute>} />
          <Route path="/candidate/interviews/project" element={<CandidateRoute><ProjectSelectionPage type="interview" /></CandidateRoute>} />
          <Route path="/candidate/interviews/mock" element={<CandidateRoute><GeneralInterviewSetup /></CandidateRoute>} />
          <Route path="/candidate/interviews/mock/history" element={<CandidateRoute><GeneralInterviewHistory /></CandidateRoute>} />
          <Route path="/candidate/interviews/mock/:sessionId" element={<CandidateRoute><GeneralInterviewSession /></CandidateRoute>} />
          <Route path="/candidate/interviews/performance" element={<CandidateRoute><InterviewPerformance /></CandidateRoute>} />
        </Routes>
      </div>
    </BrowserRouter>
  );
}

export default App;
