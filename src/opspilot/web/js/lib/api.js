// API client. Every request carries the open client's workspace.
import { store } from "./store.js";

export async function api(path, { method = "GET", body, text = false } = {}) {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", "X-Workspace": store.client },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const detail = (await res.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : `${res.status} ${res.statusText}`);
  }
  return text ? res.text() : res.json();
}

export const get = (path) => api(path);
export const post = (path, body = {}) => api(path, { method: "POST", body });
export const put = (path, body = {}) => api(path, { method: "PUT", body });
export const del = (path) => api(path, { method: "DELETE" });

/** A link to an endpoint that downloads or opens in a new tab (headers can't be set there). */
export const href = (path) => `${path}${path.includes("?") ? "&" : "?"}ws=${encodeURIComponent(store.client)}`;
