// Renders the Tandem style guide from the live CSS tokens, using the real components.
import { $, fill, h } from "./lib/dom.js";
import { icon } from "./components/icons.js";
import { avatar, badge, emptyState, field, kv, meter, monogram, segmented, table, toast, toggle } from "./components/ui.js";

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const ROLES = ["--bg", "--surface", "--surface-raised", "--surface-sunken", "--border", "--border-strong", "--text", "--text-muted",
  "--text-subtle", "--accent", "--accent-soft", "--success", "--warning", "--danger", "--success-soft", "--warning-soft", "--danger-soft",
  "--agent-support", "--agent-invoices", "--agent-leads", "--agent-analyst"];
const PRIMITIVES = ["gray-0", "gray-50", "gray-100", "gray-200", "gray-400", "gray-600", "gray-800", "gray-900", "gray-950",
  "indigo-50", "indigo-100", "indigo-400", "indigo-500", "green-500", "amber-500", "red-500"].map((n) => `--${n}`);
const TYPE = [["--text-numeral", "Metric"], ["--text-3xl", "Display"], ["--text-2xl", "Greeting"], ["--text-xl", "Report sentence"],
  ["--text-lg", "Card title"], ["--text-md", "Body"], ["--text-sm", "Secondary text"], ["--text-xs", "Labels and meta"]];
const SPACE = ["--space-1", "--space-2", "--space-3", "--space-4", "--space-5", "--space-6", "--space-8", "--space-10", "--space-12"];
const RADII = ["--radius-sm", "--radius-md", "--radius-lg", "--radius-xl"];
const MOTION = [["--duration-quick", "hover, press"], ["--duration-state", "a control changes state"],
  ["--duration-layout", "something changes place"], ["--duration-travel", "a long transition"]];

function swatch(name) {
  return h("div", { class: "swatch" }, h("div", { class: "swatch__chip", style: { background: `var(${name})` } }),
    h("div", {}, h("strong", {}, name.replace("--", "")), h("code", {}, css(name))));
}

function render() {
  fill($("#agents"), [["support", "working", "Support, working"], ["invoices", "waiting", "Accounts payable, waiting"],
    ["leads", "idle", "Sales, ready"], ["analyst", "stopped", "Analyst, stopped"], ["router", null, "Router"]]
    .map(([agent, state, text]) => h("div", { class: "agent-demo" }, avatar(agent, { size: "lg", state }), text)));
  fill($("#case"), sampleCase());
  fill($("#roles"), ROLES.map(swatch));
  fill($("#primitives"), PRIMITIVES.map(swatch));
  fill($("#type"), TYPE.map(([token, use]) => h("div", { class: "scale-row" },
    h("code", {}, `${token.replace("--", "")} ${Math.round(parseFloat(css(token)) * 16)}px`),
    h("span", { style: { fontSize: `var(${token})`, lineHeight: 1.2, letterSpacing: parseFloat(css(token)) >= 1.25 ? "-0.02em" : null,
      fontWeight: parseFloat(css(token)) >= 1.25 ? 600 : null } }, token === "--text-numeral" ? "$10.95" : `${use}: refund held for you`))));
  fill($("#space"), SPACE.map((t) => h("div", { class: "scale-row" }, h("code", {}, `${t.replace("--", "")} ${css(t)}`),
    h("div", { class: "space-bar", style: { width: `var(${t})` } }))));
  fill($("#radius"), RADII.map((t) => h("div", { class: "stack", style: { gap: "4px" } },
    h("div", { class: "radius-box", style: { borderRadius: `var(${t})` } }), h("code", { class: "subtle" }, `${t.replace("--", "")} ${css(t)}`))));
  fill($("#motion"), MOTION.map(([t, use]) => h("div", { class: "scale-row" }, h("code", {}, `${t.replace("--", "")} ${css(t)}`), h("span", {}, use))));
}

function sampleCase() {
  const steps = [["done", "check", "Routed to Support: damaged order, wants a refund"], ["done", "check", "Found Sofia Ramirez with 1 order"],
    ["thought", "thought", "O-1003 is $149, under $200, so KB-02 allows a refund without a return."],
    ["held", "pause", "Refund of $149.00 on O-1003 is waiting for you"], ["done", "check", "Replied to the customer"]];
  return h("article", { class: "case", "data-pending": "true" },
    h("header", { class: "case__head" }, avatar("support", { size: "sm" }),
      h("div", { class: "case__title" }, h("h3", {}, "Plates arrived broken"),
        h("p", { class: "case__meta" }, h("span", {}, "sofia.r@example.com"), h("span", {}, "2 min ago"))),
      h("span", { class: "case-state case-state--wait" }, "Needs you")),
    h("ol", { class: "steps" }, steps.map(([state, glyph, text]) => h("li", { class: `step step--${state}` },
      h("span", { class: "step__icon" }, icon(glyph)), h("span", { class: "step__text" }, text)))),
    h("p", { class: "case__summary" }, "Refund requested under KB-02 and the customer told it's on its way."));
}

function components() {
  let level = "assisted";
  const dial = h("div");
  const drawDial = () => fill(dial, segmented(["shadow", "assisted", "autonomous"].map((v) => ({ value: v, label: v[0].toUpperCase() + v.slice(1) })),
    level, (v) => { level = v; drawDial(); }, { label: "Autonomy" }));
  drawDial();
  let on = true;
  const sw = h("div");
  const drawSwitch = () => fill(sw, h("div", { class: "row" }, toggle(on, (v) => { on = v; drawSwitch(); }, "Example"), on ? "On schedule" : "Paused"));
  drawSwitch();

  const demo = (title, ...body) => h("div", { class: "panel stack" }, h("h3", {}, title), body);
  fill($("#components"),
    demo("Buttons", h("div", { class: "btn-row" },
      h("button", { class: "btn btn--primary", onclick: () => toast("That's a toast.") }, "Approve"),
      h("button", { class: "btn btn--secondary" }, "Edit"),
      h("button", { class: "btn btn--danger" }, "Reject"),
      h("button", { class: "btn btn--quiet" }, "Discard"),
      h("button", { class: "btn btn--primary", disabled: true }, "Disabled")),
    h("div", { class: "btn-row" }, h("button", { class: "btn btn--secondary btn--sm" }, "Small"), h("button", { class: "link" }, "Text link"))),
    demo("Badges", h("div", { class: "btn-row" }, badge("completed", "success"), badge("working", "accent", { live: true }),
      badge("pending", "warning"), badge("failed", "danger"), badge("queued"), badge("Assisted", "accent", { dot: false }))),
    demo("Segmented control", dial, h("p", { class: "subtle" }, "Used for autonomy. The thumb's colour follows the level.")),
    demo("Switch", sw),
    demo("Fields", field("Refunds without review", h("div", { class: "input-affix" }, h("span", {}, "$"),
      h("input", { class: "input input--num", value: "50" })), "Live: $50"),
    field("Changed value", h("input", { class: "input is-changed", value: "200" })),
    field("House rule", h("textarea", { class: "textarea", rows: 2 }, "Furniture over $200 needs an inspection before any refund."))),
    demo("Meter", meter(86, { marks: [80, 90, 95], legend: ["0", "demote below 80", "promote at 90 and 95"] }),
      meter(58, { tone: "danger", marks: [80, 90, 95] })),
    demo("Callouts", h("div", { class: "callout" }, "Needs 6 more reviewed decisions."),
      h("div", { class: "callout callout--success" }, h("strong", {}, "Recommend autonomous. "), "98% of 24 decisions accepted."),
      h("div", { class: "callout callout--warning" }, "1 past action would have gone differently."),
      h("div", { class: "callout callout--danger" }, h("strong", {}, "Circuit breaker: "), "moved to assisted.")),
    demo("Key-value list", kv({ order_id: "O-1003", amount: 149, reason: "Arrived damaged (KB-02)" })),
    demo("Diff", h("div", { class: "diff" }, h("div", { class: "diff__row" }, h("span", { class: "diff__field" }, "limits.refund_assisted"),
      h("span", { class: "diff__values" }, h("span", { class: "diff__before" }, "50"), h("span", { class: "diff__after" }, "200"))))),
    demo("Monograms", h("div", { class: "row" }, monogram("Brightline Home Goods", "#23408e"), monogram("Lumen Coffee", "#8a4b24"),
      monogram("Harbor Dental", "#3e7b5e", true))),
    demo("Table", table([{ id: 1, outcome: "Invoice exception caught", count: 1, amount: "$3.00" },
      { id: 2, outcome: "Lead qualified and routed", count: 1, amount: "$6.00" }],
    [{ key: "outcome", label: "Outcome" }, { key: "count", label: "Count", num: true }, { key: "amount", label: "Amount", num: true }],
    { foot: { outcome: "Total", count: 2, amount: "$9.00" } })),
    demo("Empty state", emptyState("Nothing needs you.", "Risky actions appear here before they happen.")));
}

$("#theme").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  localStorage.setItem("opspilot.theme", next);
  render();
});
render();
components();
