// Floor: the client's back office as an andon board. Messages travel the line from the inbox
// through the router to each team's station; when a person is needed, that station's lamp turns
// amber and the decision lands in the cord queue below.
import { get, post, put } from "../lib/api.js";
import { fill, h } from "../lib/dom.js";
import { ago, AGENT_TITLES, LEVEL_TITLES, LEVELS, money, plural } from "../lib/format.js";
import { currentClient, onActivity, store } from "../lib/store.js";
import { argsForm, drawer, emptyState, field, kv, segmented, setLoading, toast } from "../components/ui.js";
import { go } from "../main.js";

const TEAMS = [
  { name: "support", signage: "Support" },
  { name: "invoices", signage: "Payables" },
  { name: "leads", signage: "Sales" },
];
const capitalize = (s = "") => s.charAt(0).toUpperCase() + s.slice(1);
const SLOT_LIMIT = { inbox: 9, router: 4, closed: 2, failed: 2, work: 2, done: 3 };
const QUEUED = new Set(["queued", "claimed", "retry"]);

const counter = (label, cls = "") => h("div", { class: `counter__figure ${cls}` },
  h("span", { class: "counter__value is-dim" }, "0"), h("span", { class: "counter__label" }, label));
const lampKey = (state, text) => h("span", {}, h("span", { class: "lamp", "data-state": state }), text);

export default {
  title: "Floor",
  subtitle: (c) => `${c.name}, live`,
  async mount(root) {
    const chips = new Map();
    let inbound = [];
    let policy = null;
    let pending = [];
    const lastState = {};

    const report = h("p", { class: "board__report" }, "Reading the line…");
    const floor = h("div", { class: "line" },
      h("section", { class: "station station--feed", "data-station": "inbox" },
        h("div", { class: "station__lamp" }),
        h("div", { class: "station__body" },
          h("div", { class: "station__name" }, h("h3", {}, "Inbox")),
          h("div", { class: "counter" }, counter("Waiting")),
          h("div", { class: "slot-well slot-well--grow" }, h("span", {}, "Mail, dashboard, A2A"), h("div", { class: "slot", "data-slot": "inbox" })))),
      h("section", { class: "station station--feed", "data-station": "router" },
        h("div", { class: "station__lamp" }),
        h("div", { class: "station__body" },
          h("div", { class: "station__name" }, h("h3", {}, "Router")),
          h("div", { class: "counter" }, counter("Reading")),
          h("div", { class: "slot-well slot-well--grow" }, h("span", {}, "Assigning"), h("div", { class: "slot", "data-slot": "router" })),
          h("div", { class: "station__slots" },
            h("div", { class: "bin" }, h("span", {}, "Out of scope"), h("div", { class: "slot", "data-slot": "closed" })),
            h("div", { class: "bin" }, h("span", {}, "Failed"), h("div", { class: "slot", "data-slot": "failed" }))))),
      TEAMS.map(teamStation),
      h("div", { class: "chips", "aria-live": "polite" }));
    const board = h("section", { class: "board", "aria-label": "Andon board" },
      h("div", { class: "board__head" }, report,
        h("div", { class: "board__legend", "aria-label": "Lamp key" },
          lampKey("run", "Running"), lampKey("wait", "Needs you"), lampKey("stop", "Stopped"), lampKey("off", "Idle"))),
      floor);
    const queue = h("div", { class: "stack" });
    const feed = h("ol", { class: "feed" });
    const compose = composeBox();

    fill(root, board,
      h("div", { class: "grid-2" },
        h("section", { "aria-labelledby": "queue-title" },
          h("div", { class: "section-title" }, h("span", { class: "lamp", "data-state": "wait" }),
            h("h2", { id: "queue-title" }, "Cord pulled"), h("p", {}, "Approving runs exactly what you see.")), queue),
        h("section", { "aria-labelledby": "feed-title" },
          h("div", { class: "section-title" }, h("span", { class: "lamp is-live", "data-state": "run" }),
            h("h2", { id: "feed-title" }, "Line log"), h("p", {}, "Live")),
          h("div", { class: "panel panel--flush" }, feed))),
      compose);

    function teamStation(team) {
      return h("section", { class: "station station--team", "data-station": team.name, "data-lane": team.name },
        h("div", { class: "station__lamp" }),
        h("div", { class: "station__body" },
          h("div", { class: "station__name" }, h("h3", {}, team.signage), h("span", { class: "station__level" })),
          h("div", { class: "counter" }, counter("Needs you", "counter__figure--wait"), counter("Closed", "counter__figure--small"),
            counter("Trust", "counter__figure--small counter__figure--trust")),
          h("div", { class: "station__dial" }),
          h("div", { class: "station__slots" },
            h("p", { class: "station__note" }),
            h("div", { class: "slot-well" }, h("span", {}, "Working"), h("div", { class: "slot", "data-slot": `work:${team.name}` })),
            h("div", { class: "slot-well" }, h("span", {}, "Done"), h("div", { class: "slot", "data-slot": `done:${team.name}` })))));
    }

    function levelHelp(level) {
      const l = policy?.limits || {};
      return {
        shadow: "Shadow: decides and records. You check its calls; nothing runs.",
        assisted: `Assisted: acts within policy. Refunds over ${money(l.refund_assisted, 0)}, ${l.payment_assisted ? `payments over ${money(l.payment_assisted, 0)}` : "every payment"} and outside email wait.`,
        autonomous: `Autonomous: up to ${money(l.refund_autonomous, 0)} refunds and ${money(l.payment_autonomous, 0)} payments. Unverified vendors still wait.`,
      }[level];
    }

    const setCount = (station, index, value, wait = false) => {
      const el = floor.querySelectorAll(`[data-station="${station}"] .counter__value`)[index];
      if (!el) return;
      el.textContent = value;
      el.classList.toggle("is-dim", !value || value === "–");
      el.classList.toggle("is-wait", wait && value > 0);
    };

    function setLamp(station, state) {
      const el = floor.querySelector(`[data-station="${station}"]`);
      if (!el) return;
      if (state === "wait" && lastState[station] && lastState[station] !== "wait") {
        el.classList.remove("is-pulled");
        void el.offsetWidth;
        el.classList.add("is-pulled");
      }
      lastState[station] = state;
      el.dataset.state = state;
    }

    async function loadStations() {
      const [agents, pol, trust] = await Promise.all([get("/api/agents"), get("/api/policy"), get("/api/trust")]);
      policy = pol.active?.body;
      const running = store.state?.autopilot !== false;
      for (const team of TEAMS) {
        const a = agents.find((x) => x.name === team.name);
        const t = trust.find((x) => x.agent === team.name) || {};
        const el = floor.querySelector(`[data-station="${team.name}"]`);
        const waiting = pending.filter((p) => p.agent === team.name).length;
        el.querySelector(".station__level").textContent = LEVEL_TITLES[a.autonomy];
        const short = { shadow: "Shadow", assisted: "Assist", autonomous: "Auto" };
        fill(el.querySelector(".station__dial"), segmented(LEVELS.map((v) => ({ value: v, label: short[v] })), a.autonomy,
          async (level) => {
            await put(`/api/autonomy/${team.name}`, { level });
            toast(`${AGENT_TITLES[team.name]} is now ${level}. Its trust record is under Trust and lessons.`);
            loadStations();
          }, { label: `${AGENT_TITLES[team.name]} autonomy` }));
        el.querySelector(".segmented").classList.add("segmented--board");
        el.querySelector(".station__note").textContent = levelHelp(a.autonomy);
        setCount(team.name, 0, waiting, true);
        setCount(team.name, 1, a.completed || 0);
        setCount(team.name, 2, t.score ?? "–");
        const failed = (a.runs || 0) - (a.completed || 0) - inbound.filter((m) => m.route === team.name && m.status === "working").length;
        setLamp(team.name, t.breaker || failed > 0 ? "stop" : waiting ? "wait" : running ? "run" : "off");
      }
    }

    async function loadReport() {
      const [m, v] = await Promise.all([get("/api/metrics"), get("/api/value")]);
      if (!m.inbound) {
        fill(report, "The line is quiet. Write to the inbox below, drop an email in the mailbox folder, or send a task over A2A.");
        return;
      }
      const waiting = m.pending_approvals + m.shadow_reviews;
      fill(report,
        h("strong", {}, m.inbound), " messages on the line, ", h("strong", {}, `${Math.round(m.touchless_rate * 100)}%`),
        " with nobody involved. This month ", h("strong", {}, `${v.hours_saved} h`), " of desk work done and ",
        h("strong", { class: "is-success" }, money(v.money_protected_usd, 0)), " kept from going out wrongly. ",
        waiting ? [h("strong", { class: "is-warning" }, plural(waiting, "cord")), waiting === 1 ? " is" : " are", " pulled."]
          : "No cords pulled.");
    }

    // ---- chips ----------------------------------------------------------------------------
    const slotOf = (m) => ({ routing: "router", working: m.route ? `work:${m.route}` : "router", completed: `done:${m.route}`,
      closed: "closed", failed: "failed", cancelled: "failed" })[m.status] || "inbox";

    function placeChips() {
      const layer = floor.querySelector(".chips");
      const base = floor.getBoundingClientRect();
      const groups = new Map();
      for (const m of inbound) {
        const slot = slotOf(m);
        if (!groups.has(slot)) groups.set(slot, []);
        groups.get(slot).push(m);
      }
      const queued = inbound.filter((m) => QUEUED.has(m.status)).length;
      setCount("inbox", 0, queued);
      setCount("router", 0, (groups.get("router") || []).length);
      setLamp("inbox", queued ? (store.state?.autopilot === false ? "wait" : "run") : "off");
      setLamp("router", (groups.get("failed") || []).length ? "stop" : (groups.get("router") || []).length ? "run" : "off");
      const keep = new Set();
      for (const [slot, list] of groups) {
        const target = floor.querySelector(`[data-slot="${slot}"]`);
        if (!target) continue;
        const rect = target.getBoundingClientRect();
        list.slice(0, SLOT_LIMIT[slot.split(":")[0]] ?? 3).forEach((m, i) => {
          keep.add(m.id);
          const x = rect.left - base.left, y = rect.top - base.top + i * 36;
          let chip = chips.get(m.id);
          if (!chip) {
            chip = h("button", { class: "chip is-new", type: "button", onclick: () => chip.runId && go("runs", chip.runId) },
              h("span", { class: "chip__dot", "aria-hidden": "true" }), h("span", { class: "chip__label" }, m.subject || m.sender));
            chip.style.transform = `translate(${x}px, ${y}px)`;
            layer.append(chip);
            chips.set(m.id, chip);
            requestAnimationFrame(() => requestAnimationFrame(() => chip.classList.remove("is-new")));
          }
          chip.runId = m.run_id || m.router_run_id;
          chip.dataset.status = m.status;
          chip.classList.toggle("has-pending", m.pending > 0);
          chip.title = `${m.subject || "(no subject)"}\nfrom ${m.sender} via ${m.source}\n${m.status}${m.route ? ` in ${m.route}` : ""}${m.pending ? `, ${m.pending} waiting for you` : ""}`;
          chip.style.maxWidth = `${Math.max(120, rect.width)}px`;
          chip.style.transform = `translate(${x}px, ${y}px)`;
        });
      }
      for (const [id, chip] of chips) {
        if (keep.has(id)) continue;
        chip.style.opacity = "0";
        setTimeout(() => chip.remove(), 300);
        chips.delete(id);
      }
    }

    async function loadFloor() {
      inbound = await get("/api/inbound");
      placeChips();
    }

    // ---- review queue -------------------------------------------------------------------------
    const titleOf = (a) => ({
      issue_refund: `Refund ${money(a.args.amount)} on order ${a.args.order_id}`,
      schedule_payment: `Pay invoice #${a.args.invoice_id}`,
      send_email: `Email ${a.args.to}`,
      cancel_order: `Cancel order ${a.args.order_id}`,
    })[a.tool] || a.tool.replaceAll("_", " ");

    async function loadQueue() {
      pending = await get("/api/approvals?status=pending");
      if (!pending.length) {
        fill(queue, emptyState("No cords pulled.", "Risky actions stop here before they happen, and shadow-mode calls wait here for your verdict."));
        return;
      }
      fill(queue, pending.map((a) => a.mode === "shadow" ? shadowCard(a) : gateCard(a)));
    }

    const runLink = (a) => (a.run_id
      ? h("button", { class: "link", type: "button", onclick: () => go("runs", a.run_id) }, `Run ${a.run_id}`)
      : h("span", { class: "link" }, "Scheduled mission"));

    function gateCard(a) {
      const shown = { ...a.args };
      if (a.tool === "send_email") delete shown.to;
      return h("article", { class: "ask" },
        h("div", { class: "ask__bar" }, h("span", {}, `${AGENT_TITLES[a.agent]} needs you`), runLink(a)),
        h("div", { class: "ask__body" },
          h("span", { class: "ask__title" }, titleOf(a)),
          h("p", { class: "ask__why" }, a.reason),
          kv(shown),
          h("div", { class: "btn-row" },
            h("button", { class: "btn btn--primary", type: "button", onclick: (e) => approve(a, null, e.currentTarget) }, "Approve and run"),
            h("button", { class: "btn btn--secondary", type: "button", onclick: () => editDrawer(a) }, "Edit, then approve"),
            h("button", { class: "btn btn--danger", type: "button", onclick: () => rejectDrawer(a) }, "Reject"))));
    }

    function shadowCard(a) {
      return h("article", { class: "ask ask--shadow" },
        h("div", { class: "ask__bar" }, h("span", {}, `${AGENT_TITLES[a.agent]}, shadow call`), runLink(a)),
        h("div", { class: "ask__body" },
          h("span", { class: "ask__title" }, `Would have: ${titleOf(a)}`),
          h("p", { class: "ask__why" }, "Nothing happened. Would you have done the same? Your answer builds its trust score."),
          kv(a.args),
          h("div", { class: "btn-row" },
            h("button", { class: "btn btn--primary", type: "button", onclick: () => review(a, true) }, "Agree"),
            h("button", { class: "btn btn--danger", type: "button", onclick: () => reasonDrawer(a, "Disagree", "What should it have done instead?",
              (note) => review(a, false, note)) }, "Disagree"))));
    }

    async function approve(a, args, button) {
      if (button) setLoading(button, true, "Running…");
      try {
        const r = await post(`/api/approvals/${a.id}/approve`, { reviewer: "ops.lead", args });
        toast(r.status === "executed" ? `Done: ${titleOf({ ...a, args: args || a.args })}${r.edited ? ", with your changes. The agent will learn from them." : "."}`
          : `It could not run: ${r.result?.error}`);
      } catch (err) {
        toast(err.message);
        if (button) setLoading(button, false);
      }
      refresh();
    }

    function editDrawer(a) {
      const form = argsForm(a.args);
      const note = h("textarea", { class: "textarea", rows: 2, placeholder: "Why the change? The agent learns from it." });
      const run = h("button", { class: "btn btn--primary", type: "button", onclick: async () => {
        const args = form.values();
        d.close();
        await approveEdited(a, args, note.value);
      } }, "Approve with changes");
      const d = drawer({ title: `Edit: ${titleOf(a)}`, body: [
        h("p", { class: "muted" }, a.reason), form.node, field("Reason for the change", note)], actions: [run] });
    }

    async function approveEdited(a, args, note) {
      try {
        const r = await post(`/api/approvals/${a.id}/approve`, { reviewer: "ops.lead", args, note });
        toast(r.status === "executed" ? "Approved with your changes. That's now a lesson for the agent." : `It could not run: ${r.result?.error}`);
      } catch (err) {
        toast(err.message);
      }
      refresh();
    }

    function rejectDrawer(a) {
      reasonDrawer(a, "Reject", "Tell the agent why. Your note becomes a lesson it reads on every case.", async (note) => {
        await post(`/api/approvals/${a.id}/reject`, { reviewer: "ops.lead", note });
        toast(note ? "Rejected. The agent will remember why." : "Rejected. It never ran.");
        refresh();
      });
    }

    function reasonDrawer(a, verb, prompt, onConfirm) {
      const note = h("textarea", { class: "textarea", rows: 4, placeholder: "For example: we only refund the broken items, not the whole set." });
      const d = drawer({ title: `${verb}: ${titleOf(a)}`, body: [kv(a.args), field(prompt, note)],
        actions: [h("button", { class: "btn btn--danger", type: "button", onclick: async () => { d.close(); await onConfirm(note.value.trim()); } }, verb)] });
    }

    async function review(a, agree, note = "") {
      await post(`/api/approvals/${a.id}/review`, { reviewer: "ops.lead", agree, note });
      toast(agree ? "Agreed. That counts toward its trust." : "Noted. It counts against its trust, and your note becomes a lesson.");
      refresh();
    }

    // ---- feed ------------------------------------------------------------------------------------
    const feedItem = (e, fresh) => {
      const runId = e.ref?.startsWith("run:") ? Number(e.ref.slice(4)) : null;
      return h("li", { class: `feed__item ${fresh ? "is-fresh" : ""}`, "data-level": e.level },
        h("div", {}, h("span", { class: "feed__who" }, AGENT_TITLES[e.agent] || capitalize(e.agent || e.kind)), e.message,
          runId ? [" ", h("button", { class: "link", type: "button", onclick: () => go("runs", runId) }, "trace")] : null),
        h("span", { class: "feed__when", title: e.created_at }, ago(e.created_at)));
    };
    async function loadFeed() {
      const initial = await get("/api/events?limit=60");
      fill(feed, initial.slice().reverse().map((e) => feedItem(e, false)));
    }
    const stopFeed = onActivity((e) => {
      feed.prepend(feedItem(e, true));
      while (feed.children.length > 100) feed.lastChild.remove();
    });

    // ---- compose -------------------------------------------------------------------------------
    function composeBox() {
      const form = h("form", { class: "compose-form" },
        field("From", h("input", { class: "input", name: "sender", required: true, placeholder: "name@company.example", autocomplete: "off" })),
        field("Subject", h("input", { class: "input", name: "subject", placeholder: "What it's about", autocomplete: "off" })),
        h("label", { class: "field field--wide" }, h("span", { class: "field__label" }, "Message"),
          h("textarea", { class: "textarea", name: "body", rows: 5, required: true, placeholder: "Paste an email, an invoice or an enquiry" })),
        h("div", {}, h("button", { class: "btn btn--primary", type: "submit" }, "Send to inbox")));
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const r = await post("/api/inbound", { sender: form.sender.value, subject: form.subject.value, body: form.body.value });
        form.reset();
        toast(r.autopilot ? "Sent. The autopilot picks it up in a moment." : "Sent. It waits in the inbox until you engage the autopilot.");
        refresh();
      });
      const list = h("div", { class: "scenario-list", "aria-label": "Example messages" });
      get("/api/scenarios").then((items) => fill(list, items.map((s) => h("button", { class: "scenario", type: "button",
        onclick: () => { form.sender.value = s.sender; form.subject.value = s.subject; form.body.value = s.body; form.body.focus(); } },
      s.title))));
      return h("details", { class: "compose-box" }, h("summary", {}, `Write to ${currentClient().name}'s inbox`),
        h("div", { class: "compose-box__body" }, list, form));
    }

    // ---- lifecycle -------------------------------------------------------------------------------
    const resize = new ResizeObserver(() => placeChips());
    resize.observe(floor);
    async function refresh() {
      try {
        await Promise.all([loadFloor(), loadQueue(), loadReport()]);
        await loadStations();
      } catch (err) {
        console.error(err);
      }
    }
    await Promise.all([refresh(), loadFeed()]);
    document.fonts?.ready.then(placeChips);
    return { refresh, unmount() { resize.disconnect(); stopFeed(); } };
  },
};
