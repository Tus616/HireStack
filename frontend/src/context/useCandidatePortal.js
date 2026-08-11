import { useContext } from 'react';
import { CandidatePortalContext } from './CandidatePortalContextObject';

export function useCandidatePortal() {
  const context = useContext(CandidatePortalContext);
  if (!context) {
    throw new Error('useCandidatePortal must be used inside CandidatePortalProvider');
  }
  return context;
}
