// The 360 dashboard. Filters run in the browser, so every change is instant. Colour always means the outcome of a case.
import { $, PRIORITY, STATUS, day, empty, html, icon, load, percent, priorityPill, statusPill } from "./ui.js";
import { flow, heatmap, legend, line, ranges, scatter, spark, stacked, stackedBars, table } from "./charts.js";
import { head, lateText, optionList } from "./views.js";

const DAY = 864e5;
const OUTCOMES = [["ontime", "On time", "s1"], ["late", "Late", "s2"], ["open", "Open", "s3"], ["rejected", "Rejected", "s0"]];
const WAITING = [["ok", "Within target", "s3"], ["late", "Past target", "s2"]];
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const AGES = [["Under 1 day", 1], ["1 to 3 days", 3], ["3 to 7 days", 7], ["7 to 14 days", 14], ["14 to 30 days", 30], ["Over 30 days", Infinity]];
export const NO_FILTERS = { days: "90", category: "", priority: "", channel: "", product: "", team: "" };
const FIELD = { category: "category", priority: "priority", channel: "channel", product: "product", team: "assigned_team" };
const ALL = { category: "All categories", priority: "All priorities", channel: "All channels", product: "All products", team: "All teams" };

// ---------- Numbers ----------
const group = (rows, key) => rows.reduce((m, r) => { const k = key(r); m.has(k) ? m.get(k).push(r) : m.set(k, [r]); return m; }, new Map());
const dayOf = d => +new Date(d.slice(0, 10));
const weekday = t => (new Date(t).getUTCDay() + 6) % 7, monday = t => t - weekday(t) * DAY;
const isDone = d => d.breached != null, isOpen = d => d.open_age_hours != null;
const overdue = d => +d.target_hours > 0 && d.open_age_hours > +d.target_hours;
const outcome = d => isDone(d) ? +d.breached ? "late" : "ontime" : isOpen(d) ? "open" : "rejected";
const onTime = rows => { const done = rows.filter(isDone); return done.length ? done.filter(d => !+d.breached).length / done.length : null; };
function quantile(values, q) {
  if (!values.length) return null;
  const v = [...values].sort((a, b) => a - b), at = (v.length - 1) * q, low = Math.floor(at);
  return v[low] + ((v[low + 1] ?? v[low]) - v[low]) * (at - low);
}
const taken = (rows, q) => quantile(rows.filter(isDone).map(d => +d.turnaround_hours), q);
const tally = (rows, kinds, of) => Object.fromEntries(kinds.map(([k]) => [k, rows.filter(d => of(d) === k).length]));
const bySize = (rows, key) => [...group(rows, key)].sort((a, b) => b[1].length - a[1].length);
const hours = h => h == null ? "No data" : h < 48 ? `${h.toFixed(1)} h` : `${(h / 24).toFixed(1)} days`;
const share = v => v == null ? "No data" : percent(v);
const cases = n => `${n} ${n === 1 ? "case" : "cases"}`;

// ---------- Parts ----------
const panel = (title, hint, body, side) => html`<section class="card pad"><div class="cardhead tightest"><h2>${title}</h2>${side}</div><p class="hint">${hint}</p>${body}</section>`;
const section = (title, text) => html`<div class="sect"><h2>${title}</h2><p>${text}</p></div>`;
const kpi = (label, value, help, extra) => html`<div class="tile kpi"><span>${label}</span><b>${value}</b><small>${help}</small>${extra}</div>`;
const meter = v => v == null ? html`<span class="muted">No data</span>` : html`<span class="meter"><span class="track"><i style="width:${v * 100}%"></i></span>${percent(v)}</span>`;
function change(now, before, format, upIsGood, span) {
  if (now == null || before == null) return html`<small class="delta">No earlier period to compare</small>`;
  const diff = now - before, text = format(Math.abs(diff));
  if (!parseFloat(text)) return html`<small class="delta">Same as the ${span} before</small>`;
  const tone = upIsGood == null ? "" : (diff > 0) === upIsGood ? "better" : "worse";
  return html`<small class="delta ${tone}">${icon(diff > 0 ? "up" : "down")}${diff > 0 ? "Up" : "Down"} ${text} on the ${span} before</small>`;
}

export async function dashboard(state) {
  const data = (await load("performance")).filter(d => !+d.invalid), f = state.dash, url = state.session.dashboard_url;
  const select = (name, label, items) => html`<label class="inline"><span class="sr">${label}</span><select data-dash="${name}">${optionList(items, f[name])}</select></label>`;
  const values = name => [["", ALL[name]], ...[...new Set(data.map(d => d[FIELD[name]]))].filter(v => v && !v.startsWith("Not ")).sort().map(v => [v, name === "priority" && PRIORITY[v] ? `${v} · ${PRIORITY[v][0]}` : v])];
  return html`${head("Operational dashboard", "Where cases come from, how fast they move and where they get stuck.", url && html`<a class="btn" href="${url}" target="_blank" rel="noopener">${icon("link")}Databricks dashboard</a>`)}
    <div class="filters dashfilters">${select("days", "Period", [["90", "Last 90 days"], ["30", "Last 30 days"], ["7", "Last 7 days"]])}${Object.keys(FIELD).map(name => select(name, name[0].toUpperCase() + name.slice(1), values(name)))}
    <button class="btn" data-act="dash-reset" id="dashreset" hidden>${icon("x")}Clear filters</button></div><div id="dash"></div>`;
}

export async function drawDashboard(state) {
  const everything = await load("performance"), root = $("#dash"), f = state.dash;
  if (!root) return;
  document.querySelectorAll("[data-dash]").forEach(el => { el.value = f[el.dataset.dash]; });
  $("#dashreset").hidden = Object.keys(NO_FILTERS).every(k => f[k] === NO_FILTERS[k]);

  // Every chart below uses the same slice
  const today = new Date().setUTCHours(0, 0, 0, 0), days = +f.days, from = today - days * DAY;
  const matching = everything.filter(d => !+d.invalid && Object.entries(FIELD).every(([name, column]) => !f[name] || d[column] === f[name]));
  const rows = matching.filter(d => dayOf(d.created_date) >= from);
  if (!rows.length) { root.innerHTML = empty("dashboard", "No cases match these filters", "Choose a longer period, or clear a filter."); return; }
  const start = Math.min(...everything.map(d => dayOf(d.created_date)));
  // The period before has the same number of days. It is only used when the records go back that far.
  const before = matching.filter(d => dayOf(d.created_date) >= from - (days + 1) * DAY && dayOf(d.created_date) < from);
  const old = start <= from - (days + 1) * DAY && before.length ? before : null, span = `${days} days`;
  const open = rows.filter(isOpen), done = rows.filter(isDone), decided = rows.filter(d => d.decision);
  const width = root.clientWidth, inner = width - 42, half = innerWidth > 860 ? (width - 16) / 2 - 42 : inner;

  // Time buckets: days for short periods, weeks for long ones. Empty buckets are kept.
  const weekly = days > 30, bucket = weekly ? monday : t => t, byTime = group(rows, d => bucket(dayOf(d.created_date))), time = [];
  for (let t = bucket(from); t <= today; t += weekly ? 7 * DAY : DAY) time.push({ label: day(t), title: (weekly ? "Week of " : "") + day(t), rows: byTime.get(t) || [] });
  const when = weekly ? "Week starting" : "Date";
  const volume = time.map(b => ({ ...b, ...tally(b.rows, OUTCOMES, outcome) }));
  const trend = time.map(b => ({ ...b, value: onTime(b.rows), n: b.rows.filter(isDone).length }));

  // Open cases at the end of each day. A rejected case has no end date, so it is left out.
  const backlog = [], lasting = matching.filter(d => isOpen(d) || isDone(d)).map(d => [dayOf(d.created_date), d.resolved_date ? dayOf(d.resolved_date) : Infinity]);
  for (let t = from; t <= today; t += DAY) backlog.push({ label: day(t), title: day(t), value: lasting.filter(([a, b]) => a <= t && b > t).length });

  const channels = bySize(rows, d => d.channel), categories = bySize(rows, d => d.category), priorities = ["P1", "P2", "P3"];
  const same = v => v, names = Object.fromEntries(OUTCOMES.map(([k, label]) => [k, label]));
  const stages = [
    { title: "Channel", filter: "channel", key: d => d.channel, order: channels.map(([k]) => k), name: same },
    { title: "Category", filter: "category", key: d => d.category, order: categories.map(([k]) => k), name: same },
    { title: "Priority", filter: "priority", key: d => d.priority, order: [...priorities, "Not set"], name: p => PRIORITY[p] ? `${p} · ${PRIORITY[p][0]}` : p },
    { title: "Outcome", key: outcome, order: OUTCOMES.map(([k]) => k), name: k => names[k] }];

  const lateCell = list => {
    const n = list.filter(isDone).length, late = n ? 1 - onTime(list) : null;
    return { value: late, text: n ? percent(late) : "–", tip: n ? [percent(late), "resolved late", n, "resolved cases"] : ["None", "resolved yet"] };
  };
  const matrix = categories.map(([label, r]) => ({ label, cells: [...priorities.map(p => lateCell(r.filter(d => d.priority === p))), lateCell(r)] }));
  const pad = n => String(n).padStart(2, "0"), blocks = Array.from({ length: 8 }, (_, i) => `${pad(i * 3)}–${pad(i * 3 + 3)}`);
  const slots = tallySlots(rows), arrivals = WEEKDAYS.map((label, w) => ({ label, cells: blocks.map((b, i) => ({ value: slots[w][i], text: slots[w][i], tip: [slots[w][i], "cases received", `${label} ${b}`, "UTC"] })) }));
  const points = done.filter(d => +d.target_hours).map(d => ({ id: d.item_id, date: d.created_date, used: d.turnaround_hours / d.target_hours, late: !!+d.breached, category: d.category, priority: d.priority, hours: +d.turnaround_hours, target: +d.target_hours }));
  const spread = categories.map(([label]) => ({ label, v: points.filter(p => p.category === label).map(p => p.used) })).filter(d => d.v.length)
    .map(({ label, v }) => ({ label, n: v.length, low: quantile(v, 0.1), mid: quantile(v, 0.5), high: quantile(v, 0.9) }));

  const stateOf = d => overdue(d) ? "late" : "ok", ageOf = d => AGES.findIndex(([, max]) => d.open_age_hours / 24 < max);
  const waits = bySize(open, d => d.status).map(([s, r]) => ({ label: STATUS[s][0], n: r.length, ...tally(r, WAITING, stateOf), age: (r.reduce((n, d) => n + +d.open_age_hours, 0) / r.length / 24).toFixed(1) }));
  const ages = AGES.map(([label], i) => ({ label, ...tally(open.filter(d => ageOf(d) === i), WAITING, stateOf) }));
  const split = (groups, filter) => groups.map(([label, r]) => ({ label, filter: [filter, label], ...tally(r, OUTCOMES, outcome) }));
  const byChannel = split(channels, "channel"), byProduct = split(bySize(rows, d => d.product), "product"), byCategory = split(categories, "category");
  const teams = bySize(rows, d => d.assigned_team).map(([name, r]) => ({ name, n: r.length, open: r.filter(isOpen).length, overdue: r.filter(overdue).length, rate: onTime(r), median: taken(r, 0.5), p90: taken(r, 0.9), trend: time.map(b => b.rows.filter(d => d.assigned_team === name).length) }));
  const over = d => d.open_age_hours - d.target_hours, first = [...open].sort((a, b) => a.priority.localeCompare(b.priority) || over(b) - over(a)).slice(0, 10);

  // What stands out, worked out from the same slice. Groups with fewer than 5 resolved cases are ignored.
  const facts = [], worst = categories.flatMap(([c, r]) => priorities.map(p => ({ name: `${c}, ${p}`, r: r.filter(d => d.priority === p && isDone(d)) }))).filter(g => g.r.length >= 5)
    .map(g => ({ ...g, late: 1 - onTime(g.r) })).sort((a, b) => b.late - a.late)[0];
  const behind = [...teams].sort((a, b) => b.overdue - a.overdue)[0], slow = spread.filter(d => d.n >= 5).sort((a, b) => b.high - a.high)[0];
  if (worst?.late > 0) facts.push(["clock", `${percent(worst.late)} late`, `${worst.name}. The highest late rate, from ${worst.r.length} resolved cases.`]);
  if (waits[0]) facts.push(["stop", `${cases(waits[0].n)} waiting`, `${waits[0].label}. The largest queue, with an average age of ${waits[0].age} days.`]);
  if (behind?.overdue) facts.push(["warn", `${behind.overdue} past target`, `${behind.name}. The most open cases past their target.`]);
  if (slow) facts.push(["dashboard", `${slow.high.toFixed(1)}× target time`, `${slow.label}. One resolved case in ten took longer than this.`]);

  const late = open.filter(overdue).length, p1 = open.filter(d => d.priority === "P1").length, pending = open.filter(d => d.status === "PENDING_APPROVAL").length, approved = decided.filter(d => d.decision === "APPROVED").length;
  const ofOpen = n => html`<small class="delta">${open.length ? `${percent(n / open.length)} of open cases` : "No open cases"}</small>`;
  const outcomes = (title, list) => table([title, ...OUTCOMES.map(([, label]) => label), "Total"], list.map(d => [d.label, ...OUTCOMES.map(([k]) => d[k]), OUTCOMES.reduce((n, [k]) => n + d[k], 0)]));

  root.innerHTML = html`<div class="tiles">
      ${kpi("Cases received", rows.length, `In the last ${span}`, html`${spark(time.map(b => b.rows.length))}${change(rows.length, old?.length, cases, null, span)}`)}
      ${kpi("SLA compliance", share(onTime(rows)), "Resolved within target", html`${spark(trend.map(b => b.value))}${change(onTime(rows), old && onTime(old), v => `${Math.round(v * 100)} points`, true, span)}`)}
      ${kpi("Median time to resolve", hours(taken(rows, 0.5)), "Half of cases are faster", html`${spark(time.map(b => taken(b.rows, 0.5)))}${change(taken(rows, 0.5), old && taken(old, 0.5), v => `${v.toFixed(1)} h`, false, span)}`)}
      ${kpi("Open cases", open.length, "Not resolved yet", html`${spark(backlog.map(b => b.value))}<small class="delta">${percent(open.length / rows.length)} of cases received</small>`)}
      ${kpi("P1 alerts open", p1, "High-risk cases", ofOpen(p1))}
      ${kpi("Open past target", late, "Already late", ofOpen(late))}
      ${kpi("Waiting for approval", pending, "Need a manager", ofOpen(pending))}
      ${kpi("AI suggestions approved", decided.length ? `${approved} of ${decided.length}` : "No data", "Decided by a manager", html`<small class="delta">Only cases submitted in the app</small>`)}</div>
    ${facts.length > 0 && html`<section class="card facts" aria-label="What stands out">${facts.map(([i, value, text]) => html`<div>${icon(i)}<p><b>${value}</b>${text}</p></div>`)}</section>`}

    ${panel("How cases flow from channel to outcome", "Band width is the number of cases and colour is the outcome. Select a channel, category or priority to filter the whole page.",
      html`<div class="scroll">${flow(rows, stages, OUTCOMES, outcome, Math.max(inner, 760))}</div>${outcomes("Category", byCategory)}`, legend(OUTCOMES))}

    ${section("Volume and backlog", "How much arrives, and whether the team keeps up.")}
    <div class="two">${panel(weekly ? "Cases received per week" : "Cases received per day", weekly ? "By week starting. The first and last weeks are partial." : "By date received. Today is partial.", html`${stacked(volume, OUTCOMES, half, "Cases received, by outcome")}${outcomes(when, volume)}`, legend(OUTCOMES))}
    ${panel("Open cases at the end of each day", start >= from ? "Records start with this period, so the line builds up from zero. Rejected cases are left out." : "Includes cases received before this period. Rejected cases are left out.", html`${line(backlog, half, { label: "Open cases at the end of each day", unit: "open cases", area: true })}${table(["Date", "Open cases"], backlog.map(b => [b.label, b.value]))}`)}</div>
    <div class="two">${panel("When cases arrive", "Cases received by weekday and time of day (UTC). A stronger colour means more.", html`${heatmap(arrivals, blocks, { tone: "h1" })}${table(["Day", ...blocks], arrivals.map(r => [r.label, ...r.cells.map(c => c.value)]))}`)}
    ${panel("Channels and products", "Cases received, by outcome. Select a name to filter the page.", html`<h3>Channel</h3>${stackedBars(byChannel, OUTCOMES)}<h3>Product</h3>${stackedBars(byProduct, OUTCOMES)}${outcomes("Channel or product", [...byChannel, ...byProduct])}`, legend(OUTCOMES))}</div>

    ${section("Service levels", "How often cases finish within target, and how far the late ones overrun.")}
    ${done.length ? html`<div class="two">${panel("SLA compliance over time", `Share of resolved cases finished within target, by ${weekly ? "week" : "date"} received.`, html`${line(trend, half, { label: "SLA compliance over time", unit: "within target", percent: true, extra: b => [b.n, "resolved cases"] })}${table([when, "Within target", "Resolved cases"], trend.map(b => [b.label, share(b.value), b.n]))}`)}
    ${panel("Late rate by category and priority", "Share of resolved cases that missed their target. A stronger colour means more were late.", html`${heatmap(matrix, [...priorities, "All"], { tone: "h2", max: 1, filter: "category" })}${table(["Category", ...priorities, "All"], matrix.map(r => [r.label, ...r.cells.map(c => c.text)]))}`)}</div>
    ${panel("Typical and slowest cases, by category", "Share of the target time used by resolved cases. The dot is the median and the bar covers the middle 80% of cases.", html`${ranges(spread, inner)}${table(["Category", "Fastest 10%", "Median", "Slowest 10%", "Resolved cases"], spread.map(d => [d.label, percent(d.low), percent(d.mid), percent(d.high), d.n]))}`)}
    ${panel("Every resolved case against its target", "Share of target time used, by date received. Above the line means late.", html`${scatter(points, inner)}
      ${table(["Case", "Received", "Category", "Priority", "Hours taken", "Target hours", "Result"], points.map(p => [p.id, day(p.date), p.category, p.priority, p.hours.toFixed(1), p.target, p.late ? "Late" : "On time"]))}`, html`<span class="legend"><span><i></i>On time</span><span><i class="k2"></i>Late</span></span>`)}`
    : html`<section class="card pad"><p class="muted">No case in this selection is resolved yet.</p></section>`}

    ${section("Where work sits now", "Open cases, who holds them and what to pick up first.")}
    ${open.length > 0 && html`<div class="two">${panel("Where open cases are waiting", "Open cases by status.", html`${stackedBars(waits.map(w => ({ ...w, extra: [`${w.age} days`, "average age"] })), WAITING)}${table(["Status", "Within target", "Past target", "Average age (days)"], waits.map(w => [w.label, w.ok, w.late, w.age]))}`, legend(WAITING))}
    ${panel("How long open cases have waited", "Open cases by time since they were received.", html`${stackedBars(ages, WAITING)}${table(["Age", "Within target", "Past target"], ages.map(a => [a.label, a.ok, a.late]))}`, legend(WAITING))}</div>`}
    <section class="card"><div class="pad tight"><h2>Team scorecard</h2><p class="hint">Select a team to filter the page. P90 means 90% of cases were resolved within this time.</p></div><div class="scroll"><table class="rows static"><thead><tr><th>Team</th><th>Received</th><th>Received over time</th><th>Open</th><th>Past target</th><th>Resolved within target</th><th>Median time</th><th>P90 time</th></tr></thead>
      <tbody>${teams.map(t => html`<tr><td><button class="linkish cross" data-act="cross" data-k="team" data-v="${t.name}" aria-pressed="${f.team === t.name}">${t.name}</button></td><td class="num">${t.n}</td><td>${spark(t.trend)}</td><td class="num">${t.open}</td><td class="num">${t.overdue}</td><td>${meter(t.rate)}</td><td class="num">${hours(t.median)}</td><td class="num">${hours(t.p90)}</td></tr>`)}</tbody></table></div></section>
    ${first.length > 0 && html`<section class="card"><div class="pad tight"><h2>Open cases that need attention first</h2><p class="hint">Cases starting with HIST are sample history and cannot be opened in this app.</p></div><div class="scroll"><table class="rows static"><thead><tr><th>Case</th><th>Priority</th><th>Status</th><th>Category</th><th>Team</th><th>Age (days)</th><th>SLA</th></tr></thead>
      <tbody>${first.map(d => html`<tr><td><code>${d.item_id}</code></td><td>${priorityPill(d.priority)}</td><td>${statusPill(d.status)}</td><td>${d.category}</td><td>${d.assigned_team}</td><td class="num">${(d.open_age_hours / 24).toFixed(1)}</td><td>${over(d) > 0 ? lateText : "On time"}</td></tr>`)}</tbody></table></div></section>`}`;
}

/** Cases received per weekday (Monday first) and three-hour block. */
function tallySlots(rows) {
  const slots = WEEKDAYS.map(() => Array(8).fill(0));
  for (const d of rows) slots[weekday(dayOf(d.created_date))][Math.floor(d.created_hour / 3)]++;
  return slots;
}
