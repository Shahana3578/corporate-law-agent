import { useEffect, useState } from 'react';
import { api } from '../api';
import { ErrorBox, Loading, Page, useLoad, when } from '../ui';

type Row = { id: string; scenario: string; question: string; passed: boolean; error: string | null; got_status?: string; expected_status: string; latency_ms?: number; checks: { requirement: string; expected: string; got: string; section: boolean; threshold: boolean | null; date: boolean | null }[] };
type Report = { mode: string; model: string; query_count: number; human_verified_count: number; k: number; metrics: Record<string, Record<string, number | null>>; queries: Row[] };
type EvalRun = { id: string; status: string; error: string | null; created_at: string; report: Report | null };

const GROUPS: [string, string, [string, string, string][]][] = [
  ['reliability', 'Hallucination and reliability', [
    ['faithfulness', 'Faithfulness', 'Claims shown that the source text supports'], ['unsupported_claim_rate', 'Unsupported claim rate', 'Claims shown without support. Lower is better'],
    ['citation_precision', 'Citation precision', 'Citations whose quote and section are in the source'], ['citation_coverage', 'Citation coverage', 'Claims that carry a citation'],
    ['source_authority_rate', 'Source authority rate', 'Citations that point to an official site'], ['draft_rejection_rate', 'Draft rejection rate', 'Draft claims the checker refused before display']]],
  ['retrieval', 'Retrieval', [
    ['precision_at_k', 'Precision at 5', 'Relevant passages in the top five'], ['recall_at_k', 'Recall', 'Expected laws found. Looks deeper for broad questions'],
    ['mrr', 'Mean reciprocal rank', 'How high the first relevant passage ranks'], ['context_relevance', 'Context relevance', 'Relevant share of all passages read']]],
  ['applicability', 'Applicability', [
    ['classification_accuracy', 'Classification accuracy', 'Correct status for each expected law'], ['threshold_accuracy', 'Threshold accuracy', 'Every expected limit extracted'],
    ['section_accuracy', 'Section accuracy', 'Correct section cited'], ['effective_date_accuracy', 'Effective date accuracy', 'Correct date where one is expected'],
    ['answer_status_accuracy', 'Answer type accuracy', 'Answered or refused as expected']]],
];

export function Evaluation() {
  const { data, error, reload } = useLoad<EvalRun[]>('/evaluations');
  const [problem, setProblem] = useState('');
  const running = data?.some((r) => r.status === 'running');
  useEffect(() => { if (!running) return; const t = setInterval(reload, 2500); return () => clearInterval(t); }, [running, reload]);
  async function start() { setProblem(''); try { await api('/evaluations', 'POST'); } catch (e) { setProblem((e as Error).message); } reload(); }
  const latest = data?.[0];
  const done = data?.find((r) => r.report);
  const rep = done?.report;
  const sys = rep?.metrics.system;
  return (
    <Page title="Evaluation" intro="Runs the benchmark questions through the same agents and scores the answers." actions={<button className="btn" onClick={start} disabled={running || !data}>{running ? 'Running…' : 'Run evaluation'}</button>}>
      <ErrorBox text={problem || error || (latest?.status === 'failed' ? `The last run failed. ${latest.error}` : '')} />
      {!data ? !error && <Loading /> : !rep ? <p className="text-sm text-muted">{running ? 'The first run is in progress.' : 'No results yet. Run the evaluation to see scores.'}</p> : <>
        <div className="mb-6 rounded-md border border-[#e5cf94] bg-[#fdf0cf] p-4 text-sm text-[#4f3500]">
          <p><strong>{rep.human_verified_count} of {rep.query_count} benchmark answers have been verified by a person.</strong></p>
          {rep.mode === 'demo' && <p className="mt-1">This is a demo run. It replays saved extractions that share an author with the expected answers, so high scores show that the pipeline works. They do not measure the accuracy of a live AI model.</p>}</div>
        <dl className="panel mb-8 grid grid-cols-2 divide-line md:grid-cols-5 md:divide-x">{[
          ['Questions passed', `${rep.queries.filter((q) => q.passed).length} of ${rep.query_count}`], ['Average latency', sys?.avg_latency_ms == null ? 'None' : sys.avg_latency_ms < 1000 ? `${Math.round(sys.avg_latency_ms)} ms` : `${(sys.avg_latency_ms / 1000).toFixed(1)} s`],
          ['Tokens per question', Math.round(sys?.avg_tokens ?? 0).toLocaleString('en-IN')], ['Cost per question', sys?.avg_cost_usd == null ? (rep.mode === 'demo' ? 'No model used' : 'Prices not set') : `$${sys.avg_cost_usd.toFixed(4)}`], ['Failure rate', pct(sys?.failure_rate)],
        ].map(([k, v]) => <div key={k} className="p-4"><dt className="text-sm text-muted">{k}</dt><dd className="mt-1 text-lg font-semibold">{v}</dd></div>)}</dl>
        <div className="mb-8 grid gap-6 lg:grid-cols-3">{GROUPS.map(([g, name, items]) => <section key={g} className="panel p-5"><h2 className="mb-4 font-semibold">{name}</h2>
          <ul className="space-y-4">{items.map(([k, label, help]) => { const v = rep.metrics[g][k]; return <li key={k}><div className="flex justify-between gap-3 text-sm"><span className="font-medium">{label}</span><span className="tabular-nums">{k === 'mrr' ? v?.toFixed(2) ?? 'None' : pct(v)}</span></div>
            <div className="my-1.5 h-1.5 rounded-r bg-brand-soft" aria-hidden><div className="h-full rounded-r bg-[#2f7d6f]" style={{ width: `${(v ?? 0) * 100}%` }} /></div><p className="text-xs text-muted">{help}</p></li>; })}</ul></section>)}</div>
        <h2 className="mb-3 text-lg font-semibold">Each question</h2>
        <div className="panel overflow-x-auto"><table className="w-full text-left text-sm"><thead className="border-b border-line text-muted"><tr>{['', 'Question', 'Scenario', 'Laws checked', 'Result'].map((h, i) => <th key={i} className="px-4 py-3 font-medium">{h}</th>)}</tr></thead>
          <tbody className="divide-y divide-line">{rep.queries.map((q) => <tr key={q.id} className="align-top"><td className="px-4 py-3 text-muted">{q.id}</td><td className="px-4 py-3">{q.question}{q.error && <p className="text-[#7d2117]">{q.error}</p>}</td><td className="px-4 py-3 text-muted">{q.scenario}</td>
            <td className="px-4 py-3">{q.checks.length ? <details><summary className="cursor-pointer whitespace-nowrap">{q.checks.length} checked</summary><ul className="mt-2 space-y-1 text-xs">{q.checks.map((c) => <li key={c.requirement}>{c.requirement}: expected {c.expected}, got {c.got}</li>)}</ul></details> : 'Should refuse'}</td>
            <td className="px-4 py-3 whitespace-nowrap">{q.passed ? '✓ Passed' : '✗ Missed'}</td></tr>)}</tbody></table></div>
        <p className="mt-3 text-sm text-muted">Run {when(done!.created_at)} with {rep.model}.</p></>}
    </Page>
  );
}

const pct = (v: number | null | undefined) => (v == null ? 'None' : `${(v * 100).toFixed(v === 1 || v === 0 ? 0 : 1)}%`);
