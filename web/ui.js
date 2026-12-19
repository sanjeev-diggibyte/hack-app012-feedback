// Shared building blocks: safe templates, icons, labels, formatting, API access and toasts.

// ---------- Templates: every value is escaped unless it is already built by html`` ----------
class Safe { constructor(s) { this.s = s; } toString() { return this.s; } }
const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ESC[c]);
const part = v => v instanceof Safe ? v.s : Array.isArray(v) ? v.map(part).join("") : v === false || v == null ? "" : esc(v);
// false leaves nothing behind, except as a whole attribute value: aria-pressed="${false}" must say "false"
export const html = (strings, ...values) => new Safe(strings.reduce((out, s, i) => {
  const value = values[i - 1];
  return out + (typeof value === "boolean" && out.endsWith('="') ? value : part(value)) + s; }));
export const $ = (selector, root = document) => root.querySelector(selector);

// ---------- Icons (24px line set) ----------
const PATHS = {
  submit: "M12 5v14M5 12h14", approvals: "M9 12l2.200 2.200L15.500 10M12 3l7 3v5.500c0 4.300-2.900 7.800-7 9.500-4.100-1.700-7-5.200-7-9.500V6z",
  cases: "M4 7.500h16v11a1.500 1.500 0 0 1-1.500 1.500h-13A1.500 1.500 0 0 1 4 18.500zM9 7.500V5.500A1.500 1.500 0 0 1 10.500 4h3A1.500 1.500 0 0 1 15 5.500v2M4 12.500h16",
  audit: "M7 4h10a1.500 1.500 0 0 1 1.500 1.500v13A1.500 1.500 0 0 1 17 20H7a1.500 1.500 0 0 1-1.500-1.500v-13A1.500 1.500 0 0 1 7 4zM9 9h6M9 12.500h6M9 16h3.500",
  dashboard: "M4 20h16M7 16.500v-5M12 16.500v-10M17 16.500v-7.500",
  setup: "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4",
  menu: "M4 7h16M4 12h16M4 17h16", search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4", sun: "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 3v1.500M12 19.500V21M3 12h1.500M19.500 12H21M5.600 5.600l1.100 1.100M17.300 17.300l1.100 1.100M18.400 5.600l-1.100 1.100M6.700 17.300l-1.100 1.100",
  moon: "M20 14.500A8 8 0 0 1 9.500 4 8 8 0 1 0 20 14.500z", check: "M5 12.500l4.500 4.500L19 7.500", x: "M6 6l12 12M18 6L6 18", right: "M9 5l7 7-7 7", left: "M15 5l-7 7 7 7",
  updown: "M8 9.500L12 5.500l4 4M8 14.500l4 4 4-4", clock: "M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM12 8v4.500l3 1.500", lock: "M6 11h12v8.500H6zM8.500 11V8a3.500 3.500 0 0 1 7 0v3",
  doc: "M7 3.500h7l4 4v13H7zM14 3.500v4h4", play: "M8 5.500v13l10-6.500z", stop: "M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM6.500 6.500l11 11", spark: "M12 4l1.900 5.100L19 11l-5.100 1.900L12 18l-1.900-5.100L5 11l5.100-1.900zM18.500 16v4M16.500 18h4",
  info: "M12 20a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM12 11v5M12 8v.2", warn: "M12 4.500l8.500 15h-17zM12 10v4.500M12 17v.2", pen: "M5 19l1-4L16 5l3 3L9 18z", link: "M13 5h6v6M19 5l-9 9M11 6H5v13h13v-6", refresh: "M19 12a7 7 0 1 1-2.200-5.100M19 4v4h-4",
  eye: "M3 12s3.500-6 9-6 9 6 9 6-3.500 6-9 6-9-6-9-6zM12 14.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5z", dot: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  up: "M12 6l7 12H5z", diamond: "M12 5l7 7-7 7-7-7z", down: "M12 18L5 6h14z" };
const SOLID = new Set(["up", "diamond", "down", "dot", "play"]);
export const icon = name => html`<svg class="i${SOLID.has(name) ? " solid" : ""}" viewBox="0 0 24 24" aria-hidden="true"><path d="${PATHS[name]}"/></svg>`;

// ---------- Labels ----------
export const STATUS = { // status: [label, icon, tone]
  SUBMITTED: ["Submitted", "dot", "grey"], TRIAGED: ["Analysed", "spark", "blue"], PENDING_APPROVAL: ["Pending approval", "clock", "orange"],
  APPROVED: ["Approved", "check", "green"], REJECTED: ["Rejected", "x", "red"], IN_PROGRESS: ["In progress", "play", "blue"],
  RESOLVED: ["Resolved", "check", "green"], CLOSED: ["Closed", "lock", "grey"], INVALID: ["Not accepted", "stop", "red"] };
export const PRIORITY = { P1: ["High risk", "up", "red"], P2: ["Medium risk", "diamond", "orange"], P3: ["Low risk", "down", "green"] };
export const EVENT = {
  CASE_SUBMITTED: ["Case submitted", "pen"], CASE_SCORED: ["Priority scored", "dashboard"], AI_SUGGESTION: ["AI suggestion", "spark"],
  AI_FALLBACK: ["AI unavailable, sent to a person", "spark"], STATUS_CHANGED: ["Status changed", "refresh"],
  DECISION_APPROVED: ["Manager approved", "check", "green"], DECISION_REJECTED: ["Manager rejected", "x", "red"],
  DECISION_P1_CLOSURE_APPROVED: ["P1 closure signed off", "check", "green"], ACTION_DENIED: ["Attempt refused", "stop", "red"],
  VALIDATION_FAILED: ["Form refused", "warn", "orange"], VIEWED_BY_COMPLIANCE: ["Viewed by compliance", "eye"],
  VIEWED_BY_ADMIN: ["Viewed by admin", "eye"], AI_CHECKED: ["AI connection checked", "link"] };

export const pill = (text, tone, i) => html`<span class="pill ${tone}">${i && icon(i)}${text}</span>`;
export const statusPill = s => pill(STATUS[s][0], STATUS[s][2], STATUS[s][1]);
export const priorityPill = (p, long) => PRIORITY[p] ? pill(long ? `${p} · ${PRIORITY[p][0]}` : p, PRIORITY[p][2], PRIORITY[p][1]) : html`<span class="muted">Not scored</span>`;
export const late = c => c.sla_breached && !["CLOSED", "RESOLVED", "INVALID"].includes(c.status);
export const badges = c => html`<div class="badges">${c.status !== "INVALID" && PRIORITY[c.priority] && priorityPill(c.priority, true)}${statusPill(c.status)}${late(c) && pill("Past SLA target", "red", "clock")}</div>`;

// ---------- Formatting ----------
const utc = options => new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", ...options });
const DAY = utc({ day: "2-digit", month: "short" }), TIME = utc({ day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
const FULL = utc({ day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" });
export const day = d => DAY.format(new Date(d)), time = d => d ? TIME.format(new Date(d)) : "Not set", fullTime = d => FULL.format(new Date(d));
export const percent = n => `${Math.round((n || 0) * 100)}%`;
export function ago(d) {
  const m = Math.max(0, Math.round((Date.now() - new Date(d)) / 60000));
  return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.floor(m / 60)} h ago` : `${Math.floor(m / 1440)} d ago`;
}
export function due(c) {
  if (!c.sla_due_at) return "Not set";
  const h = (new Date(c.sla_due_at) - Date.now()) / 36e5, n = Math.abs(h);
  const span = n < 1 ? `${Math.max(1, Math.round(n * 60))} min` : n < 48 ? `${Math.round(n)} h` : `${Math.round(n / 24)} d`;
  return h < 0 ? `${span} late` : `${span} left`;
}
export const json = s => { try { return JSON.parse(s || "{}"); } catch { return {}; } };

// ---------- Blocks ----------
export const field = (label, value) => html`<div class="field"><dt>${label}</dt><dd>${value || "Not set"}</dd></div>`;
/** Customer or AI text, shown literally, with removed details highlighted. */
export const message = text => html`<p class="msg">${String(text ?? "").split(/(\[NUMBER\]|\[EMAIL\])/).map(t =>
  t === "[NUMBER]" ? html`<mark>number hidden</mark>` : t === "[EMAIL]" ? html`<mark>email hidden</mark>` : t)}</p>`;
export const note = (tone, i, body) => html`<div class="note ${tone}">${icon(i)}<div>${body}</div></div>`;
export const empty = (i, title, body, action) => html`<div class="empty">${icon(i)}<h2>${title}</h2><p>${body}</p>${action}</div>`;
export const skeleton = rows => html`<div class="card pad" aria-busy="true" aria-label="Loading">${Array.from({ length: rows }, (_, i) => html`<div class="skel" style="width:${[92, 74, 85, 60][i % 4]}%"></div>`)}</div>`;

// ---------- API: short-lived cache, cleared after every write and on every role change ----------
export const session = { role: null };
let cache = new Map();
export const clearCache = () => { cache = new Map(); };
export async function api(path, body) {
  const role = session.role, response = await fetch("/api/" + path, {
    method: body ? "POST" : "GET", headers: { "X-Role": role, ...(body && { "Content-Type": "application/json" }) }, body: body && JSON.stringify(body)
  }).catch(() => { throw Object.assign(new Error("You appear to be offline. Check your connection and try again."), { offline: true }); });
  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) throw Object.assign(new Error(data?.error || "The server sent an unexpected reply. Refresh the page and try again."), { status: response.status, fields: data?.fields });
  return data;
}
export function load(path, seconds = 60) {
  const hit = cache.get(path), mine = cache;
  if (hit && hit.until > Date.now()) return hit.data;
  const data = api(path).catch(e => { mine.delete(path); throw e; });
  cache.set(path, { data, until: Date.now() + seconds * 1000 });
  return data;
}

// ---------- Toasts ----------
export function toast(kind, text) {
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.innerHTML = html`${icon({ success: "check", error: "warn", info: "info" }[kind])}<span>${text}</span><button class="ghost" aria-label="Dismiss">${icon("x")}</button>`;
  const close = () => { el.classList.add("out"); setTimeout(() => el.remove(), 200); };
  el.querySelector("button").onclick = close;
  $("#toasts").replaceChildren(el);         // only the latest message matters
  setTimeout(close, kind === "error" ? 9000 : 5500);
}
