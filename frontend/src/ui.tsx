import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { api, type Status } from './api';

export function useLoad<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState('');
  const reload = useCallback(() => {
    if (!path) return;
    let live = true;
    setError('');
    api<T>(path).then((d) => live && setData(d), (e) => live && setError(e.message));
    return () => { live = false; };
  }, [path]);
  useEffect(() => { setData(null); return reload(); }, [reload]);
  return { data, error, reload };
}

export function Page({ title, intro, actions, children }: { title: string; intro?: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="mx-auto max-w-6xl px-5 py-8 md:px-10">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div><h1 className="text-2xl font-semibold tracking-tight">{title}</h1>{intro && <p className="mt-1 max-w-2xl text-sm text-muted">{intro}</p>}</div>
        {actions}
      </header>
      {children}
    </div>
  );
}

export const ErrorBox = ({ text }: { text: string }) => text ? <p role="alert" className="mb-4 rounded-md border border-[#e3b4ae] bg-[#fcefed] px-4 py-3 text-sm text-[#7d2117]">{text}</p> : null;
export const Loading = () => <p role="status" className="py-8 text-sm text-muted">Loading…</p>;

const STATUS: Record<Status, [string, string]> = {
  Applicable: ['✓', 'bg-[#dff1e4] text-[#14532b]'], Conditional: ['?', 'bg-[#fdf0cf] text-[#6b4700]'], 'Not established': ['–', 'bg-[#e8ebea] text-[#3f4a46]'],
};
export function StatusChip({ status }: { status: Status }) {
  const [icon, cls] = STATUS[status];
  return <span className={`inline-flex shrink-0 items-center gap-1.5 rounded px-2 py-0.5 text-xs font-semibold whitespace-nowrap ${cls}`}><span aria-hidden>{icon}</span>{status}</span>;
}
export const AuthorityChip = ({ authority }: { authority: string }) =>
  <span className={`rounded border px-1.5 py-0.5 text-xs font-medium whitespace-nowrap ${authority === 'official' ? 'border-brand bg-brand text-white' : 'border-[#b9c5bf] text-muted'}`}>{authority === 'official' ? 'Official' : 'Secondary'}</span>;

export const ANSWER: Record<string, string> = {
  answered: 'Answered', insufficient_information: 'More company details needed', insufficient_evidence: 'Not enough evidence', out_of_scope: 'Outside scope', failed: 'Failed',
};
export const answerLabel = (r: { status: string; answer_status: string | null }) => ANSWER[r.answer_status ?? r.status] ?? r.status;
export const when = (s: string) => new Date(s).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
export const day = (s: string) => new Date(s.length === 10 ? s + 'T00:00:00' : s).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
