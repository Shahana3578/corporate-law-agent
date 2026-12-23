import { Link } from 'react-router-dom';
import type { RunRow } from '../api';
import { useCompanies } from '../main';
import { answerLabel, ErrorBox, Loading, Page, useLoad, when } from '../ui';

type Data = { counts: { companies: number; questions: number; applicable: number; official_sources: number; cited_sources: number }; recent: RunRow[] };

export function Dashboard() {
  const { current, ready } = useCompanies();
  const { data, error } = useLoad<Data>('/dashboard');
  const c = data?.counts;
  return (
    <Page title="Dashboard" intro="See which Indian corporate and labour laws apply to your company, and the source behind each answer."
      actions={<Link className="btn" to={current ? '/research' : '/company'}>{current ? 'Ask a question' : 'Add your company'}</Link>}>
      <ErrorBox text={error} />
      {ready && !current && <p className="panel mb-6 p-5 text-sm">Start by adding your company. Its details decide which legal limits you cross.</p>}
      {!data ? !error && <Loading /> : <>
        <dl className="panel mb-8 grid grid-cols-2 divide-line md:grid-cols-4 md:divide-x">
          {[['Companies', c!.companies], ['Questions asked', c!.questions], ['Applicable findings', c!.applicable], ['Official sources cited', `${c!.official_sources} of ${c!.cited_sources}`]].map(([k, v]) =>
            <div key={k} className="p-5"><dt className="text-sm text-muted">{k}</dt><dd className="mt-1 text-2xl font-semibold">{v}</dd></div>)}
        </dl>
        <h2 className="mb-3 text-lg font-semibold">Recent questions</h2>
        {data.recent.length ? <RunTable rows={data.recent} /> : <p className="text-sm text-muted">No questions yet.</p>}
      </>}
    </Page>
  );
}

export function RunTable({ rows }: { rows: RunRow[] }) {
  return (
    <div className="panel overflow-x-auto"><table className="w-full text-left text-sm">
      <thead className="border-b border-line text-muted"><tr><th className="px-4 py-3 font-medium">Question</th><th className="px-4 py-3 font-medium">Outcome</th><th className="px-4 py-3 font-medium">Asked</th></tr></thead>
      <tbody className="divide-y divide-line">{rows.map((r) =>
        <tr key={r.id}><td className="px-4 py-3"><Link className="link" to={`/results/${r.id}`}>{r.question}</Link></td><td className="px-4 py-3 whitespace-nowrap">{answerLabel(r)}</td><td className="px-4 py-3 whitespace-nowrap text-muted">{when(r.created_at)}</td></tr>)}
      </tbody></table></div>
  );
}
