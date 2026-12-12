// Runs: every agent run, and its full trace: each model call, each tool call, what it cost.
import { get } from "../lib/api.js";
import { fill, h } from "../lib/dom.js";
import { AGENT_TITLES, money, ms, parseJSON, pretty } from "../lib/format.js";
import { store } from "../lib/store.js";
import { avatar, emptyState, kv, statusBadge, table } from "../components/ui.js";
import { go } from "../main.js";

const KIND_NAMES = { llm: "Model", tool: "Tool", approval: "Held for a person", simulated: "Shadow, not executed",
  outcome: "Outcome", error: "Error" };

export default {
  title: "Runs",
  subtitle: (c) => `Every decision the agents made for ${c.name}, step by step`,
  async mount(root, param) {
    const list = h("div", { class: "panel" });
    const trace = h("div", { class: "panel" });
    fill(root, h("div", { class: "grid-2", style: { gridTemplateColumns: "minmax(0, 5fr) minmax(0, 7fr)" } }, list, trace));
    const selected = param ? Number(param) : null;

    async function loadList() {
      const rows = await get("/api/runs");
      fill(list, h("div", { class: "panel__head" }, h("h2", {}, "Agent runs"), h("p", {}, `${rows.length} recorded`)),
        table(rows, [
          { key: "id", label: "Run" },
          { key: "agent", label: "Agent", render: (r) => h("span", { class: "agent-cell" }, avatar(r.agent, { size: "sm" }),
          AGENT_TITLES[r.agent] || r.agent) },
          { key: "status", label: "State", render: (r) => statusBadge(r.status) },
          { key: "channel", label: "Started by", render: (r) => (r.channel || "").replace("mission:", "mission ") },
          { key: "cost_usd", label: "Cost", num: true, render: (r) => money(r.cost_usd, 4) },
          { key: "duration_ms", label: "Time", num: true, render: (r) => ms(r.duration_ms) },
        ], { onRow: (r) => go("runs", r.id), selected, empty: "No runs yet." }));
    }

    function step(s) {
      const input = parseJSON(s.input), output = parseJSON(s.output);
      let body;
      if (s.kind === "llm") {
        body = [output?.text ? h("p", { class: "timeline__text" }, output.text) : null,
          output?.tool_calls?.length ? h("p", { class: "timeline__text" }, `Calls ${output.tool_calls.map((c) => c.name).join(", ")}`) : null];
      } else if (s.kind === "outcome") {
        body = h("pre", {}, pretty(input));
      } else {
        body = [input && input !== "null" ? h("details", {}, h("summary", {}, "Arguments"), h("pre", {}, pretty(input))) : null,
          h("details", { open: s.kind !== "tool" || s.is_error ? true : null }, h("summary", {}, "Result"), h("pre", {}, pretty(output)))];
      }
      return h("li", { class: `timeline__item ${s.is_error ? "is-error" : ""}`, "data-kind": s.kind },
        h("div", { class: "timeline__head" }, h("span", { class: "timeline__kind" }, KIND_NAMES[s.kind] || s.kind),
          h("span", { class: "timeline__name" }, s.name),
          h("span", { class: "timeline__meta" }, s.kind === "llm"
            ? `${s.input_tokens.toLocaleString()} in, ${s.output_tokens.toLocaleString()} out, ${ms(s.duration_ms)}` : ms(s.duration_ms))),
        body);
    }

    async function loadTrace() {
      if (!selected) {
        fill(trace, emptyState("Pick a run.", "You'll see what the agent was given, every call it made, and what it cost."));
        return;
      }
      const run = await get(`/api/runs/${selected}`);
      fill(trace,
        h("div", { class: "panel__head" }, h("h2", {}, `Run ${run.id}: ${AGENT_TITLES[run.agent] || run.agent}`), statusBadge(run.status)),
        h("p", { class: "muted num" }, `${run.input_tokens.toLocaleString()} input and ${run.output_tokens.toLocaleString()} output tokens, ${money(run.cost_usd, 4)}, ${ms(run.duration_ms)}`),
        h("div", { class: "row", style: { marginTop: "var(--space-2)" } },
          run.parent_id ? h("a", { href: `#/${store.client}/runs/${run.parent_id}` }, `Router run ${run.parent_id}`) : null,
          run.children.map((c) => h("a", { href: `#/${store.client}/runs/${c.id}` }, `${AGENT_TITLES[c.agent]} run ${c.id}`))),
        h("details", {}, h("summary", {}, "What the agent was given"), h("pre", {}, run.input)),
        run.error ? h("div", { class: "callout callout--danger" }, run.error) : null,
        run.outcome ? h("div", { class: "callout callout--success", style: { marginTop: "var(--space-3)" } },
          h("h4", { style: { marginBottom: "var(--space-2)" } }, "Outcome"), kv(run.outcome)) : null,
        h("ol", { class: "timeline" }, run.steps.map(step)));
    }

    await Promise.all([loadList(), loadTrace()]);
    return { refresh: loadList };
  },
};
