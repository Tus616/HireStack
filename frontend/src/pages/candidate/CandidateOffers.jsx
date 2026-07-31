import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Inbox, Loader2 } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { candidateRecruitmentApi, safeList } from '../../lib/candidateRecruitmentApi';

export default function CandidateOffers() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const payload = await candidateRecruitmentApi.offers();
      setItems(safeList(payload, 'offers'));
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
      <h1 className="text-2xl font-semibold text-white">Offers</h1>
      <p className="mt-1 text-sm text-zinc-400">Review and respond to candidate-visible offers.</p>
      {loading ? (
        <div className="glass-card mt-6 flex h-44 items-center justify-center"><Loader2 className="h-6 w-6 animate-spin text-brand-400" /></div>
      ) : items.length === 0 ? (
        <div className="glass-card mt-6 p-8 text-center"><Inbox className="mx-auto mb-3 h-10 w-10 text-zinc-500" /><p className="font-medium text-white">No offers yet</p></div>
      ) : (
        <div className="mt-6 grid gap-4 lg:grid-cols-2">
          {items.map((item) => (
            <article key={item.id} className="glass-card p-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="font-semibold text-white">{item.designation || item.job?.title || 'Offer'}</h2>
                  <p className="text-sm text-zinc-500">{item.job?.public_job_id || ''}</p>
                </div>
                <StatusBadge status={item.status} />
              </div>
              <p className="mt-3 text-sm text-zinc-400">{item.location || 'Location pending'} - {item.employment_type || 'Employment type pending'}</p>
              <Link to={`/candidate/offers/${item.id}`} className="mt-5 inline-flex rounded-lg bg-brand-500 px-3 py-2 text-sm text-white hover:bg-brand-600">View Offer</Link>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
