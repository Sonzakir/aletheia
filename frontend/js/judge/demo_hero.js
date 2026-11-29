/* ---------- Demo hero: 3 panels on top of the Judge tab (funnel, price receipt, March 2025 -> today slider).
   Static by default. index.html?demo=1 plays panel 1 -> 2 -> 3 once (~8 s), then stops. All repo strings via el()/textContent.
   Honesty rules: the receipt says "planned" unless the LLM really ran (llm_usage.calls > 0); the whole-repo price is a
   lower bound (input only); the slider only has counts at A and B, so the bars between are drawn, not measured. */
const HERO_SNAP_MS = 250;   // a step that has not finished HERO_SNAP_MS after its end snaps to its final values
const HERO = { funnel: null, receipt: null, slider: null, stopped: false };   // what the demo sequence animates, set while rendering


/* ---------- shared bits */
function setCounterValue(c, v) { c.node.textContent = c.format(v); }
function isPageHidden() { return typeof document !== 'undefined' && !!document.hidden; }
/* Eased frames from 0 to 1. requestAnimationFrame never fires while the page is not drawn (background tab, hidden
   pane), so a timer always finishes the animation at onFrame(1): the end state equals the static page. */
function animateFrames(ms, onFrame, done) {
  let finished = false; const start = Date.now();
  const finish = () => { if (finished) return; finished = true; onFrame(1); if (done) done(); };
  const nextFrame = f => (typeof requestAnimationFrame === 'function' ? requestAnimationFrame(f) : setTimeout(f, 16));
  const tick = () => {
    if (finished) return;
    const p = Math.min(1, (Date.now() - start) / ms);
    if (p >= 1 || HERO.stopped || isPageHidden()) { finish(); return; }
    onFrame(1 - Math.pow(1 - p, 3)); nextFrame(tick);
  };
  setTimeout(finish, ms + HERO_SNAP_MS);
  nextFrame(tick);
}

/* ---------- panel 1: funnel (candidates -> survive the gates -> top findings: n fix + m decide, as in the Top 5 groups) */


/* ---------- panel 2: price receipt (our planned/measured cost vs. pasting the whole repo into the SAME model; the Opus
   whole-repo price is a secondary line, so the big number never mixes a model change into the saving) */

/* ---------- panel 3: today's module rules applied to March 2025 (A) and today (B) */

/* ---------- ?demo=1: play the three panels one after the other, once */
function countUp(counters, ms, done) {
  animateFrames(ms, t => counters.forEach(c => setCounterValue(c, c.isInteger ? Math.round(c.to * t) : c.to * t)), done);
}
