import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Camera, Loader2, Trash2, Upload } from 'lucide-react';
import HRShell from '../../components/hr/HRShell';
import { ErrorState, LoadingState, Pill } from '../../components/hr/HRShared';
import { useAuth } from '../../context/useAuth';
import { errorMessage, hrApi } from '../../lib/hrRecruitmentApi';

const sections = ['Profile', 'Organization', 'Preferences', 'Appearance', 'Account'];
const sectionParamMap = {
  profile: 'Profile',
  organization: 'Organization',
  preferences: 'Preferences',
  appearance: 'Appearance',
  account: 'Account',
};

export default function HRSettings() {
  const { refreshAppUser, logout } = useAuth();
  const [searchParams] = useSearchParams();
  const [settings, setSettings] = useState(null);
  const [active, setActive] = useState(sectionParamMap[searchParams.get('section')] || 'Profile');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [photoBusy, setPhotoBusy] = useState(false);
  const [photoPreview, setPhotoPreview] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const photoInputRef = useRef(null);
  const hasProfilePicture = Boolean(settings?.profile?.profile_picture);

  const load = useCallback(() => {
    setLoading(true);
    setError('');
    hrApi.settings().then(setSettings).catch((err) => setError(errorMessage(err, 'Settings could not be loaded.'))).finally(() => setLoading(false));
  }, []);

  useEffect(load, [load]);

  useEffect(() => {
    if (!settings?.profile?.profile_picture) {
      setPhotoPreview('');
      return undefined;
    }
    let url = '';
    let activePreview = true;
    hrApi.profilePictureBlob()
      .then((blob) => {
        if (!activePreview) return;
        url = URL.createObjectURL(blob);
        setPhotoPreview(url);
      })
      .catch(() => setPhotoPreview(settings?.profile?.photo_url || ''));
    return () => {
      activePreview = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [settings?.profile?.profile_picture, settings?.profile?.photo_url]);

  const patch = (section, key, value) => setSettings((current) => ({ ...current, [section]: { ...(current?.[section] || {}), [key]: value } }));

  const save = async () => {
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const saved = await hrApi.updateSettings(settings);
      setSettings(saved);
      await refreshAppUser?.();
      setSuccess('Settings saved.');
    } catch (err) {
      setError(errorMessage(err, 'Settings could not be saved.'));
    } finally {
      setSaving(false);
    }
  };

  const uploadPhoto = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setPhotoBusy(true);
    setError('');
    setSuccess('');
    try {
      const saved = await hrApi.uploadProfilePicture(file);
      setSettings(saved);
      await refreshAppUser?.();
      window.dispatchEvent(new Event('hr-profile-picture-updated'));
      setSuccess('Profile photo updated.');
    } catch (err) {
      setError(errorMessage(err, 'Profile photo could not be uploaded.'));
    } finally {
      setPhotoBusy(false);
      event.target.value = '';
    }
  };

  const removePhoto = async () => {
    setPhotoBusy(true);
    setError('');
    setSuccess('');
    try {
      const saved = await hrApi.removeProfilePicture();
      setSettings(saved);
      setPhotoPreview('');
      await refreshAppUser?.();
      window.dispatchEvent(new Event('hr-profile-picture-updated'));
      setSuccess('Profile photo removed.');
    } catch (err) {
      setError(errorMessage(err, 'Profile photo could not be removed.'));
    } finally {
      setPhotoBusy(false);
    }
  };

  const input = (section, key, label, props = {}) => (
    <label className="block text-sm text-zinc-300">{label}
      <input {...props} value={settings?.[section]?.[key] || ''} onChange={(event) => patch(section, key, props.type === 'number' ? Number(event.target.value) : event.target.value)} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" />
    </label>
  );

  const select = (section, key, label, options) => (
    <label className="block text-sm text-zinc-300">{label}
      <select value={settings?.[section]?.[key] || ''} onChange={(event) => patch(section, key, event.target.value)} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100">
        {options.map((item) => <option key={item} value={item}>{item}</option>)}
      </select>
    </label>
  );

  return (
    <HRShell title="Settings">
      {loading ? <LoadingState /> : error && !settings ? <ErrorState message={error} onRetry={load} /> : (
        <div className="mx-auto max-w-5xl space-y-5">
          <div className="flex flex-wrap gap-2">
            {sections.map((section) => <button key={section} type="button" onClick={() => setActive(section)} className={`interactive-surface rounded-lg border px-3 py-2 text-sm ${active === section ? 'border-brand-500/30 bg-brand-500 text-white' : 'border-zinc-800 text-zinc-300 hover:bg-zinc-900'}`}>{section}</button>)}
          </div>
          {error && <ErrorState message={error} />}
          {success && <p className="rounded-lg border border-brand-500/30 bg-brand-500/10 px-3 py-2 text-sm text-brand-200">{success}</p>}

          {active === 'Profile' && <section className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-5"><h2 className="font-semibold text-white">Profile</h2><div className="mt-4 grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)]"><div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-4"><div className="flex items-center gap-3"><div className="flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-full border border-zinc-700 bg-brand-500/10 text-lg font-semibold text-brand-200">{hasProfilePicture && (photoPreview || settings?.profile?.photo_url) ? <img src={photoPreview || settings.profile.photo_url} alt="" className="h-full w-full object-cover" /> : (settings?.profile?.display_name || settings?.profile?.full_name || settings?.account?.email || 'H').slice(0, 1).toUpperCase()}</div><div><p className="text-sm font-medium text-white">Profile Photo</p><p className="mt-1 text-xs text-zinc-500">JPG, PNG, or WebP up to 5 MB.</p></div></div><input ref={photoInputRef} type="file" accept="image/png,image/jpeg,image/webp" onChange={uploadPhoto} className="sr-only" /><div className="mt-4 grid gap-2"><button type="button" onClick={() => photoInputRef.current?.click()} disabled={photoBusy} className="interactive-surface inline-flex items-center justify-center gap-2 rounded-lg border border-transparent bg-brand-500 px-3 py-2 text-sm font-medium text-white hover:bg-brand-600 disabled:opacity-60">{photoBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : hasProfilePicture ? <Camera className="h-4 w-4" /> : <Upload className="h-4 w-4" />}{hasProfilePicture ? 'Replace Photo' : 'Upload Photo'}</button>{hasProfilePicture && <button type="button" onClick={removePhoto} disabled={photoBusy} className="interactive-surface inline-flex items-center justify-center gap-2 rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-200 hover:border-red-500/40 hover:text-red-300 disabled:opacity-60"><Trash2 className="h-4 w-4" />Remove Photo</button>}</div>{hasProfilePicture && <p className="mt-3 text-xs text-zinc-500">{settings.profile.profile_picture.original_filename}</p>}</div><div className="grid content-start gap-4 md:grid-cols-2">{input('profile', 'full_name', 'Full Name')}{input('profile', 'display_name', 'Display Name')}{input('profile', 'phone', 'Phone')}{input('profile', 'designation', 'Job Title / Designation')}</div></div></section>}

          {active === 'Organization' && <section className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-5"><h2 className="font-semibold text-white">Organization</h2><div className="mt-4 grid gap-4 md:grid-cols-2">{input('organization', 'company_name', 'Company Name')}{input('organization', 'company_website', 'Company Website')}{input('organization', 'company_size', 'Company Size')}{input('organization', 'industry', 'Industry')}{input('organization', 'headquarters', 'Headquarters / Location')}{input('organization', 'company_logo_url', 'Company Logo URL')}</div><label className="mt-4 block text-sm text-zinc-300">Company Description<textarea rows={4} value={settings?.organization?.company_description || ''} onChange={(event) => patch('organization', 'company_description', event.target.value)} className="mt-1.5 w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-zinc-100" /></label></section>}

          {active === 'Preferences' && <section className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-5"><h2 className="font-semibold text-white">Recruitment Preferences</h2><div className="mt-4 grid gap-4 md:grid-cols-2">{input('preferences', 'default_interview_duration', 'Default Interview Duration', { type: 'number', min: 15 })}{select('preferences', 'default_interview_type', 'Default Interview Type', ['Phone Screen','Technical Interview','Project Interview','HR Interview','Managerial Interview','Custom'])}{select('preferences', 'default_work_mode', 'Default Work Mode', ['Remote','Hybrid','On-site'])}{select('preferences', 'default_employment_type', 'Default Employment Type', ['Internship','Full-time','Part-time','Contract'])}{input('preferences', 'default_timezone', 'Default Timezone')}{select('preferences', 'pipeline_default_view', 'Hiring Board Default View', ['board','list'])}</div><div className="mt-4 flex flex-wrap gap-4 text-sm text-zinc-300"><label><input type="checkbox" checked={Boolean(settings?.preferences?.email_notifications)} onChange={(event) => patch('preferences', 'email_notifications', event.target.checked)} className="mr-2" />Email Notifications</label><label><input type="checkbox" checked={Boolean(settings?.preferences?.in_app_notifications)} onChange={(event) => patch('preferences', 'in_app_notifications', event.target.checked)} className="mr-2" />In-App Notifications</label></div></section>}

          {active === 'Appearance' && <section className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-5"><h2 className="font-semibold text-white">Appearance</h2><div className="mt-4 grid gap-4 md:grid-cols-3">{select('appearance', 'theme', 'Theme', ['system','light','dark'])}{select('appearance', 'sidebar_default', 'Sidebar Default', ['expanded','collapsed'])}{select('appearance', 'density', 'Density', ['compact','comfortable'])}</div></section>}

          {active === 'Account' && <section className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-950 p-5"><h2 className="font-semibold text-white">Account</h2><div className="mt-4 grid gap-4 md:grid-cols-2"><div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3"><p className="text-xs uppercase tracking-wide text-zinc-500">Email</p><p className="mt-1 text-sm text-zinc-100">{settings?.account?.email || 'Not available'}</p></div><div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3"><p className="text-xs uppercase tracking-wide text-zinc-500">Role</p><p className="mt-1"><Pill>{settings?.account?.role || 'hr'}</Pill></p></div><div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3"><p className="text-xs uppercase tracking-wide text-zinc-500">Verification</p><p className="mt-1 text-sm text-zinc-100">{settings?.account?.email_verified ? 'Verified' : 'Not verified'}</p></div><div className="hr-hover-surface rounded-lg border border-zinc-800 bg-zinc-900 p-3"><p className="text-xs uppercase tracking-wide text-zinc-500">Provider</p><p className="mt-1 text-sm text-zinc-100">{settings?.account?.auth_provider || 'Firebase'}</p></div></div><button type="button" onClick={logout} className="interactive-surface mt-4 rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-200">Logout</button></section>}

          {active !== 'Account' && <div className="flex justify-end"><button type="button" onClick={save} disabled={saving} className="interactive-surface rounded-lg border border-transparent bg-brand-500 px-5 py-2.5 text-sm font-medium text-white disabled:opacity-60">{saving ? 'Saving...' : 'Save Settings'}</button></div>}
        </div>
      )}
    </HRShell>
  );
}
