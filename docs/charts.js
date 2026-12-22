// Small charts out of plain elements: hover and keyboard focus show a tooltip.
const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => Object.assign(document.createElement(tag), { className: cls || "", textContent: text ?? "" });

function tip(node, text) {
  const box = $("tip");
  const show = (x, y, say = text) => {
    box.textContent = say;
    box.style.display = "block";
    box.style.left = Math.max(8, Math.min(x + 14, innerWidth - box.offsetWidth - 8)) + "px";
    box.style.top = Math.max(8, Math.min(y + 14, innerHeight - box.offsetHeight - 8)) + "px";
  };
  node.say = (say, x, y) => show(x, y, say);
  node.tabIndex = 0;
  node.setAttribute("role", "img");
  node.setAttribute("aria-label", text.replaceAll("\n", ", "));
  node.onpointermove = (e) => show(e.clientX, e.clientY);
  node.onfocus = () => { const r = node.getBoundingClientRect(); show(r.left, r.bottom - 8); };
  node.onpointerleave = node.onblur = () => { box.style.display = "none"; };
}

// Bars that can point left (a loss, grey) or right (a saving, colour) from a shared zero line.
function bars(id, rows) {
  const lo = Math.min(0, ...rows.map((r) => r.value)), hi = Math.max(0, ...rows.map((r) => r.value)), at = (v) => (v / (hi - lo)) * 98;
  for (const r of rows) {
    const row = el("div", "row"), name = el("div", "", r.label), plot = el("div", "plot"), bar = el("div", r.value < 0 ? "bar loss" : "bar");
    if (r.sub) name.append(el("small", "", r.sub));
    bar.style.left = at(Math.min(r.value, 0) - lo) + "%";
    bar.style.width = at(Math.abs(r.value)) + "%";
    if (lo < 0) { const zero = el("div", "zero"); zero.style.left = at(-lo) + "%"; plot.append(zero); }
    plot.append(bar);
    row.append(name, plot, el("div", "v", r.text));
    tip(row, r.tip);
    $(id).append(row);
  }
}

// lines: [{name, values, cls}], one value per label. Pointer or arrow keys move the crosshair.
function lines(id, labels, series, text) {
  const NS = "http://www.w3.org/2000/svg", W = 1000, H = 260, all = series.flatMap((s) => s.values);
  const lo = Math.floor(Math.min(...all) * 10) / 10, hi = Math.ceil(Math.max(...all) * 10) / 10;
  const x = (i) => (i / (labels.length - 1)) * W, y = (v) => H - ((v - lo) / (hi - lo)) * H;
  const box = el("div", "chart"), svg = document.createElementNS(NS, "svg"), key = el("div", "key"), cross = el("div", "cross");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("aria-hidden", "true");
  for (let v = lo; v <= hi + 1e-9; v += 0.1) {
    const g = document.createElementNS(NS, "path"); g.setAttribute("d", `M0 ${y(v)}H${W}`); g.setAttribute("class", "gridline"); svg.append(g);
    const t = el("span", "ytick", Math.round(v * 100)); t.style.top = (y(v) / H) * 100 + "%"; box.append(t);
  }
  for (const s of series) {
    const p = document.createElementNS(NS, "path");
    p.setAttribute("d", "M" + s.values.map((v, i) => `${x(i)} ${y(v)}`).join("L")); p.setAttribute("class", "line " + s.cls); svg.append(p);
    const k = el("span", "", s.name); k.prepend(el("i", s.cls)); key.append(k);
  }
  box.append(svg, cross);
  let at = labels.length - 1;
  tip(box, "");
  box.setAttribute("aria-label", "Line chart. Use the arrow keys to read each month, or open the table below.");
  const show = (px, py) => { cross.style.left = (at / (labels.length - 1)) * 100 + "%"; cross.style.display = "block"; box.say(text(at), px, py); };
  box.onpointermove = (e) => { const r = box.getBoundingClientRect(); at = Math.max(0, Math.min(labels.length - 1, Math.round(((e.clientX - r.left) / r.width) * (labels.length - 1)))); show(e.clientX, e.clientY); };
  const focus = () => { const r = box.getBoundingClientRect(); show(r.left + (at / (labels.length - 1)) * r.width, r.top + 20); };
  box.onfocus = focus;
  box.onkeydown = (e) => { const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (d) { e.preventDefault(); at = Math.max(0, Math.min(labels.length - 1, at + d)); focus(); } };
  const hide = box.onpointerleave; box.onpointerleave = box.onblur = () => { hide(); cross.style.display = "none"; };
  const ticks = el("div", "xticks");
  labels.forEach((l, i) => { if (l.endsWith("-01")) { const t = el("span", "", l.slice(0, 4)); t.style.left = (i / (labels.length - 1)) * 100 + "%"; ticks.append(t); } });
  $(id).append(key, box, ticks);
}

function table(id, rows, heads) {
  const d = el("details"), wrap = el("div", "scroll"), t = el("table"), head = t.createTHead().insertRow(), body = t.createTBody();
  for (const h of Object.values(heads)) head.append(el("th", "", h));
  for (const r of rows) {
    const tr = body.insertRow();
    for (const k of Object.keys(heads)) tr.insertCell().textContent = typeof r[k] === "number" ? r[k].toLocaleString("en-US", { maximumFractionDigits: 3 }) : r[k] ?? "";
  }
  wrap.append(t);
  d.append(el("summary", "", "Show the numbers"), wrap);
  $(id).append(d);
}
