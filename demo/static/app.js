"use strict";

const $ = (id) => document.getElementById(id);

function confColor(c) {
  if (c >= 0.85) return "var(--good)";
  if (c >= 0.6) return "var(--accent)";
  return "var(--warn)";
}

function escapeHtml(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function fieldRow(f) {
  const tr = document.createElement("tr");
  if (!f.present) tr.className = "absent";

  // Field name + type
  const nameTd = document.createElement("td");
  nameTd.innerHTML = `<span class="fname">${escapeHtml(f.name)}</span> ` +
    `<span class="ftype">${escapeHtml(f.type.replace("_", " "))}</span>`;

  // Value (+ evidence quote)
  const valTd = document.createElement("td");
  valTd.className = "fval";
  if (!f.present) {
    valTd.innerHTML = `<span class="dash">absent</span>`;
  } else {
    const val = f.value != null ? escapeHtml(f.value) : "<em>present</em>";
    const quote = f.evidence_quote
      ? `<span class="quote">“${escapeHtml(f.evidence_quote)}”</span>` : "";
    valTd.innerHTML = `<div>${val}</div>${quote}`;
  }

  // Confidence
  const confTd = document.createElement("td");
  if (!f.present) {
    confTd.innerHTML = `<span class="dash">—</span>`;
  } else {
    const pct = Math.round(f.confidence * 100);
    confTd.innerHTML =
      `<div class="conf"><div class="track"><div class="fill" style="width:${pct}%;background:${confColor(f.confidence)}"></div></div>` +
      `<span class="pct">${pct}%</span></div>`;
  }

  // Grounded
  const gTd = document.createElement("td");
  if (!f.present) {
    gTd.innerHTML = `<span class="dash">—</span>`;
  } else if (f.grounded) {
    gTd.innerHTML = `<span class="badge g">✓ grounded</span>`;
  } else {
    gTd.innerHTML = `<span class="badge n">⚠ unverified</span>`;
  }

  tr.append(nameTd, valTd, confTd, gTd);
  return tr;
}

async function showSample(id, li) {
  document.querySelectorAll(".sample-list li").forEach((x) => x.classList.remove("active"));
  if (li) li.classList.add("active");

  const s = await fetch(`/api/samples/${encodeURIComponent(id)}`).then((r) => r.json());

  $("empty").hidden = true;
  $("result").hidden = false;
  $("result-title").textContent = s.title;
  $("chip-present").textContent = `${s.n_present} / ${s.n_fields} fields present`;
  $("chip-grounded").textContent = `${s.n_grounded} / ${s.n_present} grounded`;
  $("chip-cost").textContent = `$${s.cost_usd.toFixed(4)} · ${s.model}`;

  const body = $("fields-body");
  body.innerHTML = "";
  // present first, then absent
  const ordered = [...s.fields].sort((a, b) => (b.present === a.present ? 0 : b.present ? 1 : -1));
  ordered.forEach((f) => body.appendChild(fieldRow(f)));

  $("contract-text").textContent = s.text;
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function init() {
  const data = await fetch("/api/samples").then((r) => r.json());
  $("model-name").textContent = data.model;
  $("source-note").textContent = data.source;
  $("foot-source").textContent = data.source.split("—")[0].trim();

  const list = $("sample-list");
  data.samples.forEach((s, i) => {
    const li = document.createElement("li");
    li.innerHTML = `<div class="t">${escapeHtml(s.title)}</div>` +
      `<div class="m">${s.n_present} fields · ${s.n_grounded} grounded · ${(s.char_count / 1000).toFixed(0)}k chars</div>`;
    li.addEventListener("click", () => showSample(s.contract_id, li));
    list.appendChild(li);
    if (i === 0) showSample(s.contract_id, li);
  });
}

init();
