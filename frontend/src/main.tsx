import { createContext, StrictMode, useContext, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, NavLink, Route, Routes } from 'react-router-dom';
import { api, type Company } from './api';
import './index.css';
import { Dashboard } from './pages/Dashboard';
import { Evaluation } from './pages/Evaluation';
import { Profile } from './pages/Profile';
import { Research } from './pages/Research';
import { Results, ResultsList } from './pages/Results';
import { SourceViewer } from './pages/SourceViewer';
import { Page } from './ui';

type Ctx = { companies: Company[]; current: Company | null; pick: (id: string) => void; refresh: () => Promise<void>; ready: boolean };
const CompanyContext = createContext<Ctx>(null!);
export const useCompanies = () => useContext(CompanyContext);

const NAV = [['/', 'Dashboard'], ['/company', 'Company profile'], ['/research', 'AI legal research'], ['/results', 'Research results'], ['/evaluation', 'Evaluation']];

function App() {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [id, setId] = useState(localStorage.getItem('company') ?? '');
  const [mode, setMode] = useState('');
  const [ready, setReady] = useState(false);
  const refresh = async () => { try { setCompanies(await api<Company[]>('/companies')); } finally { setReady(true); } };
  const pick = (v: string) => { localStorage.setItem('company', v); setId(v); };
  useEffect(() => {
    refresh().catch(() => {});
    api<{ agent: { mode?: string; status: string } }>('/health').then((h) => setMode(h.agent.mode ?? 'down'), () => setMode('down'));
  }, []);
  const current = companies.find((c) => c.id === id) ?? companies[0] ?? null;
  return (
    <CompanyContext.Provider value={{ companies, current, pick, refresh, ready }}>
      <div className="min-h-screen md:grid md:grid-cols-[232px_1fr]">
        <aside className="bg-brand text-white md:sticky md:top-0 md:h-screen">
          <div className="flex h-full flex-col gap-5 p-5">
            <p className="text-lg leading-tight font-semibold">Corporate Law Agent</p>
            <label className="block text-xs text-[#c4d6d0]">Company
              <select className="mt-1 w-full rounded-md border border-[#4b716a] bg-[#0f2d29] px-2 py-2 text-sm text-white" value={current?.id ?? ''} onChange={(e) => pick(e.target.value)} disabled={!companies.length}>
                {!companies.length && <option value="">None yet</option>}
                {companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </label>
            <nav className="flex flex-wrap gap-1 md:flex-col">
              {NAV.map(([to, label]) => <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `rounded-md px-3 py-2 text-sm ${isActive ? 'bg-white font-semibold text-brand' : 'text-[#e3edea] hover:bg-[#24544d]'}`}>{label}</NavLink>)}
            </nav>
            <p className="text-xs text-[#c4d6d0] md:mt-auto">Research aid only. Not legal advice.</p>
          </div>
        </aside>
        <main className="min-w-0">
          {mode === 'demo' && <p className="border-b border-[#e5cf94] bg-[#fdf0cf] px-5 py-2 text-sm text-[#6b4700] md:px-10"><strong>Demo mode.</strong> Answers use saved source notes, not a live web search or AI model. Add API keys to go live.</p>}
          {mode === 'down' && <p className="border-b border-[#e3b4ae] bg-[#fcefed] px-5 py-2 text-sm text-[#7d2117] md:px-10">The research service is not running, so new questions will fail.</p>}
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/company" element={<Profile />} />
            <Route path="/research" element={<Research />} />
            <Route path="/results" element={<ResultsList />} />
            <Route path="/results/:id" element={<Results />} />
            <Route path="/results/:id/sources/:source" element={<SourceViewer />} />
            <Route path="/evaluation" element={<Evaluation />} />
            <Route path="*" element={<Page title="Page not found"><NavLink className="link" to="/">Go to the dashboard</NavLink></Page>} />
          </Routes>
        </main>
      </div>
    </CompanyContext.Provider>
  );
}

createRoot(document.getElementById('root')!).render(<StrictMode><BrowserRouter><App /></BrowserRouter></StrictMode>);
