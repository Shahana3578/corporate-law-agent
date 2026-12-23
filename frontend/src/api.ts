export type Company = {
  id: string; name: string; company_type: string | null; industry: string | null; updated_at: string;
  [key: string]: string | number | boolean | null;
};
export type Citation = { source_id: string; title: string; url: string; publisher: string; authority: 'official' | 'secondary'; retrieved_at: string; quote: string };
export type Status = 'Applicable' | 'Conditional' | 'Not established';
export type Requirement = {
  id: string; act: string; section: string; rule: string | null; title: string; category: string; obligation: string; status: Status;
  reason: string; reason_code: string; threshold: string; company_factors: { field: string; label: string; value: string }[];
  effective_date: string | null; instrument_status: 'in_force' | 'bill' | 'draft' | 'repealed'; interpretation_note: string | null;
  external_condition: string | null; secondary_only: boolean; citations: Citation[];
  conflict: null | { resolved: boolean; summary: string; alternatives: { threshold: string; source_id: string; source_title: string; quote: string; authority: string }[] };
};
export type Source = { ref: string; url: string; title: string; publisher: string; authority: 'official' | 'secondary'; published_date: string | null; retrieved_at: string; recorded: boolean; cited: boolean };
export type SourceDetail = Source & { content: string; citations: { requirement: string; title: string; act: string; section: string; quote: string }[] };
export type RunRow = { id: string; company_id: string | null; question: string; status: string; answer_status: string | null; mode: string | null; error: string | null; created_at: string; company?: string | null };
export type Run = RunRow & {
  profile_snapshot: Record<string, unknown>; requirements: Requirement[]; sources: Source[];
  result: null | {
    summary: { text: string; requirement_ids: string[]; kind: string }[]; uncertainty_notes: string[]; assumptions: string[];
    missing_information: { field: string; label: string; affects: string[] }[]; rejected_claims: { title: string; act: string; section: string; source_url: string; problems: string[] }[];
    trace: { agent: string; summary: string; ms: number }[];
    stats: { latency_ms: number; model: string; search: string; input_tokens: number; output_tokens: number; cost_usd: number | null };
  };
};

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch('/api' + path, { method, headers: body ? { 'content-type': 'application/json' } : undefined, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new Error('The server cannot be reached. Check that every container is running.');
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error([data?.message].flat().filter(Boolean).join('. ') || `The server answered ${res.status}.`);
  return data as T;
}
