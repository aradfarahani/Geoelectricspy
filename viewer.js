'use strict';

const $ = (id) => document.getElementById(id);

const SUP = { '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴', '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹', '-': '⁻' };
const superscript = (n) => String(n).split('').map((c) => SUP[c] || c).join('');

// solid-body rendering: the volume between the modeled levels is drawn as
// densely packed draped slices; spacing is kept small enough that no gaps
// between slices are visible
const SOLID_MIN_SLICES = 32;
const SOLID_MAX_SLICES = 100;
const SOLID_SPACING_M = 2;

const state = {
  data: null,
  logv: null,   // [x][y][z] display values (log10 or raw, see useLog)
  useLog: true,
  lo: 0, hi: 1,
  stations: null,
  pendingMap: null,
  renderTimer: null,
};

function percentile(sorted, p) {
  if (!sorted.length) return 0;
  const i = Math.min(sorted.length - 1, Math.max(0, Math.round((p / 100) * (sorted.length - 1))));
  return sorted[i];
}

function buildModel(d) {
  state.data = d;
  state.logv = makeField(d, true);
  const vals = [];
  for (const xx of state.logv) for (const yy of xx) for (const v of yy) if (v !== null) vals.push(v);
  vals.sort((a, b) => a - b);
  state.lo = percentile(vals, 2);
  state.hi = percentile(vals, 98);

  const sx = d.stations.x || [], sy = d.stations.y || [], sz = d.stations.z || [];
  const xs = [], ys = [], zs = [];
  for (let i = 0; i < sx.length; i++) {
    if (sx[i] !== null && sy[i] !== null && sz.length && sz[i] !== null) { xs.push(sx[i]); ys.push(sy[i]); zs.push(sz[i]); }
  }
  state.stations = { x: xs, y: ys, z: zs };

  const nz = d.depth.length;
  $('show-solid').checked = nz !== 1; // single-level maps have no volume
  $('show-edges').checked = nz !== 1;
  $('controls').hidden = false;

  updateMeta();
  updateLabels();
  render();
}

function makeField(d, log) {
  const r = d.resistivity, nx = d.x.length, ny = d.y.length;
  const out = [];
  for (let i = 0; i < nx; i++) {
    out.push([]);
    for (let j = 0; j < ny; j++) {
      const col = [];
      for (let k = 0; k < r[i][j].length; k++) {
        const v = r[i][j][k];
        col.push(v === null || !(v > 0) ? null : (log ? Math.log10(v) : v));
      }
      out[i].push(col);
    }
  }
  return out;
}

function useLog() { return $('log-scale').checked; }

function setScale() {
  state.logv = makeField(state.data, useLog());
  const vals = [];
  for (const xx of state.logv) for (const yy of xx) for (const v of yy) if (v !== null) vals.push(v);
  vals.sort((a, b) => a - b);
  state.lo = percentile(vals, 2);
  state.hi = percentile(vals, 98);
}

// interpolated field on the whole grid at any depth between the modeled levels
function sliceAtDepth(depth) {
  const dz = state.data.depth, n = dz.length;
  if (depth <= dz[0]) return sliceLevel(0);
  if (depth >= dz[n - 1]) return sliceLevel(n - 1);
  let k = 0;
  while (k < n - 2 && dz[k + 1] < depth) k++;
  const w = (depth - dz[k]) / (dz[k + 1] - dz[k]);
  const f = state.logv, nx = f.length, ny = f[0].length;
  const out = [];
  for (let i = 0; i < nx; i++) {
    const row = [];
    for (let j = 0; j < ny; j++) {
      const a = f[i][j][k], b = f[i][j][k + 1];
      row.push(a === null || b === null ? null : (1 - w) * a + w * b);
    }
    out.push(row);
  }
  return out;
}

function sliceLevel(k) {
  const f = state.logv;
  return f.map((row) => row.map((col) => col[k]));
}

// display depths of the solid volume: all modeled levels (dense where the
// data is dense, e.g. near the surface of log-spaced exports) plus a uniform
// infill grid so the spacing never exceeds SOLID_SPACING_M beyond the levels
function solidDepths() {
  const dz = state.data.depth;
  const span = dz[dz.length - 1] - dz[0];
  if (span <= 0) return [dz[0]]; // single-level map: no volume
  const budget = Math.max(
    SOLID_MIN_SLICES,
    Math.min(SOLID_MAX_SLICES, dz.length + Math.round(span / SOLID_SPACING_M))
  );
  const nUniform = budget - dz.length;
  const depths = new Set(dz);
  if (nUniform > 1) {
    for (let k = 0; k < nUniform; k++) {
      depths.add(dz[0] + (k / (nUniform - 1)) * span);
    }
  }
  return Array.from(depths).sort((a, b) => a - b);
}

function colorbar() {
  if (useLog()) {
    const ticks = [];
    for (let t = Math.ceil(state.lo); t <= Math.floor(state.hi); t++) ticks.push(t);
    if (ticks.length < 2) {
      ticks.length = 0;
      for (let t = Math.ceil(state.lo * 2) / 2; t <= Math.floor(state.hi * 2) / 2 + 1e-9; t += 0.5) {
        ticks.push(t);
      }
    }
    return {
      title: { text: 'Resistivity (Ohm-m)' },
      tickvals: ticks,
      ticktext: ticks.map((t) => '10' + superscript(t)),
      thickness: 14,
      len: 0.8,
    };
  }
  return { title: { text: 'Resistivity (Ohm-m)' }, thickness: 14, len: 0.8 };
}

function surfaceTrace(name, z, surfacecolor, opts) {
  const d = state.data;
  const X = d.x.map((xv) => d.y.map(() => xv));
  const Y = d.x.map(() => d.y.slice());
  return Object.assign({
    type: 'surface', x: X, y: Y, z: z, surfacecolor: surfacecolor,
    colorscale: 'Rainbow', cmin: state.lo, cmax: state.hi,
    hoverinfo: 'skip', name: name,
  }, opts);
}

// closed loops along the boundary of the model extent (cells with any
// modeled value), traced over the grid-cell corners
function boundaryLoops() {
  const d = state.data;
  const topo = d.topography, nx = topo.length, ny = topo[0].length;
  const f = state.logv;
  const inside = (i, j) => {
    if (i < 0 || i >= nx || j < 0 || j >= ny) return false;
    const col = f[i][j];
    for (let k = 0; k < col.length; k++) if (col[k] !== null) return true;
    return false;
  };
  const neighbors = new Map();
  const key = (i, j) => i + ',' + j;
  const link = (a, b) => {
    const ka = key(a[0], a[1]), kb = key(b[0], b[1]);
    if (!neighbors.has(ka)) neighbors.set(ka, []);
    if (!neighbors.has(kb)) neighbors.set(kb, []);
    neighbors.get(ka).push(kb);
    neighbors.get(kb).push(ka);
  };
  for (let i = 0; i < nx; i++) {
    for (let j = 0; j < ny; j++) {
      if (!inside(i, j)) continue;
      if (!inside(i - 1, j)) link([i, j], [i, j + 1]);
      if (!inside(i + 1, j)) link([i + 1, j], [i + 1, j + 1]);
      if (!inside(i, j - 1)) link([i, j], [i + 1, j]);
      if (!inside(i, j + 1)) link([i, j + 1], [i + 1, j + 1]);
    }
  }
  const visited = new Set();
  const eKey = (a, b) => (a < b ? a + '|' + b : b + '|' + a);
  const loops = [];
  for (const [start, nbrs] of neighbors) {
    for (const first of nbrs) {
      const ek = eKey(start, first);
      if (visited.has(ek)) continue;
      const loop = [start];
      let prev = start, cur = first;
      visited.add(ek);
      while (cur !== start) {
        loop.push(cur);
        const cands = neighbors.get(cur) || [];
        let next = null;
        for (const cand of cands) {
          if (cand === prev) continue;
          if (visited.has(eKey(cur, cand))) continue;
          next = cand;
          break;
        }
        if (!next) break;
        visited.add(eKey(cur, next));
        prev = cur;
        cur = next;
      }
      if (loop.length > 2) loops.push(loop);
    }
  }
  return loops;
}

// dark outline of the solid body: the extent loop at the top and bottom of
// the volume plus vertical lines at every boundary corner
function edgeTraces() {
  const d = state.data;
  const dz = d.depth;
  const top0 = dz[0], bottom = dz[dz.length - 1];
  const loops = boundaryLoops().map((loop) => {
    const pts = loop.map((k) => {
      let [i, j] = k.split(',').map(Number);
      // corners on the far grid edge sit one cell past the arrays
      i = Math.min(i, d.x.length - 1);
      j = Math.min(j, d.y.length - 1);
      const t = d.topography[i][j];
      return { x: d.x[i], y: d.y[j], z: t === null ? 0 : t };
    });
    pts.push(pts[0]); // close the loop
    return pts;
  });
  if (!loops.length) return [];
  const line = { color: '#202124', width: 3 };
  const outline = (getZ, name) => {
    const xs = [], ys = [], zs = [];
    for (const loop of loops) {
      for (const p of loop) { xs.push(p.x); ys.push(p.y); zs.push(getZ(p)); }
      xs.push(null); ys.push(null); zs.push(null);
    }
    return {
      type: 'scatter3d', mode: 'lines', x: xs, y: ys, z: zs,
      line: line, hoverinfo: 'skip', showlegend: false, name: name,
    };
  };
  const traces = [
    outline((p) => p.z - top0, 'top edge'),
    outline((p) => p.z - bottom, 'bottom edge'),
  ];
  const vx = [], vy = [], vz = [];
  for (const loop of loops) {
    for (const p of loop) {
      vx.push(p.x, p.x, null);
      vy.push(p.y, p.y, null);
      vz.push(p.z - top0, p.z - bottom, null);
    }
  }
  traces.push({
    type: 'scatter3d', mode: 'lines', x: vx, y: vy, z: vz,
    line: { color: '#202124', width: 1.5 },
    hoverinfo: 'skip', showlegend: false, name: 'side edges',
  });
  return traces;
}

function traces() {
  const d = state.data;
  const t = [];
  const opacity = Number($('opacity-slider').value);

  let topoMin = Infinity, topoMax = -Infinity;
  for (const row of d.topography) {
    for (const v of row) {
      if (v === null) continue;
      if (v > topoMax) topoMax = v;
      if (v < topoMin) topoMin = v;
    }
  }
  const topoFlat = !(topoMax > topoMin);

  if ($('show-topo').checked && !topoFlat) {
    t.push(surfaceTrace('topography', d.topography, null, {
      colorscale: [[0, '#8f959c'], [1, '#8f959c']],
      showscale: false, opacity: 0.8,
    }));
  }

  if ($('show-solid').checked) {
    const sds = solidDepths();
    for (let k = 0; k < sds.length; k++) {
      const slice = sliceAtDepth(sds[k]);
      const z = d.topography.map((row) => row.map((tv) => (tv === null ? null : tv - sds[k])));
      t.push(surfaceTrace(`depth ${sds[k].toFixed(1)} m`, z, slice, {
        showscale: k === 0, colorbar: colorbar(), opacity: Math.min(0.97, opacity),
      }));
    }
  }

  if ($('show-edges').checked) {
    for (const edge of edgeTraces()) t.push(edge);
  }

  // a single-level model is a map: draw its one slice
  if (d.depth.length === 1) {
    const slice = sliceAtDepth(d.depth[0]);
    const z = d.topography.map((row) => row.map((tv) => (tv === null ? null : tv - d.depth[0])));
    t.push(surfaceTrace(`map at ${d.depth[0].toFixed(1)} m`, z, slice, {
      showscale: true, colorbar: colorbar(), opacity: Math.min(1, opacity + 0.15),
    }));
  }

  if ($('show-stations').checked && state.stations.x.length) {
    t.push({
      type: 'scatter3d', mode: 'markers',
      x: state.stations.x, y: state.stations.y, z: state.stations.z,
      marker: { size: 2.5, color: '#202124' }, name: 'stations',
    });
  }
  return t;
}

function layout() {
  const d = state.data;
  let zmax = -Infinity, zmin = Infinity;
  for (const row of d.topography) {
    for (const v of row) {
      if (v === null) continue;
      if (v > zmax) zmax = v;
      if (v < zmin) zmin = v;
    }
  }
  zmin -= d.depth[d.depth.length - 1];
  const xspan = d.x[d.x.length - 1] - d.x[0];
  const yspan = d.y[d.y.length - 1] - d.y[0];
  const zspan = zmax - zmin;
  const exag = Number($('exag-slider').value);
  // normalize: plotly misrenders with very large aspectratio values
  const rx = xspan, ry = yspan, rz = zspan * exag;
  const scale = Math.max(rx, ry, rz);
  // nearly flat models (single-level maps) look best from above
  const flatMap = zspan / Math.max(xspan, yspan) < 0.15;
  const eye = flatMap
    ? { x: 0.35, y: -0.35, z: 1.4 }
    : { x: 1.6, y: -1.5, z: 1.1 };
  return {
    margin: { l: 0, r: 0, t: 10, b: 0 },
    scene: {
      uirevision: 'model',
      camera: { eye: eye },
      xaxis: { title: { text: 'X (m)' } },
      yaxis: { title: { text: 'Y (m)' } },
      zaxis: { title: { text: 'Elevation (m)' } },
      aspectmode: 'manual',
      aspectratio: { x: rx / scale, y: ry / scale, z: rz / scale },
    },
  };
}

function render() {
  if (!state.data) return;
  Plotly.react($('plot'), traces(), layout(), { displaylogo: false, responsive: true });
}

function updateLabels() {
  $('exag-label').textContent = `${Number($('exag-slider').value)}×`;
  $('opacity-label').textContent = Number($('opacity-slider').value).toFixed(2);
}

function updateMeta() {
  const m = state.data.meta || {};
  const el = $('meta');
  el.innerHTML = '';
  const h = document.createElement('h2');
  h.textContent = m.name || 'Untitled model';
  el.appendChild(h);
  if (m.synthetic) {
    const b = document.createElement('span');
    b.className = 'synthetic';
    b.textContent = 'SYNTHETIC DATA';
    el.appendChild(b);
  }
  const lines = [];
  if (m.description) lines.push(m.description);
  if (m.source) lines.push(`source: ${m.source}`);
  lines.push(`${m.n_stations ?? state.data.stations.x.length} stations, ${state.data.depth.length} depth levels`);
  if (m.created) lines.push(`exported: ${m.created.slice(0, 10)}`);
  for (const line of lines) {
    const p = document.createElement('p');
    p.textContent = line;
    el.appendChild(p);
  }
}

function loadUrl(url) {
  fetch(url)
    .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status} for ${url}`); return r.json(); })
    .then(buildModel)
    .catch((err) => {
      $('meta').innerHTML = '';
      const p = document.createElement('p');
      p.className = 'hint';
      p.textContent = `Could not load ${url}: ${err.message}. ` +
        'If you opened this page as a local file, start a server ' +
        '(python -m http.server) or use the upload button.';
      $('meta').appendChild(p);
    });
}

// ---------------- raw data input (CSV / XLSX) ----------------
// A station table (X, Y, optional Z, depth columns like "10m") or a simple
// x,y,value table is interpolated in the browser and shown as a model.
// The file is read locally only; nothing is uploaded anywhere.

const DELAUNAY_URL = 'https://cdn.jsdelivr.net/npm/d3-delaunay@6.0.4/dist/d3-delaunay.min.js';
const XLSX_URL = 'https://cdn.jsdelivr.net/npm/xlsx@0.18.5/dist/xlsx.full.min.js';

function loadScript(src) {
  return new Promise((resolve, reject) => {
    if (document.querySelector(`script[src="${src}"]`)) return resolve();
    const s = document.createElement('script');
    s.src = src;
    s.onload = resolve;
    s.onerror = () => reject(new Error('could not load ' + src));
    document.head.appendChild(s);
  });
}

const DEPTH_RE = /^\s*([0-9]+(?:\.[0-9]+)?)\s*m\s*$/i;

function toNumber(value) {
  const n = typeof value === 'number' ? value : parseFloat(String(value).trim());
  return Number.isFinite(n) ? n : null;
}

function parseDelimited(text) {
  const body = text.replace(/^\uFEFF/, '');
  const firstLine = body.split(/\r?\n/, 1)[0] || '';
  let delim = ',';
  for (const d of ['\t', ';', ',']) {
    if (firstLine.includes(d)) { delim = d; break; }
  }
  const rows = [];
  let row = [], field = '', inQ = false;
  for (let i = 0; i < body.length; i++) {
    const c = body[i];
    if (inQ) {
      if (c === '"') {
        if (body[i + 1] === '"') { field += '"'; i++; } else { inQ = false; }
      } else { field += c; }
    } else if (c === '"') {
      inQ = true;
    } else if (c === delim) {
      row.push(field); field = '';
    } else if (c === '\n') {
      row.push(field); rows.push(row); row = []; field = '';
    } else if (c !== '\r') {
      field += c;
    }
  }
  if (field !== '' || row.length) { row.push(field); rows.push(row); }
  const header = (rows.shift() || []).map((h) => String(h).trim());
  const data = rows
    .filter((r) => r.some((cell) => String(cell).trim() !== ''))
    .map((r) => header.map((_, i) => String(r[i] === undefined ? '' : r[i]).trim()));
  if (!header.length || !data.length) throw new Error('the file looks empty');
  return { header, rows: data };
}

async function readSpreadsheet(file) {
  await loadScript(XLSX_URL);
  const buffer = await file.arrayBuffer();
  const workbook = XLSX.read(buffer, { type: 'array' });
  const sheet = workbook.Sheets[workbook.SheetNames[0]];
  const raw = XLSX.utils.sheet_to_json(sheet, { header: 1, raw: true, defval: '' });
  const header = raw[0].map((h) => String(h).trim());
  const rows = raw.slice(1)
    .filter((r) => r.some((cell) => String(cell).trim() !== ''))
    .map((r) => header.map((_, i) => (r[i] === undefined || r[i] === null ? '' : String(r[i]).trim())));
  if (!header.length || !rows.length) throw new Error('the file looks empty');
  return { header, rows };
}

function detectColumns(header) {
  const norm = header.map((h) => h.toLowerCase());
  const match = (re) => norm.findIndex((h) => re.test(h));
  const xCol = match(/^(x|easting|east|lon|longitude)$/);
  const yCol = match(/^(y|northing|north|lat|latitude)$/);
  const zCol = match(/^(z|elev|elevation)$/);
  const nameCol = match(/^(name|station|sounding|id)$/);
  const valueCol = match(/resist|rho|value|apparent/);
  const depthCols = [];
  header.forEach((h, i) => {
    if (i === xCol || i === yCol || i === zCol || i === valueCol) return;
    if (DEPTH_RE.test(h)) depthCols.push(i);
  });
  depthCols.sort((a, b) => parseFloat(DEPTH_RE.exec(header[a])[1]) - parseFloat(DEPTH_RE.exec(header[b])[1]));
  return { xCol, yCol, zCol, nameCol, valueCol, depthCols };
}

function extractParsed(parsed, filename) {
  const { header, rows } = parsed;
  const cols = detectColumns(header);
  if (cols.xCol < 0 || cols.yCol < 0) {
    throw new Error('columns for x and y coordinates are required (found: ' +
      header.join(', ') + ')');
  }
  const x = rows.map((r) => toNumber(r[cols.xCol]));
  const y = rows.map((r) => toNumber(r[cols.yCol]));
  const z = cols.zCol >= 0 ? rows.map((r) => toNumber(r[cols.zCol])) : null;
  const names = cols.nameCol >= 0 ? rows.map((r) => r[cols.nameCol]) : [];
  const base = { x, y, z, names, filename };

  if (cols.depthCols.length) {
    const depths = cols.depthCols.map((i) => parseFloat(DEPTH_RE.exec(header[i])[1]));
    const levels = cols.depthCols.map((i) => rows.map((r) => toNumber(r[i])));
    return Object.assign({ kind: 'layered', depths, levels }, base);
  }
  if (cols.valueCol >= 0) {
    const value = rows.map((r) => toNumber(r[cols.valueCol]));
    return Object.assign({ kind: 'map', value }, base);
  }
  throw new Error('found no depth columns (like "10m") and no value column ' +
    '(like "resistivity") — add one of them');
}

function validPoints(x, y, values) {
  const px = [], py = [], pv = [];
  for (let i = 0; i < x.length; i++) {
    const v = values[i];
    if (x[i] === null || y[i] === null || v === null || !(v > 0)) continue;
    px.push(x[i]); py.push(y[i]); pv.push(v);
  }
  return { px, py, pv };
}

function triangleValue(del, xi, yi, vals) {
  const t = del.find(xi, yi);
  if (t < 0) return null; // outside the convex hull of the stations
  const i0 = del.triangles[t * 3], i1 = del.triangles[t * 3 + 1], i2 = del.triangles[t * 3 + 2];
  const p = del.points;
  const x0 = p[i0 * 2], y0 = p[i0 * 2 + 1];
  const x1 = p[i1 * 2], y1 = p[i1 * 2 + 1];
  const x2 = p[i2 * 2], y2 = p[i2 * 2 + 1];
  const denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2);
  if (!(Math.abs(denom) > 1e-12)) return null;
  const w0 = ((y1 - y2) * (xi - x2) + (x2 - x1) * (yi - y2)) / denom;
  const w1 = ((y2 - y0) * (xi - x2) + (x0 - x2) * (yi - y2)) / denom;
  const w2 = 1 - w0 - w1;
  if (w0 < -1e-9 || w1 < -1e-9 || w2 < -1e-9) return null;
  return w0 * vals[i0] + w1 * vals[i1] + w2 * vals[i2];
}

// linear interpolation on the Delaunay triangulation, masked to the convex
// hull (like scipy griddata); falls back to nearest-neighbour for degenerate
// point sets
function interpolateGrid(px, py, pv, gx, gy) {
  const points = [];
  for (let i = 0; i < px.length; i++) points.push(px[i], py[i]);
  let del = null;
  try { del = d3.Delaunay.from(points); } catch (err) { del = null; }
  const degenerate = !del || del.hull.length < 3;
  const out = [];
  for (let i = 0; i < gx.length; i++) {
    const row = [];
    for (let j = 0; j < gy.length; j++) {
      let v;
      if (degenerate) {
        let best = Infinity;
        v = null;
        for (let k = 0; k < px.length; k++) {
          const dx = px[k] - gx[i], dy = py[k] - gy[j];
          const d2 = dx * dx + dy * dy;
          if (d2 < best) { best = d2; v = pv[k]; }
        }
      } else {
        v = triangleValue(del, gx[i], gy[j], pv);
      }
      row.push(v);
    }
    out.push(row);
  }
  return out;
}

function makeGrid(x, y) {
  const xs = x.filter((v) => v !== null), ys = y.filter((v) => v !== null);
  const xmin = Math.min(...xs), xmax = Math.max(...xs);
  const ymin = Math.min(...ys), ymax = Math.max(...ys);
  const xspan = (xmax - xmin) || 1, yspan = (ymax - ymin) || 1;
  const margin = 0.02;
  const nx = 80;
  const ny = Math.max(40, Math.min(120, Math.round(nx * yspan / xspan)));
  const gx = [], gy = [];
  for (let i = 0; i < nx; i++) gx.push(xmin - margin * xspan + i * (xspan * (1 + 2 * margin)) / (nx - 1));
  for (let j = 0; j < ny; j++) gy.push(ymin - margin * yspan + j * (yspan * (1 + 2 * margin)) / (ny - 1));
  return { gx, gy, nx, ny };
}

function zeros(nx, ny) {
  const out = [];
  for (let i = 0; i < nx; i++) out.push(new Array(ny).fill(0));
  return out;
}

async function buildStationModel(data) {
  await loadScript(DELAUNAY_URL);
  const { x, y, z, names, depths, levels, filename } = data;
  const { gx, gy, nx, ny } = makeGrid(x, y);

  let topography;
  if (z) {
    const { px, py, pv } = validPoints(x, y, z);
    topography = px.length ? interpolateGrid(px, py, pv, gx, gy) : zeros(nx, ny);
  } else {
    topography = zeros(nx, ny);
  }

  const grids = [];
  for (let k = 0; k < depths.length; k++) {
    const { px, py, pv } = validPoints(x, y, levels[k]);
    grids.push(px.length ? interpolateGrid(px, py, pv, gx, gy) : zeros(nx, ny));
  }

  const resistivity = [];
  for (let i = 0; i < nx; i++) {
    resistivity.push([]);
    for (let j = 0; j < ny; j++) {
      resistivity[i].push(grids.map((g) => g[i][j]));
    }
  }

  const stationZ = z || x.map(() => 0);
  buildModel({
    meta: {
      name: filename || 'Uploaded data',
      description: `${x.length} stations, ${depths.length} depth levels, ` +
        'interpolated in your browser (linear, convex-hull masked)',
      source: filename || 'uploaded file',
      synthetic: false,
      created: new Date().toISOString(),
      n_stations: x.length,
      units: { horizontal: 'm', depth: 'm', elevation: 'm', resistivity: 'Ohm-m' },
    },
    x: gx, y: gy,
    depth: depths,
    measured_depths: depths,
    topography: topography,
    resistivity: resistivity,
    stations: { x: x, y: y, z: stationZ, name: names },
  });
}

async function buildMapModel(data, depth) {
  await loadScript(DELAUNAY_URL);
  const { x, y, value, names, filename } = data;
  const { gx, gy, nx, ny } = makeGrid(x, y);
  const { px, py, pv } = validPoints(x, y, value);
  const grid = px.length ? interpolateGrid(px, py, pv, gx, gy) : zeros(nx, ny);

  const resistivity = [];
  for (let i = 0; i < nx; i++) {
    resistivity.push([]);
    for (let j = 0; j < ny; j++) resistivity[i].push([grid[i][j]]);
  }

  buildModel({
    meta: {
      name: filename || 'Uploaded map',
      description: `${x.length} points shown at ${depth} m below a flat ` +
        'reference plane, interpolated in your browser (linear, convex-hull masked)',
      source: filename || 'uploaded file',
      synthetic: false,
      created: new Date().toISOString(),
      n_stations: x.length,
      units: { horizontal: 'm', depth: 'm', elevation: 'm', resistivity: 'Ohm-m' },
    },
    x: gx, y: gy,
    depth: [depth],
    measured_depths: [depth],
    topography: zeros(nx, ny),
    resistivity: resistivity,
    stations: { x: x, y: y, z: x.map(() => 0), name: names },
  });
}

async function init() {
  // ?model=... deep link
  const params = new URLSearchParams(location.search);
  const requested = params.get('model');

  let manifest = [];
  try {
    const response = await fetch('datasets.json');
    if (response.ok) manifest = await response.json();
  } catch (err) { /* file:// or missing manifest: fall back to upload only */ }

  const select = $('dataset');
  for (const entry of manifest) {
    const option = document.createElement('option');
    option.value = entry.file;
    option.textContent = entry.name;
    select.appendChild(option);
  }
  if (!manifest.length) {
    const option = document.createElement('option');
    option.value = '';
    option.textContent = '(no built-in datasets)';
    select.appendChild(option);
  }
  select.onchange = () => { if (select.value) loadUrl(select.value); };

  $('localfile').addEventListener('change', (event) => {
    const file = event.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try { buildModel(JSON.parse(reader.result)); }
      catch (err) { alert(`Could not read ${file.name}: ${err.message}`); }
    };
    reader.readAsText(file);
  });

  $('rawfile').addEventListener('change', async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    try {
      let parsed;
      if (/\.(xlsx|xls)$/i.test(file.name)) parsed = await readSpreadsheet(file);
      else parsed = parseDelimited(await file.text());
      const extracted = extractParsed(parsed, file.name);
      if (extracted.kind === 'map') {
        state.pendingMap = extracted;
        $('map-depth-form').hidden = false;
        return;
      }
      await buildStationModel(extracted);
    } catch (err) {
      alert(`Could not read ${file.name}: ${err.message}`);
    } finally {
      event.target.value = '';
    }
  });

  $('map-depth-ok').addEventListener('click', async () => {
    if (!state.pendingMap) return;
    const depth = Number($('map-depth').value);
    if (!Number.isFinite(depth) || depth < 0) return;
    await buildMapModel(state.pendingMap, depth);
    $('map-depth-form').hidden = true;
    state.pendingMap = null;
  });

  for (const id of ['exag-slider', 'opacity-slider']) {
    $(id).addEventListener('input', () => {
      updateLabels();
      clearTimeout(state.renderTimer);
      state.renderTimer = setTimeout(render, 40);
    });
  }
  for (const id of ['show-topo', 'show-solid', 'show-edges', 'show-stations']) {
    $(id).addEventListener('change', render);
  }
  $('log-scale').addEventListener('change', () => { setScale(); updateLabels(); render(); });

  if (requested) loadUrl(requested);
  else if (manifest.length) loadUrl(manifest[0].file);
}

init();
