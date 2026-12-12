// Floor: the client's back office, live. Messages travel from the inbox through the router into
// each team's lane; risky actions wait in the review queue.
import { get, post, put } from "../lib/api.js";
import { fill, h } from "../lib/dom.js";
import { ago, AGENT_TITLES, LEVEL_TITLES, LEVELS, money, plural } from "../lib/format.js";
import { currentClient, onActivity } from "../lib/store.js";
import { argsForm, drawer, emptyState, field, kv, segmented, setLoading, toast } from "../components/ui.js";
import { go } from "../main.js";

const LANES = [
  { name: "support", blurb: "Orders, returns, refunds, damage" },
  { name: "invoices", blurb: "Invoices, 3-way match, payments" },
  { name: "leads", blurb: "Trade enquiries and follow-ups" },
];
const capitalize = (s = "") => s.charAt(0).toUpperCase() + s.slice(1);
const SLOT_LIMIT = { inbox: 7, router: 4, closed: 2, failed: 2, work: 2, done: 2 };

export default {
  title: "Floor",
  subtitle: (c) => `${c.name}: what the agents are doing right now`,
  async mount(root) {
    const chips = new Map();
    let inbound = [];
    let policy = null;

    const ledger = h("p", { class: "ledger" }, "Loading…");
    const floor = h("section", { class: "floor", "aria-label": "Live floor" },
      h("div", { class: "station" }, h("h3", {}, "Inbox"),
        h("p", { class: "station__note", id: "inbox-note" }, "Mail, dashboard and A2A"), h("div", { class: "slot", "data-slot": "inbox" })),
      h("div", { class: "station" }, h("h3", {}, "Router"), h("p", { class: "station__note" }, "Reads and assigns"),
        h("div", { class: "slot", "data-slot": "router" }),
        h("div", { class: "bins" },
          h("div", { class: "bin" }, "Out of scope", h("div", { class: "slot", "data-slot": "closed" })),
          h("div", { class: "bin" }, "Failed", h("div", { class: "slot", "data-slot": "failed" })))),
      h("div", { class: "lanes" }, LANES.map(laneNode)),
      h("div", { class: "chips", "aria-live": "polite" }));
    const queue = h("div", { class: "stack" });
    const feed = h("ol", { class: "feed" });
    const compose = composeBox();

    fill(root, ledger, floor,
      h("div", { class: "grid-2" },
        h("section", { class: "stack", "aria-labelledby": "queue-title" },
          h("div", { class: "panel__head" }, h("h2", { id: "queue-title" }, "Needs you"),
            h("p", {}, "Agents propose. You decide. Approving runs exactly what you see.")), queue),
        h("section", { class: "stack", "aria-labelledby": "feed-title" },
          h("div", { class: "panel__head" }, h("h2", { id: "feed-title" }, "Activity"), h("p", {}, "Live")),
          h("div", { class: "panel panel--flush" }, feed))),
      compose);

    function laneNode(lane) {
      return h("section", { class: "lane", "data-lane": lane.name, "data-level": "assisted" },
        h("div", { class: "lane__head" }, h("h3", {}, AGENT_TITLES[lane.name]), h("p", { class: "lane__blurb" }, lane.blurb),
          h("div", { class: "lane__dial" }), h("p", { class: "lane__help" }), h("p", { class: "lane__stats" })),
        h("div", { class: "lane__slot" }, h("span", {}, "Working on"), h("div", { class: "slot", "data-slot": `work:${lane.name}` })),
        h("div", { class: "lane__slot" }, h("span", {}, "Done recently"), h("div", { class: "slot", "data-slot": `done:${lane.name}` })));
    }

    function levelHelp(level) {
      const l = policy?.limits || {};
      return {
        shadow: "Decides and writes down what it would do. You check its calls; nothing is executed.",
        assisted: `Acts within policy. Refunds over ${money(l.refund_assisted, 0)}, ${l.payment_assisted ? `payments over ${money(l.payment_assisted, 0)}` : "every payment"} and outside email wait for you.`,
        autonomous: `Acts up to ${money(l.refund_autonomous, 0)} refunds and ${money(l.payment_autonomous, 0)} payments. Unverified vendors still wait for you.`,
      }[level];
    }

    async function loadLanes() {
      const [agents, pol] = await Promise.all([get("/api/agents"), get("/api/policy")]);
      policy = pol.active?.body;
      for (const lane of LANES) {
        const a = agents.find((x) => x.name === lane.name);
        const el = floor.querySelector(`[data-lane="${lane.name}"]`);
        el.dataset.level = a.autonomy;
        fill(el.querySelector(".lane__dial"), segmented(LEVELS.map((v) => ({ value: v, label: LEVEL_TITLES[v] })), a.autonomy,
          async (level) => {
            await put(`/api/autonomy/${lane.name}`, { level });
            toast(`${AGENT_TITLES[lane.name]} is now ${level}. Check the Trust view for its record.`);
            loadLanes();
          }, { label: `${AGENT_TITLES[lane.name]} autonomy` }));
        el.querySelector(".lane__help").textContent = levelHelp(a.autonomy);
        el.querySelector(".lane__stats").textContent = a.runs
          ? `${a.completed} of ${plural(a.runs, "case")} closed, ${a.touchless} with nobody involved` : "No cases yet";
      }
    }

    async function loadLedger() {
      const [m, v] = await Promise.all([get("/api/metrics"), get("/api/value")]);
      if (!m.inbound) {
        fill(ledger, "Nothing has come in yet. Write to the inbox below, drop an email in the mailbox folder, or send a task over A2A.");
        return;
      }
      const waiting = m.pending_approvals + m.shadow_reviews;
      fill(ledger,
        "Agents have handled ", h("strong", {}, m.inbound), " messages for ", currentClient().name, "; ",
        h("strong", {}, `${Math.round(m.touchless_rate * 100)}%`), " needed nobody. This month that's ",
        h("strong", {}, `${v.hours_saved} hours`), " of desk work and ", h("strong", { class: "is-success" }, money(v.money_protected_usd, 0)),
        " kept from going out wrongly. ",
        waiting ? [h("strong", { class: "is-warning" }, plural(waiting, "decision")), waiting === 1 ? " is" : " are", " waiting for you."]
          : "Nothing is waiting for you.");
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
      const queued = (groups.get("inbox") || []).length;
      floor.querySelector("#inbox-note").textContent = queued ? `${queued} waiting` : "Mail, dashboard and A2A";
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
      const pending = await get("/api/approvals?status=pending");
      if (!pending.length) {
        fill(queue, emptyState("Nothing needs you.", "Risky actions appear here before they happen, and shadow-mode calls wait here for your verdict."));
        return;
      }
      fill(queue, pending.map((a) => a.mode === "shadow" ? shadowCard(a) : gateCard(a)));
    }

    function gateCard(a) {
      const shown = { ...a.args };
      if (a.tool === "send_email") delete shown.to;
      return h("article", { class: "ask" },
        h("div", { class: "ask__top" }, h("span", { class: "ask__title" }, titleOf(a)),
          a.run_id ? h("button", { class: "link", type: "button", onclick: () => go("runs", a.run_id) }, `${AGENT_TITLES[a.agent]}, run ${a.run_id}`)
            : h("span", { class: "subtle" }, "scheduled mission")),
        h("p", { class: "ask__why" }, a.reason),
        kv(shown),
        h("div", { class: "btn-row" },
          h("button", { class: "btn btn--primary", type: "button", onclick: (e) => approve(a, null, e.currentTarget) }, "Approve and run"),
          h("button", { class: "btn btn--secondary", type: "button", onclick: () => editDrawer(a) }, "Edit, then approve"),
          h("button", { class: "btn btn--danger", type: "button", onclick: () => rejectDrawer(a) }, "Reject")));
    }

    function shadowCard(a) {
      return h("article", { class: "ask ask--shadow" },
        h("div", { class: "ask__top" }, h("span", { class: "ask__title" }, `Would have: ${titleOf(a)}`),
          a.run_id ? h("button", { class: "link", type: "button", onclick: () => go("runs", a.run_id) }, `${AGENT_TITLES[a.agent]}, run ${a.run_id}`) : null),
        h("p", { class: "ask__why" }, "Shadow mode: nothing happened. Would you have done the same? Your answers build its trust score."),
        kv(a.args),
        h("div", { class: "btn-row" },
          h("button", { class: "btn btn--primary", type: "button", onclick: () => review(a, true) }, "Agree"),
          h("button", { class: "btn btn--danger", type: "button", onclick: () => reasonDrawer(a, "Disagree", "What should it have done instead?",
            (note) => review(a, false, note)) }, "Disagree")));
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
      await Promise.all([loadLedger(), loadFloor(), loadQueue(), loadLanes()]).catch(console.error);
    }
    await Promise.all([refresh(), loadFeed()]);
    document.fonts?.ready.then(placeChips);
    return { refresh, unmount() { resize.disconnect(); stopFeed(); } };
  },
};
