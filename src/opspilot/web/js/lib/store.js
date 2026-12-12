// Shared app state: which client is open, what's selected, and live listeners.

export const store = {
  client: localStorage.getItem("opspilot.client") || "brightline",
  clients: [],
  health: null,
  state: null,
  events: [],
  listeners: new Set(),
};

export function setClient(slug) {
  store.client = slug;
  localStorage.setItem("opspilot.client", slug);
}

export function currentClient() {
  return store.clients.find((c) => c.slug === store.client) || { slug: store.client, name: store.client, industry: "" };
}

/** Views subscribe to live activity; the shell calls them when the server pushes events. */
export function onActivity(fn) {
  store.listeners.add(fn);
  return () => store.listeners.delete(fn);
}
