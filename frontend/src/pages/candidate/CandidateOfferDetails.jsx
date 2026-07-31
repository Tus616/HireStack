import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Loader2 } from 'lucide-react';
import { CandidateNavigation, StatusBadge } from '../../components/candidate/CandidatePortalComponents';
import { candidateRecruitmentApi } from '../../lib/candidateRecruitmentApi';

export default function CandidateOfferDetails() {
  const { offerId } = useParams();
  const [offer, setOffer] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setOffer(await candidateRecruitmentApi.offer(offerId));
    } finally {
      setLoading(false);
    }
  }, [offerId]);

  useEffect(() => {
    load();
  }, [load]);

  const respond = async (action) => {
    setBusy(true);
    try {
      const next = action === 'accept'
        ? await candidateRecruitmentApi.acceptOffer(offerId)
        : await candidateRecruitmentApi.rejectOffer(offerId);
      setOffer(next);
    } finally {
      setBusy(false);
    }
  };

  const actionable = ['SENT', 'VIEWED'].includes((offer?.status || '').toUpperCase());

  return (
    <div className="candidate-page mx-auto">
      <CandidateNavigation />
      <Link to="/candidate/offers" className="mb-6 inline-flex items-center text-sm text-zinc-400 hover:text-white"><ArrowLeft className="mr-2 h-4 w-4" />Offers</Link>
      {loading ? (
        <div className="glass-card flex h-44 items-center justify-center"><Loader2 className="h-6 w-6 animate-spin text-brand-400" /></div>
      ) : (
        <section className="glass-card p-6">
          <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
            <div>
              <h1 className="text-2xl font-semibold text-white">{offer?.designation || offer?.job?.title || 'Offer'}</h1>
              <p className="mt-1 text-sm text-zinc-400">{offer?.job?.title || 'Application'} {offer?.job?.public_job_id ? `- ${offer.job.public_job_id}` : ''}</p>
            </div>
            <StatusBadge status={offer?.status} />
          </div>
          <div className="mt-5 grid gap-3 text-sm text-zinc-400 md:grid-cols-3">
            <div>Department: <span className="text-zinc-200">{offer?.department || 'N/A'}</span></div>
            <div>Location: <span className="text-zinc-200">{offer?.location || 'N/A'}</span></div>
            <div>Joining: <span className="text-zinc-200">{offer?.joining_date || 'N/A'}</span></div>
          </div>
          <div className="mt-5 whitespace-pre-wrap rounded-lg border border-zinc-800 bg-zinc-950 p-4 text-sm leading-6 text-zinc-300">
            {offer?.document_text || 'Offer details will appear here when HR sends them.'}
          </div>
          {actionable && (
            <div className="mt-5 flex flex-wrap gap-2">
              <button disabled={busy} type="button" onClick={() => respond('accept')} className="rounded-lg bg-brand-500 px-4 py-2 text-sm text-white hover:bg-brand-600 disabled:opacity-60">Accept</button>
              <button disabled={busy} type="button" onClick={() => respond('reject')} className="rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-200 hover:border-red-500 hover:text-red-300 disabled:opacity-60">Reject</button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
