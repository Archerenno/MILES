#!/usr/bin/env node
// Tests for run.js against a pretend GitHub: this file also stands in for gh, git and
// claude. Nothing real is called. Usage: node skills/autoship-cloud/test-run.js
'use strict';
const fs = require('fs'), os = require('os'), path = require('path');
const { spawn, spawnSync } = require('child_process');
const db = process.env.AUTOSHIP_DB;

if (db) { // --- standing in for a command
  // The local agent runs alongside other calls, so take turns with the file.
  const turn = db + '.lock', take = () => { for (;;) { try { return fs.mkdirSync(turn); } catch { Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 2); } } };
  let mine = true;
  const give = () => { if (mine) { mine = false; fs.rmdirSync(turn); } };
  take(); process.on('exit', give);
  const [, , name, ...a] = process.argv, s = JSON.parse(fs.readFileSync(db, 'utf8'));
  const save = () => fs.writeFileSync(db, JSON.stringify(s));
  const opt = (k) => (a.includes(k) ? a[a.indexOf(k) + 1] : null);
  const status = (n, l, d = s) => { const i = d.issues[n]; i.labels = i.labels.filter((x) => !x.startsWith('status:')); if (l) i.labels.push('status:' + l); };
  const out = (n) => { const i = s.issues[n]; return { number: Number(n), title: 't' + n, body: i.body, state: i.done ? 'CLOSED' : 'OPEN', stateReason: i.done ? 'COMPLETED' : '', labels: i.labels.map((x) => ({ name: x })) }; };
  const cloudDone = () => { for (const n in s.issues) { const i = s.issues[n]; if (i.building && --i.building === 0) status(n, i.result || 'built'); } save(); };
  const person = (n) => { // the human acts once, a few looks after an issue stops for them
    const h = s.human[n], i = s.issues[n], now = i.labels.find((l) => l.startsWith('status:'));
    if (!h || h.did || now !== 'status:' + h.when) return;
    if (++h.looks < 4) return save();
    h.did = true;
    if (h.label) { status(n, h.label); if (h.label === 'cloud') { i.building = 3; i.result = 'built'; } }
    if (h.say) fs.appendFileSync(path.join(path.dirname(db), 'state', 'autoship-run.inbox'), h.say + '\n');
    save();
  };
  if (name === 'git') {
    if (a[0] === 'branch') console.log('main');
    if (a[0] === 'rev-parse') process.exit(1);
    if (a[0] === 'cat-file' && a[2].includes('.claude') && s.notPushed) process.exit(1);
  } else if (name === 'gh') {
    if (a[0] === 'repo') console.log('main');
    if (a[1] === 'view' && a[0] === 'issue') { cloudDone(); person(a[2]); console.log(JSON.stringify(out(a[2]))); }
    if (a[1] === 'list') console.log(JSON.stringify(Object.keys(s.issues).filter((n) => s.issues[n].labels.includes(opt('--label'))).map(out)));
    if (a[1] === 'edit') {
      const i = s.issues[a[2]], drop = (opt('--remove-label') || '').split(',');
      i.labels = i.labels.filter((x) => !drop.includes(x)); i.labels.push(opt('--add-label')); save();
    }
  } else if (a[1] === '/usage') {
    const u = s.usage && (s.usage.length > 1 ? s.usage.shift() : s.usage[0]); save();
    const at = (h) => { const d = new Date(Date.now() + h * 3600e3); return d.toLocaleString('en-US', { month: 'short' }) + ' ' + d.getDate() + ', ' + (d.getHours() % 12 || 12) + ':' + String(d.getMinutes()).padStart(2, '0') + (d.getHours() < 12 ? 'am' : 'pm'); };
    console.log(JSON.stringify({ result: u ? 'Current session: ' + u[0] + '% used · resets ' + at(3) + ' (x)\nCurrent week (all models): ' + u[1] + '% used · resets ' + at(80) + ' (x)' : 'nope' }));
  } else if (a[0] === '--cloud') {
    const n = /ARGUMENTS: (\d+) --resume$/.exec(a[1])[1];
    s.log.push('cloud ' + n);
    if (s.cloudFails) { save(); process.exit(1); }
    if (s.once && s.log.filter((l) => l === 'cloud ' + n).length > 1) s.issues[n].result = 'built';
    s.issues[n].building = 6;
    s.most = Math.max(s.most || 0, Object.values(s.issues).filter((i) => i.building).length);
    save();
  } else {
    const p = a[a.length - 1], n = /\d+/.exec(p)[0], i = s.issues[n];
    s.log.push(p);
    if (s.localBusy) s.log.push('OVERLAP');
    if (s.localCrashes) { save(); process.exit(1); }
    s.localBusy = true; save(); give();
    setTimeout(() => {
      take(); mine = true;
      const t = JSON.parse(fs.readFileSync(db, 'utf8')); t.localBusy = false;
      const me = t.issues[n];
      if (p.includes('--split-only')) {
        me.labels = ['epic']; me.body += '\nEpic slug: big\nScope: plan/epics/big/scope.md';
        t.issues[31] = { body: 'Depends on: none', labels: ['epic:big'] };
        t.issues[32] = { body: 'Depends on: #31', labels: ['epic:big'] };
      } else if (i.landBlocks) status(n, 'blocked', t);
      else { me.done = true; status(n, 'done', t); }
      fs.writeFileSync(db, JSON.stringify(t));
    }, 60);
  }
  return;
}

let fails = 0;
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'autoship-'));
function scenario(name, issues, args, check, { human, ...extra } = {}) {
  const f = path.join(tmp, 'db.json');
  for (const i of Object.values(issues)) { i.labels = i.labels || []; i.body = i.body === undefined ? 'Depends on: none' : i.body; }
  fs.writeFileSync(f, JSON.stringify({ issues, log: [], human: human || {}, ...extra }));
  const r = spawnSync(process.execPath, [path.join(__dirname, 'run.js'), ...args, ...(human ? [] : ['--no-wait'])], { encoding: 'utf8', timeout: 60000, env: { ...process.env, AUTOSHIP_TEST: __filename, AUTOSHIP_DB: f } });
  const s = JSON.parse(fs.readFileSync(f, 'utf8')), out = r.stdout + r.stderr;
  if (r.status !== null && check(s, out, r.status)) console.log('ok    ' + name);
  else { fails++; console.log('FAIL  ' + name + '\n' + out + '\n' + JSON.stringify(s)); }
}
const seq = (s) => s.log.join(' | ');

scenario('builds in the cloud, then lands locally', { 12: {} }, ['12'], (s, o) => seq(s) === 'cloud 12 | /autoship-land 12' && /#12 {2}done/.test(o));
scenario('passes --verify on', { 12: {} }, ['12', '--verify'], (s) => seq(s) === 'cloud 12 | /autoship-land 12 --verify');
scenario('respects --max and never overlaps local agents', { 1: {}, 2: {}, 3: {}, 4: {} }, ['1', '2', '3', '4', '--max', '2'], (s) => s.most === 2 && !s.log.includes('OVERLAP') && Object.values(s.issues).every((i) => i.done));
scenario('waits for a dependency in the same run, in any order', { 1: { body: 'Depends on: #2' }, 2: {} }, ['1', '2'], (s) => seq(s) === 'cloud 2 | /autoship-land 2 | cloud 1 | /autoship-land 1');
scenario("doesn't start on an unmet dependency outside the run", { 1: { body: 'Depends on: #2' }, 2: {} }, ['1'], (s, o) => !s.log.length && /depends on #2/.test(o));
scenario('needs a Depends on line', { 1: { body: 'hi' } }, ['1'], (s, o) => !s.log.length && /needs a "Depends on:" line/.test(o));
scenario('leaves high PRs for the human', { 1: { result: 'review' } }, ['1'], (s, o) => seq(s) === 'cloud 1' && /NEEDS YOU: ready for your review/.test(o));
scenario('reports a blocked build', { 1: { result: 'blocked' } }, ['1'], (s, o) => seq(s) === 'cloud 1' && /blocked/.test(o));
scenario('retries an issue that was blocked before', { 1: { labels: ['status:blocked'] } }, ['1'], (s) => seq(s) === 'cloud 1 | /autoship-land 1');
scenario('lands once, even if landing is blocked', { 1: { landBlocks: true } }, ['1'], (s, o) => seq(s) === 'cloud 1 | /autoship-land 1' && /blocked/.test(o));
scenario("doesn't loop when the local agent crashes", { 1: {} }, ['1'], (s, o) => seq(s) === 'cloud 1 | /autoship-land 1' && /NEEDS YOU: built but not merged/.test(o), { localCrashes: true });
scenario('picks up a finished build from an earlier run', { 1: { labels: ['status:built'] } }, ['1'], (s) => seq(s) === '/autoship-land 1');
scenario('watches a build that is still running, without a second one', { 1: { labels: ['status:cloud'], building: 5 } }, ['1'], (s) => seq(s) === '/autoship-land 1');
scenario('leaves an issue another session is on', { 1: { labels: ['status:progress'] } }, ['1'], (s) => !s.log.length);
scenario('puts the label back if the cloud session fails to start', { 1: {} }, ['1'], (s, o) => s.issues[1].labels.join() === 'status:brief' && /could not start/.test(o), { cloudFails: true });
scenario('splits a large issue, builds its tasks in order and closes the epic', { 30: { result: 'brief' } }, ['30'],
  (s) => seq(s) === 'cloud 30 | /autoship 30 --split-only | cloud 31 | /autoship-land 31 | cloud 32 | /autoship-land 32 | /autoship 30');

// Waiting for the human, which is the default
const H = (o) => ({ human: { 1: { looks: 0, ...o } } });
scenario('merges a PR the human approves, then starts what depended on it', { 1: { result: 'review' }, 2: { body: 'Depends on: #1' } }, ['1', '2'],
  (s) => /^cloud 1 \| \/finish-cleanup the PR for issue #1\. .* \| cloud 2 \| \/autoship-land 2$/.test(seq(s)), H({ when: 'review', say: 'approve 1' }));
scenario('lands a PR again after the human asks for changes', { 1: { result: 'review' } }, ['1'], (s) => seq(s) === 'cloud 1 | /autoship-land 1', H({ when: 'review', label: 'cloud' }));
scenario('retries a blocked issue when asked', { 1: { result: 'blocked' } }, ['1'], (s) => s.log[1] === 'cloud 1' && s.log.length >= 2, { ...H({ when: 'blocked', say: 'add 1' }), human: { 1: { looks: 0, when: 'blocked', say: 'add 1' } }, once: true });
scenario("sending an issue back to the start isn't mistaken for a split", { 1: { result: 'blocked' } }, ['1'], (s) => !seq(s).includes('split') && s.log[1] === 'cloud 1', { ...H({ when: 'blocked', label: 'brief' }), once: true });
scenario('adds an issue to a run', { 1: { result: 'review' }, 5: {} }, ['1'], (s) => s.log.includes('cloud 5') && s.log.includes('/autoship-land 5') && s.issues[1].done, { human: { 1: { looks: 0, when: 'review', say: 'add 5\napprove 1' } } });
const raise = (n) => ({ human: { 1: { looks: 0, when: 'review', say: 'max ' + n + '\nadd 2\nadd 3\nadd 4\napprove 1' } } });
scenario('raises --max during a run', { 1: { result: 'review' }, 2: {}, 3: {}, 4: {} }, ['1', '--max', '1'], (s) => s.most === 3 && s.issues[4].done, raise(3));
scenario('lowers --max during a run', { 1: { result: 'review' }, 2: {}, 3: {}, 4: {} }, ['1', '--max', '3'], (s) => s.most === 1 && s.issues[4].done, raise(1));
scenario('pauses at --max 0, then carries on', { 1: { result: 'review' }, 2: {}, 3: { labels: ['status:review'] } }, ['1', '3'], (s, o) => /new cloud sessions are paused/.test(o) && s.issues[2].done,
  { human: { 1: { looks: 0, when: 'review', say: 'max 0\nadd 2\napprove 1' }, 3: { looks: -40, when: 'review', say: 'max 2\napprove 3' } } });
scenario('--max speed holds off while the window is full, then carries on', { 1: {} }, ['1', '--max', 'speed'], (s, o) => /paused: this 5-hour window is used up \(window 95%/.test(o) && /carrying on/.test(o) && s.issues[1].done, { usage: [[95, 20], [95, 20], [95, 20], [2, 20]] });
scenario('--max steady holds off when ahead of the week', { 1: {} }, ['1', '--max', 'steady'], (s, o) => /paused: today's share of the week/.test(o) && s.issues[1].done, { usage: [[10, 85], [10, 85], [10, 30]] });
scenario('switches to pacing and back during a run', { 1: { result: 'review' }, 2: {} }, ['1'], (s, o) => /pacing: speed/.test(o) && /now building up to 4/.test(o) && s.issues[2].done, { usage: [[10, 10]], human: { 1: { looks: 0, when: 'review', say: 'max speed\nadd 2\nmax 4\napprove 1' } } });
scenario('unreadable usage turns pacing off, not the run', { 1: {} }, ['1', '--max', 'speed'], (s, o) => /pacing is off/.test(o) && s.issues[1].done);
scenario('ignores an approval for an issue that is not in review', { 1: { result: 'review' }, 5: {} }, ['1'], (s, o) => !seq(s).includes('issue #5') && /#5 is not waiting for a review/.test(o), { human: { 1: { looks: 0, when: 'review', say: 'approve 5\napprove 1' } } });
scenario('stops first if the skill is not pushed', { 1: {} }, ['1'], (s, o, code) => code === 1 && !s.log.length && /commit and push/.test(o), { notPushed: true });
scenario('rejects bad arguments', { 1: {} }, ['1', '--nope'], (s, o, code) => code === 1 && !s.log.length);


// The commands that talk to a run
(async () => {
  const f = path.join(tmp, 'db.json'), env = { ...process.env, AUTOSHIP_TEST: __filename, AUTOSHIP_DB: f }, js = path.join(__dirname, 'run.js');
  const call = (...a) => spawnSync(process.execPath, [js, ...a], { encoding: 'utf8', env, timeout: 30000 });
  const check = (name, good, shown) => { if (good) console.log('ok    ' + name); else { fails++; console.log('FAIL  ' + name + '\n' + shown); } };
  let r = call('--approve', '1');
  check('--approve needs an active run', r.status === 1 && /No run is active/.test(r.stderr), r.stdout + r.stderr);
  fs.writeFileSync(f, JSON.stringify({ issues: { 1: { body: 'Depends on: none', labels: [], result: 'review' } }, log: [], human: {} }));
  const p = spawn(process.execPath, [js, '1'], { env, stdio: 'ignore' }), ended = new Promise((d) => p.on('exit', d));
  r = call('--next');
  check('--next waits for what needs the human', /^\* .*#1 NEEDS YOU: ready for your review/m.test(r.stdout) && !/ended/.test(r.stdout), r.stdout + r.stderr);
  r = call('2');
  check('a second run is refused', r.status === 1 && /already active/.test(r.stderr), r.stdout + r.stderr);
  call('--approve', '1');
  r = call('--next');
  check('--next then reports the merge, without repeating', /^\* .*#1 done/m.test(r.stdout) && !/ready for your review/.test(r.stdout), r.stdout + r.stderr);
  await ended;
  r = call('--next');
  check('--next says when the run has ended', /The run has ended/.test(r.stdout), r.stdout + r.stderr);
  fs.rmSync(tmp, { recursive: true });
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})();
