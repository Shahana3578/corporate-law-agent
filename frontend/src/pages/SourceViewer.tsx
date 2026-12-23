import type { ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';
import type { SourceDetail } from '../api';
import { AuthorityChip, day, ErrorBox, Loading, Page, useLoad } from '../ui';

function highlight(text: string, quotes: string[]): ReactNode[] {
  const spans = quotes.map((q) => { const i = text.toLowerCase().indexOf(q.replace(/\s+/g, ' ').toLowerCase()); return [i, i + q.length] as const; })
    .filter(([i]) => i >= 0).sort((a, b) => a[0] - b[0]);
  const out: ReactNode[] = [];
  let at = 0;
  for (const [s, e] of spans) {
    if (e <= at) continue;
    const start = Math.max(s, at);
    out.push(text.slice(at, start), <mark key={start} className="bg-[#ffe69a] text-ink">{text.slice(start, e)}</mark>);
    at = e;
  }
  return [...out, text.slice(at)];
}

export function SourceViewer() {
  const { id, source } = useParams();
  const { data: s, error } = useLoad<SourceDetail>(`/research/${id}/sources/${source}`);
  if (!s) return <Page title="Source"><ErrorBox text={error} />{!error && <Loading />}</Page>;
  const safe = /^https?:\/\//.test(s.url);
  return (
    <Page title={s.title} actions={safe && <a className="btn" href={s.url} target="_blank" rel="noreferrer">Open original</a>}>
      <p className="-mt-4 mb-6 flex flex-wrap items-center gap-3 text-sm text-muted"><AuthorityChip authority={s.authority} />{s.publisher}<span>Published: {s.published_date ? day(s.published_date) : 'not stated'}</span><span>Retrieved: {day(s.retrieved_at)}</span></p>
      <p className="mb-6 text-sm"><Link className="link" to={`/results/${id}`}>Back to results</Link></p>
      <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
        <section className="panel p-6"><h2 className="mb-3 text-lg font-semibold">{s.recorded ? 'Saved reader notes' : 'Retrieved text'}</h2>
          {s.recorded && <p className="mb-4 text-sm text-muted">These notes mix short quotations with paraphrase. They are not the full official text, so open the original before you rely on them.</p>}
          <p className="max-w-prose leading-7 break-words whitespace-pre-wrap">{highlight(s.content, s.citations.map((c) => c.quote))}</p></section>
        <aside><h2 className="mb-3 text-lg font-semibold">Used for</h2>
          {s.citations.length ? <ul className="space-y-3 text-sm">{[...new Map(s.citations.map((c) => [c.requirement, c])).values()].map((c) => <li key={c.requirement}><Link className="link" to={`/results/${id}#${c.requirement}`}>{c.title}</Link><br /><span className="text-muted">{c.act}, {/^\d/.test(c.section) ? `section ${c.section}` : c.section}</span></li>)}</ul> : <p className="text-sm text-muted">This source was read but not used as support for a finding.</p>}</aside>
      </div>
    </Page>
  );
}
