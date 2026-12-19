// App shell: role, navigation, workflow tracker, command palette and every click.
import { $, STATUS, api, clearCache, empty, html, icon, load, session, skeleton, toast } from "./ui.js";
import { tooltips } from "./charts.js";
import * as views from "./views.js";

const ROLES = { // key: [name, initials, pages]
  agent: ["Customer / Agent One", "A1", ["submit", "cases"]], manager: ["Manager One", "M1", ["approvals", "cases", "dashboard"]],
  compliance: ["Compliance", "CO", ["audit", "cases"]], bi: ["Operational BI", "BI", ["dashboard"]],
  admin: ["Admin", "AD", ["submit", "approvals", "cases", "audit", "dashboard", "setup"]] };
const PAGES = { submit: "Submit feedback", approvals: "Approvals", cases: "Cases", audit: "Audit log", dashboard: "Dashboard", setup: "Setup" };
const STEPS = [["Submit", "agent", "submit"], ["AI analysis", null, "cases"], ["Manager decision", "manager", "approvals"], ["Resolve and close", "manager", "cases"], ["Audit", "compliance", "audit"]];
const STEP_OF = { SUBMITTED: 1, TRIAGED: 1, INVALID: 1, PENDING_APPROVAL: 2, APPROVED: 3, REJECTED: 3, IN_PROGRESS: 3, RESOLVED: 3, CLOSED: 4 };

// Only the role and the followed case's ID and status survive a refresh. Customer text is never stored in the browser.
const saved = key => { try { return JSON.parse(sessionStorage.getItem(key)); } catch { return null; } };
const save = (key, value) => { try { sessionStorage.setItem(key, JSON.stringify(value)); } catch { /* storage blocked */ } };
const fresh = () => ({ session: null, result: null, original: "", sample: 0, comments: {}, find: "", group: "all", kind: "all", auditCase: "", dash: { ...views.NO_FILTERS } });
const state = {
  ...fresh(), tracked: saved("tracked"), online: true,
  track(id, status) { state.tracked = id ? { id, status } : null; save("tracked", state.tracked); } };
session.role = ROLES[saved("role")] ? saved("role") : "agent";

const main = $("#main"), shell = $("#shell");
const home = role => "/" + ROLES[role][2][0];
const route = () => { const [page, id] = location.pathname.split("/").filter(Boolean).map(p => { try { return decodeURIComponent(p); } catch { return p; } }); return { page, id }; };

// ---------- Navigation ----------
let ticket = 0, shownAt = null;      // ticket: a newer navigation always wins over a slower, older one
const go = (path, replace) => { history[replace ? "replaceState" : "pushState"](null, "", path); return render(); };

async function render() {
  const mine = ++ticket, role = session.role;
  let { page, id } = route();
  if (!ROLES[role][2].includes(page)) { page = ROLES[role][2][0]; id = undefined; history.replaceState(null, "", "/" + page); }
  const here = location.pathname, before = shownAt, samePlace = here === before;
  document.title = `${id || PAGES[page]} · Feedback Action Management`;
  shell.classList.remove("nav-open");
  chrome(page);
  document.body.classList.add("loading");
  const wait = setTimeout(() => { if (!samePlace) main.innerHTML = html`<div class="page">${skeleton(4)}${skeleton(6)}</div>`; }, 160);
  let content;
  try {
    const signedIn = state.session || await api("session");
    if (mine !== ticket) return;
    state.session = signedIn;
    content = await views[page](state, id);
    if (mine !== ticket) return;
    state.online = true;
  } catch (e) {
    if (mine !== ticket) return;
    state.online = !(e.offline || e.status >= 500);
    content = empty("warn", e.status === 404 ? "Not found" : e.status === 403 ? "No access" : "This page could not load", e.message, html`<button class="btn primary" data-act="retry">${icon("refresh")}Try again</button>`);
  } finally {
    clearTimeout(wait);
    if (mine === ticket) document.body.classList.remove("loading");
  }
  const kept = [...main.querySelectorAll("[data-keep]")].map(el => [el.dataset.keep, el.scrollTop]), focus = samePlace && main.contains(document.activeElement) && document.activeElement.id;
  main.innerHTML = html`<div class="page ${page}">${tracker(page)}${content}</div>`;
  for (const [key, top] of kept) { const el = main.querySelector(`[data-keep="${key}"]`); if (el) el.scrollTop = top; }
  if (focus) document.getElementById(focus)?.focus({ preventScroll: true });
  if (!samePlace) { main.scrollTop = 0; if (before) main.focus({ preventScroll: true }); }
  shownAt = here;
  chrome(page);
  if (page === "dashboard" && state.online) await views.drawDashboard(state).catch(report);
  if (state.session?.permissions.includes("approve")) {        // how many decisions are waiting
    const rows = await load("cases").catch(() => []);
    if (mine === ticket) { waiting = rows.filter(c => c.status === "PENDING_APPROVAL").length; chrome(page); }
  }
}

let waiting = 0, drawn = "";
function chrome(page) {
  const [name, initials, pages] = ROLES[session.role], now = [page, session.role, waiting, state.online, dark()].join();
  if (now === drawn) return;             // an open role menu must not be redrawn for nothing
  drawn = now;
  $("#sidebar").innerHTML = html`<a class="brand" href="${home(session.role)}"><img src="/static/icon.svg" alt="" width="32" height="32"><span>Feedback Action<small>Banking service recovery</small></span></a>
    <nav>${pages.map(p => html`<a href="/${p}"${p === page && html` aria-current="page"`}>${icon(p)}<span>${PAGES[p]}</span>${p === "approvals" && waiting > 0 && html`<b aria-label="${waiting} waiting">${waiting}</b>`}</a>`)}</nav>
    <div class="account"><p>Synthetic data. The role menu stands in for single sign-on.</p><button class="who" popovertarget="roles"><span class="avatar">${initials}</span><span>${name}<small>Switch role</small></span>${icon("updown")}</button>
    <div id="roles" popover>${Object.entries(ROLES).map(([key, [label, short]]) => html`<button data-act="role" data-v="${key}" aria-pressed="${key === session.role}"><span class="avatar">${short}</span>${label}${key === session.role && icon("check")}</button>`)}</div></div>`;
  $("#topbar").innerHTML = html`<button class="ghost menu" data-act="open-nav" aria-label="Open menu">${icon("menu")}</button><span class="crumb">${PAGES[page]}</span>
    <button class="jump" data-act="palette" aria-label="Search or jump to">${icon("search")}<span>Search or jump to</span><kbd>Ctrl K</kbd></button>
    <span class="conn ${state.online ? "" : "off"}" title="${state.online ? "Connected to Databricks" : "Databricks not reachable"}"><i></i><span>${state.online ? "Connected" : "Not reachable"}</span></span>
    <button class="ghost" data-act="theme" aria-label="Switch between light and dark">${icon(dark() ? "sun" : "moon")}</button>`;
}

const pathFor = (page, id) => "/" + page + (id && ["cases", "approvals"].includes(page) ? "/" + id : "");
function tracker(page) {
  const t = state.tracked;
  if (!t && page !== "submit") return "";
  const now = t ? STEP_OF[t.status] : 0, admin = session.role === "admin", [, owner, target] = STEPS[now];
  return html`<div class="flow"><ol aria-label="Workflow">${STEPS.map(([name], i) => {
    const stop = i === now && t?.status === "INVALID", css = stop ? "stop" : i < now ? "done" : i === now ? "now" : "";
    const body = html`<i>${i < now ? icon("check") : stop ? icon("x") : i + 1}</i><span>${name}</span>`;
    return html`<li class="${css}"${i === now && html` aria-current="step"`}>${admin ? html`<button data-act="step" data-v="${i}" aria-label="Step ${i + 1}: ${name}">${body}</button>` : body}</li>`; })}</ol>
    ${t && html`<div class="flowside"><span class="following">Following <code>${t.id}</code></span>
    ${!admin && owner && (owner !== session.role || target !== page) && html`<button class="btn primary small" data-act="continue">${owner === session.role ? `Go to ${PAGES[target]}` : `Continue as ${ROLES[owner][0]}`}${icon("right")}</button>`}
    <button class="btn small" data-act="new">New case</button></div>`}</div>`;
}

/** Open a page as a role. Customer text, drafts and cached data are never carried from one role to another. */
function signIn(role, path) {
  if (role !== session.role) {
    session.role = role; save("role", role); clearCache(); Object.assign(state, fresh());
    shownAt = null; main.replaceChildren(); $("#sheet")?.close();
  }
  return go(path);
}

// ---------- Work ----------
async function busy(button, work) {
  if (button.getAttribute("aria-busy") === "true") return;
  button.setAttribute("aria-busy", "true"); button.disabled = true;
  try { await work(); } catch (e) { report(e); } finally { button.removeAttribute("aria-busy"); button.disabled = false; }
}
function report(e) {
  if (!e.status && !e.offline) console.error(e);
  toast("error", e.message);
  if (e.offline || e.status >= 500) { state.online = false; chrome(route().page); }
}
function fieldErrors(form, fields) {
  form.querySelectorAll("[data-err]").forEach(el => {
    const text = fields[el.dataset.err] || "";
    el.textContent = text; form.elements[el.dataset.err].setAttribute("aria-invalid", !!text); });
  form.querySelector("[aria-invalid=true]")?.focus();
}
/** Run one write. If the role changed while it ran, its result belongs to nobody on screen. */
async function write(path, body, done) {
  const role = session.role;
  try {
    const out = await api(path, body);
    clearCache();
    if (role === session.role) await done(out);
  } catch (e) { clearCache(); if (role === session.role) throw e; }
}

const submits = {
  feedback: async form => {
    const body = Object.fromEntries(new FormData(form)), page = form.closest(".page"), cover = document.createElement("div");
    cover.className = "page"; cover.innerHTML = views.analysing(); page.hidden = true; main.append(cover); main.scrollTop = 0;
    try {
      await write("cases", body, r => {
        state.result = r; state.original = body.text.trim(); state.track(r.case_id, r.status);
        if (route().page !== "submit") return toast("success", `${r.case_id} was analysed. Open Submit feedback to see it.`);
        shownAt = null;
        return render(); });
    } catch (e) {
      cover.remove(); page.hidden = false;
      if (e.status !== 422) throw e;
      fieldErrors(form, e.fields);
    }
  },
  decision: async (form, button) => {
    const id = form.dataset.id, approve = button.value === "approve", comment = form.elements.comment.value;
    if (!approve && !comment.trim()) form.elements.comment.focus();      // the service still refuses it and logs the attempt
    await write(`cases/${id}/decision`, { approve, comment }, r => {
      delete state.comments[id]; state.track(id, r.status);
      toast("success", approve ? `${id} approved. Work can start.` : `${id} rejected. It can now be handled manually.`);
      return go("/cases/" + id); });
  },
  progress: async form => {
    const { id, status } = form.dataset;
    try {
      await write(`cases/${id}/status`, { status, comment: form.elements.comment.value }, () => {
        state.track(id, status); toast("success", `${id} is now ${STATUS[status][0].toLowerCase()}.`); return render(); });
    } catch (e) {
      if (e.status !== 400) { report(e); return render(); }
      fieldErrors(form, { comment: e.message });
    }
  }
};

const actions = {
  // Selecting a name in a chart filters the whole dashboard. Selecting it again clears that filter.
  cross: async el => {
    const { k, v } = el.dataset;
    state.dash[k] = state.dash[k] === v ? "" : v;
    await views.drawDashboard(state);
    $(`[data-act=cross][data-k="${k}"][data-v="${CSS.escape(v)}"]`)?.focus({ preventScroll: true }); },
  "dash-reset": () => { state.dash = { ...views.NO_FILTERS }; return views.drawDashboard(state); },
  "open-nav": () => shell.classList.add("nav-open"), "close-nav": () => shell.classList.remove("nav-open"),
  retry: () => { clearCache(); return render(); },
  role: el => { $("#roles").hidePopover(); return signIn(el.dataset.v, home(el.dataset.v)); },
  theme: () => {
    const next = dark() ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch { /* storage blocked */ }
    chrome(route().page); },
  palette: () => palette(), "close-dialog": () => $("#sheet").close(),
  continue: () => { const [, role, page] = STEPS[STEP_OF[state.tracked.status]]; return signIn(role, pathFor(page, state.tracked.id)); },
  step: el => {
    const page = STEPS[el.dataset.v][2], t = state.tracked;
    return go(pathFor(page, page === "approvals" && t?.status !== "PENDING_APPROVAL" ? null : t?.id)); },
  new: () => {
    state.track(null); Object.assign(state, { result: null, original: "", sample: 0 }); shownAt = null;
    return signIn(session.role === "admin" ? "admin" : "agent", "/submit"); },
  sample: async el => { state.sample = +el.dataset.v; await render(); if (state.sample < 0) $("textarea")?.focus(); },
  "ai-try": el => busy(el, () => write(`cases/${el.dataset.id}/ai-attempt`, {}, r => r.blocked
    ? toast("info", "Refused. The AI tried to approve this case and was blocked. The attempt is in the audit log.") : toast("error", "Unexpected: the AI was able to approve this case."))),
  "case-group": el => { state.group = el.dataset.v; return render(); }, "case-reset": () => { state.group = "all"; state.find = ""; return render(); },
  "audit-kind": el => { state.kind = el.dataset.v; return render(); },
  entry: async el => { sheet(views.entry((await load("audit", 600))[el.dataset.i]), "side"); },
  "test-ai": el => busy(el, () => write("setup/test-ai", {}, r => r.error
    ? toast("error", `The AI models did not answer (${r.error}). New cases will go to manual triage.`) : toast("success", "Both AI models answered.")))
};

// ---------- Side sheet and command palette ----------
function sheet(content, kind) {
  $("#sheet")?.remove();
  const el = document.createElement("dialog");
  el.id = "sheet"; el.className = kind; el.innerHTML = content;
  el.addEventListener("close", () => el.remove());
  el.addEventListener("click", e => { if (e.target === el) el.close(); });
  document.body.append(el); el.showModal();
  return el;
}

async function palette() {
  if ($("#sheet.palette")) return;
  const role = session.role, items = ROLES[role][2].map(p => ({ icon: p, text: PAGES[p], run: () => go("/" + p) }));
  items.push(...Object.keys(ROLES).filter(k => k !== role).map(k => ({ icon: "refresh", text: `Switch to ${ROLES[k][0]}`, run: () => signIn(k, home(k)) })));
  const el = sheet(html`<label class="find">${icon("search")}<input role="combobox" aria-expanded="true" aria-controls="hits" aria-label="Search or jump to" placeholder="Search pages, roles and cases" autocomplete="off"></label><div id="hits" role="listbox" aria-label="Results"></div>`, "palette");
  const input = $("input", el), list = $("#hits", el);
  let hits = [], at = 0;
  const draw = () => {
    const q = input.value.trim().toLowerCase();
    hits = items.filter(i => `${i.text} ${i.sub || ""}`.toLowerCase().includes(q)).slice(0, 12);
    at = Math.min(at, Math.max(0, hits.length - 1));
    list.innerHTML = hits.length ? html`${hits.map((h, i) => html`<div role="option" id="hit${i}" data-i="${i}" aria-selected="${i === at}">${icon(h.icon)}<span>${h.text}</span><small>${h.sub}</small></div>`)}` : html`<p class="hint">Nothing matches.</p>`;
    input.setAttribute("aria-activedescendant", hits.length ? "hit" + at : "");
    $(`#hit${at}`, el)?.scrollIntoView({ block: "nearest" });
  };
  const run = i => { const hit = hits[i]; if (hit) { el.close(); hit.run(); } };
  input.oninput = () => { at = 0; draw(); };
  input.onkeydown = e => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); at = (at + (e.key === "ArrowDown" ? 1 : -1) + hits.length) % (hits.length || 1); draw(); }
    else if (e.key === "Enter") { e.preventDefault(); run(at); } };
  list.onclick = e => { const option = e.target.closest("[data-i]"); if (option) run(+option.dataset.i); };
  draw();
  if (ROLES[role][2].includes("cases") && role !== "compliance") {        // a compliance read is logged, so only the Cases page makes one
    const rows = await load("cases").catch(() => []);
    if (session.role !== role || !el.isConnected) return;
    items.push(...rows.map(c => ({ icon: "cases", text: c.case_id, sub: `${c.category || "No category"} · ${STATUS[c.status][0]}`, run: () => go("/cases/" + c.case_id) })));
    draw();
  }
}

// ---------- Events ----------
function dark() { return document.documentElement.dataset.theme === "dark"; }
document.addEventListener("click", e => {
  const act = e.target.closest("[data-act]");
  if (act) { Promise.resolve(actions[act.dataset.act](act)).catch(report); return; }
  if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;      // keep "open in a new tab" working
  const link = e.target.closest("a[href]"), row = !link && !String(getSelection()) && e.target.closest("tr[data-href]");
  const href = link ? link.getAttribute("href") : row?.dataset?.href;
  if (!href?.startsWith("/") || link?.target) return;
  e.preventDefault(); go(href, href === location.pathname);
});
document.addEventListener("submit", e => {
  e.preventDefault();
  const form = e.target, button = e.submitter;
  if (submits[form.id] && button) busy(button, () => submits[form.id](form, button));
});
document.addEventListener("input", async e => {
  const el = e.target;
  if (el.name === "text") $("#count").textContent = `${el.value.length} / 2000`;
  else if (el.form?.id === "decision") state.comments[el.form.dataset.id] = el.value;
  else if (el.id === "casefind") {
    state.find = el.value;
    const rows = await load("cases", 600).catch(report), list = $("#caselist");
    if (rows && list) list.innerHTML = views.caseList(state, rows);
  }
});
document.addEventListener("change", e => {
  const el = e.target;
  if (el.dataset.dash) { state.dash[el.dataset.dash] = el.value; views.drawDashboard(state).catch(report); }
  else if (el.id === "auditcase") { state.auditCase = el.value; render(); }
});
document.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); palette(); }
  else if ((e.key === "Enter" || e.key === " ") && e.target.matches?.("g[data-act]")) { e.preventDefault(); actions[e.target.dataset.act](e.target).catch(report); }
  else if (e.key === "Escape") shell.classList.remove("nav-open");
  else if (e.key === "Enter" && e.target.name === "comment" && e.target.form?.id === "decision") e.preventDefault();   // a decision needs a click
});
addEventListener("popstate", render);
let resizing, lastWidth = innerWidth;
addEventListener("resize", () => {
  clearTimeout(resizing);
  resizing = setTimeout(() => { if (innerWidth !== lastWidth && $("#dash")) views.drawDashboard(state).catch(report); lastWidth = innerWidth; }, 120);
});
tooltips();
render();
