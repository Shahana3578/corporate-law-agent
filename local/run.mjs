// Runs the whole project without Docker. PostgreSQL comes from PGlite, which is PostgreSQL compiled to WebAssembly.
// Usage: node local/run.mjs <python executable> <data folder>
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import { createServer } from 'node:net';
import path from 'node:path';
import { parseEnv } from 'node:util';
import { PGlite } from '@electric-sql/pglite';
import { PGLiteSocketServer } from '@electric-sql/pglite-socket';

const root = path.resolve(import.meta.dirname, '..');
const [python, data] = process.argv.slice(2);
if (!python || !data) throw new Error('Usage: node local/run.mjs <python executable> <data folder>');
mkdirSync(data, { recursive: true });

const children = [];
let stopping = false;
let db;
async function stop(code, reason) {
  if (stopping) return;
  stopping = true;
  if (reason) console.error('\n' + reason);
  for (const c of children) c.kill();
  await db?.close().catch(() => {});
  process.exit(code);
}
process.on('SIGINT', () => stop(0));
process.on('SIGTERM', () => stop(0));
// Windows sends this when the window is closed.
process.on('SIGHUP', () => stop(0));

const freePort = (want = 0) => new Promise((resolve, reject) => {
  const s = createServer();
  s.once('error', (e) => (want ? freePort().then(resolve, reject) : reject(e)));
  s.listen(want, '127.0.0.1', () => { const { port } = s.address(); s.close(() => resolve(port)); });
});

function start(name, exe, args, cwd, env = {}) {
  const c = spawn(exe, args, { cwd: path.join(root, cwd), env: { ...process.env, ...env }, stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true });
  let last = '';
  const keep = (d) => { last = (last + d).slice(-3000); };
  c.stdout.on('data', keep);
  c.stderr.on('data', keep);
  c.on('error', (e) => stop(1, `The ${name} could not start: ${e.message}`));
  c.on('exit', () => stop(1, `The ${name} stopped. Its last messages were:\n${last}`));
  children.push(c);
}

async function ready(name, url) {
  const until = Date.now() + 120_000;
  while (Date.now() < until) {
    if ((await fetch(url).catch(() => null))?.ok) return console.log(`  ${name} is ready`);
    await new Promise((r) => setTimeout(r, 500));
  }
  await stop(1, `The ${name} did not start within two minutes.`);
}

console.log('Starting. This takes about a minute the first time.');
const envFile = path.join(root, '.env');
const settings = existsSync(envFile) ? parseEnv(readFileSync(envFile, 'utf8').replace(/^\uFEFF/, '')) : {};
const [dbPort, agentPort, apiPort, webPort] = [await freePort(), await freePort(), await freePort(), await freePort(8080)];

db = await PGlite.create(path.join(data, 'database'));
const { rows } = await db.query("SELECT to_regclass('public.companies') AS found");
if (!rows[0].found) await db.exec(readFileSync(path.join(root, 'db', 'init.sql'), 'utf8'));
await new PGLiteSocketServer({ db, host: '127.0.0.1', port: dbPort }).start();
console.log('  database is ready');

start('agent service', python, ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(agentPort)], 'agent-service',
  { ...settings, PYTHONUTF8: '1', ANONYMIZED_TELEMETRY: 'False' });
await ready('agent service', `http://127.0.0.1:${agentPort}/health`);
// PGlite takes one connection at a time, so the pool holds one.
start('backend', process.execPath, ['dist/main.js'], 'backend', {
  DATABASE_URL: `postgres://postgres:postgres@127.0.0.1:${dbPort}/postgres`, DB_POOL_MAX: '1',
  AGENT_URL: `http://127.0.0.1:${agentPort}`, HOST: '127.0.0.1', PORT: String(apiPort),
});
await ready('backend', `http://127.0.0.1:${apiPort}/api/health`);
start('website', process.execPath, ['node_modules/vite/bin/vite.js', 'preview', '--host', '127.0.0.1', '--port', String(webPort), '--strictPort'], 'frontend',
  { API_URL: `http://127.0.0.1:${apiPort}` });
const url = `http://127.0.0.1:${webPort}`;
await ready('website', url);
console.log(`\nReady. Open ${url}\nKeep this window open. Press Ctrl+C to stop.`);
if (process.platform === 'win32') spawn('explorer.exe', [url], { detached: true, stdio: 'ignore' }).on('error', () => {}).unref();
