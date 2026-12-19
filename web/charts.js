// Small SVG and HTML charts. Each mark carries a tooltip and each chart has a table view.
import { html, day } from "./ui.js";

const tip = lines => JSON.stringify(lines);           // [value, label, value, label, ...]
const round = n => Math.round(n * 10) / 10;

export const table = (heads, rows) => html`<details class="astable"><summary>View as table</summary><div class="scroll"><table>
  <thead><tr>${heads.map(h => html`<th>${h}</th>`)}</tr></thead><tbody>${rows.map(r => html`<tr>${r.map(c => html`<td>${c}</td>`)}</tr>`)}</tbody></table></div></details>`;

function ticks(max, count = 4) {
  const raw = max / count, power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map(m => m * power).find(s => s >= raw);
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => +(i * step).toFixed(6));
}

const gridlines = (marks, y, L, width, format = v => v) => marks.map(m => html`<line class="grid" x1="${L}" x2="${width}" y1="${y(m)}" y2="${y(m)}"/><text x="${L - 8}" y="${y(m) + 4}" text-anchor="end">${format(m)}</text>`);
// kinds is always [[key, label, colour class]]
const total = (d, kinds) => kinds.reduce((n, [k]) => n + d[k], 0);
const parts = (d, kinds) => kinds.filter(([k]) => d[k]).flatMap(([k, label]) => [d[k], label.toLowerCase()]);
const cross = (filter, value) => filter && html` data-act="cross" data-k="${filter}" data-v="${value}"`;

export const legend = kinds => html`<span class="legend">${kinds.map(([, label, tone]) => html`<span><i class="sq ${tone}"></i>${label}</span>`)}</span>`;

/** Columns over time, split by kind: [{label, title, [kind]: count}] */
export function stacked(data, kinds, width, label) {
  const H = 260, L = 34, B = 26, T = 18, marks = ticks(Math.max(4, ...data.map(d => total(d, kinds)))), top = marks.at(-1);
  const slot = (width - L) / data.length, bar = Math.min(24, slot * 0.7), y = v => round(T + (H - T - B) * (1 - v / top));
  const every = Math.ceil(50 / slot), peak = data.reduce((a, d, i) => total(d, kinds) > total(data[a], kinds) ? i : a, 0);
  return html`<svg class="chart" width="${width}" height="${H}" role="group" aria-label="${label}">${gridlines(marks, y, L, width)}
    ${data.map((d, i) => {
      const x = round(L + slot * i + (slot - bar) / 2), shown = kinds.filter(([k]) => d[k]), n = total(d, kinds);
      let sum = 0;
      return html`<g class="mark" tabindex="0" role="img" data-tip="${tip([n, "cases", d.title, "", ...parts(d, kinds)])}" aria-label="${d.title}: ${n} cases">
        <rect class="hit" x="${L + slot * i}" y="${T}" width="${slot}" height="${H - T - B}"/>
        ${shown.map(([k, , tone], j) => {
          const b = y(sum), t = y(sum += d[k]), last = j === shown.length - 1, h = Math.max(1, b - t - (last ? 0 : 2)), r = last ? Math.min(4, h, bar / 2) : 0;
          return html`<path class="${tone}" d="M${x} ${b}v${-(h - r)}q0 ${-r} ${r} ${-r}h${bar - 2 * r}q${r} 0 ${r} ${r}v${h - r}z"/>`;
        })}
        ${i === peak && html`<text class="strong" x="${x + bar / 2}" y="${y(n) - 6}" text-anchor="middle">${n}</text>`}</g>
        ${i % every === 0 && html`<text x="${x + bar / 2}" y="${H - 8}" text-anchor="middle">${d.label}</text>`}`;
    })}</svg>`;
}

/** One line over time: [{label, title, value}]. A null value leaves a gap. */
export function line(data, width, { label, unit, area, percent, extra = () => [] }) {
  const H = 260, L = percent ? 44 : 34, B = 26, T = 18, R = 40, known = data.filter(d => d.value != null);
  const marks = percent ? [0, 0.25, 0.5, 0.75, 1] : ticks(Math.max(4, ...known.map(d => d.value))), top = marks.at(-1);
  const slot = (width - L - R) / data.length, x = i => round(L + slot * (i + 0.5)), y = v => round(T + (H - T - B) * (1 - v / top)), every = Math.ceil(60 / slot);
  const show = v => percent ? `${Math.round(v * 100)}%` : v, runs = [];
  data.forEach((d, i) => { if (d.value == null) return; if (i && data[i - 1].value != null) runs.at(-1).push(i); else runs.push([i]); });
  const path = run => run.map((i, j) => `${j ? "L" : "M"}${x(i)} ${y(data[i].value)}`).join(""), last = data.findLastIndex(d => d.value != null), alone = new Set(runs.filter(r => r.length === 1).map(r => r[0]));
  return html`<svg class="chart" width="${width}" height="${H}" role="img" aria-label="${label}. The same data is in the table below.">${gridlines(marks, y, L, width - R, show)}
    ${area && runs.map(run => html`<path class="wash" d="${path(run)}L${x(run.at(-1))} ${y(0)}L${x(run[0])} ${y(0)}z"/>`)}
    ${runs.map(run => html`<path class="line" d="${path(run)}"/>`)}
    ${data.map((d, i) => html`<g class="mark point${i === last || alone.has(i) ? " on" : ""}" data-tip="${tip(d.value == null ? ["No data", d.title] : [show(d.value), unit, d.title, "", ...extra(d)])}">
      <rect class="hit" x="${x(i) - slot / 2}" y="${T}" width="${slot}" height="${H - T - B}"/>${d.value != null && html`<line class="cursor" x1="${x(i)}" x2="${x(i)}" y1="${T}" y2="${H - B}"/><circle class="s1" cx="${x(i)}" cy="${y(d.value)}" r="4.5"/>`}</g>
      ${i % every === 0 && html`<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${d.label}</text>`}`)}
    ${last >= 0 && html`<text class="strong" x="${x(last) + 8}" y="${y(data[last].value) + 4}">${show(data[last].value)}</text>`}</svg>`;
}

/** A tiny trend with no axis, for tiles and table rows. */
export function spark(values) {
  const known = values.filter(v => v != null), W = 96, H = 26;
  if (known.length < 2) return false;
  const low = Math.min(...known), range = Math.max(...known) - low || 1;
  const points = values.map((v, i) => v != null && [round(3 + i / (values.length - 1) * (W - 6)), round(H - 4 - (v - low) / range * (H - 8))]).filter(Boolean);
  return html`<svg class="spark" width="${W}" height="${H}" aria-hidden="true"><polyline points="${points.map(p => p.join()).join(" ")}"/><circle class="s1" cx="${points.at(-1)[0]}" cy="${points.at(-1)[1]}" r="2.5"/></svg>`;
}

/** Horizontal bars split by kind: [{label, [kind]: count, filter, extra}]. A row with a filter is a button. */
export function stackedBars(data, kinds) {
  const max = Math.max(...data.map(d => total(d, kinds))) || 1;
  return html`<div class="hbars">${data.map(d => {
    const n = total(d, kinds), split = parts(d, kinds), tips = tip([n, d.label, ...split, ...(d.extra || [])]), name = `${d.label}: ${n}. ${split.join(" ")}`;
    const body = html`<span>${d.label}</span><span class="track parts">${kinds.filter(([k]) => d[k]).map(([k, , tone]) => html`<i class="${tone}" style="width:${d[k] / max * 100}%"></i>`)}</span><b>${n}</b>`;
    return d.filter ? html`<button class="hbar mark" data-tip="${tips}" aria-label="${name}. Filter the page"${cross(...d.filter)}>${body}</button>`
      : html`<div class="hbar mark" role="img" tabindex="0" data-tip="${tips}" aria-label="${name}">${body}</div>`;
  })}</div>`;
}

/** Shaded grid: rows [{label, cells: [{value, text, tip}]}]. One hue, and a stronger colour means more. */
export function heatmap(rows, heads, { tone, max, filter }) {
  const top = max || Math.max(...rows.flatMap(r => r.cells.map(c => c.value || 0))) || 1;
  return html`<div class="heat ${tone}${filter && " named"}" style="--n:${heads.length}"><span></span>${heads.map(h => html`<span class="hh">${h}</span>`)}
    ${rows.map(r => html`${filter ? html`<button class="hl cross"${cross(filter, r.label)}>${r.label}</button>` : html`<span class="hl">${r.label}</span>`}${r.cells.map((c, i) =>
      html`<span class="cell mark${c.value == null && " none"}" tabindex="0" role="img" data-tip="${tip(c.tip)}" aria-label="${r.label}, ${heads[i]}: ${c.text}" style="--v:${Math.round((c.value || 0) / top * 75)}%">${c.text}</span>`)}`)}</div>`;
}

/** Middle 80% and median against the target line: [{label, low, mid, high, n}] */
export function ranges(data, width) {
  const phone = width < 560, row = 34, L = phone ? 124 : 150, R = 22, T = 24, B = 26, H = T + row * data.length + B, marks = ticks(Math.max(1.2, ...data.map(d => d.high)), phone ? 3 : 6), top = marks.at(-1);
  const x = v => round(L + (width - L - R) * v / top), pc = v => `${Math.round(v * 100)}%`;
  return html`<svg class="chart" width="${width}" height="${H}" role="group" aria-label="Share of target time used, by category">
    ${marks.map(m => html`<line class="grid" x1="${x(m)}" x2="${x(m)}" y1="${T}" y2="${H - B}"/><text x="${x(m)}" y="${H - 8}" text-anchor="middle">${pc(m)}</text>`)}
    <line class="target" x1="${x(1)}" x2="${x(1)}" y1="${T - 4}" y2="${H - B}"/><text class="strong" x="${x(1)}" y="${T - 10}" text-anchor="middle">Target, 100%</text>
    ${data.map((d, i) => { const y = T + row * i + row / 2; return html`<g class="mark dot" tabindex="0" role="img" data-tip="${tip([pc(d.mid), "median", pc(d.low), "fastest 10%", pc(d.high), "slowest 10%", d.n, "resolved cases"])}" aria-label="${d.label}: median ${pc(d.mid)} of target, slowest 10% above ${pc(d.high)}">
      <rect class="hit" x="0" y="${y - row / 2}" width="${width}" height="${row}"/><text class="name" x="0" y="${y + 4}">${d.label}</text>
      <line class="reach" x1="${x(d.low)}" x2="${x(d.high)}" y1="${y}" y2="${y}"/><circle class="s1" cx="${x(d.mid)}" cy="${y}" r="6"/></g>`; })}</svg>`;
}

/** Bands from stage to stage; width is the number of rows and colour is the kind. stages: [{title, key, order, name, filter}] */
export function flow(rows, stages, kinds, kindOf, width) {
  const H = 430, T = 30, gap = 12, post = 12, room = 130, columns = stages.map(s => s.order.map(v => ({ v, n: rows.filter(r => s.key(r) === v).length })).filter(c => c.n));
  const unit = (H - T - 8 - gap * (Math.max(...columns.map(c => c.length)) - 1)) / rows.length, x = i => round(i * (width - room - post) / (stages.length - 1));
  const nodes = columns.map(list => {
    let y = T + (H - T - 8 - unit * rows.length - gap * (list.length - 1)) / 2;
    return new Map(list.map(c => { const node = { ...c, y, h: c.n * unit, out: y, in: y }; y += node.h + gap; return [c.v, node]; }));
  });
  const bands = stages.slice(1).map((to, i) => {
    const from = stages[i], x1 = x(i) + post, x2 = x(i + 1), mid = (x1 + x2) / 2, counts = new Map(), links = [];
    for (const r of rows) { const k = JSON.stringify([from.key(r), kindOf(r), to.key(r)]); counts.set(k, (counts.get(k) || 0) + 1); }
    for (const a of nodes[i].values()) for (const [kind, label, tone] of kinds) for (const b of nodes[i + 1].values()) {
      const n = counts.get(JSON.stringify([a.v, kind, b.v]));
      if (n) { links.push({ a, b, n, h: n * unit, kind, label, tone, y1: a.out }); a.out += n * unit; }
    }
    for (const [kind] of kinds) for (const l of links) if (l.kind === kind) { l.y2 = l.b.in; l.b.in += l.h; }       // arrive in the same colour order
    return links.map(l => html`<path class="band mark ${l.tone}" data-tip="${tip([l.n, l.label.toLowerCase(), from.name(l.a.v), l.b.v === l.kind ? "" : "to " + to.name(l.b.v)])}"
      d="M${x1} ${round(l.y1)}C${mid} ${round(l.y1)} ${mid} ${round(l.y2)} ${x2} ${round(l.y2)}V${round(l.y2 + l.h)}C${mid} ${round(l.y2 + l.h)} ${mid} ${round(l.y1 + l.h)} ${x1} ${round(l.y1 + l.h)}z"/>`);
  });
  return html`<svg class="chart flowchart" width="${width}" height="${H}" role="group" aria-label="Cases by channel, category, priority and outcome">${bands}
    ${stages.map((s, i) => html`<text class="strong" x="${x(i)}" y="14">${s.title}</text>${[...nodes[i].values()].map(c => html`<g class="stage-node" data-tip="${tip([c.n, s.name(c.v), `${Math.round(c.n / rows.length * 100)}%`, "of these cases"])}"${s.filter && html` tabindex="0" role="button" aria-label="${s.name(c.v)}: ${c.n} cases. Filter the page"`}${cross(s.filter, c.v)}>
      <rect class="hit" x="${x(i)}" y="${round(c.y + c.h / 2 - Math.max(c.h, 18) / 2)}" width="${post + room}" height="${round(Math.max(c.h, 18))}"/><rect class="post" x="${x(i)}" y="${round(c.y)}" width="${post}" height="${round(Math.max(c.h, 2))}" rx="2"/>
      <text class="halo name" x="${x(i) + post + 7}" y="${round(c.y + c.h / 2 + 4)}">${s.name(c.v)} <tspan class="strong">${c.n}</tspan></text></g>`)}`)}</svg>`;
}

export function scatter(data, width) {                // [{id, date, used, late, category, priority, hours, target}]
  const H = 320, L = 48, B = 28, T = 14, R = 10, xs = data.map(d => +new Date(d.date));
  const lo = Math.min(...xs) - 864e5, hi = Math.max(...xs) + 864e5, marks = ticks(Math.max(1.2, ...data.map(d => d.used)), 5), top = marks.at(-1);
  const x = t => L + (width - L - R) * (t - lo) / (hi - lo), y = v => T + (H - T - B) * (1 - v / top);
  const n = Math.max(2, Math.min(7, Math.floor(width / 110), Math.round((hi - lo) / 864e5))), dates = Array.from({ length: n }, (_, i) => lo + (hi - lo) * (i + 0.5) / n);
  const points = data.map(d => ({ ...d, cx: round(x(+new Date(d.date))), cy: round(y(d.used)) }));
  return html`<svg class="chart" width="${width}" height="${H}" role="img" aria-label="Every resolved case against its target. The same data is in the table below.">
    ${marks.map(m => html`<line class="grid" x1="${L}" x2="${width}" y1="${y(m)}" y2="${y(m)}"/><text x="${L - 8}" y="${y(m) + 4}" text-anchor="end">${Math.round(m * 100)}%</text>`)}
    ${dates.map(t => html`<text x="${x(t)}" y="${H - 8}" text-anchor="middle">${day(t)}</text>`)}
    ${points.map(d => html`<g class="mark dot" data-tip="${tip([`${round(d.hours)} h`, `taken of a ${d.target} h target`, d.id, `${d.category}, ${d.priority}`])}">
      <circle class="hit" cx="${d.cx}" cy="${d.cy}" r="12"/>${d.late ? html`<path class="s2" d="M${d.cx} ${d.cy - 6}l6 10.5h-12z"/>` : html`<circle class="s1" cx="${d.cx}" cy="${d.cy}" r="4.5"/>`}</g>`)}
    <line class="target" x1="${L}" x2="${width}" y1="${y(1)}" y2="${y(1)}"/><text class="strong halo" x="${width - 4}" y="${y(1) - 7}" text-anchor="end">Target, 100%</text></svg>`;
}

// One shared tooltip for every [data-tip]. Labels are added as text, never as HTML.
export function tooltips() {
  const el = document.getElementById("tip");
  const show = (mark, px, py) => {
    const lines = JSON.parse(mark.dataset.tip);
    el.replaceChildren();
    for (let i = 0; i < lines.length; i += 2) {
      const row = document.createElement("div"), value = document.createElement("b");
      value.textContent = lines[i];
      row.append(value, " " + lines[i + 1]);
      el.append(row);
    }
    el.hidden = false;
    el.style.left = Math.max(8, Math.min(px + 14, innerWidth - el.offsetWidth - 8)) + "px";
    el.style.top = (py - el.offsetHeight - 12 < 8 ? py + 16 : py - el.offsetHeight - 12) + "px";
  };
  const at = e => e.target.closest?.("[data-tip]");
  document.addEventListener("pointermove", e => { const m = at(e); if (m) show(m, e.clientX, e.clientY); else el.hidden = true; });
  document.addEventListener("focusin", e => {
    const m = at(e);
    if (!m?.matches(":focus-visible")) { el.hidden = true; return; }
    const r = m.getBoundingClientRect();
    show(m, r.left + r.width / 2, r.top);
  });
  document.addEventListener("scroll", () => { el.hidden = true; }, true);
}
