import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { useAuth } from '../context/useAuth';
import AuthLandingNavbar from '../components/AuthLandingNavbar';
import BrandLogo from '../components/BrandLogo';

function friendlyAuthError(error) {
  const code = error?.code || '';
  if (code.includes('popup-closed-by-user')) return 'Google sign-in was closed before it finished.';
  if (code.includes('popup-blocked')) return 'Google sign-in popup was blocked. Allow popups for this site and retry.';
  if (code.includes('account-exists-with-different-credential')) return 'An account already exists with another sign-in method. Use that method first.';
  if (code.includes('unauthorized-domain')) return 'This domain is not authorized for Firebase sign-in.';
  if (code.includes('network-request-failed')) return 'Authentication network request failed. Check your connection and Firebase configuration, then retry.';
  if (code.includes('email-already-in-use')) return 'An account already exists for this email.';
  if (code.includes('invalid-credential') || code.includes('wrong-password') || code.includes('user-not-found')) return 'Invalid email or password.';
  if (code.includes('weak-password')) return 'Choose a stronger password.';
  if (code.includes('invalid-email')) return 'Enter a valid email address.';
  if (code.includes('operation-not-allowed')) return 'Google sign-in is not enabled for this Firebase project.';
  if (error?.response?.data?.detail?.code === 'OTP_DELIVERY_FAILED') return 'Verification email could not be sent. Try resending the OTP.';
  if (error?.response?.data?.detail?.code === 'OTP_RATE_LIMITED') return 'Please wait before requesting another verification code.';
  if (error?.response?.data?.detail?.code === 'ACCOUNT_EXISTS') return 'An account already exists for this email.';
  if (error?.response?.status === 503) return 'Authentication backend is temporarily unavailable.';
  return 'Authentication failed. Please try again.';
}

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

export default function Login() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [mode, setMode] = useState('signin');
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [resetLoading, setResetLoading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const { login, loginWithGoogle, refreshAppUser, startEmailOtp, resetPassword, isFirebaseConfigured, firebaseConfigError } = useAuth();
  const navigate = useNavigate();

  const routeCandidate = (user, isSignup) => {
    if (user?.role !== 'candidate') {
      setError('This account is not registered as a Candidate account. Please use HR Login if this is an HR account.');
      return;
    }
    if (user?.email && (user?.signup_status === 'pending_verification' || user?.email_verified === false)) {
      navigate('/verify-email', { replace: true, state: { email: user.email, returnTo: '/candidate/settings?onboarding=1&section=profile' } });
      return;
    }
    if (isSignup || user?.onboarding_completed === false) {
      navigate('/candidate/settings?onboarding=1&section=profile');
    } else {
      navigate('/candidate');
    }
  };

  const handleLogin = async (event) => {
    event.preventDefault();
    setError('');
    setNotice('');
    setLoading(true);

    try {
      if (mode === 'register') {
        await startEmailOtp({ email, role: 'candidate' });
        navigate('/verify-email', {
          replace: true,
          state: {
            signup: { email, password, role: 'candidate' },
            returnTo: '/candidate/settings?onboarding=1&section=profile',
          },
        });
        return;
      } else {
        await login(email, password);
      }

      const user = await refreshAppUser();
      routeCandidate(user, mode === 'register');
    } catch (err) {
      setError(friendlyAuthError(err));
    } finally {
      setLoading(false);
    }
  };

  const handleGoogle = async () => {
    setError('');
    setNotice('');
    setGoogleLoading(true);
    try {
      await loginWithGoogle();
      const user = await refreshAppUser();
      routeCandidate(user, mode === 'register' || user?.onboarding_completed === false);
    } catch (err) {
      setError(friendlyAuthError(err));
    } finally {
      setGoogleLoading(false);
    }
  };

  const handleResetPassword = async () => {
    setError('');
    setNotice('');
    if (!email.trim()) {
      setError('Enter your email address first.');
      return;
    }
    setResetLoading(true);
    try {
      await resetPassword(email.trim());
      setNotice('If an account exists for that email, a password reset link has been sent.');
    } catch (err) {
      setError(friendlyAuthError(err));
    } finally {
      setResetLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#09090b]">
      <AuthLandingNavbar />
      <main className="flex min-h-[calc(100vh-4rem)] items-center justify-center p-4">
        <div className="glass-card w-full max-w-md p-8">
        <div className="text-center mb-8">
          <div className="mb-5 flex justify-center">
            <BrandLogo iconClassName="h-11 w-11" wordmarkClassName="text-2xl" />
          </div>
          <h1 className="text-2xl font-bold text-white mb-2">{mode === 'register' ? 'Create Your HireStack Account' : 'Welcome Back to HireStack'}</h1>
          <p className="text-zinc-400">{mode === 'register' ? 'Create your HireStack Candidate account' : 'Sign in to HireStack Candidate'}</p>
        </div>

        {!isFirebaseConfigured && (
          <div className="bg-red-500/10 border border-red-500/50 text-red-400 px-4 py-3 rounded-xl mb-6 text-sm text-center">
            {firebaseConfigError}
          </div>
        )}

        {error && (
          <div className="bg-red-500/10 border border-red-500/50 text-red-400 px-4 py-3 rounded-xl mb-6 text-sm text-center">
            {error}
          </div>
        )}
        {notice && (
          <div className="mb-6 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-center text-sm text-emerald-300">
            {notice}
          </div>
        )}

        <form onSubmit={handleLogin} className="space-y-5">
          <div>
            <label className="block text-sm font-medium text-zinc-300 mb-1.5">Email</label>
            <input
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              autoComplete="email"
              className="w-full bg-zinc-900 border border-zinc-700 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-brand-500 transition-colors"
              placeholder="you@example.com"
              required
            />
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label className="block text-sm font-medium text-zinc-300">Password</label>
              {mode === 'signin' && (
                <button type="button" onClick={handleResetPassword} disabled={resetLoading || !isFirebaseConfigured} className="text-xs text-brand-300 hover:text-brand-200 disabled:text-zinc-600">
                  {resetLoading ? 'Sending...' : 'Forgot password?'}
                </button>
              )}
            </div>
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
              className="w-full bg-zinc-900 border border-zinc-700 rounded-xl px-4 py-3 text-white focus:outline-none focus:border-brand-500 transition-colors"
              placeholder="Password"
              required
            />
          </div>

          <button
            type="submit"
            disabled={loading || googleLoading || resetLoading || !isFirebaseConfigured}
            className="w-full bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white py-3 rounded-xl font-medium flex items-center justify-center transition-colors shadow-lg shadow-brand-500/20 mt-6"
          >
            {loading ? <Loader2 className="w-5 h-5 animate-spin" /> : mode === 'register' ? 'Create Account' : 'Sign In'}
          </button>
        </form>

        <div className="my-5 flex items-center gap-3 text-xs uppercase tracking-wide text-zinc-500">
          <span className="h-px flex-1 bg-zinc-800" /> OR <span className="h-px flex-1 bg-zinc-800" />
        </div>

        <button
          type="button"
          onClick={handleGoogle}
          disabled={loading || googleLoading || resetLoading || !isFirebaseConfigured}
          className="flex w-full items-center justify-center gap-3 rounded-xl border border-zinc-700 bg-white px-4 py-3 font-medium text-zinc-900 transition-colors hover:bg-zinc-100 focus:outline-none focus:ring-2 focus:ring-brand-500/60 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {googleLoading ? <Loader2 className="h-5 w-5 animate-spin" /> : <GoogleIcon />}
          Continue with Google
        </button>

        <button
          type="button"
          onClick={() => {
            setMode(mode === 'signin' ? 'register' : 'signin');
            setError('');
          }}
          className="mt-5 w-full text-sm text-zinc-400 hover:text-white transition-colors"
        >
          {mode === 'signin' ? 'Create a HireStack Candidate account' : 'Use an existing account'}
        </button>
        <Link to="/hr/login" className="mt-3 block text-center text-sm text-zinc-500 transition-colors hover:text-white">
          Recruiter Portal
        </Link>
        </div>
      </main>
      </div>
  );
}
