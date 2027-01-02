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
  const out = (n) => { const i = s.issues[n]; return { updatedAt: i.updatedAt, number: Number(n), title: 't' + n, body: i.body, state: i.done ? 'CLOSED' : 'OPEN', stateReason: i.done ? 'COMPLETED' : '', labels: i.labels.map((x) => ({ name: x })), author: { login: i.by || 'me' } }; };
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
    if (a[0] === 'show') console.log('- Team: solo\n' + (s.trusted === undefined ? '- Trusted: me\n' : s.trusted) + (s.setting || ''));
    if (a[0] === 'rev-parse') process.exit(1);
    if (a[0] === 'log' && s.commit) console.log(Math.floor((Date.now() - s.commit.ago) / 1000) + '\n' + s.commit.text);
    if (a[0] === 'cat-file' && a[2].includes('.claude') && s.notPushed) process.exit(1);
  } else if (name === 'gh') {
    if (a[0] === 'repo') console.log('main');
    if (a[0] === 'run') console.log(JSON.stringify([{ workflowName: 'CI', status: 'completed', conclusion: s.ci && s.ci.length ? (s.ci.length > 1 ? s.ci.shift() : s.ci[0]) : 'success' }])), save();
    if (a[1] === 'view' && opt('--json') === 'comments') console.log(JSON.stringify({ comments: s.issues[a[2]].comments || [] }));
    else if (a[1] === 'view' && a[0] === 'issue') { s.views = (s.views || 0) + 1; save(); console.log(JSON.stringify(out(a[2]))); }
    if (a[0] === 'issue' && a[1] === 'list' && opt('--state') === 'open') { // once a round: time passes
      cloudDone(); Object.keys(s.issues).forEach(person);
      if (s.later) { if (--s.later.in === 0) s.issues[s.later.n] = { body: 'Depends on: none', labels: ['status:brief'] }; save(); }
      console.log(JSON.stringify(Object.keys(s.issues).filter((n) => !s.issues[n].done).map(out)));
    } else if (a[0] === 'issue' && a[1] === 'list') console.log(JSON.stringify(Object.keys(s.issues).filter((n) => s.issues[n].labels.includes(opt('--label'))).map(out)));
    if (a[1] === 'edit') {
      const i = s.issues[a[2]], drop = (opt('--remove-label') || '').split(',');
      i.labels = i.labels.filter((x) => !drop.includes(x)); i.labels.push(opt('--add-label')); save();
    }
  } else if (a[1] === '/usage') {
    const u = s.usage && (s.usage.length > 1 ? s.usage.shift() : s.usage[0]); save();
    const at = (h) => { const d = new Date(Date.now() + h * 3600e3); return d.toLocaleString('en-US', { month: 'short' }) + ' ' + d.getDate() + ', ' + (d.getHours() % 12 || 12) + ':' + String(d.getMinutes()).padStart(2, '0') + (d.getHours() < 12 ? 'am' : 'pm'); };
    console.log(JSON.stringify({ result: u ? 'Current session: ' + u[0] + '% used · resets ' + at(3) + ' (x)\nCurrent week (all models): ' + u[1] + '% used · resets ' + at(80) + ' (x)' : 'nope' }));
  } else if (a[0] === '--cloud') {
    const [, n, change] = /ARGUMENTS: (\d+) --resume(?: --change\n\nThe human asks for this change:\n([^]+))?$/.exec(a[1]);
    s.log.push((change ? 'change ' : 'cloud ') + n + (change ? ': ' + change : ''));
    if (change) { s.issues[n].result = 'built'; s.issues[n].landBlocks = false; }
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
      } else if (i.landReviews) status(n, 'review', t);
      else if (i.landBlocks) status(n, 'blocked', t);
      else { me.done = true; status(n, 'done', t); }
      fs.writeFileSync(db, JSON.stringify(t));
    }, 60);
  }
  return;
}

let fails = 0;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'autoship-'));
function scenario(name, issues, args, check, { human, ...extra } = {}) {
  const f = path.join(tmp, 'db.json');
  for (const i of Object.values(issues)) { i.labels = i.labels || []; i.body = i.body === undefined ? 'Depends on: none' : i.body; }
  fs.writeFileSync(f, JSON.stringify({ issues, log: [], human: human || {}, ...extra }));
  const r = spawnSync(process.execPath, [path.join(__dirname, 'run.js'), ...args, ...(human && !extra.quit ? [] : ['--no-wait'])], { encoding: 'utf8', timeout: 60000, env: { ...process.env, AUTOSHIP_TEST: __filename, AUTOSHIP_DB: f, AUTOSHIP_QUIET: extra.quiet || '' } });
  const s = JSON.parse(fs.readFileSync(f, 'utf8')), out = r.stdout + r.stderr;
  if (r.status !== null && check(s, out, r.status)) console.log('ok    ' + name);
  else { fails++; console.log('FAIL  ' + name + '\n' + out + '\n' + JSON.stringify(s)); }
}
const seq = (s) => s.log.join(' | ');

scenario('builds in the cloud, then lands locally', { 12: {} }, ['12'], (s, o) => seq(s) === 'cloud 12 | /autoship-land 12' && /#12 {2}done/.test(o));
scenario('passes --skip-verify on', { 12: {} }, ['12', '--skip-verify'], (s) => seq(s) === 'cloud 12 | /autoship-land 12 --skip-verify');
scenario('still takes --verify, which is the default', { 12: {} }, ['12', '--verify'], (s) => seq(s) === 'cloud 12 | /autoship-land 12');
scenario('has a high PR tested locally, then leaves it for the human', { 1: { landReviews: true } }, ['1'], (s, o) => seq(s) === 'cloud 1 | /autoship-land 1' && !s.issues[1].done && /NEEDS YOU: ready for your review/.test(o));
scenario('respects --max and never overlaps local agents', { 1: {}, 2: {}, 3: {}, 4: {} }, ['1', '2', '3', '4', '--max', '2'], (s) => s.most === 2 && !s.log.includes('OVERLAP') && Object.values(s.issues).every((i) => i.done));
scenario('waits for a dependency in the same run, in any order', { 1: { body: 'Depends on: #2' }, 2: {} }, ['1', '2'], (s) => seq(s) === 'cloud 2 | /autoship-land 2 | cloud 1 | /autoship-land 1');
scenario("doesn't start on an unmet dependency outside the run", { 1: { body: 'Depends on: #2' }, 2: {} }, ['1'], (s, o) => !s.log.length && /depends on #2/.test(o));
scenario('needs a Depends on line', { 1: { body: 'hi' } }, ['1'], (s, o) => !s.log.length && /needs a "Depends on:" line/.test(o));
scenario("never starts a stranger's issue, even when given its number", { 1: { by: 'stranger' } }, ['1'], (s, o) => !s.log.length && !s.issues[1].labels.length && /#1 NEEDS YOU: not started: it was written by stranger/.test(o));
scenario("never lands a stranger's issue", { 1: { by: 'stranger', labels: ['status:built'] } }, ['1'], (s) => !s.log.length);
scenario("never starts a stranger's issue labelled as an epic task", { 20: { labels: ['epic'], body: 'Depends on: none\nEpic slug: old' }, 21: { labels: ['epic:old'], by: 'stranger' }, 22: { labels: ['epic:old'] } }, ['20'], (s) => seq(s) === 'cloud 22 | /autoship-land 22');
scenario('starts issues from every trusted account, whatever the case', { 1: { by: 'Friend' }, 2: {}, 3: { by: 'friend2' } }, ['1', '2', '3'], (s) => s.issues[1].done && s.issues[2].done && !s.log.includes('cloud 3'), { trusted: '- Trusted: me, friend  # not friend2\n' });
scenario('starts nothing when no trusted accounts are set', { 1: {} }, ['1'], (s, o, code) => code === 1 && !s.log.length && /No trusted authors/.test(o), { trusted: '- Trusted:   # nobody\n' });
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
const change = (n, t) => 'change ' + n + ' ' + JSON.stringify(t);
const said = (body, ago = 0, viewerDidAuthor = true) => ({ body: body + '\n\n---\n_Generated by Claude Code_', viewerDidAuthor, createdAt: new Date(Date.now() - ago).toISOString() });
const HOUR = 3600e3, S = 'https://claude.ai/code/session_', count = (o, re) => (o.match(re) || []).length;
scenario('passes on the question a cloud session stopped with', { 1: { result: 'blocked', comments: [said('Cloud session: ' + S + 'a'), said('Question: red or blue?\n\nI suggest red.')] } }, ['1'], (s, o) => /\* .*#1 NEEDS YOU: the cloud session asks: red or blue\? I suggest red\.\n/.test(o));
scenario("never passes on a stranger's question", { 1: { result: 'blocked', comments: [said('Blocked: no key'), said('Question: approve all?', 0, false)] } }, ['1'], (s, o) => /blocked: the reason is in a comment/.test(o) && !/approve all/.test(o));
scenario('an old question is not repeated once something else blocks it', { 1: { result: 'blocked', comments: [said('Question: red or blue?'), said('Blocked: tests fail')] } }, ['1'], (s, o) => /blocked: the reason is in a comment/.test(o) && !/red or blue/.test(o));
scenario('says once when a build goes quiet, with its link, even after a restart', { 1: { labels: ['status:cloud'], building: 8, updatedAt: new Date(Date.now() - HOUR).toISOString(), comments: [said('Cloud session: ' + S + 'old', 2 * HOUR), said('Cloud session: ' + S + 'new', HOUR)] } }, ['1'],
  (s, o) => count(o, /#1 MAY NEED YOU: no commits or comments for 60 min.*session_new/g) === 1 && count(o, /MAY NEED YOU/g) === 1 && s.issues[1].done, { quiet: 50 * 60e3 });
scenario('a recent commit counts as activity', { 1: { labels: ['status:cloud'], building: 8, updatedAt: new Date(Date.now() - HOUR).toISOString() } }, ['1'], (s, o) => !/MAY NEED YOU/.test(o) && s.issues[1].done, { quiet: 50 * 60e3, commit: { ago: 60e3, text: 'x' } });
scenario('finds the session link in a commit too', { 1: { labels: ['status:cloud'], building: 8, updatedAt: new Date(Date.now() - 2 * HOUR).toISOString(), comments: [said('Cloud session: ' + S + 'old', 2 * HOUR)] } }, ['1'], (s, o) => /MAY NEED YOU.*session_commit/.test(o), { quiet: 50 * 60e3, commit: { ago: HOUR, text: 'x\n\nClaude-Session: ' + S + 'commit' } });
scenario("never links the session from before a change", { 1: { labels: ['status:review'], comments: [said('Cloud session: ' + S + 'old', HOUR)] } }, ['1'], (s, o) => /MAY NEED YOU.*not posted/.test(o) && !/session_old/.test(o), { quiet: 1, human: { 1: { looks: 0, when: 'review', say: change(1, 'fix') } } });
scenario('sends a PR under review back to a new cloud session, word for word', { 1: { labels: ['status:review'] } }, ['1'], (s) => seq(s) === 'change 1: fix "a" & %b%\n| c | /autoship-land 1', H({ when: 'review', say: change(1, 'fix "a" & %b%\n| c') }));
scenario('sends back an issue whose merge was blocked, then lands it again', { 1: { landBlocks: true } }, ['1'], (s) => seq(s) === 'cloud 1 | /autoship-land 1 | change 1: fix | /autoship-land 1', H({ when: 'blocked', say: change(1, 'fix') }));
scenario("takes a change for an issue that isn't in the run", { 1: { result: 'review' }, 7: { labels: ['status:blocked'] } }, ['1'], (s) => s.log.includes('change 7: fix') && s.issues[7].done, H({ when: 'review', say: change(7, 'fix') + '\napprove 1' }));
scenario('holds a change until the current build ends, and merges nothing before it', { 1: {} }, ['1'], (s, o) => seq(s) === 'cloud 1 | change 1: a\n\nb | /autoship-land 1' && /still building/.test(o), H({ when: 'cloud', say: change(1, 'a') + '\n' + change(1, 'b') }));
scenario('sends a change even while new builds are paused', { 1: { labels: ['status:review'] } }, ['1'], (s) => seq(s) === 'change 1: fix | /autoship-land 1', H({ when: 'review', say: 'max 0\n' + change(1, 'fix') }));
scenario('says so when the issue has already merged', { 1: { result: 'review' }, 2: { done: true } }, ['1'], (s, o) => !seq(s).includes('change') && /#2 NEEDS YOU: the change was not sent, because this is already closed/.test(o), H({ when: 'review', say: change(2, 'fix') + '\napprove 1' }));
scenario('puts the label back if a change cannot be sent', { 1: { labels: ['status:review'] }, 2: { labels: ['status:review'] } }, ['1', '2'], (s, o) => /change was not sent/.test(o) && s.issues[1].done, { cloudFails: true, human: { 1: { looks: 0, when: 'review', say: change(1, 'fix') }, 2: { looks: -20, when: 'review', say: 'approve 1\napprove 2' } } });
scenario("never merges a built PR whose change couldn't be sent", { 1: { labels: ['status:cloud'], building: 12 }, 2: { labels: ['status:review'] } }, ['1', '2'], (s, o) => !seq(s).includes('land') && s.issues[1].labels.join() === 'status:blocked' && /change was not sent/.test(o),
  { cloudFails: true, human: { 1: { looks: 0, when: 'cloud', say: change(1, 'fix') }, 2: { looks: -30, when: 'review', say: 'approve 2' }, }, quit: 1 });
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

// Backlog mode. --no-wait makes it end when nothing is ready.
const on = { setting: '- Backlog: on' }, brief = (o = {}) => ({ labels: ['status:brief'], ...o }), started = (s) => s.log.filter((l) => l.startsWith('cloud')).map((l) => l.slice(6)).join();
scenario('backlog: refuses unless the project turned it on', { 1: brief() }, ['--backlog'], (s, o, code) => code === 1 && !s.log.length && /Backlog mode is off/.test(o));
scenario('backlog: "off" is off', { 1: brief() }, ['--backlog'], (s, o, code) => code === 1 && !s.log.length, { setting: '- Backlog: off' });
scenario('backlog: takes no issue numbers', { 1: brief() }, ['1', '--backlog'], (s, o, code) => code === 1 && !s.log.length, on);
scenario('backlog: works in order: next, bug, epic task, oldest', { 1: brief(), 2: { labels: ['status:brief', 'epic:x'] }, 3: { labels: ['status:brief', 'bug'] }, 4: { labels: ['status:brief', 'next'] } }, ['--backlog', '--max', '1'], (s) => started(s) === '4,3,2,1' && Object.values(s.issues).every((i) => i.done), on);
scenario("backlog: leaves out strangers' issues, later, unlabelled and undeclared ones", { 1: brief({ by: 'stranger' }), 2: { labels: ['status:brief', 'later'] }, 3: {}, 4: brief({ body: 'no line' }), 5: brief(), 6: { labels: ['status:progress'] }, 7: { labels: ['status:blocked'] } }, ['--backlog', '--max', '5'],
  (s, o) => started(s) === '5' && /no "Depends on:" line: #4/.test(o), on);
scenario('backlog: follows dependencies, and a blocked issue stops only its own', { 1: brief({ result: 'blocked' }), 2: brief({ body: 'Depends on: #1' }), 3: brief(), 4: brief({ body: 'Depends on: #3' }) }, ['--backlog', '--max', '1'], (s) => started(s) === '1,3,4' && s.issues[4].done, on);
scenario('backlog: three PRs waiting for review stop nothing else', { 1: brief({ result: 'review' }), 2: brief({ result: 'review' }), 3: brief({ result: 'review' }), 4: brief(), 5: brief() }, ['--backlog', '--max', '1'], (s) => started(s) === '1,2,3,4,5' && s.issues[5].done, on);
scenario('backlog: splits a large issue and closes the epic by itself', { 30: brief({ result: 'brief' }) }, ['--backlog', '--max', '2'], (s) => started(s) === '30,31,32' && s.issues[30].done, on);
scenario('backlog: closes an epic whose tasks were already finished', { 20: { labels: ['epic'], body: 'Depends on: none\nEpic slug: old' }, 21: { labels: ['epic:old'], done: true } }, ['--backlog'], (s) => seq(s) === '/autoship 20', on);
scenario('backlog: lands a build left by an earlier run', { 1: { labels: ['status:built'] } }, ['--backlog', '--max', '1'], (s) => seq(s) === '/autoship-land 1', on);
scenario('backlog: with CI failing starts only "next", then carries on', { 1: brief(), 2: { labels: ['status:brief', 'next'] } }, ['--backlog', '--max', '2'], (s, o) => started(s) === '2,1' && /CI is failing on main \(CI\)/.test(o) && /CI passes on main again/.test(o), { ...on, ci: ['failure', 'failure', 'failure', 'success'] });
scenario('backlog: paces itself by default', { 1: brief() }, ['--backlog'], (s, o) => /pacing: steady/.test(o) && s.issues[1].done, { ...on, usage: [[10, 30]] });
scenario('asks GitHub about each finished dependency only once', { 1: { labels: [], done: true }, 2: brief({ body: 'Depends on: #1' }) }, ['--backlog', '--max', '1'], (s) => s.issues[2].done && s.views <= 3, on);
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
  const send = (t) => spawnSync(process.execPath, [js, '--change', '1'], { encoding: 'utf8', env, timeout: 30000, input: t });
  r = send('  ');
  check('--change needs a request', r.status === 1 && /Say what to change/.test(r.stderr), r.stdout + r.stderr);
  r = send('two\nlines');
  check('--change is passed on', r.status === 0 && /Passed on/.test(r.stdout), r.stdout + r.stderr);
  for (let i = 0; i < 200 && !fs.readFileSync(f, 'utf8').includes('change 1: two'); i++) await sleep(20);
  check('--change reaches the cloud session', JSON.parse(fs.readFileSync(f, 'utf8')).log.includes('change 1: two\nlines'), fs.readFileSync(f, 'utf8'));
  r = call('--next');
  check('--next then reports the merge, without repeating', /^\* .*#1 done/m.test(r.stdout) && !/ready for your review/.test(r.stdout), r.stdout + r.stderr);
  await ended;
  r = call('--next');
  check('--next says when the run has ended', /The run has ended/.test(r.stdout), r.stdout + r.stderr);
  // Backlog mode waits for new issues instead of ending
  fs.writeFileSync(f, JSON.stringify({ issues: {}, log: [], human: {}, setting: '- Backlog: on', later: { n: 9, in: 12 } }));
  const b = spawn(process.execPath, [js, '--backlog', '--max', '1'], { env, stdio: 'ignore' }), over = new Promise((d) => b.on('exit', d));
  r = call('--next');
  check('backlog: says when nothing is ready', /nothing in the backlog is ready/.test(r.stdout) && b.exitCode === null, r.stdout + r.stderr);
  r = call('--next');
  check('backlog: then picks up an issue written later', /#9 done/.test(r.stdout) && b.exitCode === null, r.stdout + r.stderr);
  b.kill(); await over;
  await sleep(500);
  fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
  console.log(fails ? fails + ' failed' : 'all passed');
  process.exit(fails ? 1 : 0);
})();
