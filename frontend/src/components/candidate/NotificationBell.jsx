import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Bell, CheckCheck } from 'lucide-react';
import { candidateRecruitmentApi, safeList } from '../../lib/candidateRecruitmentApi';

export default function NotificationBell() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [count, setCount] = useState(0);
  const [items, setItems] = useState([]);

  const refreshCount = useCallback(async () => {
    try {
      const payload = await candidateRecruitmentApi.unreadCount();
      setCount(payload.unread_count || 0);
    } catch {
      setCount(0);
    }
  }, []);

  const loadPreview = useCallback(async () => {
    try {
      const payload = await candidateRecruitmentApi.notifications({ unread: false });
      setItems(safeList(payload, 'notifications').slice(0, 5));
      await refreshCount();
    } catch {
      setItems([]);
    }
  }, [refreshCount]);

  useEffect(() => {
    refreshCount();
  }, [refreshCount]);

  const handleOpen = async (item) => {
    if (!item.read_at) await candidateRecruitmentApi.markRead(item.id);
    setOpen(false);
    refreshCount();
    navigate(item.route || '/candidate/notifications');
  };

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => {
          const next = !open;
          setOpen(next);
          if (next) loadPreview();
        }}
        className="relative inline-flex h-10 w-10 items-center justify-center rounded-lg bg-zinc-800 text-zinc-200 transition-colors hover:bg-zinc-700 hover:text-white focus:outline-none focus:ring-2 focus:ring-brand-500/60"
        aria-label="Notifications"
      >
        <Bell className="h-4 w-4" />
        {count > 0 && (
          <span className="absolute -right-1 -top-1 min-w-5 rounded-full bg-brand-500 px-1.5 py-0.5 text-[10px] font-semibold text-white">
            {count > 99 ? '99+' : count}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-50 mt-2 w-80 rounded-lg border border-zinc-800 bg-zinc-950 p-3 shadow-2xl shadow-black/40">
          <div className="mb-2 flex items-center justify-between">
            <p className="text-sm font-semibold text-white">Notifications</p>
            <button
              type="button"
              onClick={async () => {
                await candidateRecruitmentApi.markAllRead();
                await loadPreview();
              }}
              className="inline-flex items-center gap-1 text-xs text-zinc-400 hover:text-white"
            >
              <CheckCheck className="h-3.5 w-3.5" /> Mark read
            </button>
          </div>
          <div className="max-h-80 space-y-2 overflow-y-auto">
            {items.length ? items.map((item) => (
              <button key={item.id} type="button" onClick={() => handleOpen(item)} className="block w-full rounded-lg border border-zinc-800 bg-zinc-900/60 p-3 text-left hover:border-zinc-600">
                <div className="flex items-start gap-2">
                  {!item.read_at && <span className="mt-1.5 h-2 w-2 rounded-full bg-brand-400" />}
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-white">{item.title}</p>
                    <p className="mt-1 line-clamp-2 text-xs text-zinc-400">{item.body}</p>
                  </div>
                </div>
              </button>
            )) : (
              <p className="rounded-lg border border-zinc-800 p-4 text-sm text-zinc-400">No notifications yet.</p>
            )}
          </div>
          <Link to="/candidate/notifications" onClick={() => setOpen(false)} className="mt-3 block rounded-lg border border-zinc-700 px-3 py-2 text-center text-sm text-zinc-200 hover:border-brand-500 hover:text-white">
            View all notifications
          </Link>
        </div>
      )}
    </div>
  );
}
