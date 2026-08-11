import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { CheckCircle2, Download, Eye, Loader2, Save, Settings as SettingsIcon, Trash2, Upload } from 'lucide-react';
import { CandidateNavigation } from '../../components/candidate/CandidatePortalComponents';
import { SettingsSectionNav } from '../../components/settings/SettingsLayout';
import {
  getCandidateSettings,
  completeCandidateOnboarding,
  downloadCandidateResumeBlob,
  removeCandidateProfilePicture,
  removeCandidateResume,
  updateCandidateAppearance,
  updateCandidatePreferences,
  updateCandidateProfile,
  uploadCandidateProfilePicture,
  uploadCandidateResume,
  viewCandidateResumeBlob,
} from '../../lib/candidateSettingsApi';
import { useCandidatePortal } from '../../context/useCandidatePortal';

const tabs = ['Profile', 'Resume', 'Preferences', 'Appearance', 'Account'];
const pictureTypes = ['image/jpeg', 'image/png', 'image/webp'];

function formatBytes(bytes = 0) {
  if (!bytes) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  let value = bytes;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${value.toFixed(value >= 10 || index === 0 ? 0 : 1)} ${units[index]}`;
}

function Field({ label, children }) {
  return (
    <label className="block text-sm text-zinc-300">
      <span className="mb-2 block font-medium">{label}</span>
      {children}
    </label>
  );
}

function inputClass() {
  return 'w-full rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2.5 text-sm text-zinc-100 outline-none transition-colors focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20';
}

const defaultProfile = {
  full_name: '',
  display_name: '',
  professional_headline: '',
  bio: '',
  location: '',
  phone_number: '',
  college_university: '',
  degree: '',
  graduation_year: '',
  current_role_status: '',
  skills: [],
  github_url: '',
  linkedin_url: '',
  portfolio_url: '',
};

const defaultPreferences = {
  preferred_interview_difficulty: 'INTERMEDIATE',
  preferred_interview_type: 'TECHNICAL',
  preferred_target_role: '',
  preferred_topics: [],
  default_project_mentor_mode: 'DEFAULT',
  default_project_interview_focus: 'FULL_PROJECT',
  default_mock_interview_mode: 'TEXT',
  mock_interview_auto_read_questions: false,
  mock_interview_speech_rate: 1,
  mock_interview_speech_pitch: 1,
  mock_interview_speech_volume: 1,
  mock_interview_voice_name: '',
  mock_interview_transcript_language: 'en-US',
  mock_interview_answer_time_limit_seconds: '',
  mock_interview_save_recordings: false,
  mock_interview_camera_quality: 'AUTO',
  learning_reminders_enabled: false,
  auto_open_last_project: false,
};

const defaultAppearance = {
  theme: 'dark',
  density: 'comfortable',
  sidebar_default: 'expanded',
  reduced_motion: false,
};

export default function CandidateSettings() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const onboardingMode = searchParams.get('onboarding') === '1';
  const { updateSettings, setThemePreference, refreshAppUser, candidatePhoto } = useCandidatePortal();
  const [activeTab, setActiveTab] = useState('Profile');
  const [settings, setSettings] = useState(null);
  const [profile, setProfile] = useState(defaultProfile);
  const [preferences, setPreferences] = useState(defaultPreferences);
  const [appearance, setAppearance] = useState(defaultAppearance);
  const [skillsText, setSkillsText] = useState('');
  const [topicsText, setTopicsText] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [picturePreview, setPicturePreview] = useState('');
  const resumeObjectUrlRef = useRef('');

  useEffect(() => {
    const load = async () => {
      setError('');
      try {
        const data = await getCandidateSettings();
        setSettings(data);
        updateSettings(data);
        setProfile({ ...defaultProfile, ...(data.profile || {}) });
        setPreferences({ ...defaultPreferences, ...(data.preferences || {}) });
        setAppearance({ ...defaultAppearance, ...(data.appearance || {}) });
        setSkillsText((data.profile?.skills || []).join(', '));
        setTopicsText((data.preferences?.preferred_topics || []).join(', '));
      } catch (requestError) {
        setError(requestError.message);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [updateSettings]);

  useEffect(() => {
    setThemePreference(appearance.theme, false);
    document.documentElement.dataset.density = appearance.density;
    document.documentElement.dataset.reducedMotion = String(appearance.reduced_motion);
  }, [appearance, setThemePreference]);

  useEffect(() => () => {
    if (picturePreview) URL.revokeObjectURL(picturePreview);
  }, [picturePreview]);

  useEffect(() => () => {
    if (resumeObjectUrlRef.current) URL.revokeObjectURL(resumeObjectUrlRef.current);
  }, []);

  const account = settings?.account || {};
  const hasPicture = Boolean(settings?.profile_picture);
  const hasResume = Boolean(settings?.resume);
  const profileChecklist = [
    ['Name', Boolean(profile.display_name || profile.full_name)],
    ['Headline', Boolean(profile.professional_headline)],
    ['Location', Boolean(profile.location)],
    ['Education', Boolean(profile.college_university || profile.degree)],
    ['Skills', skillsText.split(',').some((item) => item.trim())],
    ['Profile picture', hasPicture],
    ['Resume upload', hasResume],
  ];
  const requiredProfileComplete = profileChecklist.slice(0, 5).every(([, done]) => done);

  const normalizedProfile = useMemo(() => ({
    ...profile,
    graduation_year: profile.graduation_year ? Number(profile.graduation_year) : null,
    skills: skillsText.split(',').map((item) => item.trim()).filter(Boolean),
  }), [profile, skillsText]);

  const normalizedPreferences = useMemo(() => ({
    ...preferences,
    preferred_topics: topicsText.split(',').map((item) => item.trim()).filter(Boolean),
    mock_interview_speech_rate: Number(preferences.mock_interview_speech_rate || 1),
    mock_interview_speech_pitch: Number(preferences.mock_interview_speech_pitch || 1),
    mock_interview_speech_volume: Number(preferences.mock_interview_speech_volume ?? 1),
    mock_interview_voice_name: preferences.mock_interview_voice_name || null,
    mock_interview_answer_time_limit_seconds: preferences.mock_interview_answer_time_limit_seconds ? Number(preferences.mock_interview_answer_time_limit_seconds) : null,
  }), [preferences, topicsText]);

  const saveProfile = async () => {
    setSaving('profile');
    setError('');
    setSuccess('');
    try {
      const data = await updateCandidateProfile(normalizedProfile);
      setSettings(data);
      updateSettings(data);
      setSuccess('Profile saved.');
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving('');
    }
  };

  const savePreferences = async () => {
    setSaving('preferences');
    setError('');
    setSuccess('');
    try {
      const data = await updateCandidatePreferences(normalizedPreferences);
      setSettings(data);
      updateSettings(data);
      localStorage.setItem('candidate_default_mock_interview_mode', normalizedPreferences.default_mock_interview_mode || 'TEXT');
      localStorage.setItem('candidate_mock_auto_read', String(Boolean(normalizedPreferences.mock_interview_auto_read_questions)));
      localStorage.setItem('candidate_mock_transcript_language', normalizedPreferences.mock_interview_transcript_language || 'en-US');
      localStorage.setItem('candidate_mock_speech_rate', String(normalizedPreferences.mock_interview_speech_rate || 1));
      localStorage.setItem('candidate_mock_speech_pitch', String(normalizedPreferences.mock_interview_speech_pitch || 1));
      localStorage.setItem('candidate_mock_speech_volume', String(normalizedPreferences.mock_interview_speech_volume ?? 1));
      localStorage.setItem('candidate_mock_voice_name', normalizedPreferences.mock_interview_voice_name || '');
      setSuccess('Preferences saved.');
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving('');
    }
  };

  const saveAppearance = async () => {
    setSaving('appearance');
    setError('');
    setSuccess('');
    try {
      const data = await updateCandidateAppearance(appearance);
      setSettings(data);
      updateSettings(data);
      setThemePreference(appearance.theme, false);
      setSuccess('Appearance saved.');
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving('');
    }
  };

  const handlePicture = async (file) => {
    if (!file) return;
    setError('');
    setSuccess('');
    if (!pictureTypes.includes(file.type)) {
      setError('Upload a JPEG, PNG, or WebP image.');
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setError('Profile picture must be 5 MB or smaller.');
      return;
    }
    if (picturePreview) URL.revokeObjectURL(picturePreview);
    setPicturePreview(URL.createObjectURL(file));
    setSaving('picture');
    try {
      const data = await uploadCandidateProfilePicture(file);
      setSettings(data);
      updateSettings(data);
      await refreshAppUser?.();
      setSuccess('Profile picture saved.');
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving('');
    }
  };

  const handleResume = async (file) => {
    if (!file) return;
    setError('');
    setSuccess('');
    if (file.type !== 'application/pdf' && !file.name.toLowerCase().endsWith('.pdf')) {
      setError('Upload a PDF resume.');
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setError('Resume must be 10 MB or smaller.');
      return;
    }
    setSaving('resume');
    try {
      const data = await uploadCandidateResume(file);
      setSettings(data);
      updateSettings(data);
      setSuccess('Resume saved.');
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving('');
    }
  };

  const removePicture = async () => {
    setSaving('picture');
    setError('');
    setSuccess('');
    try {
      const data = await removeCandidateProfilePicture();
      setSettings(data);
      updateSettings(data);
      await refreshAppUser?.();
      if (picturePreview) URL.revokeObjectURL(picturePreview);
      setPicturePreview('');
      setSuccess('Profile picture removed.');
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving('');
    }
  };

  const removeResume = async () => {
    setSaving('resume');
    setError('');
    setSuccess('');
    try {
      const data = await removeCandidateResume();
      setSettings(data);
      updateSettings(data);
      setSuccess('Resume removed.');
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving('');
    }
  };

  const openResume = async () => {
    setSaving('resume-view');
    setError('');
    setSuccess('');
    try {
      if (resumeObjectUrlRef.current) URL.revokeObjectURL(resumeObjectUrlRef.current);
      const blob = await viewCandidateResumeBlob();
      const url = URL.createObjectURL(blob);
      resumeObjectUrlRef.current = url;
      const opened = window.open(url, '_blank', 'noopener,noreferrer');
      if (!opened) {
        setError('Resume popup was blocked. Allow popups for this site and try again.');
      } else {
        setTimeout(() => {
          if (resumeObjectUrlRef.current === url) {
            URL.revokeObjectURL(url);
            resumeObjectUrlRef.current = '';
          }
        }, 60000);
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving('');
    }
  };

  const downloadResume = async () => {
    setSaving('resume-download');
    setError('');
    setSuccess('');
    try {
      if (resumeObjectUrlRef.current) URL.revokeObjectURL(resumeObjectUrlRef.current);
      const blob = await downloadCandidateResumeBlob();
      const url = URL.createObjectURL(blob);
      resumeObjectUrlRef.current = url;
      const link = document.createElement('a');
      link.href = url;
      link.download = settings?.resume?.original_filename || 'resume.pdf';
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => {
        if (resumeObjectUrlRef.current === url) {
          URL.revokeObjectURL(url);
          resumeObjectUrlRef.current = '';
        }
      }, 1000);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving('');
    }
  };

  const completeProfile = async () => {
    setSaving('onboarding');
    setError('');
    setSuccess('');
    try {
      let data = await updateCandidateProfile(normalizedProfile);
      updateSettings(data);
      data = await completeCandidateOnboarding();
      setSettings(data);
      updateSettings(data);
      await refreshAppUser?.();
      navigate('/candidate', { replace: true });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving('');
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl p-6">
        <CandidateNavigation />
        <div className="flex h-64 items-center justify-center rounded-lg border border-zinc-800 bg-zinc-950">
          <Loader2 className="h-8 w-8 animate-spin text-brand-400" />
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl p-4 sm:p-6">
      <CandidateNavigation />
      <header className="mb-6">
        <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-lg border border-brand-500/20 bg-brand-500/10 text-brand-300">
          <SettingsIcon className="h-5 w-5" />
        </div>
        <h1 className="text-3xl font-bold text-white">Settings</h1>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-zinc-400">{onboardingMode ? 'Complete your profile to get started' : 'Manage your profile, saved resume, preferences, appearance, and safe account details.'}</p>
      </header>

      {(error || success) && (
        <div className={`mb-5 rounded-lg border px-4 py-3 text-sm ${error ? 'border-red-500/30 bg-red-500/10 text-red-300' : 'border-brand-500/30 bg-brand-500/10 text-brand-200'}`}>
          {error || success}
        </div>
      )}

      <div className="space-y-5">
        <SettingsSectionNav sections={tabs} active={activeTab} onChange={setActiveTab} />

        <main className="min-w-0">
          {activeTab === 'Profile' && (
            <section className="rounded-lg border border-zinc-800 bg-zinc-950 p-5 sm:p-6">
              <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                <div>
                  <h2 className="text-xl font-semibold text-white">Profile</h2>
                  {onboardingMode && <p className="mt-2 text-sm text-zinc-400">Complete your profile to get started</p>}
                </div>
                {onboardingMode && (
                  <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                    <p className="mb-2 text-xs font-semibold uppercase text-zinc-500">Onboarding Checklist</p>
                    <div className="grid gap-2 sm:grid-cols-2">
                      {profileChecklist.map(([item, done]) => (
                        <span key={item} className={`inline-flex items-center gap-2 text-xs ${done ? 'text-brand-300' : 'text-zinc-500'}`}>
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          {item}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </div>
              <div className="mt-6 grid gap-4 md:grid-cols-2">
                <Field label="Full name"><input className={inputClass()} value={profile.full_name || ''} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} /></Field>
                <Field label="Display name"><input className={inputClass()} value={profile.display_name || ''} onChange={(e) => setProfile({ ...profile, display_name: e.target.value })} /></Field>
                <Field label="Professional headline"><input className={inputClass()} value={profile.professional_headline || ''} onChange={(e) => setProfile({ ...profile, professional_headline: e.target.value })} /></Field>
                <Field label="Location"><input className={inputClass()} value={profile.location || ''} onChange={(e) => setProfile({ ...profile, location: e.target.value })} /></Field>
                <Field label="Phone number"><input className={inputClass()} value={profile.phone_number || ''} onChange={(e) => setProfile({ ...profile, phone_number: e.target.value })} /></Field>
                <Field label="Current role/status"><input className={inputClass()} value={profile.current_role_status || ''} onChange={(e) => setProfile({ ...profile, current_role_status: e.target.value })} /></Field>
                <Field label="College/university"><input className={inputClass()} value={profile.college_university || ''} onChange={(e) => setProfile({ ...profile, college_university: e.target.value })} /></Field>
                <Field label="Degree"><input className={inputClass()} value={profile.degree || ''} onChange={(e) => setProfile({ ...profile, degree: e.target.value })} /></Field>
                <Field label="Graduation year"><input className={inputClass()} type="number" value={profile.graduation_year || ''} onChange={(e) => setProfile({ ...profile, graduation_year: e.target.value })} /></Field>
                <Field label="Skills"><input className={inputClass()} value={skillsText} onChange={(e) => setSkillsText(e.target.value)} placeholder="React, Python, MongoDB" /></Field>
                <Field label="GitHub URL"><input className={inputClass()} value={profile.github_url || ''} onChange={(e) => setProfile({ ...profile, github_url: e.target.value })} /></Field>
                <Field label="LinkedIn URL"><input className={inputClass()} value={profile.linkedin_url || ''} onChange={(e) => setProfile({ ...profile, linkedin_url: e.target.value })} /></Field>
                <Field label="Portfolio URL"><input className={inputClass()} value={profile.portfolio_url || ''} onChange={(e) => setProfile({ ...profile, portfolio_url: e.target.value })} /></Field>
                <Field label="Bio/about"><textarea rows={5} className={inputClass()} value={profile.bio || ''} onChange={(e) => setProfile({ ...profile, bio: e.target.value })} /></Field>
              </div>
              <div className="mt-6 flex flex-wrap gap-3">
                <button type="button" onClick={saveProfile} disabled={saving === 'profile'} className="inline-flex items-center rounded-lg bg-brand-500 px-5 py-2.5 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50">
                  {saving === 'profile' ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Save className="mr-2 h-4 w-4" />}
                  {onboardingMode ? 'Save and Continue' : 'Save Profile'}
                </button>
                {onboardingMode && (
                  <>
                    <button type="button" onClick={() => navigate('/candidate', { replace: true })} className="rounded-lg bg-zinc-800 px-5 py-2.5 text-sm font-medium text-zinc-200 hover:bg-zinc-700">Skip optional fields</button>
                    <button type="button" onClick={completeProfile} disabled={!requiredProfileComplete || saving === 'onboarding'} className="inline-flex items-center rounded-lg border border-brand-500/40 px-5 py-2.5 text-sm font-medium text-brand-200 hover:bg-brand-500/10 disabled:cursor-not-allowed disabled:opacity-50">
                      {saving === 'onboarding' ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <CheckCircle2 className="mr-2 h-4 w-4" />}
                      Complete Profile
                    </button>
                  </>
                )}
              </div>
            </section>
          )}

          {activeTab === 'Resume' && (
            <section className="space-y-5">
              <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-5 sm:p-6">
                <h2 className="text-xl font-semibold text-white">Profile Picture</h2>
                <div className="mt-5 flex flex-col gap-5 sm:flex-row sm:items-center">
                  <div className="flex h-24 w-24 items-center justify-center overflow-hidden rounded-full bg-zinc-900 text-2xl font-semibold text-brand-300">
                    {picturePreview || candidatePhoto ? (
                      <img src={picturePreview || candidatePhoto} alt="Profile preview" className="h-full w-full object-cover" onError={(event) => { event.currentTarget.style.display = 'none'; }} />
                    ) : (
                      (profile.display_name || account.email || 'U').slice(0, 1).toUpperCase()
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm text-zinc-400">JPEG, PNG, or WebP. Maximum 5 MB.</p>
                    {hasPicture && <p className="mt-2 text-xs text-zinc-500">Stored: {settings.profile_picture.original_filename} ({formatBytes(settings.profile_picture.size_bytes)})</p>}
                    <div className="mt-4 flex flex-wrap gap-3">
                      <label className="inline-flex cursor-pointer items-center rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600">
                        <Upload className="mr-2 h-4 w-4" />
                        Upload Picture
                        <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={(e) => handlePicture(e.target.files?.[0])} />
                      </label>
                      {hasPicture && <button type="button" onClick={removePicture} disabled={saving === 'picture'} className="inline-flex items-center rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium text-zinc-200 hover:bg-zinc-700 disabled:opacity-50"><Trash2 className="mr-2 h-4 w-4" />Remove</button>}
                    </div>
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-5 sm:p-6">
                <h2 className="text-xl font-semibold text-white">Primary Resume</h2>
                <p className="mt-2 text-sm text-zinc-400">PDF only. Maximum 10 MB. Saved resume metadata can be reused by resume-based interview flows as they are connected.</p>
                {hasResume && (
                  <div className="mt-5 rounded-lg bg-zinc-900 p-4 text-sm text-zinc-300">
                    <p className="font-medium text-white">{settings.resume.original_filename}</p>
                    <p className="mt-1 text-zinc-500">{formatBytes(settings.resume.size_bytes)} · {settings.resume.parsed_status || 'stored'}</p>
                  </div>
                )}
                <div className="mt-5 flex flex-wrap gap-3">
                  {hasResume && <button type="button" onClick={openResume} disabled={saving === 'resume-view'} className="inline-flex items-center rounded-lg border border-zinc-700 px-4 py-2 text-sm font-medium text-zinc-200 hover:border-brand-500 hover:text-white disabled:opacity-50">{saving === 'resume-view' ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Eye className="mr-2 h-4 w-4" />}View Resume</button>}
                  {hasResume && <button type="button" onClick={downloadResume} disabled={saving === 'resume-download'} className="inline-flex items-center rounded-lg border border-zinc-700 px-4 py-2 text-sm font-medium text-zinc-200 hover:border-brand-500 hover:text-white disabled:opacity-50">{saving === 'resume-download' ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Download className="mr-2 h-4 w-4" />}Download</button>}
                  <label className="inline-flex cursor-pointer items-center rounded-lg bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600">
                    <Upload className="mr-2 h-4 w-4" />
                    {hasResume ? 'Replace Resume' : 'Upload Resume'}
                    <input type="file" accept="application/pdf,.pdf" className="sr-only" onChange={(e) => handleResume(e.target.files?.[0])} />
                  </label>
                  {hasResume && <button type="button" onClick={removeResume} disabled={saving === 'resume'} className="inline-flex items-center rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium text-zinc-200 hover:bg-zinc-700 disabled:opacity-50"><Trash2 className="mr-2 h-4 w-4" />Remove Resume</button>}
                </div>
              </div>
            </section>
          )}

          {activeTab === 'Preferences' && (
            <section className="rounded-lg border border-zinc-800 bg-zinc-950 p-5 sm:p-6">
              <h2 className="text-xl font-semibold text-white">Preferences</h2>
              <div className="mt-6 grid gap-4 md:grid-cols-2">
                <Field label="Preferred interview difficulty"><select className={inputClass()} value={preferences.preferred_interview_difficulty} onChange={(e) => setPreferences({ ...preferences, preferred_interview_difficulty: e.target.value })}><option>BEGINNER</option><option>INTERMEDIATE</option><option>ADVANCED</option></select></Field>
                <Field label="Preferred interview type"><select className={inputClass()} value={preferences.preferred_interview_type} onChange={(e) => setPreferences({ ...preferences, preferred_interview_type: e.target.value })}><option>TECHNICAL</option><option>HR</option><option>BEHAVIOURAL</option><option>MIXED</option></select></Field>
                <Field label="Preferred target role"><input className={inputClass()} value={preferences.preferred_target_role || ''} onChange={(e) => setPreferences({ ...preferences, preferred_target_role: e.target.value })} /></Field>
                <Field label="Preferred technologies/topics"><input className={inputClass()} value={topicsText} onChange={(e) => setTopicsText(e.target.value)} placeholder="React, APIs, databases" /></Field>
                <Field label="Default mentor mode"><select className={inputClass()} value={preferences.default_project_mentor_mode} onChange={(e) => setPreferences({ ...preferences, default_project_mentor_mode: e.target.value })}><option>DEFAULT</option><option>EXPLAIN_SIMPLY</option><option>VISUAL_FLOW</option><option>INTERVIEW_VIEW</option><option>DEEP_DIVE</option></select></Field>
                <Field label="Default project interview focus"><select className={inputClass()} value={preferences.default_project_interview_focus} onChange={(e) => setPreferences({ ...preferences, default_project_interview_focus: e.target.value })}><option>FULL_PROJECT</option><option>ARCHITECTURE</option><option>FRONTEND</option><option>BACKEND</option><option>DATABASE</option></select></Field>
                <Field label="Default mock interview mode"><select className={inputClass()} value={preferences.default_mock_interview_mode} onChange={(e) => setPreferences({ ...preferences, default_mock_interview_mode: e.target.value })}><option>TEXT</option><option>VOICE</option><option>VIDEO</option></select></Field>
                <Field label="Transcript language"><input className={inputClass()} value={preferences.mock_interview_transcript_language} onChange={(e) => setPreferences({ ...preferences, mock_interview_transcript_language: e.target.value })} placeholder="en-US" /></Field>
                <Field label="Speech rate"><input className={inputClass()} type="number" min="0.5" max="1.5" step="0.1" value={preferences.mock_interview_speech_rate} onChange={(e) => setPreferences({ ...preferences, mock_interview_speech_rate: e.target.value })} /></Field>
                <Field label="Speech pitch"><input className={inputClass()} type="number" min="0.5" max="2" step="0.1" value={preferences.mock_interview_speech_pitch} onChange={(e) => setPreferences({ ...preferences, mock_interview_speech_pitch: e.target.value })} /></Field>
                <Field label="Speech volume"><input className={inputClass()} type="number" min="0" max="1" step="0.1" value={preferences.mock_interview_speech_volume} onChange={(e) => setPreferences({ ...preferences, mock_interview_speech_volume: e.target.value })} /></Field>
                <Field label="Interviewer voice"><input className={inputClass()} value={preferences.mock_interview_voice_name || ''} onChange={(e) => setPreferences({ ...preferences, mock_interview_voice_name: e.target.value })} placeholder="Use browser default when unavailable" /></Field>
                <Field label="Mock answer time limit"><select className={inputClass()} value={preferences.mock_interview_answer_time_limit_seconds || ''} onChange={(e) => setPreferences({ ...preferences, mock_interview_answer_time_limit_seconds: e.target.value })}><option value="">No limit</option><option value="120">2 minutes</option><option value="300">5 minutes</option><option value="600">10 minutes</option></select></Field>
                <Field label="Camera quality"><select className={inputClass()} value={preferences.mock_interview_camera_quality} onChange={(e) => setPreferences({ ...preferences, mock_interview_camera_quality: e.target.value })}><option>AUTO</option><option>LOW</option><option>MEDIUM</option><option>HIGH</option></select></Field>
              </div>
              <div className="mt-5 grid gap-3 sm:grid-cols-2">
                <label className="flex items-center gap-3 rounded-lg bg-zinc-900 p-3 text-sm text-zinc-300"><input type="checkbox" checked={preferences.mock_interview_auto_read_questions} onChange={(e) => setPreferences({ ...preferences, mock_interview_auto_read_questions: e.target.checked })} /> Read mock questions aloud</label>
                <label className="flex items-center gap-3 rounded-lg bg-zinc-900 p-3 text-sm text-zinc-300"><input type="checkbox" checked={preferences.mock_interview_save_recordings} onChange={(e) => setPreferences({ ...preferences, mock_interview_save_recordings: e.target.checked })} /> Save mock recording metadata</label>
                <label className="flex items-center gap-3 rounded-lg bg-zinc-900 p-3 text-sm text-zinc-300"><input type="checkbox" checked={preferences.learning_reminders_enabled} onChange={(e) => setPreferences({ ...preferences, learning_reminders_enabled: e.target.checked })} /> Learning reminders preference</label>
                <label className="flex items-center gap-3 rounded-lg bg-zinc-900 p-3 text-sm text-zinc-300"><input type="checkbox" checked={preferences.auto_open_last_project} onChange={(e) => setPreferences({ ...preferences, auto_open_last_project: e.target.checked })} /> Auto-open last selected project</label>
              </div>
              <button type="button" onClick={savePreferences} disabled={saving === 'preferences'} className="mt-6 inline-flex items-center rounded-lg bg-brand-500 px-5 py-2.5 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50">{saving === 'preferences' ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Save className="mr-2 h-4 w-4" />}Save Preferences</button>
            </section>
          )}

          {activeTab === 'Appearance' && (
            <section className="rounded-lg border border-zinc-800 bg-zinc-950 p-5 sm:p-6">
              <h2 className="text-xl font-semibold text-white">Appearance</h2>
              <div className="mt-6 grid gap-4 md:grid-cols-2">
                <Field label="Theme"><select className={inputClass()} value={appearance.theme} onChange={(e) => setAppearance({ ...appearance, theme: e.target.value })}><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select></Field>
                <Field label="Density"><select className={inputClass()} value={appearance.density} onChange={(e) => setAppearance({ ...appearance, density: e.target.value })}><option value="comfortable">Comfortable</option><option value="compact">Compact</option></select></Field>
                <Field label="Sidebar default"><select className={inputClass()} value={appearance.sidebar_default} onChange={(e) => setAppearance({ ...appearance, sidebar_default: e.target.value })}><option value="expanded">Expanded</option><option value="collapsed">Collapsed</option></select></Field>
                <label className="flex items-center gap-3 rounded-lg bg-zinc-900 p-3 text-sm text-zinc-300"><input type="checkbox" checked={appearance.reduced_motion} onChange={(e) => setAppearance({ ...appearance, reduced_motion: e.target.checked })} /> Reduced motion</label>
              </div>
              <button type="button" onClick={saveAppearance} disabled={saving === 'appearance'} className="mt-6 inline-flex items-center rounded-lg bg-brand-500 px-5 py-2.5 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-50">{saving === 'appearance' ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Save className="mr-2 h-4 w-4" />}Save Appearance</button>
            </section>
          )}

          {activeTab === 'Account' && (
            <section className="rounded-lg border border-zinc-800 bg-zinc-950 p-5 sm:p-6">
              <h2 className="text-xl font-semibold text-white">Account</h2>
              <div className="mt-6 grid gap-4 md:grid-cols-2">
                <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Email</p><p className="mt-1 break-words text-zinc-100">{account.email || 'Not available'}</p></div>
                <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Role</p><p className="mt-1 text-zinc-100">{account.role || 'candidate'}</p></div>
                <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Email verified</p><p className="mt-1 text-zinc-100">{account.email_verified ? 'Verified' : 'Not verified'}</p></div>
                <div className="rounded-lg bg-zinc-900 p-4"><p className="text-sm text-zinc-500">Auth provider</p><p className="mt-1 text-zinc-100">{account.auth_provider || 'Firebase'}</p></div>
              </div>
              <p className="mt-5 text-sm text-zinc-500">Use the profile menu in the top-right header for logout. Role changes are controlled by the backend and cannot be edited here.</p>
            </section>
          )}
        </main>
      </div>
    </div>
  );
}
