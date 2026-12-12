// Policy studio: limits the code enforces, house rules the agents follow, owners for hand-offs.
// Edit a draft, see the diff, run the what-if replay on the last 30 days, then publish.
import { del, get, post, put } from "../lib/api.js";
import { fill, h } from "../lib/dom.js";
import { AGENT_TITLES, ago, money } from "../lib/format.js";
import { currentClient } from "../lib/store.js";
import { badge, emptyState, field, setLoading, toast } from "../components/ui.js";

const LIMITS = [
  { key: "refund_assisted", label: "Refunds without review (assisted)", prefix: "$" },
  { key: "refund_autonomous", label: "Refunds without review (autonomous)", prefix: "$" },
  { key: "payment_assisted", label: "Payments without sign-off (assisted)", prefix: "$" },
  { key: "payment_autonomous", label: "Payments without sign-off (autonomous)", prefix: "$" },
  { key: "price_tolerance", label: "Invoice price tolerance", suffix: "%", scale: 100 },
  { key: "sla_minutes", label: "Ticket counts as overdue after", suffix: "min" },
  { key: "lead_followup_hours", label: "Lead counts as stale after", suffix: "h" },
];
const OWNERS = [
  { key: "support_escalation", label: "Support escalations go to" },
  { key: "ap", label: "Invoice problems go to" },
  { key: "tier_a", label: "Tier A leads go to" },
  { key: "tier_b", label: "Tier B leads go to" },
];

const flatten = (obj, prefix = "") => Object.entries(obj).reduce((acc, [k, v]) => {
  const key = prefix ? `${prefix}.${k}` : k;
  return v && typeof v === "object" && !Array.isArray(v) ? { ...acc, ...flatten(v, key) } : { ...acc, [key]: v };
}, {});

function diff(before, after) {
  const a = flatten(before), b = flatten(after);
  return [...new Set([...Object.keys(a), ...Object.keys(b)])].sort()
    .filter((k) => JSON.stringify(a[k]) !== JSON.stringify(b[k]))
    .map((k) => ({ field: k, before: a[k], after: b[k] }));
}

const show = (v) => Array.isArray(v) ? (v.length ? v.map((x) => `• ${x}`).join("\n") : "none") : String(v ?? "none");

export default {
  title: "Policy",
  subtitle: (c) => `The rules ${c.name}'s agents work by: edit, test against history, publish`,
  async mount(root) {
    let data, live, work;

    const editor = h("div", { class: "stack stack--lg" });
    const side = h("div", { class: "stack stack--lg" });
    fill(root, h("div", { class: "grid-2" }, editor, side));

    async function load() {
      data = await get("/api/policy");
      live = data.active.body;
      work = structuredClone(data.draft?.body || live);
      render();
    }

    function render() {
      fill(editor,
        h("section", { class: "panel" },
          h("div", { class: "panel__head" }, h("h2", {}, "Limits"), h("p", {}, "Hard edges. Enforced by code, never by prompt.")),
          h("div", { class: "limits" }, LIMITS.map(limitInput))),
        h("section", { class: "panel" },
          h("div", { class: "panel__head" }, h("h2", {}, "House rules"),
            h("p", {}, `Plain language, written by ${currentClient().name}. Agents follow them on every case.`)),
          h("div", { class: "rules" }, ["support", "invoices", "leads"].map(rulesEditor))),
        h("section", { class: "panel" },
          h("div", { class: "panel__head" }, h("h2", {}, "Owners"), h("p", {}, "Where hand-offs land.")),
          h("div", { class: "limits" }, OWNERS.map(ownerInput))));
      renderSide();
    }

    function limitInput(def) {
      const scale = def.scale || 1;
      const input = h("input", { class: "input input--num", type: "number", step: "any", min: 0,
        value: +(work.limits[def.key] * scale).toFixed(4) });
      const sync = () => {
        input.classList.toggle("is-changed", work.limits[def.key] !== live.limits[def.key]);
      };
      input.addEventListener("input", () => {
        work.limits[def.key] = Number(input.value) / scale;
        sync();
        renderSide();
      });
      sync();
      return field(def.label, h("div", { class: "input-affix" }, def.prefix ? h("span", {}, def.prefix) : null, input,
        def.suffix ? h("span", {}, def.suffix) : null), `Live: ${def.prefix || ""}${+(live.limits[def.key] * scale).toFixed(4)}${def.suffix ? ` ${def.suffix}` : ""}`);
    }

    function ownerInput(def) {
      const input = h("input", { class: "input", value: work.owners[def.key] });
      input.addEventListener("input", () => {
        work.owners[def.key] = input.value;
        input.classList.toggle("is-changed", input.value !== live.owners[def.key]);
        renderSide();
      });
      return field(def.label, input);
    }

    function rulesEditor(agent) {
      const list = h("div", { class: "rule-list" });
      const draw = () => fill(list, (work.rules[agent] || []).map((rule, i) => {
        const area = h("textarea", { class: `textarea ${(live.rules[agent] || [])[i] === rule ? "" : "is-changed"}`, rows: 2, value: rule });
        area.addEventListener("input", () => {
          work.rules[agent][i] = area.value;
          area.classList.toggle("is-changed", (live.rules[agent] || [])[i] !== area.value);
          renderSide();
        });
        return h("div", { class: "rule-item" }, area,
          h("button", { class: "btn btn--quiet btn--sm", type: "button", "aria-label": "Remove rule",
            onclick: () => { work.rules[agent].splice(i, 1); draw(); renderSide(); } }, "Remove"));
      }), h("div", {}, h("button", { class: "btn btn--secondary btn--sm", type: "button",
        onclick: () => { (work.rules[agent] ||= []).push(""); draw(); list.querySelector("textarea:last-of-type")?.focus(); } }, "Add a rule")));
      draw();
      return h("div", { class: "stack" }, h("h3", {}, AGENT_TITLES[agent]), list);
    }

    // ---- side: changes, simulation, publish, history ----------------------------------------
    const sim = h("div", { class: "stack" });

    function renderSide() {
      const changes = diff(live, work);
      fill(side,
        h("section", { class: "panel" },
          h("div", { class: "panel__head" }, h("h2", {}, "Changes"),
            changes.length ? badge(`${changes.length} unpublished`, "warning") : badge("matches live", "success")),
          changes.length ? h("div", { class: "diff" }, changes.map((c) => h("div", { class: "diff__row" },
            h("span", { class: "diff__field" }, c.field),
            h("span", { class: "diff__values" }, h("span", { class: "diff__before" }, show(c.before)), h("span", { class: "diff__after" }, show(c.after))))))
            : h("p", { class: "muted" }, "Edit a limit, a rule or an owner to start a draft."),
          h("div", { class: "btn-row", style: { marginTop: "var(--space-4)" } },
            h("button", { class: "btn btn--secondary", type: "button", disabled: !changes.length, onclick: simulate }, "Test on the last 30 days"),
            h("button", { class: "btn btn--primary", type: "button", disabled: !changes.length, onclick: publish }, "Publish"),
            data.draft || changes.length ? h("button", { class: "btn btn--quiet", type: "button", onclick: discard }, "Discard") : null)),
        h("section", { class: "panel" }, h("div", { class: "panel__head" }, h("h2", {}, "What-if replay"),
          h("p", {}, "Past actions, re-checked under the draft. No model calls.")), sim),
        h("section", { class: "panel" }, h("div", { class: "panel__head" }, h("h2", {}, "History")), history()));
    }

    function history() {
      if (!data.versions.length) return emptyState("No versions yet.");
      return h("div", { class: "version-list" }, data.versions.map((v) => h("div", { class: "version" },
        h("strong", { class: "num" }, `v${v.id}`),
        h("span", {}, v.note || "No note", h("div", { class: "subtle", style: { fontSize: "var(--text-xs)" } },
          `${v.author}, ${ago(v.published_at || v.created_at)}`)),
        v.status === "published" ? badge("live", "accent")
          : h("button", { class: "btn btn--quiet btn--sm", type: "button", onclick: () => rollback(v.id) }, "Roll back"))));
    }

    async function simulate(e) {
      const button = e.currentTarget;
      setLoading(button, true, "Replaying…");
      try {
        const r = await post("/api/policy/simulate", { body: work });
        const moneyDelta = r.money_without_review.after - r.money_without_review.before;
        fill(sim,
          h("div", { class: "sim-grid" },
            simCell("Actions replayed", r.actions, `last ${r.days} days`),
            simCell("Held for a person", r.held_after, `${r.held_after - r.held_before >= 0 ? "+" : ""}${r.held_after - r.held_before} vs live`),
            simCell("Money without review", money(r.money_without_review.after, 0),
              `${moneyDelta >= 0 ? "+" : "−"}${money(Math.abs(moneyDelta), 0)} vs live`)),
          r.changed
            ? h("div", { class: `callout ${moneyDelta > 0 ? "callout--warning" : ""}` },
              h("strong", {}, `${r.changed} past action${r.changed === 1 ? "" : "s"} would have gone differently. `),
              r.examples.slice(0, 4).map((x) => h("div", {}, `${AGENT_TITLES[x.agent]}: ${x.tool.replaceAll("_", " ")}${x.amount ? ` (${money(x.amount)})` : ""} would be ${x.after === "auto" ? "done automatically" : x.after === "held" ? "held for a person" : "only recorded"} instead of ${x.before === "auto" ? "done automatically" : x.before === "held" ? "held" : "recorded"}.`)))
            : h("div", { class: "callout callout--success" }, "No past action would have gone differently."));
      } catch (err) {
        toast(err.message);
      }
      setLoading(button, false);
    }
    const simCell = (label, value, delta) => h("div", { class: "sim-cell" }, h("div", { class: "sim-cell__label" }, label),
      h("div", { class: "sim-cell__value" }, value), h("div", { class: "sim-cell__delta" }, delta));

    async function publish() {
      try {
        const note = prompt("What changed and why? (kept in the policy history)") ?? "";
        await put("/api/policy/draft", { body: work, author: "ops.lead", note });
        await post("/api/policy/publish", { author: "ops.lead", note });
        toast("Published. Agents use it from their next case.");
        fill(sim);
        await load();
      } catch (err) {
        toast(err.message);
      }
    }
    async function discard() {
      await del("/api/policy/draft");
      fill(sim);
      await load();
      toast("Draft discarded.");
    }
    async function rollback(id) {
      await post(`/api/policy/rollback/${id}`, { author: "ops.lead" });
      toast(`Rolled back to v${id}.`);
      await load();
    }

    await load();
    return {};
  },
};
