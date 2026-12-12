// OpsPilot dashboard. Plain JS, no build step.
// Everything from the server is rendered with textContent: inbound emails are untrusted.

const ROUTE_COLORS = { support: "#2c4f86", invoices: "#9a5b00", leads: "#1f5c4a", other: "#6b6d66" };
const RECORD_TABLES = ["tickets", "ticket_replies", "orders", "refunds", "invoices", "payments",
  "leads", "outbox", "tasks", "audit_log"];
const state = { view: "inbox", selectedRun: null, recordTable: "tickets", scenarios: [] };

// ---- helpers --------------------------------------------------------------------
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style") el.style.cssText = v;
    else el.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
  return res.json();
}

const money = (v, digits = 4) => `$${Number(v || 0).toFixed(digits)}`;
const ms = (v) => (v == null ? "–" : v < 1000 ? `${v} ms` : `${(v / 1000).toFixed(1)} s`);
const ago = (iso) => {
  if (!iso) return "";
  const date = new Date(iso.endsWith("Z") ? iso : iso.replace(" ", "T") + "Z");
  const s = Math.max(0, (Date.now() - date) / 1000);
  if (s < 60) return `${Math.round(s)}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  return date.toLocaleString();
};
const parse = (text) => { try { return JSON.parse(text); } catch { return text; } };
const pretty = (v) => (typeof v === "string" ? v : JSON.stringify(v, null, 2));
const pill = (status) => h("span", { class: `pill ${status} ${["running", "routing", "working", "queued"].includes(status) ? "pulse" : ""}` }, status);

function kv(obj) {
  return h("dl", { class: "kv" }, Object.entries(obj || {}).flatMap(([k, v]) => [
    h("dt", {}, k), h("dd", {}, typeof v === "object" && v !== null ? JSON.stringify(v) : String(v)),
  ]));
}

function table(rows, columns, onClick, selectedId) {
  if (!rows.length) return h("p", { class: "empty" }, "Nothing here yet.");
  columns = columns || Object.keys(rows[0]);
  return h("div", { class: "scroll" }, h("table", {},
    h("thead", {}, h("tr", {}, columns.map((c) => h("th", { class: c.num ? "num" : "" }, c.label || c.key || c)))),
    h("tbody", {}, rows.map((row) => h("tr", {
      class: onClick ? `clickable ${row.id === selectedId ? "selected" : ""}` : "",
      onclick: onClick ? () => onClick(row) : null,
    }, columns.map((c) => {
      const key = c.key || c;
      const value = c.render ? c.render(row) : row[key];
      return h("td", { class: c.num ? "num" : "", title: typeof value === "string" ? value : null }, value ?? "");
    })))),
  ));
}

// ---- KPIs -----------------------------------------------------------------------
async function loadKpis() {
  const m = await api("/api/metrics");
  const items = [
    ["Messages handled", m.inbound, `${m.completed} agent runs completed`],
    ["Touchless rate", `${Math.round(m.touchless_rate * 100)}%`, "no approval or hand-off needed"],
    ["Hours saved", m.hours_saved, "vs. doing it by hand"],
    ["Cost per message", money(m.cost_per_message), `${money(m.cost_usd, 2)} total`],
    ["Pending approvals", m.pending_approvals, "waiting for a person"],
    ["Median run time", ms(m.median_ms), `${m.failed} failed`],
  ];
  document.getElementById("kpis").replaceChildren(...items.map(([label, value, note]) =>
    h("div", { class: "kpi" }, h("div", { class: "label" }, label), h("div", { class: "value" }, value),
      h("div", { class: "note" }, note))));
  const badge = document.getElementById("approval-count");
  badge.textContent = m.pending_approvals;
  badge.classList.toggle("zero", !m.pending_approvals);
}

// ---- Inbox ----------------------------------------------------------------------
async function loadScenarios() {
  state.scenarios = await api("/api/scenarios");
  const form = document.getElementById("compose");
  document.getElementById("scenarios").replaceChildren(...state.scenarios.map((s) => {
    const route = s.id.split("-")[0];
    const color = ROUTE_COLORS[{ invoice: "invoices", lead: "leads" }[route] || route] || ROUTE_COLORS.other;
    return h("button", {
      class: "chip", type: "button", title: s.subject,
      onclick: () => { form.sender.value = s.sender; form.subject.value = s.subject; form.body.value = s.body; },
    }, h("span", { class: "dot", style: `background:${color}` }), s.title);
  }));
}

async function loadInbox() {
  const rows = await api("/api/inbound");
  const list = document.getElementById("inbox");
  if (!rows.length) {
    list.replaceChildren(h("li", { class: "empty" }, "No messages yet. Send one from the left."));
    return;
  }
  list.replaceChildren(...rows.map((m) => h("li", {},
    h("div", { class: "subj" }, m.subject || "(no subject)"),
    h("div", { class: "meta" }, `${m.sender} · ${ago(m.created_at)}`, m.error ? ` · ${m.error}` : ""),
    h("div", { class: "right" },
      pill(m.status),
      h("span", { class: "route" }, m.route || "routing…"),
      (m.run_id || m.router_run_id)
        ? h("button", { class: "link", onclick: () => openRun(m.run_id || m.router_run_id) }, "trace →")
        : null),
  )));
}

document.getElementById("compose").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  await api("/api/inbound", { method: "POST", body: {
    sender: form.sender.value, subject: form.subject.value, body: form.body.value,
  } });
  form.reset();
  refresh();
});

// ---- Approvals ------------------------------------------------------------------
async function loadApprovals() {
  const rows = await api("/api/approvals");
  const pending = rows.filter((a) => a.status === "pending");
  const done = rows.filter((a) => a.status !== "pending");
  document.getElementById("approvals-pending").replaceChildren(...(pending.length ? pending.map((a) =>
    h("div", { class: "approval" },
      h("div", { class: "head" },
        h("span", { class: "tool" }, `${a.agent} → ${a.tool}`),
        h("button", { class: "link", onclick: () => openRun(a.run_id) }, `run #${a.run_id}`)),
      h("div", { class: "reason" }, a.reason),
      kv(a.args),
      h("div", { class: "actions" },
        h("button", { class: "primary", onclick: () => decide(a.id, "approve") }, "Approve and run"),
        h("button", { class: "ghost", onclick: () => decide(a.id, "reject") }, "Reject")),
    )) : [h("p", { class: "empty" }, "Nothing waiting. Agents will queue risky actions here.")]));
  document.getElementById("approvals-done").replaceChildren(table(done, [
    "id", "agent", "tool", { key: "status", render: (r) => pill(r.status) }, "decided_by",
    { key: "result", render: (r) => r.result || r.note || "" }, { key: "decided_at", render: (r) => ago(r.decided_at) },
  ]));
}

async function decide(id, action) {
  const note = action === "reject" ? prompt("Reason for rejecting (optional)") ?? "" : "";
  try {
    await api(`/api/approvals/${id}/${action}`, { method: "POST", body: { reviewer: "ops.lead", note } });
  } catch (err) {
    alert(err.message);
  }
  refresh();
}

// ---- Runs and traces ------------------------------------------------------------
async function loadRuns() {
  const rows = await api("/api/runs");
  document.getElementById("runs").replaceChildren(table(rows, [
    "id", "agent", { key: "status", render: (r) => pill(r.status) },
    { key: "cost_usd", label: "cost", num: true, render: (r) => money(r.cost_usd, 3) },
    { key: "duration_ms", label: "time", num: true, render: (r) => ms(r.duration_ms) },
  ], (r) => openRun(r.id), state.selectedRun));
}

function renderStep(step) {
  const input = parse(step.input);
  const output = parse(step.output);
  const stats = step.kind === "llm"
    ? `${step.input_tokens.toLocaleString()} in · ${step.output_tokens.toLocaleString()} out · ${ms(step.duration_ms)}`
    : ms(step.duration_ms);
  let body;
  if (step.kind === "llm") {
    body = [
      output.text ? h("div", { class: "text" }, output.text) : null,
      output.tool_calls?.length
        ? h("div", { class: "route" }, `calls: ${output.tool_calls.map((c) => c.name).join(", ")}`) : null,
    ];
  } else if (step.kind === "outcome") {
    body = [h("pre", {}, pretty(input))];
  } else {
    body = [
      input && input !== "null" ? h("details", {}, h("summary", {}, "arguments"), h("pre", {}, pretty(input))) : null,
      h("pre", {}, pretty(output)),
    ];
  }
  return h("li", { class: `step ${step.kind} ${step.is_error ? "is-error" : ""}` },
    h("div", { class: "title" },
      h("span", { class: "kind" }, step.kind === "approval" ? "held for approval" : step.kind),
      h("span", { class: "name" }, step.name),
      h("span", { class: "stats" }, stats)),
    body);
}

async function openRun(id) {
  if (!id) return;
  state.selectedRun = id;
  switchView("runs");
  const run = await api(`/api/runs/${id}`);
  const related = [
    run.parent_id ? h("button", { class: "link", onclick: () => openRun(run.parent_id) }, `← router run #${run.parent_id}`) : null,
    ...run.children.map((c) => h("button", { class: "link", onclick: () => openRun(c.id) }, `${c.agent} run #${c.id} →`)),
  ].filter(Boolean);
  document.getElementById("trace").replaceChildren(...[
    h("div", { class: "trace-head" },
      h("h2", {}, `Run #${run.id} · ${run.agent}`), pill(run.status)),
    h("div", { class: "trace-stats" },
      `${run.input_tokens.toLocaleString()} input · ${run.output_tokens.toLocaleString()} output tokens · ${money(run.cost_usd)} · ${ms(run.duration_ms)}`),
    related.length ? h("div", { style: "display:flex;gap:14px;margin-top:6px" }, related) : null,
    h("details", { class: "input-box" }, h("summary", {}, "input message"), h("pre", {}, run.input)),
    run.error ? h("div", { class: "approval", style: "border-left-color:var(--red)" }, run.error) : null,
    run.outcome ? h("div", { class: "outcome-box" }, h("h2", {}, "Outcome"), kv(run.outcome)) : null,
    h("ol", { class: "timeline" }, run.steps.map(renderStep)),
  ].filter(Boolean));
  loadRuns();
}

// ---- Records --------------------------------------------------------------------
async function loadRecords() {
  document.getElementById("record-tabs").replaceChildren(...RECORD_TABLES.map((t) =>
    h("button", { class: `chip ${t === state.recordTable ? "active" : ""}`,
      onclick: () => { state.recordTable = t; loadRecords(); } }, t.replace("_", " "))));
  const rows = await api(`/api/records/${state.recordTable}`);
  document.getElementById("records").replaceChildren(table(rows));
}

// ---- Shell ----------------------------------------------------------------------
function switchView(view) {
  state.view = view;
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.view === view));
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${view}`));
  refreshView();
}
document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => switchView(t.dataset.view)));

document.getElementById("reset").addEventListener("click", async () => {
  if (!confirm("Wipe all runs and restore the demo data?")) return;
  await api("/api/reset", { method: "POST" });
  state.selectedRun = null;
  document.getElementById("trace").replaceChildren(h("p", { class: "empty" }, "Select a run."));
  refresh();
});

function refreshView() {
  const loaders = { inbox: loadInbox, approvals: loadApprovals, runs: loadRuns, records: loadRecords };
  return loaders[state.view]?.().catch(console.error);
}

function refresh() {
  loadKpis().catch(console.error);
  refreshView();
}

(async function init() {
  const health = await api("/api/health").catch(() => null);
  document.getElementById("model").textContent = health ? `${health.model} · effort ${health.effort}` : "API offline";
  await loadScenarios();
  refresh();
  // Poll lightly; the inbox and approvals change while agents work in the background.
  setInterval(() => { if (state.view !== "records") refresh(); else loadKpis(); }, 3000);
})();
