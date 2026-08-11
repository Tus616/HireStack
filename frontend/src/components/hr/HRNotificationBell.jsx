import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, CheckCheck } from 'lucide-react';
import { hrApi } from '../../lib/hrRecruitmentApi';

function safeItems(payload) {
  return Array.isArray(payload?.notifications) ? payload.notifications : [];
}

export default function HRNotificationBell() {
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [count, setCount] = useState(0);
  const [items, setItems] = useState([]);
  const rootRef = useRef(null);

  const refreshCount = useCallback(async () => {
    try {
      const payload = await hrApi.unreadCount();
      setCount(payload.unread_count || 0);
    } catch {
      setCount(0);
    }
  }, []);

  const loadPreview = useCallback(async () => {
    try {
      const payload = await hrApi.notifications({ unread: false });
      setItems(safeItems(payload).slice(0, 6));
      await refreshCount();
    } catch {
      setItems([]);
    }
  }, [refreshCount]);

  useEffect(() => {
    refreshCount();
  }, [refreshCount]);

  useEffect(() => {
    if (!open) return undefined;
    const handleClick = (event) => {
      if (!rootRef.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, [open]);

  const openNotification = async (item) => {
    if (!item.read_at) await hrApi.markNotificationRead(item.id);
    setOpen(false);
    refreshCount();
    if (item.route) navigate(item.route);
  };

  const markRead = async (item) => {
    await hrApi.markNotificationRead(item.id);
    await loadPreview();
  };

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        onClick={() => {
          const next = !open;
          setOpen(next);
          if (next) loadPreview();
        }}
        className="interactive-surface relative inline-flex h-10 w-10 items-center justify-center rounded-lg border border-transparent bg-zinc-800 text-zinc-200 hover:bg-zinc-700 hover:text-white focus:outline-none focus:ring-2 focus:ring-brand-500/60"
        aria-label="HR notifications"
      >
        <Bell className="h-4 w-4" />
        {count > 0 && (
          <span className="absolute -right-1 -top-1 min-w-5 rounded-full bg-brand-500 px-1.5 py-0.5 text-[10px] font-semibold text-white">
            {count > 99 ? '99+' : count}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-[60] mt-2 w-80 rounded-lg border border-zinc-800 bg-zinc-950 p-3 shadow-2xl shadow-black/40">
          <div className="mb-2 flex items-center justify-between gap-3">
            <p className="text-sm font-semibold text-white">Notifications</p>
            <button
              type="button"
              onClick={async () => {
                await hrApi.markAllNotificationsRead();
                await loadPreview();
              }}
              className="inline-flex items-center gap-1 text-xs text-zinc-400 transition-colors hover:text-white"
            >
              <CheckCheck className="h-3.5 w-3.5" /> Mark all read
            </button>
          </div>
          <div className="max-h-80 space-y-2 overflow-y-auto">
            {items.length ? items.map((item) => (
              <div key={item.id} className="interactive-surface rounded-lg border border-zinc-800 bg-zinc-900/60 p-3">
                <div className="flex items-start gap-2">
                  {!item.read_at && <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-brand-400" />}
                  <button type="button" onClick={() => openNotification(item)} className="min-w-0 flex-1 text-left">
                    <p className="truncate text-sm font-medium text-white">{item.title}</p>
                    <p className="mt-1 line-clamp-2 text-xs text-zinc-400">{item.body}</p>
                  </button>
                </div>
                {!item.read_at && (
                  <div className="mt-2 flex justify-end">
                    <button type="button" onClick={() => markRead(item)} className="text-xs text-zinc-400 transition-colors hover:text-white">
                      Mark read
                    </button>
                  </div>
                )}
              </div>
            )) : (
              <p className="rounded-lg border border-zinc-800 p-4 text-sm text-zinc-400">No notifications yet.</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
