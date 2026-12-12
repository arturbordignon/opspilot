// Value and billing: what the agents delivered for this client, what it cost, what to bill.
import { get, href } from "../lib/api.js";
import { fill, h } from "../lib/dom.js";
import { ago, AGENT_TITLES, money, moneyShort, pct } from "../lib/format.js";
import { currentClient } from "../lib/store.js";
import { emptyState, field, table } from "../components/ui.js";
import { go } from "../main.js";

export default {
  title: "Value and billing",
  subtitle: (c) => `What ${c.name} got, what it cost, and the statement to send`,
  async mount(root, param) {
    const month = param || new Date().toISOString().slice(0, 7);
    const picker = h("input", { class: "input", type: "month", value: month, style: { width: "auto" } });
    picker.addEventListener("change", () => go("value", picker.value));

    const [v, outcomes] = await Promise.all([get(`/api/value?month=${month}`), get("/api/outcomes?limit=25")]);
    const client = currentClient().name;

    const sentence = v.outcomes
      ? h("p", { class: "ledger" }, `In ${new Date(`${month}-01T00:00:00`).toLocaleDateString(undefined, { month: "long", year: "numeric" })}, the agents closed `,
        h("strong", {}, v.outcomes), ` billable outcomes for ${client}. That's `, h("strong", {}, money(v.billed_usd)), " to bill, against ",
        h("strong", {}, money(v.ai_cost_usd, 2)), " in AI cost. It delivered ", h("strong", { class: "is-success" }, money(v.value_usd, 0)),
        " in value", v.roi ? [", ", h("strong", {}, `${v.roi}×`), " what it costs the client"] : "", ".")
      : h("p", { class: "ledger" }, `No billable outcomes for ${client} in ${month} yet.`);

    const band = h("div", { class: "value-band" },
      h("div", {}, h("span", {}, "Billed"), h("strong", {}, money(v.billed_usd)), h("small", {}, `${v.outcomes} outcomes`)),
      h("div", {}, h("span", {}, "Agency margin"), h("strong", {}, money(v.margin_usd)),
        h("small", {}, v.margin_pct == null ? "no revenue yet" : `${pct(v.margin_pct, 1)} after ${money(v.ai_cost_usd, 2)} AI cost`)),
      h("div", {}, h("span", {}, "Value to the client"), h("strong", {}, money(v.value_usd, 0)),
        h("small", {}, `${v.hours_saved} h saved, ${money(v.money_protected_usd, 0)} protected`)),
      h("div", {}, h("span", {}, "Pipeline created"), h("strong", {}, moneyShort(v.pipeline_usd)), h("small", {}, "qualified leads, not in ROI")));

    const statement = h("section", { class: "panel" },
      h("div", { class: "panel__head" }, h("h2", {}, "Statement"),
        h("div", { class: "btn-row" },
          h("a", { class: "btn btn--secondary btn--sm", href: href(`/api/statement?month=${month}`), target: "_blank", rel: "noopener" }, "Open as Markdown"),
          h("a", { class: "btn btn--secondary btn--sm", href: href(`/api/statement?month=${month}&format=csv`), download: `${currentClient().slug}-${month}.csv` }, "Download CSV"))),
      table(v.lines, [
        { key: "label", label: "Outcome" },
        { key: "count", label: "Count", num: true },
        { key: "unit_price", label: "Unit price", num: true, render: (r) => money(r.unit_price) },
        { key: "billed", label: "Amount", num: true, render: (r) => money(r.billed) },
      ], { foot: { label: "Total", count: v.outcomes, unit_price: "", billed: money(v.billed_usd) },
        empty: "Nothing to bill this month yet." }),
      h("p", { class: "subtle", style: { marginTop: "var(--space-3)", fontSize: "var(--text-sm)" } },
        "Prices come from this client's price book in ", h("a", { href: `#/${currentClient().slug}/settings` }, "client settings"), "."));

    const recent = h("section", { class: "panel" },
      h("div", { class: "panel__head" }, h("h2", {}, "Latest outcomes")),
      outcomes.length ? table(outcomes, [
        { key: "label", label: "Outcome" },
        { key: "agent", label: "Agent", render: (r) => AGENT_TITLES[r.agent] },
        { key: "billable_usd", label: "Billed", num: true, render: (r) => money(r.billable_usd) },
        { key: "money_protected_usd", label: "Protected", num: true, render: (r) => r.money_protected_usd ? money(r.money_protected_usd, 0) : "" },
        { key: "created_at", label: "When", render: (r) => ago(r.created_at) },
      ], { onRow: (r) => go("runs", r.run_id) }) : emptyState("No outcomes yet."));

    fill(root, h("div", { class: "row row--between" }, field("Month", picker)), sentence, band,
      h("div", { class: "grid-2" }, statement, recent));
    return {};
  },
};
