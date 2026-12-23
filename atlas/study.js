/* Study: shows CP Atlas topics (window.CPA from topics.js). Styles in study.css. */
(function () {
"use strict";
const TABS = [["idea", "Idea"], ["theorem", "Theorem"], ["proof", "Proof"], ["cpp", "C++"], ["notes", "Notes"]];
const LEVEL = { basic: "Basic", inter: "Intermediate", advanced: "Advanced" };
const topic = id => window.CPA && Object.prototype.hasOwnProperty.call(CPA.topics, id) ? CPA.topics[id] : null;
const domainName = slug => (CPA.domains.find(d => d.id === slug) || { t: slug }).t;
let lastTab = "idea", serial = 0;

function h(tag, cls, ...kids) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  e.append(...kids);
  return e;
}
function button(cls, onclick, ...kids) {
  const b = h("button", cls, ...kids);
  b.type = "button";
  b.addEventListener("click", onclick);
  return b;
}

/* ---------- light markdown: `code`, **bold**, lists, line breaks ---------- */
const INLINE = /`([^`]+)`|\*\*(\S(?:.*?\S)?)\*\*/g;
function inline(el, s) {
  let at = 0;
  for (const m of s.matchAll(INLINE)) {
    el.append(s.slice(at, m.index), m[1] != null ? h("code", "", m[1]) : h("strong", "", m[2]));
    at = m.index + m[0].length;
  }
  el.append(s.slice(at));
  return el;
}
/* The marker stays exactly as written: a leading "-" can be a minus sign in a formula. */
function prose(text) {
  const box = h("div", "st-prose");
  let gap = false;
  for (const line of text.split("\n")) {
    if (!line.trim()) { gap = true; continue; }
    const [, pad, mark, rest] = /^(\s*)(?:([•*-]|\d{1,2}\.)\s+)?(.*)$/.exec(line);
    const row = h("div", mark ? "st-li" : "st-p");
    if (mark) row.append(h("span", "st-mark", mark + " "), inline(h("span", "st-item"), rest));
    else inline(row, rest);
    const depth = Math.min(3, Math.ceil(pad.length / 2));
    if (depth) row.classList.add("st-in" + depth);
    if (gap && box.firstChild) row.classList.add("st-gap");
    gap = false;
    box.append(row);
  }
  return box;
}
const plain = s => s.replace(INLINE, (m, code, bold) => code != null ? code : bold);

/* ---------- C++ ---------- */
const words = s => new Set(s.split(" "));
const KEYWORD = words("alignas alignof asm auto break case catch class co_await co_return co_yield concept const consteval constexpr constinit const_cast continue decltype default delete do dynamic_cast else enum explicit export extern false final for friend goto if inline mutable namespace new noexcept not and or xor nullptr operator override private protected public register reinterpret_cast requires return sizeof static static_assert static_cast struct switch template this thread_local throw true try typedef typeid typename union using virtual volatile while");
const TYPE = words("void bool char short int long float double signed unsigned wchar_t ll ull ld lll u32 u64 u128 i64 i128 pii pll vi vll __int128 string string_view vector array deque queue priority_queue stack list forward_list map multimap set multiset unordered_map unordered_set unordered_multimap unordered_multiset bitset pair tuple optional variant function complex span initializer_list numeric_limits mt19937 mt19937_64 uniform_int_distribution uniform_real_distribution ostream istream stringstream istringstream ostringstream greater less hash tree rope");
/* Order matters: comments and strings first, so nothing inside them is read as code. */
const TOKEN = new RegExp([
  /(\/\/(?:\\\r?\n|[^\n])*|\/\*[\s\S]*?(?:\*\/|$))/,                                             // 1 comment
  /((?:u8|[uUL])?R"([^()\\\s"]{0,16})\([\s\S]*?\)\3"|(?:u8|[uUL])?"(?:\\[\s\S]|[^"\\\n])*"?|(?:u8|[uUL])?'(?:\\[\s\S]|[^'\\\n])*'?)/, // 2 string (3 raw delimiter)
  /(^[ \t]*#[ \t]*[a-z_]*)([ \t]*<[^>\n]*>)?/,                                                     // 4 directive, 5 <header>
  /(\.?\d(?:[eEpP][+-]|'?[\w.])*)/,                                                                // 6 number
  /([A-Za-z_]\w*)/                                                                                 // 7 word
].map(r => r.source).join("|"), "gm");
function highlight(src) {
  const code = h("code");
  let at = 0;
  const add = (cls, s) => code.append(cls ? h("span", cls, s) : s);
  for (const m of src.matchAll(TOKEN)) {
    if (m.index > at) add("", src.slice(at, m.index));
    at = m.index + m[0].length;
    if (m[1]) add("st-c", m[1]);
    else if (m[2]) add("st-s", m[2]);
    else if (m[4]) { add("st-k", m[4]); if (m[5]) add(/include\s*$/.test(m[4]) ? "st-s" : "", m[5]); }
    else if (m[6]) add("st-n", m[6]);
    else add(KEYWORD.has(m[7]) ? "st-k" : TYPE.has(m[7]) || /_t$|^[A-Z]\w*[a-z]/.test(m[7]) ? "st-t" : "", m[7]);
  }
  add("", src.slice(at));
  return code;
}
function copyOld(text) {
  const back = document.activeElement, t = h("textarea", "st-off");
  t.value = text;
  t.readOnly = true;
  document.body.append(t);
  t.select();
  t.setSelectionRange(0, text.length);
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (e) { /* reported by the caller */ }
  t.remove();
  if (back && back.focus) back.focus({ preventScroll: true });
  return ok;
}
async function copy(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch (e) { return copyOld(text); }
}
function codeBox(src) {
  const label = h("span", "", "Copy");
  label.setAttribute("aria-live", "polite");
  let timer;
  const b = button("st-copy", async () => {
    label.textContent = await copy(src) ? "Copied" : "Select the code to copy it";
    clearTimeout(timer);
    timer = setTimeout(() => { label.textContent = "Copy"; }, 1800);
  }, label);
  const pre = h("pre", "", highlight(src));
  pre.tabIndex = 0;
  pre.setAttribute("role", "region");
  pre.setAttribute("aria-label", "C++ code");
  return h("div", "st-code", h("div", "st-codebar", b), pre);
}

/* ---------- tabs ---------- */
const bullets = a => prose(a.map(s => "• " + s.replace(/\n/g, "\n  ")).join("\n"));
const part = (title, body) => h("section", "", h("h3", "", title), body);
const BODY = {
  idea: t => [prose(t.i), part("Complexity", prose(t.cx)), part("Why it is useful", prose(t.w)), part("What it can do", prose(t.u))],
  theorem: t => [prose(t.s)],
  proof: t => [prose(t.pf)],
  cpp: t => [codeBox(t.c)],
  notes: t => [part("Pitfalls", bullets(t.pt)), part("Practice", bullets(t.pr))]
};
function playIcon() {
  const ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg"), p = document.createElementNS(ns, "path");
  s.setAttribute("viewBox", "0 0 24 24");
  s.setAttribute("aria-hidden", "true");
  p.setAttribute("d", "M8 5.5v13L18.5 12z");
  s.append(p);
  return s;
}

function render(container, id, opts) {
  opts = opts || {};
  const t = topic(id), same = container.dataset.study === id;
  if (!t) {
    delete container.dataset.study;
    container.replaceChildren(h("div", "study", h("p", "st-meta", "There is no topic here.")));
    return;
  }
  const want = String(opts.tab || "").toLowerCase(), hit = TABS.find(([k, name]) => k === want || name.toLowerCase() === want);
  if (hit) lastTab = hit[0];

  const uid = "st" + ++serial, root = h("div", "study"), row = h("div", "st-tabs"), body = h("div", "st-body");
  row.setAttribute("role", "tablist");
  row.setAttribute("aria-label", "Parts of this topic");
  body.id = uid;
  body.tabIndex = -1;
  body.setAttribute("role", "tabpanel");
  function show(key) {
    lastTab = key;
    for (const b of row.children) {
      const on = b.dataset.tab === key;
      b.setAttribute("aria-selected", on);
      b.tabIndex = on ? 0 : -1;
      if (on) body.setAttribute("aria-labelledby", b.id);
    }
    body.replaceChildren(...BODY[key](t));
  }
  for (const [key, name] of TABS) {
    const b = button("", () => {
      const stuck = body.getBoundingClientRect().top < row.getBoundingClientRect().bottom - 1;
      show(key);
      if (stuck) body.scrollIntoView({ block: "start" });   // a new part starts at its top
    }, name);
    b.id = uid + key;
    b.dataset.tab = key;
    b.setAttribute("role", "tab");
    b.setAttribute("aria-controls", uid);
    row.append(b);
  }
  row.addEventListener("keydown", e => {
    const n = TABS.length, i = TABS.findIndex(x => x[0] === lastTab);
    const to = { ArrowRight: (i + 1) % n, ArrowLeft: (i + n - 1) % n, Home: 0, End: n - 1 }[e.key];
    if (to == null) return;
    e.preventDefault();
    e.stopPropagation();
    row.children[to].click();
    row.children[to].focus({ preventScroll: true });
  });

  root.append(h("p", "st-meta", domainName(t.d) + " · " + (LEVEL[t.l] || t.l)));
  if (t.v.length) {
    const watch = t.v.map(([path, title]) =>
      button("", () => opts.onVisual && opts.onVisual(path, title), playIcon(), h("span", "", h("b", "", "Watch"), " " + title)));
    const box = h("div", "st-watch", ...watch);
    if (watch.length > 3) {   // keep the text in reach; the rest open on request
      const rest = watch.slice(2), more = button("st-more", () => { more.replaceWith(...rest); rest[0].focus(); }, rest.length + " more visuals");
      rest.forEach(b => b.remove());
      box.append(more);
    }
    root.append(box);
  }
  root.append(row, body);
  const before = t.p.filter(topic);
  if (before.length) root.append(h("section", "st-before", h("h3", "", "Learn first"), h("div", "st-chips",
    ...before.map(p => button("", () => opts.onTopic && opts.onTopic(p), topic(p).t)))));
  show(lastTab);
  container.replaceChildren(root);
  container.dataset.study = id;
  if (!same) container.scrollTop = 0;
}

/* ---------- plain text ---------- */
function brief(id) {
  const t = topic(id);
  return t ? plain(t.i) + "\n\n" + plain(t.cx) : "";
}
function textOf(id) {
  const t = topic(id);
  if (!t) return "";
  const list = a => a.map(s => "• " + plain(s)).join("\n");
  return [["Idea", plain(t.i)], ["Complexity", plain(t.cx)], ["Why it is useful", plain(t.w)], ["What it can do", plain(t.u)],
    ["Theorem", plain(t.s)], ["Proof", plain(t.pf)], ["C++", t.c], ["Pitfalls", list(t.pt)], ["Practice", list(t.pr)],
    ["Learn first", t.p.filter(topic).map(p => "• " + topic(p).t).join("\n")]
  ].filter(x => x[1]).map(x => x[0] + "\n" + x[1]).join("\n\n");
}

/* ---------- search ---------- */
const norm = s => s.normalize("NFKD").toLowerCase().replace(/[\u0300-\u036f'’`]/g, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
let index;
function build() {
  return Object.keys(CPA.topics).map(id => {
    const t = CPA.topics[id], title = norm(t.t);
    return { id, t, title, tight: title.replace(/ /g, ""),
      near: " " + norm([id, domainName(t.d), ...t.v.map(v => v[1])].join(" ")),
      far: " " + norm([t.i, t.w, t.u, t.s, t.cx, ...t.pt, ...t.pr].join(" ")) };
  });
}
function search(q) {
  const n = norm(String(q == null ? "" : q));
  if (!n || !window.CPA) return [];
  const ws = n.split(" "), tight = n.replace(/ /g, "");
  const out = [];
  for (const x of index || (index = build())) {
    let score = x.title === n || x.tight === tight ? 1000 : x.title.startsWith(n) ? 600 : (" " + x.title).includes(" " + n) ? 500
      : tight.length > 2 && x.tight.includes(tight) ? 400 : 0;
    let all = true;
    for (const w of ws) {
      const s = (" " + x.title + " ").includes(" " + w + " ") ? 60 : (" " + x.title).includes(" " + w) ? 50
        : w.length > 2 && x.title.includes(w) ? 30 : x.near.includes(" " + w) ? 12 : x.far.includes(" " + w) ? 2 : 0;
      if (!s) { all = false; break; }
      score += s / ws.length;
    }
    if (all || score >= 400) out.push([score, x]);
  }
  return out.sort((a, b) => b[0] - a[0] || a[1].title.length - b[1].title.length || a[1].t.o - b[1].t.o).slice(0, 40)
    .map(([, x]) => ({ id: x.id, title: x.t.t, domain: domainName(x.t.d) }));
}

window.Study = { brief, render, search, textOf };
})();
