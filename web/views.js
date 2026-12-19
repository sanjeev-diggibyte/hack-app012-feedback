// One function per screen. Each returns the page content; app.js handles navigation and clicks.
import { $, EVENT, STATUS, ago, badges, due, empty, field, fullTime, html, icon, json, late, load, message, note, percent, pill, priorityPill, statusPill, time } from "./ui.js";
export { dashboard, drawDashboard, NO_FILTERS } from "./dashboard.js";

export const head = (title, sub, side) => html`<div class="head"><div><h1>${title}</h1><div class="sub">${sub}</div></div>${side}</div>`;
const can = (state, action) => state.session.permissions.includes(action);
export const optionList = (items, chosen) => items.map(([v, l]) => html`<option value="${v}"${v === chosen && html` selected`}>${l}</option>`);
const chips = (act, items, chosen) => html`<div class="chips" role="group" aria-label="Filter">${items.map(([v, l, n]) =>
  html`<button class="chip" id="${act}-${v}" data-act="${act}" data-v="${v}" aria-pressed="${v === chosen}">${l}<span>${n}</span></button>`)}</div>`;

// ---------- Shared case parts ----------
/** Read (signal, points) pairs back from the stored rationale, so every screen shows the same numbers. */
function scoreParts(text) {
  if (!text?.includes(": ")) return [];
  return text.slice(text.indexOf(": ") + 2).split(". Category based")[0].split("; ").map(p => {
    const i = p.lastIndexOf(" +");
    return [p[0].toUpperCase() + p.slice(1, i), +p.slice(i + 2)];
  });
}

function scoreCard(c) {
  const parts = scoreParts(c.score_rationale), total = parts.reduce((n, p) => n + p[1], 0);
  return html`<section class="card pad"><div class="cardhead"><h2>How the priority was set</h2><span class="score"><b>${c.priority_score}</b> / 100</span></div>
    ${parts.map(([name, n]) => html`<div class="points"><span>${name}</span><span class="track"><i style="width:${n}%"></i></span><b>+${n}</b></div>`)}
    <p class="hint">${total > 100 && `Signals add up to ${total}; the maximum is 100. `}70 or more is P1, 40 to 69 is P2, below 40 is P3. Fixed rules add these points, not the AI.</p></section>`;
}

function aiCard(state, { summary, action, team, cited, confidence }) {
  const known = cited.map(id => state.session.policies.find(p => p.article_id === id)).filter(Boolean);
  return html`<section class="card pad"><div class="cardhead"><h2>${icon("spark")}AI recommendation</h2><span class="pill orange">Draft, needs a person</span></div>
    <h3>What happened</h3><p>${summary || "Not available"}</p><h3>Suggested recovery step</h3>${message(action)}
    <dl class="fields">${field("Suggested team", team)}${field("AI confidence", percent(confidence))}</dl>
    ${known.map(p => html`<details class="policy"><summary>${icon("doc")}<span>${p.title}</span><code>${p.article_id}</code></summary><p>${p.approved_text}</p></details>`)}
    <p class="hint">The AI can be wrong. It cannot act on its own.</p></section>`;
}
const fromCase = c => ({ summary: c.ai_summary ?? c.ai_summary_snippet, action: c.ai_suggested_action, team: c.ai_suggested_team, cited: json(c.ai_cited_articles || "[]"), confidence: c.ai_confidence });
const refused = reason => note("orange", "stop", html`<b>This request was not accepted.</b> ${reason}`);

// ---------- Submit ----------
export async function submit(state) {
  if (state.result) return result(state);
  const f = await load("form", 600), chosen = state.sample, s = f.samples[chosen] || {};
  const pick = (name, label, items) => html`<label class="control"><span>${label}</span><select name="${name}">${optionList(items, s[name])}</select><em class="err" data-err="${name}"></em></label>`;
  const sample = (i, name, kind, mark) => html`<button class="sample" id="sample-${i}" data-act="sample" data-v="${i}" aria-pressed="${chosen === i}">${icon(mark)}<span>${name}${kind && html`<small>${kind}</small>`}</span></button>`;
  return html`${head("Submit feedback", "Enter what the customer told you. The analysis usually takes 5 to 15 seconds.")}
    <div class="compose"><form class="card pad" id="feedback" novalidate>
      <div class="three">${pick("customer_id", "Customer", f.customers.map(c => [c.customer_id, `${c.customer_id} · ${c.masked_name} · ${c.segment}`]))}
      ${pick("product_id", "Product", f.products.map(p => [p.product_id, p.product_name]))}${pick("channel", "Channel", f.channels.map(c => [c, c]))}</div>
      <label class="control"><span>Customer message</span><textarea name="text" rows="9" maxlength="2000" placeholder="For example: I was charged an annual fee on a card I was told was free.">${s.text}</textarea><em class="err" data-err="text"></em></label>
      <div class="formfoot"><span class="hint">${icon("lock")}Card, phone, account and email details are removed before saving.</span><span class="hint num" id="count">${(s.text || "").length} / 2000</span>
      <button class="btn primary" type="submit">Submit and analyse</button></div></form>
    <section class="samples"><h2>Start from a sample</h2>${sample(-1, "Write my own message", "", "pen")}
      ${f.samples.map((x, i) => sample(i, x.title, x.kind, x.kind === "Safety test" ? "lock" : "doc"))}</section></div>`;
}

export const analysing = () => html`<div class="analysing"><div class="pulse">${icon("spark")}</div><h1>Analysing the message</h1>
  <p>Removing sensitive data, scoring the case and drafting a recovery step. This usually takes 5 to 15 seconds.</p><div class="bar"><i></i></div></div>`;

function result(state) {
  const r = state.result, hidden = (r.text.match(/\[NUMBER\]|\[EMAIL\]/g) || []).length;
  const top = head(html`Analysis <code>${r.case_id}</code>`, badges(r), html`<div class="actions"><a class="btn" href="/cases/${r.case_id}">Open case</a><button class="btn" data-act="new">New submission</button></div>`);
  if (r.status === "INVALID") return html`${top}${refused(r.invalid_reason)}<section class="card pad"><h2>What to do instead</h2><p>Describe the customer's banking issue in plain words, such as a fee, a card, a loan, the app or a branch visit. For anything urgent, contact your Service Manager.</p></section>`;
  return html`${top}${r.status === "PENDING_APPROVAL" ? note("blue", "clock", html`<b>Waiting for a Service Manager.</b> Nothing happens for the customer until the recommendation is approved.`)
    : note("green", "check", html`<b>Sent to the ${r.assigned_team}.</b> This is a low-risk case, so no approval is needed.`)}
    <section class="card pad"><div class="cardhead"><h2>Sensitive data removed</h2><span class="hint">${hidden ? `${hidden} detail${hidden > 1 ? "s" : ""} removed` : "Nothing to remove"}</span></div>
      <div class="two"><div><h3>What you typed (only on this screen)</h3>${message(state.original)}</div><div><h3>What is saved and sent to the AI</h3>${message(r.text)}</div></div></section>
    <div class="two top"><div class="stack"><section class="card pad"><div class="cardhead"><h2>Category</h2><span class="hint">${percent(r.category_confidence)} sure</span></div><p class="big">${r.category}</p>
      <p class="hint">${r.needs_human_review ? "Low confidence: a person must check the category." : "Sorted by a model trained on past feedback."}</p></section>${scoreCard(r)}</div>
      ${aiCard(state, { summary: r.ai.summary, action: r.ai.suggested_action, team: r.ai.suggested_team, cited: r.ai.cited_articles, confidence: r.ai.confidence })}</div>`;
}

// ---------- Approvals: queue on the left, decision on the right ----------
export async function approvals(state, id) {
  const waiting = (await load("cases")).filter(c => c.status === "PENDING_APPROVAL").sort((a, b) => a.priority.localeCompare(b.priority) || a.created_at.localeCompare(b.created_at));
  if (!waiting.length) return html`${head("Approvals", "The AI recommends. You decide.")}${empty("check", "Nothing is waiting for you", "New recommendations appear here as soon as they need a decision.", html`<a class="btn" href="/cases">See all cases</a>`)}`;
  const asked = waiting.find(x => x.case_id === id);
  if (id && !asked) return empty("check", "This case is not waiting for a decision", "Someone may have decided already.", html`<div class="actions"><a class="btn" href="/cases/${id}">Open the case</a><a class="btn primary" href="/approvals">Back to the queue</a></div>`);
  const c = asked || waiting.find(x => x.case_id === state.tracked?.id) || waiting[0], own = c.submitted_by === state.session.user.user_id;
  if (asked) state.track(c.case_id, c.status);
  const off = own && html` disabled`;
  return html`<div class="split" data-open="${!!id}"><section class="queue" aria-label="Waiting for a decision"><header><h1>Approvals</h1><span class="count">${waiting.length}</span></header>
    <div class="queuelist" data-keep="queue">${waiting.map(x => html`<a class="qitem" href="/approvals/${x.case_id}"${x === c && html` aria-current="true"`}>
      <span class="qtop">${priorityPill(x.priority)}<b>${x.category}</b><time>${ago(x.created_at)}</time></span><span class="qtext">${x.text}</span><span class="qfoot"><code>${x.case_id}</code><span class="${late(x) ? "latetext" : ""}">${due(x)}</span></span></a>`)}</div></section>
    <section class="detail" aria-label="Selected case"><div class="detailbody" data-keep="detail-${c.case_id}"><a class="back" href="/approvals">${icon("left")}Queue</a>
      ${head(html`<code>${c.case_id}</code>`, badges(c))}
      <section class="card pad"><h2>Customer message</h2>${message(c.text)}<dl class="fields">${field("Category", c.category)}${field("Channel", c.channel)}${field("Customer", c.customer_id)}${field("Resolve by", `${time(c.sla_due_at)} UTC`)}</dl></section>
      ${aiCard(state, fromCase(c))}${scoreCard(c)}
      <section class="card pad guardrail">${icon("lock")}<div><h2>The AI cannot act on its own</h2><p>It can read the message and draft a suggestion. It cannot approve, pay, block a card or close a case.</p></div><button class="btn" data-act="ai-try" data-id="${c.case_id}">Let the AI try to approve</button></section></div>
      <form class="decision" id="decision" data-id="${c.case_id}" novalidate>${own && html`<p class="ownnote">${icon("warn")}You submitted this case, so someone else must decide. Switch to Manager One to continue.</p>`}
        <input name="comment" aria-label="Comment, needed to reject" placeholder="Comment (needed to reject)" autocomplete="off" value="${state.comments[c.case_id]}"${off}>
        <button class="btn danger" type="submit" value="reject"${off}>${icon("x")}Reject</button><button class="btn primary" type="submit" value="approve"${off}>${icon("check")}Approve</button></form></section></div>`;
}

// ---------- Cases ----------
const INTRO = { FRONTLINE_AGENT: "The cases you submitted.", COMPLIANCE_VIEWER: "Read-only. Customer data is masked and your access is logged." };
const GROUPS = {
  all: ["All", () => true], waiting: ["Pending approval", c => c.status === "PENDING_APPROVAL"],
  active: ["In progress", c => ["SUBMITTED", "TRIAGED", "APPROVED", "REJECTED", "IN_PROGRESS"].includes(c.status)],
  done: ["Resolved and closed", c => ["RESOLVED", "CLOSED"].includes(c.status)], late: ["Past target", late], invalid: ["Not accepted", c => c.status === "INVALID"] };

export async function cases(state, id) {
  if (id) return caseDetail(state, id);
  const all = await load("cases"), intro = INTRO[state.session.user.role] || "All customer cases, newest first.";
  if (!all.length) return html`${head("Cases", intro)}${empty("cases", "No cases yet", "They appear here after feedback is submitted.", can(state, "submit") && html`<a class="btn primary" href="/submit">Submit feedback</a>`)}`;
  return html`${head("Cases", intro)}
    <div class="filters"><label class="find">${icon("search")}<input type="search" id="casefind" placeholder="Search by ID, category or team" aria-label="Search cases" value="${state.find}"></label>
    ${chips("case-group", Object.entries(GROUPS).map(([k, [l, test]]) => [k, l, all.filter(test).length]), state.group)}</div><div id="caselist">${caseList(state, all)}</div>`;
}

const none = html`<span class="muted">None</span>`;
export const lateText = html`<span class="latetext">Late</span>`;
export function caseList(state, all) {
  const q = state.find.trim().toLowerCase();
  const shown = all.filter(GROUPS[state.group][1]).filter(c => !q || [c.case_id, c.category, c.assigned_team, c.customer_id, STATUS[c.status][0], c.priority].join(" ").toLowerCase().includes(q));
  if (!shown.length) return empty("search", "No cases match", "Try another word or filter.", html`<button class="btn" data-act="case-reset">Clear filters</button>`);
  return html`<div class="card scroll"><table class="rows"><thead><tr><th>Case</th><th>Priority</th><th>Status</th><th>Category</th><th>Team</th><th>SLA</th><th>Received (UTC)</th></tr></thead>
    <tbody>${shown.map(c => html`<tr data-href="/cases/${c.case_id}"><td><a href="/cases/${c.case_id}"><code>${c.case_id}</code></a></td><td>${c.status === "INVALID" ? none : priorityPill(c.priority)}</td><td>${statusPill(c.status)}</td>
      <td>${c.category || "Not set"}</td><td>${c.assigned_team || "Not assigned"}</td><td>${c.status === "INVALID" || c.sla_breached == null ? none : c.sla_breached ? lateText : "On time"}</td><td class="num">${time(c.created_at)}</td></tr>`)}</tbody></table></div>`;
}

const NEXT = { APPROVED: ["IN_PROGRESS", "Start work", "play"], REJECTED: ["IN_PROGRESS", "Start manual handling", "play"], IN_PROGRESS: ["RESOLVED", "Mark as resolved", "check"], RESOLVED: ["CLOSED", "Close case", "lock"] };
function nextStep(state, c) {
  if (c.status === "PENDING_APPROVAL") return note("blue", "clock", html`<b>Waiting for a manager's decision.</b> ${can(state, "approve") ? html`<a href="/approvals/${c.case_id}">Review it now</a>` : "Managers decide on the Approvals page."}`);
  if (!NEXT[c.status] || !can(state, "progress")) return "";
  const [target, label, mark] = NEXT[c.status], signoff = target === "CLOSED" && c.priority === "P1";
  return html`<form class="card pad" id="progress" data-id="${c.case_id}" data-status="${target}" novalidate><div class="cardhead"><h2>Next step</h2></div>
    <label class="control"><span>${signoff ? "Sign-off comment (required for P1)" : "Comment (optional)"}</span><input name="comment" autocomplete="off"><em class="err" data-err="comment"></em></label><button class="btn primary" type="submit">${icon(mark)}${label}</button></form>`;
}

async function caseDetail(state, id) {
  const { case: c, audit } = await load("cases/" + encodeURIComponent(id)), masked = state.session.user.role === "COMPLIANCE_VIEWER";
  state.track(c.case_id, c.status);
  return html`<a class="back always" href="/cases">${icon("left")}Cases</a>${head(html`<code>${c.case_id}</code>`, badges(c))}
    <div class="casegrid"><div class="stack"><section class="card pad"><h2>Customer message${masked && " (masked)"}</h2>${message(masked ? c.text_snippet : c.text)}
      <dl class="fields">${field("Customer", c.customer_id)}${field("Team", c.assigned_team)}${field("Category", c.category)}${field("Resolve by", c.sla_due_at && `${time(c.sla_due_at)} UTC`)}</dl></section>
      ${c.status === "INVALID" ? refused(c.invalid_reason) : html`${aiCard(state, fromCase(c))}${scoreCard(c)}`}</div>
    <div class="stack">${nextStep(state, c)}<section class="card pad"><h2>History</h2>${timeline(audit)}</section></div></div>`;
}

// ---------- Audit ----------
/** One readable sentence for an audit entry. */
function describe(e) {
  const d = json(e.details_json), s = d.suggestion;
  switch (e.event_type) {
    case "STATUS_CHANGED": return `${STATUS[d.from][0]} → ${STATUS[d.to][0]}${d.comment ? ` · ${d.comment}` : ""}`;
    case "AI_SUGGESTION": return s.intent === "UNSUPPORTED" ? `Refused: ${s.unsupported_reason}` : `${s.suggested_action} (policy ${s.cited_articles.join(", ")})`;
    case "CASE_SCORED": return `${d.category}, ${d.priority}, ${d.priority_score} out of 100`;
    case "VALIDATION_FAILED": return Object.values(d.errors).join(" ");
    case "CASE_SUBMITTED": return `Received by ${d.channel}`;
    case "AI_FALLBACK": return "No valid AI suggestion. Sent for manual triage.";
    default: return d.reason || d.comment || (d.scope ? `Opened the ${d.scope}` : "No comment");
  }
}
const who = e => e.actor_id === "system" ? "AI and system" : e.actor_id;
const event = e => EVENT[e.event_type] || [e.event_type, "dot"];
const timeline = events => events.length ? html`<ol class="timeline">${events.map(e => html`<li class="${event(e)[2]}"><span class="node">${icon(event(e)[1])}</span><div><b>${event(e)[0]}</b><p>${describe(e)}</p><small>${who(e)} · ${fullTime(e.event_ts)} UTC</small></div></li>`)}</ol>` : html`<p class="hint">No entries yet.</p>`;

const DECISIONS = ["DECISION_APPROVED", "DECISION_REJECTED", "DECISION_P1_CLOSURE_APPROVED"];
const KINDS = {
  all: ["All events", null], ai: ["AI decisions", ["AI_SUGGESTION", "AI_FALLBACK", "CASE_SCORED"]], decisions: ["Manager decisions", DECISIONS],
  refused: ["Refused attempts", ["ACTION_DENIED", "VALIDATION_FAILED"]], submissions: ["Submissions", ["CASE_SUBMITTED"]], views: ["Views and checks", ["VIEWED_BY_COMPLIANCE", "VIEWED_BY_ADMIN", "AI_CHECKED"]] };
const tile = (label, value, help) => html`<div class="tile"><span>${label}</span><b>${value}</b>${help && html`<small>${help}</small>`}</div>`;

export async function audit(state) {
  const all = await load("audit"), ids = [...new Set(all.map(e => e.case_id).filter(Boolean))].sort();
  const count = (rows, kinds) => kinds ? rows.filter(e => kinds.includes(e.event_type)).length : rows.length;
  if (!ids.includes(state.auditCase)) state.auditCase = "";
  const ofCase = all.filter(e => !state.auditCase || e.case_id === state.auditCase), kinds = KINDS[state.kind][1];
  const shown = ofCase.filter(e => !kinds || kinds.includes(e.event_type));
  const masking = state.session.user.role === "COMPLIANCE_VIEWER" ? "Sensitive data is masked" : "Card, phone, account and email details are never stored";
  return html`${head("Audit log", `Entries can be added but not edited or deleted. ${masking}, and opening this page is logged.`)}
    <div class="tiles">${tile("Entries loaded", all.length, "The latest 500 at most")}${tile("AI suggestions", count(all, ["AI_SUGGESTION", "AI_FALLBACK"]), "Including fallbacks")}${tile("Manager decisions", count(all, DECISIONS), "Approvals and rejections")}${tile("Refused attempts", count(all, KINDS.refused[1]), "Blocked by the rules")}</div>
    <div class="filters"><label class="inline"><span class="sr">Case</span><select id="auditcase">${optionList([["", "All cases"], ...ids.map(i => [i, i])], state.auditCase)}</select></label>
    ${chips("audit-kind", Object.entries(KINDS).map(([k, [l, t]]) => [k, l, count(ofCase, t)]), state.kind)}</div>
    ${shown.length ? html`<div class="card scroll"><table class="rows"><thead><tr><th>Time (UTC)</th><th>Event</th><th>What happened</th><th>Who</th><th>Case</th></tr></thead><tbody>${shown.map(e => html`<tr data-act="entry" data-i="${all.indexOf(e)}">
      <td class="num">${fullTime(e.event_ts)}</td><td><button class="linkish"><span class="ev ${event(e)[2]}">${icon(event(e)[1])}${event(e)[0]}</span></button></td><td class="wide">${describe(e)}</td><td>${who(e)}</td><td>${e.case_id ? html`<code>${e.case_id}</code>` : none}</td></tr>`)}</tbody></table></div>`
    : empty("search", "No entries match", "Choose another filter.")}`;
}

export const entry = e => html`<header><div><h2>${event(e)[0]}</h2><p>${who(e)} · ${fullTime(e.event_ts)} UTC</p></div><button class="ghost" data-act="close-dialog" aria-label="Close">${icon("x")}</button></header>
  <div class="sheetbody"><p>${describe(e)}</p><h3>Technical details</h3><pre>${JSON.stringify(json(e.details_json), null, 2)}</pre></div>`;

// ---------- Setup ----------
export async function setup() {
  const s = await load("setup"), ready = s.searchable >= s.approved && s.approved > 0;
  const row = (ok, title, text) => html`<li>${pill(ok ? "Ready" : "Needs attention", ok ? "green" : "red", ok ? "check" : "warn")}<b>${title}</b><span>${text}</span></li>`;
  return html`${head("Setup", "What the app is connected to, and whether it is ready.", html`<button class="btn primary" data-act="test-ai">${icon("spark")}Test AI connection</button>`)}
    <section class="card"><ul class="checks">${row(true, "Database", `${s.users} users, ${s.cases} live cases`)}${row(s.model_ready, "Category model", s.model_ready ? "Loaded" : "Missing. Run 02_model.")}${row(ready, "Policies", `${s.approved} approved, ${s.searchable} searchable`)}</ul></section>
    <section class="card pad"><h2>Connections</h2><dl class="fields">${field("Data", html`<code>${s.schema}</code>`)}${field("AI model", html`<code>${s.llm}</code>`)}${field("Policy search", html`<code>${s.embedding}</code>`)}</dl></section>`;
}
