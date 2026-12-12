// Home: the client's agent team at work. Who is doing what right now, every case told step by
// step as the agent works it, and the decisions that are waiting for a person.
import { get, post, put } from "../lib/api.js";
import { fill, h } from "../lib/dom.js";
import { ago, AGENT_TITLES, LEVEL_TITLES, LEVELS, money, plural } from "../lib/format.js";
import { currentClient } from "../lib/store.js";
import { icon } from "../components/icons.js";
import { argsForm, avatar, drawer, emptyState, field, kv, segmented, setLoading, toast } from "../components/ui.js";
import { go } from "../main.js";

const TEAM = ["support", "invoices", "leads"];
const ROLES = {
  support: "Answers customers, refunds and cancels within policy",
  invoices: "Checks vendor invoices against POs and schedules payment",
  leads: "Researches, scores and routes new enquiries",
};
const STEP_ICON = { done: "check", held: "pause", recorded: "ghost", error: "alert", thought: "thought" };
const SHOWN_STEPS = 5;
const possessive = (name) => (name.endsWith("s") ? `${name}'` : `${name}'s`);
const LIVE = new Set(["queued", "claimed", "retry", "routing", "working"]);

export default {
  title: "Home",
  subtitle: (c) => c.industry || c.name,
  async mount(root) {
    let policy = null;
    let pending = [];
    const seenSteps = new Map();       // case id -> steps already shown, so only new ones animate
    const expanded = new Set();
    let firstPaint = true;

    const greeting = h("div", { class: "greeting" });
    const team = h("div", { class: "team", role: "list", "aria-label": "Agents" });
    const stream = h("div", { class: "stream", "aria-live": "polite" });
    const asks = h("div", { class: "stack" });
    const askCount = h("span", { class: "count-pill", hidden: true });

    fill(root,
      greeting,
      team,
      h("div", { class: "home" },
        h("section", { class: "home__work", "aria-labelledby": "work-title" },
          h("div", { class: "section-head" }, h("h2", { id: "work-title" }, "Live work"),
            h("p", {}, "Every step each agent took, as it takes it.")),
          composer(),
          stream),
        h("aside", { class: "home__asks", "aria-labelledby": "asks-title" },
          h("div", { class: "section-head" }, h("h2", { id: "asks-title" }, "Needs you"), askCount),
          asks)));

    // ---- greeting ------------------------------------------------------------------------------
    async function loadGreeting() {
      const [m, v] = await Promise.all([get("/api/metrics"), get("/api/value")]);
      const hour = new Date().getHours();
      const hello = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
      const waiting = m.pending_approvals + m.shadow_reviews;
      fill(greeting,
        h("h2", { class: "greeting__title" }, waiting
          ? `${hello}. ${plural(waiting, "decision")} ${waiting === 1 ? "needs" : "need"} you.`
          : `${hello}. Nothing needs you right now.`),
        h("p", { class: "greeting__text" }, m.inbound
          ? [`Your agents handled ${plural(m.inbound, "message")}`,
            m.touchless_rate ? `, ${Math.round(m.touchless_rate * 100)}% without anyone stepping in. ` : ". ",
            `This month that is ${v.hours_saved} hours of desk work`,
            v.money_protected_usd ? ` and ${money(v.money_protected_usd, 0)} stopped from going out wrongly.` : "."]
          : "No work yet. Write to the inbox below, drop an email in the mailbox folder or send a task over A2A."));
    }

    // ---- team -----------------------------------------------------------------------------------
    function levelHelp(level) {
      const l = policy?.limits || {};
      return {
        shadow: "Decides and records only. You check its calls.",
        assisted: `Acts within policy; refunds over ${money(l.refund_assisted, 0)} and ${l.payment_assisted ? `payments over ${money(l.payment_assisted, 0)}` : "every payment"} wait for you.`,
        autonomous: `Acts alone up to ${money(l.refund_autonomous, 0)} refunds and ${money(l.payment_autonomous, 0)} payments.`,
      }[level];
    }

    async function loadTeam() {
      const [agents, pol, trust] = await Promise.all([get("/api/agents"), get("/api/policy"), get("/api/trust")]);
      policy = pol.active?.body;
      fill(team, TEAM.map((name) => {
        const a = agents.find((x) => x.name === name);
        const t = trust.find((x) => x.agent === name) || {};
        const status = t.breaker ? { state: "stopped", text: "Paused by the circuit breaker" } : a.status;
        return h("article", { class: "member", role: "listitem", "data-state": status.state },
          h("div", { class: "member__head" },
            avatar(name, { size: "lg", state: status.state }),
            h("div", { class: "member__who" },
              h("h3", {}, AGENT_TITLES[name]),
              h("p", { class: "member__status" }, status.state === "working" ? h("span", { class: "dots", "aria-hidden": "true" }) : null,
                status.text, status.state === "idle" && status.last_at ? h("span", { class: "subtle" }, `, last case ${ago(status.last_at)}`) : null))),
          h("p", { class: "member__role" }, ROLES[name]),
          h("div", { class: "member__stats" },
            stat(a.completed || 0, "closed"), stat(a.runs ? `${Math.round((a.touchless / a.runs) * 100)}%` : "–", "hands-off"),
            h("button", { class: "stat stat--link", type: "button", onclick: () => go("trust"), title: "Open its trust record" },
              h("strong", {}, t.score ?? "–"), h("span", {}, "trust"))),
          h("div", { class: "member__level" },
            segmented(LEVELS.map((v) => ({ value: v, label: LEVEL_TITLES[v] })), a.autonomy, async (level) => {
              await put(`/api/autonomy/${name}`, { level });
              toast(`${AGENT_TITLES[name]} is now ${level}.`);
              loadTeam();
            }, { label: `${AGENT_TITLES[name]} autonomy` }),
            h("p", {}, levelHelp(a.autonomy))));
      }));
    }
    const stat = (value, label) => h("div", { class: "stat" }, h("strong", {}, value), h("span", {}, label));

    // ---- live work ---------------------------------------------------------------------------------
    async function loadStream() {
      const cases = await get("/api/cases?limit=12");
      if (!cases.length) {
        fill(stream, emptyState("No cases yet.", "Messages land here as soon as an agent picks them up."));
        return;
      }
      fill(stream, cases.map(caseCard));
      firstPaint = false;
    }

    function caseCard(c) {
      const live = LIVE.has(c.status);
      const agent = c.agent || (c.route && c.route !== "other" ? c.route : c.status === "closed" ? "router" : null);
      const known = seenSteps.get(c.id) ?? (firstPaint ? c.steps.length : 0);
      seenSteps.set(c.id, c.steps.length);
      const open = expanded.has(c.id);
      const hidden = open ? 0 : Math.max(0, c.steps.length - SHOWN_STEPS);
      const steps = c.steps.slice(hidden).map((s, i) => step(s, i + hidden >= known));
      if (live) steps.push(h("li", { class: "step step--live" }, h("span", { class: "step__icon" }, h("span", { class: "dots" })),
        h("span", {}, agent ? `${AGENT_TITLES[agent]} is working on it` : c.status === "retry" ? "Waiting to try again"
          : "Reading the message and picking the right agent")));
      return h("article", { class: "case", "data-status": c.status, "data-pending": c.pending ? "true" : null },
        h("header", { class: "case__head" },
          agent ? avatar(agent, { size: "sm" }) : h("span", { class: "case__inbox" }, icon("runs")),
          h("div", { class: "case__title" },
            h("h3", {}, c.subject || "(no subject)"),
            h("p", { class: "case__meta" }, h("span", {}, c.sender), h("span", { title: c.created_at }, ago(c.created_at)))),
          caseState(c)),
        hidden ? h("button", { class: "case__more", type: "button", onclick: () => { expanded.add(c.id); loadStream(); } },
          `Show ${plural(hidden, "earlier step")}`) : null,
        steps.length ? h("ol", { class: "steps" }, steps) : null,
        c.summary && !live ? h("p", { class: "case__summary" }, c.summary) : null,
        c.error ? h("p", { class: "case__summary case__summary--error" }, c.error) : null,
        c.run_id || c.router_run_id ? h("footer", { class: "case__foot" },
          h("button", { class: "link", type: "button", onclick: () => go("runs", c.run_id || c.router_run_id) }, "Open the full trace")) : null);
    }

    function caseState(c) {
      if (c.pending) return h("span", { class: "case-state case-state--wait" }, "Needs you");
      return h("span", { class: `case-state case-state--${c.status}` }, {
        queued: "Queued", claimed: "Starting", retry: "Retrying", routing: "Routing", working: "Working",
        completed: "Done", closed: "Closed", failed: "Failed", cancelled: "Cancelled",
      }[c.status] || c.status);
    }

    function step(s, fresh) {
      return h("li", { class: `step step--${s.state} ${fresh ? "is-new" : ""}` },
        h("span", { class: "step__icon" }, icon(STEP_ICON[s.state] || "check")),
        h("span", { class: "step__text" }, s.text));
    }

    // ---- needs you ---------------------------------------------------------------------------------
    const titleOf = (a) => ({
      issue_refund: `Refund ${money(a.args.amount)} on order ${a.args.order_id}`,
      schedule_payment: `Pay invoice #${a.args.invoice_id}`,
      send_email: `Email ${a.args.to}`,
      cancel_order: `Cancel order ${a.args.order_id}`,
    })[a.tool] || a.tool.replaceAll("_", " ");

    async function loadAsks() {
      pending = await get("/api/approvals?status=pending");
      askCount.hidden = !pending.length;
      askCount.textContent = pending.length;
      if (!pending.length) {
        fill(asks, emptyState("You're all caught up.", "Risky actions pause here before they happen, and shadow-mode calls wait for your verdict."));
        return;
      }
      fill(asks, pending.map((a) => a.mode === "shadow" ? shadowCard(a) : gateCard(a)));
    }

    const askHead = (a, note) => h("div", { class: "ask__head" }, avatar(a.agent, { size: "sm" }),
      h("span", {}, h("strong", {}, AGENT_TITLES[a.agent]), ` ${note}`),
      a.run_id ? h("button", { class: "link", type: "button", onclick: () => go("runs", a.run_id) }, "Trace") : null);

    function gateCard(a) {
      const shown = { ...a.args };
      if (a.tool === "send_email") delete shown.to;
      return h("article", { class: "ask" },
        askHead(a, "asks for approval"),
        h("h3", { class: "ask__title" }, titleOf(a)),
        h("p", { class: "ask__why" }, a.reason),
        h("details", { class: "ask__details" }, h("summary", {}, "What will run"), kv(shown)),
        h("div", { class: "btn-row" },
          h("button", { class: "btn btn--primary btn--sm", type: "button", onclick: (e) => approve(a, e.currentTarget) }, "Approve"),
          h("button", { class: "btn btn--secondary btn--sm", type: "button", onclick: () => editDrawer(a) }, "Edit"),
          h("button", { class: "btn btn--quiet btn--sm", type: "button", onclick: () => rejectDrawer(a) }, "Reject")));
    }

    function shadowCard(a) {
      return h("article", { class: "ask ask--shadow" },
        askHead(a, "made a practice call"),
        h("h3", { class: "ask__title" }, `Would have: ${titleOf(a)}`),
        h("p", { class: "ask__why" }, "Nothing ran. Would you have done the same? Your answer builds its trust score."),
        h("details", { class: "ask__details" }, h("summary", {}, "Its call"), kv(a.args)),
        h("div", { class: "btn-row" },
          h("button", { class: "btn btn--primary btn--sm", type: "button", onclick: () => review(a, true) }, "Agree"),
          h("button", { class: "btn btn--secondary btn--sm", type: "button", onclick: () => reasonDrawer(a, "Disagree",
            "What should it have done instead?", (note) => review(a, false, note)) }, "Disagree")));
    }

    async function approve(a, button) {
      setLoading(button, true, "Running…");
      try {
        const r = await post(`/api/approvals/${a.id}/approve`, { reviewer: "ops.lead" });
        toast(r.status === "executed" ? `Approved: ${titleOf(a)}.` : `It could not run: ${r.result?.error}`);
      } catch (err) {
        toast(err.message);
        setLoading(button, false);
      }
      refresh();
    }

    function editDrawer(a) {
      const form = argsForm(a.args);
      const note = h("textarea", { class: "textarea", rows: 2, placeholder: "Why the change? The agent learns from it." });
      const run = h("button", { class: "btn btn--primary", type: "button", onclick: async () => {
        const args = form.values();
        d.close();
        try {
          const r = await post(`/api/approvals/${a.id}/approve`, { reviewer: "ops.lead", args, note: note.value });
          toast(r.status === "executed" ? "Approved with your changes. The agent keeps that as a lesson." : `It could not run: ${r.result?.error}`);
        } catch (err) {
          toast(err.message);
        }
        refresh();
      } }, "Approve with changes");
      const d = drawer({ title: `Edit: ${titleOf(a)}`, body: [
        h("p", { class: "muted" }, a.reason), form.node, field("Reason for the change", note)], actions: [run] });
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
        actions: [h("button", { class: "btn btn--primary", type: "button", onclick: async () => { d.close(); await onConfirm(note.value.trim()); } }, verb)] });
    }

    async function review(a, agree, note = "") {
      await post(`/api/approvals/${a.id}/review`, { reviewer: "ops.lead", agree, note });
      toast(agree ? "Agreed. That counts toward its trust." : "Noted. It counts against its trust, and your note becomes a lesson.");
      refresh();
    }

    // ---- composer ------------------------------------------------------------------------------------
    function composer() {
      const form = h("form", { class: "composer__form" },
        h("div", { class: "composer__row" },
          h("input", { class: "input", name: "sender", required: true, placeholder: "From: name@company.example", autocomplete: "off", "aria-label": "From" }),
          h("input", { class: "input", name: "subject", placeholder: "Subject", autocomplete: "off", "aria-label": "Subject" })),
        h("textarea", { class: "textarea", name: "body", rows: 4, required: true, "aria-label": "Message",
          placeholder: "Paste an email, an invoice or an enquiry" }),
        h("div", { class: "composer__foot" },
          h("div", { class: "scenario-list", "aria-label": "Examples" }),
          h("button", { class: "btn btn--primary btn--sm", type: "submit" }, "Send to the team")));
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const r = await post("/api/inbound", { sender: form.sender.value, subject: form.subject.value, body: form.body.value });
        form.reset();
        box.open = false;
        toast(r.autopilot ? "Sent. An agent picks it up in a moment." : "Sent. It waits in the inbox until you turn the autopilot on.");
        refresh();
      });
      get("/api/scenarios").then((items) => {
        const pick = h("select", { class: "select select--quiet", "aria-label": "Try an example" },
          h("option", { value: "" }, "Try an example…"), items.map((x, i) => h("option", { value: i }, x.title)));
        pick.addEventListener("change", () => {
          const x = items[pick.value];
          if (!x) return;
          form.sender.value = x.sender; form.subject.value = x.subject; form.body.value = x.body;
        });
        fill(form.querySelector(".scenario-list"), pick);
      });
      const box = h("details", { class: "composer" },
        h("summary", {}, icon("plus"), `Give ${possessive(currentClient().name)} team some work`), form);
      return box;
    }

    // ---- lifecycle ----------------------------------------------------------------------------------
    async function refresh() {
      try {
        await Promise.all([loadGreeting(), loadTeam(), loadStream(), loadAsks()]);
      } catch (err) {
        console.error(err);
      }
    }
    await refresh();
    return { refresh };
  },
};
