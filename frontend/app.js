const state = {
  serverUrl: (localStorage.getItem("wp_server_url") || "").replace(/\/+$/, ""),
  token: localStorage.getItem("wp_token") || "",
  theme: localStorage.getItem("wp_theme") || "light",
  hideAmounts: localStorage.getItem("wp_hide") === "1",
  activeTab: "overview",
  chartMode: "asset",
  warehouseSub: "holdings",
  recordSub: "manual",
  academySub: "chat",
  lessonLevelFilter: "ALL",
  sectorFilter: "全部",
  dashboard: null,
  accounts: [],
  holdings: [],
  watchlist: [],
  dcaPlans: [],
  drafts: [],
  transactions: [],
  allocations: [],
  knowledge: { cards: [], stats: { mastered: 0, total: 0, ai_pushed: 0 } },
  logs: [],
  backups: [],
  aiMessages: [],
  loadedTabs: { record: false, academy: false, settings: false },
  aiSending: false,
  pendingImageData: null,
  pendingImageMime: "image/jpeg",
  aiBundle: null,
  rebalanceSim: null,
  indices: null,
  editingAiSlot: null,
};

const ICONS = {
  eye: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>`,
  eyeOff: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/><path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/><line x1="1" y1="1" x2="23" y2="23"/></svg>`,
  scale: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="3" x2="12" y2="21"/><path d="M5 7h14"/><path d="M3 14l2-7 2 7a2 2 0 0 1-4 0z"/><path d="M17 14l2-7 2 7a2 2 0 0 1-4 0z"/></svg>`,
  trend: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/></svg>`,
  pie: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21.21 15.89A10 10 0 1 1 8 2.83"/><path d="M22 12A10 10 0 0 0 12 2v10z"/></svg>`,
  shield: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>`,
  book: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>`,
  spark: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2l2.4 7.2L22 12l-7.6 2.8L12 22l-2.4-7.2L2 12l7.6-2.8z"/></svg>`,
  clock: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>`,
  wallet: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="5" width="20" height="14" rx="2"/><line x1="2" y1="10" x2="22" y2="10"/></svg>`,
  layers: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>`,
  database: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/></svg>`,
};

const CATEGORIES = [
  { key: "cash_fixed", label: "现金与固收" },
  { key: "broad_index", label: "宽基指数" },
  { key: "sector_theme", label: "行业主题" },
  { key: "gold", label: "黄金贵金属" },
];

const EMOTIONS = [
  { key: "calm", label: "冷静按计划" },
  { key: "dca", label: "机械定投" },
  { key: "fomo", label: "怕踏空追高" },
  { key: "panic", label: "恐慌割肉" },
  { key: "greedy", label: "贪婪加码" },
];

const ACTION_LABELS = {
  buy: "买入加仓",
  sell: "卖出减仓",
  deposit: "转入本金",
  withdraw: "转出资金",
  dividend: "分红到账",
  interest: "固收利息",
};

function applyTheme() {
  document.documentElement.setAttribute("data-theme", state.theme);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", state.theme === "dark" ? "#090d16" : "#f3f5f9");
  const btn = document.getElementById("btnThemeToggle");
  if (btn) {
    btn.innerHTML = state.theme === "dark"
      ? `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg>`
      : `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>`;
  }
}

function fmtMoney(v, respectHide = false) {
  if (respectHide && state.hideAmounts) return "¥ ****";
  const n = Number(v || 0);
  return "¥" + n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function fmtSigned(v, suffix = "", respectHide = false) {
  if (respectHide && state.hideAmounts) return "****";
  const n = Number(v || 0);
  const sign = n > 0 ? "+" : "";
  return sign + n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + suffix;
}

function colorClass(v) {
  const n = Number(v || 0);
  return n > 0 ? "up" : n < 0 ? "down" : "";
}

function esc(str) {
  return String(str || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

let toastTimer = null;
function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 2800);
}

function buildUrl(path) {
  let base = state.serverUrl ? state.serverUrl.replace(/\/+$/, "") : "";
  if (!base && typeof window !== "undefined" && window.location.pathname.startsWith("/wealth-app")) {
    base = "/wealth-app";
  }
  return base + path;
}

async function api(path, options = {}) {
  const headers = Object.assign({ "Content-Type": "application/json" }, options.headers || {});
  if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
  const resp = await fetch(buildUrl(path), { ...options, headers });
  if (resp.status === 401) {
    state.token = "";
    localStorage.removeItem("wp_token");
    localStorage.removeItem("wp_boot_cache_v1");
    showLock();
    throw new Error("登录状态失效，请重新解锁");
  }
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(data.detail || `请求失败 (${resp.status})`);
  return data;
}

function showLock() {
  document.getElementById("loginServerUrl").value = state.serverUrl;
  const field = document.getElementById("serverUrlField");
  if (field && window.location.protocol.startsWith("http") && window.location.hostname !== "localhost") {
    field.classList.add("hidden");
  }
  document.getElementById("lockScreen").classList.remove("hidden");
  document.getElementById("appShell").classList.add("hidden");
}

function showApp() {
  document.getElementById("lockScreen").classList.add("hidden");
  document.getElementById("appShell").classList.remove("hidden");
}

function openModal(title, html) {
  document.getElementById("modalTitle").textContent = title;
  document.getElementById("modalBody").innerHTML = html;
  document.getElementById("modalBackdrop").classList.remove("hidden");
}

function closeModal() {
  document.getElementById("modalBackdrop").classList.add("hidden");
}

// ---------- Refined Vector Charts ----------
function renderDonutSVG(allocs) {
  const items = allocs.filter((a) => a.value > 0);
  const total = items.reduce((s, a) => s + a.value, 0);
  if (total <= 0) {
    return `<svg width="112" height="112" viewBox="0 0 120 120">
      <circle cx="60" cy="60" r="45" fill="none" stroke="var(--surface-hover)" stroke-width="13"/>
      <text x="60" y="64" text-anchor="middle" fill="var(--text-muted)" font-size="11">暂无持仓</text>
    </svg>`;
  }
  const r = 45, circ = 2 * Math.PI * r;
  let offset = 0;
  const segs = items.map((a) => {
    const len = Math.max(2, (a.value / total) * circ - 2);
    const svg = `<circle cx="60" cy="60" r="${r}" fill="none" stroke="${a.color}" stroke-width="13"
      stroke-dasharray="${len.toFixed(2)} ${(circ - len).toFixed(2)}"
      stroke-dashoffset="${(-offset).toFixed(2)}" transform="rotate(-90 60 60)" />`;
    offset += (a.value / total) * circ;
    return svg;
  }).join("");
  return `<svg width="112" height="112" viewBox="0 0 120 120">
    ${segs}
    <text x="60" y="56" text-anchor="middle" fill="var(--text-muted)" font-size="10">已配置</text>
    <text x="60" y="72" text-anchor="middle" fill="var(--text)" font-size="14" font-weight="700">${items.length} / 4类</text>
  </svg>`;
}

function renderGrowthSVG(snaps, mode) {
  if (!snaps || snaps.length < 2) {
    return `<div class="muted" style="text-align:center; padding: 28px 0;">积累 2 天以上快照后自动呈现成长曲线</div>`;
  }
  const w = 440, h = 166, padL = 46, padR = 14, padT = 16, padB = 26;
  const plotW = w - padL - padR, plotH = h - padT - padB;
  const seriesA = snaps.map((s) => (mode === "nav" ? Number(s.unit_nav) : Number(s.total_assets)));
  const seriesB = mode === "nav" ? null : snaps.map((s) => Number(s.net_principal));
  const allVals = seriesB ? seriesA.concat(seriesB) : seriesA;
  let minV = Math.min(...allVals), maxV = Math.max(...allVals);
  if (Math.abs(maxV - minV) < 1e-6) { minV *= 0.95; maxV = maxV * 1.05 + 1; }
  else { const p = (maxV - minV) * 0.14; minV = Math.max(0, minV - p); maxV += p; }
  const xOf = (i) => padL + (i / (snaps.length - 1)) * plotW;
  const yOf = (v) => padT + plotH - ((v - minV) / (maxV - minV)) * plotH;
  const smoothPath = (arr) => {
    const pts = arr.map((v, i) => [xOf(i), yOf(v)]);
    let d = `M${pts[0][0].toFixed(1)},${pts[0][1].toFixed(1)}`;
    for (let i = 1; i < pts.length; i++) {
      const [x0, y0] = pts[i - 1], [x1, y1] = pts[i];
      const cx = ((x0 + x1) / 2).toFixed(1);
      d += ` C${cx},${y0.toFixed(1)} ${cx},${y1.toFixed(1)} ${x1.toFixed(1)},${y1.toFixed(1)}`;
    }
    return d;
  };
  const pathA = smoothPath(seriesA);
  const areaA = `${pathA} L${xOf(snaps.length - 1).toFixed(1)},${(padT + plotH).toFixed(1)} L${padL},${(padT + plotH).toFixed(1)} Z`;
  const pathB = seriesB ? smoothPath(seriesB) : "";
  const fmtAxis = (v) => (mode === "nav" ? v.toFixed(3) : v >= 10000 ? (v / 10000).toFixed(1) + "万" : v.toFixed(0));
  const lastX = xOf(snaps.length - 1).toFixed(1);
  const lastY = yOf(seriesA[seriesA.length - 1]).toFixed(1);

  return `<svg viewBox="0 0 ${w} ${h}" style="width:100%; height:auto; display:block;">
    <defs><linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#2563eb" stop-opacity="0.22"/><stop offset="100%" stop-color="#2563eb" stop-opacity="0"/>
    </linearGradient></defs>
    <line x1="${padL}" y1="${padT}" x2="${w - padR}" y2="${padT}" stroke="var(--border)"/>
    <line x1="${padL}" y1="${padT + plotH / 2}" x2="${w - padR}" y2="${padT + plotH / 2}" stroke="var(--border)" stroke-dasharray="3 4"/>
    <line x1="${padL}" y1="${padT + plotH}" x2="${w - padR}" y2="${padT + plotH}" stroke="var(--border-strong)"/>
    <text x="${padL - 8}" y="${padT + 4}" text-anchor="end" fill="var(--text-muted)" font-size="10">${fmtAxis(maxV)}</text>
    <text x="${padL - 8}" y="${padT + plotH / 2 + 4}" text-anchor="end" fill="var(--text-muted)" font-size="10">${fmtAxis((maxV + minV) / 2)}</text>
    <text x="${padL - 8}" y="${padT + plotH + 4}" text-anchor="end" fill="var(--text-muted)" font-size="10">${fmtAxis(minV)}</text>
    <path d="${areaA}" fill="url(#areaGrad)"/>
    ${pathB ? `<path d="${pathB}" fill="none" stroke="var(--text-muted)" stroke-width="1.6" stroke-dasharray="4 4"/>` : ""}
    <path d="${pathA}" fill="none" stroke="#2563eb" stroke-width="2.6" stroke-linecap="round"/>
    <circle cx="${lastX}" cy="${lastY}" r="4" fill="#2563eb" stroke="var(--surface)" stroke-width="2"/>
    <text x="${padL}" y="${h - 6}" fill="var(--text-muted)" font-size="10">${snaps[0].snap_date.slice(5)}</text>
    <text x="${w - padR}" y="${h - 6}" text-anchor="end" fill="var(--text-muted)" font-size="10">${snaps[snaps.length - 1].snap_date.slice(5)}</text>
  </svg>`;
}

function buildDailyProfitRows(summary) {
  const snaps = Array.isArray(summary?.snapshots) ? summary.snapshots : [];
  const todayStr = String(summary?.as_of || "").slice(0, 10) || new Date().toISOString().slice(0, 10);
  const rows = snaps.map((snap, idx) => {
    const prev = idx > 0 ? snaps[idx - 1] : null;
    const pnl = snap.daily_pnl !== undefined && snap.daily_pnl !== null
      ? Number(snap.daily_pnl)
      : (prev ? Number((Number(snap.total_profit || 0) - Number(prev.total_profit || 0)).toFixed(2)) : Number(snap.day_profit || 0));
    let pct = snap.daily_pct !== undefined && snap.daily_pct !== null ? Number(snap.daily_pct) : 0;
    if ((snap.daily_pct === undefined || snap.daily_pct === null) && prev && Number(prev.unit_nav) > 0 && Number(snap.unit_nav) > 0) {
      pct = Number((((Number(snap.unit_nav) / Number(prev.unit_nav)) - 1) * 100).toFixed(2));
    }
    return {
      date: String(snap.snap_date || "").slice(0, 10),
      pnl: Number(pnl.toFixed(2)),
      pct: Number(pct.toFixed(2)),
      total_profit: Number(snap.total_profit || 0),
      total_assets: Number(snap.total_assets || 0),
      net_principal: Number(snap.net_principal || 0),
      unit_nav: Number(snap.unit_nav || 1),
      is_est: false,
      confirmed_pnl: Number(pnl.toFixed(2)),
    };
  });

  if (summary?.has_intraday_est && summary.est_day_profit !== undefined && summary.est_day_profit !== null) {
    const estVal = Number(summary.est_day_profit || 0);
    const prevRow = rows.length ? (rows[rows.length - 1].date === todayStr ? rows[rows.length - 2] : rows[rows.length - 1]) : null;
    const baseAssets = prevRow?.total_assets > 0 ? prevRow.total_assets : Number(summary.total_assets || 0);
    const estPct = baseAssets > 0 ? Number(((estVal / baseAssets) * 100).toFixed(2)) : 0;
    const existingToday = rows.find((r) => r.date === todayStr);
    if (existingToday) {
      existingToday.confirmed_pnl = existingToday.pnl;
      existingToday.pnl = Number(estVal.toFixed(2));
      existingToday.pct = estPct;
      existingToday.is_est = true;
    } else if (Number(summary.total_assets || 0) > 0) {
      rows.push({
        date: todayStr,
        pnl: Number(estVal.toFixed(2)),
        pct: estPct,
        total_profit: Number(summary.total_profit || 0),
        total_assets: Number(summary.total_assets || 0),
        net_principal: Number(summary.net_principal || 0),
        unit_nav: prevRow?.unit_nav || 1,
        is_est: true,
        confirmed_pnl: Number(summary.day_profit || 0),
      });
    }
  }
  return rows;
}

function fmtCompactDaily(v) {
  if (state.hideAmounts) return "***";
  const n = Number(v || 0);
  const abs = Math.abs(n);
  if (abs < 0.005) return "0";
  const sign = n > 0 ? "+" : "-";
  if (abs >= 10000) return `${sign}${(abs / 10000).toFixed(1)}w`;
  if (abs >= 1000) return `${sign}${(abs / 1000).toFixed(1)}k`;
  if (abs >= 100) return `${sign}${Math.round(abs)}`;
  return `${sign}${abs.toFixed(1)}`;
}

function renderDailyProfitBarSVG(rows, opts = {}) {
  const list = (rows || []).slice(-(opts.maxBars || 24));
  if (!list.length) {
    return `<div class="muted" style="text-align:center; padding: 26px 0;">暂无每日收益快照，完成首次行情同步后自动记录</div>`;
  }
  const w = 440, h = opts.height || 156, padL = 46, padR = 14, padT = 16, padB = 26;
  const plotW = w - padL - padR, plotH = h - padT - padB;
  const vals = list.map((r) => Number(r.pnl || 0));
  const maxPos = Math.max(0, ...vals);
  const minNeg = Math.min(0, ...vals);
  const span = Math.max(maxPos - minNeg, 1);
  const topV = maxPos > 0 ? maxPos * 1.15 : span * 0.2;
  const botV = minNeg < 0 ? minNeg * 1.15 : -span * 0.2;
  const totalSpan = Math.max(topV - botV, 1);
  const yOf = (v) => padT + ((topV - v) / totalSpan) * plotH;
  const yZero = yOf(0);
  const slotW = plotW / list.length;
  const barW = Math.max(5, Math.min(22, slotW * 0.64));
  const fmtAxis = (v) => {
    if (state.hideAmounts) return "***";
    const abs = Math.abs(v);
    const s = v > 0 ? "+" : v < 0 ? "-" : "";
    if (abs >= 10000) return `${s}${(abs / 10000).toFixed(1)}w`;
    if (abs >= 1000) return `${s}${(abs / 1000).toFixed(1)}k`;
    return `${s}${Math.round(abs)}`;
  };
  const clickable = !!opts.selectable;
  const selectedDate = opts.selectedDate || "";

  const bars = list
    .map((r, i) => {
      const cx = padL + slotW * (i + 0.5);
      const x = cx - barW / 2;
      const yVal = yOf(r.pnl);
      const barY = Math.min(yZero, yVal);
      const barH = Math.max(2, Math.abs(yVal - yZero));
      const fill = r.pnl > 0 ? "var(--up)" : r.pnl < 0 ? "var(--down)" : "var(--border-strong)";
      const isSel = selectedDate && r.date === selectedDate;
      const op = r.is_est ? "0.72" : isSel ? "1" : "0.88";
      const stroke = isSel ? `stroke="var(--text)" stroke-width="1.3"` : "";
      const clickAttr = clickable
        ? `style="cursor:pointer;" onclick="selectDailyProfitDate('${esc(r.date)}')"`
        : `style="cursor:pointer;" onclick="openAssetBreakdown('calendar', '${esc(r.date)}')"`;
      return `<g ${clickAttr}>
        <title>${esc(r.date)} ${r.is_est ? "(盘中估) " : ""}${state.hideAmounts ? "***" : fmtSigned(r.pnl)} (${fmtSigned(r.pct, "%")})</title>
        <rect x="${x.toFixed(1)}" y="${barY.toFixed(1)}" width="${barW.toFixed(1)}" height="${barH.toFixed(1)}" rx="2.5" fill="${fill}" opacity="${op}" ${stroke}/>
      </g>`;
    })
    .join("");

  const midIdx = Math.floor((list.length - 1) / 2);
  const firstLbl = list[0].date.slice(5);
  const midLbl = list.length >= 5 ? list[midIdx].date.slice(5) : "";
  const lastLbl = list[list.length - 1].date.slice(5);

  return `<svg viewBox="0 0 ${w} ${h}" style="width:100%; height:auto; display:block;">
    <line x1="${padL}" y1="${padT}" x2="${w - padR}" y2="${padT}" stroke="var(--border)" stroke-dasharray="3 3"/>
    <line x1="${padL}" y1="${yZero.toFixed(1)}" x2="${w - padR}" y2="${yZero.toFixed(1)}" stroke="var(--border-strong)" stroke-width="1.2"/>
    <line x1="${padL}" y1="${padT + plotH}" x2="${w - padR}" y2="${padT + plotH}" stroke="var(--border)" stroke-dasharray="3 3"/>
    <text x="${padL - 7}" y="${padT + 4}" text-anchor="end" fill="var(--text-muted)" font-size="9.5">${fmtAxis(topV)}</text>
    <text x="${padL - 7}" y="${(yZero + 3.5).toFixed(1)}" text-anchor="end" fill="var(--text-muted)" font-size="9.5">0</text>
    <text x="${padL - 7}" y="${padT + plotH + 3}" text-anchor="end" fill="var(--text-muted)" font-size="9.5">${fmtAxis(botV)}</text>
    ${bars}
    <text x="${padL}" y="${h - 6}" fill="var(--text-muted)" font-size="10">${esc(firstLbl)}</text>
    ${midLbl ? `<text x="${(padL + plotW / 2).toFixed(1)}" y="${h - 6}" text-anchor="middle" fill="var(--text-muted)" font-size="10">${esc(midLbl)}</text>` : ""}
    <text x="${w - padR}" y="${h - 6}" text-anchor="end" fill="var(--text-muted)" font-size="10">${esc(lastLbl)}</text>
  </svg>`;
}

// ---------- Data Loading ----------
async function ensureTabData(tab, force = false) {
  if (!state.token) return;
  if (!state.loadedTabs) state.loadedTabs = { record: false, academy: false, settings: false };
  if (tab === "record" && (force || !state.loadedTabs.record)) {
    state.transactions = await api("/api/transactions?limit=100").catch(() => state.transactions || []);
    state.loadedTabs.record = true;
  } else if (tab === "academy" && (force || !state.loadedTabs.academy)) {
    const [knowledge, logs, aiMsgs] = await Promise.all([
      api("/api/knowledge").catch(() => state.knowledge),
      api("/api/learning-logs").catch(() => state.logs || []),
      api("/api/ai/messages").catch(() => state.aiMessages || []),
    ]);
    if (knowledge) state.knowledge = knowledge;
    state.logs = logs;
    state.aiMessages = aiMsgs;
    state.loadedTabs.academy = true;
  } else if (tab === "settings" && (force || !state.loadedTabs.settings)) {
    const [allocs, backups] = await Promise.all([
      api("/api/allocations").catch(() => state.allocations || []),
      api("/api/backups").catch(() => state.backups || []),
    ]);
    state.allocations = allocs;
    state.backups = backups;
    state.loadedTabs.settings = true;
  }
}

function checkFrontendVersion(serverVer) {
  if (!serverVer) return;
  const meta = document.querySelector('meta[name="wp-fe-ver"]');
  const curVer = meta ? (meta.getAttribute("content") || "").trim() : "";
  if (!curVer || curVer === serverVer) return;
  if (document.getElementById("wpUpdateBanner")) return;
  const bar = document.createElement("div");
  bar.id = "wpUpdateBanner";
  bar.style.cssText =
    "position:fixed; left:50%; transform:translateX(-50%); top:12px; z-index:9999; display:flex; align-items:center; gap:10px; padding:8px 14px; border-radius:999px; background:var(--primary,#2563eb); color:#fff; font-size:12.5px; font-weight:600; box-shadow:0 8px 24px rgba(15,23,42,0.28); cursor:pointer;";
  bar.innerHTML = `<span>发现界面新版本</span><span style="padding:2px 9px; border-radius:999px; background:rgba(255,255,255,0.22);">点击立即更新</span>`;
  bar.onclick = () => window.forceReloadApp();
  document.body.appendChild(bar);
}

window.forceReloadApp = async () => {
  try {
    if ("caches" in window) {
      const keys = await caches.keys();
      await Promise.all(keys.map((k) => caches.delete(k)));
    }
  } catch (_) {}
  const sep = location.pathname + "?_r=" + Date.now();
  location.replace(sep);
};

async function refreshAll() {
  const boot = await api("/api/bootstrap");
  checkFrontendVersion(boot.frontend_version);
  state.dashboard = boot.dashboard;
  state.accounts = boot.accounts || [];
  state.holdings = boot.holdings || [];
  state.watchlist = boot.watchlist || [];
  state.dcaPlans = boot.dca_plans || [];
  state.drafts = boot.drafts || [];
  if (boot.indices) state.indices = boot.indices;
  if (!state.rebalanceSim && boot.rebalance_sim) {
    state.rebalanceSim = boot.rebalance_sim;
  }
  if (boot.ai_status && boot.ai_status.processing) {
    state.aiSending = true;
    startAiPolling();
  }

  // Only refresh currently visible secondary tab instead of fanning out 14 requests on first load
  if (["record", "academy", "settings"].includes(state.activeTab)) {
    await ensureTabData(state.activeTab, true);
  } else if (state.loadedTabs) {
    state.loadedTabs.record = false;
    state.loadedTabs.academy = false;
    state.loadedTabs.settings = false;
  }

  try {
    localStorage.setItem("wp_boot_cache_v1", JSON.stringify({
      ts: Date.now(),
      dashboard: state.dashboard,
      accounts: state.accounts,
      holdings: state.holdings,
      watchlist: state.watchlist,
      dca_plans: state.dcaPlans,
      drafts: state.drafts,
      indices: state.indices,
      rebalance_sim: state.rebalanceSim,
    }));
  } catch (_) {}
  document.getElementById("topbarSub").textContent = `个人私有库 · ${state.dashboard.summary.as_of.slice(5)}`;
  const badge = document.getElementById("draftBadge");
  if (state.drafts.length > 0) {
    badge.textContent = state.drafts.length;
    badge.classList.remove("hidden");
  } else {
    badge.classList.add("hidden");
  }
  renderActiveTab();
}

function switchTab(tab) {
  state.activeTab = tab;
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${tab}`));
  renderActiveTab();
  if (["record", "academy", "settings"].includes(tab) && !state.loadedTabs?.[tab]) {
    ensureTabData(tab, false).then(() => {
      if (state.activeTab === tab) renderActiveTab();
    }).catch(() => {});
  }
}

function renderActiveTab() {
  if (!state.dashboard) return;
  if (state.activeTab === "overview") renderOverview();
  if (state.activeTab === "warehouse") renderWarehouse();
  if (state.activeTab === "record") renderRecord();
  if (state.activeTab === "academy") renderAcademy();
  if (state.activeTab === "settings") renderSettings();
}

// ---------- TAB 1: Overview ----------
function renderOverview() {
  const s = state.dashboard.summary;
  const pwdWarn = state.dashboard.settings.password_is_default
    ? `<div class="action-banner warn-strip">
        <div><strong style="font-size:13px;">当前仍为默认密码 (123456)</strong><div class="muted">建议尽快在「我的」中修改访问密码</div></div>
        <button class="btn btn-xs btn-ghost" onclick="switchTab('settings')">去修改</button>
      </div>`
    : "";

  const draftNotice =
    s.pending_drafts_count > 0
      ? `<div class="action-banner">
          <div><strong style="font-size:13px;">小豆草稿箱有 ${s.pending_drafts_count} 笔待核对</strong><div class="muted">核对金额与份额无误后一键正式入账</div></div>
          <button class="btn btn-xs" onclick="goDrafts()">去核对</button>
        </div>`
      : "";

  const emptyGuide =
    s.total_assets === 0
      ? `<div class="card">
          <div class="card-title" style="margin-bottom:6px;">开启你的个人理财成长仓库</div>
          <div class="sec-text" style="margin-bottom:14px;">仓库目前为空。可先加载一份含「能源/PCB研学卡 + 积存金 + 定投 + 小豆草稿」的演示仓库体验，或直接录入真实资产。</div>
          <div class="form-row">
            <button class="btn" onclick="loadDemo()">加载演示仓库</button>
            <button class="btn btn-ghost" onclick="switchTab('record')">录入第一笔</button>
          </div>
        </div>`
      : "";

  const dueDcaHtml = s.due_dca_plans.length
    ? `<div class="card">
        <div class="card-header"><h3 class="card-title">${ICONS.clock} 待执行定投 (${s.due_dca_plans.length})</h3></div>
        ${s.due_dca_plans
          .map(
            (p) => `<div class="list-item" style="display:flex; justify-content:space-between; align-items:center; gap:10px; margin-bottom:8px;">
              <div>
                <div style="font-weight:700;">${esc(p.holding_name)} <span class="pill" style="margin-left:4px;">${esc(p.holding_sector)}</span></div>
                <div class="muted" style="margin-top:2px;">${p.frequency === "monthly" ? `每月 ${p.day_of_period} 日` : `每周 ${p.day_of_period}`} · 计划 ${fmtMoney(p.amount)}</div>
              </div>
              <button class="btn btn-xs" onclick="confirmExecuteDca(${p.id})">一键定投</button>
            </div>`
          )
          .join("")}
      </div>`
    : "";

  const lesson = s.today_lesson;
  const todayLessonCard = lesson
    ? `<div class="card lesson-spotlight">
        <div class="card-header" style="margin-bottom:8px;">
          <span class="pill pill-gold">今日一课 · ${esc(lesson.level)} ${esc(lesson.topic)}</span>
          <span class="muted">进度 ${s.knowledge_stats.mastered}/${s.knowledge_stats.total}</span>
        </div>
        <div style="font-weight:700; font-size:15px; margin-bottom:5px;">${esc(lesson.title)}</div>
        <div class="sec-text" style="margin-bottom:12px;">${esc(lesson.summary.slice(0, 74))}...</div>
        <button class="btn btn-sm btn-soft btn-full" onclick="openKnowledgeDetail(${lesson.id})">花 3 分钟读完并记笔记</button>
      </div>`
    : "";

  const rebalPlan = state.rebalanceSim
    ? state.rebalanceSim.plan
        .map(
          (p) => `<div class="legend-row">
            <span><i class="legend-dot" style="background:${p.color}"></i>${p.label}</span>
            <span class="num"><b class="${p.suggested_add > 0 ? "up" : "muted"}">${fmtMoney(p.suggested_add)}</b> <span class="muted">→ ${p.after_pct}%</span></span>
          </div>`
        )
        .join("")
    : "";

  const eqPct = Math.min(100, s.equity_ratio);
  const eqOver = s.equity_ratio > s.risk_max_equity_pct;
  const alertsHtml = s.alerts
    .map((a) => `<div class="alert-item alert-${a.level}"><strong>${esc(a.title)}</strong>${esc(a.detail)}</div>`)
    .join("");

  const allocRows = s.allocations
    .map(
      (a) => `<div class="legend-row">
        <span><i class="legend-dot" style="background:${a.color}"></i>${a.label}</span>
        <span class="num"><b>${a.actual_pct}%</b> <span class="muted">· ${fmtMoney(a.value, true)}</span></span>
      </div>`
    )
    .join("");

  const idxData = state.indices || { cn: [], us: [], gold: [], sectors: [], boards_up: [], boards_down: [] };
  const renderIdxTiles = (items, modalTab) =>
    items
      .map((x) => {
        const cls = colorClass(x.change_pct);
        const sign = x.change_pct > 0 ? "+" : "";
        return `<div class="index-tile" onclick="openMarketDetail('${modalTab}')">
          <div class="idx-name">${esc(x.name)}</div>
          <div class="idx-price num">${Number(x.price).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 3 })}</div>
          <div class="idx-chg num ${cls}">${sign}${x.change_pct.toFixed(2)}% · ${sign}${x.change.toFixed(2)}</div>
        </div>`;
      })
      .join("");

  const goldStripHtml = idxData.gold?.length
    ? `<div class="indices-section">
        <div class="indices-label">
          <span>实时贵金属（人民币 元/克）</span>
          <span>${esc(idxData.gold[0]?.updated_at || "")}</span>
        </div>
        <div class="indices-grid cols-3-fixed">
          ${idxData.gold
            .map((g, idx) => {
              const cls = colorClass(g.change_pct);
              const sign = g.change_pct > 0 ? "+" : "";
              const dec = g.price < 50 ? 3 : 2;
              const spk = renderMiniSparkSvg(getSparkPoints(g), g.change_pct, "ov_g_" + idx, 24);
              return `<div class="index-tile gold-tile" onclick="openAssetTrendModal('${esc(g.symbol)}', '1d')">
                <div class="idx-name">${esc(g.name)} <span class="muted" style="font-size:10px;">${esc(g.symbol)}</span></div>
                <div class="idx-price num">${Number(g.price).toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec })} <span class="muted" style="font-size:10px; font-weight:500;">${esc(g.unit || "")}</span></div>
                <div class="idx-chg num ${cls}">${sign}${g.change_pct.toFixed(2)}% · ${sign}${g.change.toFixed(dec)}</div>
                <div class="tile-spark-wrap" data-spark-slot="${esc(g.symbol)}">${spk}</div>
              </div>`;
            })
            .join("")}
        </div>
      </div>`
    : "";

  const pinnedSectorItems = getPinnedSectorItems();
  const pinnedColsCls = pinnedSectorItems.length >= 3 ? "cols-3-fixed" : "cols-2-fixed";
  const pinnedSectorStripHtml = idxData.sectors?.length
    ? `<div class="indices-section">
        <div class="indices-label">
          <span>关注板块曲线（与原油同款 · 点击看分时/5年）</span>
          <button type="button" class="btn btn-xs btn-ghost" style="padding:2px 6px;" onclick="openMarketDetail('sectors')">管理关注 (${pinnedSectorItems.length}/6) →</button>
        </div>
        ${pinnedSectorItems.length
          ? `<div class="indices-grid ${pinnedColsCls}">
              ${pinnedSectorItems
                .map((sec, idx) => {
                  const cls = colorClass(sec.change_pct);
                  const sign = sec.change_pct > 0 ? "+" : "";
                  const spk = renderMiniSparkSvg(getSparkPoints(sec), sec.change_pct, "ov_s_" + idx, 24);
                  return `<div class="index-tile sector-curve-tile" onclick="openAssetTrendModal('${esc(sec.symbol)}', '1d', false, 'sectors')">
                    <div class="idx-name">${esc(sec.name)} <span class="muted" style="font-size:10px;">${esc(sec.symbol)}</span></div>
                    <div class="idx-price num ${cls}">${sign}${sec.change_pct.toFixed(2)}% <span class="muted" style="font-size:10px; font-weight:500;">今日</span></div>
                    <div class="idx-chg num" data-sector-1m-slot="${esc(sec.symbol)}">${renderSector1mHtml(sec)}</div>
                    <div class="tile-spark-wrap" data-spark-slot="${esc(sec.symbol)}">${spk}</div>
                  </div>`;
                })
                .join("")}
              ${pinnedSectorItems.length === 1
                ? `<div class="index-tile sector-add-tile" onclick="openMarketDetail('sectors')">
                    <div class="sector-add-plus">+</div>
                    <div class="sector-add-txt">添加更多板块曲线</div>
                    <div class="muted" style="font-size:10px;">支持全部 12 大行业与细分 ETF</div>
                  </div>`
                : ""}
            </div>`
          : `<div class="sector-pin-empty muted" onclick="openMarketDetail('sectors')">暂未钉选关注板块 · 点击前往「行业涨跌」点亮 ☆ 即可显示走势曲线</div>`}
      </div>`
    : "";

  const topSectorsPreview = (idxData.sectors || []).slice(0, 4);
  const sectorStripHtml = topSectorsPreview.length
    ? `<div class="indices-section">
        <div class="indices-label">
          <span>热门行业赛道（点击看走势）</span>
          <button type="button" class="btn btn-xs btn-ghost" style="padding:2px 6px;" onclick="openMarketDetail('sectors')">查看全部行业 →</button>
        </div>
        <div class="indices-grid cols-4">
          ${topSectorsPreview
            .map((sec) => {
              const cls = colorClass(sec.change_pct);
              const sign = sec.change_pct > 0 ? "+" : "";
              return `<div class="index-tile" onclick="openAssetTrendModal('${esc(sec.symbol)}', '1d', false, 'sectors')">
                <div class="idx-name">${esc(sec.name)}</div>
                <div class="idx-chg num ${cls}" style="font-size:13px; margin-top:3px;">${sign}${sec.change_pct.toFixed(2)}%</div>
                <div class="muted" style="font-size:10.5px;">${esc(sec.symbol)} · 曲线 ›</div>
              </div>`;
            })
            .join("")}
        </div>
      </div>`
    : "";

  const indicesCard =
    idxData.gold?.length || idxData.commodities?.length || idxData.cn?.length || idxData.us?.length
      ? `<div class="card market-indices-card">
          <div class="card-header" style="margin-bottom:10px;">
            <h3 class="card-title">${ICONS.trend} 金银铂 · A股 · 美股</h3>
            <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
              <span class="muted" style="font-size:11px;">${esc(idxData.fetched_at || "")}</span>
              <button type="button" class="btn btn-xs btn-soft" onclick="openMarketDetail('gold')">金银铂</button>
              <button type="button" class="btn btn-xs btn-soft" onclick="openMarketDetail('indices')">指数</button>
              <button type="button" class="btn btn-xs btn-soft" onclick="openMarketDetail('sectors')">行业</button>
              <button type="button" class="btn btn-xs btn-ghost" onclick="refreshIndices()">刷新</button>
            </div>
          </div>
          ${goldStripHtml}
          ${idxData.commodities?.length ? `<div class="indices-section">
            <div class="indices-label">
              <span>能源大宗与民生通胀</span>
              <span>${esc(idxData.commodities[0]?.updated_at || "")}</span>
            </div>
            <div class="indices-grid cols-3-fixed">
              ${idxData.commodities
                .map((c, idx) => {
                  const cls = colorClass(c.change_pct);
                  const sign = c.change_pct > 0 ? "+" : "";
                  const dec = c.price >= 1000 ? 0 : (c.price < 10 ? 3 : 2);
                  const spk = renderMiniSparkSvg(getSparkPoints(c), c.change_pct, "ov_c_" + idx, 24);
                  return `<div class="index-tile commodity-tile" onclick="openAssetTrendModal('${esc(c.symbol)}', '1d')">
                    <div class="idx-name">${esc(c.name)} <span class="muted" style="font-size:10px;">${esc(c.symbol)}</span></div>
                    <div class="idx-price num">${Number(c.price).toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec })} <span class="muted" style="font-size:10px; font-weight:500;">${esc(c.unit || "")}</span></div>
                    <div class="idx-chg num ${cls}">${sign}${c.change_pct.toFixed(2)}% · ${sign}${Number(c.change).toFixed(dec)}</div>
                    <div class="tile-spark-wrap" data-spark-slot="${esc(c.symbol)}">${spk}</div>
                  </div>`;
                })
                .join("")}
            </div>
          </div>` : ""}
          ${renderTurnoverBanner(idxData.a_share_turnover)}
          ${idxData.cn?.length ? `<div class="indices-section">
            <div class="indices-label"><span>A股核心指数（含科创50/100）</span><span>${esc(idxData.cn[0]?.updated_at || "")}</span></div>
            <div class="indices-grid cols-3">${renderIdxTiles(idxData.cn.slice(0, 6), "indices")}</div>
          </div>` : ""}
          ${idxData.us?.length ? `<div class="indices-section">
            <div class="indices-label"><span>美股核心指数</span><span>${esc(idxData.us[0]?.updated_at || "")}</span></div>
            <div class="indices-grid cols-4">${renderIdxTiles(idxData.us.slice(0, 4), "indices")}</div>
          </div>` : ""}
          ${pinnedSectorStripHtml}
          ${sectorStripHtml}
        </div>`
      : "";

  document.getElementById("tab-overview").innerHTML = `
    ${pwdWarn}
    ${draftNotice}
    ${emptyGuide}

    <div class="card hero-card" onclick="openAssetBreakdown()">
      <div class="hero-top">
        <button class="hero-eye-btn" onclick="event.stopPropagation(); toggleHideAmounts()">
          <span>${s.track_cash ? "总资产 (CNY)" : "当前在投总市值 (CNY)"}</span>
          ${state.hideAmounts ? ICONS.eyeOff : ICONS.eye}
        </button>
        <div style="display:flex; align-items:center; gap:6px;">
          <span class="hero-day-pill num ${colorClass(s.has_intraday_est ? s.est_day_profit : s.day_profit)}" style="cursor:pointer;" onclick="event.stopPropagation(); openAssetBreakdown('day')" title="${s.has_intraday_est ? `含盘中估值（已确认官方 ${fmtSigned(s.day_profit, "", true)}）` : "今日已确认盈亏"}">${s.has_intraday_est ? "今日估 " + fmtSigned(s.est_day_profit, "", true) : "今日 " + fmtSigned(s.day_profit, "", true)}</span>
          <span class="hero-day-pill">分布 →</span>
        </div>
      </div>
      <div class="hero-value num">${fmtMoney(s.total_assets, true)}</div>
      <div class="hero-kpi-grid">
        <div class="hero-kpi">
          <div class="k-label">净投入本金</div>
          <div class="k-val num">${fmtMoney(s.net_principal, true)}</div>
          <div class="k-sub">${s.track_cash ? "现金 " + fmtMoney(s.total_cash, true) : "在投标的 " + (s.holdings_count || 0) + " 只"}</div>
        </div>
        <div class="hero-kpi">
          <div class="k-label">累计总盈亏</div>
          <div class="k-val num ${colorClass(s.total_profit)}">${fmtSigned(s.total_profit, "", true)}</div>
          <div class="k-sub num ${colorClass(s.total_return_pct)}">${fmtSigned(s.total_return_pct, "%")}</div>
        </div>
        <div class="hero-kpi">
          <div class="k-label">XIRR 年化</div>
          <div class="k-val num ${s.xirr_pct !== null ? colorClass(s.xirr_pct) : ""}">${s.xirr_pct !== null ? fmtSigned(s.xirr_pct, "%") : "暂不年化"}</div>
          <div class="k-sub num">${s.xirr_pct !== null ? "回撤 " + s.max_drawdown_pct + "%" : "持有" + (s.holding_span_days || 0) + "天(<90天) · 回撤" + s.max_drawdown_pct + "%"}</div>
        </div>
      </div>
    </div>

    ${indicesCard}
    ${dueDcaHtml}

    <div class="card">
      <div class="card-header">
        <h3 class="card-title">${ICONS.trend} 成长与每日收益</h3>
        <div style="display:flex; gap:5px; flex-wrap:wrap;">
          <button class="btn btn-xs ${state.chartMode === "asset" ? "" : "btn-ghost"}" onclick="setChartMode('asset')">资产/本金</button>
          <button class="btn btn-xs ${state.chartMode === "nav" ? "" : "btn-ghost"}" onclick="setChartMode('nav')">个人净值</button>
          <button class="btn btn-xs ${state.chartMode === "daily" ? "" : "btn-ghost"}" onclick="setChartMode('daily')">每日收益</button>
        </div>
      </div>
      <div>${state.chartMode === "daily" ? renderDailyProfitBarSVG(buildDailyProfitRows(s), { maxBars: 24 }) : renderGrowthSVG(s.snapshots, state.chartMode)}</div>
      ${(() => {
        const dRows = buildDailyProfitRows(s);
        const recent = dRows.slice(-24);
        const winCnt = recent.filter((r) => r.pnl > 0).length;
        const lossCnt = recent.filter((r) => r.pnl < 0).length;
        const sumPnl = recent.reduce((acc, r) => acc + r.pnl, 0);
        const winRate = winCnt + lossCnt > 0 ? Math.round((winCnt / (winCnt + lossCnt)) * 100) : 0;
        const tipTxt = state.chartMode === "daily"
          ? `近${recent.length}日：红${winCnt}天 / 绿${lossCnt}天 (胜率${winRate}%) · 合计 ${fmtSigned(sumPnl, "", true)}`
          : state.chartMode === "asset"
            ? "蓝实线为总资产，灰虚线为累计投入本金"
            : "基金单位净值法（基准 1.000），剔除加仓干扰衡量真实投资水平";
        return `<div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; margin-top:8px;">
          <span class="muted" style="font-size:11.5px;">${tipTxt}</span>
          <button type="button" class="btn btn-xs btn-soft" onclick="openAssetBreakdown('calendar')">收益日历与明细 →</button>
        </div>`;
      })()}
    </div>

    <div class="card">
      <div class="card-header">
        <h3 class="card-title">${ICONS.pie} 资产类别分布</h3>
        <span class="muted">权益占比 ${s.equity_ratio}%</span>
      </div>
      <div class="donut-layout">
        ${renderDonutSVG(s.allocations)}
        <div class="donut-legend">${allocRows}</div>
      </div>
    </div>
  `;
  ensureCommoditySparksLoaded();
}

window.toggleHideAmounts = () => {
  state.hideAmounts = !state.hideAmounts;
  localStorage.setItem("wp_hide", state.hideAmounts ? "1" : "0");
  renderOverview();
};
window.setChartMode = (m) => { state.chartMode = m; renderOverview(); };
window.goDrafts = () => { state.recordSub = "drafts"; switchTab("record"); };
window.runRebalanceCalc = async () => {
  const val = Number(document.getElementById("rebalCashInput").value || 0);
  state.rebalanceSim = await api(`/api/rebalance/simulate?new_cash=${val}`);
  renderOverview();
};
window.confirmExecuteDca = (planId) => {
  const p = state.dcaPlans.find((x) => x.id === planId);
  if (!p) return;
  openModal(
    `执行定投 · ${p.holding_name}`,
    `<form id="execDcaForm">
      <div class="form-row">
        <div class="form-group"><label>本次投入金额 (¥)</label><input type="number" step="0.01" name="amount" value="${p.amount}" required /></div>
        <div class="form-group"><label>成交净值/价格</label><input type="number" step="0.0001" name="price" value="${p.holding_price}" required /></div>
      </div>
      <div class="form-group"><label>资金来源</label>
        <select name="as_new_principal"><option value="1">新投入资金（计入新增本金）</option><option value="0">从账户闲置现金扣款</option></select>
      </div>
      <button type="submit" class="btn btn-full">确认定投入账</button>
    </form>`
  );
  document.getElementById("execDcaForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api(`/api/dca-plans/${planId}/execute`, {
        method: "POST",
        body: JSON.stringify({ amount: Number(fd.get("amount")), price: Number(fd.get("price")), as_new_principal: fd.get("as_new_principal") === "1" }),
      });
      closeModal();
      toast("定投已入账");
      await refreshAll();
    } catch (err) { toast(err.message); }
  };
};

// ---------- TAB 2: Warehouse ----------
function renderWarehouse() {
  const activeHoldings = state.holdings.filter((h) => h.shares > 0);
  const subBar = `<div class="seg-tabs">
    <button class="seg-btn ${state.warehouseSub === "holdings" ? "active" : ""}" onclick="setWarehouseSub('holdings')">正式持仓 (${activeHoldings.length})</button>
    <button class="seg-btn ${state.warehouseSub === "watchlist" ? "active" : ""}" onclick="setWarehouseSub('watchlist')">板块研学与模拟 (${state.watchlist.length})</button>
  </div>`;

  if (state.warehouseSub === "holdings") {
    const accCards = state.accounts
      .map(
        (a) => `<div class="account-card" onclick="openEditAccount(${a.id})">
          <div style="font-weight:700; font-size:13px;">${esc(a.name)}</div>
          <div class="num" style="font-size:17px; font-weight:800; margin:6px 0 2px;">${fmtMoney(a.total_value, true)}</div>
          <div class="muted">闲置现金 ${fmtMoney(a.cash_balance, true)}</div>
        </div>`
      )
      .join("");

    const sectors = ["全部", ...new Set(activeHoldings.map((h) => h.sector))];
    const secChips = sectors
      .map((sec) => `<button class="chip ${state.sectorFilter === sec ? "active" : ""}" onclick="setSectorFilter('${esc(sec)}')">${esc(sec)}</button>`)
      .join("");
    const filtered = state.sectorFilter === "全部" ? activeHoldings : activeHoldings.filter((h) => h.sector === state.sectorFilter);

    const holdingCards = filtered.length
      ? filtered
          .map(
            (h) => {
              const isGoldSpot = h.market === "manual" && (h.category === "gold" || h.unit_label === "克");
              const priceDecimals = h.unit_label === "克" ? 2 : 4;
              const priceTag = h.price_is_today
                ? `现价 ${Number(h.current_price).toFixed(priceDecimals)} (今日 <b class="${colorClass(h.day_pct)}">${fmtSigned(h.day_pct, "%")}</b>)`
                : h.est_day_pct !== null && h.est_day_pct !== undefined
                  ? `盘中估 ${Number(h.est_price || h.current_price).toFixed(priceDecimals)} (<b class="${colorClass(h.est_day_pct)}">${fmtSigned(h.est_day_pct, "%")}</b>)`
                  : `净值 ${Number(h.current_price).toFixed(priceDecimals)} (${h.price_date ? esc(h.price_date.slice(5)) : "最新"} <b class="${colorClass(h.latest_day_pct ?? h.day_pct)}">${fmtSigned(h.latest_day_pct ?? h.day_pct, "%")}</b>)`;
              const holdPill =
                h.holding_days !== null && h.holding_days !== undefined
                  ? h.unit_label === "份"
                    ? Number(h.locked_7d_shares || 0) > 0.01
                      ? `<span class="pill" style="background:rgba(245,158,11,0.14); color:#b45309;">持有${h.holding_days}天 · ${Number(h.locked_7d_shares).toFixed(1)}份待满7天(${String(h.next_free_7d_date || "").slice(5)}免1.5%)</span>`
                      : `<span class="pill pill-down">持有${h.holding_days}天 · 已满7天免赎回费</span>`
                    : `<span class="pill">持有${h.holding_days}天</span>`
                  : "";
              const subTagPills = (h.sub_tags || "")
                .split(/[,，、;；]+/)
                .map((t) => t.trim())
                .filter(Boolean)
                .map((t) => `<span class="pill" style="background:var(--surface-subtle); color:var(--text-secondary);">${esc(t)}</span>`)
                .join("");
              return `<div class="list-item clickable" onclick="openEditHolding(${h.id})">
              <div class="list-top">
                <div>
                  <div style="font-weight:700; font-size:15px;">${esc(h.name)} <span class="muted num">${esc(h.code)}</span></div>
                  <div style="margin-top:5px; display:flex; gap:5px; flex-wrap:wrap;">
                    <span class="pill pill-primary">#${esc(h.sector)}</span>
                    ${subTagPills}
                    <span class="pill">${esc(h.account_name)}</span>
                    ${holdPill}
                    ${isGoldSpot ? `<span class="pill pill-gold">Au99.99参考·不含点差</span>` : ""}
                  </div>
                </div>
                <div style="text-align:right;">
                  <div class="num" style="font-weight:800; font-size:15px;">${fmtMoney(h.market_value, true)}</div>
                  <span class="pill ${h.unrealized_pnl >= 0 ? "pill-up" : "pill-down"} num" style="margin-top:4px;">
                    ${fmtSigned(h.unrealized_pnl, "", true)} (${fmtSigned(h.unrealized_pnl_pct, "%")})
                  </span>
                </div>
              </div>
              <div class="muted divider-top num" style="display:flex; justify-content:space-between; font-size:11.5px; gap:8px; flex-wrap:wrap;">
                <span>持有 ${Number(h.shares).toFixed(2)}${esc(h.unit_label)} · 买入 ${fmtMoney(h.cost_value ?? (h.shares * h.avg_cost), true)} (均价 ${Number(h.avg_cost).toFixed(priceDecimals)})</span>
                <span>${priceTag}</span>
              </div>
              ${(h.thesis || "").trim() ? `<div class="muted" style="margin-top:6px;">备注：${esc(h.thesis)}</div>` : ""}
            </div>`;
            }
          )
          .join("")
      : `<div class="muted" style="text-align:center; padding:26px 0;">暂无持仓，可去「记账」录入或让小豆帮您直接编辑导入</div>`;

    document.getElementById("tab-warehouse").innerHTML = `
      ${subBar}
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${ICONS.wallet} 资金账户</h3>
          <button class="btn btn-xs btn-ghost" onclick="openCreateAccount()">新增账户</button>
        </div>
        <div class="scroll-x">${accCards}</div>
      </div>
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${ICONS.layers} 基金与黄金持仓</h3>
          <button class="btn btn-xs" onclick="openCreateHolding()">新增标的</button>
        </div>
        <div class="chip-group" style="margin-bottom:12px;">${secChips}</div>
        ${holdingCards}
      </div>
    `;
  } else {
    const wCards = state.watchlist.length
      ? state.watchlist
          .map((w) => {
            const pctHigh = w.year_percentile !== null && w.year_percentile >= 80;
            const simText = w.sim_enabled
              ? `0 元模拟观察中（${w.sim_start_date} @ ${w.sim_entry_price}）：<b class="${colorClass(w.sim_pnl_pct)} num">${w.sim_pnl_pct !== null ? fmtSigned(w.sim_pnl_pct, "%") : "计算中"}</b>`
              : `暂未开启 0 元纸面模拟`;
            return `<div class="list-item">
              <div class="list-top">
                <div>
                  <span class="pill pill-primary">#${esc(w.sector)}</span>
                  <span class="pill" style="margin-left:4px;">${esc(w.cycle_type)}</span>
                  <div style="font-weight:700; font-size:15px; margin-top:5px;">${esc(w.name)} <span class="muted num">${esc(w.code)}</span></div>
                </div>
                <div style="text-align:right;">
                  <div class="num" style="font-weight:800; font-size:15px;">${w.current_price ? Number(w.current_price).toFixed(4) : "--"}</div>
                  <div class="muted">目标位 ${w.target_entry_price || "未设"}</div>
                </div>
              </div>

              <div class="step-row">
                <div class="step-box ${w.step_card_done ? "done" : ""}">1.研学卡</div>
                <div class="step-box ${w.step_risk_checked ? "done" : ""}">2.1年排雷</div>
                <div class="step-box ${w.sim_enabled ? "done" : ""}">3.模拟期</div>
                <div class="step-box ${w.status === "entered" ? "done" : ""}">4.试水仓</div>
              </div>

              ${w.plain_intro ? `<div class="sec-text" style="margin-bottom:5px;"><b>核心逻辑：</b>${esc(w.plain_intro)}</div>` : ""}
              ${w.key_indicators ? `<div class="muted" style="margin-bottom:4px;"><b>观察硬指标：</b>${esc(w.key_indicators)}</div>` : ""}
              ${w.main_risks ? `<div class="muted up" style="margin-bottom:4px;"><b>主要风险：</b>${esc(w.main_risks)}</div>` : ""}

              <div class="risk-meter">
                <div class="risk-cell">
                  <div class="muted" style="font-size:10.5px;">近 1 年涨跌</div>
                  <div class="num ${colorClass(w.year_return_pct)}" style="font-weight:700; margin-top:2px;">${w.year_return_pct !== null ? fmtSigned(w.year_return_pct, "%") : "待体检"}</div>
                </div>
                <div class="risk-cell">
                  <div class="muted" style="font-size:10.5px;">最大回撤</div>
                  <div class="num warn" style="font-weight:700; margin-top:2px;">${w.year_max_drawdown_pct !== null ? "-" + w.year_max_drawdown_pct + "%" : "待体检"}</div>
                </div>
                <div class="risk-cell">
                  <div class="muted" style="font-size:10.5px;">1 年分位</div>
                  <div class="num ${pctHigh ? "up" : "down"}" style="font-weight:700; margin-top:2px;">${w.year_percentile !== null ? w.year_percentile + "%" : "待体检"}</div>
                </div>
              </div>

              <div class="muted divider-top" style="margin-bottom:10px;">${simText}</div>
              <div style="display:grid; grid-template-columns:1fr 1fr; gap:7px;">
                <button class="btn btn-xs btn-ghost" onclick="analyzeWatchlist1Y(${w.id})">近 1 年排雷体检</button>
                <button class="btn btn-xs btn-ghost" onclick="toggleSimWatchlist(${w.id})">${w.sim_enabled ? "重置模拟起点" : "0 元模拟观察"}</button>
                <button class="btn btn-xs btn-soft" onclick="copySectorPrompt('${esc(w.sector)}')">复制外部研学提示词</button>
                <button class="btn btn-xs" onclick="openPromoteWatchlist(${w.id})">闯关试水进场</button>
              </div>
            </div>`;
          })
          .join("")
      : `<div class="muted" style="text-align:center; padding:26px 0;">遇到不懂的板块（如能源、PCB），先加入研学池，学懂排雷后再决定是否试水</div>`;

    document.getElementById("tab-warehouse").innerHTML = `
      ${subBar}
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${ICONS.spark} 板块研学与模拟观察</h3>
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <button class="btn btn-xs btn-soft" onclick="openExternalPromptModal()">外部 AI 提示词</button>
            <button class="btn btn-xs btn-soft" onclick="openExternalJsonImport()">JSON 导入</button>
            <button class="btn btn-xs" onclick="openCreateWatchlist()">探索新板块</button>
          </div>
        </div>
        <div class="muted" style="margin-bottom:12px;">可复制提示词让 ChatGPT / Claude / DeepSeek 深度分析后，再把返回的 JSON 一键导入观察池并自动 1 年排雷。</div>
        ${wCards}
      </div>
    `;
  }
}

window.setWarehouseSub = (sub) => { state.warehouseSub = sub; renderWarehouse(); };
window.setSectorFilter = (sec) => { state.sectorFilter = sec; renderWarehouse(); };

window.openCreateWatchlist = () => {
  openModal(
    "探索新板块（先研学排雷）",
    `<form id="watchForm">
      <div class="form-row">
        <div class="form-group"><label>细分板块名</label><input type="text" name="sector" placeholder="如 能源 / PCB / 有色" required /></div>
        <div class="form-group"><label>周期属性</label>
          <select name="cycle_type"><option value="强周期+高股息">强周期+高股息</option><option value="高弹性成长景气">高弹性成长景气</option><option value="稳健防守">稳健防守</option></select>
        </div>
      </div>
      <div class="form-group">
        <label>代表 ETF/基金代码（用于拉近 1 年回撤与分位）</label>
        <div class="inline-input-btn">
          <input type="text" id="wCode" name="code" placeholder="如 159930 或 515050" />
          <button type="button" class="btn btn-sm btn-ghost" onclick="lookupWatchCode()">查行情</button>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>标的名称</label><input type="text" id="wName" name="name" required /></div>
        <div class="form-group"><label>行情源</label><select id="wMarket" name="market"><option value="cn_etf">场内 ETF</option><option value="cn_fund">场外基金</option></select></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>现价</label><input type="number" step="0.0001" id="wPrice" name="current_price" value="0" /></div>
        <div class="form-group"><label>心理目标进场价</label><input type="number" step="0.0001" name="target_entry_price" placeholder="选填" /></div>
      </div>
      <div class="form-group"><label>人话逻辑（可先留空由小豆补充）</label><textarea name="plain_intro" rows="2"></textarea></div>
      <div class="form-group"><label>核心观察硬指标</label><input type="text" name="key_indicators" /></div>
      <div class="form-group"><label>主要风险与历史大坑</label><input type="text" name="main_risks" /></div>
      <button type="submit" class="btn btn-full">加入研学观察池</button>
    </form>`
  );
  document.getElementById("watchForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api("/api/watchlist", {
        method: "POST",
        body: JSON.stringify({
          sector: fd.get("sector"), code: fd.get("code") || "", name: fd.get("name"),
          market: fd.get("market"), cycle_type: fd.get("cycle_type"),
          current_price: Number(fd.get("current_price") || 0),
          target_entry_price: fd.get("target_entry_price") ? Number(fd.get("target_entry_price")) : null,
          plain_intro: fd.get("plain_intro") || "", key_indicators: fd.get("key_indicators") || "", main_risks: fd.get("main_risks") || "",
        }),
      });
      closeModal();
      toast("已加入板块研学观察池");
      await refreshAll();
    } catch (err) { toast(err.message); }
  };
};

window.lookupWatchCode = async () => {
  const c = document.getElementById("wCode").value.trim();
  if (!c) return toast("请输入 6 位代码");
  try {
    const q = await api(`/api/market/lookup?code=${encodeURIComponent(c)}&market=auto`);
    document.getElementById("wName").value = q.name || c;
    document.getElementById("wPrice").value = q.current_price;
    if (q.detected_market) document.getElementById("wMarket").value = q.detected_market;
    toast(`已获取：${q.name} (${q.current_price})`);
  } catch (err) { toast(err.message); }
};

window.analyzeWatchlist1Y = async (id) => {
  toast("正在拉取近 1 年历史行情做排雷体检...");
  try {
    const res = await api(`/api/watchlist/${id}/analyze-1y`, { method: "POST" });
    toast(`体检完成：1 年回撤 -${res.stats.year_max_drawdown_pct}%，分位 ${res.stats.year_percentile}%`);
    await refreshAll();
  } catch (err) { toast(err.message); }
};

window.toggleSimWatchlist = async (id) => {
  const w = state.watchlist.find((x) => x.id === id);
  if (!w) return;
  if (!w.current_price || w.current_price <= 0) return toast("请先点「近 1 年排雷体检」获取现价");
  await api(`/api/watchlist/${id}`, {
    method: "PATCH",
    body: JSON.stringify({ sim_enabled: 1, sim_start_date: new Date().toISOString().slice(0, 10), sim_entry_price: w.current_price, sim_amount: 1000, status: "simulating" }),
  });
  toast(`已开启 0 元模拟建仓（虚拟 ¥1,000 @ ${w.current_price}）`);
  await refreshAll();
};

window.copySectorPrompt = async (sector) => {
  const res = await api(`/api/watchlist/sector-prompt?sector=${encodeURIComponent(sector)}`);
  try {
    await navigator.clipboard.writeText(res.prompt);
    toast(`已复制【${sector}】外部 AI 研学提示词，发给强模型后点「JSON 导入」即可入库`);
  } catch {
    openPromptPreviewModal(`【${sector}】外部 AI 研学提示词`, res.prompt);
  }
};

window.openPromoteWatchlist = (id) => {
  const w = state.watchlist.find((x) => x.id === id);
  if (!w) return;
  const accOpts = state.accounts.map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join("");
  openModal(
    `进场前风控 3 问 · ${w.name}`,
    `<form id="promoteForm">
      <div class="alert-item alert-warning">
        <strong>请先确认 3 条试水纪律：</strong>
        <label style="display:block; margin:6px 0;"><input type="checkbox" required /> 已知晓其近 1 年最大回撤（${w.year_max_drawdown_pct ? "-" + w.year_max_drawdown_pct + "%" : "待体检"}），能承受浮亏</label>
        <label style="display:block; margin:6px 0;"><input type="checkbox" required /> 闲钱小额试水，不超单板块建议上限（≤ ${w.suggested_max_pct}%）</label>
        <label style="display:block; margin:6px 0;"><input type="checkbox" required /> 分批金字塔建仓，绝不一笔梭哈</label>
      </div>
      <div class="form-group"><label>买入账户</label><select name="account_id">${accOpts}</select></div>
      <div class="form-row">
        <div class="form-group"><label>首笔试水金额 (¥)</label><input type="number" step="0.01" name="amount" value="500" required /></div>
        <div class="form-group"><label>成交单价</label><input type="number" step="0.0001" name="price" value="${w.current_price || 1}" required /></div>
      </div>
      <button type="submit" class="btn btn-full">通过闯关 · 转为正式持仓</button>
    </form>`
  );
  document.getElementById("promoteForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api(`/api/watchlist/${id}/promote`, {
        method: "POST",
        body: JSON.stringify({ account_id: Number(fd.get("account_id")), amount: Number(fd.get("amount")), price: Number(fd.get("price")), as_new_principal: true, checklist_confirmed: true }),
      });
      closeModal();
      toast("已转为正式持仓");
      state.warehouseSub = "holdings";
      await refreshAll();
    } catch (err) { toast(err.message); }
  };
};

window.openCreateAccount = () => {
  openModal(
    "新增资金账户",
    `<form id="accForm">
      <div class="form-group"><label>账户名称</label><input type="text" name="name" placeholder="如：招商银行 / 支付宝 / 东方财富" required /></div>
      <div class="form-row">
        <div class="form-group"><label>类型</label><select name="account_type"><option value="cash_fixed">银行/现金/积存金</option><option value="fund">场外基金平台</option><option value="etf">场内 ETF 券商</option></select></div>
        <div class="form-group"><label>初始现金余额 (¥)</label><input type="number" step="0.01" name="cash_balance" value="0" /></div>
      </div>
      <div class="form-group"><label>备注</label><input type="text" name="note" /></div>
      <button type="submit" class="btn btn-full">保存账户</button>
    </form>`
  );
  document.getElementById("accForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api("/api/accounts", { method: "POST", body: JSON.stringify({ name: fd.get("name"), account_type: fd.get("account_type"), cash_balance: Number(fd.get("cash_balance") || 0), note: fd.get("note") || "" }) });
      closeModal(); toast("账户已创建"); await refreshAll();
    } catch (err) { toast(err.message); }
  };
};

window.openEditAccount = (id) => {
  const a = state.accounts.find((x) => x.id === id);
  if (!a) return;
  openModal(
    `编辑账户 · ${a.name}`,
    `<form id="editAccForm">
      <div class="form-group"><label>账户名称</label><input type="text" name="name" value="${esc(a.name)}" required /></div>
      <div class="form-group"><label>当前闲置现金余额 (¥)</label><input type="number" step="0.01" name="cash_balance" value="${a.cash_balance}" /></div>
      <div class="form-group"><label>备注</label><input type="text" name="note" value="${esc(a.note)}" /></div>
      <button type="submit" class="btn btn-full">保存更新</button>
    </form>`
  );
  document.getElementById("editAccForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    await api(`/api/accounts/${id}`, { method: "PUT", body: JSON.stringify({ name: fd.get("name"), account_type: a.account_type, cash_balance: Number(fd.get("cash_balance") || 0), note: fd.get("note") || "" }) });
    closeModal(); toast("账户已更新"); await refreshAll();
  };
};

window.openCreateHolding = () => {
  const accOpts = state.accounts.map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join("");
  const catOpts = CATEGORIES.map((c) => `<option value="${c.key}">${c.label}</option>`).join("");
  const secData = (state.dashboard.settings.preset_sectors || []).map((s) => `<option value="${esc(s)}">`).join("");
  openModal(
    "新增基金/固收/积存金",
    `<form id="holdForm">
      <div class="form-group">
        <label>代码（6 位基金/ETF 代码，或自定义如 GOLD_ACC）</label>
        <div class="inline-input-btn">
          <input type="text" id="hCode" name="code" placeholder="如 510300 / 000171 / GOLD_ACC" required />
          <button type="button" class="btn btn-sm btn-ghost" onclick="lookupIntoModal()">自动查价</button>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>名称</label><input type="text" id="hName" name="name" required /></div>
        <div class="form-group"><label>现价/净值</label><input type="number" step="0.0001" id="hPrice" name="current_price" value="1" /></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>资产大类</label><select name="category">${catOpts}</select></div>
        <div class="form-group"><label>一级分类</label><input type="text" name="sector" list="secList" value="成长宽基(双创)" /><datalist id="secList">${secData}</datalist></div>
      </div>
      <div class="form-group"><label>二级属性标签（选填，逗号分隔，如：偏半导体,主动混合）</label><input type="text" name="sub_tags" placeholder="可留空" /></div>
      <div class="form-row">
        <div class="form-group"><label>行情源</label><select id="hMarket" name="market"><option value="cn_fund">场外基金</option><option value="cn_etf">场内 ETF</option><option value="manual">手动/积存金</option></select></div>
        <div class="form-group"><label>单位</label><select name="unit_label"><option value="份">份</option><option value="克">克（积存金）</option></select></div>
      </div>
      <div class="form-group"><label>所属账户</label><select name="account_id">${accOpts}</select></div>
      <div class="form-group"><label>备注（选填）</label><textarea name="thesis" rows="2" placeholder="选填，不填则留空"></textarea></div>
      <button type="submit" class="btn btn-full">加入仓库</button>
    </form>`
  );
  document.getElementById("holdForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api("/api/holdings", {
        method: "POST",
        body: JSON.stringify({
          code: fd.get("code"), name: fd.get("name"), category: fd.get("category"), sector: fd.get("sector") || "其他主题",
          sub_tags: fd.get("sub_tags") || "",
          market: fd.get("market"), unit_label: fd.get("unit_label"), account_id: Number(fd.get("account_id")),
          current_price: Number(fd.get("current_price") || 0), thesis: fd.get("thesis") || "",
        }),
      });
      closeModal(); toast("标的已加入仓库"); await refreshAll();
    } catch (err) { toast(err.message); }
  };
};

window.lookupIntoModal = async () => {
  const code = document.getElementById("hCode").value.trim();
  if (!code) return toast("请输入 6 位代码");
  try {
    const q = await api(`/api/market/lookup?code=${encodeURIComponent(code)}&market=auto`);
    document.getElementById("hName").value = q.name || code;
    document.getElementById("hPrice").value = q.current_price;
    if (q.detected_market) document.getElementById("hMarket").value = q.detected_market;
    toast(`已获取：${q.name} (${q.current_price})`);
  } catch (err) { toast(err.message); }
};

window.openEditHolding = (id) => {
  const h = state.holdings.find((x) => x.id === id);
  if (!h) return;
  const catOpts = CATEGORIES.map((c) => `<option value="${c.key}" ${c.key === h.category ? "selected" : ""}>${c.label}</option>`).join("");
  openModal(
    `编辑持仓 · ${h.name}`,
    `<form id="editHoldForm">
      <div class="form-row">
        <div class="form-group"><label>持有份额(${esc(h.unit_label)})</label><input type="number" step="0.0001" name="shares" value="${h.shares}" /></div>
        <div class="form-group"><label>成本均价</label><input type="number" step="0.0001" name="avg_cost" value="${h.avg_cost}" /></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>最新价/净值</label><input type="number" step="0.0001" name="current_price" value="${h.current_price}" /></div>
        <div class="form-group"><label>一级分类</label><input type="text" name="sector" value="${esc(h.sector)}" /></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>资产大类</label><select name="category">${catOpts}</select></div>
        <div class="form-group"><label>名称</label><input type="text" name="name" value="${esc(h.name)}" required /></div>
      </div>
      <div class="form-group"><label>二级属性标签（选填，逗号分隔，如 偏半导体,主动混合）</label><input type="text" name="sub_tags" value="${esc(h.sub_tags || "")}" placeholder="可留空" /></div>
      <div class="form-group"><label>备注（选填）</label><textarea name="thesis" rows="2" placeholder="选填，不填则留空">${esc(h.thesis)}</textarea></div>
      <div class="form-row">
        <div class="form-group"><label>止盈线 (%)</label><input type="number" name="stop_profit_pct" value="${h.stop_profit_pct ?? ""}" /></div>
        <div class="form-group"><label>回撤警报线 (%)</label><input type="number" name="stop_loss_pct" value="${h.stop_loss_pct ?? ""}" /></div>
      </div>
      <div class="form-row">
        <button type="submit" class="btn">保存修改</button>
        <button type="button" class="btn btn-danger-soft" onclick="deleteHoldingItem(${h.id})">删除该标的</button>
      </div>
    </form>`
  );
  document.getElementById("editHoldForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    await api(`/api/holdings/${id}`, {
      method: "PATCH",
      body: JSON.stringify({
        name: fd.get("name"), shares: Number(fd.get("shares")), avg_cost: Number(fd.get("avg_cost")),
        current_price: Number(fd.get("current_price")), category: fd.get("category"), sector: fd.get("sector"),
        sub_tags: fd.get("sub_tags") || "",
        thesis: fd.get("thesis") || "",
        stop_profit_pct: fd.get("stop_profit_pct") !== "" ? Number(fd.get("stop_profit_pct")) : null,
        stop_loss_pct: fd.get("stop_loss_pct") !== "" ? Number(fd.get("stop_loss_pct")) : null,
      }),
    });
    closeModal(); toast("持仓已更新"); await refreshAll();
  };
};

window.deleteHoldingItem = async (id) => {
  if (!confirm("确定从仓库删除这只持仓标的吗？")) return;
  try {
    await api(`/api/holdings/${id}`, { method: "DELETE" });
    closeModal(); toast("已删除持仓"); await refreshAll();
  } catch (err) { toast(err.message); }
};

// ---------- TAB 3: Record & AI Draft Box ----------
function renderRecord() {
  const subBar = `<div class="seg-tabs">
    <button class="seg-btn ${state.recordSub === "manual" ? "active" : ""}" onclick="setRecordSub('manual')">记一笔与流水</button>
    <button class="seg-btn ${state.recordSub === "drafts" ? "active" : ""}" onclick="setRecordSub('drafts')">小豆草稿箱 (${state.drafts.length})</button>
  </div>`;

  if (state.recordSub === "drafts") {
    const draftCards = state.drafts.length
      ? state.drafts
          .map(
            (d) => `<div class="list-item">
              <div class="list-top">
                <div>
                  <span class="pill pill-primary">${esc(d.source)}</span>
                  <span class="pill" style="margin-left:4px;">${ACTION_LABELS[d.action] || d.action}</span>
                  <div style="font-weight:700; margin-top:5px;">${esc(d.holding_name || d.account_name)} <span class="muted num">${esc(d.holding_code)}</span></div>
                </div>
                <div style="text-align:right;">
                  <div class="num" style="font-weight:800; font-size:15px;">${fmtMoney(d.amount)}</div>
                  <div class="muted">${d.trade_date}</div>
                </div>
              </div>
              <div class="muted" style="margin-top:6px;">账户 ${esc(d.account_name)} · #${esc(d.sector)} · 单价 ${d.price}</div>
              ${d.reason ? `<div class="muted" style="margin-top:4px;">理由：${esc(d.reason)}</div>` : ""}
              <div class="form-row" style="margin-top:12px;">
                <button class="btn btn-sm btn-success" onclick="openApproveDraft(${d.id})">核对并入账</button>
                <button class="btn btn-sm btn-ghost" onclick="rejectDraftItem(${d.id})">丢弃草稿</button>
              </div>
            </div>`
          )
          .join("")
      : `<div class="muted" style="text-align:center; padding:28px 0;">草稿箱为空。把支付宝/天天基金截图发给小豆，解析后会推送到这里等你确认。</div>`;

    document.getElementById("tab-record").innerHTML = `${subBar}<div class="card"><div class="card-header"><h3 class="card-title">小豆待核对草稿箱</h3></div>${draftCards}</div>`;
    return;
  }

  const today = new Date().toISOString().slice(0, 10);
  const accOpts = state.accounts.map((a) => `<option value="${a.id}">${esc(a.name)} (现金 ${fmtMoney(a.cash_balance)})</option>`).join("");
  const holdOpts = [
    `<option value="">-- 新建基金/积存金标的 --</option>`,
    ...state.holdings.map((h) => `<option value="${h.id}">${esc(h.name)} (${esc(h.code)}) · 现价 ${h.current_price}</option>`),
  ].join("");
  const catOpts = CATEGORIES.map((c) => `<option value="${c.key}">${c.label}</option>`).join("");
  const txList = state.transactions.length
    ? state.transactions
        .slice(0, 20)
        .map((t) => {
          const target = t.holding_name ? `${t.holding_name} (${t.holding_code})` : t.account_name;
          return `<div class="list-item clickable" onclick="openEditTxModal(${t.id})">
            <div class="list-top">
              <div><span class="pill">${ACTION_LABELS[t.action] || t.action}</span> <b style="margin-left:5px;">${esc(target)}</b></div>
              <div class="num" style="font-weight:700;">${fmtMoney(t.amount, true)}</div>
            </div>
            <div class="muted" style="margin-top:6px; display:flex; justify-content:space-between;">
              <span>${t.trade_date}${t.shares > 0 ? ` · ${Number(t.shares).toFixed(2)}份 @ ${Number(t.price).toFixed(4)}` : ""}</span>
              ${t.realized_pnl ? `<span class="num ${colorClass(t.realized_pnl)}">实现 ${fmtSigned(t.realized_pnl)}</span>` : "<span>编辑</span>"}
            </div>
            ${t.reason ? `<div class="muted" style="margin-top:4px;">备注：${esc(t.reason)}</div>` : ""}
          </div>`;
        })
        .join("")
    : `<div class="muted" style="text-align:center; padding:18px 0;">暂无交易流水</div>`;

  document.getElementById("tab-record").innerHTML = `
    ${subBar}
    <div class="card">
      <div class="card-header"><h3 class="card-title">记录一笔投资操作</h3></div>
      <form id="txForm">
        <div class="seg-tabs" id="actionTabs">
          <button type="button" class="seg-btn active" data-act="buy" onclick="pickAction('buy')">买入定投</button>
          <button type="button" class="seg-btn" data-act="sell" onclick="pickAction('sell')">卖出减仓</button>
          <button type="button" class="seg-btn" data-act="deposit" onclick="pickAction('deposit')">转入本金</button>
          <button type="button" class="seg-btn" data-act="withdraw" onclick="pickAction('withdraw')">转出资金</button>
          <button type="button" class="seg-btn" data-act="dividend" onclick="pickAction('dividend')">分红利息</button>
        </div>
        <input type="hidden" name="action" id="txAction" value="buy" />
        <input type="hidden" name="emotion" id="txEmotion" value="" />

        <div class="form-row">
          <div class="form-group"><label>日期</label><input type="date" name="trade_date" value="${today}" required /></div>
          <div class="form-group"><label>资金账户</label><select name="account_id">${accOpts}</select></div>
        </div>

        <div id="holdingSection">
          <div class="form-group"><label>选择已有基金/黄金</label><select name="holding_id" id="txHoldingId" onchange="toggleInlineHolding()">${holdOpts}</select></div>
          <div id="inlineNewHolding" style="background:var(--surface-subtle); padding:12px; border-radius:12px; border:1px dashed var(--border-strong); margin-bottom:12px;">
            <div class="form-group">
              <label>新标的代码</label>
              <div class="inline-input-btn">
                <input type="text" id="newHCode" name="holding_code" placeholder="6 位基金/ETF 代码 或 GOLD_ACC" />
                <button type="button" class="btn btn-sm btn-ghost" onclick="lookupInlineRecord()">查价</button>
              </div>
            </div>
            <div class="form-row">
              <div class="form-group"><label>名称</label><input type="text" id="newHName" name="holding_name" /></div>
              <div class="form-group"><label>细分板块</label><input type="text" name="holding_sector" value="大盘宽基" /></div>
            </div>
            <div class="form-row">
              <div class="form-group"><label>四大类</label><select name="holding_category">${catOpts}</select></div>
              <div class="form-group"><label>行情源</label><select id="newHMarket" name="holding_market"><option value="cn_fund">场外基金</option><option value="cn_etf">场内 ETF</option><option value="manual">手动/积存金</option></select></div>
            </div>
          </div>
        </div>

        <div class="form-row">
          <div class="form-group"><label id="txAmountLabel">成交金额 (¥，不含手续费)</label><input type="number" step="0.01" id="txAmount" name="amount" placeholder="如 1000" required /></div>
          <div class="form-group" id="priceWrap"><label>成交单价</label><input type="number" step="0.0001" id="txPrice" name="price" placeholder="自动算份额" /></div>
        </div>

        <div class="form-row" id="extraBuyRow">
          <div class="form-group"><label>手续费 (¥，另计)</label><input type="number" step="0.01" name="fee" value="0" /></div>
          <div class="form-group" id="principalSourceWrap"><label>资金来源</label><select name="as_new_principal"><option value="1">新投入资金（计入新增本金）</option><option value="0">从账户闲置现金扣款</option></select></div>
        </div>

        <div class="form-group"><label>备注（选填）</label><textarea name="reason" rows="2" placeholder="选填，不填则留空"></textarea></div>
        <button type="submit" class="btn btn-full">确认入账</button>
      </form>
    </div>

    <div class="card">
      <div class="card-header"><h3 class="card-title">最近流水</h3><span class="muted">共 ${state.transactions.length} 笔</span></div>
      ${txList}
    </div>
  `;
  toggleInlineHolding();
  document.getElementById("txForm").onsubmit = submitTransaction;
}

window.setRecordSub = (sub) => { state.recordSub = sub; renderRecord(); };
window.pickAction = (act) => {
  document.getElementById("txAction").value = act;
  document.querySelectorAll("#actionTabs .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.act === act));
  const needsH = act === "buy" || act === "sell";
  document.getElementById("holdingSection").classList.toggle("hidden", !needsH);
  document.getElementById("priceWrap").classList.toggle("hidden", !needsH);
  document.getElementById("extraBuyRow").classList.toggle("hidden", !needsH);
  const srcWrap = document.getElementById("principalSourceWrap");
  if (srcWrap) srcWrap.classList.toggle("hidden", act !== "buy");
  const amtLbl = document.getElementById("txAmountLabel");
  if (amtLbl) {
    amtLbl.textContent = act === "buy"
      ? "成交金额 (¥，不含手续费)"
      : act === "sell"
        ? "卖出成交金额 (¥，扣费前)"
        : act === "withdraw"
          ? "转出金额 (¥)"
          : "金额 (¥)";
  }
  toggleInlineHolding();
};
window.toggleInlineHolding = () => {
  const act = document.getElementById("txAction")?.value;
  const sel = document.getElementById("txHoldingId");
  const box = document.getElementById("inlineNewHolding");
  if (!sel || !box) return;
  box.classList.toggle("hidden", !(act === "buy" && !sel.value));
  if (sel.value) {
    const h = state.holdings.find((x) => String(x.id) === String(sel.value));
    if (h && h.current_price > 0) document.getElementById("txPrice").value = h.current_price;
  }
};
window.pickEmotion = (btn) => {
  document.getElementById("txEmotion").value = btn.dataset.emo;
  btn.parentElement.querySelectorAll(".chip").forEach((c) => c.classList.toggle("active", c === btn));
};
window.lookupInlineRecord = async () => {
  const code = document.getElementById("newHCode").value.trim();
  if (!code) return toast("请输入 6 位代码");
  try {
    const q = await api(`/api/market/lookup?code=${encodeURIComponent(code)}&market=auto`);
    document.getElementById("newHName").value = q.name || code;
    document.getElementById("txPrice").value = q.current_price;
    if (q.detected_market) document.getElementById("newHMarket").value = q.detected_market;
    toast(`查询成功：${q.name} (${q.current_price})`);
  } catch (err) { toast(err.message); }
};

async function submitTransaction(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  const hid = fd.get("holding_id");
  try {
    await api("/api/transactions", {
      method: "POST",
      body: JSON.stringify({
        trade_date: fd.get("trade_date"), account_id: Number(fd.get("account_id")), action: fd.get("action"),
        amount: Number(fd.get("amount")), holding_id: hid ? Number(hid) : null,
        holding_code: fd.get("holding_code") || null, holding_name: fd.get("holding_name") || null,
        holding_category: fd.get("holding_category") || "broad_index", holding_sector: fd.get("holding_sector") || "宽基大盘",
        holding_market: fd.get("holding_market") || "cn_fund", price: Number(fd.get("price") || 0),
        fee: Number(fd.get("fee") || 0), as_new_principal: fd.get("as_new_principal") === "1",
        reason: fd.get("reason") || "", emotion: fd.get("emotion") || "",
      }),
    });
    toast("已入账");
    await refreshAll();
  } catch (err) { toast(err.message); }
}

window.openApproveDraft = (id) => {
  const d = state.drafts.find((x) => x.id === id);
  if (!d) return;
  openModal(
    `核对草稿 · ${d.holding_name || d.account_name}`,
    `<form id="approveDraftForm">
      <div class="form-row">
        <div class="form-group"><label>日期</label><input type="date" name="trade_date" value="${d.trade_date}" required /></div>
        <div class="form-group"><label>账户名</label><input type="text" name="account_name" value="${esc(d.account_name)}" required /></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>代码</label><input type="text" name="holding_code" value="${esc(d.holding_code)}" /></div>
        <div class="form-group"><label>板块</label><input type="text" name="sector" value="${esc(d.sector)}" /></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label>金额 (¥)</label><input type="number" step="0.01" name="amount" value="${d.amount}" required /></div>
        <div class="form-group"><label>单价</label><input type="number" step="0.0001" name="price" value="${d.price}" required /></div>
      </div>
      <div class="form-group"><label>理由</label><input type="text" name="reason" value="${esc(d.reason)}" /></div>
      <button type="submit" class="btn btn-success btn-full">确认无误 · 正式入账</button>
    </form>`
  );
  document.getElementById("approveDraftForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api(`/api/drafts/${id}/approve`, {
        method: "POST",
        body: JSON.stringify({
          trade_date: fd.get("trade_date"), account_name: fd.get("account_name"), holding_code: fd.get("holding_code"),
          sector: fd.get("sector"), amount: Number(fd.get("amount")), price: Number(fd.get("price")), reason: fd.get("reason"),
        }),
      });
      closeModal(); toast("草稿已入账"); await refreshAll();
    } catch (err) { toast(err.message); }
  };
};

window.rejectDraftItem = async (id) => {
  await api(`/api/drafts/${id}/reject`, { method: "POST" });
  toast("已丢弃草稿"); await refreshAll();
};

window.openEditTxModal = (txId) => {
  const t = state.transactions.find((x) => x.id === txId);
  if (!t) return;
  const isTrade = t.action === "buy" || t.action === "sell";
  openModal(
    `编辑流水 · ${t.trade_date}`,
    `<form id="editTxForm">
      <div class="form-row">
        <div class="form-group"><label>日期</label><input type="date" name="trade_date" value="${t.trade_date}" required /></div>
        <div class="form-group"><label>金额 (¥)</label><input type="number" step="0.01" name="amount" value="${t.amount}" required /></div>
      </div>
      ${isTrade ? `<div class="form-row">
        <div class="form-group"><label>成交单价（修改金额/单价会自动重算份额与均价）</label><input type="number" step="0.0001" name="price" value="${t.price}" required /></div>
        <div class="form-group"><label>手续费 (¥)</label><input type="number" step="0.01" name="fee" value="${t.fee || 0}" /></div>
      </div>` : ""}
      <div class="form-group"><label>备注（选填）</label><textarea name="reason" rows="2" placeholder="选填，不填则留空">${esc(t.reason)}</textarea></div>
      <div class="form-row">
        <button type="submit" class="btn">保存并重算账本</button>
        <button type="button" class="btn btn-danger-soft" onclick="deleteTxItem(${t.id})">删除并回滚</button>
      </div>
    </form>`
  );
  document.getElementById("editTxForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const payload = {
      trade_date: fd.get("trade_date"),
      amount: Number(fd.get("amount")),
      reason: fd.get("reason"),
    };
    if (isTrade) {
      payload.price = Number(fd.get("price"));
      payload.fee = Number(fd.get("fee") || 0);
    }
    try {
      await api(`/api/transactions/${txId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      closeModal(); toast("流水已更新并重算持仓"); await refreshAll();
    } catch (err) { toast(err.message); }
  };
};

window.deleteTxItem = async (txId) => {
  if (!confirm("确定删除这笔流水并自动重算份额、成本与现金吗？")) return;
  try {
    await api(`/api/transactions/${txId}?rollback=true`, { method: "DELETE" });
    closeModal(); toast("已删除并重算账本"); await refreshAll();
  } catch (err) { toast(err.message); }
};

// ---------- TAB 4: AI Chat, Academy & Portfolio Review ----------
function fmtTokens(n) {
  return Number(n || 0).toLocaleString("zh-CN");
}

function fmtChatMarkdown(raw) {
  return esc(raw)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\n/g, "<br/>");
}

function renderAcademy() {
  const ks = state.knowledge.stats;
  const st = state.dashboard.settings;
  const subBar = `<div class="seg-tabs">
    <button class="seg-btn ${state.academySub === "chat" ? "active" : ""}" onclick="setAcademySub('chat')">AI 助手</button>
    <button class="seg-btn ${state.academySub === "lessons" ? "active" : ""}" onclick="setAcademySub('lessons')">技巧学院 (${ks.mastered}/${ks.total})</button>
    <button class="seg-btn ${state.academySub === "ai_review" ? "active" : ""}" onclick="setAcademySub('ai_review')">仓库体检</button>
  </div>`;

  if (state.academySub === "chat") {
    const configNotice = !st.ai_api_key_configured
      ? `<div class="action-banner warn-strip">
          <div><strong style="font-size:13px;">尚未填写 Gemini / 大模型 API Key</strong><div class="muted">填好 Key 即可直接对话、发截图入草稿箱和自动改持仓</div></div>
          <button class="btn btn-xs" onclick="switchTab('settings')">去配置 Key</button>
        </div>`
      : "";

    const msgHtml = state.aiMessages.length
      ? state.aiMessages
          .map((m) => {
            let toolsHtml = "";
            try {
              const evs = JSON.parse(m.tool_events_json || "[]");
              if (evs.length) {
                toolsHtml = `<div class="chat-tools">${evs
                  .map((ev) => {
                    const click = ev.action ? `onclick="handleAiToolAction('${ev.action}')"` : "";
                    const suffix = ev.action ? " →" : "";
                    return `<button type="button" class="tool-badge ${ev.kind || "info"}" ${click}>${esc(ev.label)}${suffix}</button>`;
                  })
                  .join("")}</div>`;
              }
            } catch (_) {}
            let usageText = "";
            try {
              const mu = JSON.parse(m.usage_json || "{}");
              if (mu && mu.total_tokens > 0) {
                const callsSuffix = mu.calls > 1 ? ` · ${mu.calls}轮` : "";
                usageText = ` · ↑${fmtTokens(mu.prompt_tokens)} ↓${fmtTokens(mu.completion_tokens)} (${fmtTokens(mu.total_tokens)} tok${callsSuffix})`;
              }
            } catch (_) {}
            return `<div class="chat-row ${m.role}">
              ${toolsHtml}
              <div class="chat-bubble">
                ${m.has_image ? `<div style="font-size:11px; opacity:0.85; margin-bottom:4px;">[已附带理财截图]</div>` : ""}
                ${fmtChatMarkdown(m.content)}
              </div>
              <div class="muted" style="font-size:10.5px; margin-top:3px;">${(m.created_at || "").slice(5, 16)}${usageText}</div>
            </div>`;
          })
          .join("")
      : `<div style="text-align:center; padding:34px 12px;">
          <div style="font-weight:700; font-size:15px; margin-bottom:6px;">内置 AI 理财教练与数据管家</div>
          <div class="muted">直接发文字或选一张支付宝/天天基金截图，我会帮你识图写进草稿箱、校准持仓、研学陌生板块并跑 1 年排雷、或推送新技巧卡。</div>
        </div>`;

    const imgPreview = state.pendingImageData
      ? `<div class="chat-img-preview">
          <img src="${state.pendingImageData}" alt="预览" />
          <div style="flex:1;"><div style="font-size:12.5px; font-weight:600;">已附加待识别截图</div><div class="muted">发送后 AI 将自动识图解析</div></div>
          <button type="button" class="btn btn-xs btn-ghost" onclick="clearPendingImg()">移除</button>
        </div>`
      : "";

    const aiUsage = st.ai_usage || { prompt_tokens: 0, completion_tokens: 0, total_tokens: 0, calls: 0 };
    document.getElementById("tab-academy").innerHTML = `
      ${subBar}
      ${configNotice}
      <div class="card chat-card">
        <div class="card-header" style="margin-bottom:8px; gap:8px; flex-wrap:wrap;">
          <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
            <h3 class="card-title" id="aiChatModelTitle">${ICONS.spark} ${esc(st.ai_model || "gemini-2.5-flash")}</h3>
            ${(() => {
              const profs = st.ai_profiles || {};
              const activeSlot = st.ai_active_slot || "slot1";
              return ["slot1", "slot2"].map((sl) => {
                const p = profs[sl] || {};
                const shortName = sl === "slot1" ? "方案1" : "方案2";
                const isAct = activeSlot === sl;
                return `<button type="button" data-ai-slot="${sl}" class="btn btn-xs ${isAct ? "" : "btn-ghost"}" style="padding:2px 7px;" title="${esc((p.label || shortName) + (p.model ? " · " + p.model : ""))}" onclick="switchAiSlot('${sl}')">${shortName}${isAct ? " ✓" : ""}</button>`;
              }).join("");
            })()}
          </div>
          <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
            ${(() => {
              const tMode = st.ai_thinking_mode === "deep" ? "deep" : "fast";
              return `
                <button type="button" data-ai-think="fast" class="btn btn-xs ${tMode === "fast" ? "" : "btn-ghost"}" style="padding:2px 7px;" title="直接回答 · 速度较快" onclick="setAiThinkingMode('fast')">⚡ 极速</button>
                <button type="button" data-ai-think="deep" class="btn btn-xs ${tMode === "deep" ? "" : "btn-ghost"}" style="padding:2px 7px;" title="深度思考 · 主动联网搜研报推演" onclick="setAiThinkingMode('deep')">🧠 深度</button>
              `;
            })()}
            <span class="pill" style="font-size:11px; padding:3px 8px;" title="累计输入 ${fmtTokens(aiUsage.prompt_tokens)} / 输出 ${fmtTokens(aiUsage.completion_tokens)} · 共 ${aiUsage.calls || 0} 次请求">累计 ${fmtTokens(aiUsage.total_tokens)} tok</span>
            <button class="btn btn-xs btn-ghost" onclick="clearAiChat()">清空对话</button>
          </div>
        </div>
        <div id="chatFeed" class="chat-feed">
          ${msgHtml}
          ${state.aiSending ? `<div class="chat-row assistant"><div class="chat-bubble muted">☁️ 已上传云端，AI 正在后台处理并自动保存（切后台或锁屏不影响）...</div></div>` : ""}
        </div>
        <div class="chip-group" style="margin-top:8px;">
          <button type="button" class="chip" onclick="quickAskAi('请联网搜索我当前持仓涉及板块的最新研报与市场新闻，结合我的持仓给出分析')">联网搜最新研报</button>
          <button type="button" class="chip" onclick="quickAskAi('帮我体检一下当前仓库的四大类和细分板块风险，再结合我下月预算给出增量加仓建议')">体检与下月加仓</button>
          <button type="button" class="chip" onclick="quickAskAi('我不了解 PCB/算力电子 板块，请帮我建一张板块研学卡并自动跑近 1 年最大回撤排雷')">研学 PCB 板块</button>
          <button type="button" class="chip" onclick="quickAskAi('结合我当前仓库和学习进度，给我推送 1 张新的 3 分钟实战理财技巧卡到成长学院')">推 1 节新技巧</button>
          <button type="button" class="chip" onclick="quickAskAi('帮我刷新全部国内 ETF 和场外基金的最新行情并汇报今天盈亏')">刷新行情并汇报</button>
        </div>
        ${imgPreview}
        <div class="chat-composer">
          <input type="file" id="chatImgInput" accept="image/*" class="hidden" onchange="onChatImgPicked(event)" />
          <button type="button" class="icon-btn" title="上传支付宝/天天基金截图" onclick="document.getElementById('chatImgInput').click()">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>
          </button>
          <textarea id="chatInput" rows="1" placeholder="说一句话改持仓，或点左侧传截图识图入草稿箱..." ${state.aiSending ? "disabled" : ""}></textarea>
          <button type="button" class="btn btn-sm" onclick="sendAiChat()" ${state.aiSending ? "disabled" : ""}>${state.aiSending ? "处理中" : "发送"}</button>
        </div>
      </div>
    `;
    const feed = document.getElementById("chatFeed");
    if (feed) feed.scrollTop = feed.scrollHeight;
    return;
  }

  if (state.academySub === "lessons") {
    const levels = ["ALL", "L1", "L2", "L3", "L4"];
    const lvlChips = levels.map((l) => `<button class="chip ${state.lessonLevelFilter === l ? "active" : ""}" onclick="setLessonFilter('${l}')">${l === "ALL" ? "全部课程" : l}</button>`).join("");
    const cards = state.knowledge.cards.filter((c) => state.lessonLevelFilter === "ALL" || c.level === state.lessonLevelFilter);
    const listHtml = cards
      .map(
        (c) => `<div class="list-item clickable" onclick="openKnowledgeDetail(${c.id})">
          <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap; margin-bottom:6px;">
            <span class="pill ${c.source === "xiaodou_ai" ? "pill-up" : "pill-primary"}">${c.source === "xiaodou_ai" ? "小豆新知 · " : ""}${esc(c.level)} ${esc(c.topic)}</span>
            ${c.status === "mastered" ? `<span class="pill pill-down">已掌握</span>` : ""}
          </div>
          <div style="font-weight:700; font-size:14.5px;">${esc(c.title)}</div>
          <div class="muted" style="margin-top:4px;">${esc(c.summary.slice(0, 68))}...</div>
          ${c.user_note ? `<div style="margin-top:6px; font-size:12px; color:var(--primary-text);">我的笔记：${esc(c.user_note)}</div>` : ""}
        </div>`
      )
      .join("");

    document.getElementById("tab-academy").innerHTML = `
      ${subBar}
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">${ICONS.book} 实战技巧成长路径</h3>
          <button class="btn btn-xs btn-soft" onclick="copyNewSkillPrompt()">让小豆推新技巧</button>
        </div>
        <div style="display:flex; justify-content:space-between; font-size:12px;">
          <span class="sec-text">已掌握 ${ks.mastered} / ${ks.total} 节（小豆定制 ${ks.ai_pushed} 节）</span>
          <b class="num">${ks.progress_pct}%</b>
        </div>
        <div class="bar-track"><div class="bar-fill success" style="width:${ks.progress_pct}%"></div></div>
        <div class="chip-group" style="margin:12px 0;">${lvlChips}</div>
        ${listHtml}
      </div>
    `;
    return;
  }

  const s = state.dashboard.summary;
  const secRows = s.sector_exposure
    .map(
      (x) => `<div style="margin-bottom:10px;">
        <div class="legend-row" style="margin-bottom:4px;">
          <span><b>#${esc(x.sector)}</b></span>
          <span class="num">${fmtMoney(x.value, true)} · <b>${x.pct}%</b></span>
        </div>
        <div class="bar-track" style="margin:0; height:6px;"><div class="bar-fill" style="width:${Math.min(100, x.pct)}%"></div></div>
      </div>`
    )
    .join("");

  const emoHtml = s.emotion_stats.length
    ? s.emotion_stats
        .map(
          (e) => `<div class="list-item">
            <div class="list-top"><b>${esc(e.label)}</b><span class="pill">${e.count} 笔</span></div>
            <div class="muted num" style="margin-top:5px; display:flex; justify-content:space-between;">
              <span>买入累计 ${fmtMoney(e.buy_amount, true)}</span>
              <span>已实现 <b class="${colorClass(e.realized_pnl)}">${fmtSigned(e.realized_pnl, "", true)}</b></span>
            </div>
          </div>`
        )
        .join("")
    : `<div class="muted">暂无交易心态统计。</div>`;

  const aiPreview = state.aiBundle
    ? `<div style="margin-top:12px;">
        <div class="muted" style="margin-bottom:8px;">已同步落盘至 <code>data/ai_portfolio_report.md</code></div>
        <div class="form-row" style="margin-bottom:10px;">
          <button class="btn btn-xs" onclick="copyAiPrompt()">复制指令 + 报告</button>
          <button class="btn btn-xs btn-ghost" onclick="copyAiShortCmd()">仅复制读文件指令</button>
        </div>
        <div class="report-box">${esc(state.aiBundle.markdown)}</div>
      </div>`
    : "";

  const logsHtml = state.logs.length
    ? state.logs.map((l) => `<div class="list-item"><div class="list-top"><b>${esc(l.title)}</b><span class="muted">${l.log_date}</span></div><div class="sec-text" style="margin:6px 0;">${esc(l.content)}</div><div class="muted">${esc(l.stage)} ${l.tags ? "· #" + esc(l.tags) : ""}</div></div>`).join("")
    : `<div class="muted">暂无复盘日记。</div>`;

  document.getElementById("tab-academy").innerHTML = `
    ${subBar}
    <div class="card">
      <div class="card-header">
        <h3 class="card-title">${ICONS.spark} 小豆 AI 数据编辑与复盘中枢</h3>
      </div>
      <div class="sec-text" style="margin-bottom:12px;">把下面指令发给小豆一次，它就能按 <code>XIAODOU_GUIDE.md</code> 安全帮你改持仓、修错账、导入截图到草稿箱、调定投或做深度复盘（每次修改自动快照备份）。</div>
      <div class="form-row" style="flex-wrap:wrap; gap:8px;">
        <button class="btn btn-sm" onclick="openExternalPromptModal()">一键复制外部 AI 提示词</button>
        <button class="btn btn-sm btn-soft" onclick="openExternalJsonImport()">JSON 结论一键导入</button>
        <button class="btn btn-sm btn-ghost" onclick="generateAiBundle()">导出最新仓库报告</button>
        <button class="btn btn-sm btn-ghost" onclick="copyXiaodouEditSkill()">复制小豆编辑授权指令</button>
      </div>
      ${aiPreview}
    </div>
    <div class="card">
      <div class="card-header"><h3 class="card-title">一级分类占比分布</h3><span class="muted">共 ${s.holdings_count || 0} 只标的</span></div>
      ${secRows || '<div class="muted">暂无持仓</div>'}
    </div>
    <div class="card">
      <div class="card-header"><h3 class="card-title">个人成长日记</h3><button class="btn btn-xs btn-ghost" onclick="openNewLog()">写日记</button></div>
      ${logsHtml}
    </div>
  `;
}

window.setAcademySub = (sub) => { state.academySub = sub; renderAcademy(); };
window.setLessonFilter = (lvl) => { state.lessonLevelFilter = lvl; renderAcademy(); };

window.handleAiToolAction = (action) => {
  if (action === "go_drafts") { state.recordSub = "drafts"; switchTab("record"); }
  else if (action === "go_watchlist") { state.warehouseSub = "watchlist"; switchTab("warehouse"); }
  else if (action === "go_lessons") { state.academySub = "lessons"; switchTab("academy"); }
};

window.onChatImgPicked = (event) => {
  const file = event.target.files?.[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    const img = new Image();
    img.onload = () => {
      const maxDim = 1280;
      let w = img.width, h = img.height;
      if (w > maxDim || h > maxDim) {
        const ratio = Math.min(maxDim / w, maxDim / h);
        w = Math.round(w * ratio);
        h = Math.round(h * ratio);
      }
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      canvas.getContext("2d").drawImage(img, 0, 0, w, h);
      state.pendingImageData = canvas.toDataURL("image/jpeg", 0.82);
      state.pendingImageMime = "image/jpeg";
      renderAcademy();
    };
    img.src = reader.result;
  };
  reader.readAsDataURL(file);
};

window.clearPendingImg = () => {
  state.pendingImageData = null;
  renderAcademy();
};

window.quickAskAi = (text) => {
  const box = document.getElementById("chatInput");
  if (box) box.value = text;
  sendAiChat();
};

let aiPollTimer = null;
let aiPollCount = 0;

function stopAiPolling() {
  if (aiPollTimer) {
    clearTimeout(aiPollTimer);
    aiPollTimer = null;
  }
  aiPollCount = 0;
}

function startAiPolling() {
  if (aiPollTimer) return;
  aiPollCount = 0;
  const tick = async () => {
    aiPollTimer = null;
    aiPollCount += 1;
    try {
      const st = await api("/api/ai/status");
      if (st && st.processing && aiPollCount < 120) {
        aiPollTimer = setTimeout(tick, 1500);
        return;
      }
    } catch (_) {
      if (aiPollCount < 120) {
        aiPollTimer = setTimeout(tick, 2000);
        return;
      }
    }
    state.aiSending = false;
    stopAiPolling();
    try {
      await refreshAll();
    } catch (_) {
      renderAcademy();
    }
  };
  aiPollTimer = setTimeout(tick, 1200);
}

window.sendAiChat = async () => {
  if (state.aiSending) return;
  const box = document.getElementById("chatInput");
  const text = (box?.value || "").trim();
  if (!text && !state.pendingImageData) return toast("请输入消息或选择截图");

  const imgData = state.pendingImageData;
  const imgMime = state.pendingImageMime;
  state.aiSending = true;
  state.pendingImageData = null;
  if (box) box.value = "";
  renderAcademy();

  try {
    const res = await api("/api/ai/chat", {
      method: "POST",
      body: JSON.stringify({ message: text, image_base64: imgData, image_mime: imgMime }),
    });
    if (res && res.status === "processing") {
      if (res.message && !state.aiMessages.some((m) => m.id === res.message.id)) {
        state.aiMessages.push(res.message);
      }
      toast("已上传云端，后台自动处理保存中");
      renderAcademy();
      startAiPolling();
      return;
    }
    state.aiSending = false;
    await refreshAll();
  } catch (err) {
    state.aiSending = false;
    toast(err.message);
    renderAcademy();
  }
};

window.clearAiChat = async () => {
  if (!confirm("确定清空当前 AI 对话记录吗？（不影响仓库持仓与草稿箱）")) return;
  await api("/api/ai/messages", { method: "DELETE" });
  state.aiMessages = [];
  toast("对话已清空");
  renderAcademy();
};

window.copyXiaodouEditSkill = async () => {
  const txt =
    "请你先完整阅读 `wealth_pilot/XIAODOU_GUIDE.md`。以后我让你帮我编辑理财仓库数据（包括校准持仓份额/成本/金价、导入支付宝或天天基金截图到草稿箱、修正或删除错账、修改定投计划、推送新理财技巧卡、导入板块研学卡、或做仓库深度体检），都严格使用 `.venv/bin/python scripts/xiaodou_cli.py` 执行，不要手写原始 SQL。现在请先运行 `inspect` 熟悉一下我当前的仓库结构。";
  await navigator.clipboard.writeText(txt);
  toast("已复制小豆全能编辑引导指令，直接发给小豆即可");
};

window.openKnowledgeDetail = (cardId) => {
  const c = state.knowledge?.cards?.find((x) => x.id === cardId);
  if (!c) return;
  openModal(
    `${c.level} · ${c.topic}`,
    `<div>
      <h4 style="margin:0 0 12px; font-size:16px; line-height:1.4;">${esc(c.title)}</h4>
      <div class="list-item"><div style="font-weight:700; margin-bottom:5px;">核心原理（人话版）</div><div class="sec-text">${esc(c.summary)}</div></div>
      ${c.actionable_tip ? `<div class="list-item" style="border-color:rgba(37,99,235,0.28);"><div style="font-weight:700; color:var(--primary-text); margin-bottom:5px;">实操技巧</div><div class="sec-text">${esc(c.actionable_tip)}</div></div>` : ""}
      ${c.quiz_question ? `<div class="list-item" style="background:var(--gold-soft); border-color:var(--gold-border);"><div style="font-weight:700; color:var(--gold); margin-bottom:5px;">场景自测思考</div><div class="sec-text">${esc(c.quiz_question)}</div></div>` : ""}
      <form id="kNoteForm">
        <div class="form-group"><label>我的理解与自测笔记</label><textarea name="user_note" rows="3" placeholder="用自己的话记下核心要点...">${esc(c.user_note)}</textarea></div>
        <div class="form-row">
          <button type="submit" class="btn btn-success">保存并标记已掌握</button>
          <button type="button" class="btn btn-ghost" onclick="saveKnowledgeOnly(${c.id})">仅保存笔记</button>
        </div>
      </form>
    </div>`
  );
  document.getElementById("kNoteForm").onsubmit = async (e) => {
    e.preventDefault();
    const note = new FormData(e.target).get("user_note");
    await api(`/api/knowledge/${cardId}`, { method: "PATCH", body: JSON.stringify({ status: "mastered", user_note: note }) });
    closeModal(); toast("已标记掌握"); await refreshAll();
  };
};

window.saveKnowledgeOnly = async (cardId) => {
  const note = document.querySelector("#kNoteForm textarea").value;
  await api(`/api/knowledge/${cardId}`, { method: "PATCH", body: JSON.stringify({ status: "learning", user_note: note }) });
  closeModal(); toast("笔记已保存"); await refreshAll();
};

window.copyNewSkillPrompt = async () => {
  const p =
    "请不要盲目给我推新基金代码，而是先读 `wealth_pilot/data/ai_portfolio_report.md` 结合我当前薄弱点，为我定制 1 张新的 3 分钟实战理财技巧卡，" +
    "并使用 `.venv/bin/python scripts/xiaodou_cli.py knowledge add --json '...'` 直接推送到我的手机 App 技巧成长学院。";
  await navigator.clipboard.writeText(p);
  toast("已复制指令，发给小豆即可推送新技巧卡");
};

window.generateAiBundle = async () => {
  toast("正在生成仓库体检报告...");
  state.aiBundle = await api("/api/ai/export", { method: "POST" });
  toast("报告已生成并落盘");
  renderAcademy();
};
window.copyAiPrompt = async () => {
  if (!state.aiBundle) return;
  await navigator.clipboard.writeText(`${state.aiBundle.recommended_prompt}\n\n---\n${state.aiBundle.markdown}`);
  toast("已复制完整指令与报告");
};
window.copyAiShortCmd = async () => {
  if (!state.aiBundle) return;
  await navigator.clipboard.writeText(state.aiBundle.recommended_prompt);
  toast("已复制小豆读文件指令");
};

window.openPromptPreviewModal = (title, promptText) => {
  openModal(
    title || "外部 AI 提示词",
    `<div>
      <div class="muted" style="margin-bottom:8px;">可直接发送给 ChatGPT / Claude / DeepSeek / Gemini，分析完后把回复里的 JSON 粘贴到「JSON 结论一键导入」。</div>
      <textarea id="extPromptPreview" rows="12" style="width:100%; font-size:12px; line-height:1.5;">${esc(promptText)}</textarea>
      <div style="display:flex; gap:8px; margin-top:10px;">
        <button type="button" class="btn btn-full" onclick="copyPreviewPrompt()">一键复制全部提示词</button>
      </div>
    </div>`
  );
};

window.copyPreviewPrompt = async () => {
  const el = document.getElementById("extPromptPreview");
  if (!el) return;
  el.select();
  try {
    await navigator.clipboard.writeText(el.value);
    toast("已复制到剪贴板");
  } catch {
    document.execCommand("copy");
    toast("已尝试复制，如未成功请全选文本框复制");
  }
};

window.openExternalPromptModal = (presetTopic = "", presetMode = "") => {
  const defaultBudget = Number(state.dashboard?.settings?.monthly_budget || 2000);
  const initMode = presetMode || (presetTopic ? "custom" : "monthly");
  const modeMeta = {
    monthly: {
      desc: "每月 1 次（发薪/加仓前）：自动打包全盘持仓、二级属性标签、观察池近 1 年区间与本月预算，让外部联网 AI 做估值区间判断与分批投入建议。",
      label: "补充关注点（选填）",
      placeholder: "可留空，或写：本月想重点对比红利低波与半导体设备谁更适合加仓",
    },
    event: {
      desc: "突发大波动（单周 >8% 或重磅宏观落地）：仅导出精简板块占比与满 7 天免赎回费状态，直奔“情绪吓唬 vs 逻辑破坏”与操作纪律。",
      label: "发生了什么市场大事 / 波动？",
      placeholder: "粘贴新闻标题或直接写：昨晚美国 CPI 超预期，黄金大跌 / 某板块单周回调超 8%",
    },
    quarterly: {
      desc: "每季度 1 次（1/4/7/10 月季报后）：自动筛选带「主动混合」标签的持仓与观察池细分赛道，核查重仓漂移与行业硬指标拐点。",
      label: "补充排雷重点（选填）",
      placeholder: "可留空，或指定要重点查的某只主动混合基金 / 细分赛道",
    },
    custom: {
      desc: "自由提问模式：附带完整纯事实持仓快照与观察池，并要求外部 AI 末尾附带标准 JSON 结论便于回写。",
      label: "你想让外部 AI 重点分析什么？",
      placeholder: "例如：帮我评估当前权益仓位与双创集中度，给出下一阶段观察思路",
    },
  };

  openModal(
    "生成外部 AI 场景提示词包",
    `<form id="extPromptForm">
      <input type="hidden" name="mode" id="extPromptMode" value="${esc(initMode)}" />
      <div class="seg-tabs" id="extModeTabs" style="margin-bottom:10px;">
        <button type="button" class="seg-btn ${initMode === "monthly" ? "active" : ""}" data-mode="monthly">月度体检</button>
        <button type="button" class="seg-btn ${initMode === "event" ? "active" : ""}" data-mode="event">突发解读</button>
        <button type="button" class="seg-btn ${initMode === "quarterly" ? "active" : ""}" data-mode="quarterly">季度排雷</button>
        <button type="button" class="seg-btn ${initMode === "custom" ? "active" : ""}" data-mode="custom">自由提问</button>
      </div>
      <div id="extModeDesc" class="sec-text" style="margin-bottom:10px;">${esc(modeMeta[initMode].desc)}</div>
      <div class="form-group" id="extBudgetGroup" style="${initMode === "monthly" ? "" : "display:none;"}">
        <label>本月计划新投入金额（¥）</label>
        <input type="number" name="budget" step="100" min="0" value="${defaultBudget}" />
      </div>
      <div class="form-group">
        <label id="extTopicLabel">${esc(modeMeta[initMode].label)}</label>
        <textarea name="topic" id="extTopicInput" rows="3" placeholder="${esc(modeMeta[initMode].placeholder)}">${esc(presetTopic)}</textarea>
      </div>
      <button type="submit" class="btn btn-full">生成并一键复制提示词</button>
    </form>`
  );

  document.querySelectorAll("#extModeTabs .seg-btn").forEach((btn) => {
    btn.onclick = () => {
      const m = btn.dataset.mode;
      document.getElementById("extPromptMode").value = m;
      document.querySelectorAll("#extModeTabs .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.mode === m));
      document.getElementById("extModeDesc").textContent = modeMeta[m].desc;
      document.getElementById("extTopicLabel").textContent = modeMeta[m].label;
      document.getElementById("extTopicInput").placeholder = modeMeta[m].placeholder;
      document.getElementById("extBudgetGroup").style.display = m === "monthly" ? "" : "none";
    };
  });

  document.getElementById("extPromptForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const mode = String(fd.get("mode") || "monthly");
    const topic = String(fd.get("topic") || "").trim();
    const budgetVal = String(fd.get("budget") || "").trim();
    const qs = new URLSearchParams({ mode, topic });
    if (mode === "monthly" && budgetVal !== "") qs.set("budget", budgetVal);
    try {
      const res = await api(`/api/ai/external-prompt?${qs.toString()}`);
      try {
        await navigator.clipboard.writeText(res.prompt);
        toast(`已复制【${res.mode_label || "外部 AI"}】提示词包`);
      } catch {
        // Fallback to preview modal if clipboard blocked
      }
      openPromptPreviewModal(`外部 AI 提示词 · ${res.mode_label || "纯事实快照"}`, res.prompt);
    } catch (err) {
      toast(err.message);
    }
  };
};

window.openExternalJsonImport = () => {
  openModal(
    "外部 AI JSON 结论一键导入",
    `<form id="extJsonImportForm">
      <div class="sec-text" style="margin-bottom:10px;">把外部 AI（ChatGPT / Claude / DeepSeek / Gemini）的<b>完整回复</b>或其中 <code>\`\`\`json ... \`\`\`</code> 代码块直接粘贴进来，系统会自动识别并安全备份后写入（支持研学观察池、技巧卡、成长日记、待核对草稿）。</div>
      <div class="form-group">
        <label>粘贴外部 AI 回复或 JSON 内容</label>
        <textarea name="raw_text" rows="10" required placeholder='直接粘贴完整回复即可，或粘贴 {"watchlist": [...], "knowledge_cards": [...], "learning_log": {...}}'></textarea>
      </div>
      <label style="display:flex; align-items:center; gap:6px; font-size:12.5px; margin-bottom:12px;">
        <input type="checkbox" name="auto_analyze_1y" checked /> 导入研学板块时，自动联网拉取近 1 年回撤与分位体检
      </label>
      <button type="submit" class="btn btn-full">解析并安全导入</button>
    </form>`
  );
  document.getElementById("extJsonImportForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const btn = e.target.querySelector("button[type=submit]");
    btn.disabled = true;
    btn.textContent = "正在解析并拉取体检数据...";
    try {
      const res = await api("/api/ai/import-json", {
        method: "POST",
        body: JSON.stringify({
          raw_text: String(fd.get("raw_text") || ""),
          auto_analyze_1y: fd.get("auto_analyze_1y") === "on",
        }),
      });
      closeModal();
      toast(res.summary_text || "导入成功");
      await refreshAll();
    } catch (err) {
      toast(err.message);
      btn.disabled = false;
      btn.textContent = "解析并安全导入";
    }
  };
};

window.openNewLog = () => {
  const today = new Date().toISOString().slice(0, 10);
  const stageName = state.dashboard?.summary?.stage?.name || "启蒙试水期";
  openModal(
    "写一条成长复盘日记",
    `<form id="logForm">
      <div class="form-row">
        <div class="form-group"><label>日期</label><input type="date" name="log_date" value="${today}" required /></div>
        <div class="form-group"><label>阶段</label><input type="text" name="stage" value="${esc(stageName)}" /></div>
      </div>
      <div class="form-group"><label>标题</label><input type="text" name="title" required /></div>
      <div class="form-group"><label>收获与反思</label><textarea name="content" rows="4" required></textarea></div>
      <div class="form-group"><label>标签</label><input type="text" name="tags" placeholder="定投,板块,心态" /></div>
      <button type="submit" class="btn btn-full">保存日记</button>
    </form>`
  );
  document.getElementById("logForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    await api("/api/learning-logs", { method: "POST", body: JSON.stringify({ log_date: fd.get("log_date"), stage: fd.get("stage"), title: fd.get("title"), content: fd.get("content"), tags: fd.get("tags") || "" }) });
    closeModal(); toast("日记已保存"); await refreshAll();
  };
};

// ---------- TAB 5: Settings ----------
function renderSettings() {
  const st = state.dashboard.settings;
  const allocInputs = state.allocations
    .map(
      (a) => `<div class="form-row" style="align-items:center; margin-bottom:8px;">
        <div style="font-size:13px;"><i class="legend-dot" style="background:${a.color}"></i>${a.label}</div>
        <div style="display:flex; gap:6px; align-items:center;">
          <input type="number" data-cat="${a.category}" data-field="target_pct" value="${a.target_pct}" style="padding:7px 9px;" />
          <span class="muted">/</span>
          <input type="number" data-cat="${a.category}" data-field="max_pct" value="${a.max_pct}" style="padding:7px 9px;" />
        </div>
      </div>`
    )
    .join("");

  const dcaRows = state.dcaPlans.length
    ? state.dcaPlans
        .map(
          (p) => `<div class="list-item" style="display:flex; justify-content:space-between; align-items:center;">
            <div>
              <b>${esc(p.holding_name)}</b> · <span class="num">${fmtMoney(p.amount)}</span>
              <div class="muted">${p.frequency === "monthly" ? `每月 ${p.day_of_period} 日` : `每周 ${p.day_of_period}`} · 上次 ${p.last_executed_date || "未执行"}</div>
            </div>
            <button class="btn btn-xs btn-danger-soft" onclick="removeDca(${p.id})">删除</button>
          </div>`
        )
        .join("")
    : `<div class="muted" style="margin-bottom:8px;">还没有定投计划。</div>`;

  const bkRows = state.backups.length
    ? state.backups
        .slice(0, 6)
        .map(
          (b) => `<div class="list-item" style="display:flex; justify-content:space-between; align-items:center; padding:10px 12px;">
            <div>
              <div style="font-size:12px; font-weight:600;">${esc(b.backup_file)}</div>
              <div class="muted">${b.modified_at} · ${b.size_kb} KB</div>
            </div>
            <button class="btn btn-xs btn-ghost" onclick="restoreBackup('${esc(b.backup_file)}')">恢复</button>
          </div>`
        )
        .join("")
    : `<div class="muted">暂无快照备份（小豆每次修改数据前会自动生成）。</div>`;

  document.getElementById("tab-settings").innerHTML = `
    <div class="card">
      <div class="card-header">
        <h3 class="card-title">${ICONS.spark} 双套 AI 大模型配置与一键切换</h3>
        <span class="pill ${st.ai_api_key_configured ? "pill-down" : "pill-up"}">${st.ai_api_key_configured ? "当前：" + esc(st.ai_model) : "未配置 Key"}</span>
      </div>
      ${(() => {
        const profs = st.ai_profiles || {};
        const activeSlot = st.ai_active_slot || "slot1";
        const editSlot = (state.editingAiSlot === "slot1" || state.editingAiSlot === "slot2") ? state.editingAiSlot : activeSlot;
        const slotTitle = (sl) => sl === "slot1" ? "方案 1" : "方案 2";
        const cur = profs[editSlot] || {
          label: slotTitle(editSlot),
          provider: st.ai_provider,
          model: st.ai_model,
          base_url: st.ai_base_url,
          proxy_url: st.ai_proxy_url,
          api_key_configured: st.ai_api_key_configured,
          api_key_masked: st.ai_api_key_masked,
        };
        const slotCards = ["slot1", "slot2"].map((sl) => {
          const p = profs[sl] || {};
          const isAct = activeSlot === sl;
          const isEdit = editSlot === sl;
          return `<div class="list-item" style="padding:10px; border:1.5px solid ${isAct ? "var(--primary)" : "var(--border)"}; background:${isEdit ? "var(--surface-alt, rgba(0,0,0,0.02))" : "transparent"};">
            <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap;">
              <strong style="font-size:12px;">${esc(p.label || slotTitle(sl))}</strong>
              ${isAct ? `<span class="pill pill-down" style="font-size:10px;">使用中</span>` : `<button type="button" class="btn btn-xs btn-soft" onclick="switchAiSlot('${sl}')">切到此方案</button>`}
            </div>
            <div class="muted" style="font-size:11px; margin-top:4px; word-break:break-all;">${esc(p.model || "未填模型")} · ${p.api_key_configured ? "Key " + esc(p.api_key_masked) : "未填 Key"}</div>
            <div style="margin-top:6px;">
              <button type="button" class="btn btn-xs ${isEdit ? "" : "btn-ghost"}" onclick="selectEditAiSlot('${sl}')">${isEdit ? "正在编辑" : "编辑配置"}</button>
            </div>
          </div>`;
        }).join("");
        return `
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:12px;">${slotCards}</div>
          <form id="aiConfigForm" data-slot="${editSlot}">
            <div class="form-group"><label>方案备注名（正在编辑：${slotTitle(editSlot)}）</label><input type="text" name="label" value="${esc(cur.label || "")}" placeholder="例如：DeepSeek Flash" /></div>
            <div class="form-row">
              <div class="form-group"><label>模型引擎</label>
                <select id="aiProvSel" name="ai_provider" onchange="onAiProviderSwitch()">
                  <option value="gemini" ${cur.provider === "gemini" ? "selected" : ""}>Gemini 原生 (支持识图)</option>
                  <option value="openai" ${cur.provider === "openai" ? "selected" : ""}>OpenAI 兼容 (DeepSeek/智谱/中转)</option>
                </select>
              </div>
              <div class="form-group"><label>模型名称</label><input type="text" id="aiModelInp" name="ai_model" value="${esc(cur.model || "")}" placeholder="如 deepseek-chat / glm-5.3-flash" /></div>
            </div>
            <div class="form-group"><label>API Key（保存在你的私有 VPS 库中；留空保持原 Key 不变）</label><input type="password" name="ai_api_key" placeholder="${cur.api_key_configured ? "已配置 " + esc(cur.api_key_masked) + "，留空不修改" : "粘贴你的 sk-... 或 AIza... 密钥"}" /></div>
            <div class="form-group"><label>API Base URL</label><input type="text" id="aiBaseInp" name="ai_base_url" value="${esc(cur.base_url || "")}" placeholder="如 https://api.deepseek.com/v1" /></div>
            <div class="form-row">
              <div class="form-group"><label>写权限护栏（全局）</label>
                <select name="ai_write_mode">
                  <option value="safe" ${st.ai_write_mode === "safe" ? "selected" : ""}>稳妥（识图/记账进草稿箱确认）</option>
                  <option value="auto" ${st.ai_write_mode === "auto" ? "selected" : ""}>全自动（直接入账+自动备份）</option>
                </select>
              </div>
              <div class="form-group"><label>思考强度档位（全局）</label>
                <select name="ai_thinking_mode">
                  <option value="fast" ${st.ai_thinking_mode !== "deep" ? "selected" : ""}>直接回答 · 速度较快</option>
                  <option value="deep" ${st.ai_thinking_mode === "deep" ? "selected" : ""}>深度思考 · 推理（主动联网搜研报）</option>
                </select>
              </div>
            </div>
            <div class="form-group"><label>VPS 出口代理（Gemini 填 127.0.0.1:18080；DeepSeek 留空直连）</label><input type="text" id="aiProxyInp" name="ai_proxy_url" value="${esc(cur.proxy_url || "")}" placeholder="直连留空" /></div>
            <div class="form-row" style="flex-wrap:wrap; gap:8px;">
              <button type="submit" class="btn">保存并设为当前使用</button>
              <button type="button" class="btn btn-soft" onclick="saveAiSlotOnly()">仅保存此方案</button>
              <button type="button" class="btn btn-ghost" onclick="testAiConn()">测试当前 AI 连通</button>
            </div>
            <div id="aiTestResult" class="muted hidden" style="margin-top:10px; font-size:12px; line-height:1.6;"></div>
          </form>
        `;
      })()}
      <div class="divider-top" style="margin-top:12px; padding-top:10px; display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
        <div id="aiUsageSummary" class="muted" style="font-size:12px; line-height:1.5;">
          <strong>累计 Token 用量</strong>：共 <code>${fmtTokens((st.ai_usage || {}).total_tokens)}</code>（输入 ${fmtTokens((st.ai_usage || {}).prompt_tokens)} · 输出 ${fmtTokens((st.ai_usage || {}).completion_tokens)} · ${(st.ai_usage || {}).calls || 0} 次请求）${(st.ai_usage || {}).reset_at ? ` · 自 ${esc(st.ai_usage.reset_at)}` : ""}
        </div>
        <button type="button" class="btn btn-xs btn-ghost" onclick="resetAiUsage()">清零计数</button>
      </div>
    </div>

    <div class="card">
      <div class="card-header"><h3 class="card-title">服务器 HTTPS 地址</h3></div>
      <div class="inline-input-btn">
        <input type="text" id="settingsServerUrl" value="${esc(state.serverUrl)}" placeholder="网页同源留空；APK 填 https://wealth.域名" />
        <button class="btn btn-sm" onclick="saveServerUrl()">保存</button>
      </div>
    </div>

    <div class="card">
      <div class="card-header"><h3 class="card-title">定投计划管理</h3><button class="btn btn-xs btn-soft" onclick="openCreateDca()">新建定投</button></div>
      ${dcaRows}
    </div>

    <div class="card">
      <div class="card-header"><h3 class="card-title">渐进投入与风控护栏</h3></div>
      <form id="settingsForm">
        <div class="form-row">
          <div class="form-group"><label>每月计划投入预算 (¥)</label><input type="number" name="monthly_budget" value="${st.monthly_budget}" /></div>
          <div class="form-group"><label>权益基金总上限 (%)</label><input type="number" name="risk_max_equity_pct" value="${st.risk_max_equity_pct}" /></div>
        </div>
        <div class="form-group"><label>单一细分板块上限 (%)</label><input type="number" name="single_sector_max_pct" value="${st.single_sector_max_pct}" /></div>
        <label style="display:flex; align-items:center; gap:8px; font-size:12.5px; margin:8px 0 12px;">
          <input type="checkbox" name="track_cash" ${st.track_cash ? "checked" : ""} /> 纳入闲置现金统计（关闭时只统计已买基金/黄金的「当前在投总市值」，不展示 ¥0.00 现金）
        </label>
        <div class="form-group"><label>我的投资原则</label><textarea name="investor_goal" rows="2">${esc(st.investor_goal)}</textarea></div>
        <button type="submit" class="btn btn-full">保存纪律参数</button>
      </form>
    </div>

    <div class="card">
      <div class="card-header"><h3 class="card-title">四大类目标配比 (目标% / 上限%)</h3></div>
      <div id="allocEditor">${allocInputs}</div>
      <button class="btn btn-full btn-ghost" style="margin-top:8px;" onclick="saveAllocations()">保存目标配比</button>
    </div>

    <div class="card">
      <div class="card-header">
        <h3 class="card-title">${ICONS.database} 数据快照备份与一键回滚</h3>
        <div style="display:flex; gap:6px; align-items:center;">
          <button class="btn btn-xs btn-soft" onclick="downloadDbBackup()">下载到本机</button>
          <button class="btn btn-xs btn-ghost" onclick="manualBackup()">立即备份</button>
        </div>
      </div>
      <div class="muted" style="margin-bottom:10px;">写操作前自动留存快照可一键回滚；建议定期点「下载到本机」留存异地备份（含个人配置请勿公开分享）。</div>
      ${bkRows}
    </div>

    <div class="card">
      <div class="card-header"><h3 class="card-title">安全与 API 密钥</h3></div>
      <div class="form-group">
        <label>外部 AI 只读简报接口（供 Muse 等助手定时拉取 · 仅只读、不可改账）</label>
        <div class="inline-input-btn" style="margin-bottom:6px;">
          <input type="text" readonly value="${esc((state.serverUrl || location.origin).replace(/\/+$/, ""))}/api/readonly/daily-brief" id="readonlyUrlInput" />
          <button type="button" class="btn btn-sm btn-ghost" onclick="copyInputVal('readonlyUrlInput', '只读接口地址已复制')">复制</button>
        </div>
        <label style="font-size:11.5px; color:var(--text-sec);">只读密钥（Header: <code>X-Readonly-Key</code> · 请直接填进外部 AI 加密入口，勿发聊天记录）</label>
        <div class="inline-input-btn">
          <input type="password" readonly value="${esc(st.readonly_api_key || "")}" id="readonlyKeyInput" />
          <button type="button" class="btn btn-sm btn-ghost" onclick="toggleInputVis('readonlyKeyInput', this)">显示</button>
          <button type="button" class="btn btn-sm btn-ghost" onclick="copyInputVal('readonlyKeyInput', '只读密钥已复制')">复制</button>
          <button type="button" class="btn btn-sm btn-soft" onclick="rotateReadonlyKey()">重置</button>
        </div>
      </div>
      <div class="form-group divider-top">
        <label>小豆自动化 API Key（Header: X-API-Key · 读写权限）</label>
        <div class="inline-input-btn">
          <input type="password" readonly value="${esc(st.api_key)}" id="apiKeyInput" />
          <button type="button" class="btn btn-sm btn-ghost" onclick="toggleApiKeyVis(this)">显示</button>
          <button type="button" class="btn btn-sm btn-ghost" onclick="copyApiKey()">复制</button>
        </div>
      </div>
      <form id="pwdForm" class="divider-top">
        <div class="form-row">
          <div class="form-group"><label>原密码</label><input type="password" name="old_password" required /></div>
          <div class="form-group"><label>新密码 (≥4位)</label><input type="password" name="new_password" minlength="4" required /></div>
        </div>
        <button type="submit" class="btn btn-full btn-ghost">修改登录密码</button>
      </form>
    </div>

    <div class="card">
      <div class="card-header"><h3 class="card-title">演示数据与退出</h3></div>
      <div class="form-row">
        <button class="btn btn-ghost" onclick="loadDemo()">加载演示仓库</button>
        <button class="btn btn-danger-soft" onclick="clearDemo()">清空仓库数据</button>
      </div>
      <button class="btn btn-full btn-ghost" style="margin-top:10px;" onclick="logout()">锁定退出</button>
    </div>
  `;

  const submitAiProfile = async (activate) => {
    const form = document.getElementById("aiConfigForm");
    if (!form) return;
    const slot = form.dataset.slot || "slot1";
    const fd = new FormData(form);
    const payload = {
      label: String(fd.get("label") || "").trim(),
      provider: fd.get("ai_provider"),
      model: String(fd.get("ai_model") || "").trim(),
      base_url: String(fd.get("ai_base_url") || "").trim(),
      proxy_url: String(fd.get("ai_proxy_url") || "").trim(),
      ai_write_mode: fd.get("ai_write_mode"),
      activate,
    };
    const thinkMode = fd.get("ai_thinking_mode");
    const keyVal = (fd.get("ai_api_key") || "").trim();
    if (keyVal) payload.api_key = keyVal;
    try {
      if (thinkMode === "fast" || thinkMode === "deep") {
        await api("/api/settings", { method: "PUT", body: JSON.stringify({ ai_thinking_mode: thinkMode }) });
      }
      const updatedSettings = await api(`/api/ai/profiles/${slot}`, { method: "POST", body: JSON.stringify(payload) });
      if (state.dashboard) state.dashboard.settings = updatedSettings;
      if (activate) state.editingAiSlot = slot;
      form.querySelector('input[name="ai_api_key"]').value = "";
      toast(activate ? "已保存并切换到此 AI 方案" : "已保存此 AI 方案");
      renderSettings();
      if (state.activeTab === "academy" && state.academySub === "chat") renderAcademy();
    } catch (err) {
      toast(err.message);
    }
  };

  document.getElementById("aiConfigForm").onsubmit = async (e) => {
    e.preventDefault();
    await submitAiProfile(true);
  };
  window.saveAiSlotOnly = () => submitAiProfile(false);

  document.getElementById("settingsForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    await api("/api/settings", {
      method: "PUT",
      body: JSON.stringify({
        monthly_budget: Number(fd.get("monthly_budget")),
        risk_max_equity_pct: Number(fd.get("risk_max_equity_pct")),
        single_sector_max_pct: Number(fd.get("single_sector_max_pct")),
        track_cash: fd.get("track_cash") === "on",
        investor_goal: fd.get("investor_goal"),
      }),
    });
    state.rebalanceSim = null; toast("纪律参数已更新"); await refreshAll();
  };

  document.getElementById("pwdForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      const res = await api("/api/auth/change-password", { method: "POST", body: JSON.stringify({ old_password: fd.get("old_password"), new_password: fd.get("new_password") }) });
      if (res && res.token) {
        state.token = res.token;
        localStorage.setItem("wp_token", res.token);
      }
      e.target.reset(); toast(res?.message || "密码已修改"); await refreshAll();
    } catch (err) { toast(err.message); }
  };
}

window.selectEditAiSlot = (slot) => {
  state.editingAiSlot = slot;
  renderSettings();
};

let _aiSlotSwitchSeq = 0;
let _aiThinkSwitchSeq = 0;

window.setAiThinkingMode = async (mode) => {
  const st = state.dashboard?.settings;
  if (!st || (mode !== "fast" && mode !== "deep") || st.ai_thinking_mode === mode) return;
  const prev = st.ai_thinking_mode;
  st.ai_thinking_mode = mode;
  document.querySelectorAll("button[data-ai-think]").forEach((btn) => {
    btn.classList.toggle("btn-ghost", btn.getAttribute("data-ai-think") !== mode);
  });
  const seq = ++_aiThinkSwitchSeq;
  try {
    const updated = await api("/api/settings", {
      method: "PUT",
      body: JSON.stringify({ ai_thinking_mode: mode }),
    });
    if (seq !== _aiThinkSwitchSeq) return;
    if (state.dashboard) state.dashboard.settings = updated;
    toast(mode === "deep" ? "已切换：深度思考·推理（主动联网搜研报）" : "已切换：直接回答·极速模式");
  } catch (err) {
    if (seq !== _aiThinkSwitchSeq) return;
    st.ai_thinking_mode = prev;
    document.querySelectorAll("button[data-ai-think]").forEach((btn) => {
      btn.classList.toggle("btn-ghost", btn.getAttribute("data-ai-think") !== prev);
    });
    toast(err.message);
  }
};

function _syncAiSlotDomFast() {
  const st = state.dashboard?.settings || {};
  const activeSlot = st.ai_active_slot || "slot1";
  const titleEl = document.getElementById("aiChatModelTitle");
  if (titleEl) {
    titleEl.innerHTML = `${ICONS.spark} ${esc(st.ai_model || "gemini-2.5-flash")}`;
  }
  document.querySelectorAll("button[data-ai-slot]").forEach((btn) => {
    const sl = btn.getAttribute("data-ai-slot");
    const isAct = sl === activeSlot;
    btn.classList.toggle("btn-ghost", !isAct);
    const label = sl === "slot1" ? "方案1" : "方案2";
    btn.textContent = label + (isAct ? " ✓" : "");
  });
}

window.switchAiSlot = async (slot) => {
  const st = state.dashboard?.settings;
  if (!st || st.ai_active_slot === slot) return;
  const prevSettings = JSON.parse(JSON.stringify(st));
  const target = (st.ai_profiles || {})[slot];
  const prevConfigured = !!st.ai_api_key_configured;

  // 1. Optimistic instant UI update (0ms latency, preserves chat input & scroll)
  state.editingAiSlot = slot;
  st.ai_active_slot = slot;
  if (target) {
    if (target.provider) st.ai_provider = target.provider;
    if (target.model) st.ai_model = target.model;
    st.ai_base_url = target.base_url || "";
    st.ai_proxy_url = target.proxy_url || "";
    st.ai_api_key_configured = !!target.api_key_configured;
    st.ai_api_key_masked = target.api_key_masked || "";
  }

  if (state.activeTab === "settings") {
    renderSettings();
  } else if (state.activeTab === "academy" && state.academySub === "chat") {
    if (prevConfigured !== !!st.ai_api_key_configured) {
      const inp = document.getElementById("chatInput");
      const draftVal = inp ? inp.value : "";
      renderAcademy();
      const newInp = document.getElementById("chatInput");
      if (newInp && draftVal) newInp.value = draftVal;
    } else {
      _syncAiSlotDomFast();
    }
  } else {
    _syncAiSlotDomFast();
  }

  const seq = ++_aiSlotSwitchSeq;
  try {
    const updatedSettings = await api("/api/ai/profiles/switch", {
      method: "POST",
      body: JSON.stringify({ slot }),
    });
    if (seq !== _aiSlotSwitchSeq) return;
    if (state.dashboard) state.dashboard.settings = updatedSettings;
    if (state.activeTab === "settings") {
      renderSettings();
    } else {
      _syncAiSlotDomFast();
    }
    toast(`已切换到 ${updatedSettings.ai_model || slot}`);
  } catch (err) {
    if (seq !== _aiSlotSwitchSeq) return;
    if (state.dashboard) state.dashboard.settings = prevSettings;
    if (state.activeTab === "settings") renderSettings();
    else _syncAiSlotDomFast();
    toast(err.message);
  }
};

window.onAiProviderSwitch = () => {
  const p = document.getElementById("aiProvSel").value;
  const mEl = document.getElementById("aiModelInp");
  const bEl = document.getElementById("aiBaseInp");
  const xEl = document.getElementById("aiProxyInp");
  const curModel = (mEl.value || "").trim();
  const curBase = (bEl.value || "").trim();
  if (p === "gemini") {
    if (!curModel || curModel === "deepseek-chat") mEl.value = "gemini-2.5-flash";
    if (!curBase || curBase === "https://api.deepseek.com/v1") bEl.value = "https://generativelanguage.googleapis.com/v1beta";
    if (!(xEl.value || "").trim()) xEl.value = "http://127.0.0.1:18080";
  } else {
    if (!curModel || curModel === "gemini-2.5-flash") mEl.value = "deepseek-chat";
    if (!curBase || curBase.includes("generativelanguage.googleapis.com")) bEl.value = "https://api.deepseek.com/v1";
    if ((xEl.value || "").trim() === "http://127.0.0.1:18080") xEl.value = "";
  }
};

window.testAiConn = async () => {
  toast("正在通过 VPS 测试 AI 连通...");
  const box = document.getElementById("aiTestResult");
  if (box) {
    box.classList.remove("hidden");
    box.textContent = "正在向当前接口发起探测请求...";
  }
  try {
    const r = await api("/api/ai/test", { method: "POST" });
    const actual = r.actual_model || "(接口未返回 model 字段)";
    const same = r.actual_model && r.actual_model === r.model;
    toast(`AI 连通成功 · 实际返回：${actual}`);
    if (box) {
      const tu = r.usage && r.usage.total_tokens ? ` ｜ 本次探测：<code>${fmtTokens(r.usage.total_tokens)} tok</code> (↑${fmtTokens(r.usage.prompt_tokens)} ↓${fmtTokens(r.usage.completion_tokens)})` : "";
      box.innerHTML = `<strong>连通成功</strong> · 引擎：<code>${esc(r.provider)}</code>${same ? "（配置与实际一致）" : ""}<br/>配置模型：<code>${esc(r.model)}</code> ｜ 上游实际返回：<code>${esc(actual)}</code><br/>接口地址：<code>${esc(r.base_url || "")}</code> ｜ 回复：${esc(r.reply || "")}${tu}`;
    }
    if (r.usage && state.dashboard?.settings?.ai_usage) {
      const u = state.dashboard.settings.ai_usage;
      u.prompt_tokens = (u.prompt_tokens || 0) + (r.usage.prompt_tokens || 0);
      u.completion_tokens = (u.completion_tokens || 0) + (r.usage.completion_tokens || 0);
      u.total_tokens = (u.total_tokens || 0) + (r.usage.total_tokens || 0);
      u.calls = (u.calls || 0) + (r.usage.calls || 0);
      const sumEl = document.getElementById("aiUsageSummary");
      if (sumEl) {
        sumEl.innerHTML = `<strong>累计 Token 用量</strong>：共 <code>${fmtTokens(u.total_tokens)}</code>（输入 ${fmtTokens(u.prompt_tokens)} · 输出 ${fmtTokens(u.completion_tokens)} · ${u.calls || 0} 次请求）${u.reset_at ? ` · 自 ${esc(u.reset_at)}` : ""}`;
      }
    }
  } catch (err) {
    toast(err.message);
    if (box) box.textContent = `测试失败：${err.message}`;
  }
};

window.resetAiUsage = async () => {
  if (!confirm("确定把本地累计 Token 统计清零吗？（不影响智谱/大模型官方后台账单）")) return;
  await api("/api/ai/usage/reset", { method: "POST" });
  toast("Token 累计统计已清零");
  await refreshAll();
};

window.saveServerUrl = () => {
  const val = document.getElementById("settingsServerUrl").value.trim().replace(/\/+$/, "");
  state.serverUrl = val;
  localStorage.setItem("wp_server_url", val);
  toast("服务器地址已保存");
};
window.manualBackup = async () => {
  await api("/api/backups?tag=manual", { method: "POST" });
  toast("快照备份已创建"); await refreshAll();
};
window.downloadDbBackup = async (file = "") => {
  try {
    toast("正在生成 SQLite 热备并下载…");
    const qs = file ? `?file=${encodeURIComponent(file)}` : "";
    const resp = await fetch(buildUrl(`/api/backups/download${qs}`), {
      headers: state.token ? { Authorization: `Bearer ${state.token}` } : {},
    });
    if (!resp.ok) throw new Error(`下载失败 (${resp.status})`);
    const blob = await resp.blob();
    const cd = resp.headers.get("content-disposition") || "";
    const m = cd.match(/filename="?([^";]+)"?/i);
    const fname = m ? m[1] : (file || `wealthpilot_backup_${new Date().toISOString().slice(0, 10)}.db`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = fname;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    toast(`已下载账本备份：${fname}`);
    if (state.activeTab === "settings") ensureTabData("settings", true).then(() => renderSettings());
  } catch (err) {
    toast(err.message || "下载失败");
  }
};
window.restoreBackup = async (file) => {
  if (!confirm(`确定恢复到备份 ${file} 吗？（恢复前会自动再留一份当前快照）`)) return;
  await api(`/api/backups/${encodeURIComponent(file)}/restore`, { method: "POST" });
  toast("已恢复到所选备份"); await refreshAll();
};
window.openCreateDca = () => {
  if (!state.holdings.length) return toast("请先添加至少一只基金标的");
  const hOpts = state.holdings.map((h) => `<option value="${h.id}">${esc(h.name)} (${esc(h.code)})</option>`).join("");
  const aOpts = state.accounts.map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join("");
  openModal(
    "新建定投计划",
    `<form id="dcaCreateForm">
      <div class="form-group"><label>定投基金</label><select name="holding_id">${hOpts}</select></div>
      <div class="form-group"><label>归属账户</label><select name="account_id">${aOpts}</select></div>
      <div class="form-row">
        <div class="form-group"><label>周期</label><select name="frequency"><option value="monthly">每月定投</option><option value="weekly">每周定投</option></select></div>
        <div class="form-group"><label>执行日</label><input type="number" name="day_of_period" value="10" min="1" max="28" required /></div>
      </div>
      <div class="form-group"><label>每期金额 (¥)</label><input type="number" step="10" name="amount" value="500" required /></div>
      <div class="form-group"><label>备注</label><input type="text" name="note" /></div>
      <button type="submit" class="btn btn-full">创建定投计划</button>
    </form>`
  );
  document.getElementById("dcaCreateForm").onsubmit = async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    await api("/api/dca-plans", { method: "POST", body: JSON.stringify({ holding_id: Number(fd.get("holding_id")), account_id: Number(fd.get("account_id")), frequency: fd.get("frequency"), day_of_period: Number(fd.get("day_of_period")), amount: Number(fd.get("amount")), note: fd.get("note") || "" }) });
    closeModal(); toast("定投计划已创建"); await refreshAll();
  };
};
window.removeDca = async (id) => { await api(`/api/dca-plans/${id}`, { method: "DELETE" }); toast("定投计划已删除"); await refreshAll(); };
window.saveAllocations = async () => {
  const map = {};
  document.querySelectorAll("#allocEditor input").forEach((inp) => {
    const cat = inp.dataset.cat;
    map[cat] = map[cat] || { category: cat, target_pct: 0, max_pct: 100 };
    map[cat][inp.dataset.field] = Number(inp.value || 0);
  });
  await api("/api/allocations", { method: "PUT", body: JSON.stringify({ items: Object.values(map) }) });
  state.rebalanceSim = null; toast("目标配比已保存"); await refreshAll();
};
window.toggleInputVis = (id, btn) => {
  const inp = document.getElementById(id);
  if (!inp) return;
  const show = inp.type === "password";
  inp.type = show ? "text" : "password";
  if (btn) btn.textContent = show ? "隐藏" : "显示";
};
window.copyInputVal = async (id, msg) => {
  const inp = document.getElementById(id);
  if (!inp) return;
  await navigator.clipboard.writeText(inp.value);
  toast(msg || "已复制");
};
window.rotateReadonlyKey = async () => {
  if (!confirm("确定重置只读密钥吗？重置后旧密钥会立即失效，需要在 Muse 中更新新密钥。")) return;
  try {
    const updated = await api("/api/settings/rotate-readonly-key", { method: "POST" });
    if (state.dashboard) state.dashboard.settings = updated;
    renderSettings();
    toast("只读密钥已重置");
  } catch (err) { toast(err.message); }
};
window.toggleApiKeyVis = (btn) => window.toggleInputVis("apiKeyInput", btn);
window.copyApiKey = async () => window.copyInputVal("apiKeyInput", "API Key 已复制");
window.loadDemo = async () => { await api("/api/demo/load", { method: "POST" }); state.rebalanceSim = null; toast("已加载演示成长仓库"); await refreshAll(); switchTab("overview"); };
window.clearDemo = async () => {
  if (!confirm("确定清空仓库数据吗？（内置 16 节技巧库会保留）")) return;
  await api("/api/demo/clear", { method: "POST" });
  state.aiBundle = null; state.rebalanceSim = null; toast("仓库已清空"); await refreshAll();
};
window.logout = () => { state.token = ""; localStorage.removeItem("wp_token"); localStorage.removeItem("wp_boot_cache_v1"); showLock(); };

// ---------- Bootstrap ----------
document.getElementById("btnJumpAi").onclick = () => {
  state.academySub = "chat";
  switchTab("academy");
};

document.getElementById("btnThemeToggle").onclick = () => {
  state.theme = state.theme === "dark" ? "light" : "dark";
  localStorage.setItem("wp_theme", state.theme);
  applyTheme();
};

document.getElementById("btnTestConn").onclick = async () => {
  const url = document.getElementById("loginServerUrl").value.trim().replace(/\/+$/, "");
  const effectiveBase = url || (window.location.pathname.startsWith("/wealth-app") ? "/wealth-app" : "");
  try {
    const r = await fetch(`${effectiveBase}/api/health`);
    const d = await r.json();
    toast(d.status === "ok" ? `连接成功 · WealthPilot v${d.version}` : "连接异常");
  } catch (_) { toast("无法连接服务器，请检查 HTTPS 地址与网络"); }
};

document.getElementById("loginForm").onsubmit = async (e) => {
  e.preventDefault();
  const url = document.getElementById("loginServerUrl").value.trim().replace(/\/+$/, "");
  state.serverUrl = url;
  localStorage.setItem("wp_server_url", url);
  const pwd = document.getElementById("loginPassword").value;
  try {
    const res = await api("/api/auth/login", { method: "POST", body: JSON.stringify({ password: pwd }) });
    state.token = res.token;
    localStorage.setItem("wp_token", res.token);
    document.getElementById("loginPassword").value = "";
    showApp();
    await refreshAll();
    maybeAutoSyncMarket();
  } catch (err) { toast(err.message); }
};

async function maybeAutoSyncMarket() {
  try {
    if (!state.token || !state.holdings?.length) return;
    const last = Number(localStorage.getItem("wp_last_auto_sync") || "0");
    if (Date.now() - last < 5 * 60 * 1000) return;
    localStorage.setItem("wp_last_auto_sync", String(Date.now()));
    const res = await api("/api/market/sync", { method: "POST" });
    if (res?.indices) state.indices = res.indices;
    if (res?.dashboard) state.dashboard = res.dashboard;
    if (res?.holdings) state.holdings = res.holdings;
    if (res?.watchlist) state.watchlist = res.watchlist;
    if (state.dashboard?.summary?.as_of) {
      document.getElementById("topbarSub").textContent = `个人私有库 · ${state.dashboard.summary.as_of.slice(5)}`;
    }
    renderActiveTab();
  } catch (_) {}
}

document.querySelectorAll(".nav-btn").forEach((btn) => { btn.onclick = () => switchTab(btn.dataset.tab); });
document.getElementById("modalClose").onclick = closeModal;
document.getElementById("modalBackdrop").onclick = (e) => { if (e.target.id === "modalBackdrop") closeModal(); };

window.shiftDailyCalMonth = (delta) => {
  const base = state.dailyCalMonth || new Date().toISOString().slice(0, 7);
  const [y, m] = base.split("-").map(Number);
  const dt = new Date(y, (m || 1) - 1 + delta, 1);
  state.dailyCalMonth = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}`;
  state.dailyCalSelectedDate = "";
  openAssetBreakdown("calendar");
};

window.jumpDailyCalLatest = () => {
  state.dailyCalMonth = "";
  state.dailyCalSelectedDate = "";
  openAssetBreakdown("calendar");
};

window.selectDailyProfitDate = (dateStr) => {
  if (!dateStr) return;
  state.dailyCalMonth = dateStr.slice(0, 7);
  state.dailyCalSelectedDate = dateStr;
  openAssetBreakdown("calendar");
};

function renderDailyProfitCalendarBody(s) {
  const allRows = buildDailyProfitRows(s);
  const latestDate = allRows.length ? allRows[allRows.length - 1].date : (String(s.as_of || "").slice(0, 10) || new Date().toISOString().slice(0, 10));
  const latestMonth = latestDate.slice(0, 7);
  const curMonth = state.dailyCalMonth || latestMonth;
  const [yr, mo] = curMonth.split("-").map(Number);

  const byDate = {};
  allRows.forEach((r) => { byDate[r.date] = r; });
  const monthRows = allRows.filter((r) => r.date.startsWith(curMonth));

  const mTotal = monthRows.reduce((acc, r) => acc + r.pnl, 0);
  const mWin = monthRows.filter((r) => r.pnl > 0).length;
  const mLoss = monthRows.filter((r) => r.pnl < 0).length;
  const mWinRate = mWin + mLoss > 0 ? Math.round((mWin / (mWin + mLoss)) * 100) : 0;
  const bestRow = monthRows.length ? monthRows.reduce((a, b) => (b.pnl > a.pnl ? b : a), monthRows[0]) : null;
  const worstRow = monthRows.length ? monthRows.reduce((a, b) => (b.pnl < a.pnl ? b : a), monthRows[0]) : null;

  let selDate = state.dailyCalSelectedDate;
  if (!selDate || !selDate.startsWith(curMonth) || !byDate[selDate]) {
    selDate = monthRows.length ? monthRows[monthRows.length - 1].date : "";
  }
  const selRow = selDate ? byDate[selDate] : null;
  const todayStr = String(s.as_of || "").slice(0, 10);

  // Build Monday-first calendar cells
  const firstDayObj = new Date(yr, mo - 1, 1);
  const startOffset = (firstDayObj.getDay() + 6) % 7; // Mon=0 .. Sun=6
  const daysInMonth = new Date(yr, mo, 0).getDate();
  const weekdays = ["一", "二", "三", "四", "五", "六", "日"];

  const cells = [];
  for (let i = 0; i < startOffset; i++) {
    cells.push(`<div class="profit-cal-cell empty"></div>`);
  }
  for (let d = 1; d <= daysInMonth; d++) {
    const ds = `${yr}-${String(mo).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
    const r = byDate[ds];
    const isToday = ds === todayStr;
    const isSel = ds === selDate;
    if (r) {
      const tone = r.pnl > 0 ? "day-up" : r.pnl < 0 ? "day-down" : "day-flat";
      const valTxt = `${r.is_est ? "估" : ""}${fmtCompactDaily(r.pnl)}`;
      cells.push(`<div class="profit-cal-cell has-data ${tone} ${isSel ? "is-selected" : ""} ${isToday ? "is-today" : ""}" onclick="selectDailyProfitDate('${ds}')">
        <div class="cal-day-num">${d}</div>
        <div class="cal-day-val num">${esc(valTxt)}</div>
      </div>`);
    } else {
      cells.push(`<div class="profit-cal-cell ${isToday ? "is-today" : ""}">
        <div class="cal-day-num muted">${d}</div>
        <div class="cal-day-val muted" style="opacity:0.35;">-</div>
      </div>`);
    }
  }

  const fmtWd = (ds) => {
    const [yy, mm, dd] = ds.split("-").map(Number);
    const w = new Date(yy, mm - 1, dd).getDay();
    return "周" + ["日", "一", "二", "三", "四", "五", "六"][w];
  };

  const detailHtml = selRow
    ? `<div class="daily-detail-card">
        <div style="display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap;">
          <div>
            <span style="font-weight:700; font-size:13px;">${esc(selRow.date)} ${fmtWd(selRow.date)}</span>
            ${selRow.is_est
              ? `<span class="pill" style="margin-left:6px; font-size:10px; padding:1px 6px; background:rgba(59,130,246,0.12); color:#2563eb;">盘中估值</span>`
              : `<span class="pill pill-down" style="margin-left:6px; font-size:10px; padding:1px 6px;">收盘快照</span>`}
          </div>
          <div style="text-align:right;">
            <span class="num ${colorClass(selRow.pnl)}" style="font-weight:800; font-size:15px;">${fmtSigned(selRow.pnl, "", true)}</span>
            <span class="num ${colorClass(selRow.pct)}" style="font-size:12px; font-weight:700; margin-left:5px;">(${fmtSigned(selRow.pct, "%")})</span>
          </div>
        </div>
        <div class="daily-detail-meta num">
          <span>累计总盈亏 <b class="${colorClass(selRow.total_profit)}">${fmtSigned(selRow.total_profit, "", true)}</b></span>
          <span>当日${s.track_cash ? "总资产" : "在投市值"} <b>${fmtMoney(selRow.total_assets, true)}</b></span>
          <span>个人净值 <b>${selRow.unit_nav.toFixed(4)}</b></span>
        </div>
      </div>`
    : `<div class="muted" style="text-align:center; padding:10px 0; font-size:12px;">${yr}年${mo}月暂无收益快照记录</div>`;

  const listRows = [...monthRows]
    .reverse()
    .map((r) => {
      const isSel = r.date === selDate;
      return `<div class="sector-rank-row ${isSel ? "daily-row-active" : ""}" style="cursor:pointer;" onclick="selectDailyProfitDate('${esc(r.date)}')">
        <div>
          <div style="font-weight:700; font-size:12.5px; display:flex; align-items:center; gap:6px;">
            <span>${esc(r.date.slice(5))} ${fmtWd(r.date)}</span>
            ${r.is_est ? `<span class="pill" style="font-size:9.5px; padding:1px 5px; background:rgba(59,130,246,0.12); color:#2563eb;">盘中估</span>` : ""}
          </div>
          <div class="muted num" style="font-size:11px;">累计 ${fmtSigned(r.total_profit, "", true)} · 净值 ${r.unit_nav.toFixed(4)}</div>
        </div>
        <div style="text-align:right;">
          <div class="num ${colorClass(r.pnl)}" style="font-weight:700; font-size:13.5px;">${fmtSigned(r.pnl, "", true)}</div>
          <div class="num ${colorClass(r.pct)}" style="font-size:11px;">${fmtSigned(r.pct, "%")}</div>
        </div>
      </div>`;
    })
    .join("");

  return `
    <div style="margin-bottom:12px;">
      <div class="cal-month-bar">
        <button type="button" class="btn btn-xs btn-ghost" onclick="shiftDailyCalMonth(-1)">‹ 上月</button>
        <div style="display:flex; align-items:center; gap:6px;">
          <strong style="font-size:14px;">${yr}年${String(mo).padStart(2, "0")}月</strong>
          ${curMonth !== latestMonth ? `<button type="button" class="btn btn-xs btn-soft" onclick="jumpDailyCalLatest()">回最新</button>` : ""}
        </div>
        <button type="button" class="btn btn-xs btn-ghost" onclick="shiftDailyCalMonth(1)">下月 ›</button>
      </div>

      <div class="indices-grid cols-3-fixed" style="margin-bottom:10px;">
        <div class="index-tile" style="cursor:default;">
          <div class="idx-name">本月收益合计</div>
          <div class="idx-price num ${colorClass(mTotal)}" style="font-size:13.5px;">${fmtSigned(mTotal, "", true)}</div>
          <div class="muted" style="font-size:10px;">${monthRows.length} 个记录日</div>
        </div>
        <div class="index-tile" style="cursor:default;">
          <div class="idx-name">红盘 / 绿盘</div>
          <div class="idx-price num" style="font-size:13px;"><span class="up">${mWin}红</span> · <span class="down">${mLoss}绿</span></div>
          <div class="muted" style="font-size:10px;">日胜率 ${mWinRate}%</div>
        </div>
        <div class="index-tile" style="cursor:default;">
          <div class="idx-name">单日极值</div>
          <div class="idx-chg num up" style="font-size:11px; margin-top:2px;">最高 ${bestRow ? fmtCompactDaily(bestRow.pnl) : "--"}</div>
          <div class="idx-chg num down" style="font-size:11px;">最低 ${worstRow ? fmtCompactDaily(worstRow.pnl) : "--"}</div>
        </div>
      </div>

      <div class="profit-cal-head">${weekdays.map((w) => `<span>${w}</span>`).join("")}</div>
      <div class="profit-cal-grid">${cells.join("")}</div>

      ${detailHtml}

      ${monthRows.length >= 2 ? `<div style="margin-top:10px;">
        <div class="indices-label"><span>本月每日收益柱状图（点击柱子切换日期）</span><span>红盈 · 绿亏</span></div>
        ${renderDailyProfitBarSVG(monthRows, { height: 132, maxBars: 31, selectable: true, selectedDate: selDate })}
      </div>` : ""}

      <div class="divider-top" style="margin-top:10px;">
        <div class="indices-label"><span>本月每日收益明细（最新在前）</span><span>共 ${monthRows.length} 天</span></div>
        <div class="sector-rank-list">${listRows || '<div class="muted">当月暂无记录</div>'}</div>
      </div>
    </div>
  `;
}

window.openAssetBreakdown = (tab = "overview", focusDate = "") => {
  const dash = state.dashboard;
  if (!dash) return;
  const s = dash.summary;
  const total = Math.max(0, Number(s.total_assets || 0));
  const activeTab = tab === "day" ? "day" : tab === "calendar" ? "calendar" : "overview";
  if (focusDate) {
    state.dailyCalMonth = focusDate.slice(0, 7);
    state.dailyCalSelectedDate = focusDate;
  }

  const bucketRows = (s.allocations || [])
    .map((a) => `<div class="legend-row" style="padding:5px 0;">
        <span><i class="legend-dot" style="background:${a.color}"></i>${esc(a.label)}</span>
        <span class="num"><b>${fmtMoney(a.value, true)}</b> · ${a.actual_pct}%</span>
      </div>`)
    .join("");

  const sectorRows = (s.sector_exposure || [])
    .map(
      (sec) => `<div style="margin-bottom:8px;">
        <div style="display:flex; justify-content:space-between; font-size:12px; margin-bottom:3px;">
          <span><b>${esc(sec.sector)}</b> <span class="muted">(${sec.holdings_count}只)</span></span>
          <span class="num">${fmtMoney(sec.value, true)} · <b>${sec.pct}%</b></span>
        </div>
        <div class="bar-track" style="margin:0; height:6px;"><div class="bar-fill" style="width:${Math.min(100, sec.pct)}%"></div></div>
      </div>`
    )
    .join("");

  const acctRows = (state.accounts || [])
    .filter((a) => a.total_value > 0 || a.cash_balance > 0)
    .map((a) => {
      const pct = total > 0 ? ((a.total_value / total) * 100).toFixed(1) : "0.0";
      return `<div class="board-mini">
        <span><b>${esc(a.name)}</b> <span class="muted">(${pct}%)</span></span>
        <span class="num"><b>${fmtMoney(a.total_value, true)}</b></span>
      </div>`;
    })
    .join("");

  const activeHoldings = (state.holdings || []).filter((h) => h.shares > 0);
  const holdingRows = activeHoldings
    .map((h) => {
      const pct = total > 0 ? ((h.market_value / total) * 100).toFixed(1) : "0.0";
      const holdTxt =
        h.holding_days !== null && h.holding_days !== undefined
          ? h.unit_label === "份"
            ? Number(h.locked_7d_shares || 0) > 0.01
              ? ` · 持有${h.holding_days}天(${String(h.next_free_7d_date || "").slice(5)}满7天)`
              : ` · 持有${h.holding_days}天(已满7天)`
            : ` · 持有${h.holding_days}天`
          : "";
      const subTxt = (h.sub_tags || "").trim() ? ` [${esc(h.sub_tags)}]` : "";
      const costVal = h.cost_value ?? (Number(h.shares || 0) * Number(h.avg_cost || 0));
      return `<div class="sector-rank-row">
        <div>
          <div style="font-weight:700; font-size:12.5px;">${esc(h.name)} <span class="muted num">${esc(h.code)}</span></div>
          <div class="muted num" style="font-size:11px;">#${esc(h.sector)}${subTxt} · 买入 ${fmtMoney(costVal, true)} · 占比 ${pct}%${holdTxt}</div>
        </div>
        <div style="text-align:right;">
          <div class="num" style="font-weight:700; font-size:13px;">${fmtMoney(h.market_value, true)}</div>
          <div class="num ${colorClass(h.unrealized_pnl)}" style="font-size:11px;">累计 ${fmtSigned(h.unrealized_pnl, "", true)} (${fmtSigned(h.unrealized_pnl_pct, "%")})</div>
        </div>
      </div>`;
    })
    .join("");

  const daySorted = [...activeHoldings].sort((a, b) => {
    const aHas = a.price_is_today || (a.est_day_pnl !== null && a.est_day_pnl !== undefined) ? 1 : 0;
    const bHas = b.price_is_today || (b.est_day_pnl !== null && b.est_day_pnl !== undefined) ? 1 : 0;
    if (bHas !== aHas) return bHas - aHas;
    const aVal = a.price_is_today ? Number(a.day_pnl || 0) : Number(a.est_day_pnl || 0);
    const bVal = b.price_is_today ? Number(b.day_pnl || 0) : Number(b.est_day_pnl || 0);
    return Math.abs(bVal) - Math.abs(aVal);
  });
  const todayUpdatedCount = daySorted.filter((h) => h.price_is_today).length;
  const estCount = daySorted.filter((h) => !h.price_is_today && h.est_day_pnl !== null && h.est_day_pnl !== undefined).length;
  const dayRows = daySorted
    .map((h) => {
      const isToday = !!h.price_is_today;
      const hasEst = !isToday && h.est_day_pct !== null && h.est_day_pct !== undefined;
      const dPnl = Number(h.day_pnl || 0);
      const dPct = Number(h.day_pct || 0);
      const ePnl = Number(h.est_day_pnl || 0);
      const ePct = Number(h.est_day_pct || 0);
      const lPnl = Number(h.latest_day_pnl || 0);
      const lPct = Number(h.latest_day_pct || 0);
      const updShort = h.price_updated_at ? String(h.price_updated_at).slice(5, 16) : "";
      const subStatus = isToday
        ? `<span class="pill pill-down" style="font-size:10px; padding:1px 6px;">今日已确认${updShort ? " · " + esc(updShort) : ""}</span>`
        : hasEst
          ? `<span class="pill" style="font-size:10px; padding:1px 6px; background:rgba(59,130,246,0.12); color:#2563eb;">${esc(h.est_source || "盘中估值")}${h.est_updated_at ? " · " + esc(h.est_updated_at) : ""}</span>`
          : `<span class="muted" style="font-size:10.5px;">待晚间出净值（最近 ${updShort ? esc(updShort) : "上一交易日"}：${fmtSigned(lPnl, "", true)} / ${fmtSigned(lPct, "%")}）</span>`;
      const rightVal = isToday
        ? fmtSigned(dPnl, "", true)
        : hasEst
          ? fmtSigned(ePnl, "", true)
          : "¥0.00";
      const rightPct = isToday
        ? fmtSigned(dPct, "%")
        : hasEst
          ? `${fmtSigned(ePct, "%")}${h.est_price ? " · 估" + Number(h.est_price).toFixed(4) : ""}`
          : "未出今日净值";
      const rightCls = isToday ? colorClass(dPnl) : hasEst ? colorClass(ePnl) : "muted";
      const rightPctCls = isToday ? colorClass(dPct) : hasEst ? colorClass(ePct) : "muted";
      const costVal = h.cost_value ?? (Number(h.shares || 0) * Number(h.avg_cost || 0));
      return `<div class="sector-rank-row">
        <div style="min-width:0; flex:1; padding-right:8px;">
          <div style="font-weight:700; font-size:12.5px;">${esc(h.name)} <span class="muted num">${esc(h.code)}</span></div>
          <div style="margin-top:3px; display:flex; align-items:center; gap:5px; flex-wrap:wrap;">
            <span class="muted num" style="font-size:11px;">#${esc(h.sector)} · 买入 ${fmtMoney(costVal, true)} · 市值 ${fmtMoney(h.market_value, true)}</span>
          </div>
          <div style="margin-top:3px;">${subStatus}</div>
        </div>
        <div style="text-align:right; flex-shrink:0;">
          <div class="num ${rightCls}" style="font-weight:700; font-size:13.5px;">${rightVal}</div>
          <div class="num ${rightPctCls}" style="font-size:11px;">${rightPct}</div>
        </div>
      </div>`;
    })
    .join("");

  const overviewBody = `
    <div style="margin-bottom:14px;">
      <div class="indices-label"><span>资产大类分布</span><span>权益合计 ${s.equity_ratio}%</span></div>
      <div class="donut-layout" style="margin-bottom:8px;">
        ${renderDonutSVG(s.allocations || [])}
        <div class="donut-legend">${bucketRows}</div>
      </div>
    </div>

    <div class="divider-top" style="margin-bottom:14px;">
      <div class="indices-label"><span>一级分类分布</span><span>共 ${activeHoldings.length} 只</span></div>
      ${sectorRows || '<div class="muted">暂无持仓板块</div>'}
    </div>

    ${acctRows ? `<div class="divider-top" style="margin-bottom:14px;">
      <div class="indices-label"><span>账户分布</span><span>${s.track_cash ? "含现金 " + fmtMoney(s.total_cash, true) : "仅统计在投持仓"}</span></div>
      <div style="display:flex; flex-direction:column; gap:6px;">${acctRows}</div>
    </div>` : ""}

    <div class="divider-top" style="margin-bottom:12px;">
      <div class="indices-label"><span>持仓标的占比 (${activeHoldings.length})</span><span>点击管理持仓</span></div>
      <div class="sector-rank-list">${holdingRows || '<div class="muted">暂无持仓</div>'}</div>
    </div>
  `;

  const dayBody = `
    <div style="margin-bottom:12px;">
      <div class="indices-label">
        <span>各基金 / 黄金今日盈亏分布 (${daySorted.length})</span>
        <span>官方确认 ${todayUpdatedCount} · 盘中估值 ${estCount}</span>
      </div>
      <div class="muted" style="font-size:11.5px; margin-bottom:8px;">联接/指数基金按对应场内 ETF 或指数实时估算，主动基金按十大重仓股加权估算；晚间 20:00–22:00 官方净值公布后将自动切回精确净值。</div>
      <div class="sector-rank-list">${dayRows || '<div class="muted">暂无持仓</div>'}</div>
    </div>
  `;

  const displayDayProfit = s.has_intraday_est ? s.est_day_profit : s.day_profit;
  const calBody = activeTab === "calendar" ? renderDailyProfitCalendarBody(s) : "";
  openModal(
    "总资产与每日收益",
    `<div>
      <div class="indices-grid cols-4" style="margin-bottom:12px;">
        <div class="index-tile" style="cursor:pointer; ${activeTab === "overview" ? "border-color:var(--primary);" : ""}" onclick="openAssetBreakdown('overview')"><div class="idx-name">${s.track_cash ? "总资产" : "在投总市值"}</div><div class="idx-price num">${fmtMoney(s.total_assets, true)}</div></div>
        <div class="index-tile" style="cursor:pointer;" onclick="openAssetBreakdown('overview')"><div class="idx-name">净投入本金</div><div class="idx-price num">${fmtMoney(s.net_principal, true)}</div></div>
        <div class="index-tile" style="cursor:pointer; ${activeTab === "calendar" ? "border-color:var(--primary);" : ""}" onclick="openAssetBreakdown('calendar')"><div class="idx-name">累计盈亏</div><div class="idx-price num ${colorClass(s.total_profit)}">${fmtSigned(s.total_profit, "", true)}</div></div>
        <div class="index-tile" style="cursor:pointer; ${activeTab === "day" ? "border-color:var(--primary);" : ""}" onclick="openAssetBreakdown('day')"><div class="idx-name">${s.has_intraday_est ? "今日估值" : "今日盈亏"}</div><div class="idx-price num ${colorClass(displayDayProfit)}">${fmtSigned(displayDayProfit, "", true)}</div></div>
      </div>

      <div class="seg-tabs" style="margin-bottom:12px;">
        <button type="button" class="seg-btn ${activeTab === "overview" ? "active" : ""}" onclick="openAssetBreakdown('overview')">总资产分布</button>
        <button type="button" class="seg-btn ${activeTab === "day" ? "active" : ""}" onclick="openAssetBreakdown('day')">今日盈亏</button>
        <button type="button" class="seg-btn ${activeTab === "calendar" ? "active" : ""}" onclick="openAssetBreakdown('calendar')">每日收益</button>
      </div>

      ${activeTab === "day" ? dayBody : activeTab === "calendar" ? calBody : overviewBody}

      <button type="button" class="btn btn-full btn-soft" onclick="closeModal(); switchTab('warehouse');">去仓库管理持仓 →</button>
    </div>`
  );
};

window.refreshIndices = async (reopenTab) => {
  toast("正在刷新指数与行业涨跌...");
  try {
    state.indices = await api("/api/market/indices?force=true");
    renderOverview();
    if (reopenTab) openMarketDetail(reopenTab);
  } catch (err) { toast(err.message); }
};

window.toggleSectorExpand = (symbol) => {
  if (!state.expandedSectors) state.expandedSectors = {};
  state.expandedSectors[symbol] = !state.expandedSectors[symbol];
  openMarketDetail("sectors");
};

window.studySectorFromMarket = (sectorName, code) => {
  closeModal();
  state.academySub = "chat";
  switchTab("academy");
  const prompt = `我想了解【${sectorName}】板块（代表ETF ${code}），请帮我建一张板块研学卡并自动跑近 1 年最大回撤与价格分位排雷`;
  const box = document.getElementById("chatInput");
  if (box) box.value = prompt;
  toast(`已填入【${sectorName}】研学指令，点击发送即可分析`);
};



// ---------- A-Share Real-Time Turnover & Regime Meaning ----------
function fmtTurnoverYi(yi) {
  const v = Number(yi || 0);
  if (v >= 10000) return (v / 10000).toFixed(2) + " 万亿";
  return Math.round(v).toLocaleString("en-US") + " 亿";
}

function renderTurnoverBanner(tv) {
  if (!tv || !(tv.total_yi > 0)) return "";
  const pillCls =
    tv.tone === "up" ? "pill-up" :
    tv.tone === "warn" ? "pill-gold" :
    tv.tone === "primary" ? "pill-primary" :
    tv.tone === "down" ? "pill-down" : "";
  const estTxt = tv.is_intraday && tv.est_total_yi
    ? `<span class="tv-est num">预估全天 <b>${fmtTurnoverYi(tv.est_total_yi)}</b> <span class="muted">(${Math.round(tv.progress_pct || 0)}%)</span></span>`
    : `<span class="tv-est muted">今日全天已收盘</span>`;
  return `<div class="turnover-card" onclick="openTurnoverGuideModal()">
    <div class="turnover-top">
      <div style="display:flex; align-items:baseline; gap:8px; flex-wrap:wrap;">
        <span class="turnover-title">大A实时成交额</span>
        <span class="turnover-main num">${fmtTurnoverYi(tv.total_yi)}</span>
        <span class="pill ${pillCls}" style="font-size:10.5px; padding:2px 7px;">${esc(tv.level_label || "")}</span>
      </div>
      <span class="muted" style="font-size:10.5px;">含义解读 ›</span>
    </div>
    <div class="turnover-mid">
      ${estTxt}
      <span class="muted num" style="font-size:10.5px;">沪 ${Math.round(tv.sh_yi)}亿 · 深 ${Math.round(tv.sz_yi)}亿 · 北 ${Math.round(tv.bj_yi)}亿</span>
    </div>
    <div class="turnover-meaning">
      <div class="turnover-pv">${esc(tv.pv_signal || "")}</div>
      <div class="muted" style="font-size:11.5px; line-height:1.45; margin-top:2px;">${esc(tv.meaning || "")}${esc(tv.action_hint || "")}</div>
    </div>
  </div>`;
}

window.openTurnoverGuideModal = () => {
  const tv = state.indices?.a_share_turnover;
  const tiers = [
    { key: "ice", range: "< 0.8 万亿", label: "极度地量 · 冰点观望", desc: "场外增量资金枯竭，存量微弱博弈。热点难持续，适合磨底期耐心按计划定投宽基，不追题材。" },
    { key: "shrink", range: "0.8 ~ 1.2 万亿", label: "存量博弈 · 缩量轮动", desc: "资金只够支撑少数板块轮动（红利防守或单一题材），盘中脉冲易「一日游」，切忌追涨拉升。" },
    { key: "healthy", range: "1.2 ~ 1.8 万亿", label: "温和放量 · 健康活跃", desc: "市场流动性充裕且情绪理性，主线板块与成长宽基具备承接力，最适合持有与逢回调低吸。" },
    { key: "active", range: "1.8 ~ 2.5 万亿", label: "放量活跃 · 增量入场", desc: "场外资金加速流入、赚钱效应扩散，但日内振幅放大；稳住底仓少换手，严控单一赛道上限。" },
    { key: "overheat", range: "≥ 2.5 万亿", label: "天量亢奋 · 情绪过热", desc: "短线资金高度拥挤、换手剧烈，常伴随剧烈宽幅震荡或阶段高点；严禁上头追高，优先核对止盈纪律。" },
  ];

  const liveBlock = tv
    ? `<div class="turnover-modal-live">
        <div style="display:flex; justify-content:space-between; align-items:baseline; gap:8px;">
          <div>
            <div class="muted" style="font-size:11px;">沪深北全市场实时总成交额（${esc(tv.updated_at || "")}）</div>
            <div class="num" style="font-size:22px; font-weight:800; margin-top:2px;">${fmtTurnoverYi(tv.total_yi)}</div>
          </div>
          <div style="text-align:right;">
            <span class="pill pill-primary" style="font-size:11px;">${esc(tv.level_label)}</span>
            ${tv.is_intraday && tv.est_total_yi ? `<div class="muted num" style="font-size:11.5px; margin-top:4px;">预估全天 <b>${fmtTurnoverYi(tv.est_total_yi)}</b></div>` : ""}
          </div>
        </div>
        <div class="turnover-split-3 num">
          <div><span class="muted">上证</span><b>${Number(tv.sh_yi).toLocaleString("en-US", { maximumFractionDigits: 1 })} 亿</b></div>
          <div><span class="muted">深证</span><b>${Number(tv.sz_yi).toLocaleString("en-US", { maximumFractionDigits: 1 })} 亿</b></div>
          <div><span class="muted">北证</span><b>${Number(tv.bj_yi).toLocaleString("en-US", { maximumFractionDigits: 1 })} 亿</b></div>
        </div>
        ${tv.is_intraday ? `<div style="margin-top:8px;">
          <div style="display:flex; justify-content:space-between; font-size:10.5px;" class="muted">
            <span>盘中成交量加权进度（按开盘/尾盘密集度估算）</span><span>${Math.round(tv.progress_pct || 0)}%</span>
          </div>
          <div style="height:5px; border-radius:999px; background:var(--border); overflow:hidden; margin-top:4px;">
            <div style="height:100%; width:${Math.min(100, Math.max(2, tv.progress_pct || 0))}%; background:var(--primary); border-radius:999px;"></div>
          </div>
        </div>` : ""}
        <div class="turnover-meaning" style="margin-top:10px;">
          <div class="turnover-pv">${esc(tv.pv_signal || "")}</div>
          <div class="muted" style="font-size:12px; line-height:1.5; margin-top:3px;">${esc(tv.meaning || "")}${esc(tv.action_hint || "")}</div>
        </div>
      </div>`
    : `<div class="muted" style="padding:12px 0;">暂无大 A 实时成交额数据</div>`;

  const tierHtml = tiers
    .map((t) => {
      const active = tv && tv.level_key === t.key;
      return `<div class="turnover-tier-row ${active ? "active" : ""}">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; margin-bottom:2px;">
          <strong style="font-size:12.5px;">${esc(t.label)} ${active ? '<span class="pill pill-primary" style="font-size:10px; padding:1px 6px; margin-left:4px;">当前水位</span>' : ""}</strong>
          <span class="num muted" style="font-size:11.5px; font-weight:700;">${esc(t.range)}</span>
        </div>
        <div class="muted" style="font-size:11.5px; line-height:1.45;">${esc(t.desc)}</div>
      </div>`;
    })
    .join("");

  openModal(
    "大A实时成交量与量能水位解码",
    `<div>
      ${liveBlock}
      <div class="indices-label" style="margin-top:12px;"><span>全市场成交额 5 档水位含义（基金/ETF 配置视角）</span></div>
      <div style="display:flex; flex-direction:column; gap:6px;">${tierHtml}</div>
      <div style="display:flex; gap:8px; margin-top:12px;">
        <button type="button" class="btn" style="flex:1;" onclick="askAiAboutTurnover()">✨ 结合今日量能问 AI</button>
        <button type="button" class="btn btn-soft" onclick="openMarketDetail('indices')">全部指数</button>
      </div>
    </div>`
  );
};

window.askAiAboutTurnover = () => {
  const d = state.indices || {};
  const tv = d.a_share_turnover;
  closeModal();
  state.academySub = "chat";
  switchTab("academy");
  const sh = (d.cn || []).find((x) => x.symbol === "000001");
  const sz = (d.cn || []).find((x) => x.symbol === "399001");
  const idxTxt = [
    sh ? `上证 ${sh.change_pct > 0 ? "+" : ""}${Number(sh.change_pct).toFixed(2)}%` : "",
    sz ? `深证 ${sz.change_pct > 0 ? "+" : ""}${Number(sz.change_pct).toFixed(2)}%` : "",
  ].filter(Boolean).join(" / ");

  let prompt = "请结合今日大A成交量与我当前的纯基金/黄金持仓结构，用大白话分析当下量能信号与应对纪律。";
  if (tv && tv.total_yi > 0) {
    const estPart = tv.is_intraday && tv.est_total_yi
      ? `，盘中进度 ${Math.round(tv.progress_pct || 0)}%，预估全天 ${fmtTurnoverYi(tv.est_total_yi)}`
      : "（今日已收盘）";
    prompt =
      `今日大A实时总成交额 ${fmtTurnoverYi(tv.total_yi)}（沪 ${Math.round(tv.sh_yi)}亿 / 深 ${Math.round(tv.sz_yi)}亿 / 北 ${Math.round(tv.bj_yi)}亿${estPart}），` +
      `当前量能水位【${tv.level_label}】，量价信号【${tv.pv_signal}】${idxTxt ? `，${idxTxt}` : ""}。` +
      `请结合我当前的纯基金/ETF/黄金持仓结构与满7天赎回状态，用大白话分析今天这个量能释放了什么真实信号？我今天应该躺平不动，还是需要留意什么风险或低吸机会？`;
  }

  const fillBox = () => {
    const box = document.getElementById("chatInput");
    if (box) {
      box.value = prompt;
      box.focus();
    }
  };
  fillBox();
  setTimeout(fillBox, 120);
  toast("已填入今日量能分析指令，点击发送即可调用 AI（不点不扣额度）");
};


// ---------- Precious Metals & Commodities Sparkline + Detail Trend Modal ----------
const _TREND_RANGE_LABELS = { "1d": "今日", "1m": "近1月", "3m": "近3月", "1y": "近1年", "5y": "近5年" };
const _TREND_META_FALLBACK = {
  "Au99.99": { name: "上海金", unit: "元/克", dec: 2 },
  "Ag": { name: "白银", unit: "元/克", dec: 3 },
  "Pt99.95": { name: "铂金", unit: "元/克", dec: 2 },
  "BRENT": { name: "布伦特原油", unit: "美元/桶", dec: 2 },
  "LME_CU": { name: "伦铜", unit: "美元/吨", dec: 0 },
  "159985": { name: "豆粕ETF", unit: "元", dec: 3 },
};
const _sparkInflight = new Set();

function getAssetDecimals(symbol, price, isSector = false) {
  if (_TREND_META_FALLBACK[symbol]) return _TREND_META_FALLBACK[symbol].dec;
  if (isSector) return 3;
  const p = Number(price || 0);
  return p >= 1000 ? 0 : (p < 10 ? 3 : 2);
}

function getPinnedSectorCurves() {
  const fromSettings = state.dashboard?.settings?.pinned_sector_curves;
  if (Array.isArray(fromSettings)) return fromSettings;
  return ["562500"];
}

function findLiveSectorItem(symbol) {
  const sectors = state.indices?.sectors || [];
  for (const sec of sectors) {
    if (sec.symbol === symbol) {
      return { ...sec, unit: "元", isSector: true };
    }
  }
  for (const sec of sectors) {
    for (const sub of sec.sub_sectors || []) {
      if (sub.symbol === symbol) {
        return { ...sub, unit: "元", isSector: true, parent_name: sec.name };
      }
    }
  }
  return null;
}

function getPinnedSectorItems() {
  const pins = getPinnedSectorCurves();
  const out = [];
  for (const sym of pins) {
    const it = findLiveSectorItem(sym);
    if (it) out.push(it);
  }
  return out;
}

function findLiveCommodityItem(symbol) {
  const d = state.indices || {};
  const all = [...(d.gold || []), ...(d.commodities || [])];
  const hit = all.find((x) => x.symbol === symbol);
  if (hit) return hit;
  return findLiveSectorItem(symbol);
}

window.togglePinSectorCurve = async (symbol, ev, reopenContext = "") => {
  if (ev && ev.stopPropagation) ev.stopPropagation();
  const cur = [...getPinnedSectorCurves()];
  const idx = cur.indexOf(symbol);
  const live = findLiveSectorItem(symbol);
  const label = live?.name || symbol;
  let next;
  let added = false;
  if (idx >= 0) {
    next = cur.filter((s) => s !== symbol);
  } else {
    if (cur.length >= 6) {
      toast("最多同时关注 6 个板块曲线，请先取消一个");
      return;
    }
    next = [...cur, symbol];
    added = true;
  }

  if (!state.dashboard) state.dashboard = { summary: {}, settings: {} };
  if (!state.dashboard.settings) state.dashboard.settings = {};
  state.dashboard.settings.pinned_sector_curves = next;

  renderOverview();
  if (reopenContext === "sectors") {
    openMarketDetail("sectors");
  } else if (reopenContext.startsWith("trend:")) {
    const parts = reopenContext.split(":");
    openAssetTrendModal(symbol, parts[1] || "1d", false, parts[2] || "sectors");
  }
  if (added) ensureCommoditySparksLoaded();
  toast(added ? `已将「${label}」加入关注曲线` : `已取消关注「${label}」曲线`);

  try {
    const updated = await api("/api/settings", {
      method: "PUT",
      body: JSON.stringify({ pinned_sector_curves: next }),
    });
    if (state.dashboard?.settings) {
      state.dashboard.settings = updated;
    }
  } catch (err) {
    toast(err.message || "保存关注板块失败");
  }
};

function getSparkPoints(item) {
  if (!state.sparkCache) state.sparkCache = {};
  if (Array.isArray(item?.spark) && item.spark.length >= 2) {
    state.sparkCache[item.symbol] = item.spark;
    return item.spark;
  }
  const cached = state.sparkCache[item?.symbol];
  return Array.isArray(cached) && cached.length >= 2 ? cached : [];
}

function renderMiniSparkSvg(points, changePct, uid, height = 26) {
  if (!Array.isArray(points) || points.length < 2) return "";
  const vals = points.map((v) => Number(v)).filter((v) => Number.isFinite(v) && v > 0);
  if (vals.length < 2) return "";
  const w = 120;
  const h = height;
  const padX = 1.5;
  const padY = 3.5;
  const minV = Math.min(...vals);
  const maxV = Math.max(...vals);
  const span = maxV - minV;
  const coords = vals.map((v, i) => {
    const x = padX + (i / (vals.length - 1)) * (w - padX * 2);
    const y = span > 0 ? padY + (1 - (v - minV) / span) * (h - padY * 2) : h / 2;
    return [Number(x.toFixed(1)), Number(y.toFixed(1))];
  });
  let tone = Number(changePct || 0);
  if (tone === 0) tone = vals[vals.length - 1] - vals[0];
  const strokeColor = tone > 0 ? "var(--up)" : tone < 0 ? "var(--down)" : "var(--text-muted)";
  const gradId = "spk_" + String(uid).replace(/[^a-zA-Z0-9_-]/g, "_");
  const polyPts = coords.map((c) => c[0] + "," + c[1]).join(" ");
  const firstX = coords[0][0];
  const lastX = coords[coords.length - 1][0];
  const areaD = "M " + coords.map((c) => c[0] + " " + c[1]).join(" L ") + ` L ${lastX} ${h} L ${firstX} ${h} Z`;
  return `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" class="mini-spark-svg" aria-hidden="true">
    <defs>
      <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="${strokeColor}" stop-opacity="0.24"/>
        <stop offset="100%" stop-color="${strokeColor}" stop-opacity="0.0"/>
      </linearGradient>
    </defs>
    <path d="${areaD}" fill="url(#${gradId})"></path>
    <polyline points="${polyPts}" fill="none" stroke="${strokeColor}" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"></polyline>
  </svg>`;
}

function getSector1mChangePct(item) {
  const sym = item?.symbol;
  if (!sym) return null;
  const cached1m = state.trendCache?.[`${sym}:1m`]?.data;
  if (cached1m && (cached1m.points || []).length >= 2 && Number.isFinite(Number(cached1m.change_pct))) {
    return Number(cached1m.change_pct);
  }
  const pts = getSparkPoints(item);
  if (pts.length >= 2 && Number(pts[0]) > 0) {
    return Number((((Number(pts[pts.length - 1]) - Number(pts[0])) / Number(pts[0])) * 100).toFixed(2));
  }
  return null;
}

function renderSector1mHtml(item) {
  const pct1m = getSector1mChangePct(item);
  if (pct1m == null) {
    return `<span class="muted">${esc(item?.etf_name || item?.symbol || "")}</span>`;
  }
  const cls = colorClass(pct1m);
  const sign = pct1m > 0 ? "+" : "";
  return `<span class="muted">近1月</span> <span class="${cls}" style="font-weight:700;">${sign}${pct1m.toFixed(2)}%</span>`;
}

function paintDomSparkSlots(symbol) {
  const live = findLiveCommodityItem(symbol);
  if (!live) return;
  const pts = getSparkPoints(live);
  if (pts.length < 2) return;
  let seq = 0;
  document.querySelectorAll("[data-spark-slot]").forEach((el) => {
    if (el.dataset.sparkSlot === symbol) {
      const h = el.classList.contains("modal-spark") ? 28 : 24;
      el.innerHTML = renderMiniSparkSvg(pts, live.change_pct, symbol + "_dom_" + (seq++), h);
    }
  });
  if (live.isSector) {
    document.querySelectorAll("[data-sector-1m-slot]").forEach((el) => {
      if (el.dataset.sector1mSlot === symbol) {
        el.innerHTML = renderSector1mHtml(live);
      }
    });
  }
}

let _sparkQueueRunning = false;
let _sparkQueueRescan = false;
async function ensureCommoditySparksLoaded() {
  if (!state.token) return;
  if (_sparkQueueRunning) {
    _sparkQueueRescan = true;
    return;
  }
  if (!state.sparkCache) state.sparkCache = {};
  if (!state.trendCache) state.trendCache = {};

  const collectQueue = () => {
    const d = state.indices || {};
    const items = [...(d.gold || []), ...(d.commodities || []), ...getPinnedSectorItems()];
    const seen = new Set();
    return items.filter((item) => {
      const sym = item?.symbol;
      if (!sym || seen.has(sym)) return false;
      seen.add(sym);
      return getSparkPoints(item).length < 2 && !_sparkInflight.has(sym);
    });
  };

  let queue = collectQueue();
  if (!queue.length) return;
  _sparkQueueRunning = true;

  const worker = async () => {
    while (queue.length) {
      const item = queue.shift();
      const sym = item?.symbol;
      if (!sym || getSparkPoints(item).length >= 2 || _sparkInflight.has(sym)) continue;
      _sparkInflight.add(sym);
      try {
        const res = await api(`/api/market/trend?symbol=${encodeURIComponent(sym)}&range=1m`);
        const pts = (res?.points || []).map((p) => Number(p.price)).filter((v) => v > 0);
        if (pts.length >= 2) {
          const spark20 = pts.slice(-20);
          state.sparkCache[sym] = spark20;
          item.spark = spark20;
          state.trendCache[`${sym}:1m`] = { ts: Date.now(), data: res };
          paintDomSparkSlots(sym);
        }
      } catch (_) {
      } finally {
        _sparkInflight.delete(sym);
      }
    }
  };

  try {
    while (queue.length) {
      _sparkQueueRescan = false;
      await Promise.all([worker(), worker()]);
      queue = _sparkQueueRescan ? collectQueue() : [];
    }
  } finally {
    _sparkQueueRunning = false;
    _sparkQueueRescan = false;
  }
}

function renderLargeTrendChartHtml(trendData, dec, pctMode = false) {
  const pts = (trendData?.points || []).filter((p) => Number(p?.price) > 0);
  if (pts.length < 2) {
    return `<div class="trend-empty-box muted">暂未获取到历史曲线数据</div>`;
  }
  const w = 360;
  const h = 178;
  const padL = 10;
  const padR = 10;
  const padT = 18;
  const padB = 28;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const isIntraday = trendData.range === "1d" || !!trendData.is_intraday;
  const prevClose = isIntraday && Number(trendData.prev_close) > 0 ? Number(trendData.prev_close) : null;
  const vals = pts.map((p) => Number(p.price));
  const baseVal = prevClose != null ? prevClose : vals[0];
  const minV = prevClose != null ? Math.min(...vals, prevClose) : Math.min(...vals);
  const maxV = prevClose != null ? Math.max(...vals, prevClose) : Math.max(...vals);
  const midV = (minV + maxV) / 2;
  const span = maxV - minV;

  const coords = pts.map((p, i) => {
    const x = padL + (i / (pts.length - 1)) * plotW;
    const y = span > 0 ? padT + (1 - (Number(p.price) - minV) / span) * plotH : padT + plotH / 2;
    return { x: Number(x.toFixed(1)), y: Number(y.toFixed(1)), date: p.date, price: Number(p.price) };
  });

  const chgPct = Number(trendData.change_pct || 0);
  const strokeColor = chgPct > 0 ? "var(--up)" : chgPct < 0 ? "var(--down)" : "var(--primary)";
  const gradId = "trend_lg_" + String(trendData.symbol || "s").replace(/[^a-zA-Z0-9_-]/g, "_");
  const polyPts = coords.map((c) => `${c.x},${c.y}`).join(" ");
  const first = coords[0];
  const mid = coords[Math.floor((coords.length - 1) / 2)];
  const last = coords[coords.length - 1];
  const baseY = padT + plotH;
  const areaD = "M " + coords.map((c) => `${c.x} ${c.y}`).join(" L ") + ` L ${last.x} ${baseY} L ${first.x} ${baseY} Z`;

  const fmtP = (v) => Number(v).toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec });
  const calcPct = (v) => (baseVal > 0 ? ((Number(v) - baseVal) / baseVal) * 100 : 0);
  const fmtPct = (v) => {
    const p = calcPct(v);
    return `${p > 0 ? "+" : ""}${p.toFixed(2)}%`;
  };
  const fmtY = (v) => (pctMode ? fmtPct(v) : fmtP(v));

  const yTop = padT;
  const yMid = Number((padT + plotH / 2).toFixed(1));
  const yBot = baseY;
  const refVal = prevClose != null ? prevClose : (pctMode && minV < baseVal && maxV > baseVal ? baseVal : null);
  const refY = refVal != null
    ? Number((span > 0 ? padT + (1 - (refVal - minV) / span) * plotH : padT + plotH / 2).toFixed(1))
    : null;
  const refLabel = prevClose != null
    ? (pctMode ? "昨收 0.00%" : `昨收 ${fmtP(prevClose)}`)
    : "起点 0.00%";
  const fmtAxis = (dtStr) => {
    const s = String(dtStr || "");
    if (isIntraday) return s.length >= 16 ? s.slice(11, 16) : s;
    return (trendData.range === "5y" || first.date.slice(0, 4) !== last.date.slice(0, 4)) ? s.slice(0, 7) : s.slice(5);
  };

  const lastPct = calcPct(last.price);
  const hoverValHtml = pctMode
    ? `<span id="trendHoverVal" class="num ${colorClass(lastPct)}" style="font-weight:700;">${fmtPct(last.price)}</span>`
    : `<span id="trendHoverVal" class="num" style="font-weight:700;">${fmtP(last.price)} ${esc(trendData.unit || "")}</span>`;
  const hoverDateTxt = isIntraday
    ? `${last.date.slice(5)}（${pctMode ? "较昨收" : "实时分时"}）`
    : `${last.date}（${pctMode ? "相对起点" : "最新收盘"}）`;

  return `
    <div class="trend-chart-stage" id="trendChartStage">
      <div class="trend-hover-bar">
        <span id="trendHoverDate" class="muted">${esc(hoverDateTxt)}</span>
        ${hoverValHtml}
      </div>
      <svg viewBox="0 0 ${w} ${h}" class="trend-detail-svg" id="trendDetailSvg">
        <defs>
          <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="${strokeColor}" stop-opacity="0.26"/>
            <stop offset="100%" stop-color="${strokeColor}" stop-opacity="0.01"/>
          </linearGradient>
        </defs>
        <line x1="${padL}" y1="${yTop}" x2="${w - padR}" y2="${yTop}" stroke="var(--border-strong)" stroke-dasharray="3 3" stroke-width="1"/>
        <line x1="${padL}" y1="${yMid}" x2="${w - padR}" y2="${yMid}" stroke="var(--border)" stroke-dasharray="3 3" stroke-width="1"/>
        <line x1="${padL}" y1="${yBot}" x2="${w - padR}" y2="${yBot}" stroke="var(--border-strong)" stroke-dasharray="3 3" stroke-width="1"/>
        <text x="${padL + 2}" y="${yTop - 4}" fill="var(--text-muted)" font-size="9.5">${fmtY(maxV)}</text>
        <text x="${padL + 2}" y="${yMid - 3}" fill="var(--text-muted)" font-size="9">${fmtY(midV)}</text>
        <text x="${padL + 2}" y="${yBot - 4}" fill="var(--text-muted)" font-size="9.5">${fmtY(minV)}</text>

        ${refY != null ? `<line x1="${padL}" y1="${refY}" x2="${w - padR}" y2="${refY}" stroke="var(--gold)" stroke-dasharray="4 3" stroke-width="1.1" opacity="0.85"/><text x="${w - padR - 2}" y="${Math.max(padT + 9, refY - 3)}" text-anchor="end" fill="var(--gold)" font-size="9.5">${esc(refLabel)}</text>` : ""}
        <path d="${areaD}" fill="url(#${gradId})"></path>
        <polyline points="${polyPts}" fill="none" stroke="${strokeColor}" stroke-width="2.15" stroke-linecap="round" stroke-linejoin="round"></polyline>

        <line id="trendCrossLine" x1="${last.x}" y1="${yTop}" x2="${last.x}" y2="${yBot}" stroke="var(--text-muted)" stroke-dasharray="2 2" stroke-width="1" style="opacity:0; transition:opacity 0.12s;"/>
        <circle cx="${last.x}" cy="${last.y}" r="6.5" fill="${strokeColor}" opacity="0.2"></circle>
        <circle id="trendActiveDot" cx="${last.x}" cy="${last.y}" r="3.6" fill="${strokeColor}" stroke="var(--surface)" stroke-width="1.6"></circle>

        <text x="${padL}" y="${h - 7}" text-anchor="start" fill="var(--text-muted)" font-size="10">${esc(fmtAxis(first.date))}</text>
        <text x="${w / 2}" y="${h - 7}" text-anchor="middle" fill="var(--text-muted)" font-size="10">${esc(fmtAxis(mid.date))}</text>
        <text x="${w - padR}" y="${h - 7}" text-anchor="end" fill="var(--text-muted)" font-size="10">${esc(fmtAxis(last.date))}</text>
      </svg>
      <div class="trend-source-foot muted">
        <span>${isIntraday ? `今日实时分时 · 共 ${trendData.total_days || pts.length} 分钟` : `共 ${trendData.total_days || pts.length} 个交易日${trendData.range === "5y" && (trendData.total_days || pts.length) < 600 ? "（上市以来）" : pctMode ? " · 相对起点累计涨跌" : " · 日K收盘"}`}</span>
        <span>数据源：${esc(trendData.source || "-")}</span>
      </div>
    </div>
  `;
}

function bindTrendChartScrub(trendData, dec, pctMode = false) {
  const pts = (trendData?.points || []).filter((p) => Number(p?.price) > 0);
  const svg = document.getElementById("trendDetailSvg");
  if (!svg || pts.length < 2) return;

  const w = 360, h = 178, padL = 10, padR = 10, padT = 18, padB = 28;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const isIntraday = trendData.range === "1d" || !!trendData.is_intraday;
  const prevClose = isIntraday && Number(trendData.prev_close) > 0 ? Number(trendData.prev_close) : null;
  const vals = pts.map((p) => Number(p.price));
  const minV = prevClose != null ? Math.min(...vals, prevClose) : Math.min(...vals);
  const maxV = prevClose != null ? Math.max(...vals, prevClose) : Math.max(...vals);
  const span = maxV - minV;
  const firstVal = prevClose != null ? prevClose : vals[0];
  const fmtP = (v) => Number(v).toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec });

  const dateEl = document.getElementById("trendHoverDate");
  const valEl = document.getElementById("trendHoverVal");
  const lineEl = document.getElementById("trendCrossLine");
  const dotEl = document.getElementById("trendActiveDot");

  const setValDisplay = (pt, isLatest = false) => {
    const pct = firstVal > 0 ? ((Number(pt.price) - firstVal) / firstVal * 100) : 0;
    const sign = pct > 0 ? "+" : "";
    if (pctMode) {
      if (dateEl) {
        dateEl.textContent = isIntraday
          ? `${pt.date.slice(5)}（较昨收）`
          : `${pt.date}（相对起点）`;
      }
      if (valEl) {
        valEl.textContent = `${sign}${pct.toFixed(2)}%`;
        valEl.className = `num ${colorClass(pct)}`;
      }
    } else {
      if (dateEl) {
        if (isLatest) {
          dateEl.textContent = isIntraday ? `${pt.date.slice(5)}（实时分时）` : `${pt.date}（最新收盘）`;
        } else {
          dateEl.textContent = isIntraday ? `${pt.date.slice(5)}（较昨收 ${sign}${pct.toFixed(2)}%）` : `${pt.date}（较起点 ${sign}${pct.toFixed(2)}%）`;
        }
      }
      if (valEl) valEl.textContent = `${fmtP(pt.price)} ${trendData.unit || ""}`;
    }
  };

  const updateAtClientX = (clientX) => {
    const rect = svg.getBoundingClientRect();
    if (!rect.width) return;
    const rel = Math.max(0, Math.min(1, ((clientX - rect.left) / rect.width * w - padL) / plotW));
    const idx = Math.round(rel * (pts.length - 1));
    const pt = pts[idx];
    if (!pt) return;
    const x = padL + (idx / (pts.length - 1)) * plotW;
    const y = span > 0 ? padT + (1 - (Number(pt.price) - minV) / span) * plotH : padT + plotH / 2;
    if (lineEl) {
      lineEl.setAttribute("x1", x.toFixed(1));
      lineEl.setAttribute("x2", x.toFixed(1));
      lineEl.style.opacity = "0.75";
    }
    if (dotEl) {
      dotEl.setAttribute("cx", x.toFixed(1));
      dotEl.setAttribute("cy", y.toFixed(1));
    }
    setValDisplay(pt, false);
  };

  const resetToLatest = () => {
    const last = pts[pts.length - 1];
    const x = padL + plotW;
    const y = span > 0 ? padT + (1 - (Number(last.price) - minV) / span) * plotH : padT + plotH / 2;
    if (lineEl) lineEl.style.opacity = "0";
    if (dotEl) {
      dotEl.setAttribute("cx", x.toFixed(1));
      dotEl.setAttribute("cy", y.toFixed(1));
    }
    setValDisplay(last, true);
  };

  svg.onmousemove = (e) => updateAtClientX(e.clientX);
  svg.onmouseleave = resetToLatest;
  svg.ontouchstart = (e) => { if (e.touches?.[0]) updateAtClientX(e.touches[0].clientX); };
  svg.ontouchmove = (e) => { if (e.touches?.[0]) updateAtClientX(e.touches[0].clientX); };
  svg.ontouchend = resetToLatest;
}

window.openAssetTrendModal = async (symbol, range = "1d", forceReload = false, returnTab = "") => {
  const rk = ["1d", "1m", "3m", "1y", "5y"].includes(range) ? range : "1d";
  if (!state.trendCache) state.trendCache = {};
  if (!state.sparkCache) state.sparkCache = {};
  state.activeTrendQuery = `${symbol}:${rk}`;

  const live = findLiveCommodityItem(symbol);
  const isSector = !!live?.isSector;
  const backTab = returnTab || (isSector ? "sectors" : "gold");
  const meta = _TREND_META_FALLBACK[symbol] || {};
  const dispName = live?.name || meta.name || symbol;
  const dispUnit = live?.unit || meta.unit || (isSector ? "元" : "");
  const dec = getAssetDecimals(symbol, live?.price, isSector);
  const fmtP = (v) => Number(v).toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec });

  const cacheKey = `${symbol}:${rk}`;
  const cachedEntry = state.trendCache[cacheKey];
  const ttlMs = rk === "1d" ? 30 * 1000 : 5 * 60 * 1000;
  const hasFreshCache = !forceReload && cachedEntry && (Date.now() - cachedEntry.ts < ttlMs);

  const buildShell = (trendData, isLoading, isError) => {
    const curPrice = live?.price != null
      ? live.price
      : (trendData?.points?.length ? trendData.points[trendData.points.length - 1].price : null);
    const hasPts = (trendData?.points || []).length >= 2;
    const rangePct = hasPts ? Number(trendData.change_pct || 0) : null;
    const pctCls = rangePct != null ? colorClass(rangePct) : "muted";
    const pctSign = rangePct != null && rangePct > 0 ? "+" : "";
    const highTxt = hasPts ? fmtP(trendData.high) : "--";
    const lowTxt = hasPts ? fmtP(trendData.low) : "--";
    const isPinned = isSector && getPinnedSectorCurves().includes(symbol);
    const backLabel = backTab === "sectors" ? "← 返回行业涨跌" : "← 返回贵金属·大宗";

    let statHeadHtml = "";
    if (isSector) {
      const heroPct = rangePct != null ? rangePct : (rk === "1d" && live ? Number(live.change_pct || 0) : null);
      const heroCls = heroPct != null ? colorClass(heroPct) : "muted";
      const heroSign = heroPct != null && heroPct > 0 ? "+" : "";
      let rightMetricsHtml = `<div><span class="muted">区间分位</span> <b>--</b></div><div><span class="muted">距高点</span> <b>--</b></div>`;
      if (hasPts) {
        const pts = trendData.points;
        const latestP = Number(pts[pts.length - 1].price);
        const hi = Math.max(Number(trendData.high || 0), latestP);
        const lo = Math.min(Number(trendData.low || latestP), latestP);
        if (rk === "1d") {
          const base1d = Number(trendData.prev_close || 0) > 0 ? Number(trendData.prev_close) : Number(pts[0].price);
          const hiPct = base1d > 0 ? ((hi - base1d) / base1d) * 100 : 0;
          const loPct = base1d > 0 ? ((lo - base1d) / base1d) * 100 : 0;
          rightMetricsHtml = `
            <div><span class="muted">日内最高</span> <b class="${colorClass(hiPct)}">${hiPct > 0 ? "+" : ""}${hiPct.toFixed(2)}%</b></div>
            <div><span class="muted">日内最低</span> <b class="${colorClass(loPct)}">${loPct > 0 ? "+" : ""}${loPct.toFixed(2)}%</b></div>
          `;
        } else {
          const spanP = hi - lo;
          const posPct = spanP > 0 ? Math.max(0, Math.min(100, Math.round(((latestP - lo) / spanP) * 100))) : 50;
          const posTag = posPct <= 25 ? "低位" : posPct <= 45 ? "中低" : posPct <= 65 ? "中位" : posPct <= 85 ? "中高" : "高位";
          const ddPct = hi > 0 ? ((latestP - hi) / hi) * 100 : 0;
          const ddTxt = ddPct >= -0.05 ? "区间新高" : `${ddPct.toFixed(1)}%`;
          rightMetricsHtml = `
            <div><span class="muted">区间分位</span> <b>${posPct}% · ${posTag}</b></div>
            <div><span class="muted">距高点回撤</span> <b class="${ddPct < -15 ? "down" : ""}">${ddTxt}</b></div>
          `;
        }
      }
      statHeadHtml = `
        <div class="trend-stat-head">
          <div>
            <div class="trend-cur-price num ${heroCls}">
              ${heroPct != null ? `${heroSign}${heroPct.toFixed(2)}%` : "--"}
              <span class="trend-unit muted">${esc(_TREND_RANGE_LABELS[rk])}涨跌</span>
            </div>
            <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap; margin-top:4px;">
              ${rk !== "1d" && live
                ? `<span class="trend-range-pill num ${colorClass(live.change_pct)}">今日 ${live.change_pct > 0 ? "+" : ""}${Number(live.change_pct).toFixed(2)}%</span>`
                : ""}
              <span class="muted" style="font-size:11px;">追踪 ${esc(live?.etf_name || symbol)} (${esc(symbol)})</span>
            </div>
          </div>
          <div class="trend-hl-box num">${rightMetricsHtml}</div>
        </div>
      `;
    } else {
      statHeadHtml = `
        <div class="trend-stat-head">
          <div>
            <div class="trend-cur-price num">
              ${curPrice != null ? fmtP(curPrice) : "--"}
              <span class="trend-unit muted">${esc(dispUnit)}</span>
            </div>
            <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap; margin-top:4px;">
              ${rangePct != null
                ? `<span class="trend-range-pill num ${pctCls}">${esc(_TREND_RANGE_LABELS[rk])} ${pctSign}${rangePct.toFixed(2)}%</span>`
                : `<span class="muted" style="font-size:11.5px;">${esc(_TREND_RANGE_LABELS[rk])}区间</span>`}
              ${live ? `<span class="muted num" style="font-size:11px;">今日 ${live.change_pct > 0 ? "+" : ""}${Number(live.change_pct).toFixed(2)}%</span>` : ""}
            </div>
          </div>
          <div class="trend-hl-box num">
            <div><span class="muted">区间最高</span> <b>${highTxt}</b></div>
            <div><span class="muted">区间最低</span> <b>${lowTxt}</b></div>
          </div>
        </div>
      `;
    }

    let bodyArea = "";
    if (isLoading) {
      bodyArea = `<div class="trend-empty-box muted">正在加载${esc(_TREND_RANGE_LABELS[rk])}走势曲线…</div>`;
    } else if (isError || !hasPts) {
      bodyArea = `<div class="trend-empty-box muted">暂未获取到走势曲线数据</div>`;
    } else {
      bodyArea = renderLargeTrendChartHtml(trendData, dec, isSector);
    }

    return `
      <div class="trend-modal-wrap">
        ${statHeadHtml}

        <div class="seg-tabs" style="margin-bottom:10px;">
          ${["1d", "1m", "3m", "1y", "5y"].map((k) => `<button type="button" class="seg-btn ${rk === k ? "active" : ""}" onclick="openAssetTrendModal('${esc(symbol)}', '${k}', false, '${esc(backTab)}')">${_TREND_RANGE_LABELS[k]}</button>`).join("")}
        </div>

        ${bodyArea}

        <div style="display:flex; gap:8px; margin-top:12px; flex-wrap:wrap;">
          <button type="button" class="btn btn-soft" style="flex:1;" onclick="openMarketDetail('${esc(backTab)}')">${backLabel}</button>
          ${isSector ? `<button type="button" class="btn ${isPinned ? "btn-primary" : "btn-ghost"}" onclick="togglePinSectorCurve('${esc(symbol)}', event, 'trend:${rk}:${esc(backTab)}')">${isPinned ? "★ 已关注首页" : "☆ 关注到首页"}</button>` : ""}
          ${rk === "1d" ? `<button type="button" class="btn btn-ghost" onclick="openAssetTrendModal('${esc(symbol)}', '1d', true, '${esc(backTab)}')">刷新分时</button>` : ""}
        </div>
      </div>
    `;
  };

  const titleSub = isSector && live?.etf_name && live.etf_name !== dispName ? `${live.etf_name} ${symbol}` : symbol;
  const modalTitle = `${dispName} (${titleSub}) · ${isSector ? "板块走势" : "价格走势"}`;
  if (hasFreshCache) {
    openModal(modalTitle, buildShell(cachedEntry.data, false, false));
    bindTrendChartScrub(cachedEntry.data, dec, isSector);
    return;
  }

  openModal(modalTitle, buildShell(null, true, false));
  try {
    const res = await api(`/api/market/trend?symbol=${encodeURIComponent(symbol)}&range=${rk}`);
    state.trendCache[cacheKey] = { ts: Date.now(), data: res };
    if (rk === "1m" && (res?.points || []).length >= 2) {
      const spk = res.points.slice(-20).map((p) => Number(p.price)).filter((v) => v > 0);
      if (spk.length >= 2) {
        state.sparkCache[symbol] = spk;
        if (live) live.spark = spk;
        paintDomSparkSlots(symbol);
      }
    }
    if (state.activeTrendQuery !== cacheKey) return;
    const modalBackdrop = document.getElementById("modalBackdrop");
    if (modalBackdrop && !modalBackdrop.classList.contains("hidden")) {
      openModal(modalTitle, buildShell(res, false, false));
      bindTrendChartScrub(res, dec, isSector);
    }
  } catch (_) {
    if (state.activeTrendQuery !== cacheKey) return;
    const modalBackdrop = document.getElementById("modalBackdrop");
    if (modalBackdrop && !modalBackdrop.classList.contains("hidden")) {
      openModal(modalTitle, buildShell(null, false, true));
    }
  }
};

window.openMarketDetail = (tab = "indices") => {
  const d = state.indices || { cn: [], us: [], gold: [], sectors: [], boards_up: [], boards_down: [] };
  const tileHtml = (items) =>
    items
      .map((x) => {
        const cls = colorClass(x.change_pct);
        const sign = x.change_pct > 0 ? "+" : "";
        return `<div class="index-tile" style="cursor:default;">
          <div class="idx-name">${esc(x.name)} <span class="muted" style="font-size:10px;">${esc(x.symbol)}</span></div>
          <div class="idx-price num">${Number(x.price).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 3 })}</div>
          <div class="idx-chg num ${cls}">${sign}${x.change_pct.toFixed(2)}% · ${sign}${x.change.toFixed(2)}</div>
        </div>`;
      })
      .join("");

  const goldHoldings = (state.holdings || []).filter((h) => h.shares > 0 && (h.category === "gold" || h.unit_label === "克"));
  const goldBody = `
    <div style="margin-bottom:14px;">
      <div class="indices-label"><span>实时贵金属（上海金 · 银 · 铂 · 点击看走势）</span><span>${esc(d.fetched_at || "")}</span></div>
      <div class="indices-grid cols-3-fixed">
        ${(d.gold || [])
          .map((g, idx) => {
            const cls = colorClass(g.change_pct);
            const sign = g.change_pct > 0 ? "+" : "";
            const dec = g.price < 50 ? 3 : 2;
            const spk = renderMiniSparkSvg(getSparkPoints(g), g.change_pct, "md_g_" + idx, 28);
            return `<div class="index-tile gold-tile" onclick="openAssetTrendModal('${esc(g.symbol)}', '1d')">
              <div class="idx-name">${esc(g.name)} <span class="muted" style="font-size:10px;">${esc(g.symbol)}</span></div>
              <div class="idx-price num">${Number(g.price).toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec })} <span class="muted" style="font-size:10px;">${esc(g.unit || "")}</span></div>
              <div class="idx-chg num ${cls}">${sign}${g.change_pct.toFixed(2)}% · ${sign}${g.change.toFixed(dec)}</div>
              <div class="tile-spark-wrap modal-spark" data-spark-slot="${esc(g.symbol)}">${spk}</div>
              <div class="tile-foot-meta muted"><span>${esc(g.updated_at || "")}</span><span>走势 ›</span></div>
            </div>`;
          })
          .join("") || '<div class="muted">暂无实时行情</div>'}
      </div>
    </div>
    ${d.commodities?.length ? `<div style="margin-bottom:14px;">
      <div class="indices-label"><span>能源大宗与民生通胀（点击卡片看历史曲线）</span><span>${esc(d.commodities[0]?.updated_at || d.fetched_at || "")}</span></div>
      <div class="indices-grid cols-3-fixed">
        ${d.commodities
          .map((c, idx) => {
            const cls = colorClass(c.change_pct);
            const sign = c.change_pct > 0 ? "+" : "";
            const dec = c.price >= 1000 ? 0 : (c.price < 10 ? 3 : 2);
            const spk = renderMiniSparkSvg(getSparkPoints(c), c.change_pct, "md_c_" + idx, 28);
            return `<div class="index-tile commodity-tile" onclick="openAssetTrendModal('${esc(c.symbol)}', '1d')">
              <div class="idx-name">${esc(c.name)} <span class="muted" style="font-size:10px;">${esc(c.symbol)}</span></div>
              <div class="idx-price num">${Number(c.price).toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec })} <span class="muted" style="font-size:10px;">${esc(c.unit || "")}</span></div>
              <div class="idx-chg num ${cls}">${sign}${c.change_pct.toFixed(2)}% · ${sign}${Number(c.change).toFixed(dec)}</div>
              <div class="tile-spark-wrap modal-spark" data-spark-slot="${esc(c.symbol)}">${spk}</div>
              <div class="tile-foot-meta muted"><span>${esc(c.updated_at || "")}</span><span>走势 ›</span></div>
            </div>`;
          })
          .join("")}
      </div>
    </div>` : ""}
    ${goldHoldings.length ? `<div class="divider-top" style="margin-bottom:12px;">
      <div class="indices-label"><span>我的黄金持仓（按 Au99.99 实时克价同步）</span><span>不含平台点差</span></div>
      <div class="sector-rank-list">
        ${goldHoldings
          .map(
            (h) => `<div class="sector-rank-row">
              <div>
                <div style="font-weight:700; font-size:13px;">${esc(h.name)} <span class="muted">${Number(h.shares).toFixed(2)}${esc(h.unit_label)}</span></div>
                <div class="muted" style="font-size:11px;">成本 ${Number(h.avg_cost).toFixed(2)} · 现价 ${Number(h.current_price).toFixed(2)} 元/克</div>
              </div>
              <div style="text-align:right;">
                <div class="num" style="font-weight:700;">${fmtMoney(h.market_value, true)}</div>
                <div class="num ${colorClass(h.unrealized_pnl)}" style="font-size:11px;">浮盈 ${fmtSigned(h.unrealized_pnl, "", true)} · 今日 ${fmtSigned(h.day_pnl, "", true)}</div>
              </div>
            </div>`
          )
          .join("")}
      </div>
    </div>` : ""}
  `;

  const indicesBody = `
    ${renderTurnoverBanner(d.a_share_turnover)}
    <div style="margin-bottom:14px;">
      <div class="indices-label"><span>A股全部核心指数 (${(d.cn || []).length})</span><span>${esc(d.cn?.[0]?.updated_at || "")}</span></div>
      <div class="indices-grid cols-3">${tileHtml(d.cn || [])}</div>
    </div>
    <div>
      <div class="indices-label"><span>美股核心指数 (${(d.us || []).length})</span><span>${esc(d.us?.[0]?.updated_at || "")}</span></div>
      <div class="indices-grid cols-4">${tileHtml(d.us || [])}</div>
    </div>
  `;

  const expandedMap = state.expandedSectors || {};
  const pinnedSet = new Set(getPinnedSectorCurves());
  const pinnedSecItems = getPinnedSectorItems();
  const pinnedModalCols = pinnedSecItems.length >= 3 ? "cols-3-fixed" : "cols-2-fixed";
  const pinnedModalSection = pinnedSecItems.length
    ? `<div style="margin-bottom:14px;">
        <div class="indices-label"><span>我的关注板块曲线（点击卡片看今日分时 / 5年走势）</span><span>${pinnedSecItems.length}/6</span></div>
        <div class="indices-grid ${pinnedModalCols}">
          ${pinnedSecItems
            .map((sec, idx) => {
              const cls = colorClass(sec.change_pct);
              const sign = sec.change_pct > 0 ? "+" : "";
              const spk = renderMiniSparkSvg(getSparkPoints(sec), sec.change_pct, "md_s_" + idx, 28);
              return `<div class="index-tile sector-curve-tile" onclick="openAssetTrendModal('${esc(sec.symbol)}', '1d', false, 'sectors')">
                <div class="idx-name">${esc(sec.name)} <span class="muted" style="font-size:10px;">${esc(sec.symbol)}</span></div>
                <div class="idx-price num ${cls}">${sign}${sec.change_pct.toFixed(2)}% <span class="muted" style="font-size:10px; font-weight:500;">今日</span></div>
                <div class="idx-chg num" data-sector-1m-slot="${esc(sec.symbol)}">${renderSector1mHtml(sec)}</div>
                <div class="tile-spark-wrap modal-spark" data-spark-slot="${esc(sec.symbol)}">${spk}</div>
                <div class="tile-foot-meta muted"><span>${esc(sec.updated_at || "")}</span><span>走势 ›</span></div>
              </div>`;
            })
            .join("")}
          ${pinnedSecItems.length === 1
            ? `<div class="index-tile sector-add-tile" style="cursor:default;">
                <div class="sector-add-txt">点下方任意板块右侧 ☆</div>
                <div class="muted" style="font-size:10.5px;">即可加入对比卡片（最多 6 个）</div>
              </div>`
            : ""}
        </div>
      </div>`
    : "";

  const sectorRows = (d.sectors || [])
    .map((sec) => {
      const cls = colorClass(sec.change_pct);
      const sign = sec.change_pct > 0 ? "+" : "";
      const subs = sec.sub_sectors || [];
      const hasSubs = subs.length > 0;
      const isExpanded = hasSubs && !!expandedMap[sec.symbol];
      const secPinned = pinnedSet.has(sec.symbol);
      const lead = sec.lead_sub;
      const leadBadge = !isExpanded && lead
        ? `<span class="sector-lead-pill num ${colorClass(lead.change_pct)}">领涨: ${esc(lead.name)} ${lead.change_pct > 0 ? "+" : ""}${lead.change_pct.toFixed(2)}%</span>`
        : "";
      const subHtml = isExpanded
        ? `<div class="sector-sub-list">${subs
            .map((sub) => {
              const sCls = colorClass(sub.change_pct);
              const sSign = sub.change_pct > 0 ? "+" : "";
              const subPinned = pinnedSet.has(sub.symbol);
              return `<div class="sector-sub-row clickable" onclick="openAssetTrendModal('${esc(sub.symbol)}', '1d', false, 'sectors')">
                <div style="min-width:0; flex:1;">
                  <div style="font-weight:600; font-size:12.5px;">${esc(sub.name)} <span class="muted" style="font-weight:400;">(${esc(sub.etf_name)} ${esc(sub.symbol)})</span></div>
                </div>
                <div class="sector-row-actions">
                  <span class="num ${sCls}" style="font-weight:700; font-size:12.5px;">${sSign}${sub.change_pct.toFixed(2)}%</span>
                  <button type="button" class="sector-pin-btn ${subPinned ? "pinned" : ""}" title="${subPinned ? "取消关注曲线" : "钉选到首页曲线"}" onclick="togglePinSectorCurve('${esc(sub.symbol)}', event, 'sectors')">${subPinned ? "★" : "☆"}</button>
                  <button type="button" class="btn btn-xs btn-soft" onclick="event.stopPropagation(); openAssetTrendModal('${esc(sub.symbol)}', '1d', false, 'sectors')">曲线</button>
                  <button type="button" class="btn btn-xs btn-soft" onclick="event.stopPropagation(); studySectorFromMarket('${esc(sub.name)}','${esc(sub.symbol)}')">研学</button>
                </div>
              </div>`;
            })
            .join("")}</div>`
        : "";

      const rowClick = hasSubs
        ? `onclick="toggleSectorExpand('${esc(sec.symbol)}')"`
        : `onclick="openAssetTrendModal('${esc(sec.symbol)}', '1d', false, 'sectors')"`;

      return `<div class="sector-group">
        <div class="sector-rank-row expandable" ${rowClick}>
          <div style="min-width:0; flex:1;">
            <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap; font-weight:700; font-size:13px;">
              ${hasSubs ? `<span class="sector-chevron">${isExpanded ? "▾" : "▸"}</span>` : ""}
              <span>${esc(sec.name)}</span>
              <span class="muted" style="font-weight:500;">(${esc(sec.etf_name)} ${esc(sec.symbol)})</span>
              ${hasSubs ? `<span class="sector-count-pill">${subs.length}细分</span>` : ""}
            </div>
            <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap; margin-top:2px;">
              <span class="muted" style="font-size:11px;">更新 ${esc(sec.updated_at || "")}</span>
              ${leadBadge}
            </div>
          </div>
          <div class="sector-row-actions">
            <span class="num ${cls}" style="font-weight:700; font-size:13.5px;">${sign}${sec.change_pct.toFixed(2)}%</span>
            <button type="button" class="sector-pin-btn ${secPinned ? "pinned" : ""}" title="${secPinned ? "取消关注曲线" : "钉选到首页曲线"}" onclick="togglePinSectorCurve('${esc(sec.symbol)}', event, 'sectors')">${secPinned ? "★" : "☆"}</button>
            <button type="button" class="btn btn-xs btn-soft" onclick="event.stopPropagation(); openAssetTrendModal('${esc(sec.symbol)}', '1d', false, 'sectors')">曲线</button>
            <button type="button" class="btn btn-xs btn-soft" onclick="event.stopPropagation(); studySectorFromMarket('${esc(sec.name)}','${esc(sec.symbol)}')">研学</button>
          </div>
        </div>
        ${subHtml}
      </div>`;
    })
    .join("");

  const renderBoards = (arr) =>
    (arr || [])
      .map((b) => {
        const cls = colorClass(b.change_pct);
        const sign = b.change_pct > 0 ? "+" : "";
        return `<div class="board-mini"><span>${esc(b.name)}</span><span class="num ${cls}" style="font-weight:700;">${sign}${b.change_pct.toFixed(2)}%</span></div>`;
      })
      .join("");

  const sectorsBody = `
    ${pinnedModalSection}
    <div style="margin-bottom:14px;">
      <div class="indices-label"><span>12 大基金行业赛道实时涨跌（点「曲线」看走势 · 点 ☆ 钉选到首页）</span><span>${esc(d.fetched_at || "")}</span></div>
      <div class="sector-rank-list">${sectorRows || '<div class="muted">暂无赛道行情</div>'}</div>
    </div>
    ${d.boards_up?.length || d.boards_down?.length ? `
    <div class="divider-top">
      <div class="indices-label"><span>今日 A 股领涨行业</span><span>领跌行业</span></div>
      <div class="board-split">
        <div style="display:flex; flex-direction:column; gap:6px;">${renderBoards(d.boards_up)}</div>
        <div style="display:flex; flex-direction:column; gap:6px;">${renderBoards(d.boards_down)}</div>
      </div>
    </div>` : ""}
  `;

  const activeTab = tab === "commodities" ? "gold" : tab;
  openModal(
    "贵金属 · 大宗 · A股 · 美股 · 行业全景",
    `<div>
      <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:12px;">
        <div class="seg-tabs" style="margin-bottom:0; flex:1;">
          <button type="button" class="seg-btn ${activeTab === "gold" ? "active" : ""}" onclick="openMarketDetail('gold')">贵金属·大宗</button>
          <button type="button" class="seg-btn ${activeTab === "indices" ? "active" : ""}" onclick="openMarketDetail('indices')">全部指数 (${(d.cn || []).length + (d.us || []).length})</button>
          <button type="button" class="seg-btn ${activeTab === "sectors" ? "active" : ""}" onclick="openMarketDetail('sectors')">行业涨跌 (${(d.sectors || []).length})</button>
        </div>
        <button type="button" class="btn btn-xs btn-ghost" onclick="refreshIndices('${activeTab}')">刷新</button>
      </div>
      ${activeTab === "gold" ? goldBody : activeTab === "sectors" ? sectorsBody : indicesBody}
    </div>`
  );
  if (activeTab === "gold" || activeTab === "sectors") ensureCommoditySparksLoaded();
};

document.getElementById("btnSyncMarket").onclick = async () => {
  const btn = document.getElementById("btnSyncMarket");
  if (btn.disabled) return;
  btn.disabled = true;
  btn.classList.add("is-loading");
  toast("正在同步最新行情…");
  try {
    const res = await api("/api/market/sync", { method: "POST" });
    checkFrontendVersion(res.frontend_version);
    if (res.indices) state.indices = res.indices;
    if (res.dashboard) state.dashboard = res.dashboard;
    if (res.holdings) state.holdings = res.holdings;
    if (res.watchlist) state.watchlist = res.watchlist;
    if (state.dashboard?.summary?.as_of) {
      document.getElementById("topbarSub").textContent = `个人私有库 · ${state.dashboard.summary.as_of.slice(5)}`;
    }
    renderActiveTab();
    toast(`行情已更新：持仓 ${res.sync.updated_count} 只，观察池 ${res.sync.watchlist_updated} 只`);
  } catch (err) { toast(err.message); }
  finally {
    btn.classList.remove("is-loading");
    btn.disabled = false;
  }
};

if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
  navigator.serviceWorker.register("./sw.js").catch(() => {});
}

let _lastVisCheckTs = Date.now();
document.addEventListener("visibilitychange", async () => {
  if (document.visibilityState !== "visible") return;
  if (Date.now() - _lastVisCheckTs < 60 * 1000) return;
  _lastVisCheckTs = Date.now();
  try {
    const r = await fetch(`${state.serverUrl}/api/health`, { cache: "no-store" });
    if (r.ok) {
      const data = await r.json();
      checkFrontendVersion(data?.frontend_version);
    }
  } catch (_) {}
});

applyTheme();
(async function init() {
  document.getElementById("loginServerUrl").value = state.serverUrl;
  if (!state.token) { showLock(); return; }
  showApp();
  // Instant first-paint from local cache while live /api/bootstrap refreshes in background
  try {
    const rawCache = localStorage.getItem("wp_boot_cache_v1");
    if (rawCache) {
      const cached = JSON.parse(rawCache);
      if (cached && cached.dashboard && Date.now() - Number(cached.ts || 0) < 24 * 3600 * 1000) {
        state.dashboard = cached.dashboard;
        state.accounts = cached.accounts || [];
        state.holdings = cached.holdings || [];
        state.watchlist = cached.watchlist || [];
        state.dcaPlans = cached.dca_plans || [];
        state.drafts = cached.drafts || [];
        if (cached.indices) state.indices = cached.indices;
        if (cached.rebalance_sim) state.rebalanceSim = cached.rebalance_sim;
        document.getElementById("topbarSub").textContent = "正在同步最新行情…";
        renderActiveTab();
      }
    }
  } catch (_) {}
  try {
    await refreshAll();
    maybeAutoSyncMarket();
  }
  catch (_) { showLock(); }
})();
