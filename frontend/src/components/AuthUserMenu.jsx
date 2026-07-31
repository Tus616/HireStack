import React, { useContext, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ChevronDown, LogOut, Settings, UserCircle } from 'lucide-react';
import { useAuth } from '../context/useAuth';
import { CandidatePortalContext } from '../context/CandidatePortalContextObject';
import { hrApi } from '../lib/hrRecruitmentApi';

export default function AuthUserMenu({ compact = false }) {
  const { user, logout, refreshAppUser } = useAuth();
  const candidatePortal = useContext(CandidatePortalContext);
  const [open, setOpen] = useState(false);
  const [hrPhoto, setHrPhoto] = useState('');
  const [hrPhotoVersion, setHrPhotoVersion] = useState(0);
  const menuRef = useRef(null);
  const label = candidatePortal?.candidateName || user?.display_name || user?.email?.split('@')?.[0] || user?.role || 'User';

  useEffect(() => {
    if (!open) return undefined;
    const handleClick = (event) => {
      if (!menuRef.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, [open]);

  useEffect(() => {
    const refreshHrPhoto = () => setHrPhotoVersion((value) => value + 1);
    window.addEventListener('hr-profile-picture-updated', refreshHrPhoto);
    return () => window.removeEventListener('hr-profile-picture-updated', refreshHrPhoto);
  }, []);

  useEffect(() => {
    if (user?.role !== 'hr' || !String(user?.photo_url || '').includes('/hr/settings/profile-picture/view')) {
      setHrPhoto('');
      return undefined;
    }
    let url = '';
    let active = true;
    hrApi.profilePictureBlob()
      .then((blob) => {
        if (!active) return;
        url = URL.createObjectURL(blob);
        setHrPhoto(url);
      })
      .catch(() => {
        setHrPhoto('');
        refreshAppUser?.();
      });
    return () => {
      active = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [hrPhotoVersion, refreshAppUser, user?.photo_url, user?.role]);

  const initials = label.slice(0, 1).toUpperCase();
  const settingsLabel = user?.role === 'hr' ? 'HR Settings' : 'Settings';
  const protectedHrPhoto = user?.role === 'hr' && String(user?.photo_url || '').includes('/hr/settings/profile-picture/view');
  const avatarPhoto = candidatePortal?.candidatePhoto || hrPhoto || (protectedHrPhoto ? '' : user?.photo_url);

  return (
    <div ref={menuRef} className="relative inline-flex text-sm text-zinc-400">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Open profile menu"
        title={compact ? label : undefined}
        className={`inline-flex items-center justify-center rounded-lg bg-zinc-800 text-zinc-200 transition-colors hover:bg-zinc-700 hover:text-white focus:outline-none focus:ring-2 focus:ring-brand-500/60 ${compact ? 'h-10 w-10 p-0' : 'gap-2 px-3 py-2'}`}
      >
        <span className="flex h-7 w-7 shrink-0 items-center justify-center overflow-hidden rounded-full bg-brand-500/15 text-xs font-semibold text-brand-200">
          {avatarPhoto ? <img src={avatarPhoto} alt="" className="h-full w-full rounded-full object-cover" /> : initials || <UserCircle className="h-4 w-4" />}
        </span>
        {!compact && <span className="hidden max-w-32 truncate sm:inline md:max-w-44">{label}</span>}
        {!compact && <ChevronDown className="h-4 w-4 shrink-0" />}
      </button>
      {open && (
        <div role="menu" className="absolute right-0 top-full z-[60] mt-2 w-64 rounded-lg border border-zinc-800 bg-zinc-950 p-2 shadow-2xl">
          <div className="border-b border-zinc-800 px-3 py-2">
            <p className="text-xs uppercase tracking-wide text-zinc-500">Signed in</p>
            <p className="mt-1 truncate text-sm font-medium text-zinc-100">{label}</p>
            {(candidatePortal?.candidateEmail || user?.email) && <p className="mt-1 truncate text-xs text-zinc-500">{candidatePortal?.candidateEmail || user.email}</p>}
          </div>
          {user?.role === 'hr' ? (
            <Link
              to="/hr/settings"
              role="menuitem"
              onClick={() => setOpen(false)}
              className="mt-2 inline-flex w-full items-center rounded-md px-3 py-2 text-left text-sm text-zinc-300 transition-colors hover:bg-zinc-900 hover:text-white focus:outline-none focus:ring-2 focus:ring-brand-500/60"
            >
              <Settings className="mr-2 h-4 w-4" />
              {settingsLabel}
            </Link>
          ) : (
            <Link
              to="/candidate/settings"
              role="menuitem"
              onClick={() => setOpen(false)}
              className="mt-2 inline-flex w-full items-center rounded-md px-3 py-2 text-left text-sm text-zinc-300 transition-colors hover:bg-zinc-900 hover:text-white focus:outline-none focus:ring-2 focus:ring-brand-500/60"
            >
              <Settings className="mr-2 h-4 w-4" />
              {settingsLabel}
            </Link>
          )}
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              logout();
            }}
            className="mt-2 inline-flex w-full items-center rounded-md px-3 py-2 text-left text-sm text-zinc-300 transition-colors hover:bg-zinc-900 hover:text-white focus:outline-none focus:ring-2 focus:ring-brand-500/60"
          >
            <LogOut className="mr-2 h-4 w-4" />
            Logout
          </button>
        </div>
      )}
    </div>
  );
}
