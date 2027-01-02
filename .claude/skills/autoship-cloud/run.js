#!/usr/bin/env node
// One command: build issues in cloud sessions, then finish each one with a local agent.
//   node .claude/skills/autoship-cloud/run.js 12 14 [--skip-verify] [--max 3] [--hours 4] [--no-wait]
//   node .claude/skills/autoship-cloud/run.js --backlog [--max <n>|steady|speed]
// --backlog takes no issues: it keeps picking up ready ones by itself until stopped.
// Every PR is tested on this computer (Verify) before it merges or goes to the human. --skip-verify
// turns that off for the run.
// Only works where the committed .claude/workflow.md says "- Backlog: on".
// Usually started from a Claude chat with /autoship-run or /work-backlog, which also use these:
//   run.js --next         wait until something needs the human, then print the news
//   run.js --add 16       add an issue to the run, or retry one
//   run.js --max 5        change how many build at once in the active run (0: start no more)
// --max also takes steady (spread the week's usage allowance) or speed (fill every
// 5-hour window). Both adjust the number as they go: see pace.js.
//   run.js --approve 12   merge a high or critical PR the human has just approved
//   run.js --change 12    send an issue's PR back to the cloud. The request is read from stdin.
//                         Always a new session, working from the branch: the PR may have been
//                         built on the laptop, or by a session nobody can find any more.
// While the cloud works, this only polls GitHub, so it uses almost no memory. Local
// agents run one at a time and exit when done. All progress is in the issues' status
// labels: stop it any time and rerun it. It waits for issues that need the human and
// then carries on with whatever depended on them; --no-wait ends the run instead.
// Tests: node skills/autoship-cloud/test-run.js
'use strict';
const { spawn, spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const { parseUsage, createPace, START } = require('./pace.js');

const args = process.argv.slice(2);
const issues = [];
let verify = true, max = START, mode = null, hours = 4, wait = true, backlog = false;
const usage = 'usage: node .claude/skills/autoship-cloud/run.js <issue> [issue ...] | --backlog [--skip-verify] [--max <n>|steady|speed] [--hours 4] [--no-wait]\n       run.js --next | --add <issue> | --approve <issue> | --change <issue> (request on stdin) | --max <n>|steady|speed';
const die = (m) => { console.error(m); process.exit(1); };
const testing = !!process.env.AUTOSHIP_TEST; // a script that stands in for gh, git and claude
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const POLL = testing ? 5 : 60000;
const QUIET = testing ? Number(process.env.AUTOSHIP_QUIET) || Infinity : 45 * 60e3; // a build this quiet may be stuck

// --- files shared by the run and the commands that talk to it (not committed)
const DIR = path.join(testing ? path.dirname(process.env.AUTOSHIP_DB) : '.claude', 'state');
const at = (f) => path.join(DIR, f);
const LOCK = at('autoship-run.json'), LOG = at('autoship-run.log'), READ = at('autoship-run.read'), INBOX = at('autoship-run.inbox');
const readFile = (f) => { try { return fs.readFileSync(f, 'utf8'); } catch { return ''; } };
const alive = (pid) => { try { return !!pid && (process.kill(pid, 0), true); } catch (e) { return e.code === 'EPERM'; } };
const lock = () => { try { return JSON.parse(readFile(LOCK)); } catch { return {}; } };

if (args[0] === '--window') { // the small window opened by launch(): it gives claude a terminal
  const r = spawnSync('claude', ['--cloud', readFile(args[1])], { stdio: 'inherit' });
  fs.writeFileSync(args[2], String(r.error ? 1 : r.status));
  process.exit(0);
}
if (args[0] === '--add' || args[0] === '--approve') {
  const n = Number((args[1] || '').replace('#', ''));
  if (!n) die(usage);
  if (!alive(lock().pid)) die('No run is active here. Start one with: run.js ' + n);
  fs.appendFileSync(INBOX, args[0].slice(2) + ' ' + n + '\n');
  console.log('Passed on. The run picks it up within a minute.');
  process.exit(0);
}
if (args[0] === '--change') {
  const n = Number((args[1] || '').replace('#', ''));
  if (!n || args.length !== 2 || process.stdin.isTTY) die(usage);
  const text = fs.readFileSync(0, 'utf8').trim();
  if (!text) die('Say what to change, on stdin.');
  if (text.length > 8000) die('That request is too long for a prompt (8000 characters at most). Put the detail in a PR comment and refer to it.');
  if (!alive(lock().pid)) die('No run is active here. Start one with: run.js ' + n + ', then send the change.');
  fs.appendFileSync(INBOX, 'change ' + n + ' ' + JSON.stringify(text) + '\n'); // JSON keeps it on one line
  console.log('Passed on. The run picks it up within a minute.');
  process.exit(0);
}
if (args[0] === '--max' && args.length === 2) {
  if (!/^(\d+|steady|speed)$/.test(args[1])) die(usage);
  if (!alive(lock().pid)) die('No run is active here. Give --max along with the issues when you start one.');
  fs.appendFileSync(INBOX, 'max ' + args[1] + '\n');
  console.log('Passed on. The run picks it up within a minute.');
  process.exit(0);
}
if (args[0] === '--next') next();
else main();

async function next() { // lines starting "* " are the ones worth interrupting the human for
  for (let i = 0; i < 60 && !alive(lock().pid); i++) await sleep(testing ? 100 : 1000);
  for (;;) {
    const running = alive(lock().pid); // before reading, so the last lines aren't missed
    const text = readFile(LOG), seen = Number(readFile(READ)) || 0;
    const fresh = text.slice(seen > text.length ? 0 : seen);
    if (/^\* /m.test(fresh) || !running) {
      fs.writeFileSync(READ, String(text.length));
      console.log(fresh.trim() || 'No news.');
      if (!running) console.log('The run has ended.');
      return;
    }
    await sleep(testing ? 5 : 2000);
  }
}

function main() {
for (let i = 0; i < args.length; i++) {
  if (args[i] === '--skip-verify') verify = false;
  else if (args[i] === '--verify') verify = true; // the default. Kept for old habits
  else if (args[i] === '--backlog') backlog = true;
  else if (args[i] === '--no-wait') wait = false;
  else if (args[i] === '--max') { if (/^(steady|speed)$/.test(args[i + 1])) mode = args[++i]; else max = Number(args[++i]); }
  else if (args[i] === '--hours') hours = Number(args[++i]);
  else if (/^#?\d+$/.test(args[i])) issues.push(Number(args[i].replace('#', '')));
  else die(usage);
}
if (backlog === !!issues.length || !(max >= 1) || !(hours > 0)) die(usage);

const command = (name, a) => (testing ? [process.execPath, [process.env.AUTOSHIP_TEST, name, ...a]] : [name, a]);
function run(name, a, opts = {}) {
  const [c, v] = command(name, a);
  const r = spawnSync(c, v, { encoding: 'utf8', maxBuffer: 1 << 26, ...opts });
  if (r.error && r.error.code !== 'ETIMEDOUT') die('Could not run ' + name + ': ' + r.error.message);
  return r;
}
function gh(...a) {
  const r = run('gh', a);
  if (r.status !== 0) throw new Error('gh ' + a.slice(0, 3).join(' ') + ': ' + (r.stderr || '').trim());
  return r.stdout;
}
const git = (...a) => run('git', a);
const print = (m) => { console.log(m); fs.appendFileSync(LOG, m + '\n'); };
const say = (m, important) => print((important ? '* ' : '  ') + new Date().toTimeString().slice(0, 5) + '  ' + m);

// --- checks before starting anything
const terminal = !!process.stdout.isTTY;
if (!testing && !terminal && process.platform !== 'win32') die('Run this in a normal terminal: claude --cloud needs one.');
fs.mkdirSync(DIR, { recursive: true });
const old = lock();
if (alive(old.pid)) die('A run is already active here (process ' + old.pid + '). Add issues to it with: run.js --add <issue>');
const branch = git('branch', '--show-current').stdout.trim();
if (!branch) die('Check out a branch first: a cloud session clones the one you are on.');
if (git('fetch', '-q', 'origin').status !== 0) die('git fetch origin failed.');
if (git('cat-file', '-e', 'origin/' + branch + ':.claude/skills/autoship-cloud/SKILL.md').status !== 0) {
  die('origin/' + branch + ' has no .claude/skills/autoship-cloud. Cloud sessions only see pushed files: commit and push .claude/, or switch to a branch that has it.');
}
if (!testing && !fs.existsSync('.claude/skills/autoship-land/SKILL.md')) die('.claude/skills/autoship-land is missing here. Run this from the project root, with Duckworks installed.');
const settings = git('show', 'origin/' + branch + ':.claude/workflow.md').stdout || '';
if (backlog && !/^- Backlog:[ \t]*on\b/m.test(settings)) {
  die('Backlog mode is off for this project. It merges work nobody asked for by number, so it has to be switched on: add "- Backlog: on" to .claude/workflow.md, commit and push it to ' + branch + '.');
}
if (backlog && !mode && !args.includes('--max')) mode = 'steady';
// On a public repo anyone can open an issue, and agents act on what it says. So no agent is
// started on an issue unless its author is on this line, however the issue got into the run.
const trusted = ((/^- Trusted:[ \t]*([^#\r\n]*)/m.exec(settings) || [])[1] || '').toLowerCase().split(/[\s,]+/).filter(Boolean);
if (!trusted.length) die('No trusted authors are set, so no issue can be started. Add "- Trusted: <GitHub account>" to .claude/workflow.md, commit and push it to ' + branch + '.');
const isTrusted = (i) => !!i.author && trusted.includes(String(i.author.login).toLowerCase());
const base = git('rev-parse', '-q', '--verify', 'origin/dev').status === 0 ? 'dev' : gh('repo', 'view', '--json', 'defaultBranchRef', '--jq', '.defaultBranchRef.name').trim();
for (const l of ['status:brief', 'status:cloud', 'status:built', 'status:progress', 'status:review', 'status:blocked']) gh('label', 'create', l, '--force');
// An earlier run may have been stopped while its local agent worked. Let that finish first.
const orphan = Date.now() - (old.localSince || 0) < 6 * 3600e3 ? old.local : null;
function saveLock(pid, since) { // swapped in whole: a reader that found it empty would think the run had ended
  const next = LOCK + '.new';
  fs.writeFileSync(next, JSON.stringify({ pid: process.pid, local: pid || null, localSince: since || null }));
  for (let i = 0; ; i++) { // Windows refuses while someone is reading the old one
    try { return fs.renameSync(next, LOCK); } catch (e) { if (i >= 100) throw e; }
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 5);
  }
}
for (const f of [LOG, READ, INBOX]) fs.writeFileSync(f, '');
saveLock(orphan, old.localSince); // last: --next reads the log as soon as it sees this

// --- the tracker
// One list per round holds every open issue, so following many costs no more than following one.
const FIELDS = 'number,title,body,state,stateReason,labels,author,updatedAt';
let open = new Map();
const closed = new Map(); // finished issues, which stay finished
const refresh = () => { open = new Map(JSON.parse(gh('issue', 'list', '--state', 'open', '--limit', '1000', '--json', FIELDS)).map((i) => [i.number, i])); };
function view(n) {
  if (open.has(n)) return open.get(n);
  if (closed.has(n)) return closed.get(n);
  const i = JSON.parse(gh('issue', 'view', String(n), '--json', FIELDS));
  if (isDone(i)) closed.set(n, i);
  return i;
}
const labelsOf = (i) => i.labels.map((l) => l.name);
const isDone = (i) => i.state === 'CLOSED' && i.stateReason === 'COMPLETED';
const line = (body, key) => { const m = new RegExp('^' + key + ':[ \\t]*(.*)$', 'm').exec((body || '').replace(/\r/g, '')); return m ? m[1].trim() : null; };
function setStatus(i, want) {
  const old = labelsOf(i).filter((l) => l.startsWith('status:') && l !== want);
  gh('issue', 'edit', String(i.number), '--add-label', want, ...(old.length ? ['--remove-label', old.join(',')] : []));
}
function unmet(i) { // null: no "Depends on:" line. Otherwise the open dependencies.
  const deps = line(i.body, 'Depends on');
  if (deps === null) return null;
  return [...deps.matchAll(/#(\d+)/g)].map((m) => Number(m[1])).filter((n) => {
    let d = view(n);
    for (let hops = 0; hops < 5; hops++) {
      const e = /#(\d+)/.exec(line(d.body, 'Replaced by epic') || '');
      if (!e) break;
      d = view(Number(e[1]));
    }
    return !isDone(d);
  });
}

// This account's own comments, oldest first. Anyone can comment on a public repo, and what these say reaches the chat.
const comments = (n) => JSON.parse(gh('issue', 'view', String(n), '--json', 'comments')).comments.filter((c) => c.viewerDidAuthor);
function question(n) { // what a blocked cloud session asked, if that is why it stopped
  const last = comments(n).pop(), m = last && /^Question:\s*([^]+)/.exec(last.body.replace(/\r/g, '').split('\n\n---\n')[0]);
  return m && m[1].replace(/\s+/g, ' ').trim().slice(0, 1000);
}
function checkQuiet(n, it) { // labels can't show that a session is waiting for an answer or has died, so look for signs of life
  const now = Date.now();
  if (now < (it.look || it.launched + QUIET)) return;
  const own = comments(n), ref = 'feat/issue-' + n + '-*';
  git('fetch', '-q', 'origin', '+refs/heads/' + ref + ':refs/remotes/origin/' + ref);
  const [when, ...message] = git('log', '-1', '--format=%ct%n%B', '--glob=refs/remotes/origin/' + ref).stdout.split('\n');
  const signs = own.map((c) => ({ at: Date.parse(c.createdAt), text: c.body })).concat({ at: Number(when) * 1000, text: message.join('\n') });
  const active = Math.max(it.launched, ...signs.map((x) => x.at));
  if (now - active < QUIET) { it.look = active + QUIET; return; }
  it.look = now + QUIET;
  if (it.warned === active) return; // once for each quiet spell
  it.warned = active;
  // A change runs in a new session, so a link from before it was sent is the wrong one.
  const link = signs.filter((x) => x.at >= (it.sent || 0)).sort((a, b) => b.at - a.at).map((x) => (/https:\/\/claude\.ai\/code\/session_\w+/.exec(x.text) || [])[0]).find(Boolean);
  say('#' + n + ' MAY NEED YOU: no commits or comments for ' + Math.round((now - active) / 60e3) + ' min. It may be waiting for an answer, or just busy. Its session: ' + (link || 'not posted, so look for it at https://claude.ai/code'), true);
}

// --- work
const items = new Map(); // issue number -> { note, state, launched, tried: Set, status, epic }
// state: moving, you (needs the human), held (waits for another issue) or final
const add = (n, epic) => { if (!items.has(n)) items.set(n, { note: '', state: 'moving', launched: 0, tried: new Set(), status: null, epic }); };
issues.forEach((n) => add(n));
function note(n, m, state = 'moving') {
  const it = items.get(n);
  if (it.note !== m) say('#' + n + ' ' + (state === 'you' ? 'NEEDS YOU: ' : '') + m, state === 'you' || state === 'final');
  it.note = m; it.state = state;
  return state === 'moving';
}
const live = (n) => items.has(n) && (items.get(n).state === 'moving' || (wait && items.get(n).state !== 'final'));

function cloud(prompt) {
  if (terminal || testing) return run('claude', ['--cloud', prompt], { stdio: 'inherit' }).status;
  // claude --cloud needs a terminal and a Claude chat doesn't give us one, so open a small window.
  // The prompt goes in a file: it can hold the human's own words, which cmd.exe would try to interpret.
  const ask = path.resolve(at('autoship-prompt')), result = path.resolve(at('autoship-window')), quote = (s) => '"' + s + '"';
  fs.rmSync(result, { force: true });
  fs.writeFileSync(ask, prompt);
  spawnSync('cmd.exe', ['/d', '/s', '/c', quote(['start', '"autoship"', '/min', '/wait', quote(process.execPath), quote(__filename), '--window', quote(ask), quote(result)].join(' '))],
    { windowsVerbatimArguments: true, timeout: 180000 });
  return readFile(result) === '0' ? 0 : 1;
}

function launch(i, change) {
  const n = i.number, it = items.get(n), before = labelsOf(i).find((l) => l.startsWith('status:')) || 'status:brief';
  // Claimed here, so nothing else starts it. --resume tells the session the claim is its own.
  setStatus(i, 'status:cloud');
  const prompt = 'Read .claude/skills/autoship-cloud/SKILL.md and follow it. ARGUMENTS: ' + n + ' --resume' + (change ? ' --change\n\nThe human asks for this change:\n' + change : '');
  if (cloud(prompt) !== 0) {
    // "built" would get it merged without the change the human asked for.
    const back = change && before === 'status:built' ? 'status:blocked' : before;
    gh('issue', 'edit', String(n), '--add-label', back, '--remove-label', 'status:cloud');
    it.failed = true;
    if (change) { say('#' + n + ' NEEDS YOU: could not start a cloud session, so the change was not sent. Send it again', true); return false; }
    return note(n, 'could not start a cloud session. Run this in a terminal to see why: claude --cloud "' + prompt + '"', 'you');
  }
  it.status = 'cloud';
  it.launched = it.sent = Date.now();
  it.look = 0;
  return note(n, 'building in the cloud: ' + (change ? 'your change to ' : '') + i.title);
}

let local = null; // the one local agent that may be running
const queue = [];
function handOff(n, kind, prompt, why, agent = 'orchestrator') {
  const it = items.get(n);
  if (it.tried.has(kind)) return false;
  it.tried.add(kind);
  queue.push({ n, kind, prompt, why, agent });
  note(n, 'waiting for the local agent: ' + why);
  return true;
}
function startLocal() {
  if (local || !queue.length || (orphan && alive(orphan))) return;
  const job = queue.shift();
  local = job;
  const log = at('autoship-agent-' + job.n + '.log'), fd = fs.openSync(log, 'a');
  note(job.n, 'local agent: ' + job.why + ' (its report: ' + log.replace(/\\/g, '/') + ')');
  const [c, v] = command('claude', ['-p', '--agent', job.agent, '--permission-mode', 'auto', '--chrome', job.prompt]);
  // 0: wait for stage agents however long they take, not the usual 10 minutes.
  const p = spawn(c, v, { stdio: ['ignore', fd, fd], windowsHide: true, env: { ...process.env, CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS: '0' } });
  fs.closeSync(fd);
  saveLock(p.pid, Date.now());
  const end = (code) => { if (local === job) { local = null; saveLock(); if (code) say('#' + job.n + ' local agent exited with ' + code); } };
  p.on('error', (e) => { say(e.message); end(1); });
  p.on('exit', end);
}
const busyLocally = (n) => (local && local.n === n) || queue.some((j) => j.n === n);

function step(n) { // looks at one issue; returns true while it is still moving
  const it = items.get(n);
  if (busyLocally(n)) return true;
  if (it.state === 'final' && !it.change) return false;
  const i = view(n), labels = labelsOf(i), has = (s) => labels.includes('status:' + s);
  if (it.change && (i.state === 'CLOSED' || labels.includes('epic'))) {
    it.change = null;
    say('#' + n + ' NEEDS YOU: the change was not sent, because this ' + (i.state === 'CLOSED' ? 'is already closed. It needs a new issue' : 'is an epic. Send it to one of its tasks'), true);
  }
  if (i.state === 'CLOSED') return note(n, isDone(i) ? 'done' : 'closed as not planned', 'final');
  if (!isTrusted(i)) return note(n, 'not started: it was written by ' + ((i.author && i.author.login) || 'a deleted account') + ', who is not on the "- Trusted:" line of .claude/workflow.md', 'you');

  // The label can also be changed by the human, or by a chat acting for them.
  const status = (labels.find((l) => l.startsWith('status:')) || 'status:brief').slice(7), was = it.status;
  if (status !== was) {
    it.status = status;
    if (status === 'built') it.tried.delete('land');          // built again after changes
    it.asked = undefined;
    // Already building when this run started: count from its last activity, not from now.
    if (status === 'cloud') { it.launched = (was === null && Date.parse(i.updatedAt)) || Date.now(); it.look = 0; }
    if (status === 'brief' && was !== 'cloud') it.launched = 0; // sent back to the start
  }

  // Before anything that could merge it. It doesn't wait for a free slot: the human asked for it now.
  if (it.change && !has('cloud')) {
    const change = it.change;
    it.change = null; it.failed = false;
    return launch(i, change);
  }
  if (it.change && !it.held) { it.held = true; say('#' + n + ' is still building, so the change goes in when that build ends', true); }

  if (labels.includes('epic')) {
    const scope = line(i.body, 'Scope'), slug = line(i.body, 'Epic slug') || (/plan\/epics\/([^/]+)\//.exec(scope || '') || [])[1];
    git('fetch', '-q', 'origin');
    if (!slug || git('cat-file', '-e', 'origin/' + base + ':plan/epics/' + slug + '/scope.md').status !== 0) {
      return note(n, "is an epic whose scope hasn't merged: run /autoship " + n + ' locally', 'you');
    }
    const tasks = JSON.parse(gh('issue', 'list', '--label', 'epic:' + slug, '--state', 'all', '--limit', '200', '--json', 'number,state,stateReason'));
    tasks.filter((t) => t.state === 'OPEN').forEach((t) => add(t.number, n));
    if (tasks.length && tasks.every(isDone)) {
      return handOff(n, 'close', '/autoship ' + n, 'closing out the epic') || note(n, 'the epic close-out did not finish: see its report', 'you');
    }
    const open = tasks.filter((t) => !isDone(t));
    if (!open.length) return note(n, 'is an epic with no tasks', 'you');
    if (open.some((t) => t.state === 'CLOSED')) return note(n, 'epic: a task was closed as not planned, so it cannot be closed out automatically', 'you');
    if (open.some((t) => items.get(t.number).state === 'moving')) return note(n, 'epic: working through its tasks');
    return note(n, 'epic: paused until its tasks are sorted out', 'held');
  }

  if (has('cloud')) {
    it.launched = it.launched || Date.now(); // started by an earlier run: watch it
    if (Date.now() - it.launched > hours * 3600e3) return note(n, 'still building after ' + hours + 'h: check its cloud session', 'you');
    checkQuiet(n, it);
    return note(n, it.note.startsWith('building') ? it.note : 'building in the cloud: ' + i.title);
  }
  if (has('built')) {
    return handOff(n, 'land', '/autoship-land ' + n + (verify ? '' : ' --skip-verify'), 'testing it, then merging it if it is low or med') || note(n, 'built but not merged: see the local agent\'s report', 'you');
  }
  if (has('review')) return note(n, 'ready for your review (rated high or critical)', 'you');
  if (has('progress')) return note(n, it.tried.size ? 'the local agent stopped part-way: see its report' : 'is being worked on by another session', 'you');
  if (has('blocked') && (it.launched || it.tried.size || it.epic)) {
    if (it.asked === undefined) it.asked = question(n);
    return note(n, it.asked ? 'the cloud session asks: ' + it.asked : 'blocked: the reason is in a comment on the issue', 'you');
  }
  if (it.launched && status === 'brief') { // the cloud found it too large for one PR
    return handOff(n, 'split', '/autoship ' + n + ' --split-only', 'splitting it into tasks') || note(n, 'too large, and splitting it did not finish: see the local agent\'s report', 'you');
  }
  if (it.failed) return false;

  const waiting = unmet(i);
  if (waiting === null) return note(n, 'not started: it needs a "Depends on:" line', 'you');
  if (waiting.length) {
    const list = waiting.map((d) => '#' + d).join(', ');
    if (!waiting.every((d) => items.has(d))) return note(n, 'not started: it depends on ' + list + ', not all of which are in this run', 'you');
    return note(n, 'waiting on ' + list, waiting.every(live) ? 'held' : 'you');
  }
  if (buildingNow() >= max) return note(n, max ? 'waiting for a free slot' + (mode ? '' : ' (--max ' + max + ')') : 'waiting: new cloud sessions are paused');
  return launch(i);
}

const buildingNow = () => [...items.values()].filter((x) => x.launched && x.note.startsWith('building')).length;

// --- backlog mode: choose what to start next
let ciChecked = 0, ciBad = false, quiet = null, unlisted = false;
function ciFailing() { // the latest finished run of each workflow on the base branch
  if (Date.now() - ciChecked < (testing ? 0 : 5 * 60e3)) return ciBad;
  ciChecked = Date.now();
  const seen = new Set(), bad = [];
  for (const r of JSON.parse(gh('run', 'list', '--branch', base, '--event', 'push', '--limit', '20', '--json', 'workflowName,status,conclusion'))) {
    if (r.status !== 'completed' || r.conclusion === 'cancelled' || r.conclusion === 'skipped' || seen.has(r.workflowName)) continue;
    seen.add(r.workflowName);
    if (r.conclusion !== 'success' && r.conclusion !== 'neutral') bad.push(r.workflowName);
  }
  if (!!bad.length !== ciBad) {
    say(bad.length ? 'NEEDS YOU: CI is failing on ' + base + ' (' + bad.join(', ') + '). Only issues labelled "next" will start until it passes' : 'CI passes on ' + base + ' again: carrying on', true);
  }
  return (ciBad = !!bad.length);
}
function pick() { // adds ready issues to fill the free slots; returns true if it added any
  const mine = [...open.values()].filter((i) => isTrusted(i) && !items.has(i.number));
  const has = (i, l) => labelsOf(i).includes(l);
  let added = 0;
  const take = (i) => { add(i.number); added++; };
  // Left over from an earlier run, or waiting for the human.
  mine.filter((i) => ['status:cloud', 'status:built', 'status:review'].some((l) => has(i, l)) && !has(i, 'epic')).forEach(take);
  // Epics with every task finished: these only need closing.
  mine.filter((i) => has(i, 'epic')).forEach((i) => {
    const slug = line(i.body, 'Epic slug') || (/plan\/epics\/([^/]+)\//.exec(line(i.body, 'Scope') || '') || [])[1];
    if (slug && ![...open.values()].some((t) => has(t, 'epic:' + slug))) take(i);
  });
  const soon = [...items.values()].filter((x) => x.state === 'moving' && !x.launched && !x.tried.size && (!x.status || x.status === 'brief')).length;
  let free = max - buildingNow() - soon;
  if (free > 0) {
    const ready = mine.filter((i) => has(i, 'status:brief') && !has(i, 'later') && !has(i, 'epic') && !items.has(i.number));
    const noLine = ready.filter((i) => line(i.body, 'Depends on') === null);
    if (noLine.length && !unlisted) { unlisted = true; say('skipping issues with no "Depends on:" line: ' + noLine.map((i) => '#' + i.number).join(', ')); }
    // next first, then bugs, then tasks of epics already underway, then the oldest
    const rank = (i) => (has(i, 'next') ? 0 : has(i, 'bug') ? 1 : labelsOf(i).some((l) => l.startsWith('epic:')) ? 2 : 3);
    ready.sort((a, b) => rank(a) - rank(b) || a.number - b.number);
    const onlyNext = ciFailing();
    for (const i of ready) {
      if (free <= 0) break;
      if (onlyNext && !has(i, 'next')) continue;
      const deps = unmetOpen(i);
      if (deps || (unmet(i) || [0]).length) continue;
      take(i); free--;
    }
    const idle = !added && !local && !queue.length && ![...items.values()].some((x) => x.state === 'moving');
    if (idle && quiet !== 'idle') say('nothing in the backlog is ready to start. Watching for new issues, and for blocked or waiting ones to clear', true);
    quiet = idle ? 'idle' : null;
  }
  return added > 0;
}
// A quick no, without asking GitHub: a dependency that is still open, or no line at all.
const unmetOpen = (i) => { const d = line(i.body, 'Depends on'); return d === null || [...d.matchAll(/#(\d+)/g)].some((m) => open.has(Number(m[1]))); };

// --- pacing to the plan's usage limits
let pace = null, checked = 0, unread = 0;
function setMode(m) {
  mode = m; pace = createPace(m); checked = 0; unread = 0;
  if (!max) max = START;
  say('pacing: ' + m + (m === 'steady' ? ", spreading the week's allowance" : ', filling each 5-hour window') + '. Starting at ' + max + ' at once');
}
function adjust() {
  if (!mode || Date.now() - checked < (testing ? 0 : 5 * 60e3)) return;
  checked = Date.now();
  let usage = null;
  try { usage = parseUsage(JSON.parse(run('claude', ['-p', '/usage', '--output-format', 'json'], { timeout: 60000, stdio: ['ignore', 'pipe', 'ignore'] }).stdout).result, Date.now()); } catch {}
  if (!usage) { // keep the number for a while, then stop guessing
    if (++unread === 6) { max = Math.min(max || START, START); mode = null; say('NEEDS YOU: cannot read your plan usage, so pacing is off. Building up to ' + max + ' at once', true); }
    return;
  }
  unread = 0;
  const r = pace(usage, max, buildingNow());
  if (r.why) say(r.why, r.max === 0 || r.why.startsWith('carrying on'));
  max = r.max;
}

function readInbox() {
  const text = readFile(INBOX);
  if (!text) return;
  fs.writeFileSync(INBOX, '');
  for (const l of text.trim().split('\n')) {
    const [what, num] = l.split(' '), n = Number(num);
    if (what === 'max' && /^(steady|speed)$/.test(num)) {
      setMode(num);
    } else if (what === 'max') {
      mode = null;
      max = n;
      say(max ? 'now building up to ' + max + ' at once' : 'paused: no new cloud sessions will start');
    } else if (what === 'add') {
      if (busyLocally(n)) continue;
      const { epic, change } = items.get(n) || {};
      items.delete(n);
      add(n, epic);
      items.get(n).change = change;
    } else if (what === 'change') {
      add(n);
      const it = items.get(n), text = JSON.parse(l.slice(l.indexOf('"')));
      it.change = it.change ? it.change + '\n\n' + text : text;
      it.held = false;
      // Not merged first. An agent already on it finishes, and then the change is sent.
      for (let k = queue.length - 1; k >= 0; k--) if (queue[k].n === n) { it.tried.delete(queue[k].kind); queue.splice(k, 1); }
    } else if (what === 'approve') {
      const it = items.get(n);
      if (!it || it.status !== 'review') { say('#' + n + ' is not waiting for a review, so the approval was ignored', true); continue; }
      if (busyLocally(n)) continue;
      it.tried.delete('approve');
      // The merge skill itself checks that the approval is recorded and newer than the last commit.
      handOff(n, 'approve', '/finish-cleanup the PR for issue #' + n + '. Go ahead only if the approval your preconditions ask for is recorded on the PR.', 'merging the PR you approved', 'merger');
    }
  }
}

(async () => {
  let failures = 0;
  process.on('exit', () => { try { if (!local) fs.rmSync(LOCK, { force: true }); } catch {} });
  if (mode) setMode(mode);
  for (;;) {
    readInbox();
    adjust();
    let moving = false;
    try { refresh(); if (backlog && pick()) moving = true; }
    catch (e) { say(e.message); if (++failures >= 30) { say('GitHub keeps failing, so the run has stopped.', true); die('Rerun the same command to carry on.'); } await sleep(POLL); continue; }
    const before = items.size, notes = () => [...items.values()].map((x) => x.note).join('|'), was = notes();
    for (const n of [...items.keys()]) {
      try { if (step(n)) moving = true; failures = 0; }
      catch (e) { say(e.message); moving = true; if (++failures >= 30) { say('GitHub keeps failing, so the run has stopped.', true); die('GitHub keeps failing. Rerun the same command to carry on.'); } }
    }
    startLocal();
    // Go round again if anything changed: it may have unblocked something earlier in the list.
    const parked = wait && (backlog || [...items.values()].some((x) => x.state !== 'final'));
    if (!moving && !parked && !local && !queue.length && items.size === before && notes() === was && !readFile(INBOX)) break;
    await sleep(POLL);
  }
  print('\nResult');
  for (const [n, it] of items) print('  #' + n + '  ' + it.note);
})();
}
