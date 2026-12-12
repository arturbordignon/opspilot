// All clients: the agency's roster, this month's money per client, and onboarding a new one.
import { get, post } from "../lib/api.js";
import { fill, h } from "../lib/dom.js";
import { money, moneyShort, pct } from "../lib/format.js";
import { badge, drawer, field, monogram, table, toast } from "../components/ui.js";
import { go, reloadClients } from "../main.js";

const HEALTH = { healthy: "success", waiting: "warning", attention: "danger" };

export default {
  title: "All clients",
  subtitle: () => "Every business this agency runs agents for",
  async mount(root, param) {
    const data = await get("/api/agency");
    const t = data.totals;

    fill(root,
      h("p", { class: "ledger" }, `This month the agency ran agents for `, h("strong", {}, data.clients.length),
        ` clients: `, h("strong", {}, t.outcomes), " billable outcomes, ", h("strong", {}, money(t.billed_usd)), " billed at ",
        h("strong", {}, t.margin_pct == null ? "no" : pct(t.margin_pct, 1)), " margin, and ",
        h("strong", { class: "is-success" }, money(t.value_usd, 0)), " of value delivered to clients."),
      h("section", { class: "panel" },
        h("div", { class: "panel__head" }, h("h2", {}, "Clients"),
          h("button", { class: "btn btn--primary", type: "button", onclick: onboard }, "Add a client")),
        table(data.clients, [
          { key: "name", label: "Client", render: (c) => h("div", { class: "client-cell" }, monogram(c.name, c.accent),
            h("div", {}, h("strong", {}, c.name), h("small", {}, c.industry))) },
          { key: "health", label: "Health", render: (c) => h("div", { title: c.health_reason }, badge(c.health, HEALTH[c.health] || "neutral")) },
          { key: "autonomy", label: "Stations", render: (c) => h("span", { class: "lamps", title: Object.entries(c.autonomy).map(([a, l]) => `${a}: ${l}`).join(", ") },
            Object.values(c.autonomy).map((level) => h("span", { class: "lamp", "data-state": level === "shadow" ? "off" : level === "autonomous" ? "act" : "run" }))) },
          { key: "autopilot", label: "Autopilot", render: (c) => (c.autopilot ? "on" : "paused") },
          { key: "trust", label: "Trust", num: true, render: (c) => c.trust ?? "–" },
          { key: "pending", label: "Waiting", num: true },
          { key: "outcomes", label: "Outcomes", num: true },
          { key: "billed_usd", label: "Billed", num: true, render: (c) => money(c.billed_usd) },
          { key: "margin_pct", label: "Margin", num: true, render: (c) => (c.margin_pct == null ? "–" : pct(c.margin_pct)) },
          { key: "value_usd", label: "Value", num: true, render: (c) => money(c.value_usd, 0) },
          { key: "pipeline_usd", label: "Pipeline", num: true, render: (c) => moneyShort(c.pipeline_usd) },
          { key: "spent_today", label: "AI today", num: true, render: (c) => `${money(c.spent_today)} / ${money(c.daily_budget, 0)}` },
        ], { onRow: (c) => go("floor", "", c.slug),
          foot: { name: "Total", outcomes: t.outcomes, billed_usd: money(t.billed_usd), margin_pct: t.margin_pct == null ? "–" : pct(t.margin_pct),
            value_usd: money(t.value_usd, 0), pipeline_usd: moneyShort(t.pipeline_usd) } })));

    async function onboard() {
      const templates = await get("/api/templates");
      const name = h("input", { class: "input", required: true, placeholder: "Harbor Dental Group" });
      const slug = h("input", { class: "input", required: true, placeholder: "harbor-dental", pattern: "[a-z0-9][a-z0-9-]{1,39}" });
      const industry = h("input", { class: "input", placeholder: "Dental clinics" });
      const description = h("textarea", { class: "textarea", rows: 3, placeholder: "What the business does, in two sentences. The agents read this." });
      const signoff = h("input", { class: "input", placeholder: "Harbor Dental team" });
      const template = h("select", { class: "select" }, templates.map((x) => h("option", { value: x.key, selected: x.key === "blank" }, x.title)));
      name.addEventListener("input", () => {
        if (!slug.dataset.touched) slug.value = name.value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40);
      });
      slug.addEventListener("input", () => { slug.dataset.touched = "1"; });
      const create = h("button", { class: "btn btn--primary", type: "button", onclick: async () => {
        try {
          await post("/api/workspaces", { slug: slug.value, name: name.value, template: template.value, industry: industry.value,
            description: description.value, signoff: signoff.value });
          d.close();
          await reloadClients();
          toast(`${name.value} is ready. Its agents start in shadow mode; write its policy next.`);
          go("policy", "", slug.value);
        } catch (err) {
          toast(err.message);
        }
      } }, "Create client");
      const d = drawer({ title: "Add a client", body: [
        h("p", { class: "muted" }, "Each client gets its own database, mailbox, policy and A2A endpoint. Nothing is shared between clients."),
        field("Business name", name), field("Workspace id", slug, "Lowercase letters, digits and dashes. Used in links and the A2A URL."),
        field("Industry", industry), field("What they do", description), field("Sign emails as", signoff),
        field("Start from", template, "Blank gives empty systems with editable help articles. The demos come with data.")],
      actions: [create] });
    }

    if (param === "new") onboard();
    return {};
  },
};
