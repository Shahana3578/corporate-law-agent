-- Money is in crore rupees. NULL means "not provided", never zero.

CREATE TABLE companies (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  company_type text CHECK (company_type IN ('private','public','opc','section8')),
  industry text,
  turnover_cr double precision CHECK (turnover_cr >= 0),
  paid_up_capital_cr double precision CHECK (paid_up_capital_cr >= 0),
  net_worth_cr double precision,
  net_profit_cr double precision,
  borrowings_cr double precision CHECK (borrowings_cr >= 0),
  deposits_cr double precision CHECK (deposits_cr >= 0),
  employees integer CHECK (employees >= 0),
  workers integer CHECK (workers >= 0),
  is_listed boolean,
  is_subsidiary boolean,
  is_holding boolean,
  parent_is_public boolean,
  uses_power boolean,
  has_foreign_investment boolean,
  has_msme_dues_over_45_days boolean,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE research_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id uuid REFERENCES companies(id) ON DELETE SET NULL,
  question text NOT NULL,
  profile_snapshot jsonb NOT NULL,          -- the profile as it was when the question was asked
  status text NOT NULL CHECK (status IN ('completed','failed')),
  answer_status text,
  mode text,
  result jsonb,                             -- summary, notes, trace and stats
  error text,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX research_runs_created ON research_runs (created_at DESC);

CREATE TABLE requirements (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id uuid NOT NULL REFERENCES research_runs(id) ON DELETE CASCADE,
  ref text NOT NULL,                        -- R1, R2 ... as cited in the summary
  act text NOT NULL,
  section text NOT NULL,
  title text NOT NULL,
  status text NOT NULL CHECK (status IN ('Applicable','Conditional','Not established')),
  effective_date date,
  detail jsonb NOT NULL,
  UNIQUE (run_id, ref)
);

CREATE TABLE sources (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id uuid NOT NULL REFERENCES research_runs(id) ON DELETE CASCADE,
  ref text NOT NULL,
  url text NOT NULL,
  title text NOT NULL,
  publisher text,
  authority text NOT NULL CHECK (authority IN ('official','secondary')),
  published_date text,
  retrieved_at text NOT NULL,
  recorded boolean NOT NULL,
  cited boolean NOT NULL,
  content text NOT NULL,
  UNIQUE (run_id, ref)
);

CREATE TABLE evaluation_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  status text NOT NULL CHECK (status IN ('running','completed','failed')),
  report jsonb,
  error text,
  created_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz
);
