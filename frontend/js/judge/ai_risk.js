/* Bonus: AI-generated risk (lower bound). judge.json `ai_risk`: monthly AI-marked share, AI-instruction file dates,
   counts, the stratified lift of outcomes on AI-touched vs other files, and top findings vs AI-marked commits (file level).
   Neutral by design: one hue (--acc) for AI marks plus greys; every meaning is also in text or shape, never colour alone.
   All repo strings (authors, paths, verdict) go through el()/sv() textContent. Never throws: errors become a one-line note. */
const AI_TITLE = 'Bonus: AI-generated risk (lower bound)';
const AI_CHART = { w: 760, h: 236, l: 46, r: 14, t: 44, b: 40 };
const AI_SHARE_STEPS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1];
const AI_MAX_NAMES = 8;

function renderAiRisk(sec, air) {
  if (!sec || !isAiRiskShown(air)) return;   // older judge.json without the bonus, or status "skipped": show nothing
  try { sec.append(buildAiRiskBox(air)); } catch (err) { sec.append(buildAiUnavailableNote(err && err.message ? err.message : String(err))); }
}

function buildAiRiskBox(air) {
  const box = el('div', 'j-ai', null, { id: 'js-ai-risk' });
  box.append(el('h3', null, AI_TITLE));
  if (!isAiRiskComputed(air)) { box.append(buildAiErrorNote(air)); return box; }
  box.append(buildAiMonthlyFigure(air), buildAiInstructionFileList(air.instruction_files), buildAiCountsList(air),
    buildAiOutcomeBlock(air));
  if (air.twin) box.append(buildAiTwinBlockOrNote(air.twin));          // AI Twin Test, right under the file-level lift table
  if (air.heating_files) box.append(buildAiHeatingBlockOrNote(air.heating_files));
  box.append(buildAiTopFindingsBlock(air.top_findings), buildAiVerdictAndCaveats(air));
  return box;
}

function isAiRiskShown(air) { return !!air && air.status !== 'skipped'; }
function isAiRiskComputed(air) { return air.status === 'ok' || air.status === 'too_little_signal'; }
function buildAiErrorNote(air) { return el('p', 'j-small', 'Not computed for this run' + (air.error ? `: ${clip(air.error, 200)}` : '.')); }
function buildAiUnavailableNote(msg) { const n = el('p', 'j-small', `${AI_TITLE}: not available for this judge.json.`); n.title = String(msg); return n; }
function buildAiOutcomeBlock(air) { return air.status === 'ok' ? buildAiLiftTable(air) : buildAiTooLittleSignalBox(air); }

/* ---------- 1. monthly bars: share of commits (filled bar) and of changed lines (hollow circle), A marker, instruction files */
function buildAiMonthlyFigure(air) {
  const months = (air.monthly || []).filter(m => m && m.month).slice().sort((x, y) => String(x.month).localeCompare(String(y.month)));
  const fig = el('figure', 'j-ai-fig');
  if (!months.length) { fig.append(emptyNote('No monthly commit series in judge.json.')); return fig; }
  fig.append(buildAiChartLegend(), buildAiMonthlySvg(air, months), el('figcaption', 'j-small', describeAiShareBeforeAfter(air, months)));
  return fig;
}

function buildAiMonthlySvg(air, months) {
  const g = buildAiChartGeometry(months);
  const svg = sv('svg', { viewBox: `0 0 ${AI_CHART.w} ${AI_CHART.h}`, class: 'j-ai-svg', role: 'img', 'aria-label': describeAiShareBeforeAfter(air, months) });
  drawAiYAxis(svg, g);
  drawAiMonthBars(svg, months, g);
  drawAiLineShareMarks(svg, months, g);
  drawAiMonthLabels(svg, months, g);
  drawAiAMarker(svg, air.a, g);
  drawAiInstructionFileTicks(svg, air.instruction_files, g);
  return svg;
}

function buildAiChartGeometry(months) {
  const c = AI_CHART, pw = c.w - c.l - c.r, ph = c.h - c.t - c.b, bw = pw / months.length;
  const top = Math.max(0, ...months.map(m => Math.max(Number(m.ai_share_commits) || 0, Number(m.ai_share_lines) || 0)));
  const yMax = AI_SHARE_STEPS.find(s => s >= top) || 1;
  const x0 = i => c.l + i * bw;
  const y = v => c.t + ph - (Math.min(Math.max(Number(v) || 0, 0), yMax) / yMax) * ph;
  const xOfDate = d => findAiDateX(months, String(d || ''), x0, bw);
  return { c, pw, ph, bw, yMax, x0, y, xOfDate, base: c.t + ph };
}

function findAiDateX(months, date, x0, bw) {
  const month = date.slice(0, 7); if (!/^\d{4}-\d{2}$/.test(month)) return null;
  const i = months.findIndex(m => m.month >= month); if (i < 0) return null;
  if (months[i].month !== month) return i === 0 ? null : x0(i);       // gap in the series: the boundary before the next month
  const day = parseInt(date.slice(8, 10), 10) || 15, days = new Date(Date.UTC(+month.slice(0, 4), +month.slice(5, 7), 0)).getUTCDate();
  return x0(i) + bw * Math.min(1, (day - 0.5) / days);
}

function drawAiYAxis(svg, g) {
  const { c } = g;
  [0, g.yMax / 2, g.yMax].forEach(v => {
    svg.append(sv('line', { x1: c.l, x2: c.w - c.r, y1: g.y(v), y2: g.y(v), class: v === 0 ? 'j-ai-axis' : 'j-ai-grid' }));
    svg.append(sv('text', { x: c.l - 6, y: g.y(v) + 3.5, 'text-anchor': 'end' }, formatAiPercent(v)));
  });
  svg.append(sv('text', { x: 11, y: c.t + g.ph / 2, 'text-anchor': 'middle', transform: `rotate(-90 11 ${c.t + g.ph / 2})` }, 'AI-marked share'));
}

function drawAiMonthBars(svg, months, g) {
  months.forEach((m, i) => {
    const top = g.y(m.ai_share_commits), r = sv('rect', { x: g.x0(i) + g.bw * 0.15, y: top, width: Math.max(1, g.bw * 0.7), height: Math.max(0, g.base - top), class: 'j-ai-bar' });
    r.append(sv('title', null, describeAiMonth(m)));
    svg.append(r);
  });
}

function drawAiLineShareMarks(svg, months, g) {
  const pts = months.map((m, i) => [g.x0(i) + g.bw / 2, g.y(m.ai_share_lines)]);
  svg.append(sv('polyline', { points: pts.map(p => p.map(v => v.toFixed(1)).join(',')).join(' '), class: 'j-ai-line' }));
  pts.forEach(([x, y], i) => { const d = sv('circle', { cx: x, cy: y, r: 3.2, class: 'j-ai-dot' }); d.append(sv('title', null, describeAiMonth(months[i]))); svg.append(d); });
}

function drawAiMonthLabels(svg, months, g) {
  const every = Math.max(1, Math.ceil(months.length * 46 / g.pw));
  months.forEach((m, i) => { if (i % every === 0) svg.append(sv('text', { x: g.x0(i) + g.bw / 2, y: g.base + 14, 'text-anchor': 'middle' }, m.month)); });
  svg.append(sv('text', { x: g.c.l + g.pw / 2, y: g.c.h - 6, 'text-anchor': 'middle', class: 'j-ai-cap' }, 'month'));
}

function drawAiAMarker(svg, a, g) {
  const x = g.xOfDate(a && a.date); if (x == null) return;
  svg.append(sv('line', { x1: x, x2: x, y1: 6, y2: g.base, class: 'j-ai-amark' }));
  svg.append(sv('text', { x: x - 5, y: 14, 'text-anchor': 'end', class: 'j-ai-cap' }, '← before A'));
  svg.append(sv('text', { x: x + 5, y: 14, 'text-anchor': 'start', class: 'j-ai-cap' }, `A ${a.date} · after A →`));
}

function drawAiInstructionFileTicks(svg, files, g) {
  let lastBadge = -1e9;
  (files || []).forEach((f, i) => {
    const x = g.xOfDate(f.date); if (x == null) return;
    const bx = Math.max(x, lastBadge + 16); lastBadge = bx;
    svg.append(sv('line', { x1: x, x2: x, y1: g.c.t - 6, y2: g.base, class: 'j-ai-instr' }));
    const badge = sv('g', { class: 'j-ai-badge' });
    badge.append(sv('title', null, `${i + 1}. ${f.path} first added ${f.date}`), sv('circle', { cx: bx, cy: g.c.t - 14, r: 7 }), sv('text', { x: bx, y: g.c.t - 10.5, 'text-anchor': 'middle' }, String(i + 1)));
    svg.append(badge);
  });
}

function buildAiChartLegend() {
  const lg = el('div', 'j-ai-legend');
  const item = (draw, txt) => { const s = sv('svg', { width: 18, height: 16, viewBox: '0 0 18 16', 'aria-hidden': 'true' }); draw(s); const span = el('span'); span.append(s, el('span', null, txt)); lg.append(span); };
  item(s => s.append(sv('rect', { x: 4, y: 3, width: 10, height: 12, class: 'j-ai-bar' })), 'bar = AI-marked share of commits');
  item(s => s.append(sv('circle', { cx: 9, cy: 8, r: 3.5, class: 'j-ai-dot' })), 'circle = AI-marked share of changed lines (lockfiles excluded)');
  item(s => s.append(sv('line', { x1: 9, x2: 9, y1: 0, y2: 16, class: 'j-ai-amark' })), 'dashed line = A, the last commit of the “before” period');
  item(s => { const b = sv('g', { class: 'j-ai-badge' }); b.append(sv('circle', { cx: 9, cy: 8, r: 6.5 }), sv('text', { x: 9, y: 11.5, 'text-anchor': 'middle' }, '1')); s.append(b); }, 'numbered = first AI-instruction file (list below)');
  return lg;
}

function describeAiMonth(m) {
  return `${m.month}: ${fmt(m.ai)} of ${fmt(m.commits)} commits AI-marked (${formatAiPercent(m.ai_share_commits)}; ${formatAiPercent(m.ai_share_lines)} of changed lines)` +
    ` · autofix ${fmt(m.autofix)} · bots ${fmt(m.bots)} · unknown automation ${fmt(m.unknown)}`;
}

function describeAiShareBeforeAfter(air, months) {
  const aMonth = String((air.a && air.a.date) || '').slice(0, 7);
  const sum = (ms, k) => ms.reduce((t, m) => t + (Number(m[k]) || 0), 0);
  const pre = months.filter(m => m.month <= aMonth), post = months.filter(m => m.month > aMonth);
  const share = ms => (sum(ms, 'commits') ? formatAiPercent(sum(ms, 'ai') / sum(ms, 'commits')) : '–');
  if (!aMonth) return `AI-marked share of commits over ${months.length} months: ${share(months)}. Lower bound: unmarked AI use is invisible.`;
  return `AI-marked share of commits: ${share(pre)} from ${months[0].month} to A’s month ${aMonth} (${pre.length} months) → ${share(post)} in the ${post.length} months after. ` +
    'Counts only commits that say so (AI co-author trailers, “Generated with” lines, AI author names; autofix included): unmarked AI use is invisible, so this is a lower bound.';
}

/* ---------- instruction files (AGENTS.md, CLAUDE.md, .cursorrules, copilot-instructions, .claude/) */
function buildAiInstructionFileList(files) {
  const box = el('div', 'j-ai-files');
  if (!(files || []).length) { box.append(el('p', 'j-small', 'AI-instruction files (AGENTS.md, CLAUDE.md, .cursorrules, .github/copilot-instructions.md, .claude/): none found in the history up to B.')); return box; }
  box.append(el('h4', null, 'AI-instruction files, first commit that added each'));
  const ol = el('ol');
  files.forEach(f => {
    const li = el('li'); li.append(el('span', 'mono', f.path), document.createTextNode(` · ${f.date || '—'} · `), el('span', 'mono', String(f.sha || '').slice(0, 8)));
    if (f.pr != null) { li.append(document.createTextNode(' · PR ')); li.append(aEl(prLink(f.pr), '#' + parseInt(f.pr, 10), 'mono')); }
    ol.append(li);
  });
  box.append(ol);
  return box;
}

/* ---------- 2. counts: AI-marked, autofix, bots, unknown automation, exposure */
function buildAiCountsList(air) {
  const n = air.counts || {}; const box = el('div'), ul = el('ul', 'j-ai-counts');
  ul.append(el('li', null, `After A: ${fmt(n.ai_marked_after_a)} of ${fmt(n.commits_after_a)} commits AI-marked (${n.commits_after_a ? formatAiPercent(n.ai_marked_after_a / n.commits_after_a) : '–'}), of which ${fmt(n.autofix_after_a)} security autofix. Baseline: ${fmt(n.ai_marked_before_a)} AI-marked ${describeAiBaselineWindow(air)}.`),
    el('li', null, `Bots (dependency, translation and CI automation; not counted as AI): ${fmt(n.bot_after_a)} commits after A.`),
    el('li', null, `Unknown automation (counted in neither group): ${fmt(n.unknown_after_a)} commits after A${describeAiUnknownAuthors(air.unknown_automation)}${(Number(n.unknown_with_ai_coauthor_after_a) || 0) > 0 ? `; ${fmt(n.unknown_with_ai_coauthor_after_a)} of them carry an AI co-author trailer` : ''}.`),
    el('li', null, `Production files changed after A: ${fmt(n.ai_touched_files)} AI-touched (at least one AI-marked commit changed them), ${fmt(n.other_files)} other; in usable strata (size × churn × age) ${fmt(n.ai_touched_files_usable)} vs ${fmt(n.other_files_usable)}.`));
  if (hasAiBulkCommits(n)) ul.append(el('li', null, `Bulk commits (more than 60 files, e.g. renames and lint passes) left out of the file comparison: ${fmt(n.bulk_commits_excluded_after_a || 0)}, of which ${fmt(n.bulk_ai_commits_excluded_after_a || 0)} AI-marked.`));
  box.append(el('h4', null, 'Commit classes after A'), ul);
  return box;
}

function describeAiBaselineWindow(air) {   // the code counts from the first day of A's month minus 12 months up to A
  const months = (air.monthly || []).map(m => m && m.month).filter(Boolean).sort();
  const aMonth = String((air.a && air.a.date) || '').slice(0, 7);
  if (!months.length || !aMonth) return 'in the 12 full months before A’s month plus A’s month up to A';
  return `from ${months[0]}-01 up to A (${months.filter(m => m < aMonth).length} full months before A’s month, plus A’s month up to A)`;
}

function hasAiBulkCommits(n) { return (Number(n.bulk_commits_excluded_after_a) || 0) > 0 || (Number(n.bulk_ai_commits_excluded_after_a) || 0) > 0; }

function describeAiUnknownAuthors(list) {
  const xs = (list || []).filter(u => u && u.author); if (!xs.length) return '';
  const shown = xs.slice(0, AI_MAX_NAMES).map(u => `${clip(u.author, 40)} (${fmt(u.commits)})`).join(', ');
  return `: ${shown}${xs.length > AI_MAX_NAMES ? `, +${xs.length - AI_MAX_NAMES} more` : ''}`;
}

/* ---------- 3a. lift table (status ok): observed vs expected within strata, never a ratio of the crude columns */
function buildAiLiftTable(air) {
  const rows = (air.outcomes || []).filter(Boolean); const box = el('div', 'j-ai-lift');
  box.append(el('h4', null, 'Outcomes on AI-touched vs other files (size, churn and age controlled)'),
    el('p', 'j-small', 'Rates are events per 1,000 lines of code. Lift = AI-touched rate ÷ the rate expected if they behaved like other files of the same size, churn and age (same stratum: size decile × churn × existed at A or new since A); 1 means the same rate. Reading: “higher” or “lower” only when the whole 95% bootstrap interval (CI) is above or below 1, otherwise “no clear difference”. Grey second lines: strata used, events and censored files under the outcome; other files’ crude rate under the expected rate.'));
  if (!rows.length) { box.append(emptyNote('No outcome could be compared.')); return box; }
  const scale = buildAiLiftScale(rows), wrap = el('div', 'j-ai-twrap'), t = el('table', 'j-ai-t'), h = el('tr');
  ['Outcome', 'AI-touched observed / kLOC', 'Expected at other files’ rate / kLOC', 'Lift (observed ÷ expected), 95% CI', 'Reading', 'Files AI / other'].forEach(x => h.append(el('th', null, x)));
  t.append(h);
  rows.forEach(r => t.append(buildAiLiftRow(r, scale)));
  wrap.append(t); box.append(wrap);
  return box;
}

function buildAiLiftRow(r, scale) {
  const tr = el('tr');
  tr.append(buildAiOutcomeCell(r), el('td', 'num', formatAiRate(r.ai_rate_per_kloc)),
    buildAiStackedCell(formatAiRate(r.expected_ai_rate_per_kloc), [`other files, crude: ${formatAiRate(r.other_rate_per_kloc)}`]),
    buildAiLiftCell(r, scale), el('td', null, describeAiLiftReading(r)),
    el('td', 'num', `${fmt(r.n_ai_files)} / ${fmt(r.n_other_files)}`));
  return tr;
}

function buildAiOutcomeCell(r) {
  const td = el('td', 'j-ai-outcome', r.label || r.metric);
  td.append(el('div', 'j-ai-sub', [`${fmt(r.strata_used)} strata`, describeAiEvents(r), describeAiCensored(r)].filter(Boolean).join(' · ')));
  return td;
}

function buildAiLiftCell(r, scale) {
  if (r.note) return el('td', 'j-ai-note', String(r.note));
  const td = buildAiStackedCell(formatAiLift(r.lift), [formatAiCi(r.ci95)]); td.append(buildAiLiftPlot(r, scale)); return td;
}

function buildAiStackedCell(main, subs) { const td = el('td', 'num', main); subs.filter(Boolean).forEach(x => td.append(el('div', 'j-ai-sub', x))); return td; }
function describeAiEvents(r) { return r.n_events_ai == null && r.n_events_other == null ? '' : `events ${fmt(r.n_events_ai)} / ${fmt(r.n_events_other)}`; }
function describeAiCensored(r) { return (Number(r.n_files_censored) || 0) > 0 ? `${fmt(r.n_files_censored)} censored (< 90 days to B)` : ''; }

function buildAiLiftScale(rows) {   // shared log scale across rows, always showing 0.5 .. 2; smaller values (incl. 0) clamp to the left edge
  const vals = rows.flatMap(r => [r.lift, ...(r.ci95 || [])]).filter(isAiNonNegative).map(Number).filter(v => v > 0);
  const lo = Math.log(Math.min(0.5, ...vals)), hi = Math.log(Math.max(2, ...vals)), w = 96, pad = 6, min = Math.exp(lo);
  return { w, pad, x: v => pad + (Math.log(Math.max(Number(v), min)) - lo) / (hi - lo) * (w - 2 * pad) };
}

function buildAiLiftPlot(r, scale) {
  const s = sv('svg', { width: scale.w, height: 18, viewBox: `0 0 ${scale.w} 18`, class: 'j-ai-forest', role: 'img', 'aria-label': `lift ${formatAiLift(r.lift)}, 95% CI ${formatAiCi(r.ci95)}` });
  s.append(sv('line', { x1: scale.x(1), x2: scale.x(1), y1: 1, y2: 17, class: 'j-ai-one' }));
  const ci = r.ci95 || [];
  if (isAiNonNegative(ci[0])) {
    const x2 = isAiNonNegative(ci[1]) ? scale.x(ci[1]) : scale.w - 1;
    s.append(sv('line', { x1: scale.x(ci[0]), x2, y1: 9, y2: 9, class: 'j-ai-ci' }));
    if (!isAiNonNegative(ci[1])) s.append(sv('polygon', { points: `${scale.w - 1},9 ${scale.w - 6},5.5 ${scale.w - 6},12.5`, class: 'j-ai-bar' }));   // open upper bound
  }
  if (isAiNonNegative(r.lift)) s.append(sv('rect', { x: scale.x(r.lift) - 3.5, y: 5.5, width: 7, height: 7, class: 'j-ai-bar', transform: `rotate(45 ${scale.x(r.lift)} 9)` }));
  return s;
}

function describeAiLiftReading(r) {
  if (r.note) return 'not computed';
  if (!isAiNonNegative(r.lift)) return 'no estimate';
  const ci = r.ci95 || []; if (!isAiNonNegative(ci[0])) return 'no interval';
  if (ci[0] > 1) return 'higher on AI-touched';
  if (isAiNonNegative(ci[1]) && ci[1] < 1) return 'lower on AI-touched';
  return 'no clear difference';
}

/* ---------- 3b. too little signal: counts vs thresholds, nothing computed */
function buildAiTooLittleSignalBox(air) {
  const n = air.counts || {}, th = air.thresholds || {}; const box = el('div', 'j-ai-low');
  box.append(el('b', null, 'Too little signal: no AI-touched vs other comparison was computed.'));
  const ul = el('ul');
  ul.append(el('li', null, describeAiThreshold('AI-marked commits after A', n.ai_marked_after_a, th.min_ai_commits)),
    el('li', null, describeAiThreshold('AI-touched files in usable strata (size × churn × age)', n.ai_touched_files_usable, th.min_ai_touched_files) + ` (${fmt(n.ai_touched_files)} AI-touched in total)`));
  box.append(ul);
  return box;
}

function describeAiThreshold(what, have, need) {
  const state = need == null || have == null ? '' : Number(have) >= Number(need) ? ' · enough' : ' · below threshold';
  return `${what}: ${fmt(have)} (needs at least ${fmt(need)})${state}`;
}

/* ---------- top findings vs AI-marked commits (file level) */
function buildAiTopFindingsBlock(list) {
  const xs = (list || []).filter(f => f && f.file); const box = el('div', 'j-ai-top');
  if (!xs.length) return box;
  box.append(el('h4', null, 'Top findings and AI-marked commits (file level)'),
    el('p', 'j-small', 'File level, not line level: shows whether AI-marked commits changed the file, not which lines they wrote.'));
  const ul = el('ul'); xs.forEach((f, i) => ul.append(buildAiTopFindingItem(f, i))); box.append(ul);
  return box;
}

function buildAiTopFindingItem(f, i) {
  const li = el('li'); li.append(el('b', null, `#${i + 1} `), el('span', 'mono', f.file));
  li.append(document.createTextNode(`: ${fmt(f.ai_commits_after_a || 0)} of ${fmt(f.commits_after_a || 0)} commits after A AI-marked` + (f.file_new_since_a ? ' · file new since A' : '')));
  if (f.id) li.title = `finding ${f.id}`;
  return li;
}

/* ---------- 4. verdict and caveats */
function buildAiVerdictAndCaveats(air) {
  const box = el('div', 'j-ai-verdict-box');
  if (air.verdict) { const p = el('p', 'j-ai-verdict'); p.append(el('b', null, 'Verdict: '), document.createTextNode(air.verdict)); box.append(p); }
  if ((air.caveats || []).length) { box.append(el('h4', null, 'Caveats')); const ul = el('ul', 'j-ai-caveats'); air.caveats.forEach(c => ul.append(el('li', null, c))); box.append(ul); }
  box.append(el('p', 'j-small', describeAiRunFooter(air)));
  return box;
}

function describeAiRunFooter(air) {
  const snap = s => (s ? `${String(s.sha || '').slice(0, 8)} (${s.date || '—'})` : '—');
  return `Lower bound, signal not proof. A ${snap(air.a)} → B ${snap(air.b)}` + (air.seconds != null ? ` · computed in ${Number(air.seconds).toFixed(1)} s` : '') + '.';
}

/* ---------- small formatters */
function isAiNonNegative(v) { return v != null && v !== '' && isFinite(Number(v)) && Number(v) >= 0; }
function formatAiPercent(v) { if (v == null || !isFinite(Number(v))) return '–'; const p = 100 * Number(v); if (p > 0 && p < 0.1) return '<0.1%'; return (p > 0 && p < 10 && p % 1 ? p.toFixed(1) : String(Math.round(p))) + '%'; }
function formatAiRate(v) { return v == null || !isFinite(Number(v)) ? '–' : Number(v).toFixed(2); }
function formatAiLift(v) { return isAiNonNegative(v) ? `${Number(v).toFixed(2)}×` : '–'; }
function formatAiCi(ci) { if (!ci || !isAiNonNegative(ci[0])) return '–'; return `${Number(ci[0]).toFixed(2)}–${isAiNonNegative(ci[1]) ? Number(ci[1]).toFixed(2) : '∞'}`; }

/* ---------- 5. AI Twin Test (judge.json ai_risk.twin, backend judge/ai_twin.py): each AI-marked commit vs an unmarked
   commit by the SAME developer, same area, similar size, within 90 days. Bars = difference in percentage points
   (AI-marked minus comparison), whisker = 95% CI. Never "AI vs human": always "AI-marked vs unmarked". */
const TWIN_TITLE = 'Fair comparison: same developer (twins)';
const TWIN_STATE = { difference: 'Difference', no_detectable_difference: 'No detectable difference', insufficient_data: 'Insufficient data' };
const TWIN_CHART = { w: 760, top: 16, row: 22, head: 18, gap: 8, labelW: 290, valueW: 130, pad: 10 };
const TWIN_SCALE_STEPS = [5, 10, 20, 30, 50, 100];
const TWIN_MIN_SENSITIVITY_PAIRS = 30;

function buildAiTwinBlockOrNote(tw) {
  try { return buildAiTwinBlock(tw); } catch (err) {   // the twin block never breaks the AI-risk panel
    const n = el('p', 'j-small', `${TWIN_TITLE}: not available for this judge.json.`); n.title = String(err && err.message ? err.message : err); return n;
  }
}

function buildAiTwinBlock(tw) {
  const box = el('div', 'j-tw', null, { id: 'js-ai-twin' });
  box.append(buildAiTwinHeading());
  if (tw.status !== 'ok') { box.append(el('p', 'j-small', 'Not computed for this run' + (tw.error ? `: ${clip(tw.error, 200)}` : '.'))); return box; }
  if (!hasAiTwinMarkedCommits(tw)) { box.append(emptyNote(describeAiTwinNoData(tw))); return box; }
  const state = { grouped: true };
  const chart = el('div', 'j-tw-chart');
  const redraw = () => chart.replaceChildren(buildAiTwinChartSvg(tw, state.grouped), el('p', 'j-small', describeAiTwinGrouping(tw, state.grouped)));
  redraw();
  box.append(buildAiTwinVerdictLine(tw), buildAiTwinGroupingToggle(state, redraw), chart, el('p', 'j-tw-agree', String(tw.agreement || '')), buildAiTwinDetails(tw));
  return box;
}

function buildAiTwinHeading() {
  const h = el('h4', 'j-tw-h', TWIN_TITLE);
  h.title = 'Twin = an unmarked commit by the same developer, in the same area (package folder at that commit, and language), with 0.5–2× the added source lines, made within 90 days. Comparing each AI-marked commit with its twin holds developer, area and size fixed; unmeasured differences remain.';
  return h;
}

function hasAiTwinMarkedCommits(tw) { return (Number((tw.counts || {}).ai_after_a) || 0) > 0; }
function describeAiTwinNoData(tw) { const c = tw.counts || {}; return `No data for this repo: 0 of ${fmt(c.commits_after_a || 0)} commits after A are AI-marked, so there is nothing to compare.`; }

function buildAiTwinVerdictLine(tw) {
  const v = tw.verdict || {}; const p = el('p', 'j-tw-verdict');
  const badge = el('b', 'chip j-tw-state ' + String(v.state || '').replace(/[^a-z_]/g, ''), TWIN_STATE[v.state] || 'No verdict');
  badge.title = String(v.rule || '');
  p.append(badge, document.createTextNode(' ' + String(tw.sentence || '')));
  return p;
}

function buildAiTwinGroupingToggle(state, redraw) {
  const b = el('button', 'chip j-tw-toggle', null, { type: 'button', 'aria-pressed': 'true' });   // Samet's .chip toggle style
  const label = () => { b.textContent = `Group by developer: ${state.grouped ? 'on' : 'off'}`; b.setAttribute('aria-pressed', state.grouped ? 'true' : 'false'); };
  b.title = 'On: the 95% CI resamples whole developers (their commits are alike, so they are not independent). Off: every pair counts as independent, which makes the interval too narrow.';
  b.onclick = () => { state.grouped = !state.grouped; label(); redraw(); };
  label();
  return b;
}

function listAiTwinChartGroups(tw, grouped) {   // one group per outcome, each with its own scale
  const naive = byMetric(tw.naive), twin = byMetric(tw.twin), groups = [];
  [['o1', 'primary'], ['o2', 'secondary']].forEach(([m, role]) => {
    const n = naive[m], t = twin[m]; if (!n || !t) return;
    groups.push({ head: `${t.label} (${role}${t.saturated ? ', saturated' : ''})`, role, rows: [
      { label: `naive: all AI-marked vs all unmarked (${fmt(n.n_ai)} / ${fmt(n.n_unmarked)}${n.sampled ? ', sampled' : ''})`, diff: n.diff, ci: n.ci, cls: 'j-tw-naive' },
      { label: `fair: twins (${fmt(t.n)} pairs, ${fmt(t.n_authors)} developers)`, diff: t.diff, ci: grouped ? t.ci_author : t.ci_pairs, cls: 'j-tw-fair' }] });
  });
  return groups;
}

function byMetric(rows) { const o = {}; (rows || []).forEach(r => { if (r && r.metric) o[r.metric] = r; }); return o; }

function buildAiTwinChartSvg(tw, grouped) {
  const groups = listAiTwinChartGroups(tw, grouped), c = TWIN_CHART;
  const h = c.top + groups.reduce((t, g) => t + c.head + g.rows.length * c.row + c.gap, 0);
  const svg = sv('svg', { viewBox: `0 0 ${c.w} ${h}`, class: 'j-tw-svg', role: 'img', 'aria-label': describeAiTwinChart(groups) });
  svg.append(sv('text', { x: c.w - c.valueW + 4, y: 11, class: 'j-ai-cap' }, 'pts, [95% CI]'));
  svg.append(sv('text', { x: c.labelW + c.pad, y: 11, class: 'j-ai-cap' }, 'AI-marked minus comparison (0 = same rate)'));
  let y = c.top;
  groups.forEach(g => { drawAiTwinGroup(svg, g, y, c); y += c.head + g.rows.length * c.row + c.gap; });
  return svg;
}

function drawAiTwinGroup(svg, g, y, c) {
  const x0 = c.labelW + c.pad, x1 = c.w - c.valueW - c.pad, max = pickAiTwinScaleMax(g.rows);
  const x = v => x0 + (Math.max(-max, Math.min(max, 100 * Number(v))) + max) / (2 * max) * (x1 - x0);
  const bottom = y + c.head + g.rows.length * c.row;
  svg.append(sv('text', { x: 0, y: y + 13, class: 'j-tw-rowhead' }, g.head));
  [-max, 0, max].forEach(v => {
    svg.append(sv('line', { x1: x(v / 100), x2: x(v / 100), y1: y + c.head - 3, y2: bottom, class: v === 0 ? 'j-tw-zero' : 'j-ai-grid' }));
    svg.append(sv('text', { x: x(v / 100), y: y + 13, 'text-anchor': v < 0 ? 'start' : v > 0 ? 'end' : 'middle' }, `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v)}`));
  });
  g.rows.forEach((r, i) => drawAiTwinRow(svg, r, x, y + c.head + i * c.row, c, g.role));
}

function pickAiTwinScaleMax(rows) {
  const vals = rows.flatMap(r => [r.diff, ...(r.ci || [])]).filter(v => v != null && isFinite(Number(v))).map(v => Math.abs(100 * Number(v)));
  const top = Math.max(0, ...vals);
  return TWIN_SCALE_STEPS.find(s => s >= top) || Math.ceil(top / 50) * 50;
}

function drawAiTwinRow(svg, r, x, y, c, role) {
  const mid = y + c.row / 2, g = sv('g', { class: `${r.cls}${role === 'secondary' ? ' j-tw-sec' : ''}` });
  g.append(sv('title', null, `${r.label}: ${formatAiTwinDiff(r.diff, r.ci)}`));
  g.append(sv('text', { x: 8, y: mid + 4 }, r.label));
  if (r.diff != null) {
    const a = x(0), b = x(r.diff);
    g.append(sv('rect', { x: Math.min(a, b), y: mid - 6, width: Math.max(1.5, Math.abs(b - a)), height: 12, class: 'j-tw-bar' }));
  }
  if (r.ci) {
    const lo = x(r.ci[0]), hi = x(r.ci[1]);
    g.append(sv('line', { x1: lo, x2: hi, y1: mid, y2: mid, class: 'j-tw-ci' }), sv('line', { x1: lo, x2: lo, y1: mid - 5, y2: mid + 5, class: 'j-tw-ci' }), sv('line', { x1: hi, x2: hi, y1: mid - 5, y2: mid + 5, class: 'j-tw-ci' }));
  }
  g.append(sv('text', { x: c.w - c.valueW + 4, y: mid + 4, class: 'j-tw-val' }, formatAiTwinCompact(r.diff, r.ci)));
  svg.append(g);
}

function describeAiTwinChart(groups) { return groups.flatMap(g => g.rows.map(r => `${g.head}, ${r.label}: ${formatAiTwinDiff(r.diff, r.ci)}`)).join('; '); }

function describeAiTwinGrouping(tw, grouped) {
  const t = byMetric(tw.twin).o1; if (!t || !t.ci_author || !t.ci_pairs) return '';
  const by = `grouped by developer ${formatAiTwinCi(t.ci_author)} (${fmt(t.n_authors)} developers resampled whole)`, not = `not grouped ${formatAiTwinCi(t.ci_pairs)}`;
  return grouped ? `Rework 95% CI ${by}; ${not} would treat a developer’s similar commits as independent and look more certain than it is.`
    : `Showing the per-pair CI (${not}): too narrow, a developer’s commits are alike. The honest interval is ${by}.`;
}

/* ---------- twin details (collapsed): match rate, balance, all outcomes, sensitivity, example pairs, caveats */
function buildAiTwinDetails(tw) {
  const d = el('details', 'j-tw-details');
  d.append(el('summary', null, 'Details: match rate, balance, all outcomes, sensitivity, example pairs, caveats'),
    buildAiTwinMatchList(tw.counts || {}), buildAiTwinBalanceTable(tw.balance || []), buildAiTwinOutcomeTable(tw),
    buildAiTwinSensitivityList(tw.sensitivity || []), buildAiTwinExampleList(tw.examples || []), buildAiTwinCaveats(tw));
  return d;
}

function buildAiTwinMatchList(c) {
  const ul = el('ul');
  ul.append(el('li', null, `AI-marked commits after A: ${fmt(c.ai_after_a)} of ${fmt(c.commits_after_a)}; ${fmt(c.eligible_ai)} by a human author with added source lines (eligible).`),
    el('li', null, `Twin found for ${fmt(c.strict_matches)} of ${fmt(c.eligible_ai)} (${formatAiPercent(c.match_rate)} match rate); ${fmt(c.pairs_full_window)} pairs have a full 30-day window before B; ${fmt(c.pair_authors)} developers; the top 5 developers hold ${formatAiPercent(c.top5_author_share_of_pairs)} of the pairs.`),
    el('li', null, `Loose tier (same developer within 180 days, any area and size) would match ${fmt(c.loose_matches)} (${formatAiPercent(c.loose_match_rate)}).`));
  const box = el('div'); box.append(el('h4', null, 'Match rate'), ul); return box;
}

function buildAiTwinBalanceTable(rows) {
  const box = el('div', 'j-ai-twrap'); if (!rows.length) return box;
  const t = el('table', 'j-ai-t'), h = el('tr');
  ['', 'All AI-marked', 'All unmarked', 'AI-marked in pairs', 'Twins'].forEach(x => h.append(el('th', null, x)));
  t.append(h);
  rows.forEach(r => { const tr = el('tr'); tr.append(el('td', null, r.label)); ['naive_ai', 'naive_unmarked', 'twin_ai', 'twin'].forEach(k => tr.append(el('td', 'num', formatAiTwinBalance(r[k], r.unit)))); t.append(tr); });
  box.append(el('h4', null, 'Balance: twins should look alike, the naive groups show what matching removed'), t);
  return box;
}

function buildAiTwinOutcomeTable(tw) {
  const naive = byMetric(tw.naive), box = el('div', 'j-ai-twrap'), t = el('table', 'j-ai-t'), h = el('tr');
  ['Outcome', 'naive, 95% CI', 'twins, 95% CI by developer', 'twins, not grouped', 'pairs / developers'].forEach(x => h.append(el('th', null, x)));
  t.append(h);
  (tw.twin || []).forEach(r => {
    const n = naive[r.metric] || {}, tr = el('tr');
    const role = r.primary ? 'primary' : `secondary${r.saturated ? ', saturated: most commits of both groups have it' : ''}`;
    const td = el('td', null, r.label); td.append(el('div', 'j-ai-sub', role));
    tr.append(td, el('td', 'num', formatAiTwinDiff(n.diff, n.ci, r.unit)), el('td', 'num', formatAiTwinDiff(r.diff, r.ci_author, r.unit)),
      el('td', 'num', formatAiTwinDiff(r.diff, r.ci_pairs, r.unit)), el('td', 'num', `${fmt(r.n)} / ${fmt(r.n_authors)}`));
    t.append(tr);
  });
  box.append(el('h4', null, 'All outcomes (AI-marked minus comparison)'), t);
  return box;
}

function buildAiTwinSensitivityList(rows) {
  const box = el('div'); if (!rows.length) return box;
  const ul = el('ul');
  rows.forEach(s => ul.append(el('li', null, `${s.label}: ${describeAiTwinSensitivity(s)}`)));
  box.append(el('h4', null, 'Sensitivity: rework again on other slices (grouped by developer)'), ul);
  return box;
}

function describeAiTwinSensitivity(s) {
  const base = `${formatAiTwinPts(s.diff_pts)} [${formatAiTwinCiPts(s.ci_pts)}], ${fmt(s.n)} pairs, ${fmt(s.n_authors)} developers`;
  if ((Number(s.n) || 0) < TWIN_MIN_SENSITIVITY_PAIRS) return `${base}; too few pairs to read (under ${TWIN_MIN_SENSITIVITY_PAIRS}).`;
  return `${base}${s.excludes_zero ? '; CI excludes 0' : '; CI includes 0'}.`;
}

function buildAiTwinExampleList(xs) {
  const box = el('div'); if (!xs.length) return box;
  const ul = el('ul', 'j-tw-ex');
  xs.forEach(p => { const li = el('li'); li.append(buildAiTwinCommitRef('AI-marked', p.ai), el('br'), buildAiTwinCommitRef('twin', p.twin), el('div', 'j-ai-sub', `${fmt(p.days_apart)} days apart`)); ul.append(li); });
  box.append(el('h4', null, 'Example pairs (random, seeded; not the best matches)'), ul);
  return box;
}

function buildAiTwinCommitRef(role, c) {
  const s = el('span'); c = c || {};
  s.append(el('b', null, role + ' '), aEl(twinCommitLink(c.sha), String(c.sha || '').slice(0, 8), 'mono'),
    document.createTextNode(` ${clip(c.subject || '', 110)} · ${c.date || '—'} · +${fmt(c.added_src)} source lines · reworked within 30 days: ${c.rework == null ? '–' : formatAiPercent(c.rework)}`));
  return s;
}

function twinCommitLink(sha) { return D.base && /^[0-9a-f]{7,40}$/.test(String(sha || '')) ? safeHref(D.base.replace(/\/blob\/[^/]+$/, '/commit/' + sha)) : null; }

function buildAiTwinCaveats(tw) {
  const box = el('div'), ul = el('ul', 'j-ai-caveats');
  (tw.caveats || []).forEach(c => ul.append(el('li', null, c)));
  const r = tw.rules || {};
  if (r.area) ul.append(el('li', null, `Area = ${r.area}. Seeded (${fmt(r.bootstrap)} resamples, seed ${r.seed}); 0 LLM tokens.`));
  const run = tw.run || {};
  box.append(el('h4', null, 'Caveats'), ul, el('p', 'j-small', `Rework from git blame: ${fmt(run.blame_jobs)} commits (${fmt(run.blame_cached)} from cache)` + (run.seconds != null ? ` · twin test computed in ${Number(run.seconds).toFixed(1)} s` : '') + '.'));
  return box;
}

function formatAiTwinPts(v) { return v == null || !isFinite(Number(v)) ? '–' : `${Number(v) > 0 ? '+' : Number(v) < 0 ? '−' : '±'}${Math.abs(Number(v)).toFixed(1)} pts`; }
function formatAiTwinCiPts(ci) { return ci && ci.length === 2 ? `${formatAiTwinPts(ci[0])} to ${formatAiTwinPts(ci[1])}` : '–'; }
function formatAiTwinCi(ci) { return ci ? formatAiTwinCiPts([100 * ci[0], 100 * ci[1]]) : '–'; }
function formatAiTwinDiff(diff, ci, unit) {
  if (diff == null) return '–';
  if (unit === 'lines') return `${Number(diff) >= 0 ? '+' : '−'}${fmt(Math.round(Math.abs(Number(diff))))} lines` + (ci ? ` [${fmt(Math.round(ci[0]))}, ${fmt(Math.round(ci[1]))}]` : '');
  return `${formatAiTwinPts(100 * Number(diff))}` + (ci ? ` [${formatAiTwinCi(ci)}]` : '');
}
function formatAiTwinCompact(diff, ci) {   // chart value column: "−2.5 [−7.1, +1.2]" (pts, said in the header)
  const f = v => { const p = 100 * Number(v); return `${p > 0 ? '+' : p < 0 ? '−' : '±'}${Math.abs(p).toFixed(1)}`; };
  return diff == null ? '–' : `${f(diff)}` + (ci ? ` [${f(ci[0])}, ${f(ci[1])}]` : '');
}
function formatAiTwinBalance(v, unit) {
  if (v == null) return '–';
  if (unit === 'share') return formatAiPercent(v);
  return fmt(Math.round(Number(v) * 10) / 10);
}

/* ---------- 6. Heating up since A (judge.json ai_risk.heating_files, backend judge/heating_files.py): production files
   whose change rate rose after A (old files: the drift signal) and new files that change fast; one action per row.
   Click a file: the code panel opens it and the map highlights its module. No developer names. */
function buildAiHeatingBlockOrNote(hf) {
  try { return buildAiHeatingBlock(hf); } catch (err) {
    const n = el('p', 'j-small', 'Heating up since A: not available for this judge.json.'); n.title = String(err && err.message ? err.message : err); return n;
  }
}

function buildAiHeatingBlock(hf) {
  const box = el('div', 'j-tw j-heat', null, { id: 'js-ai-heating' });
  const h = el('h4', null, `Heating up since A (${(hf.a && hf.a.date) || '—'}): where to look now, AI-marked or not`);
  h.title = 'Production source files only (no tests, lockfiles, translation folders, tool config files or re-export-only files). Renames are followed: a file keeps its history under its name at B.';
  box.append(h);
  if (hf.status !== 'ok') { box.append(el('p', 'j-small', 'Not computed for this run' + (hf.error ? `: ${clip(hf.error, 200)}` : '.'))); return box; }
  const r = hf.rules || {}, m = hf.months || {};
  box.append(el('p', 'j-small', `Old files: existed at A, at least ${fmt(r.min_changes_after)} changes after A and at least ${fmt(r.min_rate_ratio)}× the changes per month of before A (${fmt(m.before)} months before, ${fmt(m.after)} after). Rework is measured on up to ${fmt(r.rework_sample)} sampled changes per file. AI-marked share is shown, not compared per file (too few changes per file to compare).`));
  box.append(buildAiHeatingList('Old files heating up (existed at A)', hf.old, 'No old file at least doubled its changes per month after A (with enough changes).'),
    buildAiHeatingList('New since A (fastest-changing)', hf.new, 'No file born after A has enough changes yet.'), buildAiHeatingFilterNote(hf.counts || {}));
  return box;
}

function buildAiHeatingList(title, rows, emptyText) {
  const box = el('div'); box.append(el('h4', null, title));
  if (!(rows || []).length) { box.append(emptyNote(emptyText)); return box; }
  const ol = el('ol', 'j-heat-list');
  rows.forEach(r => ol.append(buildAiHeatingRow(r)));
  box.append(ol);
  return box;
}

function buildAiHeatingRow(r) {
  const f = r.focus || {}, start = Number(f.start) || 1;   // the most-changed lines since A (backend), else line 1
  const li = el('li'); const file = { file: r.file, start, end: Math.max(start, Number(f.end) || start), why: describeAiHeatingNumbers(r) };
  li.append(typeof evidenceLink === 'function' ? evidenceLink(file, moduleOfFile(r.file)) : el('span', 'mono', r.file), el('span', 'mono j-heat-path', ' ' + clip(r.file, 90)));
  li.append(el('div', 'j-ai-sub', describeAiHeatingNumbers(r)), el('div', 'j-heat-act', '→ ' + String((r.action || {}).text || '')));
  return li;
}

function describeAiHeatingNumbers(r) {
  const rate = r.kind === 'old' ? `${formatAiRate(r.rate_before)} → ${formatAiRate(r.rate_after)} changes/month` : `${formatAiRate(r.rate_after)} changes/month since its first change`;
  const rework = r.rework_share == null ? 'rework not measured' : `${formatAiPercent(r.rework_share)} of added lines reworked in 30 d (${fmt(r.rework_sampled)} changes sampled)`;
  return `${rate} · ${rework} · ${fmt(r.test_changes)} of ${fmt(r.changes_after)} changes touched tests · ${formatAiPercent(r.ai_share)} AI-marked · busiest developer made ${formatAiPercent(r.top_developer_share)}`;
}

function buildAiHeatingFilterNote(c) {
  return el('p', 'j-small', `Left out: ${fmt(c.translation_files_left_out || 0)} translation files, ${fmt(c.tool_config_files_left_out || 0)} tool config files, ${fmt(c.reexport_only_files_left_out || 0)} re-export-only files; ${fmt(c.candidates)} production source files at B were checked.`);
}
