import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, Loader2, Trash2 } from 'lucide-react';
import { CandidateNavigation } from '../../components/candidate/CandidatePortalComponents';
import { candidateRecruitmentApi, safeList } from '../../lib/candidateRecruitmentApi';

const tabs = ['all', 'applications', 'interviews', 'messages', 'offers'];

export default function CandidateNotifications() {
  const navigate = useNavigate();
  const [active, setActive] = useState('all');
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const payload = await candidateRecruitmentApi.notifications({ category: active, unread: unreadOnly });
      setItems(safeList(payload, 'notifications'));
    } finally {
      setLoading(false);
    }
  }, [active, unreadOnly]);

  useEffect(() => {
    load();
  }, [load]);

  const openItem = async (item) => {
    if (!item.read_at) await candidateRecruitmentApi.markRead(item.id);
    navigate(item.route || '/candidate/notifications');
  };

  return (
    <div className="candidate-page mx-auto">
      <CandidateNavigation />
      <div className="mb-6 flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-white">Notifications</h1>
          <p className="mt-1 text-sm text-zinc-400">Application, interview, message, and offer updates.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => setUnreadOnly((value) => !value)} className={`rounded-lg border px-3 py-2 text-sm ${unreadOnly ? 'border-brand-500 bg-brand-500/10 text-brand-200' : 'border-zinc-700 text-zinc-300'}`}>Unread</button>
          <button type="button" onClick={async () => { await candidateRecruitmentApi.markAllRead(); await load(); }} className="rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-300 hover:border-brand-500">Mark all read</button>
        </div>
      </div>
      <div className="mb-4 flex flex-wrap gap-2">
        {tabs.map((tab) => (
          <button key={tab} type="button" onClick={() => setActive(tab)} className={`rounded-full border px-3 py-1.5 text-sm capitalize ${active === tab ? 'border-brand-500 bg-brand-500/10 text-brand-200' : 'border-zinc-800 text-zinc-400 hover:text-white'}`}>{tab}</button>
        ))}
      </div>
      {loading ? (
        <div className="glass-card flex h-44 items-center justify-center"><Loader2 className="h-6 w-6 animate-spin text-brand-400" /></div>
      ) : items.length === 0 ? (
        <div className="glass-card p-8 text-center"><Bell className="mx-auto mb-3 h-10 w-10 text-zinc-500" /><p className="font-medium text-white">No notifications</p></div>
      ) : (
        <div className="space-y-3">
          {items.map((item) => (
            <article key={item.id} className="glass-card flex flex-col gap-3 p-4 md:flex-row md:items-start md:justify-between">
              <button type="button" onClick={() => openItem(item)} className="min-w-0 flex-1 text-left">
                <div className="flex items-center gap-2">
                  {!item.read_at && <span className="h-2 w-2 rounded-full bg-brand-400" />}
                  <h2 className="truncate font-medium text-white">{item.title}</h2>
                </div>
                <p className="mt-1 text-sm text-zinc-400">{item.body}</p>
                <p className="mt-2 text-xs text-zinc-500">{item.created_at ? new Date(item.created_at).toLocaleString() : ''}</p>
              </button>
              <button type="button" onClick={async () => { await candidateRecruitmentApi.archiveNotification(item.id); await load(); }} className="inline-flex items-center gap-2 rounded-lg border border-zinc-700 px-3 py-2 text-sm text-zinc-300 hover:border-red-500 hover:text-red-300">
                <Trash2 className="h-4 w-4" /> Archive
              </button>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
