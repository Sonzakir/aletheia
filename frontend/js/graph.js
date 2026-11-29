/* The arch view (#cy, Architecture tab) is cut; fitAspect stays for drift.js' drawing. */
let cy = null;   // kept: probes and older code read the global `cy`; without it `cy` is the hidden <div id="cy"> (window named access)
// stretch a position map so its bounding box matches the container's aspect ratio (layered layouts come out tall
// and narrow); x and y scale independently, at most 4x, so the drawing fills the canvas and labels stay legible
function fitAspect(pos, container) {
  const ks = Object.keys(pos); if (ks.length < 3) return pos;
  const r = container.getBoundingClientRect(), want = Math.max(0.6, (r.width || 900) / Math.max(1, r.height || 600));
  const xs = ks.map(k => pos[k][0]), ys = ks.map(k => pos[k][1]);
  const w = (Math.max(...xs) - Math.min(...xs)) || 1, h = (Math.max(...ys) - Math.min(...ys)) || 1;
  const fx = Math.min(4, Math.max(1, want * h / w)), fy = Math.min(4, Math.max(1, w / (want * h)));
  const cx = (Math.max(...xs) + Math.min(...xs)) / 2, cyy = (Math.max(...ys) + Math.min(...ys)) / 2;
  const out = {}; ks.forEach(k => { out[k] = [cx + (pos[k][0] - cx) * fx, cyy + (pos[k][1] - cyy) * fy]; }); return out;
}
/* The Overview map (dm: L1 network, L2 districts, L3 station plans) lives in js/metro.js. */
