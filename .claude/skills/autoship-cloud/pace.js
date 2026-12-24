// Decides how many cloud sessions run.js may have building at once, from plan usage.
//   speed:  fill each 5-hour window, until most of the week is used
//   steady: spread the week's allowance up to its reset, never overfilling a window
// Usage comes from "claude -p /usage", which costs no tokens but is text meant for
// people. If its format changes, parseUsage returns null and run.js keeps its number.
// Tests: node skills/autoship-cloud/test-pace.js
'use strict';
const MIN = 60e3, HOUR = 60 * MIN, DAY = 24 * HOUR;

const FILL = 92;             // aim for this % of a window: builds can't be stopped, so leave room
const WEEK = { speed: 90, steady: 95 }; // start nothing new past this % of the week
const AHEAD = DAY;           // steady may run this far ahead of an even week, so days can be busy and
                             // nights idle. It shrinks to nothing by the reset, so the last day isn't empty.
const START = 3, MOST = 10;  // sessions to begin with, and at most
const SETTLE = 15 * MIN;     // wait this long to see what a change did before adding more
const LOOK = 30 * MIN;       // measure the pace over this long

// "resets Dec 24, 11:30am (Pacific/Auckland)": shown in this computer's time zone.
function resetTime(text, now) {
  const m = /resets (?:([A-Z][a-z]{2}) (\d+), )?(\d+)(?::(\d+))?(am|pm)/.exec(text);
  if (!m) return null;
  const d = new Date(now);
  if (m[1]) d.setMonth('JanFebMarAprMayJunJulAugSepOctNovDec'.indexOf(m[1]) / 3, Number(m[2]));
  d.setHours((Number(m[3]) % 12) + (m[5] === 'pm' ? 12 : 0), Number(m[4] || 0), 0, 0);
  if (d.getTime() < now - HOUR) { if (m[1]) d.setFullYear(d.getFullYear() + 1); else d.setDate(d.getDate() + 1); }
  return d.getTime();
}

function parseUsage(text, now) {
  const find = (name) => (text || '').split('\n').find((l) => l.startsWith(name));
  const used = (l) => { const m = /(\d+(?:\.\d+)?)% used/.exec(l || ''); return m ? Number(m[1]) : null; };
  const w = find('Current session:'), k = find('Current week (all models):');
  if (used(w) === null || used(k) === null) return null;
  // No reset time: no window is open yet, so a whole one lies ahead.
  let reset = resetTime(w, now), weekReset = resetTime(k, now);
  if (reset === null) reset = now + 5 * HOUR;
  if (weekReset === null || reset > now + 5.2 * HOUR || weekReset > now + 7.1 * DAY) return null;
  return { t: now, used: used(w), reset, week: used(k), weekReset };
}

function createPace(mode) {
  let samples = [], changed = 0, resume = START, paused = false;
  let perWeek = 7, dWin = 0, dWeek = 0; // window % that make up 1% of the week, learned as it goes

  // building: sessions running now. max: the current limit. Returns { max, why } (why only on a change).
  return function next(u, max, building) {
    const last = samples[samples.length - 1];
    if (last && Math.abs(last.reset - u.reset) > 10 * MIN) samples = []; // a new window
    else if (last && u.weekReset - last.weekReset < HOUR) {
      dWin += Math.max(0, u.used - last.used); dWeek += Math.max(0, u.week - last.week);
      if (dWeek >= 3) perWeek = Math.min(30, Math.max(3, dWin / dWeek));
    }
    samples.push(u);
    samples = samples.filter((s) => u.t - s.t <= LOOK);

    // How full this window may get
    let target = FILL, limit = 'this 5-hour window';
    if (mode === 'steady') {
      const gone = (Math.min(u.reset, u.weekReset) - (u.weekReset - 7 * DAY)) / (7 * DAY); // 0 to 1, when this window ends
      const even = WEEK.steady * (gone + (AHEAD / (7 * DAY)) * (1 - gone));
      const share = u.used + (even - u.week) * perWeek;
      if (share < target) { target = share; limit = "today's share of the week"; }
    }
    if (u.week >= WEEK[mode]) { target = 0; limit = "the week's allowance"; }

    const set = (n, why) => { changed = u.t; return { max: n, why: why + ' (window ' + u.used + '%, week ' + u.week + '%)' }; };
    if (u.used >= target) {
      if (max > 0) resume = max;
      const first = !paused; paused = true;
      return first || max > 0 ? set(0, 'paused: ' + limit + ' is used up') : { max };
    }
    if (paused) { paused = false; return set(Math.max(1, Math.min(resume, START)), 'carrying on'); }

    const first = samples[0], span = u.t - first.t;
    if (span < 10 * MIN) return { max };
    const pace = (u.used - first.used) / span, end = u.used + pace * (u.reset - u.t);
    if (end > target + 4 && max > 1 && u.t - changed >= SETTLE / 2) return set(max - 1, 'slowing to ' + (max - 1) + ' at once: heading past ' + limit);
    // More room only helps if every slot is in use.
    if (end < target - 6 && building >= max && max < MOST && u.t - changed >= SETTLE) {
      const n = Math.min(MOST, max + (end - u.used < (target - u.used) / 2 ? 2 : 1));
      return set(n, 'speeding up to ' + n + ' at once: allowance to spare');
    }
    return { max };
  };
}

module.exports = { parseUsage, createPace, START };
