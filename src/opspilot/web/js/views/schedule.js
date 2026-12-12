// Schedule: work the system starts on its own, and the analyst's latest briefing.
import { get, post, put } from "../lib/api.js";
import { fill, h } from "../lib/dom.js";
import { emptyState, toggle, toast } from "../components/ui.js";
import { go } from "../main.js";

const every = (s) => (s >= 3600 ? `every ${s / 3600} h` : `every ${Math.round(s / 60)} min`);

export default {
  title: "Schedule",
  subtitle: (c) => `What runs for ${c.name} without anyone asking`,
  async mount(root) {
    const missions = h("section", { class: "panel" });
    const memo = h("article", { class: "panel memo" });
    fill(root, h("div", { class: "grid-2" }, missions, memo));

    async function load() {
      const [list, brief] = await Promise.all([get("/api/missions"), get("/api/briefing")]);
      fill(missions, h("div", { class: "panel__head" }, h("h2", {}, "Missions"), h("p", {}, "Each one runs inside this client's policy.")),
        list.map((m) => h("div", { class: "mission" },
          h("h3", {}, m.title), h("p", {}, m.description),
          h("p", { class: "when" }, [every(m.interval_s), m.uses_model ? ", uses the model" : ", no model calls",
            m.enabled && m.next_run_in_s != null ? `, next in ${Math.ceil(m.next_run_in_s / 60)} min` : "",
            m.last_result ? `. Last: ${m.last_result}` : ""].join("")),
          h("div", { class: "mission__actions" },
            h("button", { class: "btn btn--secondary btn--sm", type: "button", onclick: async () => {
              await post(`/api/missions/${m.name}/run`);
              toast(`${m.title} started.`);
              setTimeout(load, 1500);
            } }, "Run now"),
            toggle(m.enabled, async (on) => { await put(`/api/missions/${m.name}`, { enabled: on }); load(); }, `${m.title} on schedule`)))));

      if (!brief) {
        fill(memo, emptyState("No briefing yet.", "Run the ops briefing mission and the analyst agent writes one from the traces."));
        return;
      }
      const c = brief.content;
      fill(memo, h("p", { class: "subtle", style: { fontSize: "var(--text-sm)" } }, `Ops briefing, ${new Date(brief.created_at).toLocaleString()}`),
        h("h2", {}, brief.headline),
        h("h4", {}, "Going well"), h("ul", {}, c.highlights.map((x) => h("li", {}, x))),
        h("h4", {}, "Needs attention"), h("ul", { class: "risks" }, c.risks.map((x) => h("li", {}, x))),
        h("h4", {}, "Recommended changes"), h("ul", { class: "recs" }, c.recommendations.map((x) => h("li", {}, x))),
        brief.run_id ? h("p", { style: { marginTop: "var(--space-4)" } },
          h("button", { class: "link", type: "button", onclick: () => go("runs", brief.run_id) }, "See how it was written")) : null);
    }

    await load();
    return { refresh: load };
  },
};
