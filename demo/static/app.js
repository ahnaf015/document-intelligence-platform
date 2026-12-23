"use strict";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const pct = (x) => Math.round(x * 100) + "%";
const f3 = (x) => x.toFixed(3);
const money = (x) => "$" + x.toFixed(x < 0.01 ? 4 : 3);

const C = {
  blue: "#338ced", orange: "#e76624", good: "#0aac23", goodInk: "#53c556",
  ink: "#efefef", ink2: "#9c9c9c", grid: "#303030", axis: "#474747", surface: "#191919",
};

/* ------------------------------------------------------------------ tooltip */
const tip = $("tip");
document.addEventListener("mouseover", (e) => {
  const t = e.target.closest("[data-tip]");
  if (!t) return;
  tip.innerHTML = t.getAttribute("data-tip");
  tip.hidden = false;
});
document.addEventListener("mousemove", (e) => {
  if (tip.hidden) return;
  const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
  let x = e.clientX + pad, y = e.clientY + pad;
  if (x + w > innerWidth) x = e.clientX - w - pad;
  if (y + h > innerHeight) y = e.clientY - h - pad;
  tip.style.left = x + "px"; tip.style.top = y + "px";
});
document.addEventListener("mouseout", (e) => {
  if (e.target.closest("[data-tip]")) tip.hidden = true;
});

/* ------------------------------------------------------------------ hero + KPIs */
function renderHero(h) {
  $("hero-f1").textContent = f3(h.f1);
  $("model-pill").innerHTML = `<span class="mp-dot"></span>model <b>${esc(h.model)}</b>`;
  $("hero-ci").textContent = `95% CI [${f3(h.ci_lo)}, ${f3(h.ci_hi)}]  ·  precision ${h.precision.toFixed(2)} · recall ${h.recall.toFixed(2)}`;
  const tiles = [
    { label: "Cost per contract", value: money(h.cost), sub: `${h.n_test} held-out contracts` },
    { label: "Ungrounded citations", value: `${h.ungrounded} / ${h.ungrounded_of}`, sub: "every quote verified in source", good: true },
    { label: "With few-shot", value: f3(h.fewshot_f1), sub: "+" + (h.fewshot_f1 - h.f1).toFixed(3) + " held-out" },
    { label: "Hallucination rate", value: pct(h.hallucination), sub: "~0 to 5% on clause fields" },
  ];
  $("kpis").innerHTML = tiles.map((t) => `
    <div class="tile ${t.good ? "good" : ""}">
      <div class="tlabel">${t.label}</div>
      <div class="tvalue">${t.value}</div>
      <div class="tsub">${t.sub}</div>
    </div>`).join("");
}

/* ------------------------------------------------------------------ svg helpers */
const SVGNS = "http://www.w3.org/2000/svg";
function svg(w, h) { return `<svg viewBox="0 0 ${w} ${h}" role="img" preserveAspectRatio="xMidYMid meet">`; }
function line(x1, y1, x2, y2, cls) { return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" class="${cls}"/>`; }
function text(x, y, s, cls, anchor = "start") { return `<text x="${x}" y="${y}" class="${cls}" text-anchor="${anchor}">${esc(s)}</text>`; }

/* ------------------------------------------------------------------ per-field bars */
function renderFields(fields, avg) {
  const W = 820, rowH = 27, top = 34, bottom = 28, L = 176, R = 50;
  const H = top + fields.length * rowH + bottom;
  const plotW = W - L - R;
  const x = (v) => L + v * plotW;
  let s = svg(W, H);
  // gridlines + x ticks
  for (let v = 0; v <= 1.0001; v += 0.25) {
    s += line(x(v), top - 6, x(v), top + fields.length * rowH, "gridline");
    s += text(x(v), H - 10, v.toFixed(2), "tick", "middle");
  }
  // reference line (macro avg) — drawn BEFORE the bars/labels so values stay legible on top
  const ax = x(avg);
  s += line(ax, top - 12, ax, top + fields.length * rowH, "refline");
  s += text(ax, top - 16, `avg ${avg.toFixed(2)}`, "refline-label", "middle");
  // bars
  fields.forEach((f, i) => {
    const cy = top + i * rowH, barH = 15, by = cy + (rowH - barH) / 2;
    const name = f.name.length > 24 ? f.name.slice(0, 23) + "…" : f.name;
    const w = Math.max(x(f.f1) - L, 2);
    const tipHtml = `<b>${esc(f.name)}</b><br><span class="muted">F1</span> ${f3(f.f1)} · <span class="muted">P</span> ${f.precision.toFixed(2)} · <span class="muted">R</span> ${f.recall.toFixed(2)}<br><span class="muted">support</span> ${f.support}`;
    s += `<g data-tip="${esc(tipHtml)}">`;
    s += text(L - 12, by + barH / 2 + 4, name, "row-label", "end");
    s += `<rect x="${L}" y="${by}" width="${w}" height="${barH}" rx="4" class="bar"/>`;
    // a short surface-colored halo behind the value keeps it readable where it meets the avg line
    s += `<rect x="${L + w + 3}" y="${by + 1}" width="26" height="${barH - 2}" fill="${C.surface}"/>`;
    s += text(L + w + 7, by + barH / 2 + 4, f.f1.toFixed(2), "bar-label");
    s += `</g>`;
  });
  s += line(L, top + fields.length * rowH, W - R, top + fields.length * rowH, "baseline");
  s += "</svg>";
  $("chart-fields").innerHTML = s;
}

/* ------------------------------------------------------------------ cost / quality scatter */
function renderCost(curve) {
  const W = 820, H = 380, L = 58, R = 30, T = 24, B = 48;
  const plotW = W - L - R, plotH = H - T - B;
  const xd = [0, 0.088], yd = [0.60, 0.85];
  const X = (v) => L + ((v - xd[0]) / (xd[1] - xd[0])) * plotW;
  const Y = (v) => T + plotH - ((v - yd[0]) / (yd[1] - yd[0])) * plotH;
  let s = svg(W, H);
  // y grid + ticks
  for (let v = 0.60; v <= 0.8501; v += 0.05) {
    s += line(L, Y(v), W - R, Y(v), "gridline");
    s += text(L - 10, Y(v) + 4, v.toFixed(2), "tick", "end");
  }
  // x ticks
  for (let v = 0; v <= 0.08001; v += 0.02) {
    s += text(X(v), H - 24, "$" + v.toFixed(2), "tick", "middle");
  }
  s += text((L + W - R) / 2, H - 6, "cost per contract (USD)", "axis-label", "middle");
  const yc = T + plotH / 2;
  s += `<text transform="rotate(-90 18 ${yc})" x="18" y="${yc}" class="axis-label" text-anchor="middle">macro-F1 (dev)</text>`;
  s += line(L, T, L, T + plotH, "baseline");
  // points
  curve.forEach((p) => {
    const cx = X(p.cost), cy = Y(p.f1);
    const col = p.pick ? C.good : C.blue, r = p.pick ? 8 : 6.5;
    const tipHtml = `<b>${esc(p.model)}</b><br><span class="muted">F1</span> ${f3(p.f1)} · <span class="muted">cost</span> ${money(p.cost)}${p.pick ? "<br><b>the model we ship</b>" : ""}`;
    s += `<g data-tip="${esc(tipHtml)}">`;
    s += `<circle cx="${cx}" cy="${cy}" r="${r + 2}" class="dot-ring"/>`;
    s += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${col}"/>`;
    const labRight = p.cost < 0.055;
    const lx = labRight ? cx + 13 : cx - 13;
    const anchor = labRight ? "start" : "end";
    const lab = p.pick ? `${p.model}  ◂ ship this` : p.model;
    s += text(lx, cy - 7, lab, p.pick ? "bar-label" : "tick", anchor);
    s += `</g>`;
  });
  s += "</svg>";
  $("chart-cost").innerHTML = s;
}

/* ------------------------------------------------------------------ calibration grouped bars */
function renderCalibration(conf) {
  const bins = conf.bins;
  const W = 470, H = 300, L = 38, R = 14, T = 22, B = 46;
  const plotW = W - L - R, plotH = H - T - B;
  const Y = (v) => T + plotH - v * plotH;
  const groupW = plotW / bins.length, barW = Math.min(26, groupW / 2 - 6), gap = 4;
  let s = svg(W, H);
  for (let v = 0; v <= 1.0001; v += 0.25) {
    s += line(L, Y(v), W - R, Y(v), "gridline");
    s += text(L - 8, Y(v) + 4, v.toFixed(2), "tick", "end");
  }
  bins.forEach((b, i) => {
    const gx = L + i * groupW + groupW / 2;
    const x1 = gx - barW - gap / 2, x2 = gx + gap / 2;
    const bars = [
      { x: x1, v: b.mean_conf, col: C.blue, name: "stated confidence" },
      { x: x2, v: b.accuracy, col: C.orange, name: "actual accuracy" },
    ];
    bars.forEach((bar) => {
      const h = bar.v * plotH, y = Y(bar.v);
      const tipHtml = `<b>${b.label}</b> · ${b.n} preds<br><span class="muted">${bar.name}</span> ${pct(bar.v)}`;
      s += `<rect x="${bar.x}" y="${y}" width="${barW}" height="${Math.max(h, 1)}" rx="3" fill="${bar.col}" data-tip="${esc(tipHtml)}"/>`;
    });
    s += text(gx, H - 26, b.label, "tick", "middle");
    s += text(gx, H - 12, `n=${b.n}`, "tick", "middle");
  });
  s += line(L, T + plotH, W - R, T + plotH, "baseline");
  s += "</svg>";
  $("chart-calib").innerHTML =
    `<div class="legend"><span><i style="background:${C.blue}"></i>model's stated confidence</span>` +
    `<span><i style="background:${C.orange}"></i>actual accuracy</span></div>` + s;

  // coverage callouts
  $("coverage").innerHTML = conf.coverage.map((c) => `
    <div class="cov"><div class="big">${pct(c.pct)}</div><div class="lab">of fields auto-accepted at ${esc(c.target)}</div></div>`
  ).join("") +
    `<p class="note">Accept-all precision is ${pct(conf.accept_all_precision)}. Sorting by confidence turns that
     average into an operating point: auto-accept the confident majority, and route the rest to a human, for the cost
     of one extra output field.</p>`;
}

/* ------------------------------------------------------------------ explore */
const VERDICT = {
  correct: "✓ matches", correct_absent: "✓ agree (absent)",
  wrong_value: "≠ value", missed: "✗ missed", hallucinated: "✗ false +",
};

function fieldRow(f) {
  const tr = document.createElement("tr");
  if (!f.present && !f.gold_present) tr.className = "absent";

  const nameTd = document.createElement("td");
  nameTd.innerHTML = `<div class="fname">${esc(f.name)}</div><div class="ftype">${esc(f.type.replace(/_/g, " "))}</div>`;

  const valTd = document.createElement("td");
  valTd.className = "fval";
  if (!f.present) {
    valTd.innerHTML = `<span class="dash">absent</span>`;
  } else {
    const val = f.value != null ? esc(f.value) : "<em>present</em>";
    const quote = f.evidence_quote ? `<span class="quote">“${esc(f.evidence_quote)}”</span>` : "";
    valTd.innerHTML = `<div>${val}</div>${quote}`;
  }

  const confTd = document.createElement("td");
  if (!f.present) { confTd.innerHTML = `<span class="dash">·</span>`; }
  else {
    const p = Math.round(f.confidence * 100);
    const col = f.confidence >= 0.85 ? C.good : f.confidence >= 0.6 ? C.blue : "#fbb315";
    confTd.innerHTML = `<div class="conf"><div class="track"><div class="fill" style="width:${p}%;background:${col}"></div></div><span class="pct">${p}%</span></div>`;
  }

  const gTd = document.createElement("td");
  gTd.innerHTML = !f.present ? `<span class="dash">·</span>`
    : f.grounded ? `<span class="badge g">✓ grounded</span>` : `<span class="badge n">⚠ unverified</span>`;

  const vTd = document.createElement("td");
  const label = VERDICT[f.verdict] || f.verdict;
  let tipHtml = "";
  if (f.verdict === "wrong_value") tipHtml = `expert: <b>${esc(f.gold_value || "")}</b>`;
  else if (f.verdict === "missed") tipHtml = `expert label: <b>present</b>; model said absent`;
  else if (f.verdict === "hallucinated") tipHtml = `expert label: <b>absent</b>; model said present`;
  vTd.innerHTML = `<span class="badge ${f.verdict}" ${tipHtml ? `data-tip="${esc(tipHtml)}"` : ""}>${label}</span>`;

  tr.append(nameTd, valTd, confTd, gTd, vTd);
  return tr;
}

async function showSample(id, li) {
  document.querySelectorAll(".sample-list li").forEach((x) => x.classList.remove("active"));
  if (li) li.classList.add("active");
  const s = await fetch(`/api/samples/${encodeURIComponent(id)}`).then((r) => r.json());

  $("result").hidden = false;
  $("result-title").textContent = s.title;
  $("chip-present").textContent = `${s.n_present} / ${s.n_fields} present`;
  $("chip-grounded").textContent = `${s.n_grounded} / ${s.n_present} grounded`;
  $("chip-agree").textContent = `${s.n_correct} / ${s.n_fields} match expert`;
  $("chip-cost").textContent = `${money(s.cost_usd)} · ${s.model}`;

  const body = $("fields-body");
  body.innerHTML = "";
  [...s.fields].sort((a, b) => (b.present === a.present ? 0 : b.present ? 1 : -1)).forEach((f) => body.appendChild(fieldRow(f)));
  $("contract-text").textContent = s.text;
}

/* ------------------------------------------------------------------ init */
async function init() {
  const [dash, list] = await Promise.all([
    fetch("/api/dashboard").then((r) => r.json()),
    fetch("/api/samples").then((r) => r.json()),
  ]);

  renderHero(dash.headline);
  renderFields(dash.per_field, dash.headline.f1);
  renderCost(dash.cost_curve);
  renderCalibration(dash.confidence);

  $("source-note").textContent = list.source;
  $("foot-source").textContent = list.source;
  const ul = $("sample-list");
  list.samples.forEach((s, i) => {
    const li = document.createElement("li");
    li.innerHTML = `<div class="t">${esc(s.title)}</div>
      <div class="m"><span>${s.n_present} present</span><b>${s.n_correct}/${s.n_fields} match expert</b><span>${(s.char_count / 1000).toFixed(0)}k chars</span></div>`;
    li.addEventListener("click", () => showSample(s.contract_id, li));
    ul.appendChild(li);
    if (i === 0) showSample(s.contract_id, li);
  });
}

init();
