import React, { useCallback, useEffect, useState } from 'react';
import { Mail, Loader2 } from 'lucide-react';
import { CandidateNavigation } from '../../components/candidate/CandidatePortalComponents';
import { candidateRecruitmentApi, safeList } from '../../lib/candidateRecruitmentApi';

export default function CandidateMessages() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const payload = await candidateRecruitmentApi.messages();
      setItems(safeList(payload, 'messages'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="candidate-page mx-auto">
      <CandidateNavigation />
      <h1 className="text-2xl font-semibold text-white">Messages</h1>
      <p className="mt-1 text-sm text-zinc-400">Messages sent by HR for your applications.</p>
      {loading ? (
        <div className="glass-card mt-6 flex h-44 items-center justify-center"><Loader2 className="h-6 w-6 animate-spin text-brand-400" /></div>
      ) : items.length === 0 ? (
        <div className="glass-card mt-6 p-8 text-center"><Mail className="mx-auto mb-3 h-10 w-10 text-zinc-500" /><p className="font-medium text-white">No messages yet</p></div>
      ) : (
        <div className="mt-6 space-y-4">
          {items.map((item) => (
            <article key={item.id} className="glass-card p-5">
              <div className="flex flex-col gap-1 md:flex-row md:items-start md:justify-between">
                <div>
                  <h2 className="font-semibold text-white">{item.subject}</h2>
                  <p className="text-sm text-zinc-500">{item.job?.title || 'Application'} {item.job?.public_job_id ? `- ${item.job.public_job_id}` : ''}</p>
                </div>
                <p className="text-xs text-zinc-500">{item.created_at ? new Date(item.created_at).toLocaleString() : ''}</p>
              </div>
              <p className="mt-4 whitespace-pre-wrap rounded-lg border border-zinc-800 bg-zinc-950 p-4 text-sm leading-6 text-zinc-300">{item.body}</p>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
