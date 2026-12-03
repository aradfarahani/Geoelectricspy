'use strict';

const $ = (id) => document.getElementById(id);

const SUP = { '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴', '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹', '-': '⁻' };
const superscript = (n) => String(n).split('').map((c) => SUP[c] || c).join('');

const N_STACK_SLICES = 12;

const state = {
  data: null,
  logv: null,   // [x][y][z] display values (log10 or raw, see useLog)
  useLog: true,
  lo: 0, hi: 1,
  stations: null,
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
  $('depth-slider').max = Math.max(1, nz - 1);
  $('depth-slider').value = (nz - 1) * 0.3;
  if (nz === 1) $('show-stack').checked = false; // single-level map: no stack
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

// depth (m below surface) for slider position s in [0, n-1], linear between levels
function depthAt(s) {
  const dz = state.data.depth, n = dz.length;
  if (n === 1) return dz[0];
  const k = Math.min(n - 2, Math.floor(Number(s)));
  const f = Number(s) - k;
  return dz[k] + f * (dz[k + 1] - dz[k]);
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

function stackDepths() {
  const dz = state.data.depth;
  const span = dz[dz.length - 1] - dz[0];
  if (span <= 0) return [dz[0]]; // single-level map: one slice only
  const out = [];
  for (let k = 0; k < N_STACK_SLICES; k++) {
    out.push(dz[0] + (k / (N_STACK_SLICES - 1)) * span);
  }
  return out;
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

function traces() {
  const d = state.data;
  const t = [];
  const opacity = Number($('opacity-slider').value);
  const dzSpan = d.depth[d.depth.length - 1] - d.depth[0];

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

  const depth = depthAt($('depth-slider').value);

  if ($('show-stack').checked) {
    const stackOpacity = Math.min(0.55, opacity * 0.5);
    for (const sd of stackDepths()) {
      if (Math.abs(sd - depth) < dzSpan * 0.01) continue; // avoid z-fighting with highlight
      const slice = sliceAtDepth(sd);
      const z = d.topography.map((row) => row.map((tv) => (tv === null ? null : tv - sd)));
      t.push(surfaceTrace(`depth ${sd.toFixed(1)} m`, z, slice, {
        showscale: false, opacity: stackOpacity,
      }));
    }
  }

  if ($('show-slice').checked) {
    const slice = sliceAtDepth(depth);
    const z = d.topography.map((row) => row.map((tv) => (tv === null ? null : tv - depth)));
    t.push(surfaceTrace(`slice ${depth.toFixed(1)} m`, z, slice, {
      showscale: true, colorbar: colorbar(), opacity: opacity,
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
  const depth = depthAt($('depth-slider').value);
  $('depth-label').textContent = `${depth.toFixed(1)} m below surface`;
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

  for (const id of ['depth-slider', 'exag-slider', 'opacity-slider']) {
    $(id).addEventListener('input', () => {
      updateLabels();
      clearTimeout(state.renderTimer);
      state.renderTimer = setTimeout(render, 40);
    });
  }
  for (const id of ['show-topo', 'show-slice', 'show-stack', 'show-stations']) {
    $(id).addEventListener('change', render);
  }
  $('log-scale').addEventListener('change', () => { setScale(); updateLabels(); render(); });

  if (requested) loadUrl(requested);
  else if (manifest.length) loadUrl(manifest[0].file);
}

init();
