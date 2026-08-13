import React, { useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ArrowLeft, Loader2, MailCheck } from 'lucide-react';
import AuthLandingNavbar from '../components/AuthLandingNavbar';
import BrandLogo from '../components/BrandLogo';
import { useAuth } from '../context/useAuth';

function maskEmail(email) {
  const [name, domain] = String(email || '').split('@');
  if (!name || !domain) return 'your email';
  const visible = name.length <= 2 ? name[0] : `${name[0]}${'*'.repeat(Math.min(name.length - 2, 4))}${name[name.length - 1]}`;
  return `${visible}@${domain}`;
}

function friendlyOtpError(error) {
  const detail = error?.response?.data?.detail;
  const code = typeof detail === 'object' && detail !== null ? detail.code : '';
  if (code === 'OTP_RATE_LIMITED') return 'Please wait before requesting or trying another code.';
  if (code === 'OTP_DELIVERY_FAILED') return 'Verification email could not be sent. Try again later.';
  if (code === 'OTP_EXPIRED') return 'Verification code expired';
  if (code === 'OTP_INVALID') return 'Invalid verification code';
  if (code === 'ACCOUNT_EXISTS') return 'An account already exists for this email.';
  return 'Verification failed. Please try again.';
}

export default function VerifyEmail() {
  const { firebaseUser, user, loading, refreshAppUser, resendEmailOtp, verifyEmailOtp, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const signup = location.state?.signup || null;
  const email = useMemo(() => signup?.email || location.state?.email || user?.email || firebaseUser?.email || '', [firebaseUser?.email, location.state?.email, signup?.email, user?.email]);
  const returnTo = useMemo(() => location.state?.returnTo || (user?.role === 'hr' ? '/hr' : '/candidate/settings?onboarding=1&section=profile'), [location.state?.returnTo, user?.role]);
  const [otp, setOtp] = useState('');
  const [secondsLeft, setSecondsLeft] = useState(300);
  const [cooldown, setCooldown] = useState(60);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('Verification code sent. Check your inbox.');

  useEffect(() => {
    if (!loading && !email) navigate('/login', { replace: true });
  }, [email, loading, navigate]);

  useEffect(() => {
    const interval = window.setInterval(() => {
      setSecondsLeft((value) => Math.max(0, value - 1));
      setCooldown((value) => Math.max(0, value - 1));
    }, 1000);
    return () => window.clearInterval(interval);
  }, []);

  useEffect(() => {
    if (user?.email_verified) navigate(returnTo, { replace: true });
  }, [navigate, returnTo, user?.email_verified]);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    if (!/^\d{6}$/.test(otp)) {
      setError('Enter the 6-digit verification code.');
      return;
    }
    setBusy('verify');
    try {
      if (!signup?.password) {
        setError('Please restart signup to complete verification.');
        return;
      }
      await verifyEmailOtp({ ...signup, email, otp });
      await refreshAppUser();
      navigate(returnTo, { replace: true });
    } catch (requestError) {
      setError(friendlyOtpError(requestError));
    } finally {
      setBusy('');
    }
  };

  const resend = async () => {
    setError('');
    setNotice('');
    setBusy('resend');
    try {
      const result = await resendEmailOtp(signup || { email });
      setSecondsLeft(300);
      setCooldown(result.cooldown_seconds || 60);
      setNotice(result.message || 'Verification code sent.');
    } catch (requestError) {
      setError(friendlyOtpError(requestError));
    } finally {
      setBusy('');
    }
  };

  const minutes = Math.floor(secondsLeft / 60);
  const seconds = String(secondsLeft % 60).padStart(2, '0');

  return (
    <div className="min-h-screen bg-[#09090b]">
      <AuthLandingNavbar />
      <main className="flex min-h-[calc(100vh-4rem)] items-center justify-center p-4">
        <div className="glass-card w-full max-w-md p-8">
          <div className="mb-8 text-center">
            <div className="mb-5 flex justify-center">
              <BrandLogo iconClassName="h-11 w-11" wordmarkClassName="text-2xl" />
            </div>
            <MailCheck className="mx-auto mb-4 h-9 w-9 text-brand-300" />
            <h1 className="mb-2 text-2xl font-bold text-white">Verify your email</h1>
            <p className="text-sm text-zinc-400">We sent a 6-digit verification code to {maskEmail(email)}.</p>
          </div>

          {notice && <div className="mb-5 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-3 text-center text-sm text-emerald-300">{notice}</div>}
          {error && <div className="mb-5 rounded-xl border border-red-500/50 bg-red-500/10 px-4 py-3 text-center text-sm text-red-400">{error}</div>}

          <form onSubmit={submit} className="space-y-5">
            <label className="block text-sm font-medium text-zinc-300">
              Verification code
              <input
                inputMode="numeric"
                pattern="[0-9]{6}"
                maxLength={6}
                value={otp}
                onChange={(event) => setOtp(event.target.value.replace(/\D/g, '').slice(0, 6))}
                className="mt-1.5 w-full rounded-xl border border-zinc-700 bg-zinc-900 px-4 py-3 text-center text-2xl tracking-[0.35em] text-white focus:border-brand-500 focus:outline-none"
                placeholder="000000"
                required
              />
            </label>
            <div className="flex items-center justify-between text-sm text-zinc-400">
              <span>Expires in {minutes}:{seconds}</span>
              <button type="button" onClick={resend} disabled={Boolean(busy) || cooldown > 0} className="text-brand-300 hover:text-brand-200 disabled:cursor-not-allowed disabled:text-zinc-600">
                {busy === 'resend' ? 'Sending...' : cooldown > 0 ? `Resend in ${cooldown}s` : 'Resend OTP'}
              </button>
            </div>
            <button type="submit" disabled={Boolean(busy) || otp.length !== 6} className="flex w-full items-center justify-center rounded-xl border border-transparent bg-brand-500 py-3 font-medium text-white shadow-lg shadow-brand-500/20 hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-60">
              {busy === 'verify' ? <Loader2 className="h-5 w-5 animate-spin" /> : 'Verify OTP'}
            </button>
          </form>

          <button type="button" onClick={logout} className="mt-5 flex w-full items-center justify-center gap-2 text-sm text-zinc-500 transition-colors hover:text-white">
            <ArrowLeft className="h-4 w-4" /> Change email
          </button>
          <Link to="/login" className="mt-3 block text-center text-sm text-zinc-600 hover:text-zinc-300">Back to login</Link>
        </div>
      </main>
    </div>
  );
}
