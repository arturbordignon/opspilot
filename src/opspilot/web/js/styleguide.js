// Renders the Andon style guide from the live CSS tokens, using the real components.
import { $, fill, h } from "./lib/dom.js";
import { badge, emptyState, field, kv, meter, monogram, segmented, table, toast, toggle } from "./components/ui.js";

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const ROLES = ["--bg", "--surface", "--surface-raised", "--surface-sunken", "--border", "--border-strong", "--text", "--text-muted",
  "--text-subtle", "--accent", "--accent-soft", "--rail-bg", "--board-bg", "--board-tile", "--lamp-run", "--lamp-wait", "--lamp-stop",
  "--lamp-off", "--success-soft", "--warning-soft", "--danger-soft"];
const PRIMITIVES = ["graphite-950", "graphite-900", "graphite-800", "graphite-600", "graphite-400", "graphite-200",
  "concrete-0", "concrete-50", "concrete-100", "concrete-200", "lamp-green-500", "lamp-green-300", "lamp-amber-500", "lamp-amber-300",
  "lamp-red-500", "lamp-red-300", "signal-blue-500", "signal-blue-300"].map((n) => `--${n}`);
const TYPE = [["--text-numeral", "Station counter"], ["--text-3xl", "Display"], ["--text-2xl", "Report sentence"], ["--text-xl", "Section title"],
  ["--text-lg", "Card title"], ["--text-md", "Body"], ["--text-sm", "Secondary text"], ["--text-xs", "Labels and meta"]];
const SPACE = ["--space-1", "--space-2", "--space-3", "--space-4", "--space-5", "--space-6", "--space-8", "--space-10", "--space-12"];
const RADII = ["--radius-sm", "--radius-md", "--radius-lg", "--radius-xl"];
const MOTION = [["--duration-quick", "hover, press"], ["--duration-state", "a control changes state"],
  ["--duration-layout", "something changes place"], ["--duration-travel", "a message travels the floor"]];

function swatch(name) {
  return h("div", { class: "swatch" }, h("div", { class: "swatch__chip", style: { background: `var(${name})` } }),
    h("div", {}, h("strong", {}, name.replace("--", "")), h("code", {}, css(name))));
}

function render() {
  fill($("#lamps"), [["run", "Running"], ["wait", "Needs a person"], ["stop", "Stopped"], ["act", "A person acting"], ["off", "Idle"]]
    .map(([state, text]) => h("span", {}, h("span", { class: "lamp", "data-state": state, style: { width: "16px", height: "16px" } }), text)));
  fill($("#roles"), ROLES.map(swatch));
  fill($("#primitives"), PRIMITIVES.map(swatch));
  fill($("#type"), TYPE.map(([token, use]) => h("div", { class: "scale-row" },
    h("code", {}, `${token.replace("--", "")} ${Math.round(parseFloat(css(token)) * 16)}px`),
    h("span", { style: { fontSize: `var(${token})`, lineHeight: 1.1, fontStretch: token === "--text-numeral" ? "62%" : null,
      fontWeight: token === "--text-numeral" ? 800 : null } }, token === "--text-numeral" ? "97" : `${use}: refund held for a person`))));
  fill($("#space"), SPACE.map((t) => h("div", { class: "scale-row" }, h("code", {}, `${t.replace("--", "")} ${css(t)}`),
    h("div", { class: "space-bar", style: { width: `var(${t})` } }))));
  fill($("#radius"), RADII.map((t) => h("div", { class: "stack", style: { gap: "4px" } },
    h("div", { class: "radius-box", style: { borderRadius: `var(${t})` } }), h("code", { class: "subtle" }, `${t.replace("--", "")} ${css(t)}`))));
  fill($("#motion"), MOTION.map(([t, use]) => h("div", { class: "scale-row" }, h("code", {}, `${t.replace("--", "")} ${css(t)}`), h("span", {}, use))));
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
      h("button", { class: "btn btn--primary", onclick: () => toast("That's a toast.") }, "Approve and run"),
      h("button", { class: "btn btn--secondary" }, "Edit, then approve"),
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
    demo("Empty state", emptyState("Nothing needs you.", "Risky actions appear here before they happen.")),
    demo("Line tokens", h("div", { style: { position: "relative", height: "128px", background: "var(--board-bg)", borderRadius: "var(--radius-md)", padding: "8px" } },
      h("span", { class: "chip", "data-status": "working", style: { transform: "translate(10px, 10px)" } }, h("span", { class: "chip__dot" }), h("span", { class: "chip__label" }, "Working")),
      h("span", { class: "chip has-pending", style: { transform: "translate(10px, 48px)" } }, h("span", { class: "chip__dot" }), h("span", { class: "chip__label" }, "Waiting for you")),
      h("span", { class: "chip", "data-status": "completed", style: { transform: "translate(10px, 86px)" } }, h("span", { class: "chip__dot" }), h("span", { class: "chip__label" }, "Done")))));
}

$("#theme").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  localStorage.setItem("opspilot.theme", next);
  render();
});
render();
components();
