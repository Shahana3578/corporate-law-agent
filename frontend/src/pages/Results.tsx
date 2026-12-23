import { useEffect, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import type { Requirement, Run, RunRow, Status } from '../api';
import { answerLabel, AuthorityChip, day, ErrorBox, Loading, Page, StatusChip, useLoad, when } from '../ui';
import { RunTable } from './Dashboard';

export function ResultsList() {
  const { data, error } = useLoad<RunRow[]>('/research');
  return <Page title="Research results" intro="Every question asked, newest first."><ErrorBox text={error} />
    {!data ? !error && <Loading /> : data.length ? <RunTable rows={data} /> : <p className="text-sm text-muted">No questions yet. <Link className="link" to="/research">Ask the first one</Link></p>}</Page>;
}

const FILTERS = ['All', 'Applicable', 'Conditional', 'Not established'] as const;

export function Results() {
  const { id } = useParams();
  const { hash } = useLocation();
  const { data: run, error } = useLoad<Run>(`/research/${id}`);
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('All');
  useEffect(() => { if (run && hash) document.getElementById(hash.slice(1))?.scrollIntoView(); }, [run, hash]);
  if (!run) return <Page title="Research result"><ErrorBox text={error} />{!error && <Loading />}</Page>;
  const res = run.result;
  if (!res) return <Page title={run.question}><ErrorBox text={run.error ?? 'This question failed.'} /></Page>;
  const live = run.requirements.filter((r) => r.instrument_status === 'in_force');
  const pending = run.requirements.filter((r) => r.instrument_status !== 'in_force');
  const shown = live.filter((r) => filter === 'All' || r.status === filter);
  const cited = run.sources.filter((s) => s.cited);
  return (
    <Page title={run.question} intro={`${answerLabel(run)}. Asked ${when(run.created_at)}.${run.mode === 'demo' ? ' Demo mode, using saved source notes.' : ''}`} actions={<button className="btn-quiet print:hidden" onClick={() => window.print()}>Print or save as PDF</button>}>
      <section className="panel mb-8 p-6"><h2 className="mb-3 text-lg font-semibold">Executive summary</h2>
        <ul className="space-y-2">{res.summary.map((s, i) => <li key={i}>{s.text} {s.requirement_ids.map((r) => <a key={r} className="link mr-1 inline-block text-xs" href={`#${r}`}>{r}</a>)}</li>)}</ul></section>

      {live.length > 0 && <section className="mb-8">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3"><h2 className="text-lg font-semibold">Acts, sections and applicability</h2>
          <div className="flex flex-wrap gap-1 print:hidden" role="group" aria-label="Filter by status">{FILTERS.map((f) => <button key={f} aria-pressed={filter === f} className={`rounded-md px-3 py-1.5 text-sm ${filter === f ? 'bg-brand text-white' : 'hover:bg-brand-soft'}`} onClick={() => setFilter(f)}>{f} ({f === 'All' ? live.length : live.filter((r) => r.status === (f as Status)).length})</button>)}</div></div>
        <div className="space-y-3">{shown.map((r) => <Card key={r.id} r={r} run={run.id} open={hash === `#${r.id}`} />)}{!shown.length && <p className="text-sm text-muted">Nothing has this status.</p>}</div></section>}

      {pending.length > 0 && <section className="mb-8"><h2 className="mb-1 text-lg font-semibold">Proposals to watch</h2><p className="mb-3 text-sm text-muted">These are bills or drafts. They are not law.</p><div className="space-y-3">{pending.map((r) => <Card key={r.id} r={r} run={run.id} open={hash === `#${r.id}`} />)}</div></section>}

      <div className="mb-8 grid gap-6 md:grid-cols-2">
        <section className="panel p-6"><h2 className="mb-3 text-lg font-semibold">Missing information</h2>
          {res.missing_information.length ? <ul className="space-y-2 text-sm">{res.missing_information.map((m) => <li key={m.field}><strong>{m.label}</strong><br /><span className="text-muted">Affects {m.affects.join(', ')}</span></li>)}</ul> : <p className="text-sm text-muted">Nothing is missing for this question.</p>}</section>
        <section className="panel p-6"><h2 className="mb-3 text-lg font-semibold">Uncertainty notes</h2>
          <ul className="list-disc space-y-2 pl-4 text-sm">{[...res.uncertainty_notes, ...res.assumptions].map((n, i) => <li key={i}>{n}</li>)}{!res.uncertainty_notes.length && !res.assumptions.length && <li>None recorded.</li>}</ul>
          {res.rejected_claims.length > 0 && <details className="mt-4 text-sm"><summary className="cursor-pointer font-medium">Claims left out ({res.rejected_claims.length})</summary><ul className="mt-2 space-y-2">{res.rejected_claims.map((c, i) => <li key={i}>{c.title}, section {c.section}. <span className="text-muted">{c.problems.join('. ')}.</span></li>)}</ul></details>}</section>
      </div>

      <section className="mb-8"><h2 className="mb-3 text-lg font-semibold">Sources cited</h2>
        {cited.length ? (['official', 'secondary'] as const).map((a) => { const list = cited.filter((s) => s.authority === a); return list.length > 0 && <div key={a} className="mb-4"><h3 className="mb-2 text-sm font-medium text-muted">{a === 'official' ? 'Official sources' : 'Secondary sources'} ({list.length})</h3>
          <ul className="panel divide-y divide-line text-sm">{list.map((s) => <li key={s.ref} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-4 py-3"><Link className="link" to={`/results/${run.id}/sources/${s.ref}`}>{s.title}</Link><span className="text-muted">{s.publisher}, retrieved {day(s.retrieved_at)}</span></li>)}</ul></div>; }) : <p className="text-sm text-muted">No source supported an answer.</p>}</section>

      <details className="panel p-6 text-sm"><summary className="cursor-pointer font-semibold">How the agents reached this ({(res.stats.latency_ms / 1000).toFixed(1)} s)</summary>
        <ol className="mt-4 space-y-3">{res.trace.map((t, i) => <li key={i}><strong>{t.agent}</strong> <span className="text-muted">({t.ms} ms)</span><br />{t.summary}</li>)}</ol>
        <p className="mt-4 text-muted">Model: {res.stats.model}. Search: {res.stats.search}. Tokens: {res.stats.input_tokens + res.stats.output_tokens}.</p></details>
    </Page>
  );
}

function Card({ r, run, open }: { r: Requirement; run: string; open: boolean }) {
  const [show, setShow] = useState(open);
  useEffect(() => { if (open) setShow(true); }, [open]);
  return (
    <article id={r.id} className="panel scroll-mt-4">
      <button className="flex w-full items-start gap-4 p-4 text-left" aria-expanded={show} onClick={() => setShow(!show)}>
        <span className="w-8 shrink-0 text-sm text-muted">{r.id}</span>
        <span className="min-w-0 flex-1"><span className="font-semibold">{r.title}</span><span className="block text-sm text-muted">{r.act}, {/^\d/.test(r.section) ? `section ${r.section}` : r.section}{r.rule ? `, ${r.rule}` : ''}</span><span className="mt-1 block text-sm">{r.reason}</span></span>
        {r.instrument_status === 'in_force' ? <StatusChip status={r.status} /> : <span className="rounded bg-[#e8ebea] px-2 py-0.5 text-xs font-semibold capitalize">{r.instrument_status}</span>}
      </button>
      {show && <div className="space-y-4 border-t border-line p-4 text-sm md:pl-16">
        <dl className="grid gap-4 md:grid-cols-2">
          <div><dt className="text-muted">Compliance requirement</dt><dd>{r.obligation}</dd></div>
          <div><dt className="text-muted">Legal threshold</dt><dd>{r.threshold}</dd></div>
          <div><dt className="text-muted">Company factors</dt><dd>{r.company_factors.length ? r.company_factors.map((f) => `${f.label}: ${f.value}`).join('; ') : 'None needed'}</dd></div>
          <div><dt className="text-muted">Effective date</dt><dd>{r.effective_date ? day(r.effective_date) : 'Not stated in the sources found'}</dd></div>
        </dl>
        {r.conflict && <div className="rounded-md bg-[#fdf0cf] p-3 text-[#4f3500]"><strong>{r.conflict.resolved ? 'Older or different figures found' : 'Sources conflict'}</strong><p>{r.conflict.summary}</p><ul className="mt-2 list-disc pl-4">{r.conflict.alternatives.map((a, i) => <li key={i}><Link className="underline" to={`/results/${run}/sources/${a.source_id}`}>{a.source_title}</Link>: {a.threshold}</li>)}</ul></div>}
        <div><p className="mb-2 text-muted">What the source says{r.secondary_only ? ' (secondary sources only)' : ''}</p>
          <ul className="space-y-3">{r.citations.map((c, i) => <li key={i}><q>{c.quote}</q><span className="mt-1 flex flex-wrap items-center gap-2"><AuthorityChip authority={c.authority} /><Link className="link" to={`/results/${run}/sources/${c.source_id}`}>{c.title}</Link></span></li>)}</ul></div>
        {(r.interpretation_note || r.external_condition) && <div className="rounded-md bg-brand-soft p-3"><strong>Interpretation, not statute</strong>{[r.external_condition, r.interpretation_note].filter(Boolean).map((t, i) => <p key={i}>{t}</p>)}</div>}
      </div>}
    </article>
  );
}
