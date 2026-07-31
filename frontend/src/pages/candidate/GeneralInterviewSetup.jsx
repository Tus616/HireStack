import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeft, BriefcaseBusiness, FileText, Loader2, MessageSquareText, Mic, Network, Sparkles, Type, Users, Video } from 'lucide-react';
import { CandidateNavigation, CandidatePageHeader, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { createGeneralInterview, createResumeInterview } from '../../lib/generalInterviewsApi';

const interviewTypes = [
  { id: 'TECHNICAL', title: 'Technical', icon: Sparkles, description: 'Concepts, implementation, debugging, APIs, databases, and design basics.' },
  { id: 'HR', title: 'HR', icon: BriefcaseBusiness, description: 'Motivation, strengths, goals, teamwork, and professional self-awareness.' },
  { id: 'BEHAVIOURAL', title: 'Behavioural', icon: Users, description: 'STAR-style scenarios for conflict, pressure, leadership, and ownership.' },
  { id: 'RESUME_BASED', title: 'Resume-Based', icon: FileText, description: 'Questions grounded only in the resume context you provide.' },
  { id: 'CORE_CS', title: 'Core CS', icon: Network, description: 'OS, DBMS, Networks, OOP, and DSA concepts as a verbal interview.' },
  { id: 'ROLE_SPECIFIC', title: 'Role-Specific', icon: MessageSquareText, description: 'Questions tailored to a selected target role and optional job description.' },
  { id: 'MIXED', title: 'Mixed', icon: Sparkles, description: 'A balanced blend of selected interview areas.' },
];

const roles = ['SOFTWARE_ENGINEER', 'FRONTEND_DEVELOPER', 'BACKEND_DEVELOPER', 'FULL_STACK_DEVELOPER', 'JAVA_DEVELOPER', 'PYTHON_DEVELOPER', 'DATA_ANALYST', 'MACHINE_LEARNING_ENGINEER', 'DEVOPS_ENGINEER', 'MOBILE_DEVELOPER'];
const difficulties = ['BEGINNER', 'INTERMEDIATE', 'ADVANCED'];
const styles = ['SUPPORTIVE', 'BALANCED', 'REALISTIC', 'CHALLENGING'];
const experienceLevels = ['FRESHER', 'INTERNSHIP', 'ENTRY_LEVEL', 'ONE_TO_THREE', 'THREE_TO_FIVE', 'FIVE_PLUS'];
const topicOptions = ['PROGRAMMING', 'APIS', 'DATABASES', 'WEB_DEVELOPMENT', 'FRONTEND', 'BACKEND', 'DEBUGGING', 'SYSTEM_DESIGN', 'OPERATING_SYSTEMS', 'DBMS', 'COMPUTER_NETWORKS', 'OOP', 'DSA', 'TEAMWORK', 'CONFLICT', 'LEADERSHIP', 'FAILURE', 'DEADLINE_PRESSURE', 'LEARNING', 'OWNERSHIP', 'COMMUNICATION', 'MOTIVATION', 'STRENGTHS', 'WEAKNESS', 'CAREER_GOALS', 'ROLE_FIT', 'TRADE_OFFS'];
const interviewModes = [
  { id: 'TEXT', title: 'Text', icon: Type, description: 'Type answers exactly like the current mock interview flow.' },
  { id: 'VOICE', title: 'Voice', icon: Mic, description: 'Record audio, review playback, then submit the corrected transcript.' },
  { id: 'VIDEO', title: 'Video', icon: Video, description: 'Record camera and mic, then submit a transcript for scoring.' },
];

function label(value) {
  return value.toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}

export default function GeneralInterviewSetup() {
  const navigate = useNavigate();
  const [config, setConfig] = useState({
    interview_type: 'TECHNICAL',
    role: 'SOFTWARE_ENGINEER',
    interview_mode: localStorage.getItem('candidate_default_mock_interview_mode') || 'TEXT',
    difficulty: 'INTERMEDIATE',
    style: 'BALANCED',
    question_count: 5,
    experience_level: 'FRESHER',
    topics: [],
    job_description: '',
    resume_text: '',
    auto_read_questions: localStorage.getItem('candidate_mock_auto_read') === 'true' || (localStorage.getItem('candidate_default_mock_interview_mode') || 'TEXT') !== 'TEXT',
    speech_rate: Number(localStorage.getItem('candidate_mock_speech_rate') || 1),
    speech_pitch: Number(localStorage.getItem('candidate_mock_speech_pitch') || 1),
    speech_volume: Number(localStorage.getItem('candidate_mock_speech_volume') || 1),
    voice_name: localStorage.getItem('candidate_mock_voice_name') || '',
    answer_time_limit_seconds: '',
    save_recording: false,
    transcript_language: localStorage.getItem('candidate_mock_transcript_language') || 'en-US',
    video_quality: 'AUTO',
  });
  const [deviceStatus, setDeviceStatus] = useState('');
  const [resumeFile, setResumeFile] = useState(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState('');

  const toggleTopic = (topic) => {
    setConfig((current) => ({
      ...current,
      topics: current.topics.includes(topic) ? current.topics.filter((item) => item !== topic) : [...current.topics, topic],
    }));
  };

  const start = async () => {
    setStarting(true);
    setError('');
    try {
      let session;
      if (config.interview_type === 'RESUME_BASED' && resumeFile) {
        const formData = new FormData();
        formData.append('file', resumeFile);
        formData.append('role', config.role);
        formData.append('difficulty', config.difficulty);
        formData.append('style', config.style);
        formData.append('interview_mode', config.interview_mode);
        formData.append('question_count', String(config.question_count));
        formData.append('experience_level', config.experience_level);
        formData.append('auto_read_questions', String(config.auto_read_questions));
        formData.append('speech_rate', String(config.speech_rate));
        formData.append('speech_pitch', String(config.speech_pitch));
        formData.append('speech_volume', String(config.speech_volume));
        if (config.voice_name) formData.append('voice_name', config.voice_name);
        formData.append('save_recording', String(config.save_recording));
        formData.append('transcript_language', config.transcript_language);
        formData.append('video_quality', config.video_quality);
        if (config.answer_time_limit_seconds) formData.append('answer_time_limit_seconds', String(config.answer_time_limit_seconds));
        if (config.job_description.trim()) formData.append('job_description', config.job_description.trim());
        session = await createResumeInterview(formData);
      } else {
        const payload = {
          ...config,
          answer_time_limit_seconds: config.answer_time_limit_seconds ? Number(config.answer_time_limit_seconds) : null,
          job_description: config.job_description.trim() || null,
          resume_text: config.resume_text.trim() || null,
        };
        session = await createGeneralInterview(payload);
      }
      navigate(`/candidate/interviews/mock/${session.id}`);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setStarting(false);
    }
  };

  const showTopics = ['TECHNICAL', 'CORE_CS', 'ROLE_SPECIFIC', 'MIXED'].includes(config.interview_type);
  const showResume = ['RESUME_BASED', 'MIXED'].includes(config.interview_type);
  const showJob = ['TECHNICAL', 'RESUME_BASED', 'ROLE_SPECIFIC', 'MIXED'].includes(config.interview_type);

  const testDevices = async () => {
    setDeviceStatus('Checking device access...');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: config.interview_mode === 'VIDEO' });
      stream.getTracks().forEach((track) => track.stop());
      setDeviceStatus(config.interview_mode === 'VIDEO' ? 'Camera and microphone are available.' : 'Microphone is available.');
    } catch {
      setDeviceStatus('Device permission was denied or no compatible device was found.');
    }
  };

  return (
    <div className="mx-auto max-w-6xl p-6">
      <CandidateNavigation />
      <div className="mb-5 flex flex-wrap gap-3">
        <Link to="/candidate" className="inline-flex items-center text-sm text-zinc-400 hover:text-white"><ArrowLeft className="mr-2 h-4 w-4" />Candidate Dashboard</Link>
        <Link to="/candidate/interviews/mock/history" className="inline-flex items-center text-sm text-zinc-400 hover:text-white">History</Link>
      </div>
      <CandidatePageHeader title="General Mock Interview" subtitle="Practise technical, HR, behavioural, resume-based, Core CS, role-specific, and mixed interviews." />
      {error && <div className="mb-5 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}

      <section className="mb-6 grid gap-3 md:grid-cols-3">
        {interviewModes.map((item) => {
          const Icon = item.icon;
          const selected = config.interview_mode === item.id;
          return (
            <button key={item.id} type="button" onClick={() => setConfig((current) => ({ ...current, interview_mode: item.id, auto_read_questions: item.id === 'TEXT' ? current.auto_read_questions : true }))} className={`glass-card p-4 text-left transition-colors ${selected ? 'border-brand-500/60 bg-brand-500/10' : 'hover:border-zinc-700'}`} aria-pressed={selected}>
              <Icon className="mb-3 h-5 w-5 text-brand-300" />
              <div className="flex items-center gap-2"><h2 className="font-semibold text-white">{item.title}</h2>{selected && <StatusBadge status="Mode" />}</div>
              <p className="mt-2 text-sm leading-5 text-zinc-400">{item.description}</p>
            </button>
          );
        })}
      </section>

      <section className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {interviewTypes.map((item) => {
          const Icon = item.icon;
          const selected = config.interview_type === item.id;
          return (
            <button key={item.id} type="button" onClick={() => setConfig((current) => ({ ...current, interview_type: item.id, topics: [] }))} className={`glass-card p-4 text-left transition-colors ${selected ? 'border-brand-500/60 bg-brand-500/10' : 'hover:border-zinc-700'}`}>
              <Icon className="mb-3 h-5 w-5 text-brand-300" />
              <div className="flex items-center gap-2"><h2 className="font-semibold text-white">{item.title}</h2>{selected && <StatusBadge status="Selected" />}</div>
              <p className="mt-2 text-sm leading-5 text-zinc-400">{item.description}</p>
            </button>
          );
        })}
      </section>

      <section className="mt-6 grid gap-6 lg:grid-cols-[1fr_360px]">
        <div className="glass-card p-6">
          <h2 className="text-xl font-semibold text-white">Configuration</h2>
          <div className="mt-5 grid gap-4 md:grid-cols-2">
            <label className="text-sm text-zinc-300">Role<select value={config.role} onChange={(e) => setConfig({ ...config, role: e.target.value })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100">{roles.map((item) => <option key={item} value={item}>{label(item)}</option>)}</select></label>
            <label className="text-sm text-zinc-300">Difficulty<select value={config.difficulty} onChange={(e) => setConfig({ ...config, difficulty: e.target.value })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100">{difficulties.map((item) => <option key={item} value={item}>{label(item)}</option>)}</select></label>
            <label className="text-sm text-zinc-300">Style<select value={config.style} onChange={(e) => setConfig({ ...config, style: e.target.value })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100">{styles.map((item) => <option key={item} value={item}>{label(item)}</option>)}</select></label>
            <label className="text-sm text-zinc-300">Experience<select value={config.experience_level} onChange={(e) => setConfig({ ...config, experience_level: e.target.value })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100">{experienceLevels.map((item) => <option key={item} value={item}>{label(item)}</option>)}</select></label>
            <label className="text-sm text-zinc-300">Questions<select value={config.question_count} onChange={(e) => setConfig({ ...config, question_count: Number(e.target.value) })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100">{[5, 10, 15].map((item) => <option key={item} value={item}>{item}</option>)}</select></label>
            <label className="text-sm text-zinc-300">Transcript language<input value={config.transcript_language} onChange={(e) => setConfig({ ...config, transcript_language: e.target.value })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100" placeholder="en-US" /></label>
            <label className="text-sm text-zinc-300">Answer time limit<select value={config.answer_time_limit_seconds} onChange={(e) => setConfig({ ...config, answer_time_limit_seconds: e.target.value })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100"><option value="">No limit</option><option value="120">2 minutes</option><option value="300">5 minutes</option><option value="600">10 minutes</option></select></label>
          </div>

          {config.interview_mode !== 'TEXT' && (
            <div className="mt-5 rounded-lg border border-zinc-800 bg-zinc-950 p-4">
              <div className="grid gap-3 md:grid-cols-2">
                <label className="flex items-center gap-2 text-sm text-zinc-300"><input type="checkbox" checked={config.auto_read_questions} onChange={(e) => setConfig({ ...config, auto_read_questions: e.target.checked })} />Read questions aloud</label>
                <label className="flex items-center gap-2 text-sm text-zinc-300"><input type="checkbox" checked={config.save_recording} onChange={(e) => setConfig({ ...config, save_recording: e.target.checked })} />Save recording metadata</label>
                <label className="text-sm text-zinc-300">Speech rate<input type="number" min="0.5" max="1.5" step="0.1" value={config.speech_rate} onChange={(e) => setConfig({ ...config, speech_rate: Number(e.target.value) })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100" /></label>
                <label className="text-sm text-zinc-300">Pitch<input type="number" min="0.5" max="2" step="0.1" value={config.speech_pitch} onChange={(e) => setConfig({ ...config, speech_pitch: Number(e.target.value) })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100" /></label>
                <label className="text-sm text-zinc-300">Volume<input type="number" min="0" max="1" step="0.1" value={config.speech_volume} onChange={(e) => setConfig({ ...config, speech_volume: Number(e.target.value) })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100" /></label>
                <label className="text-sm text-zinc-300">Interviewer voice<input value={config.voice_name} onChange={(e) => setConfig({ ...config, voice_name: e.target.value })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100" placeholder="Browser default" /></label>
                {config.interview_mode === 'VIDEO' && <label className="text-sm text-zinc-300">Camera quality<select value={config.video_quality} onChange={(e) => setConfig({ ...config, video_quality: e.target.value })} className="mt-2 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-zinc-100"><option>AUTO</option><option>LOW</option><option>MEDIUM</option><option>HIGH</option></select></label>}
              </div>
              <button type="button" onClick={testDevices} className="mt-4 rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-200 hover:border-brand-500">Test {config.interview_mode === 'VIDEO' ? 'Camera + Mic' : 'Microphone'}</button>
              {deviceStatus && <p className="mt-2 text-sm text-zinc-400">{deviceStatus}</p>}
              <p className="mt-3 text-xs leading-5 text-zinc-500">Recordings are reviewed by you before submission. Scoring uses the submitted transcript and does not perform identity, emotion, protected-trait, or hiring-verdict analysis.</p>
            </div>
          )}

          {showTopics && <div className="mt-6"><h3 className="mb-3 text-sm font-medium text-white">Topics</h3><div className="flex flex-wrap gap-2">{topicOptions.map((topic) => <button key={topic} type="button" onClick={() => toggleTopic(topic)} className={`rounded-lg border px-3 py-2 text-xs ${config.topics.includes(topic) ? 'border-brand-500/60 bg-brand-500/10 text-brand-200' : 'border-zinc-800 bg-zinc-950 text-zinc-400'}`}>{label(topic)}</button>)}</div></div>}

          {showResume && (
            <div className="mt-6 space-y-4">
              <label className="block text-sm text-zinc-300">Resume PDF<input type="file" accept="application/pdf,.pdf" onChange={(e) => setResumeFile(e.target.files?.[0] || null)} className="mt-2 block w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-300" /></label>
              <label className="block text-sm text-zinc-300">Or paste resume text<textarea rows={7} value={config.resume_text} onChange={(e) => setConfig({ ...config, resume_text: e.target.value })} className="mt-2 w-full resize-none rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100" placeholder="Paste only the resume details you want used for interview practice." /></label>
            </div>
          )}

          {showJob && <label className="mt-6 block text-sm text-zinc-300">Optional job description<textarea rows={6} value={config.job_description} onChange={(e) => setConfig({ ...config, job_description: e.target.value })} className="mt-2 w-full resize-none rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-sm text-zinc-100" placeholder="Paste role context if you want the interview tailored." /></label>}
        </div>

        <aside className="glass-card p-6">
          <h2 className="text-xl font-semibold text-white">Ready</h2>
          <p className="mt-3 text-sm leading-6 text-zinc-400">Questions are asked one at a time, follow-ups are limited, and reports are preparation feedback only.</p>
          <button type="button" onClick={start} disabled={starting || (config.interview_type === 'RESUME_BASED' && !resumeFile && !config.resume_text.trim())} className="mt-6 inline-flex w-full items-center justify-center rounded-lg bg-brand-500 px-5 py-3 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50">{starting ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Sparkles className="mr-2 h-4 w-4" />}Start Interview</button>
        </aside>
      </section>
    </div>
  );
}
