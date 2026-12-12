// Connect: how other agents, AI assistants and mail reach this client's back office.
import { get } from "../lib/api.js";
import { fill, h } from "../lib/dom.js";
import { currentClient, store } from "../lib/store.js";

export default {
  title: "Connect",
  subtitle: (c) => `How agents, assistants and mail reach ${c.name}`,
  async mount(root) {
    const slug = currentClient().slug;
    const [card, health] = await Promise.all([get(`/w/${slug}/.well-known/agent-card.json`), get("/api/health")]);
    const endpoint = card.supportedInterfaces[0].url;
    const curl = `curl -s ${endpoint} \\
  -H 'Content-Type: application/json' -H 'A2A-Version: 1.0' \\
  -d '{"jsonrpc":"2.0","id":1,"method":"SendMessage","params":{"message":{"messageId":"m1","role":"ROLE_USER","parts":[{"text":"Where is my order?"}],"metadata":{"sender":"customer@example.com"}}}}'`;
    const mcp = JSON.stringify({ mcpServers: { opspilot: { command: "opspilot", args: ["mcp"],
      env: { OPSPILOT_WORKSPACE: slug } } } }, null, 2);
    fill(root, h("div", { class: "grid-3" },
      h("section", { class: "panel stack" },
        h("h2", {}, "Other agents, over A2A"),
        h("p", { class: "muted" }, `${currentClient().name} is its own A2A 1.0 agent. Partners' agents find it from this card and hand it work; delegated tasks get the same policy, approvals and billing as email.`),
        h("pre", {}, `${location.origin}/w/${slug}/.well-known/agent-card.json`),
        card.skills.map((s) => h("div", {}, h("strong", {}, s.name), h("p", { class: "muted", style: { fontSize: "var(--text-sm)" } }, s.description))),
        h("details", {}, h("summary", {}, "Try it with curl"), h("pre", {}, curl))),
      h("section", { class: "panel stack" },
        h("h2", {}, "Your assistant, over MCP"),
        h("p", { class: "muted" }, "Ask Claude which client needs you, approve a refund with a smaller amount, check trust before raising autonomy, or pull a statement. Add this to your MCP client:"),
        h("pre", {}, mcp),
        h("p", { class: "subtle", style: { fontSize: "var(--text-sm)" } }, `${store.clients.length} clients are reachable; every tool takes a workspace.`)),
      h("section", { class: "panel stack" },
        h("h2", {}, "Email, from a folder"),
        h("p", { class: "muted" }, "The autopilot reads every .eml or .json file dropped here, then files it away. In production: IMAP, a Gmail push subscription or a helpdesk webhook."),
        h("pre", {}, health.mailbox))));
    return {};
  },
};
