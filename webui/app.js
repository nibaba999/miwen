/* 觅文 · 界面逻辑。所有数据都通过 api() 向本机后台（backend.py）获取，不连接任何外部网站。 */
"use strict";

// ================= 小工具 =================
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const reEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const ANIM_ICONS = {
  search: `<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>`,
  spark: `<path class="p-star-a" d="M12 3l1.9 4.9L19 10l-5.1 2.1L12 17l-1.9-4.9L5 10l5.1-2.1z"/><path class="p-star-b" d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>`,
  basket: `<g class="p-handle"><path d="M8 9l3-5M16 9l-3-5"/></g><g class="p-body"><path d="M4 9h16l-1.6 9.6A2 2 0 0 1 16.4 20H7.6a2 2 0 0 1-2-1.4z"/><path d="M9 13v3M15 13v3"/></g>`,
  layers: `<path class="p-top" d="M12 3l9 5-9 5-9-5z"/><path class="p-bot" d="M3 13l9 5 9-5"/>`,
  folder: `<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2.5h8.5A1.5 1.5 0 0 1 21 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z"/>`,
  gear: `<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>`,
  open: `<path class="p-arrow" d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v4.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6H10"/>`,
  locate: `<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2.5h8.5A1.5 1.5 0 0 1 21 9v9.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5z"/><circle class="p-pin" cx="12" cy="13.5" r="2.5"/>`,
  eye: `<g class="p-eye"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></g>`,
  trash: `<g class="p-lid"><path d="M4 7h16M9 7V4h6v3"/></g><path d="M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12"/>`,
  refresh: `<path d="M20 11a8 8 0 0 0-14.9-3.5L4 9M4 4v5h5M4 13a8 8 0 0 0 14.9 3.5L20 15M20 20v-5h-5"/>`,
  copy: `<path class="p-back" d="M5 15V5a1 1 0 0 1 1-1h10"/><rect class="p-front" x="9" y="9" width="11" height="11" rx="2"/>`,
  edit: `<path class="p-pen" d="M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4"/>`,
  file: `<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><line class="p-l1" x1="9" y1="13" x2="15" y2="13"/><line class="p-l2" x1="9" y1="17" x2="13.5" y2="17"/>`,
  note: `<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8.2 3v18"/><line class="p-l1" x1="11.2" y1="8.5" x2="17" y2="8.5"/><line class="p-l2" x1="11.2" y1="12.5" x2="17" y2="12.5"/><line class="p-l3" x1="11.2" y1="16.5" x2="15.2" y2="16.5"/>`,
  globe: `<circle cx="12" cy="12" r="9"/><path d="M3.3 12h17.4"/><g clip-path="url(#clip-globe)"><g class="p-mer"><ellipse cx="12" cy="12" rx="4.2" ry="9"/><ellipse cx="0" cy="12" rx="4.2" ry="9"/><ellipse cx="24" cy="12" rx="4.2" ry="9"/><line x1="6" y1="3" x2="6" y2="21"/><line x1="18" y1="3" x2="18" y2="21"/></g></g>`,
  down: `<path class="p-arrow" d="M12 4v12M6 11l6 6 6-6"/><path d="M4 20h16"/>`,
  up: `<path class="p-arrow" d="M12 19V5M6 11l6-6 6 6"/>`,
  clock: `<circle cx="12" cy="12" r="9"/><path class="p-hand" d="M12 7v5l3 2"/>`,
  plus: `<path d="M12 5v14M5 12h14"/>`,
  x: `<path d="M6 6l12 12M18 6L6 18"/>`,
  check: `<path class="p-tick" d="M5 12.5l4.5 4.5L19 7.5"/>`,
  shield: `<path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z"/><path class="p-tick" d="M9 12l2 2 4-4"/>`,
  bolt: `<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>`,
};
const icon = (n, cls = "") => ANIM_ICONS[n]
  ? `<svg class="i i-${n} ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ANIM_ICONS[n]}</svg>`
  : `<svg class="i i-${n} ${cls}"><use href="#i-${n}"/></svg>`;
const fmtNum = (n) => Number(n || 0).toLocaleString("zh-CN");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function hl(text, terms) {
  text = String(text ?? "");
  const ts = (terms || []).filter((t) => t && t.length).sort((a, b) => b.length - a.length);
  if (!ts.length) return esc(text);
  const re = new RegExp("(" + ts.map(reEsc).join("|") + ")", "gi");
  return text.split(re).map((p, i) => (i % 2 ? `<mark>${esc(p)}</mark>` : esc(p))).join("");
}

function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

function api(name, ...args) {
  if (window.WS_DEV) {
    return fetch("/api/call", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, args }) }).then((r) => r.json());
  }
  return window.pywebview.api.call(name, args);
}

async function copyText(t) {
  try { await navigator.clipboard.writeText(t); }
  catch (e) {
    const ta = document.createElement("textarea");
    ta.value = t; document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); } catch (e2) { /* 忽略 */ }
    ta.remove();
  }
  toast("已复制：" + (t.length > 60 ? t.slice(0, 60) + "…" : t), "ok");
}

// ================= 动效与加载 =================
/* 先播放离开的动画，再移除 */
function leave(el, ms = 170) {
  if (!el || el.classList.contains("leaving")) return;
  el.classList.add("leaving");
  $$("[id]", el).forEach((x) => x.removeAttribute("id"));       // 正在离开的弹窗不再占用编号
  setTimeout(() => el.remove(), ms);
}

/* 只改变化的部分：每秒刷新的进度不会打断动画，也不会把滚动条弹回顶部 */
function morph(el, html) {
  const t = document.createElement("div");
  t.innerHTML = html;
  morphKids(el, t);
}
function morphKids(a, b) {
  const x = Array.from(a.childNodes), y = Array.from(b.childNodes);
  y.forEach((n, i) => {
    const o = x[i];
    if (!o) a.appendChild(n);
    else if (o.nodeName !== n.nodeName) o.replaceWith(n);
    else if (n.nodeType !== 1) { if (o.nodeValue !== n.nodeValue) o.nodeValue = n.nodeValue; }
    else {
      for (const k of Array.from(o.attributes)) if (!n.hasAttribute(k.name)) o.removeAttribute(k.name);
      for (const k of Array.from(n.attributes)) if (o.getAttribute(k.name) !== k.value) o.setAttribute(k.name, k.value);
      morphKids(o, n);
    }
  });
  x.slice(y.length).forEach((n) => n.remove());
}

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/* 数字滚动到新的值 */
function countTo(el, to) {
  to = Number(to || 0);
  const from = Number(el.dataset.n || 0);
  el.dataset.n = to;
  el.textContent = fmtNum(to);
  if (from === to || calm() || document.hidden) return;
  const t0 = performance.now(), ms = 600;
  const step = (t) => {
    if (Number(el.dataset.n) !== to) return;                    // 又有新的值了
    const p = Math.min(1, Math.max(0, (t - t0) / ms));
    el.textContent = fmtNum(Math.round(from + (to - from) * (1 - Math.pow(1 - p, 3))));
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

const skelRows = (n) => `<div class="skels" aria-hidden="true">${`<div class="skel-row"><i class="sk sq"></i><div><i class="sk" style="width:46%"></i><i class="sk s" style="width:72%"></i></div></div>`.repeat(n)}</div>`;
const pageSkel = () => `<div class="page-head" aria-hidden="true"><i class="sk" style="width:140px;height:22px"></i><i class="sk s" style="width:60%;margin-top:12px"></i></div>
  <div class="page-body"><div class="stack">${`<div class="card"><div class="card-b">${skelRows(3)}</div></div>`.repeat(2)}</div></div>`;

/* 缩略图：文字先显示，图随后淡入；看过的和可能要看的提前备好 */
const Thumbs = {
  cache: new Map(), wait: new Map(), line: [], busy: 0, next: [], running: 0,
  can: (r) => r.has_thumb || ["图片", "PDF"].includes(r.kind) || /^(pptx|pptm|ppsx|potx)$/i.test(r.ext || ""),
  key: (r, small) => [r.id, r.mtime, r.size, small ? "s" : ""].join("|"),
  peek(r, small) { return this.cache.get(this.key(r, small)); },
  get(r, small) {
    const k = this.key(r, small);
    if (this.cache.has(k)) return Promise.resolve(this.cache.get(k));
    if (this.wait.has(k)) return this.wait.get(k);
    const p = Promise.resolve(api("thumb", r.id, !!small)).then((x) => (x && x.thumb) || "", () => "").then((v) => {
      this.wait.delete(k);
      this.cache.set(k, v);
      if (this.cache.size > 240) this.cache.delete(this.cache.keys().next().value);
      return v;
    });
    this.wait.set(k, p);
    return p;
  },
  /* 一次要很多张时排队，同时最多 4 张 */
  queued(r, small) {
    return new Promise((done) => {
      const run = () => { this.busy++; this.get(r, small).then((v) => { this.busy--; done(v); if (this.line.length) this.line.shift()(); }); };
      if (this.busy < 4) run(); else this.line.push(run);
    });
  },
  /* 提前准备：新的一批会顶掉还没开始的旧的，不和你正在看的抢 */
  ahead(rows) {
    this.next = rows.filter((r) => r && this.can(r) && !this.cache.has(this.key(r)));
    const go1 = () => {
      const r = this.next.shift();
      if (!r) return;
      this.running++;
      this.get(r).then(() => { this.running--; go1(); });
    };
    while (this.running < 2 && this.next.length) go1();
  },
};

/* 预览区：有图先占好位置；没有图的文件，用读到的文字排成一小页 */
function previewHtml(d) {
  if (Thumbs.can(d)) {
    const c = Thumbs.peek(d);
    if (c) return `<div class="pv"><img src="${c}" alt=""></div>`;
    if (c === undefined && d.exists !== false) return `<div class="pv wait">${kindIcon(d)}</div>`;
  }
  return paperHtml(d);
}
function paperHtml(d) {
  const lines = String(d.text || "").slice(0, 3000).split("\n").map((x) => x.trim()).filter((x) => x && !/^【第\d+页/.test(x));
  if (d.kind === "文件夹" || !lines.length) return `<div class="pv none">${kindIcon(d)}<span>${esc(d.kind || "")}</span></div>`;
  if (d.kind === "表格") {
    const rows = lines.map((x) => x.split(" | ")).filter((x) => x.length > 1).slice(0, 8);
    if (rows.length > 1) {
      const n = Math.min(5, Math.max(...rows.map((x) => x.length)));
      return `<div class="pv paper"><table>${rows.map((x) => `<tr>${Array.from({ length: n }, (_, i) => `<td>${esc((x[i] || "").slice(0, 24))}</td>`).join("")}</tr>`).join("")}</table></div>`;
    }
  }
  return `<div class="pv paper"><div class="pg"><b>${esc(lines[0].slice(0, 60))}</b>${lines.slice(1, 12).map((x) => `<p>${esc(x.slice(0, 120))}</p>`).join("")}</div></div>`;
}

// ================= 提示与弹窗 =================
function toast(msg, type = "info", ms = 2600) {
  const el = document.createElement("div");
  el.className = "toast " + type;
  el.innerHTML = icon(type === "ok" ? "ok" : type === "err" ? "alert" : "info") + `<span>${esc(msg)}</span>`;
  $("#toasts").appendChild(el);
  setTimeout(() => leave(el), ms);
}

function toastAction(msg, label, fn, ms = 12000) {
  const el = document.createElement("div");
  el.className = "toast info act";
  el.innerHTML = icon("info") + `<span>${esc(msg)}</span><button class="btn sm primary">${esc(label)}</button><button class="btn sm ghost icon" title="关闭">${icon("x")}</button>`;
  const [go1, x] = $$("button", el);
  go1.onclick = () => { leave(el); fn(); };
  x.onclick = () => leave(el);
  $("#toasts").appendChild(el);
  setTimeout(() => leave(el), ms);
}

function modal({ title, body = "", buttons = [{ text: "知道了", cls: "primary", value: true }], wide = false, onMount }) {
  return new Promise((resolve) => {
    const m = document.createElement("div");
    m.className = "mask";
    m.innerHTML = `<div class="modal ${wide ? "wide" : ""}">
      <div class="mh"><h3>${esc(title)}</h3><button class="btn ghost icon x" data-v="__close">${icon("x")}</button></div>
      <div class="mb">${body}</div>
      <div class="mf">${buttons.map((b, i) => `<button class="btn ${b.cls || ""}" data-i="${i}">${esc(b.text)}</button>`).join("")}</div></div>`;
    document.body.appendChild(m);
    const close = (v) => { leave(m); document.removeEventListener("keydown", onKey, true); resolve(v); };
    const onKey = (e) => {
      if (e.key === "Escape") { e.stopPropagation(); close(null); }
    };
    document.addEventListener("keydown", onKey, true);
    m.addEventListener("mousedown", (e) => { if (e.target === m) close(null); });
    $(".x", m).onclick = () => close(null);
    $$(".mf .btn", m).forEach((b) => {
      b.onclick = async () => {
        const spec = buttons[+b.dataset.i];
        if (spec.handler) {
          const r = await spec.handler(m);
          if (r === false) return;
          close(r === undefined ? spec.value : r);
        } else close(spec.value);
      };
    });
    if (onMount) onMount(m, close);
    const f = $("input,textarea", m);
    if (f) setTimeout(() => f.focus(), 30);
  });
}

const confirmBox = (title, text, ok = "确定", cls = "primary") =>
  modal({ title, body: `<div>${text}</div>`, buttons: [{ text: "取消", value: false }, { text: ok, cls, value: true }] });

async function askPath(title, def = "", hint = "") {
  let val = def;
  const r = await modal({
    title, body: `<label class="field"><span>完整路径</span><input class="input" id="pp" value="${esc(def)}"><small>${esc(hint)}</small></label>`,
    buttons: [{ text: "取消", value: null }, { text: "确定", cls: "primary", handler: (m) => (val = $("#pp", m).value.trim()) || false }],
  });
  return r ? val : null;
}

async function pickFolder(title = "选择文件夹") {
  if (S.st.has_window) {
    const r = await api("pick_folder");
    return r && r.path;
  }
  return askPath(title, "", "请输入文件夹的完整路径");
}

async function pickSave(name) {
  if (S.st.has_window) {
    const r = await api("pick_save", name);
    return r && r.path;
  }
  return askPath("保存 Excel 清单", (S.st.desktop || "") + S.st.sep + name);
}

// ================= 全局状态 =================
function loadScope() {
  try { const v = localStorage.getItem("miwen.scope"); return ["all", "name", "content"].includes(v) ? v : "all"; } catch (e) { return "all"; }
}
function loadFlag(k, d) {
  try { const v = localStorage.getItem(k); return v === null ? d : v === "1"; } catch (e) { return d; }
}
function saveFlag(k, v) { try { localStorage.setItem(k, v ? "1" : "0"); } catch (e) { /* 忽略 */ } }
const S = {
  page: "search", st: { stats: {}, roots: [], models: {}, usage_today: {} },
  isMac: navigator.platform.toLowerCase().includes("mac"),
  search: { q: "", kind: "", time: "", review: false, sort: "auto", desc: null, scope: loadScope() },
  aiMode: false, aiRerank: loadFlag("miwen.rerank", true), ixTimer: null, popTimer: null,
  lastTyping: 0, views: {}, cfg: null, cfgMeta: null, settingsTab: "general", dirty: false,
};
const KINDS = [["", "全部"], ["文档", "文档"], ["表格", "表格"], ["PDF", "PDF"], ["图片", "图片"], ["演示", "演示"], ["文本", "文本"], ["文件夹", "文件夹"], ["其他", "其他"]];
const TIMES = [["", "时间不限"], ["week", "本周"], ["month", "本月"], ["30d", "最近 30 天"], ["90d", "最近 3 个月"], ["year", "今年"]];
const SORTS = [["auto", "按相关度"], ["mtime", "最近修改"], ["name", "按名称"], ["size", "按大小"]];
const SCOPES = [["all", "全部", "名称和文件里的文字一起搜"], ["name", "文件名", "只搜文件名、文件夹名和别名"], ["content", "内容", "只搜文件里的文字（含图片、扫描件识别出的字）"]];
const SCOPE_HINT = {
  all: "搜文件名或文件里的文字，图片和扫描件里的字也能搜到",
  name: "只搜文件名、文件夹名和别名",
  content: "只搜文件里的文字，图片和扫描件里的字也能搜到",
};
const opts = (list, cur) => list.map(([v, t]) => `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(t)}</option>`).join("");
const MOD = () => (S.isMac ? "⌘" : "Ctrl+");

function kindIcon(r) {
  const k = r.kind || "其他";
  const m = { 文档: icon("file"), 表格: icon("table"), 图片: icon("image"), 演示: icon("slides"), 文本: icon("file"), 文件夹: icon("folder") };
  const inner = m[k] || (k === "PDF" ? "PDF" : esc((r.ext || "?").slice(0, 4).toUpperCase()));
  return `<div class="ficon k-${esc(k)}">${inner}</div>`;
}

// ================= 文件列表 + 详情（各页面共用） =================
class ListView {
  constructor(root, o = {}) {
    this.o = o;
    this.rows = []; this.terms = []; this.sel = null; this.shown = 0; this.detailId = null;
    root.innerHTML = `<div class="split"><div class="results"><div class="res-head"></div><div class="res-list">${o.loading ? skelRows(7) : ""}</div></div>
      ${o.detail ? "" : `<div class="detail hidden"><div class="scroll"></div></div>`}</div>`;
    this.root = root;
    this.head = $(".res-head", root);
    this.list = $(".res-list", root);
    this.detail = o.detail || $(".detail", root);              // 预览可以放在列表外面（首页）
    const hover = debounce((id) => { const r = this.rows.find((x) => x.id === id); if (r) Thumbs.ahead([r]); }, 70);
    this.list.addEventListener("mouseover", (e) => { const it = e.target.closest(".item"); if (it) hover(+it.dataset.id); });
    this.prefetch = debounce(() => Thumbs.ahead(this.rows.slice(0, 8)), 350);
    this.list.addEventListener("scroll", () => {
      if (this.list.scrollTop + this.list.clientHeight > this.list.scrollHeight - 300) this.renderMore();
    });
    this.list.addEventListener("click", (e) => this.onClick(e));
    this.list.addEventListener("dblclick", (e) => {
      const it = e.target.closest(".item");
      if (it && !e.target.closest(".acts")) this.openFile(+it.dataset.id);
    });
    this.list.addEventListener("contextmenu", (e) => {
      const it = e.target.closest(".item");
      if (!it) return;
      e.preventDefault();
      const id = +it.dataset.id;
      if (!this.msel || !this.msel.has(id)) this.select(id, false);
      this.menu(id, e.clientX, e.clientY);
    });
    this.msel = new Set();
    this.lastClick = null;
    this.loadDetail = debounce((id) => this._loadDetail(id), 25);
  }

  _paintMsel() {
    $$(".item", this.list).forEach((el) => {
      const id = +el.dataset.id;
      el.classList.toggle("msel", this.msel && this.msel.has(id) && this.msel.size > 1);
    });
  }

  selectAll() {
    this.msel = new Set(this.rows.map((r) => r.id));
    this._paintMsel();
    if (this.rows.length) toast(`已选中 ${fmtNum(this.msel.size)} 项（右键可批量复制）`, "ok");
  }

  setHead(html) { this.head.innerHTML = html; }

  setRows(rows, terms = [], keepSel = false) {
    const prev = this.sel, top = keepSel ? this.list.scrollTop : 0;
    this.list.classList.toggle("fresh", !this.rows.length && !keepSel);      // 只在第一次出结果时依次浮现；边打字边搜时不闪
    this.rows = rows || []; this.terms = terms || [];
    this.list.innerHTML = ""; this.shown = 0;
    this.msel = new Set();
    this.renderMore();
    while (top && this.list.scrollHeight < top + this.list.clientHeight && this.shown < this.rows.length) this.renderMore();
    this.list.scrollTop = top;
    this.prefetch();
    const still = keepSel && prev != null && this.rows.some((r) => r.id === prev);
    if (still) this.select(prev, false, true);
    else { this.sel = null; this.hideDetail(); }
    if (!this.rows.length && this.o.empty) this.list.innerHTML = this.o.empty();
  }

  itemHtml(r) {
    const t2 = [];
    if (r.type && r.type !== r.kind) t2.push(`<span class="tag ai">${esc(r.type)}</span>`);
    if (r.people) t2.push(`<span class="tag blue">${esc(r.people)}</span>`);
    if (r.reason) t2.push(`<span class="reason">✦ ${esc(r.reason)}</span>`);
    else if (r.snip) {
      const m = /^〔第(\d+)页〕/.exec(r.snip);
      t2.push(`${m ? `<span class="tag page">第 ${m[1]} 页</span>` : ""}<span class="snip">${hl(m ? r.snip.slice(m[0].length) : r.snip, this.terms)}</span>`);
    }
    else t2.push(`<span class="folder" title="${esc(r.folder)}">‎${esc(r.folder)}</span>`);
    const pill = r.status_cls && r.status_cls !== "text" ? `<span class="pill ${r.status_cls}">${esc(r.status)}</span>` : "";
    const removeBtn = this.o.removable ? `<button class="btn sm" data-a="remove" title="移出材料篮">${icon("x", "s")}</button>` : "";
    const basketBtn = !this.o.removable && r.kind !== "文件夹"
      ? `<button class="btn sm ${r.in_basket ? "in-basket" : ""}" data-a="basket" title="${r.in_basket ? "已在材料篮" : "加入材料篮"}">${icon(r.in_basket ? "check" : "basket", "s")}</button>` : "";
    return `<div class="item ${r.reason ? "reasoned" : ""} ${this.sel === r.id ? "sel" : ""}" data-id="${r.id}">
      ${kindIcon(r)}
      <div class="mid"><div class="t1"><span class="title">${hl(r.title, this.terms)}</span>${r.renamed ? `<span class="orig">${hl(r.name, this.terms)}</span>` : ""}</div>
      <div class="t2">${t2.join("")}</div></div>
      <div class="right"><span class="meta">${esc(r.mtime_h ? r.mtime_h.slice(0, 10) : "")}${r.size_h ? " · " + esc(r.size_h) : ""}</span>${pill}</div>
      <div class="acts"><button class="btn sm" data-a="open" title="打开">${icon("open", "s")}</button>
      <button class="btn sm" data-a="reveal" title="打开所在文件夹">${icon("locate", "s")}</button>${basketBtn}${removeBtn}</div></div>`;
  }

  renderMore() {
    if (this.shown >= this.rows.length) return;
    const next = this.rows.slice(this.shown, this.shown + 150);
    this.list.insertAdjacentHTML("beforeend", next.map((r) => this.itemHtml(r)).join(""));
    this.shown += next.length;
  }

  async onClick(e) {
    const it = e.target.closest(".item");
    if (!it) return;
    const id = +it.dataset.id;
    const a = e.target.closest("[data-a]");
    if (a) {
      e.stopPropagation();
      const act = a.dataset.a;
      if (act === "open") this.openFile(id);
      else if (act === "reveal") this.openFile(id, "reveal");
      else if (act === "basket") await this.toggleBasket(id);
      else if (act === "remove") { await api("basket_remove", [id]); this.o.onRemove && this.o.onRemove(id); refreshState(); }
      return;
    }
    const mod = e.metaKey || e.ctrlKey;
    if (e.shiftKey && this.lastClick != null) {
      const a = this.rows.findIndex((r) => r.id === this.lastClick);
      const b = this.rows.findIndex((r) => r.id === id);
      if (a >= 0 && b >= 0) {
        this.msel = new Set();
        for (let i = Math.min(a, b); i <= Math.max(a, b); i++) this.msel.add(this.rows[i].id);
        this.select(id, false);
        this._paintMsel();
        return;
      }
    }
    if (mod) {
      if (!this.msel) this.msel = new Set();
      if (this.sel != null && !this.msel.size) this.msel.add(this.sel);
      if (this.msel.has(id)) this.msel.delete(id); else this.msel.add(id);
      this.lastClick = id;
      this.select(id, false);
      this._paintMsel();
      return;
    }
    this.msel = new Set([id]);
    this.lastClick = id;
    this.select(id);
    this._paintMsel();
  }

  select(id, scroll = true, keepDetailScroll = false) {
    this.sel = id;
    $$(".item.sel", this.list).forEach((x) => x.classList.remove("sel"));
    const el = $(`.item[data-id="${id}"]`, this.list);
    if (el) { el.classList.add("sel"); if (scroll) el.scrollIntoView({ block: "nearest" }); }
    if (this.o.noDetail) return;
    this.loadDetail(id, keepDetailScroll);
    if (this.detailId !== id) this.waitDetail(id);
    const i = this.rows.findIndex((r) => r.id === id);
    if (i >= 0) { const r = this.rows; setTimeout(() => { if (this.sel === id) Thumbs.ahead([r[i + 1], r[i - 1], r[i + 2]]); }, 250); }
  }

  move(d) {
    if (!this.rows.length) return;
    let i = this.rows.findIndex((r) => r.id === this.sel);
    i = i < 0 ? 0 : Math.max(0, Math.min(this.rows.length - 1, i + d));
    while (i >= this.shown) this.renderMore();
    this.select(this.rows[i].id);
  }

  async openFile(id, how = "open") {
    const r = await api("open", id, how);
    if (r.error) toast(r.error, "err");
    else if (how === "copy") toast("已复制文件，可以粘贴到文件夹、微信等", "ok");
  }

  /* 右键菜单 */
  menu(id, x, y) {
    const ids = this.msel && this.msel.size > 1 && this.msel.has(id) ? [...this.msel] : [id];
    if (ids.length > 1) {
      showMenu(x, y, [
        ["copy", `复制选中的 ${ids.length} 个文件`, "", async () => {
          const res = await api("open_many", ids, "copy");
          if (res.error) toast(res.error, "err"); else toast(`已复制 ${res.count} 个文件`, "ok");
        }],
        ["copy", `复制全部完整路径（${ids.length} 项）`, "", async () => {
          const res = await api("paths_of", ids);
          if (res.error) toast(res.error, "err"); else copyText((res.paths || []).join("\n"));
        }],
        ["copy", `复制全部文件名（${ids.length} 项）`, "", async () => {
          const res = await api("paths_of", ids);
          if (res.error) toast(res.error, "err"); else copyText((res.names || []).join("\n"));
        }],
        null,
        ["basket", `全部加入材料篮（${ids.length} 项）`, "", async () => {
          const res = await api("basket_add", ids);
          if (!res.error) { toast(`已加入材料篮（${ids.length} 项）`, "ok"); refreshState(); }
        }],
      ]);
      return;
    }
    const r = this.rows.find((v) => v.id === id);
    if (!r) return;
    const folder = r.kind === "文件夹";
    showMenu(x, y, [
      ["open", "打开", "Enter", () => this.openFile(id)],
      ["locate", "打开所在位置", MOD() + "Enter", () => this.openFile(id, "reveal")],
      S.isMac && ["eye", "快速查看", "空格", () => this.openFile(id, "quicklook")],
      null,
      ["copy", folder ? "复制文件夹" : "复制文件", MOD() + "C", () => this.openFile(id, "copy")],
      ["copy", "复制完整路径", S.isMac ? "⇧⌘C" : "Ctrl+Shift+C", () => this.copyPath(id)],
      ["copy", "复制名称", "", () => copyText(r.name)],
      (!folder || S.st.can_props) && null,
      !folder && (this.o.removable
        ? ["x", "移出材料篮", "", async () => { await api("basket_remove", [id]); if (this.o.onRemove) this.o.onRemove(id); refreshState(); }]
        : [r.in_basket ? "x" : "basket", r.in_basket ? "移出材料篮" : "加入材料篮", "", () => this.toggleBasket(id)]),
      S.st.can_props && ["info", "属性", "Alt+Enter", () => this.openFile(id, "props")],
    ]);
  }

  async copyPath(id) {
    const d = await api("detail", id, []);
    if (d.error) toast(d.error, "err"); else copyText(d.path);
  }

  async toggleBasket(id) {
    const r = this.rows.find((x) => x.id === id);
    if (!r) return;
    if (r.in_basket) { await api("basket_remove", [id]); r.in_basket = false; toast("已移出材料篮"); }
    else { await api("basket_add", [id]); r.in_basket = true; toast("已加入材料篮", "ok"); }
    const el = $(`.item[data-id="${id}"]`, this.list);
    if (el) el.outerHTML = this.itemHtml(r);
    if (this.detailId === id) this._loadDetail(id, true);
    refreshState();
  }

  /* 内容稍慢时先显示文件名和骨架，不让右边空等 */
  waitDetail(id) {
    clearTimeout(this.waitT);
    this.waitT = setTimeout(() => {
      const r = this.rows.find((x) => x.id === id);
      if (this.sel !== id || this.detailId === id || !r) return;
      this.showDetail();
      this.detailId = null;
      $(".scroll", this.detail).innerHTML = `<div class="pv wait">${kindIcon(r)}</div><h2>${esc(r.title)}</h2><div class="path"><span>${esc(r.path)}</span></div>
        <div class="skels" style="margin-top:18px">${[92, 80, 88, 60].map((w) => `<i class="sk s" style="width:${w}%"></i>`).join("")}</div>`;
    }, 110);
  }

  showDetail() {
    if (!this.detail.classList.contains("hidden")) return;
    this.detail.classList.remove("hidden");
    const el = this.sel != null && $(`.item[data-id="${this.sel}"]`, this.list);
    if (el) el.scrollIntoView({ block: "nearest" });
  }

  hideDetail() { this.detail.classList.add("hidden"); this.detailId = null; }

  async _loadDetail(id, keepScroll = false) {
    const d = await api("detail", id, this.terms);
    if (this.sel !== id) return;
    if (d.error) { this.hideDetail(); return; }
    const row = this.rows.find((x) => x.id === id);
    if (row) d.reason = row.reason;
    const sc = $(".scroll", this.detail);
    const top = sc.scrollTop;
    const other = this.detailId !== id;
    this.detailId = id;
    this.showDetail();
    sc.innerHTML = this.detailHtml(d);
    if (other) { sc.classList.remove("swap"); void sc.offsetWidth; sc.classList.add("swap"); }
    this.bindDetail(d);
    const pv = $(".pv.wait", sc);
    if (pv) Thumbs.get(d).then((v) => {
      if (!pv.isConnected) return;
      if (v) { pv.className = "pv in"; pv.innerHTML = `<img src="${v}" alt="">`; }
      else pv.outerHTML = paperHtml(d);
    });
    if (keepScroll) sc.scrollTop = top;
    else {
      sc.scrollTop = 0;
      const m = $(".textview mark", sc);
      if (m) {
        m.classList.add("cur");
        const y = m.getBoundingClientRect().top - sc.getBoundingClientRect().top;
        if (y > sc.clientHeight - 60) sc.scrollTop = y - sc.clientHeight / 2;
      }
    }
  }

  detailHtml(d) {
    const kv = [];
    const partial = /只收录了|没有识别/.test(d.note || "");        // 没读全：醒目地说明，免得以为文件里没有
    kv.push(["类型", esc(d.type ? `${d.type}（${d.kind}）` : d.kind)]);
    if (d.people) kv.push(["人员", esc(d.people)]);
    if (d.date) kv.push(["日期", esc(d.date)]);
    if (d.size_h) kv.push(["大小", esc(d.size_h)]);
    kv.push(["修改时间", esc(d.mtime_h)]);
    kv.push(["读取方式", esc(d.method) + (d.status_cls === "review" ? ` <span class="pill review">需复核</span>` : "")]);
    if (d.note && d.status_cls !== "error" && !partial) kv.push(["说明", esc(d.note)]);
    if (d.remark) kv.push(["备注", esc(d.remark)]);
    const ai = d.ai_title ? `<div class="ai-box"><div class="h">${icon("spark", "s")}AI 整理结果</div>
        ${d.summary ? `<div>${esc(d.summary)}</div>` : ""}${d.keywords ? `<div class="muted small" style="margin-top:4px">关键词：${esc(d.keywords)}</div>` : ""}
        ${d.fixes ? `<div class="muted small">识别更正：${esc(d.fixes)}</div>` : ""}</div>` : "";
    const reason = d.reason ? `<div class="ai-box"><div class="h">${icon("spark", "s")}AI 判断</div><div>${esc(d.reason)}</div></div>` : "";
    const text = d.text ? `<div class="textview selectable">${hl(d.text, this.terms)}</div>`
      : `<div class="textview empty">${esc(d.empty_reason || "没有内容")}</div>`;
    const quick = S.isMac ? `<button class="btn" data-d="quicklook" title="快速查看（空格）">${icon("eye", "s")}快速查看</button>` : "";
    const basket = d.kind !== "文件夹" ? `<button class="btn ${d.in_basket ? "in-basket" : ""}" data-d="basket">${icon(d.in_basket ? "check" : "basket", "s")}${d.in_basket ? "已在材料篮" : "加入材料篮"}</button>` : "";
    const aiBtn = d.kind !== "文件夹" && d.text ? `<button class="btn" data-d="ai" title="让 AI 修正识别错字、判断类型和人员、生成标题">${icon("spark", "s")}AI 整理</button>` : "";
    return `${previewHtml(d)}
      <h2 class="selectable">${hl(d.title, this.terms)}</h2>${d.renamed ? `<div class="orig">原文件名：${esc(d.name)}</div>` : ""}
      <div class="path" data-d="copy" title="点击复制完整路径">${icon("copy", "s")}<span>${esc(d.path)}</span></div>
      ${!d.exists ? `<div class="notice warn" style="margin-top:10px">${icon("alert", "s")}<div>文件当前找不到（可能已移动，或所在 U 盘 / 网络盘未连接）。</div></div>` : ""}
      ${partial ? `<div class="notice warn" style="margin-top:10px">${icon("alert", "s")}<div>这个文件没有读全：${esc(d.note)}</div></div>` : ""}
      <div class="acts"><button class="btn primary" data-d="open">${icon("open", "s")}打开</button>
        <button class="btn" data-d="reveal">${icon("locate", "s")}所在位置</button>${quick}${basket}${aiBtn}
        <button class="btn" data-d="edit">${icon("edit", "s")}别名 / 备注</button></div>
      <div class="edit-box" hidden>
        <label class="field"><span>别名（只存在索引里，原文件名不变；搜别名也能找到）</span><input class="input" data-e="alias" value="${esc(d.alias)}" placeholder="例如：张三_身份证复印件"></label>
        <label class="field"><span>备注</span><input class="input" data-e="remark" value="${esc(d.remark)}" placeholder="例如：原件在档案柜第 3 层"></label>
        <label class="switch"><input type="checkbox" data-e="review" ${d.review ? "checked" : ""}><span class="tg"></span><span class="lb">标记为“需复核”</span></label>
        <div class="row"><span class="spacer"></span><button class="btn sm" data-d="cancel">取消</button><button class="btn sm primary" data-d="save">保存</button></div>
      </div>
      ${reason}${ai}
      <dl class="kv">${kv.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>
      <div class="section-t">${d.kind === "文件夹" ? "文件夹内容" : "文件里的文字"}${this.terms.length && d.text ? `<span class="tag">${$$("mark", (() => { const x = document.createElement("div"); x.innerHTML = hl(d.text, this.terms); return x; })()).length} 处命中</span>` : ""}</div>
      ${text}`;
  }

  bindDetail(d) {
    const sc = $(".scroll", this.detail);
    $$("[data-d]", sc).forEach((b) => {
      b.onclick = async () => {
        const a = b.dataset.d;
        if (a === "open" || a === "reveal" || a === "quicklook") this.openFile(d.id, a);
        else if (a === "copy") copyText(d.path);
        else if (a === "basket") await this.toggleBasket(d.id);
        else if (a === "edit") { const eb = $(".edit-box", sc); eb.hidden = !eb.hidden; if (!eb.hidden) $("input", eb).focus(); }
        else if (a === "cancel") $(".edit-box", sc).hidden = true;
        else if (a === "save") {
          await api("set_user", d.id, $('[data-e="alias"]', sc).value, $('[data-e="remark"]', sc).value, $('[data-e="review"]', sc).checked);
          await refreshState();
          syncOrganizeStats();
          toast("已保存", "ok");
          await this.refreshRow(d.id);
          refreshState();
        } else if (a === "ai") aiOrganize("ids", [d.id]);
      };
    });
  }

  async refreshRow(id) {
    const d = await api("detail", id, this.terms);
    const i = this.rows.findIndex((x) => x.id === id);
    if (i >= 0 && !d.error) {
      const keep = this.rows[i].reason;
      this.rows[i] = Object.assign({}, this.rows[i], d, { reason: keep, text: undefined, thumb: undefined });
      const el = $(`.item[data-id="${id}"]`, this.list);
      if (el) el.outerHTML = this.itemHtml(this.rows[i]);
    }
    if (this.sel === id) this._loadDetail(id, true);
  }

  current() { return this.rows.find((r) => r.id === this.sel); }
}

// ================= 右键菜单 =================
/* items：[图标, 文字, 快捷键, 动作]；null = 分隔线；false = 不显示 */
function showMenu(x, y, items) {
  closeMenu();
  items = items.filter((i) => i !== false && i !== undefined);
  const m = document.createElement("div");
  m.className = "ctx"; m.id = "ctx"; m.setAttribute("role", "menu");
  m.innerHTML = items.map((i, n) => (i ? `<button role="menuitem" data-n="${n}">${icon(i[0], "s")}<span>${esc(i[1])}</span><kbd>${esc(i[2])}</kbd></button>` : "<hr>")).join("");
  document.body.appendChild(m);
  m.style.left = Math.max(6, Math.min(x, innerWidth - m.offsetWidth - 6)) + "px";
  m.style.top = Math.max(6, Math.min(y, innerHeight - m.offsetHeight - 6)) + "px";
  m.addEventListener("contextmenu", (e) => e.preventDefault());
  m.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (b) { closeMenu(); items[+b.dataset.n][3](); }
  });
}
function closeMenu() { const m = $("#ctx"); if (m) m.remove(); }
function menuKey(e) {
  const bs = $$("#ctx button"), i = bs.indexOf(document.activeElement);
  if (e.key === "ArrowDown") bs[(i + 1) % bs.length].focus();
  else if (e.key === "ArrowUp") bs[(i <= 0 ? bs.length : i) - 1].focus();
  else if (e.key === "Enter" && i >= 0) bs[i].click();
  else closeMenu();
  e.preventDefault(); e.stopPropagation();
}
document.addEventListener("mousedown", (e) => { if (!e.target.closest("#ctx")) closeMenu(); }, true);
document.addEventListener("wheel", closeMenu, true);
document.addEventListener("keydown", (e) => { if ($("#ctx") && !["Control", "Meta", "Shift", "Alt"].includes(e.key)) menuKey(e); }, true);
window.addEventListener("blur", closeMenu);
window.addEventListener("resize", closeMenu);

// ================= 页面切换 =================
function go(page, opt = {}) {
  if (page === "ai") { page = "search"; opt = Object.assign({}, opt, { ai: true }); }   // 旧入口：AI 找文件已并入搜索
  if (page === "folders") page = "index";
  S.page = page;
  if (S.ixTimer) { clearInterval(S.ixTimer); S.ixTimer = null; }
  $$("#nav a").forEach((a) => a.classList.toggle("on", a.dataset.page === page));
  moveNav();
  const el = $("#page-" + page), same = el.classList.contains("on");
  $$(".page").forEach((p) => p.classList.toggle("on", p === el));
  if (!el.innerHTML.trim() && page !== "search") el.innerHTML = pageSkel();
  if (!same) {
    $$(".page.enter").forEach((p) => p.classList.remove("enter"));
    el.classList.add("enter");
    clearTimeout(S.enterT);
    S.enterT = setTimeout(() => el.classList.remove("enter"), 900);
  }
  const fn = { search: pageSearch, basket: pageBasket, organize: pageOrganize, index: pageIndex, settings: pageSettings }[page];
  fn(opt);
}

/* 左侧高亮块滑到当前页面 */
function moveNav() {
  const a = $("#nav a.on"), i = $("#nav .nav-ind");
  if (!a || !i) return;
  i.style.height = a.offsetHeight + "px";
  i.style.transform = `translateY(${a.offsetTop}px)`;
  requestAnimationFrame(() => i.classList.add("ready"));          // 第一次直接就位，不从顶上滑下来
}

// ================= 搜索页 =================
function pageSearch(opt = {}) {
  const el = $("#page-search");
  if (!el.dataset.built) {
    el.dataset.built = 1;
    el.innerHTML = `<div class="search-top">
        <div class="sbox">${icon("search", "l")}
          <input id="q" placeholder="${SCOPE_HINT[S.search.scope]}" autocomplete="off" spellcheck="false">
          <span class="kbd">${MOD()}F</span>
          <div class="seg" id="f-scope" role="radiogroup" aria-label="搜索范围"></div>
          <button class="btn ai" id="to-ai" title="记不清名字？把要找的文件用一句话描述出来，AI 理解后再找（Shift+Enter）">${icon("spark", "s")}AI 找</button>
        </div>
        <div class="filters" id="filters"></div>
      </div>
      <div id="search-body" style="flex:1;display:flex;flex-direction:column;min-height:0"></div>`;
    const q = $("#q");
    const run = debounce(() => doSearch(), 140);
    q.addEventListener("input", () => { S.search.q = q.value; S.lastTyping = Date.now(); S.aiMode = false; run(); });
    q.addEventListener("keydown", (e) => {
      const v = S.views.search;
      if (e.key === "Enter" && e.shiftKey) { e.preventDefault(); aiFind(); }
      else if (e.key === "ArrowDown" && v) { e.preventDefault(); v.move(v.sel == null ? 0 : 1); q.blur(); }
      else if (e.key === "Enter" && v && v.sel != null) { e.preventDefault(); v.openFile(v.sel, (e.metaKey || e.ctrlKey) ? "reveal" : "open"); }
      else if (e.key === "Enter" && v && v.rows.length) { e.preventDefault(); v.move(0); }
      else if (e.key === "Escape") { q.value = ""; S.search.q = ""; S.aiMode = false; doSearch(); }
    });
    $("#to-ai").onclick = () => aiFind();
    renderScope();
    renderFilters();
  }
  if (opt.q !== undefined) { $("#q").value = opt.q; S.search.q = opt.q; }
  if (opt.review !== undefined) { S.search.review = opt.review; renderFilters(); }
  if (opt.ai && opt.q) { aiFind(); return; }
  if (S.aiMode && S.views.search) return;         // 从别的页面回来：保留 AI 结果
  doSearch(true);
  setTimeout(() => $("#q").focus(), 30);
}

function renderFilters() {
  const s = S.search;
  const bms = (S.st && S.st.bookmarks) || [];
  const bmHtml = bms.map((b) => `<span class="bm-chip" data-bm="${esc(b.name)}" title="${esc(b.q || b.kind || "筛选")}"><span>${esc(b.name)}</span><span class="x" data-bmdel="${esc(b.name)}" title="删除书签">×</span></span>`).join("");
  $("#filters").innerHTML = KINDS.map(([v, t]) => `<button class="chip ${s.kind === v ? "on" : ""}" data-kind="${v}">${t}</button>`).join("")
    + `<span class="gap"></span><select class="input" id="f-time">${opts(TIMES, s.time)}</select>
      <button class="chip warn ${s.review ? "on" : ""}" id="f-review">${icon("alert", "s")}只看需复核</button>
      <button class="chip" id="f-dupe" title="筛选已复核出的重复文件">重复</button>
      <span class="spacer"></span>
      <button class="btn ghost sm" id="f-bmsave" title="把当前搜索和筛选存为书签">☆ 存书签</button>
      <select class="input" id="f-sort">${opts(SORTS, s.sort)}</select>
      <button class="btn ghost sm" id="f-help">${icon("help", "s")}高级语法</button>`
    + (bmHtml ? `<div class="bm-bar" style="flex-basis:100%">${bmHtml}</div>` : "");
  $$("#filters [data-kind]").forEach((b) => (b.onclick = () => { s.kind = b.dataset.kind; renderFilters(); S.aiMode ? aiFind() : doSearch(); }));
  $("#f-time").onchange = (e) => { s.time = e.target.value; S.aiMode ? aiFind() : doSearch(); };
  $("#f-sort").onchange = (e) => { s.sort = e.target.value; s.desc = s.sort === "mtime" || s.sort === "size" ? true : null; doSearch(); };
  $("#f-review").onclick = () => { s.review = !s.review; S.aiMode = false; renderFilters(); doSearch(); };
  $("#f-dupe").onclick = () => {
    const q = $("#q").value.trim();
    $("#q").value = q.includes("dupe:") ? q.replace(/\bdupe:\s*/g, "").trim() : ("dupe: " + q).trim();
    s.q = $("#q").value; S.aiMode = false; doSearch();
  };
  $("#f-bmsave").onclick = async () => {
    const suggested = (s.q || s.kind || "常用筛选").slice(0, 18);
    const name = prompt("给这个搜索书签起个名字：", suggested);
    if (!name || !name.trim()) return;
    const r = await api("bookmark_save", name.trim(), $("#q").value, s.scope, s.kind, s.review);
    if (r.error) return toast(r.error, "err");
    S.st.bookmarks = r.bookmarks;
    renderFilters();
    toast("书签已保存", "ok");
  };
  $$("#filters [data-bm]").forEach((el) => (el.onclick = (e) => {
    if (e.target.closest("[data-bmdel]")) return;
    const bm = bms.find((x) => x.name === el.dataset.bm);
    if (!bm) return;
    $("#q").value = bm.q || ""; s.q = $("#q").value;
    s.scope = bm.scope || "all"; s.kind = bm.kind || ""; s.review = !!bm.review;
    renderScope(); renderFilters(); doSearch();
  }));
  $$("#filters [data-bmdel]").forEach((x) => (x.onclick = async (e) => {
    e.stopPropagation();
    const r = await api("bookmark_delete", x.dataset.bmdel);
    if (!r.error) { S.st.bookmarks = r.bookmarks; renderFilters(); }
  }));
  $("#f-help").onclick = showSyntax;
}

function renderScope() {
  const s = S.search;
  $("#f-scope").innerHTML = SCOPES.map(([v, t, tip]) =>
    `<button role="radio" aria-checked="${s.scope === v}" class="${s.scope === v ? "on" : ""}" data-scope="${v}" title="${esc(tip)}">${t}</button>`).join("");
  $$("#f-scope [data-scope]").forEach((b) => (b.onclick = () => {
    s.scope = b.dataset.scope;
    try { localStorage.setItem("miwen.scope", s.scope); } catch (e) { /* 存不了就只在本次有效 */ }
    $("#q").placeholder = SCOPE_HINT[s.scope];
    S.aiMode = false;
    renderScope(); doSearch(); $("#q").focus();
  }));
}

let searchSeq = 0;
async function doSearch(keepSel = false) {
  const s = S.search;
  const body = $("#search-body");
  const filtering = s.q.trim() || s.kind || s.time || s.review;
  S.aiMode = false;
  const seq = ++searchSeq;                       // 清空或改了搜索词：之前没查完的结果一律作废
  $("#page-search .sbox").classList.remove("busy");
  if (!filtering) { S.searchKind = "home"; renderHome(body); return; }
  if (!S.views.search || S.searchKind !== "normal") {
    S.searchKind = "normal";
    S.views.search = new ListView(body, { loading: true, empty: () => `<div class="empty"><div class="ill">${icon("search")}</div><h3>没有找到</h3>
      <p>换个关键词试试，或者让 AI 理解你的描述再找。<br>只记得大概内容时，可以搜文件里可能出现的一两个词。</p>
      <button class="btn ai" onclick="aiFind()">${icon("spark", "s")}让 AI 找</button></div>` });
  }
  const v = S.views.search;
  const bar = setTimeout(() => { if (seq === searchSeq) $("#page-search .sbox").classList.add("busy"); }, 150);
  const slow = setTimeout(() => { if (seq === searchSeq) v.setHead(`<span class="spin s"></span><span>正在搜索…</span>`); }, 400);
  let r;
  try { r = await api("search", Object.assign({ live: true }, s)); }
  catch (e) { r = { error: "搜索没有完成，请再试一次", rows: [] }; }
  clearTimeout(slow); clearTimeout(bar);
  if (seq === searchSeq) $("#page-search .sbox").classList.remove("busy");
  if (seq !== searchSeq || r.cancelled || S.views.search !== v) return;
  if (r.error) { v.setHead(`<span style="color:var(--red)">${esc(r.error)}</span><span class="spacer"></span><button class="btn ghost sm" onclick="showSyntax()">查看语法</button>`); v.setRows([], []); return; }
  const more = r.total > r.rows.length ? `（显示前 ${fmtNum(r.rows.length)} 个）` : "";
  const lim = r.limited ? `<span title="短数字在文件内容里出现得太多，全部列出会很慢。文件名不受影响">· 数字较短，内容里只找了完整的“${esc(s.q.trim())}”，多输几位更准</span>` : "";
  v.setHead(`找到 <b>${fmtNum(r.total)}</b> 个${more}<span>· ${r.ms} 毫秒</span>${lim}<span class="spacer"></span>
    ${r.total ? `<button class="btn ghost sm ai-t" id="s-extract" title="让 AI 读一读这些文件，提取你要的信息（例如日期、金额、对方单位），或回答一个问题">${icon("spark", "s")}AI 提取信息</button>
    <button class="btn ghost sm" id="s-addall">${icon("basket", "s")}全部加入材料篮</button>
    <button class="btn ghost sm" id="s-list">${icon("excel", "s")}导出清单</button>` : ""}`);
  v.setRows(r.rows, r.terms, keepSel);
  const ex = $("#s-extract");
  if (ex) ex.onclick = () => aiExtract(v.rows.filter((x) => x.kind !== "文件夹"), `当前搜索结果`);
  const add = $("#s-addall");
  if (add) add.onclick = async () => {
    if (r.total > 200 && !(await confirmBox("加入材料篮", `将把 ${fmtNum(r.total)} 个结果（不含文件夹）全部加入材料篮，继续吗？`, "加入"))) return;
    const x = await api("basket_add_search", s);
    toast(`已加入 ${x.added} 个，材料篮共 ${x.count} 个`, "ok");
    refreshState(); doSearch(true);
  };
  const lst = $("#s-list");
  if (lst) lst.onclick = async () => {
    const p = await pickSave(`文件清单_${new Date().toISOString().slice(0, 10)}.xlsx`);
    if (!p) return;
    const x = await api("export_list", Object.assign({ path: p }, s));
    if (x.error) toast(x.error, "err");
    else if (await modal({ title: "已导出清单", body: `共 ${x.count} 行，已保存到：<br><span class="muted selectable">${esc(x.path)}</span>`,
      buttons: [{ text: "好", value: false }, { text: "打开", cls: "primary", value: true }] })) api("open_any", x.path);
  };
}

async function renderHome(body) {
  const st = S.st;
  if (st.first_run) { S.views.search = null; return renderGuide(body); }
  const s = st.stats || {};
  const nums = { files: s.n - (s.dirs || 0), content: s.content, ocr: s.ocr, rev: s.rev, ai: s.ai };
  const show = () => $$("[data-c]", body).forEach((x) => countTo(x, nums[x.dataset.c]));
  if ($("#recent", body)) { show(); return loadRecent(true); }    // 已经在首页：只更新数字和列表，不重画
  body.innerHTML = `<div class="split home-split"><div class="home">
    <div class="stats">
      <div class="stat click" id="h-files" title="查看索引详情"><div class="v" data-c="files">0</div><div class="l">${icon("file", "s")}已索引文件</div></div>
      <div class="stat"><div class="v blue" data-c="content">0</div><div class="l">${icon("search", "s")}可搜内容</div></div>
      <div class="stat"><div class="v" data-c="ocr">0</div><div class="l">${icon("image", "s")}图片 / 扫描件已识别</div></div>
      <div class="stat click" id="h-rev"><div class="v orange" data-c="rev">0</div><div class="l">${icon("alert", "s")}需复核</div></div>
      <div class="stat click" id="h-ai"><div class="v ai" data-c="ai">0</div><div class="l">${icon("spark", "s")}已 AI 整理</div></div>
    </div>
    <div class="tryline" id="tryline"><span class="lbl">试试</span></div>
    <div class="section-t" style="margin-top:18px">最近更新的文件<span class="small">单击预览，双击打开</span></div>
    <div class="card mini-list" id="recent" style="padding:6px"></div></div>
    <div class="detail hidden" id="home-detail"><div class="scroll"></div></div></div>`;
  show();
  api("suggest").then((list) => {
    const box = $("#tryline");
    if (!box) return;
    if (!Array.isArray(list) || !list.length) list = [{ q: "dm:本周", d: "本周改过的文件" }, { q: "ext:pdf", d: "只看 PDF" }];
    box.insertAdjacentHTML("beforeend", list.map((x) => `<button class="chip try" data-q="${esc(x.q)}" title="${esc(x.d)}">${esc(x.q)}</button>`).join("")
      + `<button class="chip try ai-c" data-ai="1" title="记不清文件名时：在搜索框里用一句话描述，再点“AI 找”">${icon("spark", "s")}一句话描述，让 AI 找</button>`
      + `<button class="btn ghost sm more" id="try-syntax">${icon("help", "s")}更多写法</button>`);
    $$(".chip[data-q]", box).forEach((t) => (t.onclick = () => { $("#q").value = t.dataset.q; S.search.q = t.dataset.q; doSearch(); }));
    $(".chip[data-ai]", box).onclick = () => { const q = $("#q"); q.value = ""; q.placeholder = "例如：去年签的那份租房合同，好像是扫描件"; q.focus(); toast("在搜索框里描述要找的文件，然后点“AI 找”或按 Shift+Enter"); };
    $("#try-syntax").onclick = showSyntax;
  });
  $("#h-rev").onclick = () => go("organize");
  $("#h-files").onclick = () => go("index");
  $("#h-ai").onclick = () => { $("#q").value = "ai:"; S.search.q = "ai:"; doSearch(); };
  const lv = (S.views.search = new ListView($("#recent"), { loading: true, detail: $("#home-detail"), empty: () => `<div class="muted small" style="padding:14px">还没有文件</div>` }));
  lv.head.remove();
  lv.list.style.padding = "0";
  loadRecent();
}

/* 首页“最近更新的文件”：单击在右侧预览，双击才打开 */
async function loadRecent(keep = false) {
  const v = S.views.search;
  let r;
  try { r = await api("search", { q: "file:", sort: "mtime", desc: true, limit: 12, live: true }); } catch (e) { r = { rows: [] }; }
  if (S.views.search === v && v && v.o.detail && !r.cancelled) v.setRows(r.rows || [], [], keep);
}

async function showSyntax() {
  const rows = [
    ["空格", "并且", "张三 合同"], ["|", "或者", "发票|收据"], ["! 或 -", "排除", "合同 !草稿"],
    ['"…"', "含空格的短语", '"季度 报告"'], ["* ?", "通配符，匹配完整文件名", "*.pdf　图片*"],
    ["ext:", "扩展名", "ext:pdf;docx"], ["path:", "路径里包含", "path:项目资料"],
    ["name: / content:", "只搜名称 / 只搜内容", "content:付款方式"], ["kind:", "类别", "kind:图片"],
    ["file: / folder:", "只要文件 / 只要文件夹", "folder: 2025"], ["size:", "大小", "size:>10mb"],
    ["dm:", "修改日期", "dm:本周　dm:2025-09　dm:2025-01-01..2025-06-30"], ["review: / ai:", "需复核的 / 已 AI 整理的", "review:"],
  ];
  modal({ title: "高级搜索语法", wide: true, body: `<p style="margin-top:0">平时直接输入关键词就够用了。需要更精确时，可以组合下面这些写法：</p>
    <table class="table syntax">${rows.map(([a, b, c]) => `<tr><td><code>${esc(a)}</code></td><td>${esc(b)}</td><td class="muted">${esc(c)}</td></tr>`).join("")}</table>
    <p class="muted small">快捷键：${MOD()}F 搜索框 · ↑↓ 选择 · Enter 打开 · ${MOD()}Enter 打开所在位置 · ${MOD()}C 复制文件${S.isMac ? " · 空格 快速查看" : ""} · Esc 清空</p>` });
}

// ================= AI 找（在搜索页里） =================
let aiSeq = 0;
async function aiFind() {
  if (S.page !== "search") go("search");
  const qEl = $("#q");
  const q = qEl.value.trim();
  if (!q) { qEl.focus(); toast("先在搜索框里描述要找的文件，例如：去年签的那份租房合同"); return; }
  const s = S.search;
  const body = $("#search-body");
  S.aiMode = true; S.searchKind = "ai";
  const seq = ++aiSeq;
  body.innerHTML = `<div class="loading"><div class="spin"></div>AI 正在理解“${esc(q)}”…（只发送这句话）</div>`;
  S.views.search = null;
  const r = await api("ai_find", { q, rerank: S.aiRerank, kind: s.kind, time: s.time });
  if (seq !== aiSeq || !S.aiMode) return;
  if (r.error) {
    body.innerHTML = `<div class="empty"><div class="ill" style="background:var(--ai-weak);color:var(--ai)">${icon("spark")}</div><h3>${r.need_setup ? "还没有可用的 AI 模型" : "AI 查找失败"}</h3>
      <p>${esc(r.error)}</p>${r.need_setup ? `<button class="btn primary" onclick="go('settings',{tab:'ai'})">去添加模型</button>` : `<button class="btn" onclick="S.aiMode=false;doSearch()">改用普通搜索</button>`}</div>`;
    return;
  }
  const chips = (a) => a.map((x) => `<span class="tag">${esc(x)}</span>`).join("");
  let html = `<div class="understood"><span class="lbl" title="${esc(r.used || "")}">${icon("spark", "s")}AI 理解为</span>`;
  if (r.fuzzy) html += `<span>严格条件没找到，已放宽为任一词命中：</span>${chips(r.must.concat(r.any))}`;
  else html += `${r.must.length ? `<span>必须包含</span>${chips(r.must)}` : ""}${r.any.length ? `<span style="margin-left:6px">任一</span>${chips(r.any)}` : ""}`;
  html += `<span class="spacer"></span>
    <label class="switch mini" title="把前 40 个候选的文件名和一小段已隐藏敏感号码的内容发给 AI，让它挑出最相关的"><input type="checkbox" id="ai-rr" ${S.aiRerank ? "checked" : ""}><span class="tg"></span><span class="lb">AI 精排</span></label>
    <button class="btn ghost sm" id="ai-back" title="按关键词普通搜索">${icon("x", "s")}退出 AI</button></div>
    <div id="ai-list" style="flex:1;display:flex;flex-direction:column;min-height:0"></div>`;
  body.innerHTML = html;
  $("#ai-rr").onchange = (e) => { S.aiRerank = e.target.checked; saveFlag("miwen.rerank", S.aiRerank); aiFind(); };
  $("#ai-back").onclick = () => { S.aiMode = false; doSearch(); $("#q").focus(); };
  const v = (S.views.search = new ListView($("#ai-list"), { empty: () => `<div class="empty"><div class="ill">${icon("search")}</div><h3>没有找到相关文件</h3><p>可以换个说法，或者退出 AI，直接搜文件里可能出现的词。</p></div>` }));
  let head = `找到 <b>${fmtNum(r.rows.length)}</b> 个`;
  if (r.reranked) head = `AI 从 ${r.candidates} 个候选中挑出 <b>${r.rows.length}</b> 个最相关的`;
  if (r.rerank_error) head += `<span style="color:var(--orange)">（精排失败：${esc(r.rerank_error)}，显示的是关键词结果）</span>`;
  v.setHead(head + `<span class="spacer"></span>${r.rows.length ? `<button class="btn ghost sm ai-t" id="ai-extract">${icon("spark", "s")}AI 提取信息</button>
    <button class="btn ghost sm" id="ai-addall">${icon("basket", "s")}全部加入材料篮</button>` : ""}`);
  v.setRows(r.rows, r.terms);
  if (r.rows.length) v.select(r.rows[0].id, false);
  const b = $("#ai-addall");
  if (b) b.onclick = async () => { const x = await api("basket_add", r.rows.filter((x) => x.kind !== "文件夹").map((x) => x.id)); toast(`已加入 ${x.added} 个`, "ok"); refreshState(); };
  const ex = $("#ai-extract");
  if (ex) ex.onclick = () => aiExtract(v.rows.filter((x) => x.kind !== "文件夹"), "AI 找到的文件");
}

// ================= AI 提取信息（搜到之后，再让 AI 读这些文件） =================
const EXTRACT_EXAMPLES = ["列出每个文件的日期、金额和对方单位", "每份合同的甲方、乙方、期限和到期日", "用一两句话总结每个文件讲了什么", "这些文件里哪一份最新？说明理由"];
async function aiExtract(rows, label) {
  if (!S.st.ai_ready) {
    if (await confirmBox("还没有 AI 模型", "AI 提取信息需要先在“设置 → AI 模型”里添加一个模型。", "去设置")) go("settings", { tab: "ai" });
    return;
  }
  const max = 20;
  const pick = rows.slice(0, max);
  if (!pick.length) return toast("没有可提取的文件（文件夹不算）");
  const mask = S.cfg ? S.cfg.ai_mask_sensitive !== false : true;
  const sel = S.views[S.page] && S.views[S.page].sel;
  const selRow = sel != null ? rows.find((x) => x.id === sel) : null;
  const res = await modal({
    title: "AI 提取信息", wide: true,
    body: `<p style="margin-top:0">让 AI 读一读${esc(label)}里的文字，按你的要求提取信息或回答问题。</p>
      <textarea class="input" id="ex-q" rows="3" placeholder="想知道什么？例如：列出每份合同的甲方、金额和到期日"></textarea>
      <div class="examples" style="margin:8px 0 12px">${EXTRACT_EXAMPLES.map((x) => `<button class="chip" data-ex="${esc(x)}">${esc(x)}</button>`).join("")}</div>
      <div class="row wrap" style="gap:14px">
        <label class="radio"><input type="radio" name="ex-scope" value="top" checked> ${rows.length > max ? `前 ${max} 个（共 ${fmtNum(rows.length)} 个）` : `全部 ${pick.length} 个`}</label>
        ${selRow ? `<label class="radio"><input type="radio" name="ex-scope" value="sel"> 只看选中的“${esc(selRow.title.slice(0, 24))}”</label>` : ""}
      </div>
      <div class="notice" style="margin-top:12px">${icon("shield", "s")}<div>只发送文件里识别出的文字（每个文件最多 ${esc(S.cfg ? S.cfg.ai_max_chars : 3000)} 字${mask ? "，身份证号、手机号等先隐藏" : ""}），原文件不会上传，也不会被修改。AI 提取的内容可能有误，重要信息请打开原文件核对。</div></div>`,
    buttons: [{ text: "取消", value: null }, { text: "开始提取", cls: "ai", handler: (m) => {
      const q = $("#ex-q", m).value.trim();
      if (!q) { $("#ex-q", m).focus(); return false; }
      const scope = ($('input[name="ex-scope"]:checked', m) || {}).value;
      return { q, ids: scope === "sel" ? [selRow.id] : pick.map((x) => x.id) };
    } }],
    onMount: (m) => $$("[data-ex]", m).forEach((c) => (c.onclick = () => { $("#ex-q", m).value = c.dataset.ex; $("#ex-q", m).focus(); })),
  });
  if (!res) return;
  const wait = document.createElement("div");
  wait.className = "mask";
  wait.innerHTML = `<div class="modal"><div class="mb"><div class="loading" style="padding:8px 0"><div class="spin"></div>AI 正在阅读 ${res.ids.length} 个文件…</div></div></div>`;
  document.body.appendChild(wait);
  let r;
  try { r = await api("ai_extract", { ids: res.ids, question: res.q }); } finally { leave(wait); }
  refreshState();
  if (r.error) {
    if (r.need_setup) { if (await confirmBox("还没有 AI 模型", esc(r.error), "去设置")) go("settings", { tab: "ai" }); }
    else toast(r.error, "err", 6000);
    return;
  }
  showExtract(r);
}

function showExtract(r) {
  const cols = r.columns || [];
  const table = r.rows.length && cols.length ? `<div class="ex-table"><table class="table"><tr><th>文件</th>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr>
    ${r.rows.map((x) => `<tr><td><a class="flink" data-id="${x.id}" title="${esc(x.path)}">${esc(x.title)}</a></td>${x.values.map((v) => `<td class="selectable">${esc(v)}</td>`).join("")}</tr>`).join("")}</table></div>`
    : `<div class="muted small">没有逐个文件的信息。</div>`;
  const tsv = () => [["文件"].concat(cols).join("\t")].concat(r.rows.map((x) => [x.title].concat(x.values).map((v) => String(v).replace(/\s+/g, " ")).join("\t"))).join("\n");
  modal({
    title: "AI 提取结果", wide: true,
    body: `<div class="muted small" style="margin:-4px 0 10px">要求：${esc(r.question)} · 读了 ${r.files} 个文件${r.skipped ? `（${r.skipped} 个没有文字，已跳过）` : ""} · ${esc(r.used || "")}</div>
      ${r.answer ? `<div class="ai-box selectable"><div class="h">${icon("spark", "s")}回答</div><div>${esc(r.answer)}</div></div>` : ""}
      ${table}
      <div class="muted small" style="margin-top:10px">AI 提取的内容可能有误，点文件名可以打开原文件核对。</div>`,
    buttons: [{ text: "复制表格", handler: () => { copyText(tsv()); return false; } },
      { text: "保存为 Excel", handler: async () => {
        const p = await pickSave(`AI提取_${new Date().toISOString().slice(0, 10)}.xlsx`);
        if (!p) return false;
        const x = await api("export_extract", Object.assign({ path: p }, r));
        if (x.error) toast(x.error, "err"); else { toast("已保存", "ok"); api("open_any", x.path); }
        return false;
      } }, { text: "关闭", cls: "primary", value: true }],
    onMount: (m) => $$(".flink", m).forEach((a) => (a.onclick = async () => { const x = await api("open", +a.dataset.id, "open"); if (x.error) toast(x.error, "err"); })),
  });
}

// ================= 材料篮 =================
async function pageBasket() {
  const el = $("#page-basket");
  const b = await api("basket_list");
  el.innerHTML = `<div class="page-head"><h1>材料篮</h1><p>把各处搜到的文件先放进来，再一次性复制到新文件夹、打包或导出清单，适合整理报销、申报、交接、归档等需要汇总提交的材料。原文件始终保持不动。</p></div>
    <div style="padding:16px 24px 0"><div class="card"><div class="card-b">
      <div class="grid3" style="grid-template-columns:2fr 1fr 1fr">
        <label class="field"><span>复制到</span><div class="row"><input class="input" id="bk-dest" value="${esc(b.default_dest)}"><button class="btn" id="bk-pick">选择…</button></div></label>
        <label class="field"><span>文件命名</span><select class="input" id="bk-naming">${Object.entries(b.namings).map(([k, v]) => `<option value="${k}" ${k === "smart_orig" ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></label>
        <label class="field"><span>分组（每组一个子文件夹）</span><select class="input" id="bk-group">${Object.entries(b.groups).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}</select></label>
      </div>
      <div class="row wrap">
        <label class="switch" style="padding:0"><input type="checkbox" id="bk-zip"><span class="tg"></span><span class="lb">同时打包成 zip（方便发送、提交）</span></label>
        <span class="spacer"></span>
        <span class="muted small">共 ${b.count} 个文件 · ${esc(b.size_h || "0 B")}</span>
        <button class="btn danger" id="bk-clear" ${b.count ? "" : "disabled"}>${icon("trash", "s")}清空</button>
        <button class="btn ai-o" id="bk-extract" ${b.count ? "" : "disabled"} title="让 AI 从材料篮的文件里提取信息，生成表格">${icon("spark", "s")}AI 提取信息</button>
        <button class="btn" id="bk-list" ${b.count ? "" : "disabled"}>${icon("excel", "s")}只导出清单</button>
        <button class="btn primary" id="bk-go" ${b.count ? "" : "disabled"}>${icon("copy", "s")}复制到文件夹</button>
      </div></div></div></div>
    <div id="bk-body" style="flex:1;display:flex;flex-direction:column;min-height:0;margin-top:12px"></div>`;
  const v = (S.views.basket = new ListView($("#bk-body"), {
    removable: true, onRemove: () => pageBasket(),
    empty: () => `<div class="empty"><div class="ill">${icon("basket")}</div><h3>材料篮是空的</h3><p>在搜索结果上点 ${icon("basket", "s")} 按钮，或在文件详情里点“加入材料篮”。</p><button class="btn" onclick="go('search')">去搜索</button></div>`,
  }));
  v.setHead(b.count ? `材料篮里有 <b>${b.count}</b> 个文件` : "");
  v.setRows(b.rows);
  $("#bk-pick").onclick = async () => {
    const d = await pickFolder("选择输出位置");
    if (d) $("#bk-dest").value = d + S.st.sep + "觅文输出_" + new Date().toISOString().slice(0, 16).replace(/[-:T]/g, "");
  };
  $("#bk-extract").onclick = () => aiExtract(b.rows, "材料篮");
  $("#bk-clear").onclick = async () => { if (await confirmBox("清空材料篮", "只是清空这个清单，不会删除任何文件。", "清空")) { await api("basket_clear"); refreshState(); pageBasket(); } };
  $("#bk-list").onclick = async () => {
    const p = await pickSave(`材料清单_${new Date().toISOString().slice(0, 10)}.xlsx`);
    if (!p) return;
    const x = await api("export_list", { ids: b.rows.map((r) => r.id), path: p });
    if (x.error) toast(x.error, "err"); else { toast("清单已保存", "ok"); api("open_any", x.path); }
  };
  $("#bk-go").onclick = async () => {
    const p = { dest: $("#bk-dest").value, naming: $("#bk-naming").value, group: $("#bk-group").value, zip: $("#bk-zip").checked };
    let r = await api("export", p);
    if (r.confirm) {
      if (!(await confirmBox("复制文件", esc(r.confirm), "继续"))) return;
      r = await api("export", Object.assign(p, { confirm_nonempty: true }));
    }
    if (r.error) toast(r.error, "err"); else toast(`开始复制 ${r.count} 个文件…`);
    refreshState();
  };
}

// ================= 整理中心 =================
async function pageOrganize() {
  const el = $("#page-organize");
  const st = S.st, s = st.stats || {};
  el.innerHTML = `<div class="page-head"><h1>复核与整理</h1><p>图片、扫描件识别得没把握的文件放在这里，请人看一眼；也可以让 AI 批量整理：修正识别错字、判断文件类型和人员、起一个好记的标题（只写进索引，原文件不动）。</p></div>
    <div class="page-body"><div class="stack">
      <div class="stats">
        <div class="stat"><div class="v orange" id="og-rev-num">${fmtNum(s.rev)}</div><div class="l">需复核</div></div>
        <div class="stat"><div class="v ai">${fmtNum(s.ai)}</div><div class="l">已 AI 整理</div></div>
        <div class="stat"><div class="v">${fmtNum(s.ocr)}</div><div class="l">图片 / 扫描件已识别</div></div>
        <div class="stat click" id="og-err" title="在“索引”页查看读取失败的文件"><div class="v red">${fmtNum(s.err)}</div><div class="l">读取失败</div></div>
      </div>
      <div class="card"><div class="card-h"><h3>AI 批量整理</h3><span class="sub">${st.ai_ready ? "使用：" + esc(st.models.analyze) : "还没有配置 AI 模型"}</span>
        <div class="r">${st.ai_ready ? "" : `<button class="btn sm" onclick="go('settings',{tab:'ai'})">去设置</button>`}</div></div>
        <div class="card-b"><div class="row wrap">
          <button class="btn ai" id="og-rev" ${st.ai_ready && s.rev ? "" : "disabled"}>${icon("spark", "s")}整理需复核的文件（${fmtNum(s.rev)}）</button>
          <button class="btn" id="og-all" ${st.ai_ready ? "" : "disabled"}>${icon("spark", "s")}整理所有还没整理的文件</button>
          <span class="spacer"></span><span class="muted small">今天已用：${fmtNum(st.usage_today.calls)} 次 · ${fmtNum(st.usage_today.tokens)} token · 约 ${(st.usage_today.cost || 0).toFixed(2)} 元</span>
          <button class="btn ghost sm" onclick="go('settings',{tab:'limit'})">用量与限额</button></div>
          <div class="hint">只发送识别出的文字（每个文件最多 ${esc(S.cfg ? S.cfg.ai_max_chars : 3000)} 字，身份证号、手机号等先隐藏），原始文件和图片不会上传，也不会被修改。</div></div></div>
      <div class="card"><div class="card-h"><h3>重复文件</h3><span class="sub">内容完全一样的文件（不同文件夹、不同名字也能认出）</span>
        <div class="r"><button class="btn sm" id="og-dup">${icon("search", "s")}立即复核</button></div></div>
        <div class="card-b" id="og-dup-body"><div class="muted small">索引或手动重新索引后会自动复核。你可以按建议勾选多余副本，<b>人工确认后移到系统回收站</b>（可随时还原），不会直接删除。</div></div></div>
      <div class="card"><div class="card-h"><h3>需复核的文件</h3><span class="sub">图片或扫描件识别把握不大、没识别出字，或你手动标记的</span>
        <div class="r"><div class="seg" id="og-mode"><button data-m="folder">按文件夹</button><button data-m="file">逐个看</button></div></div></div>
        <div class="card-b" id="og-folders"></div>
        <div class="card-b" id="og-files" style="padding:6px 0 0" hidden><div id="og-list" style="height:440px;display:flex;flex-direction:column"></div></div></div>
    </div></div>`;
  $("#og-err").onclick = () => go("index", { errors: true });
  $("#og-rev").onclick = () => aiOrganize("review");
  $("#og-dup").onclick = () => findDupes(true);
  $("#og-all").onclick = () => aiOrganize("all");
  $$("#og-mode button").forEach((b) => (b.onclick = () => { S.revMode = b.dataset.m; reviewMode(); }));
  reviewMode();
  api("dup_status").then((r) => { if (r && r.checked && $("#og-dup-body")) renderDupes(r); });
}

function syncOrganizeStats() {
  const s = (S.st && S.st.stats) || {};
  const rev = s.rev || 0;
  const num = $("#og-rev-num");
  if (num) num.textContent = fmtNum(rev);
  const btn = $("#og-rev");
  if (btn) {
    btn.disabled = !(S.st && S.st.ai_ready && rev);
    btn.innerHTML = `${icon("spark", "s")}整理需复核的文件（${fmtNum(rev)}）`;
  }
}

async function reviewMode() {
  const mode = S.revMode || "folder";
  $$("#og-mode button").forEach((b) => b.classList.toggle("on", b.dataset.m === mode));
  $("#og-folders").hidden = mode !== "folder";
  $("#og-files").hidden = mode !== "file";
  if (mode === "folder") { S.views.organize = null; return renderReviewFolders(); }
  const v = (S.views.organize = new ListView($("#og-list"), {
    loading: true,
    empty: () => `<div class="empty"><div class="ill" style="background:var(--green-weak);color:var(--green)">${icon("check")}</div><h3>没有需要复核的文件</h3><p>识别都很顺利。</p></div>`,
  }));
  const r = await api("review_list");
  $("#og-list").style.height = r.total ? Math.min(520, Math.max(380, 90 + r.total * 60)) + "px" : "240px";
  v.setHead(r.total ? `共 <b>${r.total}</b> 个。点选文件可在右侧查看识别出的文字，并设置别名、取消复核标记。` : "");
  v.setRows(r.rows);
}

// ---------- 按文件夹结束复核：同一个文件夹里的图片统一起个名称，一次处理完 ----------
async function renderReviewFolders() {
  const box = $("#og-folders");
  if (!box.innerHTML.trim()) box.innerHTML = skelRows(4);
  const r = await api("review_folders");
  if (!box.isConnected || (S.revMode || "folder") !== "folder") return;
  if (!r.total) {
    box.innerHTML = `<div class="empty"><div class="ill" style="background:var(--green-weak);color:var(--green)">${icon("check")}</div><h3>没有需要复核的文件</h3><p>识别都很顺利，或者你都处理完了。</p></div>`;
    return;
  }
  box.innerHTML = `<div class="small muted">共 <b>${fmtNum(r.total)}</b> 个，在 ${fmtNum(r.folders.length + r.more)} 个文件夹里。点开一个文件夹看看是什么，给里面的文件统一起个名称，以后按名称就能搜到；原文件名不会变。</div>
    <div class="row wrap rv-bar"><label class="rv-all"><input type="checkbox" id="rv-all"> 全选</label>
      <button class="btn sm" id="rv-done" disabled>选中的直接结束复核</button><span class="spacer"></span>
      ${r.empty ? `<button class="btn sm ghost" id="rv-empty" title="普通照片里本来就没有字，不需要复核">没认出字的 ${fmtNum(r.empty)} 个全部结束复核</button>` : ""}</div>
    <div class="rv-list">${r.folders.map((f, i) => `<div class="rv" data-i="${i}"><div class="rv-h"><input type="checkbox" aria-label="选中 ${esc(f.name)}">
      <button class="rv-t" aria-expanded="false">${icon("folder", "s")}<b>${esc(f.name)}</b><span class="muted small path" title="${esc(f.path)}">${esc(f.path)}</span>
      <span class="tag">${fmtNum(f.count)} 个</span>${f.empty ? `<span class="muted small">${f.empty === f.count ? "都没认出字" : "没认出字 " + fmtNum(f.empty)}</span>` : ""}</button></div><div class="rv-b" hidden></div></div>`).join("")}
      ${r.more ? `<div class="muted small" style="padding:8px">还有 ${fmtNum(r.more)} 个文件夹，处理完上面的会接着显示。</div>` : ""}</div>`;
  const rows = $$(".rv", box);
  const picked = () => rows.filter((el) => $(".rv-h input", el).checked).map((el) => r.folders[+el.dataset.i]);
  const sync = () => {
    const p = picked(), n = p.reduce((a, f) => a + f.count, 0);
    $("#rv-done").disabled = !p.length;
    $("#rv-done").textContent = p.length ? `选中的 ${fmtNum(p.length)} 个文件夹（${fmtNum(n)} 个文件）直接结束复核` : "选中的直接结束复核";
    $("#rv-all").checked = p.length === r.folders.length;
  };
  $("#rv-all").onchange = (e) => { $$(".rv-h input", box).forEach((c) => (c.checked = e.target.checked)); sync(); };
  $$(".rv-h input", box).forEach((c) => (c.onchange = sync));
  $("#rv-done").onclick = () => finishReview({ folders: picked().map((f) => f.path) });
  if ($("#rv-empty")) $("#rv-empty").onclick = async () => {
    if (await confirmBox("结束复核", `把没认出字的 <b>${fmtNum(r.empty)}</b> 个文件全部结束复核？多半是普通照片。文件本身不会变，也可以撤销。`, "结束复核")) finishReview({ empty: true });
  };
  rows.forEach((el) => {
    const head = $(".rv-t", el), body = $(".rv-b", el);
    head.onclick = () => {
      body.hidden = !body.hidden;
      head.setAttribute("aria-expanded", String(!body.hidden));
      if (!body.hidden && !body.dataset.ok) { body.dataset.ok = 1; reviewFolderBody(body, r.folders[+el.dataset.i]); }
    };
  });
  if (rows.length === 1) $(".rv-t", rows[0]).click();
}

async function finishReview(p) {
  const x = await api("review_finish", p);
  if (x.error) return toast(x.error, "err");
  await refreshState();
  syncOrganizeStats();
  await renderReviewFolders();
  toastAction(`${fmtNum(x.count)} 个文件已结束复核${x.named ? `，其中 ${fmtNum(x.named)} 个起了名称` : ""}`, "撤销", async () => {
    const u = await api("review_undo");
    toast(`已恢复 ${fmtNum(u.count)} 个文件`, "ok");
    await refreshState();
    syncOrganizeStats();
    if (S.page === "organize" && (S.revMode || "folder") === "folder") renderReviewFolders();
  });
}

function reviewFolderBody(body, f) {
  const no = (i) => String(i).padStart(Math.max(2, String(f.count).length), "0");
  body.innerHTML = `<div class="rv-th"></div>
    <div class="row wrap" style="gap:8px"><input class="input rv-name" maxlength="80" value="${esc(f.suggest)}" placeholder="例如：2024 级新生报到照片" aria-label="统一名称">
      <button class="btn primary sm" data-x="name">统一命名并结束复核</button><button class="btn sm" data-x="plain">不命名，直接结束</button></div>
    <div class="hint">${f.count > 1 ? `会依次叫“名称 ${no(1)}”“名称 ${no(2)}”…，` : ""}只是觅文里的别名，已经起过别名的不改。</div>`;
  const name = $(".rv-name", body), th = $(".rv-th", body);
  const named = () => {
    if (!name.value.trim()) { toast("请先填统一名称，或点“不命名，直接结束”"); return name.focus(); }
    finishReview({ folders: [f.path], name: name.value });
  };
  $('[data-x="name"]', body).onclick = named;
  name.onkeydown = (e) => { if (e.key === "Enter" && !e.isComposing) named(); };
  $('[data-x="plain"]', body).onclick = () => finishReview({ folders: [f.path] });
  let html = "", n = 0;
  const shown = [];
  const more = async () => {
    const d = await api("review_folder", f.path, n);
    n += d.rows.length;
    html += d.rows.map((x) => `<button class="rv-i" data-id="${x.id}" title="打开 ${esc(x.name)}"><i class="rv-p ${x.has_thumb ? "wait" : ""}">${icon(x.kind === "图片" ? "image" : "file")}</i><span>${esc(x.alias || x.name)}</span></button>`).join("");
    th.innerHTML = html + (n < d.total ? `<button class="btn sm ghost rv-more">再看 12 个（还有 ${fmtNum(d.total - n)} 个）</button>` : "");
    shown.push(...d.rows);
    $$(".rv-i", th).forEach((b, i) => {
      const x = shown[i], p = $(".rv-p", b);
      if (x.has_thumb) Thumbs.queued(x, true).then((v) => { p.classList.remove("wait"); if (v) p.innerHTML = `<img src="${v}" alt="">`; });
    });
    $$(".rv-i", th).forEach((b) => (b.onclick = async () => { const o = await api("open", +b.dataset.id); if (o.error) toast(o.error, "err"); }));
    if ($(".rv-more", th)) $(".rv-more", th).onclick = more;
  };
  more();
}

async function findDupes(force = false) {
  const box = $("#og-dup-body"), btn = $("#og-dup");
  if (!box || !btn) return;
  btn.disabled = true;
  box.innerHTML = `<div class="row"><span class="spin s"></span><span class="muted small">正在比较文件内容…（文件多时要一两分钟）</span></div>`;
  const r = await api("find_duplicates", !!force);
  btn.disabled = false;
  if (r.error) { box.innerHTML = `<div class="red small">${esc(r.error)}</div>`; return; }
  renderDupes(r);
}

function renderDupes(r) {
  const box = $("#og-dup-body");
  if (!box) return;
  const igHint = r.ignored ? ` <button class="btn sm ghost" id="dup-unignore">恢复已忽略的 ${fmtNum(r.ignored)} 组</button>` : "";
  if (!r.groups || !r.groups.length) {
    box.innerHTML = `<div class="row wrap"><div class="muted small">${icon("check", "s green")} 没有需要复核的重复文件${r.secs != null ? `（用时 ${r.secs} 秒）` : ""}。</div>${igHint}</div>`;
    if ($("#dup-unignore")) $("#dup-unignore").onclick = async () => {
      const nr = await api("dup_clear_ignored");
      if (nr && !nr.error) renderDupes(nr);
    };
    return;
  }
  const keep = new Map();
  r.groups.forEach((g) => keep.set(g.hash, g.recommended_id));
  const trashed = new Set();
  const trashName = S.isMac ? "废纸篓" : "回收站";

  box.innerHTML = `<div class="small" style="margin-bottom:8px">找到 <b>${fmtNum(r.groups.length)}</b> 组、共 ${fmtNum(r.files)} 个文件内容重复，每组只留一份可省 <b>${fmtMB(r.total_waste)}</b>${r.checked_at ? ` <span class="muted">（复核于 ${esc(r.checked_at)}）</span>` : ""}。</div>
    <div class="row wrap dup-bar">
      <button class="btn sm" id="dup-pick-rec">一键按建议选中多余副本</button>
      <button class="btn sm ghost" id="dup-pick-none">取消全选</button>
      <button class="btn sm danger" id="dup-trash" disabled>移到${trashName}</button>
      <span class="spacer"></span>${igHint}
    </div>
    <div class="dup-list">${r.groups.map((g, gi) => `<div class="dup-g" data-gi="${gi}" data-hash="${esc(g.hash)}">
      <div class="dup-h"><b>${g.count} 份</b><span class="muted small">每份 ${fmtMB(g.size)} · 可省 ${fmtMB(g.waste)} · 建议理由：${esc(g.reason || "默认")}</span>
        <span class="spacer"></span><button class="btn sm ghost" data-ignore="${esc(g.hash)}" title="以后不再提示这组">忽略这组</button></div>
      ${g.files.map((f) => {
        const isRec = f.id === g.recommended_id;
        return `<div class="dup-f ${isRec ? "keep" : ""}" data-fid="${f.id}" data-size="${g.size}" title="${esc(f.path)}">
          <label class="dup-keep" title="保留这一份"><input type="radio" name="dup-k-${gi}" value="${f.id}" ${isRec ? "checked" : ""}><span>${isRec ? `<span class="pill ok">建议保留</span>` : "保留"}</span></label>
          <label class="dup-del" title="勾选以移到${trashName}"><input type="checkbox" data-del="${f.id}" ${isRec ? "disabled" : ""}></label>
          <span class="nm">${esc(f.name)}</span><span class="muted small path">${esc(f.path)}</span>
          <button class="btn sm ghost" data-reveal="${f.id}">打开位置</button></div>`;
      }).join("")}</div>`).join("")}</div>`;

  const syncTrashBtn = () => {
    const ids = [...trashed];
    let bytes = 0;
    ids.forEach((id) => {
      const el = $(`.dup-f[data-fid="${id}"]`, box);
      if (el) bytes += Number(el.dataset.size || 0);
    });
    const b = $("#dup-trash");
    b.disabled = !ids.length;
    b.textContent = ids.length ? `移到${trashName}（${fmtNum(ids.length)} 个，可省 ${fmtMB(bytes)}）` : `移到${trashName}`;
  };

  $$(".dup-g", box).forEach((gel) => {
    const g = r.groups[+gel.dataset.gi];
    $$(`input[type="radio"]`, gel).forEach((rad) => {
      rad.onchange = () => {
        const kid = +rad.value;
        keep.set(g.hash, kid);
        $$(".dup-f", gel).forEach((fel) => {
          const fid = +fel.dataset.fid;
          const isKeep = fid === kid;
          fel.classList.toggle("keep", isKeep);
          const chk = $(`input[data-del="${fid}"]`, fel);
          chk.disabled = isKeep;
          if (isKeep) { chk.checked = false; trashed.delete(fid); }
        });
        syncTrashBtn();
      };
    });
    $$(`input[data-del]`, gel).forEach((chk) => {
      chk.onchange = () => {
        const fid = +chk.dataset.del;
        if (chk.checked) trashed.add(fid); else trashed.delete(fid);
        syncTrashBtn();
      };
    });
  });

  $("#dup-pick-rec").onclick = () => {
    r.groups.forEach((g, gi) => {
      const kid = keep.get(g.hash);
      const gel = $(`.dup-g[data-gi="${gi}"]`, box);
      if (!gel) return;
      g.files.forEach((f) => {
        const chk = $(`input[data-del="${f.id}"]`, gel);
        if (!chk) return;
        const sel = f.id !== kid;
        chk.checked = sel;
        if (sel) trashed.add(f.id); else trashed.delete(f.id);
      });
    });
    syncTrashBtn();
  };
  $("#dup-pick-none").onclick = () => {
    $$(`input[data-del]`, box).forEach((c) => { c.checked = false; });
    trashed.clear();
    syncTrashBtn();
  };
  $("#dup-trash").onclick = async () => {
    const ids = [...trashed];
    if (!ids.length) return;
    let bytes = 0;
    ids.forEach((id) => {
      const el = $(`.dup-f[data-fid="${id}"]`, box);
      if (el) bytes += Number(el.dataset.size || 0);
    });
    const ok = await confirmBox(
      `移到${trashName}`,
      `把选中的 <b>${fmtNum(ids.length)}</b> 个多余副本移到系统${trashName}（预计可省 <b>${fmtMB(bytes)}</b>）？<br><span class="muted small">每组都会保留你选中的那一份；移到${trashName}的文件随时可以还原。</span>`,
      `确认移到${trashName}`,
      "danger",
    );
    if (!ok) return;
    const res = await api("dup_trash", ids);
    if (res.error) return toast(res.error, "err", 5000);
    const msg = `已把 ${fmtNum(res.trashed)} 个重复文件移到${trashName}（可省 ${fmtMB(res.freed || 0)}）`
      + (res.failed && res.failed.length ? `，失败 ${res.failed.length} 个` : "");
    toast(msg, res.failed && res.failed.length ? "err" : "ok", 5000);
    await refreshState();
    syncOrganizeStats();
    const st = await api("dup_status");
    if (st && st.checked) renderDupes(st);
  };
  $$("[data-ignore]", box).forEach((b) => (b.onclick = async () => {
    const nr = await api("dup_ignore", b.dataset.ignore);
    if (nr && !nr.error) { toast("已忽略该组重复文件", "ok"); renderDupes(nr); }
  }));
  if ($("#dup-unignore")) $("#dup-unignore").onclick = async () => {
    const nr = await api("dup_clear_ignored");
    if (nr && !nr.error) renderDupes(nr);
  };
  $$("[data-reveal]", box).forEach((b) => (b.onclick = async () => {
    const x = await api("open", b.dataset.reveal, "reveal");
    if (x.error) toast(x.error, "err");
  }));
}

async function renderFeed() {
  const box = $("#ix-feed");
  if (!box) return;
  const items = await api("activity_list");
  box.innerHTML = items.length ? items.map((x) => `<div class="f"><span class="tm">${esc(x.time)}</span><span>${
    x.error ? `<span style="color:var(--red)">出错：${esc(x.error)}</span>` :
    [x.new && `新增 ${x.new}`, x.updated && `更新 ${x.updated}`, x.removed && `移除 ${x.removed}`].filter(Boolean).join("，")}</span>
    <span class="muted small" style="margin-left:auto">${esc((x.paths || []).join("、"))}</span></div>`).join("")
    : `<div class="muted small">${S.st.watching ? "还没有变化。文件夹里有新建、修改、删除时会显示在这里。" : "实时监控未开启"}</div>`;
}

async function aiOrganize(what, ids) {
  const p = await api("ai_plan", what, ids || null);
  if (p.error) {
    if (p.need_setup) { if (await confirmBox("还没有 AI 模型", esc(p.error), "去设置")) go("settings", { tab: "ai" }); }
    else toast(p.error, "err");
    return;
  }
  if (!p.count) return toast("没有需要整理的文件");
  if (what !== "ids" || p.count > 1) {
    const ok = await confirmBox("AI 整理", `<p style="margin-top:0">将用 <b>${esc(p.model)}</b> 整理 <b>${p.count}</b> 个文件${p.total > p.count ? `（共 ${p.total} 个，本次先处理 ${p.count} 个）` : ""}。</p>
      <div class="notice">${icon("shield", "s")}<div>只发送识别出的文字，每个文件最多 ${p.max_chars} 字${p.mask ? "，身份证号、手机号等先自动隐藏" : ""}。原始文件不会上传，也不会被修改。</div></div>
      <p class="small muted">预计最多约 ${fmtNum(Math.ceil(p.est_tokens / 10000))} 万 token。今天已用 ${p.today.calls} 次、${fmtNum(p.today.tokens)} token、约 ${(p.today.cost || 0).toFixed(2)} 元。
      首选模型失败或超出限额时${p.fallback ? "自动换用下一个模型" : "停止"}。</p>`, "开始整理", "ai");
    if (!ok) return;
  }
  const r = await api("ai_run", what, ids || null);
  if (r.error) toast(r.error, "err"); else toast(`开始整理 ${r.count} 个文件…`);
  refreshState();
}

// ================= 索引文件夹 =================
// ---------- 第一次使用：三步向导 ----------
async function renderGuide(body) {
  const G = (S.guide = S.guide || { picked: [], est: {} });
  const sug = await api("guide_folders");
  if (!G.inited) { G.picked = sug.map((x) => x.path); G.inited = true; }
  const all = [...sug, ...G.picked.filter((p) => !sug.some((x) => x.path === p)).map((p) => ({ path: p, name: p.split(/[\\/]/).pop() }))];
  const lvl = S.cfg.cpu_level || "balanced";
  const estTxt = (p) => {
    const e = G.est[p];
    if (!e) return `<span class="muted small">正在估算…</span>`;
    if (e.error) return `<span class="red small">${esc(e.error)}</span>`;
    return `<span class="muted small">${e.complete ? "" : "超过 "}${fmtNum(e.files)} 个文件，其中图片 / PDF ${fmtNum(e.ocr)} 个 · 首次建索引约 ${fmtDur(Math.max(60, e.secs))}${e.complete ? "" : "以上"}</span>`;
  };
  const total = G.picked.reduce((a, p) => a + ((G.est[p] && G.est[p].secs) || 0), 0);
  body.innerHTML = `<div class="guide">
    <h2>欢迎使用觅文</h2>
    <p class="muted">三步就能用。觅文只读取文件建立索引，<b>不会移动、改名或修改任何文件</b>，文件内容也不会上传。</p>
    <div class="g-step"><div class="g-n">1</div><div class="g-b"><h3>选要检索的文件夹</h3>
      <div class="g-folders">${all.map((x) => `<label class="g-f"><input type="checkbox" data-p="${esc(x.path)}" ${G.picked.includes(x.path) ? "checked" : ""}>
        <div><b>${esc(x.name)}</b> <span class="muted small selectable">${esc(x.path)}</span><div>${estTxt(x.path)}</div></div></label>`).join("")}</div>
      <button class="btn sm" id="g-more">${icon("plus", "s")}选择其他文件夹（工作资料盘、项目文件夹…）</button>
      <div class="hint">建议先选最常用的一两个文件夹，以后随时可以在“索引”页添加。整块硬盘、系统盘根目录文件太多，不建议一开始就选。</div></div></div>
    <div class="g-step"><div class="g-n">2</div><div class="g-b"><h3>建索引时占用多少 CPU</h3>
      <div class="cpu-opts">${CPU_LEVELS.map(([k, t, d]) => `<label class="cpu-opt ${lvl === k ? "on" : ""}"><input type="radio" name="g_cpu" value="${k}" ${lvl === k ? "checked" : ""}><b>${t}</b><small>${d}</small></label>`).join("")}</div>
      <div class="hint">不管选哪个，你在用电脑或笔记本用电池时都会自动放慢；文件名或所在文件夹已经说明内容的图片也不再做文字识别。</div></div></div>
    <div class="g-step"><div class="g-n">3</div><div class="g-b"><h3>怎么搜</h3>
      <div class="g-tips"><span><code>合同 2024</code> 同时包含两个词</span><span><code>htz</code> 拼音首字母找“合同章”</span>
        <span><code>ext:pdf 通知</code> 只找 PDF</span><span><code>"年终考核"</code> 精确短语</span><span><code>张三 | 李四</code> 任意一个</span><span><code>dm:本周</code> 本周改过的</span></div>
      <div class="hint">建索引时就能搜，已经读完的文件马上能搜到。</div></div></div>
    <div class="row" style="margin-top:16px"><span class="muted small">${G.picked.length ? `已选 ${G.picked.length} 个文件夹${total ? `，预计首次建索引约 ${fmtDur(Math.max(60, total))}（之后只处理新增和改动的文件，很快）` : ""}` : "至少选一个文件夹"}</span>
      <span class="spacer"></span><button class="btn primary lg" id="g-go" ${G.picked.length ? "" : "disabled"}>开始建立索引</button></div>
  </div>`;
  $$(".g-f input", body).forEach((c) => (c.onchange = () => {
    const p = c.dataset.p;
    G.picked = c.checked ? [...new Set([...G.picked, p])] : G.picked.filter((x) => x !== p);
    renderGuide(body);
  }));
  $$('input[name="g_cpu"]', body).forEach((r) => (r.onchange = () => { S.cfg.cpu_level = r.value; renderGuide(body); }));
  $("#g-more").onclick = async () => {
    const d = await pickFolder("添加要检索的文件夹");
    if (!d) return;
    if (!G.picked.includes(d)) G.picked.push(d);
    renderGuide(body);
  };
  $("#g-go").onclick = async () => {
    $("#g-go").disabled = true;
    await api("settings_save", { cpu_level: S.cfg.cpu_level || "balanced" });
    const r = await api("roots_set", G.picked);
    if (r && r.error) { $("#g-go").disabled = false; return toast(r.error, "err"); }
    S.guide = null;
    toast("已开始建立索引，建的同时就可以搜索", "ok", 4000);
    await refreshState();
    go("index");
  };
  for (const x of all) {
    if (G.est[x.path]) continue;
    G.est[x.path] = null;
    api("estimate_folder", x.path).then((e) => {
      G.est[x.path] = e;
      if (S.st.first_run && S.page === "search" && $(".guide")) renderGuide(body);
    });
  }
}

async function addRoot() {
  const d = await pickFolder("添加要检索的文件夹");
  if (!d) return;
  const r = await api("roots_add", d);
  if (r.error) return toast(r.error, "err");
  toast("已添加，正在建立索引…", "ok");
  await refreshState();
  go("index");
}

async function pageIndex(opt = {}) {
  const el = $("#page-index");
  const r = await api("roots_info");
  const st = S.st;
  el.innerHTML = `<div class="page-head"><h1>索引</h1><p>觅文把这些文件夹（含子文件夹）里的文件名和文字记在索引里，搜索时只查索引，所以很快。只读取，不做任何修改。</p></div>
    <div class="page-body"><div class="stack">
      <div class="card"><div class="card-h"><h3>索引进度</h3><span class="sub" id="ix-sub"></span></div><div class="card-b" id="ix-live">${skelRows(2)}</div></div>
      <div class="card" id="ix-err" hidden><div class="card-h"><h3>读取失败的文件</h3><span class="sub" id="ix-err-n"></span><div class="r"><span class="muted small">文件名仍然能搜到，只是搜不到里面的文字</span></div></div>
        <div class="card-b"><div class="row wrap ix-why" id="ix-why"></div><div id="ix-err-b"></div></div></div>
      <div class="card"><div class="card-h"><h3>文件夹</h3><span class="sub">${r.roots.length} 个</span><div class="r"><button class="btn primary sm" id="fd-add">${icon("plus", "s")}添加文件夹</button></div></div>
        <div class="card-b" style="padding-top:8px">${r.roots.length ? r.roots.map((x) => `<div class="root-card">
          <div class="fi">${icon("folder", "l")}</div>
          <div><div class="row"><b>${esc(x.name)}</b>${x.available ? `<span class="pill ok">可用</span>` : `<span class="pill off">暂时连不上</span>`}${(r.failed || []).includes(x.path) ? `<span class="pill off">定时更新</span>` : ""}</div>
            <div class="p selectable">${esc(x.path)}</div><div class="p">${fmtNum(x.files)} 个文件和文件夹 · ${fmtNum(x.content)} 个已读取内容</div></div>
          <div class="row"><button class="btn sm" data-open="${esc(x.path)}">${icon("open", "s")}打开</button><button class="btn sm danger" data-rm="${esc(x.path)}">移除</button></div></div>`).join("")
          : `<div class="empty"><div class="ill">${icon("folder")}</div><h3>还没有添加文件夹</h3><p>添加后会自动建立索引。</p></div>`}</div></div>
      <div class="card"><div class="card-h"><h3>最近变化</h3><span class="sub">${st.watching ? "实时监控中：新建、修改、改名、删除文件后几秒内自动更新" : st.realtime ? "实时监控将在索引完成后开启" : "实时监控已关闭（设置 → 常规）"}</span>
        <div class="r"><button class="btn sm" id="fd-force">${icon("refresh", "s")}全部重新读取</button></div></div>
        <div class="card-b feed" id="ix-feed"></div>
        <div class="card-b" style="padding-top:0"><div class="hint">平时不需要手动更新。另外每 ${esc(S.cfg ? S.cfg.auto_update_minutes : 30)} 分钟会全面检查一次，照顾网络盘和 U 盘这类无法实时监听的位置；U 盘拔出时，里面文件的记录会保留。
        “全部重新读取”会按当前的过滤和 OCR 设置把所有文件重读一遍，一般只在改了设置后才需要。</div></div></div>
    </div></div>`;
  $("#fd-add").onclick = addRoot;
  $$("[data-rm]", el).forEach((b) => (b.onclick = async () => {
    if (!(await confirmBox("移除文件夹", `不再索引“${esc(b.dataset.rm)}”？<br>只是从索引里移除，不会删除任何文件。`, "移除", "danger"))) return;
    await api("roots_remove", b.dataset.rm); await refreshState(); pageIndex();
  }));
  $$("[data-open]", el).forEach((b) => (b.onclick = () => api("open_any", b.dataset.open)));
  renderFeed();
  renderIndexLive();
  renderErrors().then(() => { if (opt.errors && $("#ix-err")) $("#ix-err").scrollIntoView({ behavior: calm() ? "auto" : "smooth", block: "start" }); });
  clearInterval(S.ixTimer);
  S.ixTimer = setInterval(() => { if (!document.hidden) renderIndexLive(); }, 1000);
  $("#fd-force").onclick = async () => {
    if (!(await confirmBox("重新读取全部内容", "将按当前的过滤和 OCR 设置重新读取所有文件（内容没变的文件，AI 整理结果会保留）。文件多时需要较长时间，可随时停止。", "开始"))) return;
    const x = await api("index_now", true, true); if (x.error) toast(x.error, "err"); refreshState(); renderIndexLive();
  };
}

// ---------- 读取失败的文件：索引里有多少列多少，按原因分类 ----------
async function renderErrors() {
  const r = await api("error_list", S.errReason || "");
  const box = $("#ix-err-b");
  if (!box || !r || r.error) return;
  if (S.errReason && !r.reasons.some(([k]) => k === S.errReason)) { S.errReason = ""; if (r.total) return renderErrors(); }
  $("#ix-err").hidden = !r.total;
  if (!r.total) return;
  $("#ix-err-n").textContent = `共 ${fmtNum(r.total)} 个`;
  $("#ix-why").innerHTML = [["", r.total]].concat(r.reasons).map(([k, n]) => `<button class="chip ${(S.errReason || "") === k ? "on" : ""}" data-why="${esc(k)}">${esc(k || "全部")} ${fmtNum(n)}</button>`).join("");
  $$("#ix-why .chip").forEach((b) => (b.onclick = () => { S.errReason = b.dataset.why; renderErrors(); }));
  let v = S.views.index;
  const made = !v || !box.contains(v.list);
  if (made) v = S.views.index = new ListView(box, {});
  box.style.height = Math.min(520, Math.max(r.rows.length > 2 ? 400 : 260, 30 + r.rows.length * 64)) + "px";
  v.setHead(r.rows.length < r.total && !S.errReason ? `显示最近的 ${fmtNum(r.rows.length)} 个` : "单击看详情，双击打开");
  v.setRows(r.rows, [], !made);
}

// ---------- 索引进度（“索引”页和左下角弹窗共用） ----------
function fmtDur(sec) {
  sec = Math.round(sec || 0);
  if (sec < 60) return sec + " 秒";
  if (sec < 3600) return Math.floor(sec / 60) + " 分 " + (sec % 60) + " 秒";
  return Math.floor(sec / 3600) + " 小时 " + Math.round((sec % 3600) / 60) + " 分";
}
const PHASES = [["scan", "扫描文件夹"], ["read", "读取内容"], ["tidy", "整理索引"]];
const JOB_NAMES = { index: "更新索引", ai: "AI 整理", export: "复制文件", storage: "整理索引存储" };

function fmtChars(n) {
  n = n || 0;
  if (n >= 1e8) return (n / 1e8).toFixed(1) + " 亿字";
  if (n >= 1e4) return (n / 1e4).toFixed(n >= 1e6 ? 0 : 1) + " 万字";
  return fmtNum(n) + " 字";
}

const SPEED_NAMES = { light: "省力", balanced: "均衡", fast: "全速" };

// 进度明细：还要读多少、读成了什么样、跳过了多少、读出多少字
function breakdownHtml(x) {
  const s = x.stats || {};
  const left = Math.max(0, (x.total || 0) - (x.done || 0));
  const tiles = [
    ["待读取", x.phase === "scan" ? "统计中" : fmtNum(left), "还没读的文件", ""],
    ["读出文字", fmtNum(s.text), "Word、Excel、PDF 等", ""],
    ["OCR 识别", fmtNum(s.ocr), "图片和扫描件", ""],
    ["跳过 OCR", fmtNum((s.ocr_skipped || 0) + (s.ocr_reused || 0)), s.ocr_reused ? `名称已说明 / ${fmtNum(s.ocr_reused)} 个重复图片` : "名称已说明内容", "muted"],
    ["只索引名称", fmtNum(s.name_only), "视频、压缩包等", "muted"],
    ["没变化", fmtNum(s.unchanged), "不用重新读", "muted"],
  ];
  const sp = x.speed || {};
  const slow = sp.now && sp.level && sp.now !== sp.level;
  return `<div class="ix-chars">本轮已读出 <b>${fmtChars(s.chars)}</b>
      <span class="muted small">· 速度：${SPEED_NAMES[sp.now] || "均衡"}${slow ? "（你正在用电脑或在用电池，已自动放慢）" : ""}${{ combo: " · 文字识别：组合（系统 + 内置）", system: " · 文字识别：系统自带" }[sp.engine] || ""}</span></div>
    <div class="ix-tiles">${tiles.map(([t, n, d, c]) => `<div class="ix-tile ${c}"><b>${n}</b><span>${t}</span><small>${d}</small></div>`).join("")}</div>`;
}

function statNums(x, full) {
  const s = x.stats || {};
  const items = [["新增", s.new, ""], ["更新", s.updated, ""], ["移除", s.removed, ""], ["读取失败", s.errors, "red"]];
  if (full) items.push(["没变化", s.unchanged, "muted"]);
  return `<div class="ix-nums">${items.map(([l, n, c]) => `<span class="${c}"><b>${fmtNum(n)}</b>${l}</span>`).join("")}</div>`;
}

function jobInfoHtml(j, full) {
  const stopBtn = `<button class="btn sm danger" data-job="stop">${icon("stop", "s")}停止</button>`;
  if (j.busy && j.job === "index" && j.index) {
    const x = j.index;
    const pi = Math.max(0, PHASES.findIndex(([k]) => k === x.phase));
    const steps = `<div class="ix-steps">${PHASES.map(([k, t], i) => `<span class="${i < pi ? "done" : i === pi ? "on" : ""}">${i < pi ? icon("check", "s") : `<i>${i + 1}</i>`}${t}</span>`).join("")}</div>`;
    let main;
    if (x.phase === "scan") {
      main = `<div class="ix-big"><b>${fmtNum(x.scanned)}</b> 个文件和文件夹已检查<span class="muted">（正在看有哪些新增或改动的）</span></div>
        <div class="bar indet"><i></i></div>
        ${x.root ? `<div class="ix-cur muted" title="${esc(x.root)}">正在扫描：${esc(x.root)}</div>` : ""}`;
    } else if (x.phase === "read") {
      const pct = x.total ? Math.floor((x.done / x.total) * 100) : 0;
      main = `<div class="ix-big"><b>${fmtNum(x.done)}</b> / ${fmtNum(x.total)} 个文件已读取<span class="pct">${pct}%</span></div>
        <div class="bar"><i style="width:${pct}%"></i></div>
        <div class="ix-meta">还剩 <b>${fmtNum(x.total - x.done)}</b> 个${x.eta != null ? ` · 预计还需 ${fmtDur(x.eta)}` : " · 正在估算剩余时间"}${x.rate ? ` · 每秒约 ${x.rate < 1 ? x.rate.toFixed(1) : Math.round(x.rate)} 个` : ""} · 已用 ${fmtDur(x.elapsed)}</div>`;
    } else {
      main = `<div class="ix-big">正在压缩整理索引，马上就好</div><div class="bar indet"><i></i></div>`;
    }
    const cur = (x.current || []).slice(0, full ? 8 : 3);
    const curHtml = x.phase === "read" ? `<div class="ix-sec">正在处理${x.current.length > 1 ? `（同时 ${x.current.length} 个）` : ""}</div>
      ${cur.length ? cur.map((c) => `<div class="ix-row" title="${esc(c.path)}"><span class="spin s"></span><span class="nm">${esc(c.name)}</span><span class="tag ${c.ocr ? "ocr" : ""}">${c.ocr ? "OCR 识别中" : "读取中"}</span><span class="muted t">${c.secs.toFixed(0)} 秒</span></div>`).join("") : `<div class="muted small">…</div>`}` : "";
    const recent = (x.recent || []).slice(0, full ? 30 : 4);
    const recHtml = recent.length ? `<div class="ix-sec">刚读完</div><div class="${full ? "ix-scroll" : ""}">${recent.map((c) => `<div class="ix-row" title="${esc(c.path)}">${c.method === "error" ? icon("alert", "s red") : icon("check", "s green")}<span class="nm">${esc(c.name)}</span>
      <span class="muted t">${c.method === "error" ? `<span class="red">${esc(c.note.slice(0, 30))}</span>` : `${esc(c.how)}${c.chars ? " · " + fmtNum(c.chars) + " 字" : ""}`}${c.secs != null ? " · " + c.secs + " 秒" : ""}</span></div>`).join("")}</div>` : "";
    return `${steps}${main}${breakdownHtml(x)}${statNums(x, full)}${curHtml}${recHtml}
      <div class="row" style="margin-top:12px">${x.stopping ? `<span class="muted small">正在停止，等手上的文件读完…</span>` : `<span class="muted small">可以随时停止，下次会从中断处继续。</span>`}<span class="spacer"></span>${x.stopping ? "" : stopBtn}${full ? "" : `<button class="btn sm" data-job="page">查看详情</button>`}</div>`;
  }
  if (j.busy) {
    const p = j.progress || {};
    const pct = p.total ? Math.floor((p.done / p.total) * 100) : 0;
    return `<div class="ix-big">${esc(JOB_NAMES[j.job] || "处理中")}${p.total ? `<span class="pct">${p.done} / ${p.total}</span>` : ""}</div>
      <div class="bar ${p.total ? "" : "indet"}"><i style="width:${pct}%"></i></div>
      <div class="ix-cur" title="${esc(p.text)}">${esc(p.text || "准备中…")}</div>
      <div class="row" style="margin-top:12px"><span class="muted small">已用 ${fmtDur(j.elapsed)}</span><span class="spacer"></span>${stopBtn}</div>`;
  }
  const last = j.last;
  const st = S.st, s = st.stats || {};
  let html = `<div class="ix-idle"><span class="okc">${icon("ok")}</span><div><div class="ix-big" style="margin:0">${st.first_run ? "还没有添加文件夹" : "索引是最新的"}</div>
    <div class="muted small">${fmtNum((s.n || 0) - (s.dirs || 0))} 个文件 · ${fmtNum(s.content)} 个可搜内容${j.last_time ? ` · 上次全面检查 ${esc(j.last_time)}` : ""}${j.watching ? " · 实时监控中" : ""}</div></div></div>`;
  if (last) {
    const ls = last.stats || {};
    const sk = last.skipped || {};
    const skTotal = (sk.exclude_dir || 0) + (sk.hidden_dir || 0) + (sk.hidden_file || 0) + (sk.symlink || 0) + (sk.temp_file || 0);
    const skLine = full && skTotal ? `<div class="muted small" style="margin-top:6px">按规则跳过：排除目录 ${fmtNum(sk.exclude_dir || 0)} 个 · 隐藏目录 ${fmtNum(sk.hidden_dir || 0)} 个 · 隐藏/系统文件 ${fmtNum(sk.hidden_file || 0)} 个 · 临时文件 ${fmtNum(sk.temp_file || 0)} 个 · 符号链接 ${fmtNum(sk.symlink || 0)} 个${(sk.samples || []).length ? `（示例：${esc(sk.samples.slice(0, 6).join("、"))}）` : ""}</div>` : "";
    html += `<div class="ix-sec">上次更新${last.phase === "stopped" ? "（中途停止）" : ""}：用时 ${fmtDur(last.elapsed)}${last.total ? `，读取了 ${fmtNum(last.done)} 个文件、${fmtChars(ls.chars)}` : ""}${ls.ocr_skipped ? `，${fmtNum(ls.ocr_skipped)} 个因名称已说明内容跳过 OCR` : ""}</div>${statNums(last, full)}${skLine}`;
    if (full && (last.recent || []).length) html += `<div class="ix-sec">上次读取的文件${last.done > last.recent.length ? `（最后 ${last.recent.length} 个）` : ""}</div><div class="ix-scroll">${last.recent.map((c) => `<div class="ix-row" title="${esc(c.path)}">${c.method === "error" ? icon("alert", "s red") : icon("check", "s green")}<span class="nm">${esc(c.name)}</span><span class="muted t">${esc(c.time || "")} · ${esc(c.method === "error" ? c.note : c.how)}</span></div>`).join("")}</div>`;
  }
  if (!full && (j.activity || []).length) {
    const a = j.activity[0];
    html += `<div class="ix-sec">最近变化 ${esc(a.time)}</div><div class="muted small ix-cur">${esc((a.paths || []).join("、"))}</div>`;
  }
  html += `<div class="row" style="margin-top:12px"><span class="spacer"></span>${st.first_run ? `<button class="btn sm primary" data-job="add">添加文件夹</button>` : `<button class="btn sm" data-job="now">${icon("refresh", "s")}立即更新</button>`}${full ? "" : `<button class="btn sm" data-job="page">查看详情</button>`}</div>`;
  return html;
}

function bindJob(box) {
  $$("[data-job]", box).forEach((b) => (b.onclick = async (e) => {
    e.stopPropagation();
    const a = b.dataset.job;
    if (a === "stop") { await api("stop_job"); b.disabled = true; }
    else if (a === "now") { const x = await api("index_now", false, true); if (x.error) toast(x.error, "err"); await refreshState(); }
    else if (a === "add") addRoot();
    else if (a === "page") { hidePop(true); go("index"); }
    refreshJobViews();
  }));
}

async function renderIndexLive() {
  const box = $("#ix-live");
  if (!box || S.page !== "index") return;
  const j = await api("job_info");
  if (!j || j.error || !$("#ix-live")) return;
  morph(box, jobInfoHtml(j, true));
  const bad = j.index ? j.index.stats.errors : 0;
  if (bad && bad !== S.lastBad && Date.now() - (S.badAt || 0) > 5000) { S.lastBad = bad; S.badAt = Date.now(); renderErrors(); }
  $("#ix-sub").textContent = j.busy ? (JOB_NAMES[j.job] || "处理中") + "中" : "";
  bindJob(box);
}

function refreshJobViews() {
  if (S.page === "index") renderIndexLive();
  if (!$("#status-pop").hidden) renderPop();
}

// ---------- 左下角：鼠标移上去 / 点一下，弹出进度 ----------
async function renderPop() {
  const pop = $("#status-pop");
  const j = await api("job_info");
  if (!j || j.error || pop.hidden) return;
  morph(pop, `<div class="pop-h">${j.busy ? (JOB_NAMES[j.job] || "处理中") : "索引状态"}</div>` + jobInfoHtml(j, false));
  bindJob(pop);
}
function showPop() {
  const pop = $("#status-pop");
  clearTimeout(S.popHide);
  if (!pop.hidden) return;
  pop.hidden = false;
  renderPop();
  S.popTimer = setInterval(() => { if (!document.hidden) renderPop(); }, 1000);
}
function hidePop(now) {
  clearTimeout(S.popHide);
  const f = () => { $("#status-pop").hidden = true; clearInterval(S.popTimer); S.popTimer = null; };
  if (now) f(); else S.popHide = setTimeout(f, 250);
}
function bindStatusCard() {
  const card = $("#status-card"), pop = $("#status-pop");
  card.addEventListener("mouseenter", showPop);
  card.addEventListener("mouseleave", () => hidePop());
  pop.addEventListener("mouseenter", () => clearTimeout(S.popHide));
  pop.addEventListener("mouseleave", () => hidePop());
  card.addEventListener("click", (e) => { if (e.target.closest("button")) return; hidePop(true); go("index"); });
}

// ================= 设置 =================
const GENERAL = [
  ["auto_check_update", "bool", "自动检查新版本", "每天最多到 GitHub 和 Gitee 看一次，有新版本时提醒你；只看不装，装不装由你决定"],
  ["run_in_background", "bool", "关闭窗口后在后台继续运行", "实时监控不中断。Windows 点任务栏右下角的觅文图标、Mac 点程序坞图标就能打开；要彻底退出，Windows 右键托盘图标选“退出觅文”，Mac 按 ⌘Q"],
  ["realtime_watch", "bool", "实时监控文件变化", "新建、修改、删除、改名后几秒内自动更新索引"],
  ["ocr_enabled", "bool", "识别图片和扫描件里的文字（本机 OCR）", "完全在本机进行，不联网"],
  ["old_office_enabled", "bool", "读取旧版 .doc / .wps", "直接解析，不需要装 Word；个别特殊文件再借助本机 Word / WPS 或系统工具"],
  ["index_all_names", "bool", "索引所有文件的名称", "关闭后只索引能读取内容的文件"],
  ["auto_update_minutes", "int", "定时全面检查（分钟）", "0 表示关闭。网络盘、U 盘靠它更新"],
  ["low_conf", "float", "OCR 把握低于多少标记“需复核”", "0～1，默认 0.85"],
  ["max_ocr_pages", "int", "扫描版 PDF 最多识别页数", ""],
  ["read_workers", "int", "同时读取 / 识别的文件数", "0 表示按上面的“CPU 占用”自动决定，一般不用改"],
  ["max_file_mb", "int", "超过多少 MB 只索引文件名", ""],
  ["display_limit", "int", "搜索结果最多显示条数", "总数照常统计"],
];

async function pageSettings(opt = {}) {
  if (opt.tab) S.settingsTab = opt.tab;
  if (!S.cfg || !S.dirty) {
    const r = await api("settings_get");
    S.cfg = r.settings; S.cfgMeta = r; S.dirty = false;
  } else {
    S.cfgMeta.usage = (await api("usage_summary")) || {};
  }
  const el = $("#page-settings");
  const tabs = [["general", "常规"], ["filter", "过滤"], ["ai", "AI 模型"], ["limit", "限额与用量"], ["agent", "AI 助手"]];
  el.innerHTML = `<div class="page-head"><h1>设置</h1></div>
    <div class="tabs">${tabs.map(([k, t]) => `<button data-tab="${k}" class="${S.settingsTab === k ? "on" : ""}">${t}</button>`).join("")}</div>
    <div class="page-body" id="set-body"></div>
    <div class="savebar ${S.dirty ? "is-dirty" : ""}" id="savebar"><span class="dirty">● 有未保存的修改</span><span class="spacer"></span>
      <button class="btn" id="set-reset">放弃修改</button><button class="btn primary" id="set-save">保存设置</button></div>`;
  $$(".tabs button", el).forEach((b) => (b.onclick = () => { S.settingsTab = b.dataset.tab; pageSettings().then(() => $("#set-body").classList.add("swap-in")); }));
  $("#set-save").onclick = saveSettings;
  $("#set-reset").onclick = () => { S.dirty = false; S.cfg = null; pageSettings(); };
  const body = $("#set-body");
  ({ general: setGeneral, filter: setFilter, ai: setAI, limit: setLimit, agent: setAgent })[S.settingsTab](body);
  bindFields(body);
}

function markDirty() { S.dirty = true; const b = $("#savebar"); if (b) b.classList.add("is-dirty"); }

function fieldHtml([k, typ, label, hint], obj = S.cfg) {
  const v = obj[k];
  if (typ === "bool") return `<label class="switch"><input type="checkbox" data-k="${k}" data-t="bool" ${v ? "checked" : ""}><span class="tg"></span><span class="lb"><b>${esc(label)}</b>${hint ? `<small>${esc(hint)}</small>` : ""}</span></label>`;
  return `<label class="field"><span>${esc(label)}</span><input class="input ${typ !== "str" ? "num" : ""}" data-k="${k}" data-t="${typ}" value="${esc(v ?? "")}">${hint ? `<small>${esc(hint)}</small>` : ""}</label>`;
}

function bindFields(root, obj = S.cfg) {
  $$("[data-k]", root).forEach((inp) => {
    const ev = inp.type === "checkbox" || inp.tagName === "SELECT" ? "change" : "input";
    inp.addEventListener(ev, () => {
      const t = inp.dataset.t;
      let v = t === "bool" ? inp.checked : inp.value;
      if (t === "int") v = parseInt(v || "0", 10) || 0;
      if (t === "float") v = parseFloat(v || "0") || 0;
      if (t === "lines") v = inp.value.split(/\n|;/).map((x) => x.trim()).filter(Boolean);
      const path = inp.dataset.k.split(".");
      let o = obj;
      while (path.length > 1) o = o[path.shift()];
      o[path[0]] = v;
      markDirty();
    });
  });
}

const CPU_LEVELS = [
  ["light", "省力", "整个觅文平均只占约 8% 的 CPU。电脑配置低、或者边建索引边干活时选它，最慢"],
  ["balanced", "均衡（推荐）", "平均最多占约 20% 的 CPU，平时基本感觉不到"],
  ["fast", "全速", "不限速，只留 1 个核心给别的程序。适合下班后让它一口气建完"],
];

function setGeneral(body) {
  body.innerHTML = `<div class="stack" style="max-width:760px">
    <div class="card" id="updCard"><div class="card-h"><h3>${icon("globe", "s")} 版本与更新</h3></div><div class="card-b"><span class="muted small">正在读取…</span></div></div>
    <div class="card"><div class="card-h"><h3>建索引时占用多少 CPU</h3></div><div class="card-b">
      <div class="cpu-opts">${CPU_LEVELS.map(([k, t, d]) => `<label class="cpu-opt ${(S.cfg.cpu_level || "balanced") === k ? "on" : ""}">
        <input type="radio" name="cpu_level" value="${k}" ${(S.cfg.cpu_level || "balanced") === k ? "checked" : ""}><b>${t}</b><small>${d}</small></label>`).join("")}</div>
      <small class="muted" style="display:block;margin-top:8px">建索引时觅文会自动降低自己的优先级，你在用其他软件时先让给它们。搜索不受影响，永远是全速。</small>
      <div style="margin-top:10px">${fieldHtml(["smart_speed", "bool", "智能调速", "你正在用键盘鼠标（最近 2 分钟内），或笔记本在用电池时，自动按“省力”跑；你离开电脑后再提速"])}</div>
    </div></div>
    <div class="card" id="hkCard" hidden></div>
    <div class="card" id="autoStartCard" hidden></div>
    <div class="card"><div class="card-h"><h3>图片和扫描件的文字识别（OCR）</h3></div><div class="card-b">
      <div id="compBox"></div>
      <label class="radio-line"><input type="radio" name="ocr_mode" value="smart" ${(S.cfg.ocr_mode || "smart") === "smart" ? "checked" : ""}>
        <span><b>智能（推荐）</b><small>文件名或所在文件夹已经说明了内容的图片和扫描件不做 OCR，例如“2024秋季运动会/IMG_3307.jpg”“张三身份证.jpg”，按名称就能搜到。大大减少 OCR 的时间和 CPU。相机、微信、截图自动起的名字（IMG_、微信图片_、Screenshot…）照常识别</small></span></label>
      <label class="radio-line"><input type="radio" name="ocr_mode" value="all" ${S.cfg.ocr_mode === "all" ? "checked" : ""}>
        <span><b>全部识别</b><small>所有图片和扫描件都做 OCR，图片里的每个字都能搜到，但慢得多。从“智能”改成这个后，以前跳过的会自动补做</small></span></label>
      <small class="muted" style="display:block;margin-top:6px">有文字的 PDF（不是扫描件）直接读取文字，从来不做 OCR。</small>
      ${ocrEngineHtml()}
    </div></div>
    <div class="card" id="storageCard"><div class="card-h"><h3>索引存储</h3></div><div class="card-b"><span class="muted small">正在读取…</span></div></div>
    <div class="card"><div class="card-h"><h3>索引与识别</h3></div><div class="card-b">${GENERAL.filter((f) => f[1] === "bool").map((f) => fieldHtml(f)).join("")}</div></div>
    <div class="card"><div class="card-h"><h3>数值</h3></div><div class="card-b grid2">${GENERAL.filter((f) => f[1] !== "bool").map((f) => fieldHtml(f)).join("")}</div></div>
    <div class="card"><div class="card-h"><h3>${icon("note", "s")} 遇到问题</h3></div><div class="card-b">
      <div class="row" style="gap:8px;flex-wrap:wrap"><button class="btn" id="diagExport">${icon("note", "s")} 导出问题报告</button><button class="btn ghost" id="diagLogs">${icon("folder", "s")} 打开日志文件夹</button></div>
      <small class="muted" style="display:block;margin-top:8px">问题报告是一个压缩包，里面有程序日志、电脑基本情况和设置（API Key 等密钥已去掉），会放在桌面上。可能包含你索引的文件夹路径和出错的文件名，但没有文件内容和搜索记录。发给帮你排查问题的人即可。</small>
    </div></div></div>`;
  $("#diagExport").onclick = async () => {
    const r = await api("export_report");
    if (r.error) return toast(r.error, "err", 5000);
    toast("问题报告已放到：" + r.path, "ok", 6000);
    api("open_any", r.path.replace(/[\\/][^\\/]+$/, ""));
  };
  $("#diagLogs").onclick = () => api("open_logs");
  $$('input[name="ocr_mode"]', body).forEach((r) => (r.onchange = () => { S.cfg.ocr_mode = r.value; markDirty(); }));
  $$('input[name="ocr_engine"]', body).forEach((r) => (r.onchange = () => { S.cfg.ocr_engine = r.value; markDirty(); }));
  $$('input[name="cpu_level"]', body).forEach((r) => (r.onchange = () => {
    S.cfg.cpu_level = r.value;
    $$(".cpu-opt", body).forEach((l) => l.classList.toggle("on", l.contains(r)));
    markDirty();
  }));
  renderStorage();
  renderUpdate();
  renderComponents();
  renderHotkey();
  renderAutostart();
}

async function renderAutostart() {
  const card = $("#autoStartCard");
  if (!card) return;
  const info = await api("autostart_info");
  if (!info || !info.supported) { card.hidden = true; return; }
  card.hidden = false;
  card.innerHTML = `<div class="card-h"><h3>开机自动启动</h3></div><div class="card-b">
    <label class="switch"><input type="checkbox" id="as-toggle" ${info.enabled ? "checked" : ""}><span class="tg"></span>
    <span class="lb">开机后自动在后台启动觅文（按全局快捷键秒开，不弹出窗口打扰）</span></label>
    <div class="hint">只影响当前用户；Windows 写入用户启动项，Mac 写入 LaunchAgents，Linux 写入 ~/.config/autostart。</div>
  </div>`;
  $("#as-toggle").onchange = async (e) => {
    const r = await api("autostart_set", e.target.checked);
    if (r && r.error) { toast(r.error, "err", 5000); e.target.checked = !e.target.checked; return; }
    toast(r.enabled ? "已开启开机自启" : "已关闭开机自启", "ok");
  };
}

// ---------- 全局快捷键（Windows） ----------
async function renderHotkey(msg = "") {
  const r = await api("hotkey_info"), card = $("#hkCard");
  if (!card || !r.supported) return;
  card.hidden = false;
  const err = msg || r.error;
  card.innerHTML = `<div class="card-h"><h3>全局快捷键</h3></div><div class="card-b">
    <div class="row" style="gap:8px;flex-wrap:wrap"><input class="input" id="hkInput" readonly style="width:200px" value="${esc(r.value)}" placeholder="没有设置" aria-label="全局快捷键">
      <button class="btn" id="hkReset">恢复默认</button><button class="btn ghost" id="hkOff">不用快捷键</button></div>
    ${err ? `<div class="notice warn" style="margin-top:10px">${icon("alert", "s")}<div>${esc(err)}</div></div>` : ""}
    <small class="muted" style="display:block;margin-top:8px">在任何软件里按一下就叫出觅文，光标直接在搜索框里；再按一下收起来。要换的话，点输入框后直接按新的组合键，马上生效。</small></div>`;
  const set = async (v) => {
    const x = await api("hotkey_set", v);
    if (!x.error) toast(x.value ? "全局快捷键已改为 " + x.value : "已关闭全局快捷键", "ok");
    renderHotkey(x.error || "");
  };
  const inp = $("#hkInput");
  inp.onfocus = () => { inp.value = "请按新的组合键…"; };
  inp.onblur = () => { inp.value = r.value; };
  inp.onkeydown = (e) => {
    if (e.key === "Tab") return;
    e.preventDefault(); e.stopPropagation();
    if (e.key === "Escape") return inp.blur();
    const k = /^Key([A-Z])$/.exec(e.code) || /^Digit([0-9])$/.exec(e.code) || /^(F[0-9]+|Space)$/.exec(e.code);
    if (!k) return;                                   // 还只按着 Ctrl、Alt 等
    set([e.ctrlKey && "Ctrl", e.altKey && "Alt", e.shiftKey && "Shift", e.metaKey && "Win", k[1]].filter(Boolean).join("+"));
  };
  $("#hkReset").onclick = () => set(r.default);
  $("#hkOff").onclick = () => set("");
}

// ---------- 文字识别组件（在线安装版：安装时没下载成的，在这里补） ----------
async function renderComponents() {
  clearTimeout(S.compTimer);
  const box = $("#compBox");
  if (!box) return;
  const c = await api("components_info");
  if (!c || !c.managed || c.ready) { box.innerHTML = ""; return; }
  if (c.state === "downloading") {
    const pct = c.total ? Math.floor((c.done / c.total) * 100) : 0;
    box.innerHTML = `<div class="notice" style="margin-bottom:10px"><div style="flex:1"><b>${esc(c.text)}</b> ${c.total ? `<span class="muted small">${fmtMB(c.done)} / ${fmtMB(c.total)}</span>` : ""}
      <div class="bar" style="margin:8px 0"><i style="width:${pct}%"></i></div>
      <button class="btn sm" id="compStop">取消</button> <span class="muted small">可以继续用觅文</span></div></div>`;
    $("#compStop").onclick = async () => { await api("components_cancel"); setTimeout(renderComponents, 600); };
    S.compTimer = setTimeout(renderComponents, 700);
    return;
  }
  box.innerHTML = `<div class="notice warn" style="margin-bottom:10px">${icon("alert", "s")}<div><b>文字识别组件还没下载</b>，图片和扫描件暂时只能按文件名搜到，其他功能不受影响。
    <div class="muted small" style="margin:4px 0 8px">缺少：${esc(c.missing.join("、"))}，共 ${fmtMB(c.bytes)}。自动选用最快的下载源（清华、阿里云镜像或 Python 官方源），下载后会核对校验值。下好后自动补做识别。</div>
    ${c.error ? `<div class="small" style="color:var(--red);margin-bottom:8px">${esc(c.error)}</div>` : ""}
    <button class="btn primary sm" id="compGet">${c.error ? "重新下载" : "现在下载"}</button></div></div>`;
  $("#compGet").onclick = async () => { const r = await api("components_download"); if (r.error) toast(r.error, "err", 5000); renderComponents(); };
}

// ---------- 识别引擎：组合 / 只用系统 / 只用内置 ----------
const OCR_ENGINES = [
  ["auto", "组合识别（推荐）", "系统自带的先认，又快又省 CPU；没把握的那几行再用内置 OCR 认一遍，取更好的。速度接近系统自带，准确度不低于内置 OCR"],
  ["system", "只用系统自带", "最快、最省 CPU。很模糊、很小的字可能认不出来或认错"],
  ["builtin", "只用内置 OCR", "觅文自带的识别（RapidOCR），中文准确度好，但最费 CPU、最慢"],
];

function ocrEngineHtml() {
  const so = S.st.sysocr || {};
  const sysName = so.name === "vision" ? "Mac 的“实况文本”识别（Vision）" : so.name === "windows" ? "Windows 自带的文字识别" : "系统自带的文字识别";
  const cur = S.cfg.ocr_engine || "auto";
  const head = `<div class="small" style="margin:12px 0 4px"><b>识别引擎</b></div>`;
  if (!so.ok) {
    const how = S.st.platform === "win" ? `<br>安装方法：Windows 设置 → 时间和语言 → 语言和区域 → 中文（简体）右边的“…” → 语言选项 → 找到“光学字符识别”点“下载”（Windows 10 在“语言”→ 中文 → 选项里）。装好后重新打开觅文，就可以选组合识别了。` : "";
    return `${head}<small class="muted" style="display:block">现在只能用内置 OCR：${esc(so.why || "系统自带的文字识别不可用")}。${how}</small>`;
  }
  return `${head}<small class="muted" style="display:block;margin-bottom:4px">系统自带：${sysName}</small>
    ${OCR_ENGINES.map(([k, t, d]) => `<label class="radio-line"><input type="radio" name="ocr_engine" value="${k}" ${cur === k ? "checked" : ""}><span><b>${t}</b><small>${d}</small></span></label>`).join("")}`;
}

// ---------- 在线更新 ----------
function fmtMB(n) { return (n / 1048576).toFixed(n > 100 * 1048576 ? 0 : 1) + " MB"; }

async function renderUpdate(fresh = false) {
  const box = $("#updCard .card-b");
  if (!box) return;
  const u = await api("update_info");
  S.upd = u;
  const info = u.info;
  let main;
  if (u.state === "downloading") {
    const pct = u.total ? Math.floor((u.done / u.total) * 100) : 0;
    main = `<div><b>正在下载 ${esc(info.latest)}</b> <span class="muted small">${fmtMB(u.done)} / ${fmtMB(u.total)}</span></div>
      <div class="bar" style="margin:8px 0"><i style="width:${pct}%"></i></div>
      <div class="row" style="gap:8px"><button class="btn" id="updCancel">取消</button><span class="muted small">可以继续用觅文，下载好了会提醒你</span></div>`;
  } else if (u.state === "ready") {
    main = `<div><b>${esc(info.latest)} 已下载好</b>，安装包已通过校验。</div>
      <div class="row" style="gap:8px;margin-top:10px"><button class="btn primary" id="updInstall">立即安装并重启</button></div>
      <small class="muted" style="display:block;margin-top:6px">觅文会先退出，安装完成后自动打开新版本。索引和设置都会保留。</small>`;
  } else if (info && info.newer) {
    const a = info.asset;
    main = `<div><b>发现新版本 ${esc(info.latest)}</b> <span class="muted small">${esc(info.published)} 发布${a && a.size ? " · " + fmtMB(a.size) : ""}</span></div>
      <div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">
        ${u.can_install && a ? `<button class="btn primary" id="updGet">下载并安装</button>` : ""}
        <button class="btn${u.can_install && a ? "" : " primary"}" id="updPage">打开下载页</button>
        <button class="btn ghost" id="updNotes">看看更新了什么</button></div>
      ${u.can_install ? "" : `<small class="muted" style="display:block;margin-top:6px">从源码运行时不能自动安装，请到下载页下载。</small>`}`;
  } else if (info) {
    main = `<div>✅ 已是最新版本 <span class="muted small">（${esc((info.sources || ["GitHub"]).join("、"))} 上最新的是 ${esc(info.latest)}）</span></div>
      <div class="row" style="gap:8px;margin-top:10px"><button class="btn" id="updCheck">再检查一次</button></div>`;
  } else {
    main = `<div class="row" style="gap:8px"><button class="btn" id="updCheck">${icon("globe", "s")} 检查更新</button></div>`;
  }
  box.innerHTML = `<div class="muted small" style="margin-bottom:8px">当前版本：<b>v${esc(u.current)}</b></div>${main}
    ${u.error ? `<div class="small" style="color:var(--red);margin-top:8px">${esc(u.error)}</div>` : ""}
    <div style="margin-top:14px;padding-top:12px;border-top:1px dashed var(--line)">
      <div class="row wrap" style="gap:8px;align-items:center">
        <b class="small">手动选择版本与下载源</b>
        <select class="input sm" id="updSrc" style="width:auto">
          <option value="auto">来源：GitHub + Gitee</option>
          <option value="github">来源：仅 GitHub</option>
          <option value="gitee">来源：仅 Gitee</option>
        </select>
        <button class="btn sm" id="updLoadList">拉取版本列表</button>
      </div>
      <div id="updCustom" style="margin-top:8px"></div>
    </div>
    <small class="muted" style="display:block;margin-top:8px">只连接 GitHub 和 Gitee 查看觅文的正式版本，默认自动从更快的一边下载，也可手动指定来源、版本、安装包和连接方式；下载的安装包会核对校验值，对不上不会安装。</small>`;
  const on = (id, f) => { const b = $("#" + id); if (b) b.onclick = f; };
  on("updCheck", async (ev) => {
    ev.target.disabled = true; ev.target.innerHTML = `<span class="spin s"></span> 正在检查…`;
    const r = await api("update_check");
    if (r && !r.error && !r.newer) toast("已是最新版本", "ok");
    renderUpdate();
  });
  on("updGet", async () => { const r = await api("update_download"); if (r.error) toast(r.error, "err", 5000); renderUpdate(); });
  on("updCancel", async () => { await api("update_cancel"); setTimeout(renderUpdate, 600); });
  on("updPage", () => api("update_open_page"));
  on("updNotes", showUpdateNotes);
  on("updInstall", installUpdate);
  if (S.updList && S.updList.src) $("#updSrc").value = S.updList.src;
  const drawCustom = () => {
    const c = $("#updCustom");
    if (!c || !S.updList || !S.updList.rels) return;
    const rels = S.updList.rels;
    if (!rels.length) { c.innerHTML = `<div class="muted small">没有拉取到可用版本。</div>`; return; }
    c.innerHTML = `<div class="row wrap" style="gap:8px;align-items:center">
      <select class="input sm" id="updVer" style="width:auto"></select>
      <select class="input sm" id="updAsset" style="width:auto;max-width:300px"></select>
      <select class="input sm" id="updMode" style="width:auto">
        <option value="auto">连接：自动选最快</option>
        <option value="github">连接：直连 GitHub</option>
        <option value="gitee">连接：直连 Gitee</option>
        <option value="browser">连接：浏览器下载</option>
      </select>
      <button class="btn primary sm" id="updCustomGet">下载此版本</button>
      <button class="btn sm ghost" id="updCustomPage">打开发布页</button>
    </div><div id="updCustomHint" class="muted small" style="margin-top:6px"></div>`;
    const verSel = $("#updVer"), assetSel = $("#updAsset"), modeSel = $("#updMode"), hint = $("#updCustomHint");
    verSel.innerHTML = rels.map((r, i) => `<option value="${esc(r.tag)}">${esc(r.tag)}${i === 0 ? "（最新）" : ""} · ${esc(r.published)} · ${esc(r.sources.join("/"))}</option>`).join("");
    const fillAssets = () => {
      const rel = rels.find((r) => r.tag === verSel.value) || rels[0];
      assetSel.innerHTML = rel.assets.length
        ? rel.assets.map((a) => {
            const label = a.name.includes("Online-Setup") ? "（在线版）" : a.name.includes("Windows-Setup") ? "（完整版）"
              : a.name.includes("AppleSilicon") ? "（Mac Apple 芯片）" : a.name.includes("Intel") ? "（Mac Intel）" : "";
            const avail = (a.urls || []).map((x) => x[0]).join("/");
            return `<option value="${esc(a.name)}" ${a.name === rel.recommended ? "selected" : ""}>${esc(a.name)}${label}${a.size ? " · " + fmtMB(a.size) : ""}${avail ? " [" + esc(avail) + "]" : ""}</option>`;
          }).join("")
        : `<option value="">（此版本没有安装包）</option>`;
      const a = rel.assets.find((x) => x.name === assetSel.value);
      hint.textContent = a ? `可选连接：${(a.urls || []).map((x) => x[0]).join(" / ")}${a.sha256 ? " · 含 SHA-256 校验" : " · 无校验值"}` : "";
      $("#updCustomGet").disabled = !a || u.state === "downloading";
    };
    verSel.onchange = fillAssets;
    assetSel.onchange = fillAssets;
    modeSel.onchange = () => {
      $("#updCustomGet").textContent = modeSel.value === "browser" ? "浏览器下载" : "下载此版本";
    };
    fillAssets();
    $("#updCustomGet").onclick = async () => {
      const src = $("#updSrc").value;
      const res = await api("update_download_custom", verSel.value, assetSel.value, src, modeSel.value);
      if (res && res.error) return toast(res.error, "err", 5000);
      if (res && res.browser) return toast("已在浏览器中打开下载链接", "ok");
      renderUpdate();
    };
    $("#updCustomPage").onclick = () => {
      const rel = rels.find((r) => r.tag === verSel.value) || rels[0];
      if (rel && rel.page) api("update_open_url", rel.page);
    };
  };
  on("updLoadList", async (ev) => {
    const src = $("#updSrc").value;
    ev.target.disabled = true; ev.target.innerHTML = `<span class="spin s"></span> 正在拉取…`;
    const r = await api("update_releases", src);
    ev.target.disabled = false; ev.target.textContent = "拉取版本列表";
    if (!r || r.error) return toast((r && r.error) || "拉取失败", "err", 5000);
    S.updList = { src, rels: r.releases };
    drawCustom();
  });
  drawCustom();
  clearTimeout(S.updTimer);
  if (u.state === "downloading") S.updTimer = setTimeout(renderUpdate, 700);
  renderUpdBadge();
}

// 更新说明是 Markdown：只认标题、列表、粗体和代码，其余按普通文字显示（先转义，不会执行任何 HTML）
function miniMd(text) {
  const inline = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
  const out = [];
  let list = 0;
  for (const raw of text.split("\n")) {
    const line = raw.replace(/\s+$/, "");
    const m = line.match(/^(\s*)[-*] (.*)$/);
    if (m) {
      const depth = m[1].length >= 2 ? 2 : 1;
      while (list < depth) { out.push("<ul>"); list++; }
      while (list > depth) { out.push("</ul>"); list--; }
      out.push(`<li>${inline(m[2])}</li>`);
      continue;
    }
    while (list) { out.push("</ul>"); list--; }
    const h = line.match(/^(#{1,4}) (.*)$/);
    if (h) out.push(`<div class="md-h${h[1].length > 2 ? " s" : ""}">${inline(h[2])}</div>`);
    else if (line.trim()) out.push(`<p>${inline(line)}</p>`);
  }
  while (list) { out.push("</ul>"); list--; }
  return out.join("");
}

function showUpdateNotes() {
  const info = S.upd && S.upd.info;
  if (!info) return;
  const notes = (info.notes || "").split(/\n---\n|\n## ⬇️/)[0].replace(/\r/g, "");
  modal({ title: info.name || info.latest, wide: true, body: `<div class="upd-notes">${miniMd(notes)}</div>`,
    buttons: [{ text: "关闭", value: 0 }, { text: "去设置里更新", cls: "primary", value: 1 }] })
    .then((v) => { if (v === 1) pageSettingsGeneral(); });
}

function pageSettingsGeneral() { go("settings"); S.settingsTab = "general"; pageSettings({ tab: "general" }); }

async function installUpdate() {
  const ok = await modal({ title: "安装新版本", body: "觅文会先退出，然后安装新版本，装好后自动打开。<br>正在进行的索引会在下次打开时继续。",
    buttons: [{ text: "稍后", value: 0 }, { text: "立即安装", cls: "primary", value: 1 }] });
  if (ok !== 1) return;
  const r = await api("update_install");
  if (r.error) return toast(r.error, "err", 6000);
  if (r.how === "manual") toast("已打开安装包：请把觅文拖进“应用程序”替换旧版本", "ok", 8000);
  else toast("正在退出并安装新版本…", "ok", 6000);
}

function renderUpdBadge() {
  const u = S.upd, nav = $('.nav [data-page="settings"]');
  if (!nav) return;
  let b = $(".upd-dot", nav);
  const has = u && (u.state === "ready" || (u.info && u.info.newer));
  if (has && !b) { b = document.createElement("span"); b.className = "upd-dot"; b.title = "有新版本"; nav.appendChild(b); }
  if (!has && b) b.remove();
}

async function renderStorage() {
  const box = $("#storageCard .card-b");
  if (!box) return;
  const s = await api("index_storage");
  box.innerHTML = `
    ${s.warning ? `<div class="small" style="color:var(--red);margin-bottom:8px">${esc(s.warning)}</div>` : ""}
    <div class="grid2">
      <div><div class="muted small">占用空间</div><div style="font-size:20px;font-weight:600">${esc(s.size_h)}</div>
        <div class="muted small">${fmtNum(s.files)} 个文件和文件夹${s.free > 4 << 20 ? "，其中 " + esc(s.free_h) + " 可回收" : ""}</div></div>
      <div><div class="muted small">存放位置${s.default ? "（默认）" : ""}</div><div class="selectable small" style="word-break:break-all">${esc(s.dir)}</div></div>
    </div>
    <div class="row" style="gap:8px;margin-top:12px;flex-wrap:wrap">
      <button class="btn" id="stCompact">压缩整理</button>
      <button class="btn" id="stMove">搬到其他位置…</button>
      ${s.default ? "" : `<button class="btn" id="stBack">搬回默认位置</button>`}
      <button class="btn ghost" id="stOpen">打开所在文件夹</button>
    </div>
    <small class="muted" style="display:block;margin-top:8px">文字压缩保存、只存一份；大约每 10 万个只有名称的文件占 35MB，有文字的文件约为文字量的 1.2 倍。
      文件很多时可以把索引搬到空间大的磁盘。只搬索引，原始文件不受影响。</small>`;
  $("#stCompact").onclick = async () => {
    const r = await api("index_compact");
    if (r.error) return toast(r.error, "err");
    toast("正在压缩整理…");
  };
  const move = async (dir) => {
    const r = await api("index_move", dir);
    if (r.error) return toast(r.error, "err", 5000);
    toast("索引已搬到：" + r.dir, "ok", 4000);
    renderStorage();
  };
  $("#stMove").onclick = async () => {
    const r = await api("pick_folder");
    if (r.path) move(r.path);
  };
  if ($("#stBack")) $("#stBack").onclick = () => move("");
  $("#stOpen").onclick = () => api("open_any", s.dir);
}

function setFilter(body) {
  const c = S.cfg;
  body.innerHTML = `<div class="stack" style="max-width:820px">
    <div class="card"><div class="card-h"><h3>跳过不需要的文件</h3></div><div class="card-b">
      ${fieldHtml(["skip_hidden", "bool", "跳过隐藏文件和系统文件", "Windows 的“隐藏”“系统”属性、Mac 的隐藏文件、以 . 开头的文件；也不会进入快捷方式"])}
      <label class="field"><span>排除的文件夹（每行一个名称）</span><textarea class="input" rows="4" data-k="exclude_dirs" data-t="lines">${esc((c.exclude_dirs || []).join("\n"))}</textarea>
        <small>这些文件夹整个跳过，连名称也不索引，例如 node_modules、.git、AppData。</small></label></div></div>
    <div class="card"><div class="card-h"><h3>按类型</h3></div><div class="card-b">
      ${fieldHtml(["name_only_exts", "str", "只索引文件名的类型", "代码、日志、网页、配置等：能按名称搜到，但不读取内容，也不交给 AI。用分号隔开"])}
      ${fieldHtml(["ai_skip_exts", "str", "不交给 AI 整理的类型", "照常可以全文搜索，但批量 AI 整理时跳过"])}</div></div>
    <div class="card"><div class="card-h"><h3>不做 OCR 的文件夹</h3><span class="sub">例如“活动照片”：几千张照片只索引名称，不做识别，节省大量时间</span>
      <div class="r"><button class="btn sm" id="noocr-add">${icon("plus", "s")}选择文件夹</button></div></div><div class="card-b">
      <textarea class="input" rows="4" data-k="no_ocr_dirs" data-t="lines" id="noocr" placeholder="每行一个：可以是完整路径，也可以只写文件夹名称（所有同名文件夹都生效）">${esc((c.no_ocr_dirs || []).join("\n"))}</textarea></div></div>
    <div class="notice">${icon("info", "s")}<div>改了过滤设置并保存后，会自动按新规则更新索引。</div></div></div>`;
  $("#noocr-add").onclick = async () => {
    const d = await pickFolder("选择不做 OCR 的文件夹");
    if (!d) return;
    const ta = $("#noocr");
    ta.value = (ta.value.trim() ? ta.value.trim() + "\n" : "") + d;
    ta.dispatchEvent(new Event("input"));
  };
}

function regionOf(p) { const pr = S.cfgMeta.presets.find((x) => x.id === p.preset); return pr ? pr.region : "自定义"; }
function presetOf(p) { return S.cfgMeta.presets.find((x) => x.id === p.preset) || S.cfgMeta.presets[S.cfgMeta.presets.length - 1]; }
function provLabel(p) { return `${p.name} · ${p.model}`; }
function provReady(p) { const pr = presetOf(p); return p.enabled && p.base_url && p.model && (p.api_key || pr.no_key); }

function setAI(body) {
  const c = S.cfg, provs = c.ai_providers || [];
  const used = {};
  ((S.cfgMeta.usage || {}).per || []).forEach((u) => (used[u.uid] = u));
  const routeSel = (task) => `<select class="input" data-route="${task}"><option value="">自动（列表中第一个可用的）</option>
    ${provs.map((p) => `<option value="${p.uid}" ${c.ai_routes[task] === p.uid ? "selected" : ""}>${esc(provLabel(p))}</option>`).join("")}</select>`;
  body.innerHTML = `<div class="stack" style="max-width:900px">
    <div class="card"><div class="card-h"><h3>模型</h3><span class="sub">列表顺序 = 自动备用顺序</span>
      <div class="r"><button class="btn primary sm" id="prov-add">${icon("plus", "s")}添加模型</button></div></div>
      <div class="card-b">${provs.length ? provs.map((p, i) => {
        const ready = provReady(p), u = used[p.uid];
        const st = !p.enabled ? `<span class="pill off">已停用</span>` : ready ? `<span class="pill ok">可用</span>` : `<span class="pill review">缺 API Key</span>`;
        return `<div class="prov ${p.enabled ? "" : "disabled"}" data-uid="${p.uid}">
          <div class="av r-${esc(regionOf(p))}">${esc((p.name || "?").slice(0, 1))}</div>
          <div><div class="nm"><span class="order">${i + 1}</span>${esc(p.name)}${st}<span class="tag">${esc(regionOf(p))}</span></div>
            <div class="md">${esc(p.model)}${p.proxy ? " · 代理 " + esc(p.proxy) : ""}${u ? ` · 本月 ${fmtNum(u.calls)} 次 / ${fmtNum(u.tokens)} token` : ""}</div></div>
          <div class="ops"><button class="btn sm" data-op="test">测试</button><button class="btn sm" data-op="edit">${icon("edit", "s")}编辑</button>
            <button class="btn sm icon" data-op="up" title="上移" ${i ? "" : "disabled"}>${icon("up", "s")}</button>
            <button class="btn sm icon" data-op="down" title="下移" ${i < provs.length - 1 ? "" : "disabled"}>${icon("arrowdown", "s")}</button>
            <button class="btn sm icon danger" data-op="del" title="删除">${icon("trash", "s")}</button></div></div>`;
      }).join("") : `<div class="empty" style="padding:24px"><div class="ill" style="background:var(--ai-weak);color:var(--ai)">${icon("spark")}</div><h3>还没有添加 AI 模型</h3>
        <p>国内的 DeepSeek、通义千问、Kimi、智谱、豆包、文心、混元，国外的 OpenAI、Claude、Gemini，或本机 Ollama 都可以。只在你主动使用 AI 功能时才联网。</p></div>`}
      <div class="hint">首选模型失败（Key 无效、余额不足、网络不通、超出限额）时，会按顺序自动换下一个。国外模型在国内一般需要在“编辑”里填写代理地址。</div></div></div>
    <div class="card"><div class="card-h"><h3>每种任务用哪个模型</h3></div><div class="card-b grid3">
      <label class="field"><span>整理文件（批量，用量最大）</span>${routeSel("analyze")}<small>建议用便宜的国内模型</small></label>
      <label class="field"><span>理解搜索语句</span>${routeSel("query")}</label>
      <label class="field"><span>精排候选文件</span>${routeSel("rerank")}<small>可以用能力更强的模型</small></label>
      <label class="field"><span>从搜索结果提取信息</span>${routeSel("extract")}<small>一次读多个文件，建议用能力强、上下文长的模型</small></label></div></div>
    <div class="card"><div class="card-h"><h3>安全与用量</h3></div><div class="card-b">
      ${fieldHtml(["ai_fallback", "bool", "首选模型失败或超额时，自动换用下一个模型", ""])}
      ${fieldHtml(["ai_mask_sensitive", "bool", "发送前隐藏身份证号、手机号、银行卡号、邮箱、座机号", "姓名会发送，因为要靠姓名判断是谁的文件"])}
      <div class="grid2" style="margin-top:8px">${fieldHtml(["ai_max_chars", "int", "整理时每个文件最多发送字数", ""])}${fieldHtml(["ai_batch_max", "int", "一次批量整理最多处理文件数", ""])}</div></div></div></div>`;
  $$("[data-route]", body).forEach((s) => (s.onchange = () => { c.ai_routes[s.dataset.route] = s.value; markDirty(); }));
  $("#prov-add").onclick = addProvider;
  $$(".prov", body).forEach((row) => {
    const uid = row.dataset.uid, i = provs.findIndex((p) => p.uid === uid), p = provs[i];
    $$("[data-op]", row).forEach((b) => (b.onclick = async () => {
      const op = b.dataset.op;
      if (op === "test") testProvider(p, b);
      else if (op === "edit") { if (await editProvider(p)) { markDirty(); pageSettings(); } }
      else if (op === "up" || op === "down") { const j = op === "up" ? i - 1 : i + 1; [provs[i], provs[j]] = [provs[j], provs[i]]; markDirty(); pageSettings(); }
      else if (op === "del" && (await confirmBox("删除模型", `删除“${esc(provLabel(p))}”？用量记录会保留。`, "删除", "danger"))) {
        provs.splice(i, 1);
        for (const t in c.ai_routes) if (c.ai_routes[t] === uid) c.ai_routes[t] = "";
        markDirty(); pageSettings();
      }
    }));
  });
}

async function testProvider(p, btn) {
  const old = btn.innerHTML;
  btn.disabled = true; btn.innerHTML = `<span class="spin" style="width:14px;height:14px"></span>`;
  const r = await api("provider_test", p);
  btn.disabled = false; btn.innerHTML = old;
  if (r.ok) toast(r.text, "ok", 3500); else toast("连接失败：" + r.error, "err", 5000);
  return r;
}

async function addProvider() {
  const presets = S.cfgMeta.presets;
  const groups = ["国内", "国外", "本机", "自定义"];
  const pid = await modal({
    title: "添加 AI 模型", wide: true, buttons: [{ text: "取消", value: null }],
    body: groups.map((g) => `<div class="region-t">${g === "国内" ? "国内（直接可用）" : g === "国外" ? "国外（国内一般需要代理）" : g === "本机" ? "本机（完全离线，需要电脑配置较好）" : "自定义"}</div>
      <div class="preset-grid">${presets.filter((p) => p.region === g).map((p) => `<div class="preset" data-pid="${p.id}"><div class="av prov r-${g}" style="all:unset"></div>
        <div class="av r-${g}" style="width:32px;height:32px;border-radius:9px;display:grid;place-items:center;color:#fff;font-weight:700;background:${g === "国内" ? "linear-gradient(135deg,#ff7a45,#f5222d)" : g === "国外" ? "linear-gradient(135deg,#597ef7,#2f54eb)" : g === "本机" ? "linear-gradient(135deg,#36cfc9,#13a8a8)" : "linear-gradient(135deg,#b37feb,#722ed1)"}">${esc(p.name.slice(0, 1))}</div>
        <div class="n">${esc(p.name)}</div></div>`).join("")}</div>`).join(""),
    onMount: (m, close) => $$(".preset", m).forEach((x) => (x.onclick = () => close(x.dataset.pid))),
  });
  if (!pid) return;
  const cfg = await api("provider_new", pid);
  if (await editProvider(cfg, true)) {
    S.cfg.ai_providers.push(cfg);
    markDirty(); pageSettings();
    toast("已添加。记得点“保存设置”。", "ok");
  }
}

async function editProvider(p, isNew = false) {
  const pr = presetOf(p);
  const tmp = JSON.parse(JSON.stringify(p));
  const lf = S.cfgMeta.limit_fields;
  const body = `<div class="muted small" style="margin:-4px 0 12px">${esc(pr.name)} · ${pr.kind === "anthropic" ? "Anthropic 官方接口" : "OpenAI 兼容接口"}${pr.key_url ? ` · API Key 申请：${esc(pr.key_url)}` : ""}</div>
    <div class="grid2">
      <label class="field"><span>显示名称</span><input class="input" data-k="name" data-t="str" value="${esc(tmp.name)}"></label>
      <label class="field"><span>API Key ${pr.no_key ? "（本机模型可不填）" : ""}</span><div class="row"><input class="input" type="password" data-k="api_key" data-t="str" id="pk" value="${esc(tmp.api_key)}" placeholder="sk-…"><button class="btn icon" id="pk-eye" title="显示 / 隐藏">${icon("eye", "s")}</button></div></label>
      <label class="field"><span>模型名称</span><input class="input" data-k="model" data-t="str" list="mlist" value="${esc(tmp.model)}"><datalist id="mlist">${(pr.models || []).map((m) => `<option value="${esc(m)}">`).join("")}</datalist><small>可从列表选，也可以直接填服务商最新的型号</small></label>
      <label class="field"><span>接口地址</span><input class="input" data-k="base_url" data-t="str" value="${esc(tmp.base_url)}"></label>
      <label class="field"><span>代理（可选）</span><input class="input" data-k="proxy" data-t="str" value="${esc(tmp.proxy)}" placeholder="http://127.0.0.1:7890"><small>国外模型在国内通常需要；国内模型留空</small></label>
      <div>${fieldHtml(["enabled", "bool", "启用此模型", ""], tmp)}</div>
      <label class="field"><span>输入单价（元 / 百万 token）</span><input class="input num" data-k="price_in" data-t="float" value="${esc(tmp.price_in)}"><small>用于估算花费</small></label>
      <label class="field"><span>输出单价（元 / 百万 token）</span><input class="input num" data-k="price_out" data-t="float" value="${esc(tmp.price_out)}"></label>
    </div>
    <div class="section-t">此模型的上限（0 = 不限制）</div>
    <div class="grid3">${lf.map(([k, l]) => `<label class="field"><span>${esc(l)}</span><input class="input" data-k="${k}" data-t="${k.includes("cost") ? "float" : "int"}" value="${esc(tmp[k])}"></label>`).join("")}</div>
    <div id="pt-res"></div>`;
  const ok = await modal({
    title: isNew ? "添加：" + pr.name : "编辑：" + p.name, wide: true, body,
    buttons: [{ text: "测试连接", cls: "", handler: async (m) => {
      const b = $$(".mf .btn", m)[0];
      const r = await testProvider(tmp, b);
      $("#pt-res", m).innerHTML = r.ok ? `<div class="notice">${icon("ok", "s")}<div>${esc(r.text)}</div></div>` : `<div class="notice warn">${icon("alert", "s")}<div>${esc(r.error)}</div></div>`;
      return false;
    } }, { text: "取消", value: false }, { text: isNew ? "添加" : "确定", cls: "primary", handler: () => {
      if (!tmp.model.trim()) { toast("请填写模型名称", "err"); return false; }
      return true;
    } }],
    onMount: (m) => {
      bindFields(m, tmp);
      $("#pk-eye", m).onclick = () => { const k = $("#pk", m); k.type = k.type === "password" ? "text" : "password"; };
    },
  });
  if (ok) Object.assign(p, tmp);
  return ok;
}

function setLimit(body) {
  const c = S.cfg, u = S.cfgMeta.usage || {}, d = u.day || {}, mo = u.month || {};
  const lf = S.cfgMeta.limit_fields.filter(([k]) => k !== "rpm");
  body.innerHTML = `<div class="stack" style="max-width:980px">
    <div class="stats">
      <div class="stat"><div class="v">${fmtNum(d.calls)}</div><div class="l">今天调用次数</div></div>
      <div class="stat"><div class="v">${fmtNum(d.tokens)}</div><div class="l">今天 token</div></div>
      <div class="stat"><div class="v ai">¥${(d.cost || 0).toFixed(2)}</div><div class="l">今天约花费</div></div>
      <div class="stat"><div class="v">${fmtNum(mo.tokens)}</div><div class="l">本月 token</div></div>
      <div class="stat"><div class="v ai">¥${(mo.cost || 0).toFixed(2)}</div><div class="l">本月约花费</div></div></div>
    <div class="card"><div class="card-h"><h3>全部模型合计上限</h3><span class="sub">0 = 不限制。达到上限后不再调用任何模型，第二天 / 下个月自动恢复</span></div>
      <div class="card-b grid3">${lf.map(([k, l]) => `<label class="field"><span>${esc(l)}</span><input class="input" data-k="ai_limits.${k}" data-t="${k.includes("cost") ? "float" : "int"}" value="${esc(c.ai_limits[k] ?? 0)}"></label>`).join("")}</div>
      <div class="card-b" style="padding-top:0"><div class="hint">每个模型自己的上限（含每分钟次数）和单价，在“AI 模型 → 编辑”里设置。花费按你填写的单价估算。</div></div></div>
    <div class="card"><div class="card-h"><h3>本月各模型用量</h3></div><div class="card-b">${(u.per || []).length ? `<table class="table"><tr><th>模型</th><th>调用次数</th><th>token</th><th>约花费（元）</th></tr>
      ${u.per.map((x) => `<tr><td>${esc(x.name)} · <span class="muted">${esc(x.model)}</span>${x.exists ? "" : ' <span class="tag">已删除</span>'}</td><td>${fmtNum(x.calls)}</td><td>${fmtNum(x.tokens)}</td><td>${x.cost.toFixed(3)}</td></tr>`).join("")}</table>` : `<div class="muted small">本月还没有调用</div>`}</div></div>
    <div class="card"><div class="card-h"><h3>最近调用记录</h3><span class="sub">最近 200 次</span></div><div class="card-b" style="max-height:420px;overflow:auto">${(u.recent || []).length ? `<table class="table"><tr><th>时间</th><th>模型</th><th>任务</th><th>输入</th><th>输出</th><th>花费</th><th>结果</th></tr>
      ${u.recent.map((x) => `<tr><td class="muted">${esc(x.time)}</td><td>${esc(x.name)}</td><td>${esc(x.task)}</td><td>${fmtNum(x.tin)}</td><td>${fmtNum(x.tout)}</td><td>${x.cost.toFixed(4)}</td>
        <td>${x.ok ? '<span class="pill ok">成功</span>' : `<span class="pill error" title="${esc(x.err)}">失败</span> <span class="muted small">${esc(x.err.slice(0, 40))}</span>`}</td></tr>`).join("")}</table>` : `<div class="muted small">还没有调用记录</div>`}</div></div></div>`;
}

// ---------- 接入 AI 助手（命令行 / MCP / Skill） ----------
const AGENT_TOOLS = [
  ["claude_code", "Claude Code", "在终端里运行这一行即可："],
  ["codex", "Codex", "在终端里运行这一行；或者把下面一段加到 ~/.codex/config.toml："],
  ["generic_json", "WorkBuddy、DeepSeek Harness 等（通用 MCP 配置）", "在该工具的 MCP 设置里添加服务器，或把这段合并进它的 mcp.json（具体位置以该工具的说明为准）："],
];

function setAgent(body) {
  body.innerHTML = `<div class="stack" style="max-width:900px">
    <div class="notice">${icon("info", "s")}<div>让 Claude Code、Codex、WorkBuddy、DeepSeek Harness 等 AI 助手也能用觅文查你的文件。
      它们通过<b>命令行</b>或 <b>MCP</b> 调用觅文，<b>只能搜索和读取索引里的文字</b>，不能修改、移动或删除任何文件。
      注意：AI 助手读到的内容会发给它所用的大模型。</div></div>
    <div class="card"><div class="card-h"><h3>开关</h3></div><div class="card-b">
      ${fieldHtml(["agent_enabled", "bool", "允许其他程序查询", "默认关闭。关闭并保存后，所有查询立刻被拒绝"])}
      ${fieldHtml(["agent_mask", "bool", "返回前隐藏身份证号、手机号、银行卡号、邮箱、座机号", ""])}
      <div class="grid2" style="margin-top:8px">${fieldHtml(["agent_max_chars", "int", "一次最多读取多少字", "长文档会分段读取"])}</div></div></div>
    <div class="card"><div class="card-h"><h3>接入方法</h3><span class="sub">复制后粘贴到对应工具里</span></div><div class="card-b" id="agentSetup"><span class="muted small">正在读取…</span></div></div>
    <div class="card"><div class="card-h"><h3>Skill（使用说明书）</h3><span class="sub">告诉 AI 什么时候该用觅文、怎么写搜索语句</span>
      <div class="r"><button class="btn sm" id="skillCopy">复制内容</button><button class="btn primary sm" id="skillSave">保存到桌面</button></div></div>
      <div class="card-b"><div class="hint">保存后桌面上会有一个 miwen 文件夹（里面是 SKILL.md）。WorkBuddy 等可以直接导入；Claude Code 放到 ~/.claude/skills/ 下，Codex 放到 ~/.codex/skills/ 下。
        只装 Skill 也能用（AI 会通过命令行调用觅文）；和 MCP 一起装效果最好。</div></div></div>
    <div class="card"><div class="card-h"><h3>查询记录</h3><span class="sub">最近 100 次</span><div class="r"><button class="btn ghost sm" id="agentLogClear">清空记录</button></div></div>
      <div class="card-b" id="agentLog" style="max-height:380px;overflow:auto"></div></div></div>`;
  renderAgent();
}

async function renderAgent() {
  const box = $("#agentSetup");
  if (!box) return;
  const r = await api("agent_info");
  if (r.error) { box.innerHTML = `<div class="muted small">${esc(r.error)}</div>`; return; }
  const sn = r.snippets;
  const block = (key) => `<div class="row" style="gap:8px;align-items:flex-start;margin:6px 0 12px">
    <pre class="codebox selectable">${esc(sn[key])}</pre><button class="btn sm" data-copy="${key}">复制</button></div>`;
  box.innerHTML = AGENT_TOOLS.map(([k, name, how]) => `<div><b>${esc(name)}</b>
      <div class="muted small">${esc(how)}</div>${block(k)}${k === "codex" ? block("codex_toml") : ""}</div>`).join("")
    + `<div><b>命令行</b><div class="muted small">任何能执行命令的程序都可以直接调用。可以先在终端里试一下：</div>${block("try")}</div>`;
  $$("[data-copy]", box).forEach((b) => (b.onclick = () => copyText(sn[b.dataset.copy])));
  $("#skillCopy").onclick = () => copyText(r.skill);
  $("#skillSave").onclick = async () => {
    const x = await api("agent_save_skill");
    if (x.error) return toast(x.error, "err", 5000);
    toast("已保存：" + x.path, "ok", 4000);
    api("open_any", x.dir);
  };
  $("#agentLogClear").onclick = async () => { await api("agent_clear_log"); renderAgent(); };
  $("#agentLog").innerHTML = r.log.length ? `<table class="table"><tr><th>时间</th><th>来自</th><th>操作</th><th>内容</th><th>结果</th></tr>
    ${r.log.map((x) => `<tr><td class="muted">${esc(x.time)}</td><td>${esc(x.client)}</td><td>${esc(x.tool)}</td><td>${esc(String(x.what))}</td>
      <td>${x.error ? `<span class="pill error" title="${esc(x.error)}">被拒绝或出错</span>` : x.n != null ? `${fmtNum(x.n)} 个结果` : '<span class="pill ok">成功</span>'}</td></tr>`).join("")}</table>`
    : `<div class="muted small">还没有其他程序查询过</div>`;
}

async function saveSettings() {
  const r = await api("settings_save", S.cfg);
  if (r.error) return toast(r.error, "err");
  S.dirty = false;
  $("#savebar").classList.remove("is-dirty");
  toast(r.reindex ? "已保存，正在按新设置更新索引…" : "设置已保存", "ok");
  await refreshState();
}

// ================= 状态与事件 =================
let stateBusy = false;
async function refreshState() {
  stateBusy = true;
  let st;
  try { st = await api("state"); } catch (e) { st = null; } finally { stateBusy = false; }
  if (!st || st.error) return;
  S.st = st;
  if (!S.cfg) S.cfg = (await api("settings_get")).settings;
  const nb = $("#nb-basket"); nb.hidden = !st.basket; nb.textContent = st.basket;
  const nr = $("#nb-review"); nr.hidden = !(st.stats && st.stats.rev); nr.textContent = st.stats ? st.stats.rev : 0;
  renderStatus();
}

function renderStatus() {
  const st = S.st, p = st.progress || {}, s = st.stats || {};
  const jobName = JOB_NAMES[st.job] || "处理中";
  let html;
  if (st.busy) {
    const pct = p.total ? Math.round((p.done / p.total) * 100) : 0;
    html = `<div class="row"><span class="dot busy"></span><b>${jobName}</b><span class="spacer"></span>${p.total ? `<span class="muted">${p.done}/${p.total}</span>` : ""}</div>
      <div class="bar ${p.total ? "" : "indet"}"><i style="width:${pct}%"></i></div>
      <div class="ptext">${esc(p.text || "准备中…")}</div>
      <div class="more muted">鼠标移到这里看详情</div>`;
  } else if (st.first_run) {
    html = `<div class="row"><span class="dot off"></span>还没有添加文件夹</div><button class="btn sm primary" style="margin-top:8px;width:100%" onclick="addRoot()">添加文件夹</button>`;
  } else {
    html = `<div class="row"><span class="dot ${st.watching ? "" : "off"}"></span>${st.watching ? "实时监控中" : st.realtime ? "定时更新" : "实时监控已关闭"}</div>
      <div class="num">已索引 ${fmtNum((s.n || 0) - (s.dirs || 0))} 个文件</div>${S.lastLive ? `<div class="num ptext">${esc(S.lastLive)}</div>` : ""}`;
  }
  morph($("#status-card"), html);
}

let pollBusy = false;
async function pollEvents() {
  if (pollBusy) return;
  pollBusy = true;
  let evs = [];
  try { evs = await api("poll"); } catch (e) { /* 忽略 */ } finally { pollBusy = false; }
  let needState = false, after = null;
  for (const e of evs || []) {
    if (e.type === "progress") { S.st.busy = true; S.st.job = e.job; S.st.progress = e; renderStatus(); }
    else if (e.type === "job_done") {
      needState = true;
      if (e.error) toast(e.text, "err", 5000);
      else if (e.job === "ai") {
        toast(e.text + (e.used ? "（" + e.used + "）" : "") + (e.err ? "：" + e.err : ""), e.ok ? "ok" : "err", 5000);
        for (const k of ["search", "ai", "organize", "basket"]) { const v = S.views[k]; if (v && v.sel != null) v.refreshRow(v.sel); }
        if (S.page === "organize") after = pageOrganize;
        if (S.page === "search" && !S.aiMode) after = () => doSearch(true);
      } else if (e.job === "storage") {
        toast(e.text, "ok", 4000);
        renderStorage();
      } else if (e.job === "export") {
        modal({ title: "复制完成", body: `${esc(e.text)}，已放到：<br><span class="selectable muted">${esc(e.dest)}</span>${e.zip ? `<br>压缩包：<span class="selectable muted">${esc(e.zip)}</span>` : ""}<br><span class="small muted">文件夹里附有一份 Excel 清单，原路径和导出后的文件都能点击打开。</span>`,
          buttons: [{ text: "好", value: 0 }, { text: "打开清单", value: 1 }, { text: "打开文件夹", cls: "primary", value: 2 }] })
          .then((v) => { if (v === 1) api("open_any", e.manifest); if (v === 2) api("open_any", e.dest); });
      } else {
        const s = e.stats;
        const quiet = s && !s.stopped && !s.new && !s.updated && !s.removed && !s.errors;
        if (!quiet || e.manual) toast(quiet ? "索引已是最新" : e.text, "ok");
        if (S.page === "search" && !S.aiMode) after = () => doSearch(true);   // 先刷新统计，再刷新首页 / 结果
        if (S.page === "index") after = pageIndex;
      }
    } else if (e.type === "focus_search") {
      if (!$(".mask:not(.leaving)")) focusSearch();
    } else if (e.type === "update_available") {
      S.upd = await api("update_info"); renderUpdBadge();
      toastAction(`觅文有新版本 ${e.latest} 了`, "看看", showUpdateNotes);
    } else if (e.type === "update_ready") {
      S.upd = await api("update_info"); renderUpdBadge();
      if (S.page === "settings") renderUpdate();
      toastAction(`新版本 ${e.latest} 已下载好`, "立即安装", installUpdate);
    } else if (e.type === "components_ready") {
      needState = true;
      toast("文字识别组件已装好，正在补做图片和扫描件的识别", "ok", 5000);
      if (S.page === "settings") renderComponents();
    } else if (e.type === "components_failed") {
      toast(e.text, "err", 6000);
      if (S.page === "settings") renderComponents();
    } else if (e.type === "update_failed") {
      toast(e.text, "err", 6000);
      if (S.page === "settings") renderUpdate();
    } else if (e.type === "dupes_updated") {
      needState = true;
      toast(`复核发现 ${fmtNum(e.groups)} 组重复文件（可省 ${fmtMB(e.waste || 0)}）`, "ok", 5000);
      if (S.page === "organize") api("dup_status").then((r) => { if (r && r.checked) renderDupes(r); });
    } else if (e.type === "live") {
      needState = true;
      S.lastLive = `${e.time} 更新：${(e.paths || []).slice(0, 2).join("、")}`;
      if (S.page === "search" && !S.aiMode && Date.now() - S.lastTyping > 800) doSearch(true);
      if (S.page === "index") renderFeed();
    }
  }
  if (needState) await refreshState();
  else if (S.st.busy) renderStatus();
  if (after) after();
}

// ================= 键盘 =================
function focusSearch() { if (S.page !== "search") go("search"); $("#q").focus(); $("#q").select(); }
document.addEventListener("keydown", (e) => {
  if ($(".mask:not(.leaving)")) return;
  const mod = e.metaKey || e.ctrlKey;
  const inInput = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName);
  if (mod && e.key.toLowerCase() === "f") { e.preventDefault(); focusSearch(); return; }
  if (inInput) return;
  const v = S.views[S.page];
  if (!v) return;
  if (mod && e.key.toLowerCase() === "a" && v && v.selectAll) { e.preventDefault(); v.selectAll(); return; }
  if (e.key === "ArrowDown") { e.preventDefault(); v.move(1); }
  else if (e.key === "ArrowUp") { e.preventDefault(); v.move(-1); }
  else if (mod && e.key.toLowerCase() === "c" && v.sel != null) {
    if (e.shiftKey) { e.preventDefault(); v.copyPath(v.sel); }
    else if (!String(getSelection())) { e.preventDefault(); v.openFile(v.sel, "copy"); }   // 选中了文字时，照常复制文字
  }
  else if (e.key === "Enter" && v.sel != null) { e.preventDefault(); v.openFile(v.sel, mod ? "reveal" : e.altKey && S.st.can_props ? "props" : "open"); }
  else if (e.key === " " && v.sel != null && S.isMac) { e.preventDefault(); v.openFile(v.sel, "quicklook"); }
  else if (e.key === "Escape" && S.page === "search") { $("#q").focus(); }
});

// ================= 启动 =================
let started = false;
async function boot() {
  if (started) return;
  started = true;
  $$("#nav a").forEach((a) => (a.onclick = () => go(a.dataset.page)));
  const applySide = (mini) => {
    $("#app").classList.toggle("side-mini", !!mini);
    const t = $("#side-toggle");
    if (t) t.textContent = mini ? "›" : "‹";
  };
  let mini = false;
  try { mini = localStorage.getItem("miwen.side_mini") === "1"; } catch (e) {}
  applySide(mini);
  const toggleSide = () => {
    mini = !$("#app").classList.contains("side-mini");
    applySide(mini);
    try { localStorage.setItem("miwen.side_mini", mini ? "1" : "0"); } catch (e) {}
  };
  if ($("#side-toggle")) $("#side-toggle").onclick = toggleSide;
  if ($("#side-logo")) $("#side-logo").onclick = () => { if ($("#app").classList.contains("side-mini")) toggleSide(); };
  bindStatusCard();
  await api("startup");
  await refreshState();
  if (S.st.platform) S.isMac = S.st.platform === "mac";
  const hash = location.hash.replace("#", "") || S.st.start || "";
  const [pg, arg] = hash.split(":");
  if (pg === "settings") go("settings", { tab: arg || "general" });
  else if (pg === "ai") { go("search"); if (arg) { $("#q").value = decodeURIComponent(arg); S.search.q = $("#q").value; aiFind(); } }
  else if (pg === "search" && arg) go("search", { q: decodeURIComponent(arg) });
  else if (pg) go(pg);
  else go("search");
  setInterval(() => { if (!document.hidden) pollEvents(); }, 500);
  setInterval(() => { if (!document.hidden && !S.st.busy && !stateBusy) refreshState(); }, 5000)   /* 上一次还没回来就不再叠加；窗口收起来时不用刷新 */;
  document.addEventListener("visibilitychange", () => {
    document.body.classList.toggle("paused", document.hidden);
    if (!document.hidden) { pollEvents(); if (!stateBusy) refreshState(); }
  });
  document.body.classList.toggle("paused", document.hidden);
}

if (window.WS_DEV) document.addEventListener("DOMContentLoaded", boot);
else if (window.pywebview && window.pywebview.api) boot();
else window.addEventListener("pywebviewready", boot);
