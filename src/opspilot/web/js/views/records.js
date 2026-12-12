// Records: the client's systems as the agents left them.
import { get } from "../lib/api.js";
import { fill, h } from "../lib/dom.js";
import { store } from "../lib/store.js";
import { table } from "../components/ui.js";

const TABLES = ["tickets", "ticket_replies", "orders", "refunds", "invoices", "payments", "leads", "outbox", "tasks",
  "kb_articles", "audit_log"];

export default {
  title: "Records",
  subtitle: (c) => `${c.name}'s helpdesk, ERP and CRM, as the agents left them`,
  async mount(root, param) {
    const current = TABLES.includes(param) ? param : "tickets";
    const rows = await get(`/api/records/${current}`);
    fill(root, h("section", { class: "panel stack" },
      h("div", { class: "record-tabs" }, TABLES.map((t) => h("a", { class: "record-tab", href: `#/${store.client}/records/${t}`,
        "aria-pressed": String(t === current) }, t.replaceAll("_", " ")))),
      table(rows, Object.keys(rows[0] || {}).map((key) => ({ key, label: key.replaceAll("_", " "), truncate: true })),
        { empty: `No ${current.replaceAll("_", " ")} yet.` })));
    return {};
  },
};
