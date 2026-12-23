import {
  Body, ConflictException, Controller, Delete, Get, HttpCode, HttpException, Logger, NotFoundException, OnApplicationBootstrap,
  Param, ParseUUIDPipe, Post, Put,
} from '@nestjs/common';
import { setTimeout } from 'node:timers/promises';
import { InjectRepository } from '@nestjs/typeorm';
import { DataSource, Repository } from 'typeorm';
import { AgentService } from './agent.service.js';
import { CompanyDto, ResearchDto } from './dto.js';
import { Company, EvaluationRun, Requirement, ResearchRun, Source } from './entities.js';

@Controller('companies')
export class CompaniesController {
  constructor(@InjectRepository(Company) private readonly repo: Repository<Company>) {}

  @Get() list() { return this.repo.find({ order: { updated_at: 'DESC' } }); }

  @Get(':id') async get(@Param('id', ParseUUIDPipe) id: string) {
    const c = await this.repo.findOneBy({ id });
    if (!c) throw new NotFoundException('Company not found');
    return c;
  }

  @Post() create(@Body() dto: CompanyDto) { return this.repo.save(this.repo.create(dto)); }

  @Put(':id') async update(@Param('id', ParseUUIDPipe) id: string, @Body() dto: CompanyDto) {
    return this.repo.save(Object.assign(await this.get(id), dto));
  }

  @Delete(':id') @HttpCode(204) async remove(@Param('id', ParseUUIDPipe) id: string) { await this.repo.delete(id); }
}

@Controller('research')
export class ResearchController {
  constructor(
    private readonly agent: AgentService, private readonly db: DataSource,
    @InjectRepository(Company) private readonly companies: Repository<Company>,
    @InjectRepository(ResearchRun) private readonly runs: Repository<ResearchRun>,
    @InjectRepository(Requirement) private readonly reqs: Repository<Requirement>,
    @InjectRepository(Source) private readonly sources: Repository<Source>,
  ) {}

  @Post() async ask(@Body() dto: ResearchDto) {
    const company = dto.company_id ? await this.companies.findOneBy({ id: dto.company_id }) : null;
    if (dto.company_id && !company) throw new NotFoundException('Company not found');
    const { id: _i, created_at: _c, updated_at: _u, ...profile } = company ?? ({} as Company);
    const base = { company_id: company?.id ?? null, question: dto.question, profile_snapshot: profile };
    let out: any;
    try {
      out = await this.agent.call('POST', '/research', { question: dto.question, profile });
    } catch (e) {
      await this.runs.save({ ...base, status: 'failed', error: e instanceof HttpException ? e.message : 'Unexpected error' });
      throw e;
    }
    const { requirements, sources, retrieval: _r, ...result } = out;
    const id = await this.db.transaction(async (tx) => {
      const run = await tx.save(ResearchRun, { ...base, status: 'completed', answer_status: out.answer_status, mode: out.mode, result });
      await tx.insert(Requirement, requirements.map((r: any) => ({
        run_id: run.id, ref: r.id, act: r.act, section: r.section, title: r.title, status: r.status, effective_date: r.effective_date, detail: r,
      })));
      await tx.insert(Source, sources.map((s: any) => ({
        run_id: run.id, ref: s.id, url: s.url, title: s.title, publisher: s.publisher, authority: s.authority,
        published_date: s.published_date, retrieved_at: s.retrieved_at, recorded: s.recorded, cited: s.cited, content: s.text,
      })));
      return run.id;
    });
    return this.get(id);
  }

  @Get() list() {
    return this.runs.find({
      select: { id: true, company_id: true, question: true, status: true, answer_status: true, mode: true, error: true, created_at: true },
      order: { created_at: 'DESC' }, take: 50,
    });
  }

  @Get(':id') async get(@Param('id', ParseUUIDPipe) id: string) {
    const run = await this.runs.findOneBy({ id });
    if (!run) throw new NotFoundException('Research run not found');
    const [requirements, sources] = await Promise.all([
      this.reqs.findBy({ run_id: id }),
      this.sources.find({ where: { run_id: id }, order: { cited: 'DESC', authority: 'ASC', title: 'ASC' } }),
    ]);
    requirements.sort((a, b) => Number(a.ref.slice(1)) - Number(b.ref.slice(1)));
    return { ...run, requirements: requirements.map((r) => r.detail), sources: sources.map(({ content: _x, ...s }) => s) };
  }

  @Get(':id/sources/:ref') async source(@Param('id', ParseUUIDPipe) id: string, @Param('ref') ref: string) {
    const s = await this.sources.findOneBy({ run_id: id, ref });
    if (!s) throw new NotFoundException('Source not found');
    const cites = (await this.reqs.findBy({ run_id: id })).flatMap((r) => r.detail.citations
      .filter((c: any) => c.source_id === ref).map((c: any) => ({ requirement: r.ref, title: r.title, act: r.act, section: r.section, quote: c.quote })));
    return { ...s, citations: cites };
  }

  @Delete(':id') @HttpCode(204) async remove(@Param('id', ParseUUIDPipe) id: string) { await this.runs.delete(id); }
}

@Controller('evaluations')
export class EvaluationsController implements OnApplicationBootstrap {
  private readonly log = new Logger('Evaluation');
  constructor(private readonly agent: AgentService, @InjectRepository(EvaluationRun) private readonly runs: Repository<EvaluationRun>) {}

  // A run cannot survive a restart, so do not leave it showing as running.
  async onApplicationBootstrap() {
    await this.runs.update({ status: 'running' }, { status: 'failed', error: 'The server restarted during this run.', finished_at: new Date() });
  }

  @Get() list() { return this.runs.find({ order: { created_at: 'DESC' }, take: 10 }); }

  @Post() @HttpCode(202) async start() {
    if (await this.runs.existsBy({ status: 'running' })) throw new ConflictException('An evaluation is already running.');
    const run = await this.runs.save({ status: 'running' as const });
    this.evaluate()
      .then((report) => this.runs.update(run.id, { status: 'completed', report, finished_at: new Date() }))
      .catch((e) => this.runs.update(run.id, { status: 'failed', error: String(e.message).slice(0, 500), finished_at: new Date() }))
      .catch((e) => this.log.error(e));
    return run;
  }

  private async evaluate() {
    const { job } = await this.agent.call('POST', '/evaluate', {}, 10_000);
    for (;;) {
      await setTimeout(2000);
      const s = await this.agent.call('GET', `/evaluate/${job}`, undefined, 30_000);
      if (s.status === 'completed') return s.report;
      if (s.status === 'failed') throw new Error(s.error);
    }
  }
}

@Controller()
export class SystemController {
  constructor(private readonly agent: AgentService, private readonly db: DataSource) {}

  @Get('health') async health() {
    await this.db.query('SELECT 1');
    const agent = await this.agent.call('GET', '/health', undefined, 5000).catch((e) => ({ status: 'down', error: e.message }));
    return { status: 'ok', agent };
  }

  @Get('dashboard') async dashboard() {
    const [counts] = await this.db.query(`SELECT (SELECT count(*)::int FROM companies) companies,
      (SELECT count(*)::int FROM research_runs) questions,
      (SELECT count(*)::int FROM requirements WHERE status = 'Applicable') applicable,
      (SELECT count(*)::int FROM sources WHERE cited AND authority = 'official') official_sources,
      (SELECT count(*)::int FROM sources WHERE cited) cited_sources`);
    const recent = await this.db.query(`SELECT r.id, r.question, r.status, r.answer_status, r.mode, r.created_at, c.name company
      FROM research_runs r LEFT JOIN companies c ON c.id = r.company_id ORDER BY r.created_at DESC LIMIT 6`);
    return { counts, recent };
  }
}
