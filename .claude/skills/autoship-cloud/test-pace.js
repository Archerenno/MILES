#!/usr/bin/env node
// Tests for pace.js: reading /usage, and pacing over simulated windows and weeks.
// Usage: node skills/autoship-cloud/test-pace.js
'use strict';
const { parseUsage, createPace, START } = require('./pace.js');
let fails = 0;
const ok = (name, good, shown) => { if (good) console.log('ok    ' + name); else { fails++; console.log('FAIL  ' + name + '  ' + JSON.stringify(shown)); } };
const MIN = 60e3, HOUR = 60 * MIN, DAY = 24 * HOUR;

const now = new Date(2026, 11, 24, 11, 13).getTime();
const text = (w, k) => 'You are currently using your subscription\n\nCurrent session: ' + w + '\nCurrent week (all models): ' + k + '\nCurrent week (Fable): 6% used · resets Dec 31, 12am (Pacific/Auckland)\n';
let u = parseUsage(text('65% used · 4h 43m of 5h · resets Dec 24, 11:30am (Pacific/Auckland)', '9% used · day 1 of 7 · resets Dec 31, 12am (Pacific/Auckland)'), now);
ok('reads the real format', u && u.used === 65 && u.week === 9 && u.reset - now === 17 * MIN && u.weekReset === new Date(2026, 11, 31).getTime(), u);
u = parseUsage(text('5% used · resets 2pm (x)', '9% used · resets Jan 2, 12:30pm (x)'), new Date(2026, 11, 28, 11, 0).getTime());
ok('handles no date, noon and the new year', u && u.reset === new Date(2026, 11, 28, 14).getTime() && u.weekReset === new Date(2027, 0, 2, 12, 30).getTime(), u);
u = parseUsage(text('0% used', '9% used · resets Dec 31, 12am (x)'), now);
ok('no open window means a whole one ahead', u && u.reset === now + 5 * HOUR, u);
for (const bad of ['', undefined, 'Not signed in', text('?', '?'), text('5% used · resets Dec 24, 11:30am (x)', '9% used')]) ok('unreadable: ' + String(bad).slice(-20).trim(), parseUsage(bad, now) === null);

// A pretend account. each: window % that one build uses per minute. k: window % per 1% of the week.
function simulate(mode, { each, k = 8, days = 7, other = () => 0, work = () => true, build = 45 }) {
  const pace = createPace(mode), start = 0, r = { ends: [], over: 0, top: 0, days: [] };
  let max = START, win = 0, week = 0, winStart = 0, running = [], idle = 0;
  for (let t = start; t < days * DAY; t += MIN) {
    if (t - winStart >= 5 * HOUR) { r.ends.push(Math.round(win)); winStart = t; win = 0; }
    if (t % DAY === 0) r.days.push(Math.round(week));
    running = running.filter((end) => end > t);
    while (running.length < max && work(t)) running.push(t + build * MIN * (0.6 + ((t / MIN) * 7919 % 80) / 100));
    const burn = running.length * each + other(t);
    win += burn; week += burn / k; r.top = Math.max(r.top, win); if (win >= 100) r.over++;
    if (!running.length) idle++;
    if ((t / MIN) % 5 === 0) max = pace({ t, used: Math.floor(win), reset: winStart + 5 * HOUR, week: Math.floor(week), weekReset: 7 * DAY }, max, running.length).max;
  }
  return Object.assign(r, { week: Math.round(week), idle });
}
const avg = (a) => a.reduce((x, y) => x + y, 0) / a.length;

for (const each of [0.03, 0.06, 0.12]) {
  const r = simulate('speed', { each, k: 100, days: 3 }), full = r.ends.slice(1);
  ok('speed fills windows, builds using ' + each + '%/min: average ' + avg(full).toFixed(0) + '%, highest ' + r.top.toFixed(0) + '%', avg(full) > (each < 0.05 ? 75 : 82) && r.top < 100, r.ends);
}
let r = simulate('speed', { each: 0.08, k: 100, days: 3, other: (t) => (t % (10 * HOUR) < 5 * HOUR ? 0.15 : 0) });
ok('speed makes room for your other sessions: highest ' + r.top.toFixed(0) + '%', r.top < 100 && avg(r.ends.slice(1)) > 78, r.ends);
r = simulate('speed', { each: 0.08, k: 7 });
ok('speed stops near the end of the week, at ' + r.week + '%', r.week >= 88 && r.week < 96, r.days);

for (const [each, k] of [[0.04, 7], [0.08, 7], [0.08, 14], [0.15, 10]]) {
  r = simulate('steady', { each, k });
  const steps = r.days.slice(2).map((d, i) => d - r.days[i + 1]);
  ok('steady spreads the week (' + each + '%/min, ' + k + ' to 1): ends at ' + r.week + '%, by day ' + r.days.join(' '), r.week > 84 && r.week < 99 && r.top < 100 && Math.max(...steps) < 26 && r.days[6] < 90, r);
}
r = simulate('steady', { each: 0.08, k: 7, work: (t) => t % DAY < 14 * HOUR });
ok('steady catches up by day after idle nights: ends at ' + r.week + '%', r.week > 78 && r.top < 100, r);

const p = createPace('speed');
let m = START;
for (let t = 0; t < 2 * HOUR; t += 5 * MIN) m = p({ t, used: 1, reset: 5 * HOUR, week: 1, weekReset: 7 * DAY }, m, 1).max;
ok("doesn't raise the limit when there is too little work to fill it", m === START, m);

console.log(fails ? fails + ' failed' : 'all passed');
process.exit(fails ? 1 : 0);
