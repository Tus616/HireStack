import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  createUserWithEmailAndPassword,
  GoogleAuthProvider,
  onAuthStateChanged,
  signInWithPopup,
  signInWithEmailAndPassword,
  signOut,
  browserLocalPersistence,
  setPersistence,
  sendPasswordResetEmail,
} from 'firebase/auth';
import api from '../lib/api';
import { auth, firebaseConfigError, isFirebaseConfigured } from '../lib/firebase';
import { clearCandidateSessionId, peekCandidateSessionId } from '../lib/candidateSession';
import { AuthContext } from './AuthContextObject';

const LEGACY_MIGRATION_SKIPPED_KEY = 'legacy_candidate_migration_skipped';

export function AuthProvider({ children }) {
  const [firebaseUser, setFirebaseUser] = useState(null);
  const [appUser, setAppUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [migrationStatus, setMigrationStatus] = useState(null);
  const [pendingLegacyMigration, setPendingLegacyMigration] = useState(false);
  const [migrationError, setMigrationError] = useState('');

  const refreshAppUser = useCallback(async () => {
    if (!auth?.currentUser) {
      setAppUser(null);
      return null;
    }
    const response = await api.get('/api/v1/auth/me');
    setAppUser(response.data);
    return response.data;
  }, []);

  const migrateLegacyCandidateSession = useCallback(async () => {
    const legacySessionId = peekCandidateSessionId();
    if (!legacySessionId || !auth?.currentUser) return null;

    try {
      setMigrationError('');
      const response = await api.post('/api/v1/auth/migrate-anonymous-data', null, {
        headers: { 'X-Legacy-Candidate-Session': legacySessionId },
      });
      clearCandidateSessionId();
      setPendingLegacyMigration(false);
      setMigrationStatus(response.data);
      return response.data;
    } catch (error) {
      setMigrationError(error.response?.data?.detail?.message || error.response?.data?.detail || 'Legacy data migration failed.');
      throw error;
    }
  }, []);

  const skipLegacyMigration = useCallback(() => {
    sessionStorage.setItem(LEGACY_MIGRATION_SKIPPED_KEY, 'true');
    setPendingLegacyMigration(false);
    setMigrationError('');
  }, []);

  useEffect(() => {
    if (!isFirebaseConfigured || !auth) {
      setLoading(false);
      return undefined;
    }

    setPersistence(auth, browserLocalPersistence).catch((error) => {
      console.error('Firebase persistence setup failed:', error);
    });

    return onAuthStateChanged(auth, async (user) => {
      setFirebaseUser(user);
      if (!user) {
        setAppUser(null);
        setLoading(false);
        return;
      }
      try {
        await refreshAppUser();
        setPendingLegacyMigration(Boolean(peekCandidateSessionId()) && sessionStorage.getItem(LEGACY_MIGRATION_SKIPPED_KEY) !== 'true');
      } catch (error) {
        console.error('Auth sync failed:', error);
      } finally {
        setLoading(false);
      }
    });
  }, [migrateLegacyCandidateSession, refreshAppUser]);

  const startEmailOtp = useCallback(async () => {
    const response = await api.post('/api/v1/auth/start-email-otp');
    return response.data;
  }, []);

  const resendEmailOtp = useCallback(async (email) => {
    const response = await api.post('/api/v1/auth/resend-email-otp', { email });
    return response.data;
  }, []);

  const verifyEmailOtp = useCallback(async (email, otp) => {
    const response = await api.post('/api/v1/auth/verify-email-otp', { email, otp });
    await refreshAppUser();
    return response.data;
  }, [refreshAppUser]);

  const login = useCallback(async (email, password) => {
    if (!auth) throw new Error(firebaseConfigError || 'Firebase authentication is not configured.');
    await signInWithEmailAndPassword(auth, email, password);
  }, []);

  const register = useCallback(async (email, password) => {
    if (!auth) throw new Error(firebaseConfigError || 'Firebase authentication is not configured.');
    await createUserWithEmailAndPassword(auth, email, password);
  }, []);

  const loginWithGoogle = useCallback(async () => {
    if (!auth) throw new Error(firebaseConfigError || 'Firebase authentication is not configured.');
    const provider = new GoogleAuthProvider();
    provider.setCustomParameters({ prompt: 'select_account' });
    await signInWithPopup(auth, provider);
  }, []);

  const resetPassword = useCallback(async (email) => {
    if (!auth) throw new Error(firebaseConfigError || 'Firebase authentication is not configured.');
    await sendPasswordResetEmail(auth, email);
  }, []);

  const logout = useCallback(async () => {
    if (auth) await signOut(auth);
    setFirebaseUser(null);
    setAppUser(null);
    setMigrationStatus(null);
    setPendingLegacyMigration(false);
    setMigrationError('');
    sessionStorage.removeItem(LEGACY_MIGRATION_SKIPPED_KEY);
  }, []);

  const value = useMemo(() => ({
    firebaseUser,
    user: appUser,
    loading,
    migrationStatus,
    pendingLegacyMigration,
    migrationError,
    isAuthenticated: Boolean(firebaseUser),
    isFirebaseConfigured,
    firebaseConfigError,
    login,
    register,
    loginWithGoogle,
    resetPassword,
    logout,
    refreshAppUser,
    startEmailOtp,
    resendEmailOtp,
    verifyEmailOtp,
    migrateLegacyCandidateSession,
    skipLegacyMigration,
  }), [firebaseUser, appUser, loading, migrationStatus, pendingLegacyMigration, migrationError, login, register, loginWithGoogle, resetPassword, logout, refreshAppUser, startEmailOtp, resendEmailOtp, verifyEmailOtp, migrateLegacyCandidateSession, skipLegacyMigration]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
