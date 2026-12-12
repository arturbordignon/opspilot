// Tandem components in JS: each returns a DOM node styled by components.css.
import { fill, h } from "../lib/dom.js";
import { icon } from "./icons.js";
import { initials, parseJSON } from "../lib/format.js";

export function toast(text) {
  const el = document.getElementById("toast");
  el.textContent = text;
  el.classList.add("is-on");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("is-on"), 3200);
}

export function badge(text, tone = "neutral", { live = false, dot = true } = {}) {
  return h("span", { class: `badge badge--${tone} ${live ? "is-live" : ""}` },
    dot ? h("span", { class: "badge__dot", "aria-hidden": "true" }) : null, text);
}

const STATUS_TONES = {
  completed: "success", executed: "success", agreed: "success", ok: "success", healthy: "success", published: "accent",
  running: "accent", routing: "accent", working: "accent", queued: "neutral", claimed: "neutral",
  pending: "warning", retry: "warning", waiting: "warning", draft: "warning",
  failed: "danger", refused: "danger", rejected: "danger", disagreed: "danger", error: "danger", attention: "danger",
};
export const statusBadge = (status) =>
  badge(status, STATUS_TONES[status] || "neutral", { live: ["running", "routing", "working"].includes(status) });

export function kv(obj) {
  const entries = Object.entries(obj || {}).filter(([, v]) => v !== null && v !== "" && v !== undefined);
  return h("dl", { class: "kv" }, entries.map(([k, v]) => [
    h("dt", {}, k.replaceAll("_", " ")),
    h("dd", {}, Array.isArray(v) ? v.join(", ") || "none" : typeof v === "object" ? JSON.stringify(v) : String(v)),
  ]));
}

export function table(rows, columns, { onRow, selected, foot, empty = "Nothing here yet." } = {}) {
  if (!rows.length) return emptyState(empty);
  columns = columns || Object.keys(rows[0]).map((key) => ({ key, label: key.replaceAll("_", " ") }));
  const cell = (c, row) => {
    const value = c.render ? c.render(row) : row[c.key];
    return h("td", { class: [c.num ? "num" : "", c.truncate ? "truncate" : ""].join(" ") || null,
      title: c.truncate && typeof value === "string" ? value : null }, value ?? "");
  };
  return h("div", { class: "table-wrap" }, h("table", { class: "table" },
    h("thead", {}, h("tr", {}, columns.map((c) => h("th", { class: c.num ? "num" : null, scope: "col" }, c.label ?? c.key)))),
    h("tbody", {}, rows.map((row) => h("tr", {
      class: onRow ? `is-clickable ${selected != null && row.id === selected ? "is-selected" : ""}` : null,
      onclick: onRow ? () => onRow(row) : null,
    }, columns.map((c) => cell(c, row))))),
    foot ? h("tfoot", {}, h("tr", {}, columns.map((c) => h("td", { class: c.num ? "num" : null }, foot[c.key] ?? "")))) : null,
  ));
}

export function emptyState(title, text = "") {
  return h("div", { class: "empty" }, h("strong", {}, title), text);
}

const PRESENCE = { working: "act", waiting: "wait", stopped: "stop", idle: "run" };

/** An agent's face: its colour and glyph, with an optional presence dot. */
export function avatar(agent, { size = "", state } = {}) {
  return h("span", { class: `avatar ${size ? `avatar--${size}` : ""}`, "data-agent": agent, "aria-hidden": "true" },
    icon(agent),
    state ? h("span", { class: `lamp ${state === "working" ? "is-live" : ""}`, "data-state": PRESENCE[state] || "off" }) : null);
}

export function monogram(name, accent, large = false) {
  return h("span", { class: `monogram ${large ? "monogram--lg" : ""}`, style: { "--client": accent || "" }, "aria-hidden": "true" },
    initials(name));
}

/** A segmented control: one choice of several. */
export function segmented(options, value, onChange, { label, tone } = {}) {
  const index = Math.max(0, options.findIndex((o) => o.value === value));
  const el = h("div", { class: "segmented", role: "radiogroup", "aria-label": label,
    "data-tone": tone ?? value, style: { "--count": options.length, "--index": index } },
    h("span", { class: "segmented__thumb", "aria-hidden": "true" }),
    options.map((o) => h("button", { type: "button", role: "radio", "aria-checked": String(o.value === value),
      onclick: () => o.value !== value && onChange(o.value) }, o.label)));
  return el;
}

export function toggle(checked, onChange, label) {
  return h("button", { class: "switch", type: "button", role: "switch", "aria-checked": String(!!checked),
    "aria-label": label, onclick: () => onChange(!checked) });
}

export function meter(value, { marks = [], tone = "accent", legend } = {}) {
  return h("div", {},
    h("div", { class: "meter", "data-tone": tone, role: "meter", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": value ?? 0 },
      h("div", { class: "meter__fill", style: { width: `${Math.max(0, Math.min(100, value ?? 0))}%` } }),
      marks.map((m) => h("span", { class: "meter__mark", style: { left: `${m}%` }, title: `${m}` }))),
    legend ? h("div", { class: "meter__legend" }, legend.map((t) => h("span", {}, t))) : null);
}

export function field(label, control, hint) {
  return h("label", { class: "field" }, h("span", { class: "field__label" }, label), control,
    hint ? h("span", { class: "field__hint" }, hint) : null);
}

/** A side drawer for focused tasks: editing an approval, explaining a rejection, adding a client. */
export function drawer({ title, body, actions = [] }) {
  const scrim = h("div", { class: "drawer-scrim" });
  const panel = h("aside", { class: "drawer", role: "dialog", "aria-modal": "true", "aria-label": title },
    h("div", { class: "drawer__head" }, h("h2", {}, title),
      h("button", { class: "btn btn--quiet btn--sm", type: "button", onclick: () => close() }, "Close")),
    h("div", { class: "drawer__body" }, body),
    actions.length ? h("div", { class: "drawer__foot" }, actions) : null);
  const close = () => {
    panel.classList.remove("is-open");
    scrim.classList.remove("is-open");
    document.removeEventListener("keydown", onKey);
    setTimeout(() => { panel.remove(); scrim.remove(); }, 300);
  };
  const onKey = (e) => e.key === "Escape" && close();
  scrim.addEventListener("click", close);
  document.addEventListener("keydown", onKey);
  document.body.append(scrim, panel);
  requestAnimationFrame(() => { scrim.classList.add("is-open"); panel.classList.add("is-open"); });
  setTimeout(() => panel.querySelector("input, textarea, select, button.btn--primary")?.focus(), 50);
  return { close, panel };
}

/** Build editable inputs from a flat args object, keeping each value's type. */
export function argsForm(args) {
  const inputs = {};
  const fields = Object.entries(args).map(([key, value]) => {
    const long = typeof value === "string" && (value.length > 60 || value.includes("\n"));
    const control = long
      ? h("textarea", { class: "textarea", rows: 6, value })
      : h("input", { class: `input ${typeof value === "number" ? "input--num" : ""}`, value: value ?? "",
        type: typeof value === "number" ? "number" : "text", step: "any" });
    control.addEventListener("input", () => control.classList.toggle("is-changed", read(control, value) !== value));
    inputs[key] = control;
    return field(key.replaceAll("_", " "), control);
  });
  const read = (control, original) => {
    if (typeof original === "number") return Number(control.value);
    if (original && typeof original === "object") return parseJSON(control.value);
    if (original === null && control.value === "") return null;
    return control.value;
  };
  return {
    node: h("div", { class: "stack" }, fields),
    values: () => Object.fromEntries(Object.entries(inputs).map(([k, c]) => [k, read(c, args[k])])),
  };
}

export function setLoading(button, loading, text) {
  if (loading) {
    button.dataset.label = button.textContent;
    button.textContent = text || "Working…";
    button.disabled = true;
  } else {
    button.textContent = button.dataset.label || button.textContent;
    button.disabled = false;
  }
}

export { fill };
