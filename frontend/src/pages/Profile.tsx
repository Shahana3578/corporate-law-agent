import { useEffect, useState, type FormEvent } from 'react';
import { api, type Company } from '../api';
import { useCompanies } from '../main';
import { ErrorBox, Page } from '../ui';

type Form = Record<string, string>;
const MONEY = [['turnover_cr', 'Turnover'], ['paid_up_capital_cr', 'Paid-up capital'], ['net_worth_cr', 'Net worth'], ['net_profit_cr', 'Net profit'], ['borrowings_cr', 'Bank and institution borrowings'], ['deposits_cr', 'Public deposits']];
const PEOPLE = [['employees', 'Employees'], ['workers', 'Workers (excluding managers and most supervisors)']];
const FLAGS = [['is_subsidiary', 'Is it a subsidiary?'], ['parent_is_public', 'Is the parent a public company?'], ['is_holding', 'Is it a holding company?'], ['is_listed', 'Is it listed on a stock exchange?'],
  ['uses_power', 'Does manufacturing use power?'], ['has_foreign_investment', 'Any foreign investment, in or out?'], ['has_msme_dues_over_45_days', 'Dues to micro or small suppliers over 45 days?']];
const KEYS = ['name', 'company_type', 'industry', ...[...MONEY, ...PEOPLE, ...FLAGS].map(([k]) => k)];
const NUMERIC = new Set([...MONEY, ...PEOPLE].map(([k]) => k));
const BOOL = new Set(FLAGS.map(([k]) => k));

const toForm = (c: Company | null): Form => Object.fromEntries(KEYS.map((k) => [k, c?.[k] == null ? '' : String(c[k])]));
const toBody = (f: Form) => Object.fromEntries(KEYS.map((k) => {
  const v = f[k].trim();
  return [k, v === '' ? null : NUMERIC.has(k) ? Number(v) : BOOL.has(k) ? v === 'true' : v];
}));

export function Profile() {
  const { current, pick, refresh } = useCompanies();
  const [adding, setAdding] = useState(false);
  const target = adding ? null : current;
  const [form, setForm] = useState<Form>(toForm(target));
  const [error, setError] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { setForm(toForm(target)); setError(''); }, [target?.id, target?.updated_at]);
  const bind = (k: string) => ({ id: k, className: 'field', value: form[k], onChange: (e: { target: { value: string } }) => { setNote(''); setForm({ ...form, [k]: e.target.value }); } });

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(''); setNote('');
    try {
      const saved = await api<Company>(target ? `/companies/${target.id}` : '/companies', target ? 'PUT' : 'POST', toBody(form));
      await refresh();
      pick(saved.id); setAdding(false); setNote('Saved.');
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  const blank = KEYS.filter((k) => !form[k]).length;
  return (
    <Page title={target ? 'Company profile' : 'Add a company'} intro="Leave a field blank if you do not know it. A blank is treated as unknown, never as zero or no."
      actions={current && <button className="btn-quiet" onClick={() => { setAdding(!adding); setNote(''); }}>{adding ? 'Cancel' : 'Add another company'}</button>}>
      <ErrorBox text={error} />
      <form onSubmit={save} className="space-y-6">
        <fieldset className="panel p-6"><legend className="sr-only">Basics</legend>
          <div className="grid gap-5 md:grid-cols-3">
            <label className="text-sm font-medium" htmlFor="name">Company name<input {...bind('name')} required maxLength={200} /></label>
            <label className="text-sm font-medium" htmlFor="company_type">Company type<select {...bind('company_type')}><option value="">Not known</option><option value="private">Private limited</option><option value="public">Public limited</option><option value="opc">One Person Company</option><option value="section8">Section 8 company</option></select></label>
            <label className="text-sm font-medium" htmlFor="industry">Industry<input {...bind('industry')} list="industries" placeholder="For example, manufacturing" /><datalist id="industries">{['manufacturing', 'services', 'trading', 'technology', 'construction', 'finance'].map((x) => <option key={x} value={x} />)}</datalist></label>
          </div>
        </fieldset>
        <fieldset className="panel p-6"><legend className="px-1 text-base font-semibold">Money, in Rs crore</legend>
          <div className="grid gap-5 md:grid-cols-3">{MONEY.map(([k, l]) => <label key={k} className="text-sm font-medium" htmlFor={k}>{l}<input type="number" step="any" min={k.startsWith('net') ? undefined : 0} {...bind(k)} /></label>)}</div>
        </fieldset>
        <fieldset className="panel p-6"><legend className="px-1 text-base font-semibold">People and structure</legend>
          <div className="grid items-end gap-5 md:grid-cols-3">
            {PEOPLE.map(([k, l]) => <label key={k} className="text-sm font-medium" htmlFor={k}>{l}<input type="number" step={1} min={0} {...bind(k)} /></label>)}
            {FLAGS.map(([k, l]) => <label key={k} className="text-sm font-medium" htmlFor={k}>{l}<select {...bind(k)}><option value="">Not known</option><option value="true">Yes</option><option value="false">No</option></select></label>)}
          </div>
        </fieldset>
        <div className="flex items-center gap-4"><button className="btn" disabled={busy}>{busy ? 'Saving…' : 'Save profile'}</button><span role="status" className="text-sm text-muted">{note || (blank ? `${blank} fields are blank. Some answers may stay conditional.` : 'Every field is filled in.')}</span></div>
      </form>
    </Page>
  );
}
