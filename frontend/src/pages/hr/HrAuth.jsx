import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { useAuth } from '../../context/useAuth';
import api from '../../lib/api';
import AuthLandingNavbar from '../../components/AuthLandingNavbar';
import BrandLogo from '../../components/BrandLogo';

function GoogleIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5">
      <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
      <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
      <path fill="#FBBC05" d="M5.84 14.1c-.22-.66-.35-1.36-.35-2.1s.13-1.44.35-2.1V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l3.66-2.84z" />
      <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06L5.84 9.9C6.71 7.31 9.14 5.38 12 5.38z" />
    </svg>
  );
}

function friendlyHrAuthError(error) {
  const code = error?.code || '';
  if (code.includes('invalid-credential') || code.includes('wrong-password') || code.includes('user-not-found')) {
    return 'Incorrect email or password. Please use the correct credentials.';
  }
  if (code.includes('popup-closed-by-user')) return 'Google sign-in was closed before it finished.';
  if (code.includes('popup-blocked')) return 'Google sign-in popup was blocked. Allow popups for this site and retry.';
  if (code.includes('account-exists-with-different-credential')) return 'An account already exists with another sign-in method. Use that method first.';
  if (code.includes('unauthorized-domain')) return 'This domain is not authorized for Firebase sign-in.';
  if (code.includes('network-request-failed')) return 'Authentication network request failed. Check your connection and Firebase configuration, then retry.';
  if (code.includes('operation-not-allowed')) return 'Google sign-in is not enabled for this Firebase project.';
  if (code.includes('weak-password')) return 'Choose a stronger password.';
  if (code.includes('email-already-in-use')) return 'An account already exists for this email.';
  if (error?.response?.data?.detail?.code === 'OTP_DELIVERY_FAILED') return 'Verification email could not be sent. Try resending the OTP.';
  if (error?.response?.data?.detail?.code === 'OTP_RATE_LIMITED') return 'Please wait before requesting another verification code.';
  if (error?.response?.data?.detail?.code === 'ACCOUNT_EXISTS') return 'An account already exists for this email.';
  return 'Authentication failed. Please try again.';
}

function verifyHrRole(user) {
  if (!user) return 'Your HR profile is incomplete. Please complete HR registration.';
  if (user.role === 'hr' || user.role === 'admin') return '';
  if (user.role === 'candidate') {
    return 'This account is not registered as an HR account. Please use Candidate Login or create an HR account.';
  }
  return 'Your HR profile is incomplete. Please complete HR registration.';
}

export default function HrAuth({ mode = 'login' }) {
  const isSignup = mode === 'signup';
  const [form, setForm] = useState({
    fullName: '',
    email: '',
    company: '',
    title: '',
    password: '',
    confirmPassword: '',
    agreement: false,
  });
  const [loading, setLoading] = useState('');
  const [error, setError] = useState('');
  const { login, loginWithGoogle, refreshAppUser, startEmailOtp, isFirebaseConfigured, firebaseConfigError } = useAuth();
  const navigate = useNavigate();

  const registerHrProfile = async () => {
    const response = await api.post('/api/v1/auth/hr/register', {
      full_name: form.fullName.trim(),
      company: form.company.trim(),
      title: form.title.trim(),
    });
    return response.data;
  };

  const routeHr = async (newSignup = false) => {
    const user = await refreshAppUser();
    const roleError = verifyHrRole(user);
    if (roleError) {
      setError(roleError);
      return false;
    }
    if (user?.email && (user?.signup_status === 'pending_verification' || user?.email_verified === false)) {
      navigate('/verify-email', { replace: true, state: { email: user.email, returnTo: '/hr/settings?section=profile' } });
      return false;
    }
    navigate(newSignup ? '/hr/settings?section=profile' : '/hr', { replace: true });
    return true;
  };

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    if (isSignup) {
      if (!form.company.trim() || !form.title.trim() || !form.fullName.trim()) {
        setError('Your HR profile is incomplete. Please complete HR registration.');
        return;
      }
      if (form.password !== form.confirmPassword) {
        setError('Passwords do not match.');
        return;
      }
      if (!form.agreement) {
        setError('Confirm that this is an authorized HR account for your organization.');
        return;
      }
    }
    setLoading('password');
    try {
      if (isSignup) {
        await startEmailOtp({
          email: form.email,
          role: 'hr',
          full_name: form.fullName.trim(),
          display_name: form.fullName.trim(),
          company: form.company.trim(),
          title: form.title.trim(),
        });
        navigate('/verify-email', {
          replace: true,
          state: {
            signup: {
              email: form.email,
              password: form.password,
              role: 'hr',
              full_name: form.fullName.trim(),
              display_name: form.fullName.trim(),
              company: form.company.trim(),
              title: form.title.trim(),
            },
            returnTo: '/hr/settings?section=profile',
          },
        });
        return;
      } else {
        await login(form.email, form.password);
      }
      await routeHr(isSignup);
    } catch (requestError) {
      setError(friendlyHrAuthError(requestError));
    } finally {
      setLoading('');
    }
  };

  const google = async () => {
    setError('');
    if (isSignup && (!form.company.trim() || !form.title.trim())) {
      setError('Your HR profile is incomplete. Please complete HR registration.');
      return;
    }
    setLoading('google');
    try {
      await loginWithGoogle();
      if (isSignup) {
        await registerHrProfile();
      }
      await routeHr(isSignup);
    } catch (requestError) {
      setError(friendlyHrAuthError(requestError));
    } finally {
      setLoading('');
    }
  };

  return (
    <div className="min-h-screen bg-[#09090b]">
      <AuthLandingNavbar />
      <main className="flex min-h-[calc(100vh-4rem)] items-center justify-center p-4">
        <div className="glass-card w-full max-w-md p-8">
        <div className="mb-8 text-center">
          <div className="mb-5 flex justify-center">
            <BrandLogo iconClassName="h-11 w-11" wordmarkClassName="text-2xl" />
          </div>
          <h1 className="mb-2 text-2xl font-bold text-white">{isSignup ? 'Create Your HireStack Recruiter Account' : 'Login to HireStack'}</h1>
          <p className="text-sm text-zinc-400">{isSignup ? 'Register with your organization details.' : 'Use your approved HireStack Recruiter account.'}</p>
        </div>

        {!isFirebaseConfigured && (
          <div className="mb-6 rounded-xl border border-red-500/50 bg-red-500/10 px-4 py-3 text-center text-sm text-red-400">
            {firebaseConfigError}
          </div>
        )}
        {error && (
          <div className="mb-6 rounded-xl border border-red-500/50 bg-red-500/10 px-4 py-3 text-center text-sm text-red-400">
            {error}
          </div>
        )}

        <form onSubmit={submit} className="space-y-4">
          {isSignup && (
            <>
              <label className="block text-sm font-medium text-zinc-300">Full name<input className="mt-1.5 w-full rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-3 text-white focus:border-brand-500 focus:outline-none" value={form.fullName} onChange={(e) => setForm({ ...form, fullName: e.target.value })} autoComplete="name" required /></label>
              <label className="block text-sm font-medium text-zinc-300">Company/organization<input className="mt-1.5 w-full rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-3 text-white focus:border-brand-500 focus:outline-none" value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} autoComplete="organization" required /></label>
              <label className="block text-sm font-medium text-zinc-300">Job title/designation<input className="mt-1.5 w-full rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-3 text-white focus:border-brand-500 focus:outline-none" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} autoComplete="organization-title" required /></label>
            </>
          )}
          <label className="block text-sm font-medium text-zinc-300">Work email<input type="email" className="mt-1.5 w-full rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-3 text-white focus:border-brand-500 focus:outline-none" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} autoComplete="email" required /></label>
          <label className="block text-sm font-medium text-zinc-300">Password<input type="password" className="mt-1.5 w-full rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-3 text-white focus:border-brand-500 focus:outline-none" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} autoComplete={isSignup ? 'new-password' : 'current-password'} required /></label>
          {isSignup && (
            <>
              <label className="block text-sm font-medium text-zinc-300">Confirm password<input type="password" className="mt-1.5 w-full rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-3 text-white focus:border-brand-500 focus:outline-none" value={form.confirmPassword} onChange={(e) => setForm({ ...form, confirmPassword: e.target.value })} autoComplete="new-password" required /></label>
              <label className="flex items-start gap-3 rounded-lg bg-zinc-900 p-3 text-sm text-zinc-300"><input type="checkbox" className="mt-1" checked={form.agreement} onChange={(e) => setForm({ ...form, agreement: e.target.checked })} /> I confirm this HR account is for authorized recruitment work at my organization.</label>
            </>
          )}
          <button disabled={Boolean(loading) || !isFirebaseConfigured} className="interactive-surface flex w-full items-center justify-center rounded-xl border border-transparent bg-brand-500 py-3 font-medium text-white shadow-lg shadow-brand-500/20 hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-60">
            {loading === 'password' ? <Loader2 className="h-5 w-5 animate-spin" /> : isSignup ? 'Create Recruiter Account' : 'Login as Recruiter'}
          </button>
        </form>

        <div className="my-5 flex items-center gap-3 text-xs uppercase tracking-wide text-zinc-500">
          <span className="h-px flex-1 bg-zinc-800" /> OR <span className="h-px flex-1 bg-zinc-800" />
        </div>

        <button type="button" onClick={google} disabled={Boolean(loading) || !isFirebaseConfigured} className="interactive-surface flex w-full items-center justify-center gap-3 rounded-xl border border-zinc-700 bg-white px-4 py-3 font-medium text-zinc-900 hover:bg-zinc-100 focus:outline-none focus:ring-2 focus:ring-brand-500/60 disabled:cursor-not-allowed disabled:opacity-60">
          {loading === 'google' ? <Loader2 className="h-5 w-5 animate-spin" /> : <GoogleIcon />}
          Continue with Google
        </button>

        <div className="mt-5 space-y-3 text-center text-sm">
          <Link to={isSignup ? '/hr/login' : '/hr/signup'} className="block text-zinc-400 transition-colors hover:text-white">
            {isSignup ? 'Use an existing Recruiter account' : 'Create Recruiter Account'}
          </Link>
          <Link to="/login" className="block text-zinc-500 transition-colors hover:text-white">
            Candidate Portal
          </Link>
        </div>
        </div>
      </main>
      </div>
  );
}
