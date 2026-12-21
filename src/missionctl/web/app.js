// Mission Control status page. Plain JavaScript, no library, no network beyond this board.
// Live updates come from Server-Sent Events (/api/events); if they fail the page polls /api/state.
"use strict";

const STATES = ["queued", "running", "passed", "failed", "timed_out", "error"];
const FINAL = ["passed", "failed", "timed_out", "error"];
const ACTIVE = ["queued", "running"];
const LABEL = { queued: "queued", running: "running", passed: "passed", failed: "failed",
  timed_out: "timed out", error: "error", hang: "hangs", none: "not run" };
const S = { envs: [], runs: {}, baseline: null, current: null, history: [], selected: new Set(),
  logRun: null, logOffset: 0, logWhy: false, maxDelay: 0, lastDelay: null,
  whyOpen: new Set(), whyAll: false, skew: 0 };
const $ = (id) => document.getElementById(id);

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function evidenceHtml(ev) {
  if (!ev || !ev.text) return "";
  return `<br><code>${esc(ev.file || ev.source)}${ev.line ? ":" + esc(ev.line) : ""}</code> <code>${esc(ev.text)}</code>`;
}
function chip(state) { const s = state || "none"; return `<span class="chip ${esc(s)}">${esc(LABEL[s] || s)}</span>`; }
function key(r) { return `${r.env}/${r.label}`; }
async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || r.statusText);
  return data;
}

// ------------------------------------------------------------------ time
// Times are on the board's clock, not the browser's: the page may be open on another machine.
function now() { return Date.now() / 1000 + S.skew; }
function fmtSecs(s, live) {
  if (!(s >= 0)) return "";
  if (s >= 60) { const m = Math.floor(s / 60); return `${m} min ${String(Math.floor(s - 60 * m)).padStart(2, "0")} s`; }
  return s.toFixed(live || s >= 10 ? 1 : 2) + " s";
}
function clock(t) { return t ? new Date(t * 1000).toLocaleTimeString() : ""; }
// seconds a run has been running (live) or ran (finished); null if it never started
function runTime(r) {
  if (!r || !r.t_start) return null;
  if (r.t_exit) return Math.max(0, r.t_exit - r.t_start);
  return r.state === "running" ? Math.max(0, now() - r.t_start) : null;
}
function waitTime(r) { return Math.max(0, (r.t_start || now()) - r.t_queued); }
function timeoutOf(r) { const e = S.envs.find((x) => x.name === r.env); return e ? Number(e.timeout_s) || 0 : 0; }
function usedPct(r) { const t = timeoutOf(r); return t ? Math.min(100, (100 * (runTime(r) || 0)) / t) : 0; }
function batchRuns(id) { return Object.values(S.runs).filter((r) => r.batch === id); }
function batchTime(id) {
  const br = batchRuns(id);
  if (!br.length) return null;
  const t0 = Math.min(...br.map((r) => r.t_queued));
  const done = br.every((r) => FINAL.includes(r.state));
  const t1 = done ? Math.max(...br.map((r) => r.t_done || r.t_exit || t0)) : now();
  return { done, secs: Math.max(0, t1 - t0) };
}
function timeCell(r) {
  if (!r) return "";
  if (r.state === "queued") return `<span class="muted" data-live="wait:${esc(r.id)}" title="waiting in the queue">wait ${fmtSecs(waitTime(r), true)}</span>`;
  const t = runTime(r);
  if (t == null) return "";
  if (r.state === "running") {
    const lim = timeoutOf(r);
    return `<span data-live="run:${esc(r.id)}" title="running since ${esc(clock(r.t_start))}${lim ? `; killed and shown as timed out after ${lim} s` : ""}">${fmtSecs(t, true)}</span>` +
      (lim ? `<span class="tbar" title="share of the ${lim} s timeout used"><i data-live="bar:${esc(r.id)}" class="${usedPct(r) >= 80 ? "late" : ""}" style="width:${usedPct(r)}%"></i></span>` : "");
  }
  return `<span title="started ${esc(clock(r.t_start))}, waited ${fmtSecs(waitTime(r))} in the queue">${fmtSecs(t)}</span>`;
}
// running clocks are updated in place, 4 times a second, without redrawing the tables
function tick() {
  document.querySelectorAll("[data-live]").forEach((el) => {
    const [kind, id] = el.dataset.live.split(":");
    if (kind === "batch") { const b = batchTime(id); if (b && !b.done) el.textContent = `elapsed ${fmtSecs(b.secs, true)}`; return; }
    const r = S.runs[id];
    if (!r) return;
    if (kind === "wait" && r.state === "queued") el.textContent = `wait ${fmtSecs(waitTime(r), true)}`;
    if (kind === "run" && r.state === "running") el.textContent = fmtSecs(runTime(r), true);
    if (kind === "bar" && r.state === "running") { const p = usedPct(r); el.style.width = p + "%"; el.classList.toggle("late", p >= 80); }
  });
  if (Object.values(S.runs).some((r) => r.state === "running")) renderTiming(latestByKey());
}

// The run each row shows: the newest run of the test; while the newest batch still has a seed of
// that test running, the running one (so the row shows its clock, not a later seed that is queued).
function newerRun(a, b) {
  if (a.batch !== b.batch) return a.batch > b.batch;
  if ((a.state === "running") !== (b.state === "running")) return a.state === "running";
  return a.id > b.id;
}
function latestByKey() {
  const m = {};
  for (const r of Object.values(S.runs)) {
    if (r.kind === "build") continue;
    const k = key(r);
    if (!m[k] || newerRun(r, m[k])) m[k] = r;
  }
  return m;
}
// ids of the runs of each test that are still queued or running (queued first: they are cancelled first)
function activeByKey() {
  const m = {};
  for (const r of Object.values(S.runs)) {
    if (r.kind === "build" || !ACTIVE.includes(r.state)) continue;
    (m[key(r)] = m[key(r)] || []).push(r);
  }
  for (const k of Object.keys(m)) m[k] = m[k].sort((a, b) => (a.state === "queued" ? 0 : 1) - (b.state === "queued" ? 0 : 1)).map((r) => r.id);
  return m;
}

// ------------------------------------------------------------------ rendering
let pending = false;
function render() {
  if (pending) return;
  pending = true;
  requestAnimationFrame(() => { pending = false; renderAll(); });
}

function renderAll() {
  const latest = latestByKey();
  renderSummary(latest);
  renderEnvs(latest);
  renderTiming(latest);
  renderJobs();
  renderHistory();
}

function renderSummary(latest) {
  // counts over the latest run of every test; the batch line shows the batch in progress
  const cur = S.current;
  const runs = Object.values(latest);
  const c = Object.fromEntries(STATES.map((s) => [s, 0]));
  runs.forEach((r) => { c[r.state] = (c[r.state] || 0) + 1; });
  $("counters").innerHTML = STATES.map((s) => `<div class="counter ${s}"><b>${c[s]}</b><span>${LABEL[s]}</span></div>`).join("");
  const done = c.passed + c.failed + c.timed_out + c.error;
  const total = runs.length || 1;
  $("bar").innerHTML = ["passed", "failed", "timed_out", "error", "running"].map((s) =>
    `<i style="width:${(100 * c[s]) / total}%;background:var(--${s})" title="${LABEL[s]}: ${c[s]}"></i>`).join("");
  const rate = done ? (100 * c.passed) / done : null;
  $("rate-label").textContent = done ? `pass rate ${rate.toFixed(0)} % (${c.passed} of ${done} finished${runs.length > done ? `, ${runs.length - done} to go` : ""})` : "pass rate —";
  // trend against the last finished full regression
  const b = S.baseline;
  if (b && done) {
    const bd = b.counts.passed + b.counts.failed + b.counts.timed_out + b.counts.error;
    const brate = bd ? (100 * b.counts.passed) / bd : 0;
    const d = rate - brate;
    let newFail = 0, fixed = 0;
    runs.forEach((r) => {
      const was = b.results[`${r.env}/${r.label}@${r.seed == null ? "-" : r.seed}`];
      if (!was || !FINAL.includes(r.state)) return;
      if (was === "passed" && r.state !== "passed") newFail++;
      if (was !== "passed" && r.state === "passed") fixed++;
    });
    $("trend").textContent = `vs baseline ${b.batch}: ${brate.toFixed(0)} % (${d >= 0 ? "+" : ""}${d.toFixed(0)} pt) · ${newFail} new failure(s) · ${fixed} fixed`;
  } else {
    $("trend").textContent = b ? `baseline ${b.batch}` : "no baseline yet (finish one Run all)";
  }
  if (cur) {
    const br = batchRuns(cur.id).filter((r) => r.kind !== "build");
    const bdone = br.filter((r) => FINAL.includes(r.state)).length;
    const bt = batchTime(cur.id);
    $("batch-info").innerHTML = `batch ${esc(cur.id)}${cur.label ? " (" + esc(cur.label) + ")" : ""}: ${bdone} of ${br.length} finished` +
      (bt ? ` · <span data-live="batch:${esc(cur.id)}">${bt.done ? "took" : "elapsed"} ${fmtSecs(bt.secs, !bt.done)}</span>` : "");
  } else $("batch-info").textContent = "";
}

function envTags(e) {
  const t = [];
  t.push(`<span class="tag">${esc(e.kind)}</span>`);
  if (e.kind === "tests") t.push(`<span class="tag">${e.seeds_supported ? `seeds ${esc(e.default_seeds.join(","))}${e.seeds_effective ? "" : " (no effect)"}` : "no seeds"}</span>`);
  t.push(`<span class="tag">timeout ${esc(e.timeout_s)} s</span>`);
  for (const [tool, ok] of Object.entries(e.tools || {})) if (!ok) t.push(`<span class="tag bad">${esc(tool)} missing</span>`);
  (e.artifacts || []).forEach((a, i) => t.push(`<button class="mini" data-art="${esc(e.name)}|${i}">${esc(a)}</button>`));
  if (e.kind === "tests") t.push(`<button class="mini" data-add="${esc(e.name)}" title="add a test to ${esc(e.name)}">+ add a test</button>`);
  return t.join("");
}

// The explanation of a verdict is shown only when asked for: "why?" on the row, or "show why" for all rows.
function whyCell(k, r, prog) {
  if (!r) return "";
  if (!FINAL.includes(r.state)) return prog ? esc(`${prog.name} ${prog.i}/${prog.n}`) : "";
  if (!S.whyAll && !S.whyOpen.has(k)) return `<button class="mini" data-why="${esc(k)}" aria-expanded="false" title="show why the board says ${esc(LABEL[r.state] || r.state)}">why?</button>`;
  return `<div class="why">${esc(r.reason)}` +
    evidenceHtml(r.evidence) +
    (r.baseline && r.baseline.state !== r.state ? `<br><span class="muted">runner alone says: ${esc(LABEL[r.baseline.state] || r.baseline.state)}</span>` : "") +
    (S.whyAll ? "" : `<br><button class="mini" data-why="${esc(k)}" aria-expanded="true">hide</button>`) + `</div>`;
}

function renderEnvs(latest) {
  const host = $("envs");
  const active = activeByKey();
  const html = S.envs.map((e) => {
    const names = e.kind === "job" ? [e.name] : e.tests.concat(e.custom.map((c) => c.name));
    const customSet = new Set(e.custom.map((c) => c.name));
    const rows = names.map((n) => {
      const r = latest[`${e.name}/${n}`];
      const k = `${e.name}/${n}`;
      const base = S.baseline && r ? S.baseline.results[`${e.name}/${n}@${r.seed == null ? "-" : r.seed}`] : null;
      const prog = r && r.progress && r.progress.stages && r.progress.stages.length ? r.progress.stages[r.progress.stages.length - 1] : null;
      const busy = active[k] && active[k].length;
      return `<tr class="${customSet.has(n) ? "custom" : ""}">
        <td><input type="checkbox" data-sel="${esc(k)}" ${S.selected.has(k) ? "checked" : ""} aria-label="select ${esc(n)}"></td>
        <td class="name">${esc(n)}</td>
        <td>${chip(r ? r.state : null)}</td>
        <td class="num">${r && r.seed != null ? esc(r.seed) : ""}</td>
        <td class="num">${timeCell(r)}</td>
        <td class="reason">${whyCell(k, r, prog)}</td>
        <td>${base ? chip(base) : ""}</td>
        <td class="num">${busy
          ? `<button class="mini danger" data-stop="${esc(k)}" title="stop this test" aria-label="stop ${esc(n)}">■ stop</button>`
          : `<button class="mini" data-run="${esc(k)}" title="run this test" aria-label="run ${esc(n)}">▶</button>`} ${r ? `<button class="mini" data-log="${esc(r.id)}" title="log">log</button>` : ""}${customSet.has(n) ? ` <button class="mini" data-del="${esc(k)}" title="remove added test">✕</button>` : ""}</td>
      </tr>`;
    }).join("");
    return `<section class="env">
      <div class="env-head"><div><h3>${esc(e.name)}</h3><p>${esc(e.description)}</p><p class="small">${esc(e.manifest)}</p></div>
      <div class="tags">${envTags(e)}</div></div>
      <table><colgroup><col class="c-sel"><col class="c-name"><col class="c-state"><col class="c-seed"><col class="c-time"><col><col class="c-base"><col class="c-act"></colgroup><thead><tr><th></th><th>test</th><th>state</th><th>seed</th><th>time</th><th>why</th><th>baseline</th><th></th></tr></thead>
      <tbody>${rows}</tbody></table></section>`;
  }).join("");
  host.innerHTML = html || `<p class="muted">No valid manifest. See the validator panel.</p>`;
}

// Run time of the latest run of every test: running ones first, then the slowest.
function renderTiming(latest) {
  const rows = Object.values(latest).filter((r) => runTime(r) != null);
  if (!rows.length) { $("timing").innerHTML = `<p class="muted small">How long each test ran appears here once a test has started.</p>`; return; }
  rows.sort((a, b) => (b.state === "running") - (a.state === "running") || runTime(b) - runTime(a));
  const total = rows.reduce((s, r) => s + runTime(r), 0);
  const top = rows.slice(0, 6);
  const max = Math.max(...top.map(runTime), 0.001);
  $("timing").innerHTML = top.map((r) => {
    const lim = timeoutOf(r);
    return `<div class="trow" title="${esc(key(r))}${lim ? `: timeout ${lim} s` : ""}"><span class="tname">${esc(key(r))}${r.seed != null ? "@" + esc(r.seed) : ""}</span>
      <span class="track"><i style="width:${(100 * runTime(r)) / max}%;background:var(--${esc(r.state)})"></i></span>
      <span class="num">${fmtSecs(runTime(r), r.state === "running")}</span></div>`;
  }).join("") + `<p class="muted small">${rows.length} test(s) timed, ${fmtSecs(total)} of run time in all${rows.length > top.length ? `; the ${top.length} longest are shown` : ""}.</p>`;
}

function renderJobs() {
  const jobs = Object.values(S.runs).filter((r) => r.progress && r.progress.events).sort((a, b) => (a.id < b.id ? 1 : -1)).slice(0, 4);
  if (!jobs.length) return;
  $("jobs").innerHTML = jobs.map((r) => {
    const p = r.progress;
    const stages = p.stages.map((s) => `<div class="stage"><span>${esc(s.name)}</span>
      <span class="track"><span class="fill" style="width:${(100 * s.i) / s.n}%"></span></span><span>${s.i}/${s.n}</span>
      <span class="item">${esc(s.item)} ${Object.entries(s.metrics || {}).map(([k, v]) => `${esc(k)}=${esc(v)}`).join(" ")}</span></div>`).join("");
    return `<div class="job"><div class="job-head"><span>${esc(r.env)}/${esc(r.label)} · ${esc(r.id)}</span>${chip(r.state)}</div>${stages}
      <div class="muted small">${p.events} events, ${p.bytes} bytes${p.bad_events ? `, <b>${p.bad_events} malformed</b> (${esc(p.last_bad)})` : ""}</div></div>`;
  }).join("");
}

function renderHistory() {
  const h = S.history.slice(-8).reverse();
  $("history").innerHTML = h.length ? h.map((b) => {
    const c = b.counts; const n = c.passed + c.failed + c.timed_out + c.error || 1;
    return `<div class="hrow"><span class="num">${esc(b.batch)}</span><span class="muted">${esc(b.label)}</span>
      <span class="bar">${["passed", "failed", "timed_out", "error"].map((s) => `<i style="width:${(100 * c[s]) / n}%;background:var(--${s})"></i>`).join("")}</span>
      <span class="num">${Math.round((100 * c.passed) / n)}%</span>
      <span class="num muted" title="how long the batch took">${b.t_end && b.t_start ? fmtSecs(b.t_end - b.t_start) : ""}</span></div>`;
  }).join("") : `<p class="muted small">Finished batches appear here; the last full "Run all" is the baseline.</p>`;
}

// ------------------------------------------------------------------ log viewer
let logTimer = null;
function openLog(id) {
  S.logRun = id; S.logOffset = 0; S.logWhy = S.whyAll; $("log").textContent = "";
  showVerdict();
  pollLog();
}
function showVerdict() {
  const r = S.runs[S.logRun]; const box = $("log-verdict"); const btn = $("log-why");
  const t = r ? runTime(r) : null;
  $("log-title").textContent = r
    ? `${r.env}/${r.label}${r.seed != null ? "@" + r.seed : ""} · ${r.id} · ${LABEL[r.state] || r.state}${t != null && FINAL.includes(r.state) ? " in " + fmtSecs(t) : ""}`
    : (S.logRun || "pick a test's log");
  const final = !!r && FINAL.includes(r.state);
  btn.classList.toggle("hidden", !final);
  btn.textContent = S.logWhy ? "hide why" : "why?";
  btn.setAttribute("aria-expanded", String(S.logWhy));
  if (!final || !S.logWhy) { box.classList.add("hidden"); return; }
  box.classList.remove("hidden");
  box.style.borderLeftColor = `var(--${r.state})`;
  box.innerHTML = `${chip(r.state)} ${esc(r.reason)}${evidenceHtml(r.evidence)}` +
    (r.baseline ? `<br><span class="muted">the runner alone would say: ${esc(LABEL[r.baseline.state] || r.baseline.state)} (${esc(r.baseline.says)})</span>` : "");
}
async function pollLog() {
  clearTimeout(logTimer);
  const id = S.logRun; if (!id) return;
  try {
    const d = await api(`/api/log?run=${encodeURIComponent(id)}&offset=${S.logOffset}`);
    if (id !== S.logRun) return;
    if (d.text) {
      const el = $("log"); const atEnd = el.scrollTop + el.clientHeight >= el.scrollHeight - 20;
      el.textContent += d.text; S.logOffset = d.offset;
      if (atEnd) el.scrollTop = el.scrollHeight;
    }
    if (!d.done || d.text) logTimer = setTimeout(pollLog, d.done ? 50 : 400);
  } catch (e) { logTimer = setTimeout(pollLog, 1500); }
}

// ------------------------------------------------------------------ data
function applyRun(r) {
  const old = S.runs[r.id];
  if (old && old.rev > r.rev) return;
  S.runs[r.id] = r;
  // update delay: only for a run this page saw running or queued (not for old runs loaded with the page)
  if (FINAL.includes(r.state) && r.t_exit && old && !FINAL.includes(old.state)) {
    const d = Date.now() / 1000 - r.t_exit;
    if (d >= 0 && d < 3600) {
      S.lastDelay = d; S.maxDelay = Math.max(S.maxDelay, d);
      $("delay").textContent = `update delay ${d.toFixed(2)} s (max ${S.maxDelay.toFixed(2)} s)`;
    }
  }
  if (!S.current || r.batch > S.current.id) {
    S.current = { id: r.batch, label: "", done: false };
    refreshSoon();  // a new batch started: fetch its label and the baseline it is compared with
  }
  if (r.id === S.logRun) { showVerdict(); pollLog(); }
}
let refreshTimer = null;
function refreshSoon() {
  if (refreshTimer) return;
  refreshTimer = setTimeout(() => { refreshTimer = null; loadState().catch(() => {}); }, 200);
}

async function loadState() {
  const t0 = Date.now() / 1000;
  const st = await api("/api/state");
  if (st.t) S.skew = st.t - (t0 + Date.now() / 1000) / 2;  // board clock minus this browser's clock
  S.envs = st.envs; S.baseline = st.baseline; S.current = st.current_batch; S.history = st.history;
  st.runs.forEach(applyRun);
  const newest = Object.values(S.runs).reduce((m, r) => (r.batch > m ? r.batch : m), "");
  if (newest && (!S.current || newest > S.current.id)) S.current = { id: newest, label: "", done: false };
  $("validator").textContent = st.validator + (st.invalid.length ? "" : "");
  fillForm();
  render();
}

function fillForm() {
  const envSel = $("f-env"); const cur = envSel.value;
  const testEnvs = S.envs.filter((e) => e.kind === "tests");
  envSel.innerHTML = testEnvs.map((e) => `<option>${esc(e.name)}</option>`).join("");
  if (cur && testEnvs.some((e) => e.name === cur)) envSel.value = cur;
  fillBase();
}
function fillBase() {
  const e = S.envs.find((x) => x.name === $("f-env").value);
  const cur = $("f-base").value;
  $("f-base").innerHTML = e ? e.tests.map((t) => `<option>${esc(t)}</option>`).join("") : "";
  if (cur && e && e.tests.includes(cur)) $("f-base").value = cur;
  $("f-seeds").disabled = !(e && e.seeds_supported);
  $("f-seeds").placeholder = e && e.seeds_supported ? "1, 5, 42" : "this environment takes no seed";
  $("f-plus").disabled = !(e && e.plusargs);
  $("f-plus").placeholder = e && e.plusargs ? "+VERBOSE=1" : "this runner cannot pass plusargs";
}

// ------------------------------------------------------------------ live connection
let es = null, pollTimer = null;
function connect() {
  es = new EventSource("/api/events");
  es.onopen = () => { $("conn").className = "conn-dot on"; $("conn").textContent = "live"; clearInterval(pollTimer); pollTimer = null; loadState().catch(() => {}); };
  es.onerror = () => {
    $("conn").className = "conn-dot off"; $("conn").textContent = "reconnecting… (polling)";
    if (!pollTimer) pollTimer = setInterval(() => loadState().catch(() => {}), 1000);
  };
  es.addEventListener("run", (m) => { applyRun(JSON.parse(m.data).run); render(); });
  es.addEventListener("progress", (m) => {
    const d = JSON.parse(m.data); const r = S.runs[d.run];
    if (r) { r.progress = d.progress; render(); }
  });
  es.addEventListener("batch", () => loadState().catch(() => {}));
  es.addEventListener("envs", () => loadState().catch(() => {}));
}

// ------------------------------------------------------------------ actions
function seedsOverride() {
  const v = $("seeds").value.trim();
  return v ? v.split(/[\s,]+/).filter(Boolean).map(Number) : undefined;
}
function itemFor(k) {
  const [env, ...rest] = k.split("/"); const test = rest.join("/");
  const e = S.envs.find((x) => x.name === env);
  const it = { env, test };
  const s = seedsOverride(); if (s && e && e.seeds_supported) it.seeds = s;
  return it;
}
async function act(fn) { try { await fn(); } catch (e) { alert(e.message); } }

// Stop one test: cancel its queued runs, then kill its running ones (every seed of that test).
async function stopTest(k) {
  const ids = activeByKey()[k] || [];
  for (const id of ids) await api("/api/stop", { run: id });
}
function openAdd(env) {
  fillForm();
  if (env) { $("f-env").value = env; fillBase(); }
  const msg = $("f-msg"); msg.className = "small"; msg.textContent = "";
  $("add-dialog").showModal();
  $("f-name").focus();
}

document.addEventListener("click", (ev) => {
  const t = ev.target.closest("button"); if (!t) return;
  if (t.dataset.run) act(() => api("/api/run", { items: [itemFor(t.dataset.run)], label: "single" }));
  if (t.dataset.stop) act(() => stopTest(t.dataset.stop));
  if (t.dataset.why) { const k = t.dataset.why; S.whyOpen.has(k) ? S.whyOpen.delete(k) : S.whyOpen.add(k); render(); }
  if (t.dataset.add) openAdd(t.dataset.add);
  if (t.dataset.log) openLog(t.dataset.log);
  if (t.dataset.del) { const [env, name] = t.dataset.del.split("/"); act(() => api("/api/tests/delete", { env, name })); }
  if (t.dataset.art) {
    const [env, i] = t.dataset.art.split("|");
    act(async () => {
      const a = await api(`/api/artifact?env=${encodeURIComponent(env)}&i=${i}`);
      $("art-title").textContent = `${env}: ${a.label} (${a.path})`;
      $("art-body").innerHTML = a.error ? esc(a.error) : `<table>${a.rows.map((r, j) => `<tr>${r.map((c) => (j ? `<td>${esc(c)}</td>` : `<th>${esc(c)}</th>`)).join("")}</tr>`).join("")}</table>`;
      $("art-dialog").showModal();
    });
  }
});
document.addEventListener("change", (ev) => {
  const k = ev.target.dataset && ev.target.dataset.sel;
  if (k) { ev.target.checked ? S.selected.add(k) : S.selected.delete(k); }
});
$("run-all").onclick = () => act(() => api("/api/run", { all: true }));
$("run-sel").onclick = () => act(() => {
  if (!S.selected.size) throw new Error("Tick one or more tests first.");
  return api("/api/run", { items: [...S.selected].map(itemFor), label: "selection" });
});
$("stop-all").onclick = () => act(() => api("/api/stop", { all: true }));
$("reload").onclick = () => act(async () => { await api("/api/reload", {}); await loadState(); });
$("why-all").onchange = (ev) => { S.whyAll = ev.target.checked; if (S.logRun) { S.logWhy = S.whyAll; showVerdict(); } render(); };
$("log-why").onclick = () => { S.logWhy = !S.logWhy; showVerdict(); };
$("add-open").onclick = () => openAdd();
$("add-cancel").onclick = () => $("add-dialog").close();
$("f-env").onchange = fillBase;

async function addTest(andRun) {
  const msg = $("f-msg"); msg.className = "small"; msg.textContent = "";
  const body = { env: $("f-env").value, base: $("f-base").value, name: $("f-name").value.trim(),
    seeds: $("f-seeds").disabled ? "" : $("f-seeds").value, plusargs: $("f-plus").disabled ? "" : $("f-plus").value };
  try {
    await api("/api/tests", body);
    if (andRun) await api("/api/run", { items: [{ env: body.env, test: body.name }], label: "single" });
    $("f-name").value = ""; $("f-seeds").value = ""; $("f-plus").value = "";
    $("add-dialog").close();
  } catch (e) { msg.className = "small err"; msg.textContent = e.message; }
}
$("add-form").onsubmit = (ev) => { ev.preventDefault(); addTest(false); };
$("f-addrun").onclick = () => { if ($("add-form").reportValidity()) addTest(true); };

setInterval(tick, 250); // running clocks
connect();
