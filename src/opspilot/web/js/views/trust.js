// Agents and trust: how much each agent has earned, the evidence, and what people taught it.
import { get, post, put } from "../lib/api.js";
import { fill, h } from "../lib/dom.js";
import { AGENT_TITLES, ago, LEVEL_TITLES, LEVELS, pct, plural } from "../lib/format.js";
import { avatar, badge, drawer, emptyState, field, meter, segmented, toast, toggle } from "../components/ui.js";

const SOURCE_TITLES = { edit: "Edited before approval", rejection: "Rejected", shadow: "Shadow disagreement", manual: "Written by a person" };

export default {
  title: "Agents and trust",
  subtitle: () => "Autonomy is earned from evidence and lost automatically",
  async mount(root) {
    const cards = h("div", { class: "grid-3" });
    const lessonsBox = h("section", { class: "panel" });
    fill(root, h("p", { class: "ledger" }, "Every decision a person makes about an agent's work is evidence. ",
      "Agreements and approvals build trust; corrections lower it, become lessons the agent reads, and three in a row trip the ",
      h("strong", {}, "circuit breaker"), "."), cards, lessonsBox);

    async function loadCards() {
      const agents = await get("/api/trust");
      fill(cards, agents.map(card));
    }

    function card(t) {
      const tone = t.score == null ? "accent" : t.score >= 90 ? "success" : t.score >= 75 ? "accent" : t.score >= 60 ? "warning" : "danger";
      const state = t.breaker ? "stopped" : t.recommendation && LEVELS.indexOf(t.recommendation) < LEVELS.indexOf(t.level) ? "waiting" : "idle";
      const levelTone = { shadow: "neutral", assisted: "accent", autonomous: "success" }[t.level];
      return h("section", { class: "panel trust-card" },
        h("div", { class: "trust-card__plate" },
          h("div", { class: "row" }, avatar(t.agent, { size: "lg", state }), h("h2", {}, AGENT_TITLES[t.agent]),
            h("span", { style: { marginLeft: "auto" } }, badge(LEVEL_TITLES[t.level], levelTone))),
          h("div", { class: "counter" },
            h("div", { class: "counter__figure" }, h("span", { class: `counter__value ${t.score == null ? "is-dim" : ""}` }, t.score ?? "–"),
              h("span", { class: "counter__label" }, t.score == null ? "No reviewed decisions yet" : "Trust"))),
          meter(t.score ?? 0, { tone, marks: [80, 90, 95], legend: ["0", "demote below 80", "promote at 90 and 95"] })),
        h("div", { class: "trust-card__body" },
        h("div", { class: "evidence" },
          h("div", {}, h("span", {}, "Reviewed"), h("strong", {}, t.reviewed)),
          h("div", {}, h("span", {}, "Accepted"), h("strong", {}, t.accepted)),
          h("div", {}, h("span", {}, "Edited"), h("strong", {}, t.edited)),
          h("div", {}, h("span", {}, "Corrected"), h("strong", {}, t.corrected))),
        h("p", { class: "muted", style: { fontSize: "var(--text-sm)" } },
          `Acceptance ${pct(t.acceptance)}, run failures ${pct(t.failure_rate)} over ${plural(t.runs, "run")} in 30 days.`),
        t.breaker ? h("div", { class: "callout callout--danger" }, h("strong", {}, "Circuit breaker: "),
          `moved from ${t.breaker.from} to ${t.breaker.to} because ${t.breaker.reason}.`) : null,
        t.recommendation
          ? h("div", { class: `callout ${LEVELS.indexOf(t.recommendation) < LEVELS.indexOf(t.level) ? "callout--warning" : "callout--success"}` },
            h("strong", {}, `Recommend ${LEVEL_TITLES[t.recommendation].toLowerCase()}. `), t.reason, " ",
            h("button", { class: "link", type: "button", onclick: () => setLevel(t.agent, t.recommendation) }, `Move to ${t.recommendation}`))
          : h("div", { class: "callout" }, t.reason),
        segmented(LEVELS.map((v) => ({ value: v, label: LEVEL_TITLES[v] })), t.level, (level) => setLevel(t.agent, level),
          { label: `${AGENT_TITLES[t.agent]} autonomy` })));
    }

    async function setLevel(agent, level) {
      await put(`/api/autonomy/${agent}`, { level });
      toast(`${AGENT_TITLES[agent]} is now ${level}.`);
      loadCards();
    }

    async function loadLessons() {
      const items = await get("/api/lessons");
      const agent = h("select", { class: "select" }, ["support", "invoices", "leads"].map((a) => h("option", { value: a }, AGENT_TITLES[a])));
      const text = h("textarea", { class: "textarea", rows: 2, placeholder: "For example: hotel groups always get a call before any email." });
      fill(lessonsBox,
        h("div", { class: "panel__head" }, h("h2", {}, "Lessons"),
          h("p", {}, "The latest active lessons go into each agent's instructions on every case.")),
        items.length ? h("div", {}, items.map(lessonRow)) : emptyState("No lessons yet.",
          "Reject an action with a reason, edit one before approving, or disagree with a shadow call, and it appears here."),
        h("hr"),
        h("form", { class: "grid-2", style: { alignItems: "end" }, onsubmit: async (e) => {
          e.preventDefault();
          await post("/api/lessons", { agent: agent.value, correction: text.value });
          toast(`Added. ${AGENT_TITLES[agent.value]} reads it from the next case.`);
          loadLessons();
        } }, field("Teach an agent directly", text), h("div", { class: "row" }, agent, h("button", { class: "btn btn--primary", type: "submit" }, "Add lesson"))));
    }

    function lessonRow(x) {
      return h("div", { class: `lesson ${x.active ? "" : "is-off"}` },
        h("div", {}, h("div", { class: "lesson__when" }, `${AGENT_TITLES[x.agent]}, ${SOURCE_TITLES[x.source] || x.source}, ${ago(x.created_at)}`),
          h("div", { class: "lesson__text" }, h("span", { class: "muted" }, `When ${x.situation}: `), x.correction),
          x.approval_id ? h("button", { class: "link", type: "button", onclick: () => evalCase(x.id) }, "Draft an eval case") : null),
        toggle(x.active, async (on) => { await put(`/api/lessons/${x.id}`, { active: on }); loadLessons(); }, "Use this lesson"));
    }

    async function evalCase(id) {
      const c = await get(`/api/lessons/${id}/eval-case`);
      drawer({ title: "Draft eval case", body: [
        h("p", { class: "muted" }, "Check the expectations, then add it to evals/cases.json so this mistake is tested on every change."),
        h("pre", { style: { maxHeight: "none" } }, JSON.stringify(c, null, 2))],
      actions: [h("button", { class: "btn btn--primary", type: "button",
        onclick: () => navigator.clipboard.writeText(JSON.stringify(c, null, 2)).then(() => toast("Copied.")) }, "Copy JSON")] });
    }

    await Promise.all([loadCards(), loadLessons()]);
    return { refresh: loadCards };
  },
};
