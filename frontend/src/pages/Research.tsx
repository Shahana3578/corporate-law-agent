import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { api, type Run, type Status } from '../api';
import { useCompanies } from '../main';
import { answerLabel, Page, StatusChip } from '../ui';

type Turn = { question: string; run?: Run; error?: string };
const SAMPLES = ['Which corporate acts and compliance requirements apply to our company?', 'Does CSR apply to us?', 'Which rules changed recently?', 'Do we need a whole-time company secretary?', 'Do we need a safety committee in our factory?', 'What does section 999 of the Companies Act require?'];

export function Research() {
  const { current } = useCompanies();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (turns.length) end.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }, [turns]);

  async function ask(question: string) {
    if (busy || question.trim().length < 3) return;
    setBusy(true); setText('');
    setTurns((t) => [...t, { question }]);
    const done = (x: Partial<Turn>) => setTurns((t) => t.map((v, i) => (i === t.length - 1 ? { ...v, ...x } : v)));
    try { done({ run: await api<Run>('/research', 'POST', { question, company_id: current?.id }) }); }
    catch (e) { done({ error: (e as Error).message }); }
    setBusy(false);
  }
  return (
    <Page title="AI legal research" intro={current ? `Answers use the profile of ${current.name}.` : 'No company is selected, so answers will be general.'}>
      {!turns.length && <div className="mb-6"><p className="mb-3 text-sm font-medium">Try one of these</p><div className="flex flex-wrap gap-2">{SAMPLES.map((s) => <button key={s} className="btn-quiet text-left" onClick={() => ask(s)}>{s}</button>)}</div></div>}
      <div className="space-y-6" aria-live="polite">{turns.map((t, i) => (
        <article key={i}>
          <p className="ml-auto w-fit max-w-[85%] rounded-lg bg-brand px-4 py-3 text-sm text-white">{t.question}</p>
          <div className="panel mt-3 max-w-[92%] p-5 text-sm">
            {t.error ? <p className="text-[#7d2117]">{t.error}</p> : !t.run ? <Waiting /> : <Answer run={t.run} />}
          </div>
        </article>))}<div ref={end} /></div>
      <form className="sticky bottom-0 mt-6 flex gap-3 bg-page py-4" onSubmit={(e: FormEvent) => { e.preventDefault(); ask(text); }}>
        <label htmlFor="q" className="sr-only">Your question</label>
        <input id="q" className="field mt-0" value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} placeholder="Ask about a law, a limit or a filing" />
        <button className="btn" disabled={busy || text.trim().length < 3}>{busy ? 'Working…' : 'Ask'}</button>
      </form>
    </Page>
  );
}

function Answer({ run }: { run: Run }) {
  const live = run.requirements.filter((r) => r.instrument_status === 'in_force');
  const missing = run.result?.missing_information ?? [];
  const count = (s: Status) => live.filter((r) => r.status === s).length;
  return <>
    <p className="mb-2 font-semibold">{answerLabel(run)}</p>
    <ul className="space-y-2">{run.result?.summary.map((s, i) => <li key={i}>{s.text} {s.requirement_ids.slice(0, 6).map((id) => <Link key={id} className="link mr-1 inline-block text-xs" to={`/results/${run.id}#${id}`}>{id}</Link>)}</li>)}</ul>
    {live.length > 0 && <div className="mt-4 flex flex-wrap gap-3">{(['Applicable', 'Conditional', 'Not established'] as Status[]).map((s) => <span key={s} className="flex items-center gap-2"><StatusChip status={s} />{count(s)}</span>)}</div>}
    {missing.length > 0 && <p className="mt-4">Add these to settle more answers: {missing.map((m) => m.label.toLowerCase()).join(', ')}. <Link className="link" to="/company">Update the profile</Link></p>}
    <p className="mt-4"><Link className="link" to={`/results/${run.id}`}>See full results and sources</Link></p>
  </>;
}

function Waiting() {
  const [s, setS] = useState(0);
  useEffect(() => { const t = setInterval(() => setS((v) => v + 1), 1000); return () => clearInterval(t); }, []);
  return <p className="text-muted">Searching, checking sources and comparing limits. A live search often takes about a minute, and stops by itself after three. <span className="tabular-nums" aria-hidden>{s} s</span></p>;
}
