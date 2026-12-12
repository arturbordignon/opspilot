// OpsPilot mission control. Plain JS, no build step.
// Server data is always rendered as text, never HTML: inbound emails are untrusted.

const LANES = [
  { name: "support", title: "Support", blurb: "Orders, returns, refunds, damage" },
  { name: "invoices", title: "Accounts payable", blurb: "Invoices, 3-way match, payments" },
  { name: "leads", title: "Sales", blurb: "Trade enquiries and follow-ups" },
];
const LEVELS = ["shadow", "assisted", "autonomous"];
const LEVEL_NAMES = { shadow: "Shadow", assisted: "Assisted", autonomous: "Autonomous" };
const SLOT_LIMIT = { inbox: 7, router: 4, closed: 2, failed: 2, work: 2, done: 2 };
const RECORD_TABLES = ["tickets", "ticket_replies", "orders", "refunds", "invoices", "payments",
  "leads", "outbox", "tasks", "audit_log"];

const app = { view: "floor", health: null, chips: new Map(), lastEvent: 0, selectedRun: null,
  recordTable: "tickets", refreshTimer: null };

// ---- helpers ---------------------------------------------------------------------
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}
const fill = (el, ...nodes) => el.replaceChildren(...nodes.flat(Infinity).filter((n) => n != null && n !== false));

async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(path, { method, headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || `${res.status} ${res.statusText}`);
  return res.json();
}

function toast(text) {
  const el = document.getElementById("toast");
  el.textContent = text;
  el.classList.add("is-on");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("is-on"), 2600);
}

const money = (v, d = 2) => `$${Number(v || 0).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d })}`;
const ms = (v) => (v == null ? "" : v < 1000 ? `${v} ms` : `${(v / 1000).toFixed(1)} s`);
const parse = (t) => { try { return JSON.parse(t); } catch { return t; } };
const pretty = (v) => (typeof v === "string" ? v : JSON.stringify(v, null, 2));
function ago(iso) {
  if (!iso) return "";
  const t = new Date(iso.endsWith("Z") ? iso : iso.replace(" ", "T") + "Z");
  const s = Math.max(0, (Date.now() - t) / 1000);
  if (s < 50) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return t.toLocaleDateString();
}
const stateTag = (s) => h("span", { class: "state", "data-s": s }, s);
function kv(obj) {
  return h("dl", { class: "kv" }, Object.entries(obj || {}).filter(([, v]) => v !== null && v !== "")
    .map(([k, v]) => [h("dt", {}, k.replaceAll("_", " ")),
      h("dd", {}, Array.isArray(v) ? v.join(", ") : typeof v === "object" ? JSON.stringify(v) : String(v))]));
}
function table(rows, columns, onClick, selected) {
  if (!rows.length) return h("p", { class: "empty" }, "Nothing here yet.");
  columns = columns || Object.keys(rows[0]).map((k) => ({ key: k }));
  return h("div", { class: "scroll" }, h("table", {},
    h("thead", {}, h("tr", {}, columns.map((c) => h("th", { class: c.num ? "num" : null }, c.label || c.key)))),
    h("tbody", {}, rows.map((r) => h("tr", {
      class: onClick ? `clickable ${r.id === selected ? "is-selected" : ""}` : null,
      onclick: onClick ? () => onClick(r) : null,
    }, columns.map((c) => {
      const v = c.render ? c.render(r) : r[c.key];
      return h("td", { class: c.num ? "num" : null, title: typeof v === "string" ? v : null }, v ?? "");
    })))),
  ));
}

// ---- autopilot master switch -------------------------------------------------------
async function loadState() {
  const s = await api("/api/state");
  const btn = document.getElementById("autopilot");
  btn.setAttribute("aria-pressed", String(s.autopilot));
  const busy = s.worker.inflight.length;
  document.getElementById("autopilot-state").textContent = !s.worker.alive ? "worker offline"
    : !s.autopilot ? "paused" : busy ? `working on ${busy}` : "watching";
  app.state = s;
  return s;
}
document.getElementById("autopilot").addEventListener("click", async () => {
  const on = document.getElementById("autopilot").getAttribute("aria-pressed") !== "true";
  await api("/api/autopilot", { method: "PUT", body: { enabled: on } });
  toast(on ? "Autopilot engaged. Agents pick up new work on their own." : "Autopilot paused. New work waits in the inbox.");
  loadState();
});

// ---- ledger sentence ---------------------------------------------------------------
async function loadLedger() {
  const m = await api("/api/metrics");
  const el = document.getElementById("ledger");
  if (!m.inbound) {
    fill(el, "Nothing has come in yet. Write to the inbox below, drop an email in the mailbox folder, or send a task over A2A.");
    return;
  }
  const touchless = Math.round(m.touchless_rate * 100);
  fill(el,
    "Agents have handled ", h("strong", {}, m.inbound), m.inbound === 1 ? " message" : " messages",
    "; ", h("strong", {}, `${touchless}%`), " needed nobody. That's about ",
    h("strong", {}, `${m.hours_saved} hours`), " of desk work, at ", h("strong", {}, money(m.cost_per_message, 3)),
    " a message. ",
    m.pending_approvals
      ? [h("strong", { class: "hot" }, `${m.pending_approvals} ${m.pending_approvals === 1 ? "decision" : "decisions"}`),
        m.pending_approvals === 1 ? " is waiting for you." : " are waiting for you."]
      : "Nothing is waiting for you.");
}

// ---- lanes -------------------------------------------------------------------------
function levelHelp(level) {
  const l = app.health?.limits || { refund: 50, autonomous_refund: 250, autonomous_pay: 10000 };
  return {
    shadow: "Decides and writes down what it would do. Nothing is executed.",
    assisted: `Acts within policy. Refunds over ${money(l.refund, 0)}, payments and outside email wait for you.`,
    autonomous: `Acts up to ${money(l.autonomous_refund, 0)} refunds and ${money(l.autonomous_pay, 0)} payments. Unverified vendors still wait for you.`,
  }[level];
}

function buildLanes() {
  fill(document.getElementById("lanes"), LANES.map((lane) => h("section", { class: "lane", id: `lane-${lane.name}`, "data-level": "assisted" },
    h("div", { class: "lane-head" },
      h("h3", {}, lane.title),
      h("p", {}, lane.blurb),
      h("div", { class: "dial", role: "radiogroup", "aria-label": `${lane.title} autonomy`, "data-level": "assisted" },
        h("span", { class: "thumb", "aria-hidden": "true" }),
        LEVELS.map((level) => h("button", { role: "radio", "aria-checked": "false", "data-level": level,
          onclick: () => setAutonomy(lane, level) }, LEVEL_NAMES[level]))),
      h("p", { class: "dial-help" }, ""),
      h("div", { class: "lane-stats" }, "")),
    h("div", { class: "lane-slot" }, h("span", {}, "Working on"), h("div", { class: "slot", "data-slot": `work:${lane.name}` })),
    h("div", { class: "lane-slot" }, h("span", {}, "Done recently"), h("div", { class: "slot", "data-slot": `done:${lane.name}` })),
  )));
}

async function setAutonomy(lane, level) {
  await api(`/api/autonomy/${lane.name}`, { method: "PUT", body: { level } });
  toast(`${lane.title} is now ${LEVEL_NAMES[level].toLowerCase()}.`);
  loadLanes();
}

async function loadLanes() {
  const agents = await api("/api/agents");
  for (const lane of LANES) {
    const a = agents.find((x) => x.name === lane.name);
    if (!a) continue;
    const el = document.getElementById(`lane-${lane.name}`);
    el.dataset.level = a.autonomy;
    const dial = el.querySelector(".dial");
    dial.dataset.level = a.autonomy;
    dial.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.level === a.autonomy;
      b.classList.toggle("is-on", on);
      b.setAttribute("aria-checked", String(on));
    });
    el.querySelector(".dial-help").textContent = levelHelp(a.autonomy);
    el.querySelector(".lane-stats").textContent = a.runs
      ? `${a.completed} of ${a.runs} cases closed, ${a.touchless} without a person`
      : "No cases yet";
  }
}

// ---- the floor: chips move between stations ------------------------------------------
function slotOf(m) {
  switch (m.status) {
    case "routing": return "router";
    case "working": return m.route ? `work:${m.route}` : "router";
    case "completed": return `done:${m.route}`;
    case "closed": return "closed";
    case "failed": case "cancelled": return "failed";
    default: return "inbox";
  }
}

async function loadFloor() {
  app.inbound = await api("/api/inbound");
  placeChips();
}

function placeChips() {
  const rows = app.inbound || [];
  const floor = document.getElementById("floor");
  const layer = document.getElementById("chips");
  const base = floor.getBoundingClientRect();
  const groups = new Map();
  for (const m of rows) {
    const slot = slotOf(m);
    if (!groups.has(slot)) groups.set(slot, []);
    groups.get(slot).push(m);
  }
  const keep = new Set();
  const queued = (groups.get("inbox") || []).length;
  document.getElementById("inbox-note").textContent = queued ? `${queued} waiting` : "Mail, dashboard and A2A";

  for (const [slot, list] of groups) {
    const target = floor.querySelector(`[data-slot="${slot}"]`);
    if (!target) continue;
    const rect = target.getBoundingClientRect();
    const limit = SLOT_LIMIT[slot.split(":")[0]] ?? 3;
    list.slice(0, limit).forEach((m, i) => {
      keep.add(m.id);
      const x = rect.left - base.left;
      const y = rect.top - base.top + i * 36;
      let chip = app.chips.get(m.id);
      if (!chip) {
        chip = h("button", { class: "chip is-new", onclick: () => openRun(chip.runId) },
          h("span", { class: "dot", "aria-hidden": "true" }), h("span", { class: "label" }, m.subject || m.sender));
        chip.style.transform = `translate(${x}px, ${y}px)`;
        layer.append(chip);
        app.chips.set(m.id, chip);
        requestAnimationFrame(() => requestAnimationFrame(() => chip.classList.remove("is-new")));
      }
      chip.runId = m.run_id || m.router_run_id;
      chip.dataset.status = m.status;
      chip.classList.toggle("has-pending", m.pending > 0);
      chip.title = `${m.subject || "(no subject)"}\nfrom ${m.sender}\n${m.status}${m.route ? ` in ${m.route}` : ""}${m.pending ? `, ${m.pending} waiting for you` : ""}`;
      chip.style.maxWidth = `${Math.max(120, rect.width)}px`;
      chip.style.transform = `translate(${x}px, ${y}px)`;
    });
  }
  for (const [id, chip] of app.chips) {
    if (!keep.has(id)) {
      chip.style.opacity = "0";
      setTimeout(() => chip.remove(), 400);
      app.chips.delete(id);
    }
  }
}
// Fonts loading or the window resizing moves the slots, so chips follow the layout.
new ResizeObserver(() => placeChips()).observe(document.getElementById("floor"));
document.fonts?.ready.then(() => placeChips());

// ---- needs you ---------------------------------------------------------------------
function askTitle(a) {
  const x = a.args;
  switch (a.tool) {
    case "issue_refund": return `Refund ${money(x.amount)} on order ${x.order_id}`;
    case "schedule_payment": return `Pay invoice #${x.invoice_id}`;
    case "send_email": return `Email ${x.to}`;
    default: return a.tool.replaceAll("_", " ");
  }
}

async function loadApprovals() {
  const pending = await api("/api/approvals?status=pending");
  const box = document.getElementById("approvals");
  if (!pending.length) {
    fill(box, h("p", { class: "all-clear" }, "Nothing needs you right now. Risky actions will appear here before they happen."));
    return;
  }
  fill(box, pending.map((a) => {
    const args = { ...a.args };
    if (a.tool === "send_email") delete args.to;
    return h("article", { class: "ask" },
      h("div", { class: "ask-top" },
        h("span", { class: "ask-title" }, askTitle(a)),
        a.run_id ? h("button", { class: "link", onclick: () => openRun(a.run_id) }, `${a.agent} agent, run ${a.run_id}`)
          : h("span", { class: "empty" }, "scheduled mission")),
      h("p", { class: "ask-why" }, a.reason),
      kv(args),
      h("div", { class: "ask-actions" },
        h("button", { class: "btn btn-primary", onclick: () => decide(a, "approve") }, "Approve and run"),
        h("button", { class: "btn btn-quiet", onclick: () => decide(a, "reject") }, "Reject")));
  }));
}

async function decide(a, action) {
  try {
    const r = await api(`/api/approvals/${a.id}/${action}`, { method: "POST", body: { reviewer: "ops.lead" } });
    toast(action === "reject" ? `Rejected: ${askTitle(a)}.`
      : r.status === "executed" ? `Done: ${askTitle(a)}.` : `Could not run it: ${r.result?.error}`);
  } catch (err) {
    toast(err.message);
  }
  refreshSoon(0);
}

// ---- activity feed (server-sent events) -------------------------------------------------
function feedItem(e, fresh) {
  const ref = e.ref || "";
  const runId = ref.startsWith("run:") ? Number(ref.slice(4)) : null;
  return h("li", { class: `feed-item ${fresh ? "is-fresh" : ""}`, "data-level": e.level },
    h("div", {}, h("span", { class: "who" }, e.agent || e.kind), e.message,
      runId ? [" ", h("button", { class: "link", onclick: () => openRun(runId) }, "trace")] : null),
    h("span", { class: "when", title: e.created_at }, ago(e.created_at)));
}

async function startFeed() {
  const list = document.getElementById("feed");
  const initial = await api("/api/events?limit=60");
  fill(list, initial.slice().reverse().map((e) => feedItem(e, false)));
  app.lastEvent = initial.length ? initial[initial.length - 1].id : 0;
  const status = document.getElementById("feed-status");
  const source = new EventSource(`/api/stream?after=${app.lastEvent}`);
  source.addEventListener("activity", (msg) => {
    const e = JSON.parse(msg.data);
    list.prepend(feedItem(e, true));
    while (list.children.length > 120) list.lastChild.remove();
    refreshSoon();
  });
  source.onopen = () => { status.textContent = "Live"; };
  source.onerror = () => { status.textContent = "Reconnecting"; };
}

// ---- compose -----------------------------------------------------------------------
async function loadScenarios() {
  const scenarios = await api("/api/scenarios");
  const form = document.getElementById("compose");
  fill(document.getElementById("scenarios"), scenarios.map((s) => h("button", {
    class: "scenario", type: "button", "data-kind": s.id.split("-")[0],
    onclick: () => { form.sender.value = s.sender; form.subject.value = s.subject; form.body.value = s.body; form.body.focus(); },
  }, s.title)));
}
document.getElementById("compose").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const f = ev.target;
  const r = await api("/api/inbound", { method: "POST", body: { sender: f.sender.value, subject: f.subject.value, body: f.body.value } });
  f.reset();
  toast(r.autopilot ? "Sent. The autopilot will pick it up in a moment." : "Sent. It waits in the inbox until you engage the autopilot.");
  refreshSoon(0);
});

// ---- runs and traces ---------------------------------------------------------------
async function loadRuns() {
  const rows = await api("/api/runs");
  fill(document.getElementById("runs"), table(rows, [
    { key: "id", label: "Run" }, { key: "agent", label: "Agent" },
    { key: "status", label: "State", render: (r) => stateTag(r.status) },
    { key: "channel", label: "Started by", render: (r) => (r.channel || "").replace("mission:", "mission ") },
    { key: "cost_usd", label: "Cost", num: true, render: (r) => money(r.cost_usd, 4) },
    { key: "duration_ms", label: "Time", num: true, render: (r) => ms(r.duration_ms) },
  ], (r) => openRun(r.id), app.selectedRun));
}

function renderStep(s) {
  const input = parse(s.input), output = parse(s.output);
  const kindName = { llm: "Model", tool: "Tool", approval: "Held for approval", simulated: "Shadow, not executed",
    outcome: "Outcome", error: "Error" }[s.kind] || s.kind;
  let body;
  if (s.kind === "llm") {
    body = [output?.text ? h("p", { class: "step-text" }, output.text) : null,
      output?.tool_calls?.length ? h("p", { class: "step-text" }, `Calls ${output.tool_calls.map((c) => c.name).join(", ")}`) : null];
  } else if (s.kind === "outcome") {
    body = h("pre", {}, pretty(input));
  } else {
    body = [input && input !== "null" ? h("details", {}, h("summary", {}, "Arguments"), h("pre", {}, pretty(input))) : null,
      h("pre", {}, pretty(output))];
  }
  return h("li", { class: `step ${s.is_error ? "is-error" : ""}`, "data-kind": s.kind },
    h("div", { class: "step-head" }, h("span", { class: "step-kind" }, kindName), h("span", { class: "step-name" }, s.name),
      h("span", { class: "step-cost" }, s.kind === "llm"
        ? `${s.input_tokens.toLocaleString()} in, ${s.output_tokens.toLocaleString()} out, ${ms(s.duration_ms)}` : ms(s.duration_ms))),
    body);
}

async function openRun(id) {
  if (!id) return;
  app.selectedRun = id;
  switchView("runs", { updateHash: false });
  history.replaceState(null, "", `#runs/${id}`);
  const run = await api(`/api/runs/${id}`);
  fill(document.getElementById("trace"),
    h("div", { class: "section-head" }, h("h2", {}, `Run ${run.id}, ${run.agent} agent`), stateTag(run.status)),
    h("p", { class: "trace-meta" },
      `${run.input_tokens.toLocaleString()} input and ${run.output_tokens.toLocaleString()} output tokens, ${money(run.cost_usd, 4)}, ${ms(run.duration_ms)}`),
    h("div", { class: "trace-links" },
      run.parent_id ? h("button", { class: "link", onclick: () => openRun(run.parent_id) }, `Router run ${run.parent_id}`) : null,
      run.children.map((c) => h("button", { class: "link", onclick: () => openRun(c.id) }, `${c.agent} run ${c.id}`))),
    h("details", {}, h("summary", {}, "What the agent was given"), h("pre", {}, run.input)),
    run.error ? h("p", { class: "ask-why" }, run.error) : null,
    run.outcome ? h("div", { class: "outcome" }, h("h3", {}, "Outcome"), kv(run.outcome)) : null,
    h("ol", { class: "steps" }, run.steps.map(renderStep)));
  loadRuns();
}

// ---- schedule ----------------------------------------------------------------------
function every(s) { return s >= 3600 ? `every ${s / 3600} h` : `every ${Math.round(s / 60)} min`; }
async function loadSchedule() {
  const [list, brief] = await Promise.all([api("/api/missions"), api("/api/briefing")]);
  fill(document.getElementById("missions"), list.map((m) => h("div", { class: "mission" },
    h("h3", {}, m.title),
    h("p", {}, m.description),
    h("p", { class: "when" }, [every(m.interval_s),
      m.enabled && m.next_run_in_s != null ? `, next in ${Math.ceil(m.next_run_in_s / 60)} min` : "",
      m.last_result ? `. Last run: ${m.last_result}` : ""].join("")),
    h("div", { class: "mission-actions" },
      h("button", { class: "btn btn-quiet", onclick: async () => {
        await api(`/api/missions/${m.name}/run`, { method: "POST" });
        toast(`${m.title} started.`);
        setTimeout(loadSchedule, 1500);
      } }, "Run now"),
      h("button", { class: "switch", role: "switch", "aria-checked": String(!!m.enabled), "aria-label": `${m.title} on schedule`,
        onclick: async () => { await api(`/api/missions/${m.name}`, { method: "PUT", body: { enabled: !m.enabled } }); loadSchedule(); } })))));

  const memo = document.getElementById("briefing");
  if (!brief) {
    fill(memo, h("p", { class: "empty" }, "No briefing yet. Run the ops briefing mission and the analyst agent will write one."));
    return;
  }
  const c = brief.content;
  fill(memo,
    h("h2", {}, brief.headline),
    h("p", { class: "memo-date" }, `Ops briefing, ${new Date(brief.created_at).toLocaleString()}`),
    h("h3", {}, "Going well"), h("ul", {}, c.highlights.map((x) => h("li", {}, x))),
    h("h3", {}, "Needs attention"), h("ul", { class: "risks" }, c.risks.map((x) => h("li", {}, x))),
    h("h3", {}, "Recommended changes"), h("ul", { class: "recs" }, c.recommendations.map((x) => h("li", {}, x))),
    brief.run_id ? h("p", {}, h("button", { class: "link", onclick: () => openRun(brief.run_id) }, "See how it was written")) : null);
}

// ---- records -----------------------------------------------------------------------
async function loadRecords() {
  fill(document.getElementById("record-tabs"), RECORD_TABLES.map((t) => h("button", {
    class: `record-tab ${t === app.recordTable ? "is-on" : ""}`,
    onclick: () => { app.recordTable = t; loadRecords(); } }, t.replaceAll("_", " "))));
  fill(document.getElementById("records"), table(await api(`/api/records/${app.recordTable}`)));
}

// ---- connect -----------------------------------------------------------------------
async function loadConnect() {
  const card = await api("/.well-known/agent-card.json");
  const endpoint = card.supportedInterfaces[0].url;
  const curl = `curl -s ${endpoint} \\\n  -H 'Content-Type: application/json' -H 'A2A-Version: 1.0' \\\n  -d '{"jsonrpc":"2.0","id":1,"method":"SendMessage","params":{"message":{"messageId":"m1","role":"ROLE_USER","parts":[{"text":"Order O-1002 has not arrived"}],"metadata":{"sender":"daniel.okafor@example.com"}}}}'`;
  const mcp = JSON.stringify({ mcpServers: { opspilot: { command: "opspilot", args: ["mcp"] } } }, null, 2);
  fill(document.getElementById("connect"),
    h("section", { class: "panel" },
      h("h2", {}, "Other agents, over A2A"),
      h("p", {}, "Any A2A 1.0 agent can find OpsPilot from its agent card and hand it work. Delegated tasks go through the same policies and approvals as email."),
      h("pre", {}, `${location.origin}/.well-known/agent-card.json`),
      card.skills.map((s) => h("div", { class: "skill" }, h("strong", {}, s.name), s.description)),
      h("details", {}, h("summary", {}, "Try it with curl"), h("pre", {}, curl))),
    h("section", { class: "panel" },
      h("h2", {}, "Your AI assistant, over MCP"),
      h("p", {}, "Ask Claude what is waiting for you, read a trace, approve a refund or change an agent's autonomy from chat. Add this to your MCP client's config:"),
      h("pre", {}, mcp)),
    h("section", { class: "panel" },
      h("h2", {}, "Email, from a folder"),
      h("p", {}, "The autopilot reads every .eml or .json file dropped here, then files it away. In production this is IMAP, a Gmail push subscription or a helpdesk webhook."),
      h("pre", {}, app.health?.mailbox || "data/mailbox")));
}

// ---- shell -------------------------------------------------------------------------
const LOADERS = {
  floor: () => Promise.all([loadState(), loadLedger(), loadLanes(), loadFloor(), loadApprovals()]),
  runs: loadRuns, schedule: loadSchedule, records: loadRecords, connect: loadConnect,
};
function switchView(view, { updateHash = true } = {}) {
  app.view = view;
  if (updateHash && !location.hash.startsWith(`#${view}`)) history.replaceState(null, "", `#${view}`);
  document.querySelectorAll(".view-tab").forEach((t) => t.classList.toggle("is-on", t.dataset.view === view));
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("is-on", v.id === `view-${view}`));
  LOADERS[view]().catch(console.error);
}
document.querySelectorAll(".view-tab").forEach((t) => t.addEventListener("click", () => switchView(t.dataset.view)));

function refreshSoon(delay = 350) {
  clearTimeout(app.refreshTimer);
  app.refreshTimer = setTimeout(() => {
    loadState().catch(console.error);
    if (app.view === "floor" || app.view === "runs" || app.view === "schedule") LOADERS[app.view]().catch(console.error);
  }, delay);
}

(async function init() {
  app.health = await api("/api/health").catch(() => null);
  buildLanes();
  startFeed().catch(console.error);
  await Promise.all([loadScenarios(), LOADERS.floor()]).catch(console.error);
  await document.fonts?.ready;
  placeChips();
  requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.add("is-ready")));
  setInterval(() => refreshSoon(0), 5000);
  // Deep links: #runs/12, #schedule, #connect ...
  const [view, id] = location.hash.slice(1).split("/");
  if (view === "runs" && id) openRun(Number(id));
  else if (LOADERS[view] && view !== "floor") switchView(view);
})();
