// OpsPilot shell: client switcher, navigation, routing, autopilot, theme and live events.
// Routes look like #/<client>/<view>/<param>, so every screen of every client can be linked.
import { get, put } from "./lib/api.js";
import { $, fill, h } from "./lib/dom.js";
import { currentClient, setClient, store } from "./lib/store.js";
import { icon } from "./components/icons.js";
import { monogram, toast } from "./components/ui.js";

const NAV = [
  { label: "Operate", items: [
    { view: "home", title: "Home" }, { view: "runs", title: "Runs" },
    { view: "schedule", title: "Schedule" }, { view: "records", title: "Records" }] },
  { label: "Govern", items: [{ view: "policy", title: "Policy" }, { view: "trust", title: "Agents and trust" }] },
  { label: "Business", items: [{ view: "value", title: "Value and billing" }, { view: "settings", title: "Client settings" }] },
  { label: "Agency", items: [{ view: "clients", title: "All clients" }, { view: "connect", title: "Connect" }] },
];
const VIEWS = new Set(NAV.flatMap((g) => g.items.map((i) => i.view)));
const ALIASES = { floor: "home" };   // old links keep working

let current = null;      // the mounted view: { refresh, unmount }
let stream = null;       // EventSource for the open client
let refreshTimer = null;

// ---- routing -----------------------------------------------------------------------------
export function go(view, param = "", client = store.client) {
  location.hash = `#/${client}/${view}${param !== "" && param != null ? `/${param}` : ""}`;
}

function parseHash() {
  const [client, view, ...rest] = location.hash.replace(/^#\/?/, "").split("/");
  const name = ALIASES[view] || view;
  return { client: client || store.client, view: VIEWS.has(name) ? name : "home", param: rest.join("/") };
}

async function route() {
  const { client, view, param } = parseHash();
  if (!store.clients.some((c) => c.slug === client)) {
    if (store.clients.length) return go(view, param, store.clients[0].slug);
  }
  const clientChanged = client !== store.client || !stream;
  setClient(client);
  if (clientChanged) {
    renderClientSwitch();
    connectStream();
  }
  renderNav(view);
  current?.unmount?.();
  const module = (await import(`./views/${view}.js`)).default;
  const root = $("#view");
  fill(root);
  $("#view-title").textContent = module.title;
  $("#view-subtitle").textContent = module.subtitle?.(currentClient()) ?? currentClient().name;
  document.title = `${module.title}, ${currentClient().name} | OpsPilot`;
  try {
    current = (await module.mount(root, param)) || {};
  } catch (err) {
    console.error(err);
    fill(root, h("div", { class: "callout callout--danger" }, `This view could not load: ${err.message}`));
    current = {};
  }
  refreshChrome();
}

// ---- sidebar -------------------------------------------------------------------------------
function renderClientSwitch() {
  const box = $("#client-switch");
  const c = currentClient();
  const menu = h("div", { class: "client-switch__menu", role: "menu" },
    store.clients.map((x) => h("button", { class: "client-switch__option", type: "button", role: "menuitem",
      "aria-current": String(x.slug === store.client),
      onclick: () => { box.classList.remove("is-open"); go(parseHash().view, "", x.slug); } },
      monogram(x.name, x.accent), h("span", {}, h("span", { class: "client-switch__name" }, x.name),
        h("div", { class: "client-switch__industry" }, x.industry)))),
    h("button", { class: "client-switch__option", type: "button", onclick: () => { box.classList.remove("is-open"); go("clients", "new"); } },
      h("span", { class: "monogram", style: { "--client": "var(--text-subtle)" } }, "+"), "Add a client"));
  fill(box,
    h("button", { class: "client-switch__button", type: "button", "aria-haspopup": "menu",
      onclick: (e) => { e.stopPropagation(); box.classList.toggle("is-open"); } },
      monogram(c.name, c.accent), h("span", { style: { minWidth: 0 } },
        h("div", { class: "client-switch__name" }, c.name), h("div", { class: "client-switch__industry" }, c.industry || "Client"))),
    menu);
}
document.addEventListener("click", () => $("#client-switch")?.classList.remove("is-open"));

function renderNav(active) {
  fill($("#nav"), NAV.map((group) => h("div", { class: "nav__group" },
    h("div", { class: "nav__label" }, group.label),
    group.items.map((item) => h("a", { class: "nav__link", href: `#/${store.client}/${item.view}`,
      "aria-current": item.view === active ? "page" : null, "data-view": item.view },
      icon(item.view), h("span", {}, item.title), h("span", { class: "nav__count", hidden: true }))))));
}

// ---- autopilot, counts --------------------------------------------------------------------
async function refreshChrome() {
  try {
    const [s, m] = await Promise.all([get("/api/state"), get("/api/metrics")]);
    store.state = s;
    const btn = $("#autopilot");
    btn.setAttribute("aria-pressed", String(s.autopilot));
    const busy = s.worker.inflight?.length || 0;
    $("#autopilot-state").textContent = !s.worker.alive ? "offline" : !s.autopilot ? "paused" : busy ? `${busy} in progress` : "on";
    const waiting = m.pending_approvals + m.shadow_reviews;
    const count = $('.nav__link[data-view="home"] .nav__count');
    if (count) { count.hidden = !waiting; count.textContent = waiting; }
  } catch (err) {
    console.error(err);
  }
}

$("#autopilot").addEventListener("click", async () => {
  const on = $("#autopilot").getAttribute("aria-pressed") !== "true";
  await put("/api/autopilot", { enabled: on });
  toast(on ? `Autopilot on for ${currentClient().name}. Agents pick up new work as it arrives.` : `Autopilot paused for ${currentClient().name}. New work waits in the inbox.`);
  refreshChrome();
});

// ---- theme -----------------------------------------------------------------------------------
function applyThemeLabel() {
  $("#theme-toggle").textContent = document.documentElement.dataset.theme === "dark" ? "Switch to light" : "Switch to dark";
}
$("#theme-toggle").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  localStorage.setItem("opspilot.theme", next);
  applyThemeLabel();
});

// ---- live events -------------------------------------------------------------------------------
function connectStream() {
  stream?.close();
  store.events = [];
  stream = new EventSource(`/api/stream?ws=${encodeURIComponent(store.client)}`);
  stream.addEventListener("activity", (msg) => {
    const event = JSON.parse(msg.data);
    store.events.unshift(event);
    store.events.length = Math.min(store.events.length, 150);
    store.listeners.forEach((fn) => fn(event));
    scheduleRefresh();
  });
}

function scheduleRefresh(delay = 400) {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(() => {
    refreshChrome();
    current?.refresh?.();
  }, delay);
}

// ---- start -------------------------------------------------------------------------------------
async function start() {
  applyThemeLabel();
  [store.clients, store.health] = await Promise.all([get("/api/workspaces"), get("/api/health")]);
  $("#demo-bar").hidden = !store.health.demo;
  if (!store.clients.some((c) => c.slug === store.client) && store.clients.length) setClient(store.clients[0].slug);
  window.addEventListener("hashchange", route);
  if (!location.hash || location.hash === "#/") go("home");
  else await route();
  await document.fonts?.ready;
  requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.add("is-ready")));
  setInterval(() => scheduleRefresh(0), 6000);
}

export async function reloadClients() {
  store.clients = await get("/api/workspaces");
  renderClientSwitch();
}

start().catch((err) => {
  console.error(err);
  fill($("#view"), h("div", { class: "callout callout--danger" }, `OpsPilot could not start: ${err.message}`));
});
