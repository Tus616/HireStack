import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getCandidateProfilePictureBlob, getCandidateSettings, updateCandidateAppearance } from '../lib/candidateSettingsApi';
import { applyCandidateTheme, getCandidateThemePreference, getResolvedCandidateTheme } from '../lib/candidateTheme';
import { useAuth } from './useAuth';
import { CandidatePortalContext } from './CandidatePortalContextObject';

function nameFromUser(user, settings) {
  const profile = settings?.profile || {};
  const firebaseName = user?.display_name;
  const emailPrefix = user?.email?.split('@')?.[0];
  return profile.display_name || profile.full_name || firebaseName || emailPrefix || 'Candidate';
}

export function CandidatePortalProvider({ children }) {
  const { user, isAuthenticated, refreshAppUser } = useAuth();
  const [settings, setSettings] = useState(null);
  const [settingsLoading, setSettingsLoading] = useState(false);
  const [settingsError, setSettingsError] = useState('');
  const [theme, setTheme] = useState(getCandidateThemePreference());
  const [candidatePhotoBlobUrl, setCandidatePhotoBlobUrl] = useState('');
  const candidatePhotoBlobUrlRef = useRef('');

  useEffect(() => {
    applyCandidateTheme(theme);
  }, [theme]);

  useEffect(() => {
    const listener = () => {
      if (getCandidateThemePreference() === 'system') applyCandidateTheme('system');
    };
    window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', listener);
    return () => window.matchMedia?.('(prefers-color-scheme: dark)').removeEventListener?.('change', listener);
  }, [theme]);

  const refreshSettings = useCallback(async () => {
    if (!isAuthenticated || user?.role !== 'candidate') return null;
    setSettingsLoading(true);
    setSettingsError('');
    try {
      const data = await getCandidateSettings();
      setSettings(data);
      const nextTheme = data.appearance?.theme || getCandidateThemePreference();
      setTheme(nextTheme);
      return data;
    } catch (error) {
      setSettingsError(error.message);
      return null;
    } finally {
      setSettingsLoading(false);
    }
  }, [isAuthenticated, user?.role]);

  useEffect(() => {
    refreshSettings();
  }, [refreshSettings]);

  const updateSettings = useCallback((data) => {
    setSettings(data);
    if (data?.appearance?.theme) setTheme(data.appearance.theme);
  }, []);

  const pictureVersion = settings?.profile_picture
    ? `${settings.profile_picture.original_filename}:${settings.profile_picture.size_bytes}:${settings.profile_picture.uploaded_at}`
    : '';

  useEffect(() => {
    let cancelled = false;
    if (candidatePhotoBlobUrlRef.current) {
      URL.revokeObjectURL(candidatePhotoBlobUrlRef.current);
      candidatePhotoBlobUrlRef.current = '';
      setCandidatePhotoBlobUrl('');
    }
    if (!pictureVersion || !isAuthenticated || user?.role !== 'candidate') return undefined;
    getCandidateProfilePictureBlob()
      .then((blob) => {
        if (cancelled) return;
        const nextUrl = URL.createObjectURL(blob);
        candidatePhotoBlobUrlRef.current = nextUrl;
        setCandidatePhotoBlobUrl(nextUrl);
      })
      .catch(() => {
        if (!cancelled) setCandidatePhotoBlobUrl('');
      });
    return () => {
      cancelled = true;
    };
  }, [pictureVersion, isAuthenticated, user?.role]);

  useEffect(() => () => {
    if (candidatePhotoBlobUrlRef.current) URL.revokeObjectURL(candidatePhotoBlobUrlRef.current);
  }, []);

  const setThemePreference = useCallback(async (nextTheme, persist = true) => {
    setTheme(nextTheme);
    if (!persist || !settings?.appearance) return null;
    const data = await updateCandidateAppearance({ ...settings.appearance, theme: nextTheme });
    updateSettings(data);
    return data;
  }, [settings, updateSettings]);

  const toggleHeaderTheme = useCallback(() => {
    const resolved = getResolvedCandidateTheme(theme);
    const next = resolved === 'dark' ? 'light' : 'dark';
    setThemePreference(next).catch(() => setTheme(next));
  }, [setThemePreference, theme]);

  const candidateName = useMemo(() => nameFromUser(user, settings), [user, settings]);
  const candidatePhoto = candidatePhotoBlobUrl || user?.photo_url || '';
  const candidateEmail = settings?.account?.email || user?.email || '';

  const value = useMemo(() => ({
    settings,
    settingsLoading,
    settingsError,
    refreshSettings,
    updateSettings,
    refreshAppUser,
    theme,
    setThemePreference,
    toggleHeaderTheme,
    resolvedTheme: getResolvedCandidateTheme(theme),
    candidateName,
    candidatePhoto,
    candidateEmail,
    onboardingCompleted: Boolean(settings?.onboarding_completed || user?.onboarding_completed),
    profileCompleted: Boolean(settings?.profile_completed),
  }), [settings, settingsLoading, settingsError, refreshSettings, updateSettings, refreshAppUser, theme, setThemePreference, toggleHeaderTheme, candidateName, candidatePhoto, candidateEmail, user?.onboarding_completed]);

  return <CandidatePortalContext.Provider value={value}>{children}</CandidatePortalContext.Provider>;
}
