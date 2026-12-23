import { Column, CreateDateColumn, Entity, PrimaryGeneratedColumn, UpdateDateColumn } from 'typeorm';

const money = { type: 'double precision', nullable: true } as const;
const flag = { type: 'boolean', nullable: true } as const;

@Entity('companies')
export class Company {
  @PrimaryGeneratedColumn('uuid') id: string;
  @Column('text') name: string;
  @Column({ type: 'text', nullable: true }) company_type: string | null;
  @Column({ type: 'text', nullable: true }) industry: string | null;
  @Column(money) turnover_cr: number | null;
  @Column(money) paid_up_capital_cr: number | null;
  @Column(money) net_worth_cr: number | null;
  @Column(money) net_profit_cr: number | null;
  @Column(money) borrowings_cr: number | null;
  @Column(money) deposits_cr: number | null;
  @Column({ type: 'integer', nullable: true }) employees: number | null;
  @Column({ type: 'integer', nullable: true }) workers: number | null;
  @Column(flag) is_listed: boolean | null;
  @Column(flag) is_subsidiary: boolean | null;
  @Column(flag) is_holding: boolean | null;
  @Column(flag) parent_is_public: boolean | null;
  @Column(flag) uses_power: boolean | null;
  @Column(flag) has_foreign_investment: boolean | null;
  @Column(flag) has_msme_dues_over_45_days: boolean | null;
  @CreateDateColumn({ type: 'timestamptz' }) created_at: Date;
  @UpdateDateColumn({ type: 'timestamptz' }) updated_at: Date;
}

@Entity('research_runs')
export class ResearchRun {
  @PrimaryGeneratedColumn('uuid') id: string;
  @Column({ type: 'uuid', nullable: true }) company_id: string | null;
  @Column('text') question: string;
  @Column('jsonb') profile_snapshot: object;
  @Column('text') status: 'completed' | 'failed';
  @Column({ type: 'text', nullable: true }) answer_status: string | null;
  @Column({ type: 'text', nullable: true }) mode: string | null;
  @Column({ type: 'jsonb', nullable: true }) result: any;
  @Column({ type: 'text', nullable: true }) error: string | null;
  @CreateDateColumn({ type: 'timestamptz' }) created_at: Date;
}

@Entity('requirements')
export class Requirement {
  @PrimaryGeneratedColumn('uuid') id: string;
  @Column('uuid') run_id: string;
  @Column('text') ref: string;
  @Column('text') act: string;
  @Column('text') section: string;
  @Column('text') title: string;
  @Column('text') status: string;
  @Column({ type: 'date', nullable: true }) effective_date: string | null;
  @Column('jsonb') detail: any;
}

@Entity('sources')
export class Source {
  @PrimaryGeneratedColumn('uuid') id: string;
  @Column('uuid') run_id: string;
  @Column('text') ref: string;
  @Column('text') url: string;
  @Column('text') title: string;
  @Column({ type: 'text', nullable: true }) publisher: string | null;
  @Column('text') authority: string;
  @Column({ type: 'text', nullable: true }) published_date: string | null;
  @Column('text') retrieved_at: string;
  @Column('boolean') recorded: boolean;
  @Column('boolean') cited: boolean;
  @Column('text') content: string;
}

@Entity('evaluation_runs')
export class EvaluationRun {
  @PrimaryGeneratedColumn('uuid') id: string;
  @Column('text') status: 'running' | 'completed' | 'failed';
  @Column({ type: 'jsonb', nullable: true }) report: any;
  @Column({ type: 'text', nullable: true }) error: string | null;
  @CreateDateColumn({ type: 'timestamptz' }) created_at: Date;
  @Column({ type: 'timestamptz', nullable: true }) finished_at: Date | null;
}
