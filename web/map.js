/* Macro Map renderer: canvas 2D, Path2D brightness bins, Robinson/Mercator, pan/pinch/inertia, hit-test, filter sheets, country panel.
   All map data is SYNTHETIC and labeled; scores are impact salience, not price forecasts. */
(() => {
'use strict';
const $ = (id) => document.getElementById(id);
const cv = $('cv'), ctx = cv.getContext('2d');
const NB = 12;                                   // brightness bins
const THEMES = {
  A: {name: 'Network Glow', bg: '#02020a', land: '#0a0a18', nodata: '#07070f', border: 'rgba(140,110,255,.16)', ramp: ['#1b1060', '#5a35f0', '#a98bff', '#f3eaff'],
      glow: 1, labels: false, sel: '#ffffff'},
  B: {name: 'Amber Flows', bg: '#06080c', land: '#12161c', nodata: '#0b0e13', border: 'rgba(120,128,140,.30)', ramp: ['#3b2606', '#a8630a', '#f5a524', '#fff0b8'],
      glow: .8, labels: true, sel: '#ffe9a8'},
  C: {name: 'Dense Lilac', bg: '#090a12', land: '#171824', nodata: '#0d0e17', border: 'rgba(170,160,220,.38)', ramp: ['#2b2260', '#6d5ad6', '#b8a8ff', '#efe9ff'],
      glow: .6, labels: true, sel: '#ffffff'}};
const EDGE = {trade: '#60a5fa', energy: '#f59e0b', financial: '#34d399', fx_funding: '#a78bfa', sanctions: '#f87171', supply_chain: '#22d3ee', cyber: '#f472b6'};
const LENS_LABEL = {AllMacro: 'All-Macro', MonetaryLiquidity: 'Monetary', RealEconomy: 'Real Econ', EnergyCommodities: 'Energy', Geopolitical: 'Geopolitical', Geoeconomic: 'Geoeconomic', Cyber: 'Cyber'};

const S = {markets: new Set(), picks: new Set(), horizon: 'Daily', lens: 'AllMacro', theme: 'auto', proj: 'robinson', direction: false, spill: true,
  sel: null, sheet: null, sort: 'liquidity', q: ''};
const V = {w: 0, h: 0, dpr: 1, k: 1, tx: 0, ty: 0, vx: 0, vy: 0};
let GE = null; const geoExt = () => GE;
let world = null, boot = null, scoreData = null, panelData = null;
const C = [];                    // country render records
const byIso = {};
const perf = {frames: [], long: 0, draw: []};
let dirty = true, animating = false, lastRaf = 0, binPaths = [], binOf = new Map(), dirtyBins = new Set(), hatch = null, mapW = 0, mapH = 0, offY = 0;

/* ---------------- projections (unit coordinates, y down) ---------------- */
const RX = [1, .9986, .9954, .99, .9822, .973, .96, .9427, .9216, .8962, .8679, .835, .7986, .7597, .7186, .6732, .6213, .5722, .5322];
const RY = [0, .062, .124, .186, .248, .31, .372, .434, .4958, .5571, .6176, .6769, .7346, .7903, .8435, .8936, .9394, .9761, 1];
function robinson(lon, lat) {
  const a = Math.min(90, Math.abs(lat)), i = Math.min(17, Math.floor(a / 5)), f = (a - i * 5) / 5;
  const X = RX[i] + (RX[i + 1] - RX[i]) * f, Y = RY[i] + (RY[i + 1] - RY[i]) * f;
  return [0.8487 * X * lon * Math.PI / 180, -1.3523 * Y * Math.sign(lat || 1)];
}
function mercator(lon, lat) {
  const l = Math.max(-82, Math.min(82, lat)) * Math.PI / 180;
  return [lon * Math.PI / 180, -Math.log(Math.tan(Math.PI / 4 + l / 2))];
}
const project = (lon, lat) => (S.proj === 'robinson' ? robinson : mercator)(lon, lat);

/* ---------------- geometry -> Path2D in base pixels ---------------- */
function buildGeometry() {
  const ext = S.proj === 'robinson' ? [robinson(-180, 0)[0], robinson(180, 0)[0], robinson(0, 90)[1], robinson(0, -90)[1]]
                                    : [mercator(-180, 0)[0], mercator(180, 0)[0], mercator(0, 82)[1], mercator(0, -57)[1]];
  const ux = ext[1] - ext[0], uy = ext[3] - ext[2], s0 = V.w / ux; GE = [...ext, s0];
  mapW = V.w; mapH = uy * s0; offY = Math.max(0, (V.h - mapH) / 2);
  const P = (lon, lat) => { const [x, y] = project(lon, lat); return [(x - ext[0]) * s0, (y - ext[2]) * s0]; };
  for (const c of C) {
    const p = new Path2D(); let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (const ring of c.rings) {
      ring.forEach(([lo, la], i) => { const [x, y] = P(lo, la); i ? p.lineTo(x, y) : p.moveTo(x, y);
        if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; });
      p.closePath();
    }
    c.path = p; c.bbox = [x0, y0, x1, y1]; c.cp = c.c ? P(c.c[0], c.c[1]) : [(x0 + x1) / 2, (y0 + y1) / 2];
  }
  for (const pt of world.points) { const r = byIso[pt.iso3]; r.cp = P(pt.c[0], pt.c[1]); }
  binOf = new Map(); dirtyBins = new Set(Array.from({length: NB}, (_, i) => i)); clamp(); invalidate();
}

/* ---------------- colors ---------------- */
const theme = () => THEMES[S.theme === 'auto' ? (scoreData?.theme || 'C') : S.theme];
function hex(h) { const n = parseInt(h.slice(1), 16); return [n >> 16, (n >> 8) & 255, n & 255]; }
function rampColor(t, stops) {
  const n = stops.length - 1, i = Math.min(n - 1, Math.floor(t * n)), f = t * n - i, a = hex(stops[i]), b = hex(stops[i + 1]);
  return `rgb(${a.map((v, j) => Math.round(v + (b[j] - v) * f)).join(',')})`;
}
function dirColor(t, d) {  // direction mode: tailwind green, headwind red, mixed neutral grey-violet
  const base = d > .15 ? [52, 211, 153] : d < -.15 ? [248, 113, 113] : [160, 150, 200];
  return `rgb(${base.map((v) => Math.round(8 + (v - 8) * (.25 + .75 * t))).join(',')})`;
}
const binFor = (iso) => { const v = disp[iso] || 0; if (v <= .5) return 0; const b = Math.pow(Math.min(100, v) / 100, boot.gamma); return 1 + Math.min(NB - 2, Math.floor(b * (NB - 1))); };
const disp = {}, target = {}, dirOf = {};   // displayed (animated) impact, target impact, direction

/* ---------------- bins ---------------- */
function refreshBins() {
  for (const c of C) {
    if (!c.cov) continue;
    const b = binFor(c.iso3) * (S.direction ? 3 : 1) + (S.direction ? (dirOf[c.iso3] > .15 ? 1 : dirOf[c.iso3] < -.15 ? 2 : 0) : 0);
    if (binOf.get(c.iso3) !== b) { if (binOf.has(c.iso3)) dirtyBins.add(binOf.get(c.iso3)); dirtyBins.add(b); binOf.set(c.iso3, b); }
  }
  const nb = NB * (S.direction ? 3 : 1);
  for (const b of dirtyBins) {
    if (b >= nb) { binPaths[b] = null; continue; }
    const p = new Path2D();
    for (const c of C) if (c.cov && binOf.get(c.iso3) === b) p.addPath(c.path);
    binPaths[b] = p;
  }
  dirtyBins.clear();
}

/* ---------------- render ---------------- */
function render(ts) {
  const t0 = performance.now(), th = theme();
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.fillStyle = th.bg; ctx.fillRect(0, 0, cv.width, cv.height);
  const k = V.k, d = V.dpr;
  ctx.setTransform(d * k, 0, 0, d * k, d * V.tx, d * V.ty);
  const lw = 1 / k;
  // land: covered quiet countries vs no-data (hatched)
  ctx.fillStyle = th.land; for (const c of C) if (c.cov) ctx.fill(c.path);
  ctx.fillStyle = hatch || th.nodata; for (const c of C) if (!c.cov) ctx.fill(c.path);
  refreshBins();
  const nbins = NB * (S.direction ? 3 : 1);
  for (let b = 0; b < nbins; b++) {
    const p = binPaths[b]; if (!p) continue;
    const lvl = S.direction ? Math.floor(b / 3) : b, sub = S.direction ? b % 3 : 0;
    if (lvl === 0) continue;
    const t = (lvl - 1) / (NB - 2);
    ctx.fillStyle = S.direction ? dirColor(t, sub === 1 ? 1 : sub === 2 ? -1 : 0) : rampColor(t, th.ramp);
    ctx.fill(p);
  }
  // glow: wide low-alpha strokes under additive blending on the brightest bins (cheap vs ctx.filter blur)
  if (th.glow) {
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.lineJoin = 'round';
    for (let b = nbins - 1; b >= 0; b--) {
      const lvl = S.direction ? Math.floor(b / 3) : b; if (lvl < 5 || !binPaths[b]) continue;
      const t = (lvl - 1) / (NB - 2), col = S.direction ? dirColor(t, (b % 3) === 1 ? 1 : (b % 3) === 2 ? -1 : 0) : rampColor(t, th.ramp);
      ctx.strokeStyle = col; ctx.globalAlpha = .10 * th.glow * t; ctx.lineWidth = 7 * lw; ctx.stroke(binPaths[b]);
      ctx.globalAlpha = .20 * th.glow * t; ctx.lineWidth = 3 * lw; ctx.stroke(binPaths[b]);
    }
    ctx.restore();
  }
  ctx.strokeStyle = th.border; ctx.lineWidth = lw * .7; for (const c of C) ctx.stroke(c.path);
  if (S.sel && byIso[S.sel]?.path) { ctx.strokeStyle = th.sel; ctx.lineWidth = 1.8 * lw; ctx.stroke(byIso[S.sel].path); }
  // chokepoints
  for (const pt of world.points) {
    const r = byIso[pt.iso3]; ctx.beginPath(); ctx.arc(r.cp[0], r.cp[1], 3.2 * lw, 0, 6.283);
    ctx.fillStyle = (disp[pt.iso3] || 0) > .5 ? rampColor(Math.min(1, disp[pt.iso3] / 100), th.ramp) : '#5b5a74'; ctx.fill();
    ctx.strokeStyle = '#fff'; ctx.lineWidth = .8 * lw; ctx.stroke();
  }
  if (S.spill && S.sel && panelData?.spillovers) drawArcs(ts || 0, lw);
  if (th.labels) drawLabels(lw, k);
  const dt = performance.now() - t0; perf.draw.push(dt);
  if (perf.draw.length > 600) perf.draw.shift();
}
function drawArcs(ts, lw) {
  const src = byIso[S.sel]; if (!src?.cp) return;
  const maxp = Math.max(1, ...panelData.spillovers.map((s) => s.points));
  ctx.save(); ctx.lineCap = 'round';
  panelData.spillovers.slice(0, 8).forEach((s) => {
    const dst = byIso[s.iso3]; if (!dst?.cp) return;
    const [x0, y0] = src.cp, [x1, y1] = dst.cp, mx = (x0 + x1) / 2, my = (y0 + y1) / 2 - Math.hypot(x1 - x0, y1 - y0) * .25;
    ctx.strokeStyle = EDGE[s.edge_type.split('>')[0]] || '#fff'; ctx.lineWidth = (1 + 3 * s.points / maxp) * lw; ctx.globalAlpha = .85;
    ctx.setLineDash([8 * lw, 6 * lw]); ctx.lineDashOffset = -(ts / 40) * lw;
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.quadraticCurveTo(mx, my, x1, y1); ctx.stroke();
  });
  ctx.restore();
}
function drawLabels(lw, k) {
  const list = C.filter((c) => c.cov && (disp[c.iso3] || 0) > 1).sort((a, b) => disp[b.iso3] - disp[a.iso3]);
  const n = k < 1.6 ? 10 : k < 3 ? 30 : 80, placed = [];
  ctx.font = `${10.5 * lw}px system-ui,sans-serif`; ctx.textAlign = 'center'; ctx.fillStyle = 'rgba(255,255,255,.82)';
  ctx.strokeStyle = 'rgba(0,0,0,.7)'; ctx.lineWidth = 2.4 * lw; let drawn = 0;
  for (const c of list) {
    if (drawn >= n) break;
    const sx = c.cp[0] * k + V.tx, sy = c.cp[1] * k + V.ty; if (sx < 0 || sx > V.w || sy < 60 || sy > V.h - 70) continue;
    const w = ctx.measureText(c.name).width * k + 6, r = [sx - w / 2, sy - 8, sx + w / 2, sy + 8];   // screen-space box
    if (placed.some((q) => r[0] < q[2] && r[2] > q[0] && r[1] < q[3] && r[3] > q[1])) continue;
    placed.push(r); drawn++; ctx.strokeText(c.name, c.cp[0], c.cp[1]); ctx.fillText(c.name, c.cp[0], c.cp[1]);
  }
}

/* ---------------- loop ---------------- */
function invalidate() { dirty = true; }
function frame(ts) {
  if (lastRaf) { const dt = ts - lastRaf; if (dirty || animating) { perf.frames.push(dt); if (dt > 33) perf.long++; if (perf.frames.length > 600) perf.frames.shift(); } }
  lastRaf = ts;
  // intensity cross-fade (~300 ms) toward targets
  let moving = false;
  for (const c of C) { const t = target[c.iso3] || 0, v = disp[c.iso3] || 0; if (Math.abs(t - v) > .05) { disp[c.iso3] = v + (t - v) * Math.min(1, .2 * ((ts - (frame.p || ts)) / 16.7 || 1)); moving = true; } else disp[c.iso3] = t; }
  for (const pt of world.points) { const t = target[pt.iso3] || 0, v = disp[pt.iso3] || 0; disp[pt.iso3] = Math.abs(t - v) > .05 ? v + (t - v) * .2 : t; if (disp[pt.iso3] !== t) moving = true; }
  frame.p = ts;
  if (V.inertia) { V.tx += V.vx; V.ty += V.vy; V.vx *= .94; V.vy *= .94; clamp(); dirty = true; if (Math.hypot(V.vx, V.vy) < .15) V.inertia = false; }
  animating = moving || V.inertia || (S.spill && S.sel && panelData?.spillovers?.length > 0);
  if (dirty || animating || moving) { render(ts); dirty = false; }
  requestAnimationFrame(frame);
}

/* ---------------- viewport / gestures ---------------- */
function resize() {
  V.dpr = Math.min(2, window.devicePixelRatio || 1); V.w = innerWidth; V.h = innerHeight;
  cv.width = Math.round(V.w * V.dpr); cv.height = Math.round(V.h * V.dpr);
  if (world) buildGeometry();
}
function clamp() {
  V.k = Math.max(1, Math.min(14, V.k));
  const W = mapW * V.k, H = mapH * V.k;
  V.tx = W <= V.w ? (V.w - W) / 2 : Math.max(V.w - W, Math.min(0, V.tx));
  const top = offY * V.k, off = offY;   // keep map vertically centred at k=1; free pan when zoomed
  V.ty = H + 2 * off <= V.h ? (V.h - H) / 2 : Math.max(V.h - H - off, Math.min(off, V.ty));
}
function zoomAt(f, px, py) { const k0 = V.k; V.k = Math.max(1, Math.min(14, V.k * f)); const r = V.k / k0; V.tx = px - (px - V.tx) * r; V.ty = py - (py - V.ty) * r; clamp(); invalidate(); }
const ptrs = new Map(); let g = null;
cv.addEventListener('pointerdown', (e) => { cv.setPointerCapture(e.pointerId); ptrs.set(e.pointerId, {x: e.clientX, y: e.clientY}); V.inertia = false;
  g = {t: performance.now(), x: e.clientX, y: e.clientY, moved: 0, hist: [], d0: pinchDist()}; });
cv.addEventListener('pointermove', (e) => {
  const p = ptrs.get(e.pointerId); if (!p) return;
  const dx = e.clientX - p.x, dy = e.clientY - p.y; p.x = e.clientX; p.y = e.clientY; g.moved += Math.abs(dx) + Math.abs(dy);
  if (ptrs.size === 1) { V.tx += dx; V.ty += dy; g.hist.push([performance.now(), dx, dy]); if (g.hist.length > 6) g.hist.shift(); clamp(); invalidate(); }
  else if (ptrs.size === 2) { const d = pinchDist(), m = pinchMid(); if (g.d0) { zoomAt(d / g.d0, m.x, m.y); } g.d0 = d; V.tx += dx / 2; V.ty += dy / 2; clamp(); invalidate(); }
});
function end(e) {
  const had = ptrs.delete(e.pointerId); if (!had || !g) return;
  if (ptrs.size === 0) {
    const dur = performance.now() - g.t;
    if (g.moved < 8 && dur < 400) tap(e.clientX, e.clientY);
    else if (g.hist.length > 2) { const a = g.hist[0], b = g.hist[g.hist.length - 1], dt = Math.max(1, b[0] - a[0]);
      const sx = g.hist.reduce((s, h) => s + h[1], 0) / dt * 16.7, sy = g.hist.reduce((s, h) => s + h[2], 0) / dt * 16.7;
      if (Math.hypot(sx, sy) > 2) { V.vx = sx; V.vy = sy; V.inertia = true; } }
    g = null;
  } else g.d0 = pinchDist();
}
cv.addEventListener('pointerup', end); cv.addEventListener('pointercancel', end);
cv.addEventListener('wheel', (e) => { e.preventDefault(); zoomAt(Math.exp(-e.deltaY * .0015), e.clientX, e.clientY); }, {passive: false});
function pinchDist() { const a = [...ptrs.values()]; return a.length < 2 ? 0 : Math.hypot(a[0].x - a[1].x, a[0].y - a[1].y); }
function pinchMid() { const a = [...ptrs.values()]; return {x: (a[0].x + a[1].x) / 2, y: (a[0].y + a[1].y) / 2}; }

/* ---------------- hit test ---------------- */
function hit(px, py) {
  const bx = (px - V.tx) / V.k, by = (py - V.ty) / V.k;
  for (const pt of world.points) { const r = byIso[pt.iso3]; if (r.cp && Math.hypot(r.cp[0] - bx, r.cp[1] - by) * V.k < 14) return pt.iso3; }
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  for (const c of C) { const b = c.bbox; if (bx < b[0] || bx > b[2] || by < b[1] || by > b[3]) continue; if (ctx.isPointInPath(c.path, bx, by)) return c.iso3; }
  let best = null, bd = 18;   // tiny countries: nearest centroid within 18 screen px
  for (const c of C) { const d = Math.hypot(c.cp[0] - bx, c.cp[1] - by) * V.k; if (d < bd) { bd = d; best = c.iso3; } }
  return best;
}
function tap(x, y) { const iso = hit(x, y); if (iso) selectCountry(iso); else closePanel(); }

/* ---------------- data ---------------- */
const qs = () => { const p = new URLSearchParams({horizon: S.horizon, lens: S.lens}); if (S.markets.size) p.set('markets', [...S.markets].join(',')); if (S.picks.size) p.set('tickers', [...S.picks].join(',')); return p; };
let timer = null; const recompute = () => { clearTimeout(timer); timer = setTimeout(loadScores, 150); };
async function loadScores() {
  const r = await fetch('/v1/map/scores?' + qs()); if (!r.ok) return toast('Scores unavailable (' + r.status + ')'); scoreData = await r.json();
  for (const c of C) { target[c.iso3] = 0; dirOf[c.iso3] = 0; c.cov = scoreData.covered.includes(c.iso3); }
  for (const pt of world.points) { target[pt.iso3] = 0; }
  for (const [iso, v] of Object.entries(scoreData.scores)) { target[iso] = v[0]; dirOf[iso] = v[1]; }
  $('chip').textContent = scoreData.selection.chip || `${scoreData.selection.assets.length} assets · ${scoreData.selection.mode.replace('_', ' ')}`;
  $('t-assets').textContent = scoreData.selection.default_basket ? 'Basket' : scoreData.selection.assets.length + ' sel';
  $('t-theme').textContent = S.theme === 'auto' ? 'Auto·' + scoreData.theme : S.theme; $('t-horizon').textContent = S.horizon; $('t-lens').textContent = LENS_LABEL[S.lens];
  drawRamp(); invalidate(); animating = true;
  if (S.sel) loadPanel(S.sel);
}
function drawRamp() { const th = theme(); $('ramp').style.background = `linear-gradient(90deg,${th.ramp.join(',')})`; }
async function selectCountry(iso) { S.sel = iso; const c = byIso[iso]; if (c?.cp) { const sy = c.cp[1] * V.k + V.ty; if (sy > V.h * .38 || sy < 70) { V.ty += V.h * .24 - sy; clamp(); } } invalidate(); openPanel(); $('p-t').textContent = flag(iso) + ' ' + nameOf(iso); $('p-b').innerHTML = '<p class="mut">Loading…</p>'; await loadPanel(iso); }
async function loadPanel(iso) {
  const p = qs(); p.set('iso3', iso); const r = await fetch('/v1/map/country?' + p); if (!r.ok) { $('p-b').textContent = 'Panel unavailable'; return; }
  if (S.sel !== iso) return; panelData = await r.json(); renderPanel(panelData); invalidate();
}
const nameOf = (iso) => (byIso[iso]?.name) || boot.countries.find((c) => c.iso3 === iso)?.name || iso;
const flag = (iso) => { const i2 = byIso[iso]?.iso2; return i2 && i2.length === 2 ? String.fromCodePoint(...[...i2].map((ch) => 127397 + ch.charCodeAt(0))) : '📍'; };
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));

/* ---------------- country panel ---------------- */
function renderPanel(p) {
  const h = p.header; $('p-t').textContent = `${flag(h.iso3)} ${h.name}`;
  if (p.status === 'no data') { $('p-b').innerHTML = `<p><b>No data</b> for this region in the current dataset.</p><p class="mut sm">Missing coverage is not the same as calm.</p>`; return; }
  const li = (a, f) => a && a.length ? `<ul>${a.map(f).join('')}</ul>` : '<p class="mut sm">No data</p>';
  const ms = p.macro_snapshot, rg = p.regime_read, cf = p.confidence;
  $('p-b').innerHTML = `
  <div class="sm mut">${esc(h.lens)} · ${esc(h.horizon)} · as of ${esc(h.as_of.slice(0, 16).replace('T', ' '))} UTC</div>
  <div style="display:flex;align-items:center;gap:8px;margin-top:4px"><b style="font-size:22px">${Math.round(h.impact)}</b><span class="mut">/100 impact</span>
   <span class="dc ${h.direction_label}">${h.direction_label}</span><span class="badge ${p.synthetic ? 'syn' : ''}">${p.synthetic ? 'SYNTHETIC' : 'live'}</span><span class="badge">confidence ${esc(cf.badge)}</span></div>
  <div class="bar"><i style="width:${Math.min(100, h.impact)}%"></i></div>
  <p>${esc(p.narrative.text)}</p>
  ${p.live_macro ? `<details open><summary>Live US data <span class="badge">public APIs</span></summary>${li(p.live_macro.series, (x) => `<li>${esc(x.label)}: <b>${x.value}</b> <span class="mut">${esc(x.obs_date)}</span></li>`)}</details>` : ''}
  <details open><summary>Top drivers</summary>${li(p.top_drivers, (d) => `<li>${esc(d.title)} · ${Math.round(d.share * 100)}%${d.edge_type ? ' <span class="mut">(' + esc(d.edge_type) + ' from ' + esc(d.source_iso3) + ')</span>' : ''}${d.citations.length ? ' <span class="mut">[' + d.citations.join(',') + ']</span>' : ''}</li>`)}</details>
  <details><summary>Impact on selected assets</summary>${li(p.impact_on_assets, (a) => `<li><b>${esc(a.ticker)}</b> · ${esc(a.direction)} · ${a.magnitude} <span class="mut">${esc(a.rationale)}</span></li>`)}</details>
  <details><summary>International spillovers</summary>${li(p.spillovers, (s) => `<li>${esc(s.name)} — <span style="color:${EDGE[s.edge_type.split('>')[0]] || '#fff'}">${esc(s.edge_type)}</span> · ${esc(s.strength)}</li>`)}</details>
  <details><summary>Calendar</summary>${li(p.calendar, (e) => `<li>${esc(e.title)} <span class="mut">${esc(e.t_event.slice(0, 16).replace('T', ' '))} UTC</span></li>`)}</details>
  <details><summary>Macro snapshot &amp; regime</summary>${ms.status ? '<p class="mut sm">No data</p>' : `<p class="sm mut">${esc(ms.label)}</p><ul><li>Growth ${ms.gdp_growth_pct}% · CPI ${ms.cpi_yoy_pct}% · Policy ${ms.policy_rate_pct}% · 10y ${ms.ten_year_pct}%</li><li>Regime: <b>${esc(rg.name || '–')}</b></li></ul>`}</details>
  <details><summary>Geopolitical / geoeconomic / cyber</summary>${['geopolitical_read', 'geoeconomic_read', 'cyber_read'].map((k) => `<p class="sm"><b>${k.split('_')[0]}</b>: ${p[k].status ? '<span class="mut">no data</span>' : p[k].count + ' active · ' + esc(p[k].top.map((t) => t.title).join('; '))}</p>`).join('')}</details>
  <details><summary>Scenarios (conditional, not predictions)</summary>${li(p.scenarios, (s) => `<li>${esc(s.trigger)} → ${esc(s.transmission)}</li>`)}</details>
  <details><summary>Sources (${p.sources.length})</summary>${li(p.sources, (s, i) => `<li>[${p.sources.indexOf(s) + 1}] ${esc(s.publisher)} <span class="mut">${esc(s.url)}</span></li>`)}</details>`;
}

/* ---------------- sheets ---------------- */
function openSheet(name) { if (S.sheet === name) return closeSheet(); S.sheet = name; closePanel(true); renderSheet(name); $('sheet').classList.add('open');
  document.querySelectorAll('#tabs button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.s === name)); }
function closeSheet() { S.sheet = null; $('sheet').classList.remove('open'); document.querySelectorAll('#tabs button').forEach((b) => b.setAttribute('aria-pressed', false)); }
function openPanel() { closeSheet(); $('panel').classList.add('open'); }
function closePanel(keep) { $('panel').classList.remove('open'); if (!keep) { S.sel = null; panelData = null; invalidate(); } }
const pills = (items, cur, attr) => `<div class="pills">${items.map(([v, l]) => `<button class="pill" data-${attr}="${v}" aria-pressed="${v === cur}">${l}</button>`).join('')}</div>`;
function renderSheet(name) {
  const t = $('sh-t'), b = $('sh-b');
  if (name === 'horizon') { t.textContent = 'Horizon'; b.innerHTML = pills(boot.horizons.map((h) => [h, h]), S.horizon, 'h'); }
  else if (name === 'lens') { t.textContent = 'Lens'; b.innerHTML = pills(boot.lenses.map((l) => [l.id, LENS_LABEL[l.id] || l.id]), S.lens, 'l') + '<p class="mut sm">Lens selects which event families feed the score.</p>'; }
  else if (name === 'theme') { t.textContent = 'Theme'; b.innerHTML = pills([['auto', 'Auto (by lens)'], ...Object.entries(boot.themes).map(([k, n]) => [k, `${k} · ${n}`])], S.theme, 't'); }
  else if (name === 'view') { t.textContent = 'View'; b.innerHTML = pills([['robinson', 'Robinson'], ['mercator', 'Mercator']], S.proj, 'p') +
    `<div class="row"><label style="flex:1">Show direction (tailwind / headwind)</label><input type="checkbox" id="o-dir" ${S.direction ? 'checked' : ''}></div>
     <div class="row"><label style="flex:1">Show spillover arcs</label><input type="checkbox" id="o-sp" ${S.spill ? 'checked' : ''}></div>`; }
  else if (name === 'assets') { t.textContent = 'Assets'; assetsSheet(); }
  else if (name === 'notices') { t.textContent = 'Notices'; noticesSheet(); }
}
$('sh-b').addEventListener('click', (e) => {
  const d = e.target.closest('[data-h],[data-l],[data-t],[data-p]'); if (!d) return;
  if (d.dataset.h) S.horizon = d.dataset.h; if (d.dataset.l) S.lens = d.dataset.l; if (d.dataset.t) { S.theme = d.dataset.t; drawRamp(); }
  if (d.dataset.p) { S.proj = d.dataset.p; $('t-view').textContent = d.dataset.p[0].toUpperCase() + d.dataset.p.slice(1); buildGeometry(); }
  renderSheet(S.sheet); if (!d.dataset.t && !d.dataset.p) recompute(); invalidate(); $('t-theme').textContent = S.theme === 'auto' ? 'Auto·' + (scoreData?.theme || '') : S.theme;
});
$('sh-b').addEventListener('change', (e) => { if (e.target.id === 'o-dir') { S.direction = e.target.checked; dirtyBins.clear(); binOf = new Map(); for (let i = 0; i < NB * 3; i++) dirtyBins.add(i); invalidate(); }
  if (e.target.id === 'o-sp') { S.spill = e.target.checked; invalidate(); } });

/* Assets: Table 1 (markets) + Table 2 (virtualized tickers) */
const MONO = ['#a78bfa', '#60a5fa', '#34d399', '#fbbf24', '#f472b6', '#22d3ee', '#fb923c'];
const mono = (s) => `<span class="lg" style="background:${MONO[[...s].reduce((a, c) => a + c.charCodeAt(0), 0) % MONO.length]}">${esc(s.slice(0, 2))}</span>`;
function fuzzy(q, s) { q = q.toLowerCase(); s = s.toLowerCase(); if (s.startsWith(q)) return 3; if (s.includes(q)) return 2; let i = 0; for (const ch of s) if (ch === q[i]) i++; return i === q.length ? 1 : 0; }
function visibleInstruments() {
  let a = boot.instruments;
  if (S.q) { a = a.map((i) => [Math.max(fuzzy(S.q, i.ticker) * 1.2, fuzzy(S.q, i.name), ...(i.tags.map((t) => fuzzy(S.q, t) * .8))), i]).filter((x) => x[0] > 0).sort((x, y) => y[0] - x[0]).map((x) => x[1]); }
  else { a = a.filter((i) => !S.markets.size || S.markets.has(i.market)); a = [...a].sort((x, y) => S.sort === 'az' ? x.name.localeCompare(y.name) : x.rank - y.rank); }
  return a;
}
function assetsSheet() {
  const cnt = {}; for (const i of boot.instruments) if (S.picks.has(i.ticker)) cnt[i.market] = (cnt[i.market] || 0) + 1;
  $('sh-b').innerHTML = `<input class="srch" id="q" placeholder="Search ticker or name" value="${esc(S.q)}" autocomplete="off">
   <div class="cols"><div class="c1">${boot.markets.map((m) => `<button class="mk" data-m="${m.id}" aria-pressed="${S.markets.has(m.id)}">${S.markets.has(m.id) ? '☑' : '☐'} ${m.label}<i class="${cnt[m.id] ? '' : 'z'}">${cnt[m.id] || ''}</i></button>`).join('')}
    <button class="pill" id="srt" style="font-size:12px;padding:7px">Sort: ${S.sort === 'az' ? 'A–Z' : 'Liquidity'}</button><button class="pill" id="clr" style="font-size:12px;padding:7px">Clear picks</button></div>
   <div class="c2"><div id="vl"><div class="sp" id="sp"></div></div></div></div><p class="mut sm" id="hint"></p>`;
  vlist();
}
function vlist() {
  const vl = $('vl'), sp = $('sp'); if (!vl) return; const rows = []; let last = null;
  for (const i of visibleInstruments()) { if (!S.q && S.markets.size > 1 && i.market !== last) { rows.push({h: i.market}); last = i.market; } rows.push(i); }
  const RH = 44; sp.style.height = rows.length * RH + 'px';
  const paint = () => { const st = vl.scrollTop, a = Math.max(0, Math.floor(st / RH) - 2), z = Math.min(rows.length, Math.ceil((st + vl.clientHeight) / RH) + 2);
    sp.innerHTML = rows.slice(a, z).map((r, j) => r.h ? `<div class="gh" style="top:${(a + j) * RH}px">${r.h.toUpperCase()}</div>` :
      `<label class="vr" style="top:${(a + j) * RH}px">${mono(r.ticker)}<span class="nm">${esc(r.name)} <span class="tk">${esc(r.ticker)}${S.q || S.markets.size > 1 ? ' · ' + r.market : ''}</span></span><input type="checkbox" data-tk="${esc(r.ticker)}" ${S.picks.has(r.ticker) ? 'checked' : ''}></label>`).join(''); };
  vl.onscroll = paint; paint(); $('hint').textContent = `${rows.filter((r) => !r.h).length} instruments · ${S.picks.size} selected${S.picks.size ? '' : ' (none picked: markets/default basket used)'}`;
}
$('sh-b').addEventListener('click', (e) => {
  const m = e.target.closest('[data-m]'); if (m) { S.markets.has(m.dataset.m) ? S.markets.delete(m.dataset.m) : S.markets.add(m.dataset.m); assetsSheet(); recompute(); }
  if (e.target.id === 'srt') { S.sort = S.sort === 'az' ? 'liquidity' : 'az'; assetsSheet(); }
  if (e.target.id === 'clr') { S.picks.clear(); assetsSheet(); recompute(); }
});
$('sh-b').addEventListener('input', (e) => { if (e.target.id === 'q') { S.q = e.target.value; vlist(); } });
$('sh-b').addEventListener('change', (e) => { const tk = e.target.dataset?.tk; if (!tk) return;
  if (e.target.checked) { S.picks.add(tk); const ins = boot.instruments.find((i) => i.ticker === tk); if (ins) S.markets.add(ins.market); } else S.picks.delete(tk);   // search pick turns its market on
  $('hint').textContent = `${S.picks.size} selected`; recompute(); });

async function noticesSheet() {
  const r = await fetch('/v1/map/notices?min_severity=1'); const n = await r.json();
  $('sh-b').innerHTML = n.notices.slice(0, 40).map((x) => `<div class="row" data-iso="${esc(x.iso3[0])}"><span class="badge">sev ${x.severity}</span><div style="flex:1"><div>${esc(x.title)}</div><div class="mut sm">${esc(x.category)} · ${esc(x.t_event.slice(0, 16).replace('T', ' '))} UTC${x.scheduled ? ' · scheduled' : ''}</div></div><button class="pill" style="padding:6px 10px">Locate</button></div>`).join('');
}
$('sh-b').addEventListener('click', (e) => { const r = e.target.closest('[data-iso]'); if (!r || S.sheet !== 'notices') return; const iso = r.dataset.iso; closeSheet(); locate(iso); selectCountry(iso); });
function centerOn(lon, lat) { const [x, y] = project(lon, lat); const r = geoExt(); V.tx = V.w / 2 - ((x - r[0]) * r[4]) * V.k; V.ty = V.h * .42 - ((y - r[2]) * r[4]) * V.k; clamp(); invalidate(); }
function locate(iso) { const c = byIso[iso]; if (!c?.cp) return; V.k = 3; V.tx = V.w / 2 - c.cp[0] * V.k; V.ty = V.h * .35 - c.cp[1] * V.k; clamp(); invalidate(); }
async function loadNoticeBadge() { try { const n = await (await fetch('/v1/map/notices?min_severity=4')).json(); const b = $('nbadge'); b.textContent = n.total; b.style.display = n.total ? 'block' : 'none';
  if (n.banner) { const bn = $('banner'); bn.style.display = 'block'; bn.textContent = `${n.total} notices at severity ≥ 4 (synthetic) · tap to dismiss`; bn.onclick = () => (bn.style.display = 'none'); } } catch (e) { /* offline */ } }

/* ---------------- boot ---------------- */
function toast(m) { const t = $('toast'); t.textContent = m; t.style.display = 'block'; setTimeout(() => (t.style.display = 'none'), 2500); }
function makeHatch() { const p = document.createElement('canvas'); p.width = p.height = 8; const x = p.getContext('2d'); x.fillStyle = '#080810'; x.fillRect(0, 0, 8, 8); x.strokeStyle = '#1c1c2c'; x.lineWidth = 1; x.beginPath(); x.moveTo(0, 8); x.lineTo(8, 0); x.stroke(); return ctx.createPattern(p, 'repeat'); }
async function init() {
  [world, boot] = await Promise.all([fetch('data/world.json').then((r) => r.json()), fetch('/v1/map/bootstrap').then((r) => r.json())]);
  const s = world.scale; hatch = makeHatch();
  for (const c of world.countries) { const rec = {iso3: c.iso3, iso2: c.iso2, name: c.name, c: c.c, rings: c.r.map((r) => r.map(([x, y]) => [x / s, y / s])), cov: false}; C.push(rec); byIso[c.iso3] = rec; }
  for (const pt of world.points) byIso[pt.iso3] = {iso3: pt.iso3, name: pt.name, cp: null};
  resize(); V.k = 2.2; centerOn(25, 25); await loadScores(); loadNoticeBadge(); requestAnimationFrame(frame);
  window.__map = {S, V, perf, selectCountry, openSheet, closeSheet, locate, byIso, get scoreData() { return scoreData; }, get panelData() { return panelData; }, hit, boot};
  document.documentElement.dataset.ready = '1';
}
document.querySelectorAll('#tabs button').forEach((b) => b.addEventListener('click', () => openSheet(b.dataset.s)));
$('sh-x').onclick = closeSheet; $('p-x').onclick = () => closePanel(); $('bell').onclick = () => openSheet('notices');
addEventListener('resize', resize);
init().catch((e) => { document.body.insertAdjacentHTML('beforeend', `<pre style="position:absolute;top:60px;left:10px;right:10px;color:#f87171">${esc(e.message)}</pre>`); });
})();
