/* ---------- How the data moves: live architecture diagram on How it works (soner/feat-arch-flow). PRESENTATION ONLY:
   every number comes from AF_MOCK, labelled "Illustrative replay". First paint = final state; Play replays the run
   (navy dots = rule-based data flow, purple = one LLM call). Chips under each card name the tools that step really uses (AF_TOOLS).
   Mounts at the top of the page right after its h1, fed with this run's numbers where the payload has them; ?flow=1 = full-screen pitch mode. */

const AF_MOCK = {
  run: 'demo-run', repo: 'Artemis', run_s: 427,
  commits: 1912, open_prs: 87, files: 11695, functions: 58420, modules: 33, vuln_deps: 4,
  funnel: { candidates: 1456, rejected: 338, pass: 511, top: 5 },
  citations: 3544, selftest: { planted: 8, found: 8 },
  stages: { load_snapshots: 8, history: 10, decisions: 6, external_tools: 96, candidates: 71, github: 9, gates: 44, rank: 18,
    llm_paragraphs: 52, origin: 14, security: 31, szz_jit: 27, said_vs_did: 23, passports: 11, write: 7 },
  llm: { proxy: 'CHECK24 LLM proxy', model: 'claude-haiku-5-5', price_per_1m: [0.12, 0.59], budget_usd: 2, calls: 62, errors: 3, tokens_in: 163627, tokens_out: 33231, usd: 0.039242 },
  // one LLM call per row: [tokens_in, tokens_out, 1 = failed]; latency 1.5 s + 4 ms per output token, a failure times out at 10 s
  calls: {
    finding_judge: [[4510,1058],[3436,687],[4420,645],[5132,1040],[4536,1018],[3978,993],[3213,880],[4568,840],[4048,1144],[4614,1060],[4442,1125],[4140,797],[3034,713],[4906,0,1],[4407,1036],[4804,865],[3541,1005],[3392,913],[3297,674],[3392,928]],
    said_vs_did: [[1784,503],[2540,512],[1728,386],[2396,549],[1874,440],[2187,607],[2551,0,1],[2670,422],[1667,620],[2151,593],[1672,658],[2595,514],[2253,613],[1963,461]],
    module_passports: [[1318,367],[1506,348],[1774,202],[1382,316],[1264,270],[1345,360],[1365,203],[1672,230],[1712,297],[1222,282],[1697,220],[1097,372]],
    szz_rerank: [[2539,361],[2473,431],[2425,274],[2318,386],[2025,410],[2232,460],[2191,343],[1856,292],[1682,350],[1792,449],[2183,279],[1819,0,1],[1987,291],[2552,378],[2123,477],[2235,284]],
  },
  whole_repo_usd: 2.831259,   // same model, input only
  outputs: [['index.html', 'this page'], ['judge.json', 'facts + text'], ['judge.sarif', 'code review'], ['report.md', 'summary']],
};
AF_MOCK.llm.rows = Object.entries(AF_MOCK.calls).flatMap(([feature, rows]) => rows.map(([tin, tout, failed]) =>
  ({ feature, ms: failed ? 10000 : 1500 + 4 * tout, tokens_in: tin, tokens_out: tout, usd: (tin * AF_MOCK.llm.price_per_1m[0] + tout * AF_MOCK.llm.price_per_1m[1]) / 1e6, status: failed ? 'error' : 'ok' })));

const AF_SHOWS = [6, 12, 24], AF_SHOW = 12;                    // show lengths in real seconds: the whole run plays in 6, 12 or 24 s
const AF_MIN_SHARE = 1 / 34, AF_CALL_SHARE = 0.4, AF_CALL_CAP_MS = 6000;   // each stage gets >= 1/34 of the show (0.35 s at 12 s)
const AF_DOT_S = 0.45, AF_DOTS = 3;                             // 3 navy dots per edge, 0.45 real s per trip
const AF_W = 1568, AF_H = 784, AF_PKG = 'backend/src/repojudge/', AF_BAR = 120;
const AF_LLM_STEPS = ['llm_paragraphs', 'szz_jit', 'said_vs_did', 'passports'];
const AF_STATUS = { waiting: 'waiting', running: '▶ running', done: '✓ done' };
let AF = null;                                                  // the mounted diagram, read by tests

/* ---------- tools per card, each checked in the code: 'name|kind|version or what|file that proves it'. kind: c command-line tool,
   l library, w web API or feed, m method or standard, r the repo's own; '+' = LLM side. Up to 4 chips on up to 2 rows, then "+N"; the inspector lists all. */
const AF_TOOLS = {
  git: ['git log|c|--numstat -M · commits, renames, churn|core/history.py', 'git cat-file|c|--batch · files read from git, no checkout|core/parse.py',
    'git archive|c|exports a tree for the design tools|integrations/external_tools.py'],
  design: ['DesigniteJava|c|1.1.2 · design smells per module|integrations/external_tools.py', 'ARCADE|c|Core 1.2.0 · clusters + architecture smells|integrations/external_tools.py',
    'archlint|c|0.17.1 · TS/JS architecture smells|integrations/external_tools.py', 'RefactoringMiner|c|3.2.0 · moves and renames per commit|integrations/external_tools.py'],
  vuln: ['OSV.dev|w|advisories per package version|integrations/osv.py', 'CISA KEV|w|known exploited CVEs|integrations/exploit.py',
    'FIRST EPSS|w|exploit likelihood|integrations/exploit.py', 'deps.dev|w|transitive Java libraries|integrations/depsdev.py'],
  prs: ['GitHub CLI|c|gh api · open PRs, frozen cache|integrations/github.py', 'GraphQL|w|gh api graphql · PR text in batches|integrations/github_graphql.py'],
  parse: ['Tree-sitter|l|0.27.0 + language pack 1.28.0 · imports|core/parse.py', 'Lizard|l|1.26.1 · complexity per function|core/parse.py'],
  model: ['NetworkX|l|3.7 · file and module graph|core/model.py'],
  security: ['lockfiles|r|npm, pnpm, Maven, Gradle · no build|core/dependencies.py', 'git log|c|the PR that brought a version in|judge/vulnerabilities.py',
    'CISA KEV|w|known exploited, flagged per advisory|judge/vulnerabilities.py', 'FIRST EPSS|w|exploit likelihood per advisory|judge/vulnerabilities.py'],
  analyze: ['repo rules|r|the repo’s own ArchUnit tests|core/rules.py', 'DesigniteJava|c|1.1.2 · candidates|integrations/external_tools.py',
    'ARCADE|c|Core 1.2.0 · candidates|integrations/external_tools.py', 'archlint|c|0.17.1 · candidates|integrations/external_tools.py', 'NetworkX|l|3.7 · cycles and tangles|judge/antipatterns.py'],
  witnesses: ['repo rules|r|team witness: a declared rule|judge/gates.py', 'git history|r|history witness: churn, bug fixes|judge/gates.py',
    'RefactoringMiner|c|3.2.0 · lineage: moved, not new|judge/gates.py'],
  rank: ['SMAA · 4,000 weightings|m|random weightings, no hand-set weights|judge/ranking.py', 'Pareto tiers|m|non-dominated sorting (Deb et al. 2002)|judge/ranking.py'],
  proxy: ['Messages API|w+|Anthropic format, Claude models|llm/client.py', 'Chat Completions|w+|OpenAI format, other models|llm/client.py'],
  szz_rerank: ['B-SZZ|m|git blame -w · candidate commits|judge/szz.py', 'LLM4SZZ|m+|LLM picks among the candidates|llm/szz_rerank.py'],
  out0: ['Cytoscape.js|l|3.30.2, vendored · module map|report/render.py'],
  out2: ['SARIF 2.1.0|m|code review in GitHub and IDEs|report/judge_report.py'],
};
const AF_GLYPH = { c: ['command-line tool', 'M1 2l2.5 2L1 6m3.5.5h3'], l: ['library', 'M4 .6l3.4 1.9v3.8L4 8.2.6 6.3V2.5zM.6 2.5 4 4.4l3.4-1.9M4 4.4v3.8'],
  w: ['web API or feed', 'M4 .5a3.5 3.5 0 1 0 0 7a3.5 3.5 0 1 0 0-7M.5 4h7M4 .5c-1.8 2-1.8 5 0 7c1.8-2 1.8-5 0-7'], m: ['method or standard', 'M1.5.5h3.5l2 2v5h-5.5zM3 4h3M3 5.8h3'],
  r: ['the repo’s own', 'M.8 3.6 4 .8l3.2 2.8v3.6H.8zM3 7.2V5h2v2.2'] };
function afTools(id) { return (AF_TOOLS[id] || []).map(s => s.split('|')); }

/* ---------- the drawing, hand-laid in viewBox units on an 8 px grid: zones 16 apart, cards 120 high, rows 184 apart */
const AF_ZONES = [['sources', 8, 264, 'Sources'], ['engine', 288, 776, 'Aletheia engine', ' · same commit in → same report out'],
  ['ai', 1080, 304, 'AI boundary', ' · AI only where rules end'], ['outputs', 1400, 160, 'Outputs']];
function afNodeSpecs(M) {
  const fu = M.funnel, L = M.llm, T = M.selftest;
  const N = (id, x, y, w, h, title, sub, path, metric, steps, does) => ({ id, x, y, w, h, title, sub, path, metric, steps, does, tools: afTools(id), zone: x < 288 ? 'src' : x < 1080 ? 'eng' : x < 1400 ? 'ai' : 'out' });
  const S = (id, y, ...a) => N(id, 24, y, 232, 120, ...a), E = (id, x, y, ...a) => N(id, x, y, 248, 120, ...a);
  return [
    S('git', 80, 'Git repository', `${M.repo}, one commit`, 'core/history.py', [M.commits, 'commits'], ['load_snapshots', 'history'], 'commits, renames, who changed what'),
    S('design', 264, 'Design tools', 'research analyzers', 'integrations/external_tools.py', [4, 'tools'], ['external_tools'], 'extra design-smell candidates'),
    S('vuln', 448, 'Vulnerabilities', 'public advisory feeds', 'integrations/osv.py', [4, 'sources'], ['security'], 'known vulnerable dependencies'),
    S('prs', 632, 'GitHub PRs', 'open PRs, frozen cache', 'integrations/github.py', [M.open_prs, 'open PRs'], ['github', 'origin', 'said_vs_did'], 'open PRs, the PR behind a finding'),
    E('parse', 304, 80, 'Parse', null, 'core/parse.py', [M.files, 'files'], ['load_snapshots'], 'imports, complexity per function'),
    E('model', 304, 264, 'Model', null, 'core/model.py', [M.modules, 'modules'], ['history', 'decisions'], 'one graph of files and modules'),
    E('security', 304, 448, 'Security', null, 'judge/vulnerabilities.py', [M.vuln_deps, 'vulnerable deps'], ['security'], 'vulnerable deps the code uses'),
    Object.assign(E('analyze', 704, 80, 'Analyze', null, 'judge/antipatterns.py', [fu.candidates, 'candidates'], ['external_tools', 'candidates'],
      `candidates at March 2025 and today; selftest: ${T.found} of ${T.planted} planted defects found`), { tag: `selftest ${T.found}/${T.planted}` }),
    E('witnesses', 704, 264, 'Three witnesses', null, 'judge/gates.py', [fu.pass, 'pass'], ['gates'], 'keeps a finding when 2 of 3 agree'),
    E('rank', 704, 448, 'Rank', null, 'judge/ranking.py', [fu.top, 'top findings'], ['rank', 'origin'], 'top 5, no hand-set weights'),
    Object.assign(N('proxy', 1096, 280, 272, 120, L.proxy, null, 'llm/client.py', null, AF_LLM_STEPS, 'sends only top facts + cited lines'), { text: L.model, llm: true }),
    Object.assign(N('citation', 1096, 656, 272, 96, 'Citation check', null, 'judge/evidence.py', [M.citations, `of ${fmt(M.citations)} checked`], ['llm_paragraphs', 'write'],
      'drops LLM text that cites a wrong number or line'), { tag: 'rule check' }),
    ...M.outputs.map(([name, what], k) => Object.assign(N('out' + k, 1412, 192 + 116 * k, 136, 100, name, what, 'report/render.py', null, ['write'], what), { out: true })),
  ];
}
const AF_LANES = [['finding_judge', 'Top 5 judgments', 'llm_paragraphs'], ['szz_rerank', 'Causing commit', 'szz_jit'],
  ['said_vs_did', 'PR said vs. did', 'said_vs_did'], ['module_passports', 'Module passports', 'passports']];
function afEdgeSpecs(M) {   // labels sit centred on their line, in a gap, on a white halo
  const fu = M.funnel, E = (d, steps, label, x, y, more) => Object.assign({ d, steps, label, x, y }, more);
  return [
    E('M256 140 H304', ['load_snapshots', 'history']),
    E('M428 200 V264', ['load_snapshots', 'history', 'decisions'], [M.functions, 'functions'], 428, 232),
    E('M256 324 C280 324 280 416 304 416 H576 C640 416 640 184 704 184', ['external_tools']),
    E('M552 324 C628 324 628 128 704 128', ['candidates']),
    E('M256 508 H304', ['security']),
    E('M552 508 H704', ['security'], [M.vuln_deps, 'vulnerable deps'], 628, 508),
    E('M828 200 V264', ['gates'], [fu.candidates, 'candidates'], 828, 232),
    E('M828 384 V448', ['rank'], [fu.pass, 'pass'], 828, 416),
    E('M256 692 H716 C756 692 768 652 768 568', ['github', 'origin', 'said_vs_did'], [M.open_prs, 'open PRs'], 480, 692),
    E('M952 508 H992 Q1008 508 1008 492 V356 Q1008 340 1024 340 H1096', AF_LLM_STEPS, `top ${fu.top} facts`, 1008, 424, { llm: 1, line2: '+ cited lines' }),
    E('M1096 704 H912 Q888 704 888 680 V568', ['llm_paragraphs'], 'checked', 1008, 704, { line2: 'vs. evidence' }),
    E('M1368 704 H1392 V242', ['write'], null, 0, 0, { open: 1 }),   // one bus into the four files
    ...M.outputs.map((_, k) => E(`M1392 ${242 + 116 * k} H1412`, ['write'])),
  ];
}

/* ---------- mount once shell.js has built the How it works page */
function afInstallMount() {
  if (typeof document === 'undefined') return;
  if (afIsPitchMode()) afRouteToHowTab();
  const box = document.getElementById('view-how'); if (!box) return;
  afMountIfReady(box);
  new MutationObserver(() => afMountIfReady(box)).observe(box, { attributes: true, childList: true });
}
function afMountIfReady(box) {   // illustrative numbers (an Artemis run), labelled as such on every repo
  const art = box.dataset.ready && !box.querySelector('.af') && box.querySelector('.doc');
  const h1 = art && art.querySelector('h1'); if (!h1) return;
  try {
    AF = afBuildSection(AF_MOCK);
    art.insertBefore(AF.root, h1.nextSibling);              // top of How it works: before the lede, the pipe and the cards
    afRenderAt(AF, AF.T);                                   // first paint = the final state
    if (afIsPitchMode()) afEnterPitchMode(AF);
  } catch (err) { console.error('arch flow:', err); }
}

/* ---------- build */
function afBuildSection(M) {
  const st = Object.assign(afBuildTimeline(M), { M, playing: false, last: 0, loop: 0, reduced: afIsReducedMotion(), pitch: false, nodes: {}, edges: [], lanes: {}, led: {}, ui: {} });
  st.t = st.T; afSetShow(st, AF_SHOW);
  st.root = el('section', 'af', null, { 'aria-labelledby': 'af-title' });
  st.root.append(afBuildHeader(st), afBuildLegend(), afBuildStage(st));
  st.root.addEventListener('keydown', e => afHandleKey(st, e));
  return st;
}
function afBuildTimeline(M) {   // replay clock in run seconds (0..run_s), compressed so short stages stay readable
  const stages = afBuildShowStages(M);
  return { stages, calls: AF_LANES.flatMap(([lane, , step]) => afBuildLaneCalls(M, lane, stages.find(s => s.key === step))), T: M.run_s };
}
function afBuildShowStages(M) {   // every stage >= AF_MIN_SHARE of the run; the long stages shrink to pay for it, total unchanged
  const T = M.run_s, min = T * AF_MIN_SHARE, raised = new Set(), all = Object.entries(M.stages);
  let k = 1;
  for (let again = true; again;) {
    const rest = all.filter(([key]) => !raised.has(key));
    k = (T - raised.size * min) / rest.reduce((a, [, s]) => a + s, 0);
    again = rest.some(([key, s]) => s * k < min && raised.add(key));
  }
  let at = 0;
  const stages = all.map(([key, s]) => { const len = raised.has(key) ? min : s * k, w = { key, s, start: at, end: at + len }; at += len; return w; });
  stages[stages.length - 1].end = T;
  return stages;
}
function afBuildLaneCalls(M, lane, w) {   // calls staggered over the window; each travel capped so all land inside it
  const rows = M.llm.rows.filter(r => r.feature === lane), len = w.end - w.start, n = Math.max(1, rows.length - 1);
  return rows.map((row, k) => {
    const d = len * AF_CALL_SHARE * Math.min(row.ms, AF_CALL_CAP_MS) / AF_CALL_CAP_MS, start = w.start + (len - d) * k / n;
    return { row, lane, start, end: start + d };
  });
}
function afBuildHeader(st) {
  const head = el('div', 'af-head'), ti = el('div'), ui = st.ui;
  const h = el('h2', 'af-title', 'How the data moves', { id: 'af-title' });
  h.append(el('span', 'af-mock', 'Illustrative replay · example run on Artemis', { title: 'Close to one Artemis run, not measured on this repository' }));
  ui.sub = el('div', 'af-sub'); ui.step = el('div', 'af-step', null, { 'aria-live': 'polite' });
  ti.append(h, ui.sub, ui.step);
  const ctl = el('div', 'af-ctl', null, { role: 'group', 'aria-label': 'Replay controls' });
  ui.play = afButton('af-play', 'Play', () => (st.playing ? afPause(st) : afPlay(st)));
  ui.speeds = AF_SHOWS.map(s => afButton('af-speed', s + ' s', () => afSetShowAndRender(st, s), `Play the whole run in ${s} seconds`));
  const replay = afButton('', 'Replay', () => { st.t = 0; afPlay(st); });
  ui.scrub = el('input', 'af-scrub', null, { type: 'range', min: '0', max: '1000', 'aria-label': 'Replay position' });
  ui.scrub.oninput = () => afScrub(st, ui.scrub.value / 1000);
  ui.close = afButton('', 'Close', () => afExitPitchMode(st)); ui.close.hidden = true;
  ctl.append(ui.play, ...ui.speeds, replay, ui.scrub, ui.close);
  if (st.reduced) { ui.play.disabled = replay.disabled = true; ui.play.title = 'Reduced motion: final state shown; drag the slider.'; }
  head.append(ti, ctl);
  return head;
}
function afButton(cls, text, onClick, label) {
  const b = el('button', 'af-btn ' + cls, text, Object.assign({ type: 'button' }, label && { 'aria-label': label })); b.onclick = onClick; return b;
}
function afBuildLegend() {   // words name each mark, so no state depends on colour alone; then the key to the tool chips
  const d = el('div', 'af-legend'), key = el('span', 'af-key', 'Chips: tools used in this step');
  Object.entries(AF_GLYPH).forEach(([k, [label, path]]) => { const i = sv('svg', { viewBox: '-1 -1 10 10', class: 'af-key-i k-' + k, 'aria-hidden': 'true' }); i.append(sv('path', { d: path })); key.append(i, label); });
  d.append(el('span', null, '● dark: rule-based data flow · ● indigo: one LLM call · ✕ failed call · ring + “running”: step running now'), key);
  return d;
}
function afBuildStage(st) {
  const stage = el('div', 'af-stage'), ui = st.ui;
  st.svg = sv('svg', { class: 'af-svg', viewBox: `0 0 ${AF_W} ${AF_H}`, role: 'group', 'aria-label': 'Data flow diagram' });
  st.svg.append(afDrawMarkers());
  st.top = sv('g', { class: 'af-labels' });                       // edge labels: drawn last, so dots pass under them
  afDrawZones(st); afDrawEdges(st); afDrawCards(st); afDrawLanes(st); afDrawLedger(st); afDrawDots(st); st.svg.append(st.top);
  ui.insp = el('aside', 'af-insp', null, { role: 'dialog', 'aria-labelledby': 'af-insp-t' }); ui.insp.hidden = true;
  ui.caption = el('div', 'af-caption', null, { role: 'status' }); ui.caption.hidden = true;
  stage.append(st.svg, ui.insp, ui.caption);
  return stage;
}
function afDrawMarkers() {
  const m = sv('marker', { id: 'af-arr', viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: 'auto' });
  m.append(sv('path', { d: 'M0 1 L9 5 L0 9z', class: 'af-arr' }));
  return sv('defs').appendChild(m).parentNode;
}
function afDrawZones(st) {   // a quiet header per zone: title, one line of why, a hairline under it
  AF_ZONES.forEach(([id, x, w, title, sub]) => {
    const g = sv('g', { class: 'af-zone-' + id }), t = sv('text', { x: x + 16, y: 46, class: 'af-zone-t' }, title);
    if (sub) t.append(sv('tspan', { class: 'af-zone-s' }, sub));
    g.append(sv('rect', { x, y: 16, width: w, height: AF_H - 32, rx: 10, class: 'af-zone' }), t, sv('path', { d: `M${x + 16} 62 H${x + w - 16}`, class: 'af-zone-rule' }));
    st.svg.append(g);
  });
}
function afDrawEdges(st) {
  afEdgeSpecs(st.M).forEach(e => {
    const g = sv('g', { class: 'af-edge-g' + (e.llm ? ' is-llm' : '') });
    const path = sv('path', { d: e.d, class: 'af-edge' });
    if (!e.open) path.setAttribute('marker-end', 'url(#af-arr)');
    g.append(path);
    st.edges.push({ spec: e, g, path, label: e.label ? afDrawPill(st.top, e.x, e.y, [afLabelText(e.label, 1), e.line2]) : null });
    st.svg.append(g);
  });
}
function afDrawPill(g, x, cy, lines) {   // a label centred on (x, cy), on a white pill; returns its first text node
  lines = lines.filter(Boolean);
  const w = Math.max(...lines.map(s => afTextW(s, 13.5))) + 20, h = 18 * lines.length + 4, top = cy - h / 2;
  g.append(sv('rect', { x: x - w / 2, y: top, width: w, height: h, rx: 11, class: 'af-pill' }));
  return lines.map((s, k) => g.appendChild(sv('text', { x, y: top + 15.5 + 18 * k, 'text-anchor': 'middle', class: 'af-pill-t' }, s)))[0];
}
function afTextW(s, px) {   // estimated width of a label in Inter at px (no layout needed, so it also works before mounting)
  return [...s].reduce((a, c) => a + (/[mwMW]/.test(c) ? 9.8 : /[A-Z]/.test(c) ? 7.9 : /[ilj.,:;'| tfr-]/.test(c) ? 3.8 : 6.9), 0) * px / 11.5;
}
function afLabelText(label, p) { return typeof label === 'string' ? label : `${fmt(Math.round(label[0] * p))} ${label[1]}`; }
function afDrawCards(st) { afNodeSpecs(st.M).forEach(n => { st.nodes[n.id] = afDrawCard(st, n); }); }
function afDrawCard(st, n) {   // accent, title, metric + status on one baseline, then the tool chips (module path: inspector only)
  const g = afFocusableGroup(st, 'af-card' + (n.llm ? ' is-llm' : '') + (n.out ? ' is-out' : ''), n);
  const o = n.out, x = n.x + 12, r = n.x + n.w - 12, at = d => n.y + d;
  g.append(sv('rect', { x: n.x - 4, y: n.y - 4, width: n.w + 8, height: n.h + 8, rx: 11, class: 'af-ring' }),
    sv('rect', { x: n.x, y: n.y, width: n.w, height: n.h, rx: 8, class: 'af-card-bg' }), afAccent(n.x, n.y, n.w, n.zone),
    sv('text', { x, y: at(o ? 24 : 28), class: 'af-card-t' }, n.title));
  if (o) g.append(sv('text', { x, y: at(42), class: 'af-card-s' }, n.sub));
  if (n.llm || n.tag) afDrawTag(g, r + 2, n.y + 12, n.llm ? 'LLM' : n.tag);
  const card = { spec: n, g };
  if (n.metric || n.text) {
    const m = g.appendChild(sv('text', { x, y: at(56), class: 'af-card-m' }));
    card.metric = m.appendChild(sv('tspan', null, n.text || '0'));
    if (n.metric) m.append(sv('tspan', { class: 'af-card-u', dx: 5 }, n.metric[1]));
  }
  card.status = g.appendChild(sv('text', { x: o ? x : r, y: at(o ? 60 : 56), 'text-anchor': o ? 'start' : 'end', class: 'af-card-st' }));
  afDrawChips(g, x, at(o ? 70 : 64), n.w - 24, n.tools, n.llm);
  return card;
}
function afAccent(x, y, w, zone) { return sv('path', { d: `M${x + 7} ${y + 1.5} H${x + w - 7}`, class: 'af-accent af-accent-' + zone }); }
function afLayoutChips(tools, room) {   // up to 4 chips on up to 2 rows; a "+N" on the last row names the rest
  const at = []; let dx = 0, row = 0;
  for (const t of tools.slice(0, 4)) {
    const w = afChipW(t[0]);
    if (dx && dx + w > room) { if (row) break; row = 1; dx = 0; }
    if (w > room) break;
    at.push([t, dx, row]); dx += w + 6;
  }
  while (at.length < tools.length && at.length) {   // keep room for "+N" after the last chip
    const [t, dx, row] = at[at.length - 1];
    if (dx + afChipW(t[0]) + 6 + afMoreW(tools.length - at.length) <= room) break;
    if (!row && at.length < 4) return at;            // still on row 1: "+N" goes on row 2
    at.pop();
  }
  return at;
}
function afChipW(s) { return afTextW(s, 13) * 0.96 + 30; }
function afMoreW(n) { return afTextW('+' + n, 13.5) + 6; }
function afDrawChips(g, x, y, room, tools, llm) {   // returns where the last row ends
  if (!tools.length) return x;
  const placed = afLayoutChips(tools, room), rest = tools.slice(placed.length), row = g.appendChild(sv('g', { class: 'af-chips' }));
  let end = x, line = 0;
  placed.forEach(([t, dx, r]) => { end = afDrawChip(row, x + dx, y + 26 * r, t[0], t[1], llm, `${t[0]} ${t[2]}`); line = r; });
  if (rest.length) {   // "+N": the hidden ones in a tooltip (and all of them in the inspector)
    if (end + 6 + afMoreW(rest.length) > x + room) { line++; end = x - 6; }
    const more = row.appendChild(sv('g', { class: 'af-chip is-more' }));
    more.append(sv('title', null, rest.map(t => t[0]).join(', ')), sv('text', { x: end + 8, y: y + 26 * line + 16, class: 'af-chip-more' }, '+' + rest.length));
    end += 6 + afMoreW(rest.length);
  }
  return end;
}
function afDrawChip(row, x, y, name, kind, llm, tip) {
  const w = afChipW(name), c = row.appendChild(sv('g', { class: `af-chip k-${kind[0]}` + (llm || kind[1] === '+' ? ' is-llm' : '') }));
  c.append(sv('title', null, tip), sv('rect', { x: x + 0.5, y: y + 0.5, width: w - 1, height: 22, rx: 6, class: 'af-chip-bg' }),
    sv('path', { d: AF_GLYPH[kind[0]][1], transform: `translate(${x + 8} ${y + 7.5})`, class: 'af-chip-i' }));
  c.appendChild(sv('text', { x: x + 22, y: y + 16 })).append(sv('tspan', { class: 'af-chip-t' }, name));
  return x + w;
}
function afFocusableGroup(st, cls, spec) {   // opens the inspector on click, Enter or Space
  const g = sv('g', { class: cls, tabindex: 0, role: 'button', 'aria-label': `${spec.title}: details` });
  g.onclick = () => afOpenInspector(st, spec);
  g.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); afOpenInspector(st, spec); } };
  st.svg.append(g);
  return g;
}
function afDrawTag(g, right, top, text) {
  const w = afTextW(text, 13.5) + 18, cls = text === 'LLM' ? ' is-llm' : '';
  g.append(sv('rect', { x: right - w, y: top, width: w, height: 18, rx: 9, class: 'af-tag' + cls }),
    sv('text', { x: right - w / 2, y: top + 13, 'text-anchor': 'middle', class: 'af-tag-t' + cls }, text));
}
function afDrawLanes(st) {   // one row per LLM feature: title + count, then its track (the Causing commit lane names its two tools first)
  AF_LANES.forEach(([id, title], k) => {
    const y = 416 + 58 * k, g = sv('g', { class: 'af-lane is-llm' });
    g.append(sv('rect', { x: 1092, y: y - 4, width: 280, height: 58, rx: 11, class: 'af-ring' }), sv('rect', { x: 1096, y, width: 272, height: 50, rx: 8, class: 'af-lane-bg' }),
      sv('text', { x: 1108, y: y + 19, class: 'af-lane-t' }, title));
    const count = g.appendChild(sv('text', { x: 1356, y: y + 19, 'text-anchor': 'end', class: 'af-lane-n' })), from = afDrawChips(g, 1108, y + 24, 248, afTools(id), false);
    const track = g.appendChild(sv('path', { d: `M${from === 1108 ? from : from + 10} ${y + 35} H1356`, class: 'af-lane-track' }));
    st.lanes[id] = { g, count, track, mine: st.calls.filter(c => c.lane === id) };
    st.svg.append(g);
  });
}
function afDrawLedger(st) {   // two rows of two cells, then the counterfactual: the whole repo through the same model
  const L = st.M.llm, g = sv('g'), x = 1108, x2 = 1236, whole = st.M.whole_repo_usd;
  g.append(sv('rect', { x: 1096, y: 80, width: 272, height: 184, rx: 8, class: 'af-card-bg' }), afAccent(1096, 80, 272, 'ai'), sv('text', { x, y: 106, class: 'af-card-t' }, 'LLM ledger'));
  afDrawTag(g, 1358, 90, 'LLM');
  const cell = (key, x, y, label) => { g.append(st.led[key] = sv('text', { x, y, class: 'af-led-n', 'data-af-ledger': key }), st.led[key + '_l'] = sv('text', { x, y: y + 17 }, label)); };
  cell('calls', x, 140, ''); cell('tokens_in', x2, 140, 'tokens in'); cell('tokens_out', x, 188, 'tokens out'); cell('usd', x2, 188, `of ${afUsd(L.budget_usd)} budget`);
  cell('whole', x, 236, `${fmt(Math.round(whole / L.usd))}× more than this run`);
  st.led.whole.append(afUsd(whole), sv('tspan', { class: 'af-card-u', dx: 5 }, 'whole repo, same model'));
  g.append(sv('rect', { x: x2, y: 211, width: AF_BAR, height: 3, class: 'af-led-bar' }), st.led.bar = sv('rect', { x: x2, y: 211, height: 3, class: 'af-led-fill' }));
  st.svg.append(g);
}
function afDrawDots(st) {
  const layer = sv('g', { 'aria-hidden': 'true' });
  st.edges.forEach(e => { e.dots = Array.from({ length: AF_DOTS }, () => layer.appendChild(sv('circle', { r: 4.5, class: 'af-dot is-off' + (e.spec.llm ? ' is-llm' : '') }))); });
  st.calls.forEach(c => { c.dot = layer.appendChild(sv('g', { class: 'af-ldot is-off' })); c.dot.append(sv('circle', { r: 6 }), sv('path', { d: 'M-3 -3 L3 3 M3 -3 L-3 3' })); });
  st.svg.append(layer);
}

/* ---------- paint moment t (run seconds): all state is a function of t */
function afRenderAt(st, t) {
  st.t = Math.max(0, Math.min(st.T, t));
  afPaintCards(st); afPaintEdges(st); afPaintLanes(st); afTickLedger(st); afPaintDots(st); afPaintControls(st);
}
function afWindows(st, keys) { return st.stages.filter(s => keys.includes(s.key)); }
function afRunningWindow(st, keys) { return afWindows(st, keys).find(w => st.t >= w.start && st.t < w.end); }
function afProgressOf(st, keys) {
  const ws = afWindows(st, keys), total = ws.reduce((a, w) => a + w.end - w.start, 0);
  return ws.reduce((a, w) => a + Math.max(0, Math.min(st.t, w.end) - w.start), 0) / total;
}
function afStatusOf(st, keys) {
  return afRunningWindow(st, keys) ? 'running' : st.t >= Math.max(...afWindows(st, keys).map(w => w.end)) ? 'done' : 'waiting';
}
function afPaintCards(st) {
  Object.values(st.nodes).forEach(c => {
    const n = c.spec, status = afStatusOf(st, n.steps);
    afSetClass(c.g, 'is-running', status === 'running');
    afSetText(c.status, n.out && status === 'done' ? '✓ written' : AF_STATUS[status]);
    if (n.metric) afSetText(c.metric, fmt(Math.round(n.metric[0] * afProgressOf(st, n.steps))));
  });
}
function afPaintEdges(st) {
  st.edges.forEach(e => {
    afSetClass(e.g, 'is-flowing', !!afRunningWindow(st, e.spec.steps));
    if (Array.isArray(e.spec.label)) afSetText(e.label, afLabelText(e.spec.label, afProgressOf(st, e.spec.steps.slice(0, 1))));
  });
}
function afPaintLanes(st) {
  Object.values(st.lanes).forEach(l => {
    const landed = l.mine.filter(c => c.end <= st.t), running = l.mine.some(c => c.start <= st.t && st.t < c.end);
    const failed = landed.filter(c => c.row.status !== 'ok').length, tail = failed ? ` · ${failed} failed` : '', n = l.mine.length;
    afSetClass(l.g, 'is-running', running);
    afSetText(l.count, landed.length === n ? `✓ ${n} calls${tail}` : running ? `▶ ${landed.length} / ${n}${tail}` : `waiting · ${n} calls`);
  });
}
function afTickLedger(st) {
  const L = st.M.llm, landed = st.calls.filter(c => c.end <= st.t), sum = k => landed.reduce((a, c) => a + c.row[k], 0);
  const v = st.t >= st.T ? L     // the end snaps to the totals
    : { calls: landed.length, errors: landed.filter(c => c.row.status !== 'ok').length, tokens_in: sum('tokens_in'), tokens_out: sum('tokens_out'), usd: sum('usd') };
  ['calls', 'tokens_in', 'tokens_out'].forEach(k => afSetText(st.led[k], fmt(v[k])));
  afSetText(st.led.usd, afUsd(v.usd)); afSetText(st.led.calls_l, `calls · ${v.errors} failed`);
  st.led.bar.setAttribute('width', (AF_BAR * Math.min(1, v.usd / L.budget_usd)).toFixed(2));
}
function afPaintDots(st) {
  const show = st.playing && !st.reduced;
  st.edges.forEach(e => {
    const w = show && afRunningWindow(st, e.spec.steps);
    e.dots.forEach((d, i) => { afSetClass(d, 'is-off', !w); if (w) afPlaceOnPath(d, e, e.path, (st.t - w.start) / (AF_DOT_S * st.speed) + i / AF_DOTS); });
  });
  st.calls.forEach(c => {
    const on = show && c.start <= st.t && st.t < c.end, p = (st.t - c.start) / (c.end - c.start), l = st.lanes[c.lane];
    afSetClass(c.dot, 'is-off', !on); afSetClass(c.dot, 'is-error', c.row.status !== 'ok' && p > 0.6);
    if (on) afPlaceOnPath(c.dot, l, l.track, p);
  });
}
function afPlaceOnPath(node, holder, path, p) {
  if (!path.getPointAtLength) return;
  holder.len = holder.len || path.getTotalLength();
  const pt = path.getPointAtLength(holder.len * (p % 1));
  node.setAttribute('transform', `translate(${pt.x.toFixed(1)} ${pt.y.toFixed(1)})`);
}
function afPaintControls(st) {
  const M = st.M, ui = st.ui, cur = afRunningWindow(st, Object.keys(M.stages)), s = n => fmt(Math.round(n));
  afSetText(ui.sub, `replay of ${M.run} · ${M.repo} · ${s(M.run_s)} s run shown in ${s(st.show)} s`);
  afSetText(ui.step, st.t >= st.T ? afEndLine(M) : cur ? `Step: ${cur.key.replace(/_/g, ' ')} (${cur.s} s)` : 'Finishing');
  afSetText(ui.play, st.playing ? 'Pause' : 'Play');
  ui.speeds.forEach((b, k) => b.setAttribute('aria-pressed', String(AF_SHOWS[k] === st.show)));
  ui.scrub.value = String(Math.round(1000 * st.t / st.T));
  ui.scrub.setAttribute('aria-valuetext', `${s(st.t)} s of ${s(st.T)} s`);
}
function afEndLine(M) { return `Top ${M.funnel.top} found · ${M.llm.calls} LLM calls · ${afUsd(M.llm.usd)}`; }
function afSetText(node, s) { if (node.textContent !== s) node.textContent = s; }
function afSetClass(node, cls, on) { node.classList.toggle(cls, !!on); }
function afUsd(v) { return '$' + v.toFixed(v < 0.1 ? 4 : 2); }

/* ---------- playback */
function afPlay(st) {
  if (st.reduced) return;
  if (st.t >= st.T) st.t = 0;
  st.ui.caption.hidden = true; st.playing = true; st.last = afNow(); afRenderAt(st, st.t);
  afScheduleFrame(st, ++st.loop);   // a new Play replaces the running loop
}
function afPause(st) { st.playing = false; afRenderAt(st, st.t); }
function afSetShow(st, seconds) { st.show = seconds; st.speed = st.T / seconds; }   // run seconds per real second
function afSetShowAndRender(st, seconds) { afSetShow(st, seconds); afRenderAt(st, st.t); }
function afScrub(st, f) { st.playing = false; st.ui.caption.hidden = true; afRenderAt(st, f * st.T); afShowEndCaption(st); }
function afScheduleFrame(st, loop) { requestAnimationFrame(() => afTick(st, loop)); }
function afTick(st, loop) {
  if (!st.playing || loop !== st.loop) return;
  const now = afNow(), dt = Math.min(0.25, (now - st.last) / 1000); st.last = now;   // a hidden tab never skips ahead
  afRenderAt(st, st.t + dt * st.speed);
  if (st.t < st.T) { afScheduleFrame(st, loop); return; }
  afPause(st); afShowEndCaption(st);
}
function afNow() { return performance.now(); }
function afIsReducedMotion() { return matchMedia('(prefers-reduced-motion: reduce)').matches; }

/* ---------- inspector */
function afOpenInspector(st, n) {
  const dl = el('dl'), close = afButton('', 'Close', () => afCloseInspector(st)), head = el('div', 'af-insp-h');
  head.append(el('h3', null, n.title + (n.llm ? ' (LLM)' : ''), { id: 'af-insp-t' }), close);
  [['Does', n.does], ['Source', el('code', null, AF_PKG + n.path)], n.tools.length && ['Tools', afToolList(n.tools)]].filter(Boolean)
    .forEach(([k, v]) => { const dd = el('dd'); dd.append(v); dl.append(el('dt', null, k), dd); });
  st.ui.insp.replaceChildren(head, dl); st.ui.insp.hidden = false; st.back = st.nodes[n.id].g;
  close.focus();
}
function afToolList(tools) {   // every tool of the card, version first where known, and the file that proves it
  const ul = el('ul', 'af-tools');
  tools.forEach(([name, , note, file]) => { const li = el('li', null, `${name}${/^[\d-]|^Core /.test(note) ? ' ' : ' · '}${note} `); li.append(el('code', null, file)); ul.append(li); });
  return ul;
}
function afCloseInspector(st) { st.ui.insp.hidden = true; st.back.focus(); }
function afHandleKey(st, e) {   // Esc: inspector here, pitch overlay in afEnterPitchMode
  if (e.key === 'Escape' && !st.ui.insp.hidden) { e.stopPropagation(); afCloseInspector(st); }
}

/* ---------- pitch mode: index.html?flow=1 */
function afIsPitchMode() { return /[?&]flow=1(&|$)/.test(location.search); }
function afRouteToHowTab() {   // before boot(): shell.js's router opens How it works
  if (!/^#how/.test(location.hash)) history.replaceState(null, '', location.pathname + location.search + '#how');
}
function afEnterPitchMode(st) {
  st.pitch = true; st.root.classList.add('is-pitch'); st.ui.close.hidden = false; afSetShow(st, AF_SHOW);
  st.onDocKey = e => { if (e.key === 'Escape' && st.ui.insp.hidden) { e.stopPropagation(); afExitPitchMode(st); } };
  document.addEventListener('keydown', st.onDocKey, true);
  if (st.reduced) afShowEndCaption(st); else { st.t = 0; afPlay(st); }
  st.ui.play.focus();
}
function afExitPitchMode(st) {
  st.pitch = false; st.root.classList.remove('is-pitch'); st.ui.close.hidden = st.ui.caption.hidden = true;
  document.removeEventListener('keydown', st.onDocKey, true);
}
function afShowEndCaption(st) {   // pitch mode, replay at its end (played or dragged)
  if (!st.pitch || st.t < st.T) return;
  st.ui.caption.replaceChildren(el('div', 'af-cap-big', afEndLine(st.M)), el('div', null, 'Illustrative replay of an example run on Artemis · the LLM saw only the top facts'));
  st.ui.caption.hidden = false;
}

afInstallMount();
