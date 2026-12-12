// Number, time and text formatting used across views.

export const money = (value, digits = 2) =>
  `$${Number(value || 0).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;

export const moneyShort = (value) => {
  const n = Number(value || 0);
  if (Math.abs(n) >= 1000) return `$${(n / 1000).toLocaleString("en-US", { maximumFractionDigits: 1 })}k`;
  return money(n, n % 1 ? 2 : 0);
};

export const pct = (value, digits = 0) => (value == null ? "–" : `${(value * 100).toFixed(digits)}%`);

export const ms = (value) => (value == null ? "" : value < 1000 ? `${value} ms` : `${(value / 1000).toFixed(1)} s`);

export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export function ago(iso) {
  if (!iso) return "";
  const t = new Date(iso.endsWith("Z") ? iso : `${iso.replace(" ", "T")}Z`);
  const s = Math.max(0, (Date.now() - t) / 1000);
  if (s < 50) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return t.toLocaleDateString();
}

export const initials = (name = "") =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");

export const parseJSON = (text) => { try { return JSON.parse(text); } catch { return text; } };
export const pretty = (value) => (typeof value === "string" ? value : JSON.stringify(value, null, 2));

export const AGENT_TITLES = { support: "Support", invoices: "Accounts payable", leads: "Sales", analyst: "Analyst", router: "Router" };
export const LEVELS = ["shadow", "assisted", "autonomous"];
export const LEVEL_TITLES = { shadow: "Shadow", assisted: "Assisted", autonomous: "Autonomous" };
