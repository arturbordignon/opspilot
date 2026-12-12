// Client settings: who the client is (agents read it), and the commercial terms (price book).
import { get, put } from "../lib/api.js";
import { fill, h } from "../lib/dom.js";
import { field, toast } from "../components/ui.js";
import { reloadClients } from "../main.js";

const KIND_TITLES = {
  ticket_resolved: "Ticket resolved end to end", ticket_assisted: "Ticket handled with a person",
  invoice_processed: "Invoice processed", invoice_exception: "Invoice exception caught", duplicate_blocked: "Duplicate invoice blocked",
  lead_qualified: "Lead qualified and routed", lead_nurtured: "Lead added to nurture", lead_screened: "Enquiry screened out",
};

export default {
  title: "Client settings",
  subtitle: (c) => `${c.name}: profile and commercial terms`,
  async mount(root) {
    const p = await get("/api/profile");
    const text = (key, attrs = {}) => h("input", { class: "input", value: p[key] ?? "", "data-key": key, ...attrs });
    const num = (value, attrs = {}) => h("input", { class: "input input--num", type: "number", step: "any", min: 0, value, ...attrs });

    const description = h("textarea", { class: "textarea", rows: 3, value: p.description, "data-key": "description" });
    const accent = h("input", { class: "input", type: "color", value: p.accent, "data-key": "accent", style: { width: "64px", padding: "2px" } });
    const hourly = num(p.hourly_rate, { "data-key": "hourly_rate" });
    const budget = num(p.daily_budget_usd, { "data-key": "daily_budget_usd" });
    const prices = Object.fromEntries(Object.keys(KIND_TITLES).map((k) => [k, num(p.price_book[k] ?? 0)]));
    const minutes = Object.fromEntries(Object.keys(KIND_TITLES).map((k) => [k, num(p.minutes_saved[k] ?? 0)]));
    const deals = { A: num(p.deal_value.A ?? 0), B: num(p.deal_value.B ?? 0) };

    const save = async (e) => {
      e.preventDefault();
      const body = {
        description: description.value, accent: accent.value,
        hourly_rate: Number(hourly.value), daily_budget_usd: Number(budget.value),
        price_book: Object.fromEntries(Object.entries(prices).map(([k, i]) => [k, Number(i.value)])),
        minutes_saved: Object.fromEntries(Object.entries(minutes).map(([k, i]) => [k, Number(i.value)])),
        deal_value: { A: Number(deals.A.value), B: Number(deals.B.value) },
      };
      root.querySelectorAll("input[data-key]").forEach((i) => { if (!(i.dataset.key in body)) body[i.dataset.key] = i.value; });
      try {
        await put("/api/profile", body);
        await reloadClients();
        toast("Saved. Agents use the new profile from their next case.");
      } catch (err) {
        toast(err.message);
      }
    };

    fill(root, h("form", { class: "grid-2", onsubmit: save },
      h("div", { class: "stack stack--lg" },
        h("section", { class: "panel stack" },
          h("div", { class: "panel__head" }, h("h2", {}, "Who they are"), h("p", {}, "Agents read this on every case.")),
          field("Business name", text("name", { required: true })),
          field("Industry", text("industry")),
          field("What they do", description, "Two sentences, in the client's own words."),
          field("Sign emails as", text("signoff")),
          field("Brand colour", accent, "Used for the client's monogram.")),
        h("section", { class: "panel stack" },
          h("div", { class: "panel__head" }, h("h2", {}, "Guardrails")),
          field("Daily AI budget", h("div", { class: "input-affix" }, h("span", {}, "$"), budget),
            "When today's model spend reaches this, the autopilot pauses itself for this client."),
          field("Loaded cost of an hour of desk work", h("div", { class: "input-affix" }, h("span", {}, "$"), hourly),
            "Turns hours saved into value in reports."))),
      h("div", { class: "stack stack--lg" },
        h("section", { class: "panel" },
          h("div", { class: "panel__head" }, h("h2", {}, "Price book"), h("p", {}, "What the agency bills per outcome.")),
          h("div", { class: "table-wrap" }, h("table", { class: "table" },
            h("thead", {}, h("tr", {}, h("th", {}, "Outcome"), h("th", { class: "num" }, "Price, $"), h("th", { class: "num" }, "Desk minutes it replaces"))),
            h("tbody", {}, Object.entries(KIND_TITLES).map(([k, title]) =>
              h("tr", {}, h("td", {}, title), h("td", { class: "num" }, prices[k]), h("td", { class: "num" }, minutes[k]))))))),
        h("section", { class: "panel stack" },
          h("div", { class: "panel__head" }, h("h2", {}, "Pipeline value"), h("p", {}, "Expected deal size per lead tier, for reporting.")),
          h("div", { class: "grid-2--even grid-2" }, field("Tier A", deals.A), field("Tier B", deals.B))),
        h("div", { class: "btn-row" }, h("button", { class: "btn btn--primary", type: "submit" }, "Save settings")))));
    return {};
  },
};
