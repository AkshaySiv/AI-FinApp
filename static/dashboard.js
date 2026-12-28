/* Family Wealth — dashboard and unified Assets page (asset-class allocation, currency split). */
"use strict";

const CLASS_ICON = { cash: "◎", fixed_deposit: "▣", mutual_fund: "▥", stocks_in: "₹", stocks_us: "$", stocks_uae: "د", gold: "◆",
  real_estate: "⌂", retirement: "◷", bonds: "▤", crypto: "₿", insurance: "☂", vehicle: "▭", other: "◇" };
const TOP_CLASSES = 5;  // the donut shows every class; its legend lists the largest until "View more" is clicked
const STOCK_CLS = { stocks_in: "IN", stocks_us: "US", stocks_uae: "UAE" };
const openClass = (k) => { state.assetFilter = k; if (state.view === "assets") renderView(); else location.hash = "assets"; };

function classRows(s) {
  const total = s.totals.assets || 1, cur = state.cur;
  const rows = [...s.by_class].sort((a, b) => b.value - a.value);
  if (!rows.length) return emptyState("Nothing added yet.", "add-asset", "+ Add your first asset");
  return `<div class="alloc">${rows.map((c) => {
    const g = c.value - c.cost, has = Math.abs(g) > 0.5, share = c.value / total;
    return `<button class="alloc-row" data-cls="${c.key}">
      <span class="alloc-ico">${CLASS_ICON[c.key] || "◇"}</span>
      <span class="alloc-main"><span class="alloc-name">${esc(c.label)} <span class="muted">· ${c.count}${c.nps > 0.5 ? ` · NPS ${fmt(c.nps, cur, { compact: true })}` : ""}</span></span><span class="bar"><span style="width:${Math.max(share * 100, 0.8)}%"></span></span></span>
      <span class="alloc-val"><b>${fmt(c.value, cur, { compact: true })}</b><span class="muted">${(share * 100).toFixed(1)}%</span></span>
      <span class="alloc-gain ${has ? signCls(g) : "muted"}">${has ? `${g >= 0 ? "▲" : "▼"} ${fmt(Math.abs(g), cur, { compact: true })}${c.cost ? `<span>${pct(g / c.cost)}</span>` : ""}` : "—"}</span>
      <span class="alloc-go">›</span></button>`; }).join("")}</div>`;
}

function currencyRows(s) {
  const total = s.by_currency.reduce((a, c) => a + c.value, 0) || 1, cur = state.cur;
  return `<div class="alloc">${[...s.by_currency].sort((a, b) => b.value - a.value).map((c) => {
    const share = c.value / total, native = conv(c.value, cur, c.currency), loans = conv(c.liabilities || 0, cur, c.currency);
    return `<div class="alloc-row static"><span class="alloc-ico">${{ INR: "₹", USD: "$", AED: "د" }[c.currency]}</span>
      <span class="alloc-main"><span class="alloc-name">${c.currency} <span class="muted">· ${(share * 100).toFixed(1)}% of assets</span></span><span class="bar"><span style="width:${Math.max(share * 100, 0.8)}%"></span></span>
        <span class="muted" style="font-size:12px">${loans > 0.5 ? `Loans in ${c.currency}: ${fmt(loans, c.currency, { compact: true })} · net ${fmt(native - loans, c.currency, { compact: true })}` : `No loans in ${c.currency}`}</span></span>
      <span class="alloc-val"><b>${fmt(native, c.currency, { compact: true })}</b><span class="muted">${c.currency !== cur ? `≈ ${fmt(c.value, cur, { compact: true })}` : "held"}</span></span></div>`; }).join("")}</div>`;
}

// ------------------------------------------------------------------ Dashboard
const RANGES = { "1W": 7, "1M": 30, "3M": 90, "1Y": 365, ALL: 0 };
const ymd = (d) => d.toISOString().slice(0, 10);
const histFor = (hist, r) => (RANGES[r] ? hist.filter((h) => h.date >= ymd(new Date(Date.now() - RANGES[r] * 864e5))) : hist);
state.range = "1M";
{
  VIEWS.dashboard = {
    render() {
      const s = state.summary, t = s.totals, cur = state.cur, S = SERIES();
      const hist = histFor(s.history, state.range), first = hist.length > 1 ? hist[0] : null;
      const change = first ? t.net_worth - first.net_worth : null, chgPct = first && first.net_worth ? change / Math.abs(first.net_worth) : null;
      const who = state.who === "family" ? "your family's" : `${esc(memberName(state.who))}'s`;
      const hour = new Date().getHours(), greet = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
      const owner = esc(state.data.members[0]?.name || "there");
      const now = new Date(), horizon = new Date(now.getFullYear(), now.getMonth() + 2, 0);  // last day of next month
      const dueBy = `${horizon.getFullYear()}-${String(horizon.getMonth() + 1).padStart(2, "0")}-${String(horizon.getDate()).padStart(2, "0")}`;
      const due = billItems().filter((i) => (!i.autopay || daysUntil(i.date) >= 0) && i.date <= dueBy);  // bills + loan EMIs through next month, overdue first then by date
      const top = [...s.by_class].sort((a, b) => b.value - a.value), tot = t.assets || 1, rest = top.length - TOP_CLASSES;
      const kcard = (icon, label, val, sub) => `<section class="card"><div class="stat-label" style="display:flex;gap:8px;align-items:center">${ic(icon)} ${label}</div><div class="stat-value" style="font-size:28px">${val}</div><div class="stat-sub">${sub}</div></section>`;
      return `
      <div class="ph"><div><h1>${greet}, ${owner}.</h1><p>Here is where ${who} money stands today.</p></div>
        <div style="display:flex;gap:10px"><button class="btn primary" data-act="add-asset">${ic("plus")} Add asset</button></div></div>
      <div class="dgrid" style="margin-top:0">
        <section class="card glow c8">
          <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:flex-start">
            <div><div class="stat-label" style="display:flex;gap:8px;align-items:center">Total net worth ${ic("shield")}</div>
              <div style="display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-top:6px"><span class="dbig">${fmt(t.net_worth)}</span>${chgPct != null ? `<span class="dchip ${signCls(change)}">${change >= 0 ? "▲" : "▼"} ${pct(chgPct).replace(/^[+−]/, "")}</span>` : ""}</div>
              <div class="stat-sub">${change != null ? `<span class="${signCls(change)}">${fmt(change, cur, { compact: true })}</span> since ${fmtDate(first.date)}` : `Shown in ${cur}. Switch currency or person at the top.`}</div></div>
            <div class="seg" id="range">${Object.keys(RANGES).map((k) => `<button data-r="${k}" class="${k === state.range ? "on" : ""}">${k}</button>`).join("")}</div></div>
          ${hist.length < 2 ? `<div class="empty" style="padding:70px 0 30px">The trend builds automatically: one snapshot is saved each day you use the app.</div>` : `<div class="chart-box" style="margin-top:14px"><canvas id="ch-hist" aria-label="Net worth over time"></canvas></div>`}
        </section>
        <section class="card c4"><div class="card-h"><h3>Allocation by asset class</h3><div class="spacer"></div><a class="btn sm ghost" href="#assets">Details ${ic("arrow")}</a></div>
          ${top.length ? `<div class="donut-box"><canvas id="ch-donut" aria-label="Allocation by asset class"></canvas><div class="mid"><div class="stat-sub" style="margin:0">Total assets</div><b style="font-size:20px">${fmt(t.assets, cur, { compact: true })}</b></div></div>
          <div class="dleg">${top.map((c, i) => `<div${i >= TOP_CLASSES ? ` class="dleg-more" hidden` : ""}><i style="background:${S[i % S.length]}"></i>${esc(c.label)}${c.nps > 0.5 ? ` <small class="muted">(NPS ${fmt(c.nps, cur, { compact: true })})</small>` : ""}<b>${fmt(c.value, cur, { compact: true })}</b><span>${((c.value / tot) * 100).toFixed(0)}%</span></div>`).join("")}${rest > 0 ? `<button type="button" class="btn sm ghost" id="dleg-toggle" style="align-self:flex-start;padding-left:0;color:var(--accent)">View ${rest} more</button>` : ""}</div>` : emptyState("No assets yet.", "add-asset", "Add an asset")}
        </section>
        ${kcard("loans", "Liabilities", fmt(t.liabilities), `Debt / assets ${(t.debt_ratio * 100).toFixed(1)}%`).replace('class="card"', 'class="card c4"')}
        ${kcard("equity", "Stocks &amp; funds P&amp;L", `<span class="${signCls(t.equity_pnl)}">${t.equity_pnl >= 0 ? "+" : ""}${fmt(t.equity_pnl)}</span>`, `<span class="${signCls(t.equity_pnl)}">${pct(t.equity_pnl_pct)}</span> on ${fmt(t.equity_cost, cur, { compact: true })} invested`).replace('class="card"', 'class="card c4"')}
        ${kcard("cashflow", "Monthly EMI", fmt(t.monthly_emi), `${s.loans.filter((l) => l.active).length} active loan(s)`).replace('class="card"', 'class="card c4"')}
        <section class="card c8"><div class="card-h"><h3>Upcoming payments</h3><span class="stat-sub" style="margin:0">through ${horizon.toLocaleDateString("en", { month: "short" })}</span><span class="dchip">${due.length}</span><div class="spacer"></div><a class="btn sm ghost" href="#bills">View all ${ic("arrow")}</a></div>
          ${due.length ? `<table class="dtable"><thead><tr><th>Due</th><th>Payment</th><th>Status</th><th class="n">Amount</th></tr></thead><tbody>${due.slice(0, 6).map((u) => `<tr><td style="white-space:nowrap">${fmtDate(u.date)}</td><td><b>${esc(u.name)}</b><div class="stat-sub" style="margin:0">${esc(u.cat)}${u.autopay ? " · autopay" : ""}</div></td><td>${billPill(u)}</td><td class="n">${u.amount ? fmt(u.amount, u.currency) : "—"}${u.amount && u.currency !== cur ? `<div class="stat-sub" style="margin:0">≈ ${fmt(conv(u.amount, u.currency))}</div>` : ""}</td></tr>`).join("")}</tbody></table>${due.length > 6 ? `<div class="stat-sub" style="margin-top:10px">+ ${due.length - 6} more in Bills</div>` : ""}` : `<div class="empty">Nothing due. Add bills in the Bills page.</div>`}</section>
        <section class="card c4"><div class="card-h"><h3>Quick actions</h3></div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px"><button class="btn primary" data-act="add-asset" style="justify-content:center">${ic("plus")} Asset</button><button class="btn" data-nav-go="equity" style="justify-content:center">${ic("equity")} Holding</button><button class="btn" data-nav-go="loans" style="justify-content:center;grid-column:span 2">${ic("loans")} Loans &amp; what-if</button></div>
          <div class="ai-box"><div class="t">Advisor</div><h4>Ask about your numbers</h4><p>Get a plain-English read on savings, EMIs and concentration, answered locally.</p><a class="btn sm" href="#insights" style="color:var(--ai)">Explore insights ${ic("arrow")}</a></div></section>
        ${goalProgressCard(s, S)}
      </div>`;
    },
    after() {
      const s = state.summary, hist = histFor(s.history, state.range), S = SERIES();
      $("#range")?.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { state.range = b.dataset.r; renderView(); } });
      if (hist.length >= 2) {
        const ctx = document.getElementById("ch-hist"), accent = cssVar("--s1");
        mkChart("ch-hist", {
          type: "line",
          data: { labels: hist.map((h) => fmtDate(h.date)), datasets: [{ data: hist.map((h) => h.net_worth), borderColor: accent, borderWidth: 2.6, pointRadius: 0, pointHoverRadius: 5, pointHoverBorderWidth: 3, pointHoverBorderColor: cssVar("--surface-1"), pointHoverBackgroundColor: accent, tension: 0.25, fill: true,
            backgroundColor: (() => { const g = ctx.getContext("2d").createLinearGradient(0, 0, 0, 260); g.addColorStop(0, accent + "57"); g.addColorStop(1, accent + "00"); return g; })() }] },
          options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
            scales: { x: { grid: { display: false }, border: { color: cssVar("--axis") }, ticks: { maxTicksLimit: 6 } },
              y: { position: "right", grid: { color: cssVar("--grid") }, border: { display: false }, ticks: { callback: (v) => fmt(v, state.cur, { compact: true }), maxTicksLimit: 4 } } },
            plugins: { tooltip: { callbacks: { label: (c) => ` Net worth ${fmt(c.raw)}` } } } },
        });
      }
      $("#dleg-toggle")?.addEventListener("click", (e) => {
        const more = $$(".dleg-more"), open = more[0]?.hidden;
        more.forEach((el) => { el.hidden = !open; });
        e.currentTarget.textContent = open ? "View less" : `View ${more.length} more`;
      });
      const top = [...s.by_class].sort((a, b) => b.value - a.value);
      if (top.length) mkChart("ch-donut", { type: "doughnut", data: { labels: top.map((c) => c.label), datasets: [{ data: top.map((c) => c.value), backgroundColor: top.map((_, i) => S[i % S.length]), borderColor: cssVar("--surface-1"), borderWidth: 3 }] },
        options: { maintainAspectRatio: false, cutout: "76%", plugins: { tooltip: { callbacks: { label: (c) => ` ${fmt(c.raw)}` } } } } });
    },
  };
}

// ------------------------------------------------------------------ Assets: every class, stocks included, on one page
{
  const base = VIEWS.assets;
  const chips = () => {
    const AC = state.meta.asset_classes, by = Object.fromEntries(state.summary.by_class.map((c) => [c.key, c]));
    const keys = Object.keys(AC).filter((k) => by[k] || STOCK_CLS[k]).sort((a, b) => (by[b]?.value || 0) - (by[a]?.value || 0));
    const chip = (k, label, val) => `<button class="chip ${state.assetFilter === k ? "on" : ""}" data-chip="${k}">${label}${val != null ? ` <span class="muted">${fmt(val, state.cur, { compact: true })}</span>` : ""}</button>`;
    return `<div class="chips" style="margin:0 0 16px">${chip("all", "All classes", state.summary.totals.assets)}${keys.map((k) => chip(k, esc(AC[k]), by[k]?.value ?? 0)).join("")}</div>`;
  };
  VIEWS.assets = {
    render() {
      const f = state.assetFilter, mk = STOCK_CLS[f];
      if (f === "all") {
        return chips() + `<div class="toolbar"><span class="muted">Everything you own, by asset class. Click a class to see and edit what is inside it.</span><div class="spacer"></div>
            <button class="btn primary" data-act="add-asset">+ Add asset</button>${Object.entries(STOCK_CLS).map(([, m]) => `<button class="btn" data-act="add-holding" data-market="${m}">+ ${m} stock</button>`).join("")}</div>
          <div class="grid" style="grid-template-columns:minmax(0,1.55fr) minmax(0,1fr);align-items:start;margin-bottom:20px">
            <div class="card"><div class="card-h"><h3>Asset classes</h3><span class="sub">${state.cur}</span></div>${classRows(state.summary)}</div>
            <div class="card"><div class="card-h"><h3>Currency allocation</h3><span class="sub">where your assets are held</span></div>${currencyRows(state.summary)}</div></div>
          ${base.render().replace(/^[\s\S]*?(<div class="card">)/, "$1")}`;
      }
      return chips() + (mk ? viewStocks(mk) : base.render());
    },
    after() {
      const mk = STOCK_CLS[state.assetFilter];
      if (mk) afterStocks(mk); else if (state.assetFilter !== "all") base.after?.();
      $$("[data-chip]").forEach((b) => b.addEventListener("click", () => openClass(b.dataset.chip)));
      $$("[data-cls]").forEach((b) => b.addEventListener("click", () => openClass(b.dataset.cls)));
    },
  };
}

// ------------------------------------------------------------------ Goals and Loans & EMI (console layout)
const ring = (p, color) => {
  const r = 36, C = 2 * Math.PI * r, v = Math.max(0, Math.min(p, 1));
  return `<div class="ring"><svg width="84" height="84" viewBox="0 0 84 84" aria-hidden="true"><circle cx="42" cy="42" r="${r}" fill="none" stroke="var(--surface-2)" stroke-width="8"/><circle cx="42" cy="42" r="${r}" fill="none" stroke="${color}" stroke-width="8" stroke-linecap="round" stroke-dasharray="${C * v} ${C}" transform="rotate(-90 42 42)"/></svg><b>${Math.round(p * 100)}%</b></div>`;
};
const pageHeadWith = (title, sub, btn) => `<div class="ph"><div><h1>${title}</h1><p>${sub}</p></div>${btn || ""}</div>`;
const rowTools = (coll, id) => `<button class="icon-btn" data-edit="${coll}:${id}" aria-label="Edit">✎</button><button class="icon-btn" data-del="${coll}:${id}" aria-label="Delete">✕</button>`;

// where a goal stands: reached, on track (today's amount grows to the target at the expected return), or needs saving
function goalStatus(g) {
  if (g.saved >= g.target) return { cls: "up", text: "Reached" };
  if (g.target_date && g.months_left <= 0) return { cls: "down", text: "Past target date" };
  const grown = g.saved * (1 + (g.expected_return ?? 8) / 1200) ** (g.months_left || 0);
  return grown >= g.target ? { cls: "up", text: "On track" } : { cls: "warn", text: "Needs saving" };
}

function goalCard(g, color) {
  const AC = state.meta.asset_classes, tgt = g.target || 1, st = goalStatus(g);
  const linked = g.linked.map((l) => ({ ...l, v: conv(l.value, state.cur, g.currency) })).sort((a, b) => b.v - a.v);
  const lv = linked.reduce((a, l) => a + l.v, 0), sep = +g.current_saved || 0, left = Math.max(g.target - g.saved, 0);
  const grown = g.saved * (1 + (g.expected_return ?? 8) / 1200) ** (g.months_left || 0);
  const w = (x) => `${Math.min((x / tgt) * 100, 100).toFixed(2)}%`;
  const row = (l) => {
    const gp = l.cost ? (l.value - l.cost) / l.cost : null;
    return `<div class="gk-row"><span class="alloc-ico">${CLASS_ICON[l.cls] || "◇"}</span>
      <span class="grow"><b>${esc(l.name)}</b><small>${esc(AC[l.cls] || state.meta.markets[STOCK_CLS[l.cls]]?.label || "")} · ${esc(memberName(l.owner))}</small></span>
      <span class="gk-num"><b>${fmt(l.v, g.currency, { compact: true })}</b><small>${((l.v / tgt) * 100).toFixed(1)}% of goal${gp != null && Math.abs(gp) > 0.0005 ? ` · <span class="${signCls(gp)}">${pct(gp)}</span>` : ""}</small></span></div>`;
  };
  return `<section class="card gk" id="goal-${esc(g.id)}" style="grid-column:span 6">
    <div style="display:flex;gap:20px;align-items:center">${ring(g.progress, g.progress >= 1 ? "var(--good)" : color)}
      <div style="flex:1;min-width:0"><div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><b style="font-size:17px">${esc(g.name)}</b><span class="dchip ${st.cls}">${st.text}</span>${g.priority ? `<span class="dchip">${esc(g.priority)}</span>` : ""}<span style="margin-left:auto;white-space:nowrap">${rowTools("goals", g.id)}</span></div>
        <div class="stat-sub" style="margin:2px 0 0">${g.target_date ? `By ${fmtDate(g.target_date)}${g.months_left > 0 ? ` · ${g.months_left >= 12 ? Math.floor(g.months_left / 12) + " yr " : ""}${g.months_left % 12 ? (g.months_left % 12) + " mo" : ""} left` : ""}` : "No target date"} · ${esc(memberName(g.owner))}</div>
        <div style="margin-top:8px;font-size:22px;font-weight:700;font-variant-numeric:tabular-nums">${fmt(g.saved, g.currency)} <span class="stat-sub" style="font-weight:500">of ${fmt(g.target, g.currency)}</span></div></div></div>
    <div class="gk-bar" role="img" aria-label="Funded ${Math.round(g.progress * 100)}%: linked assets and separate savings"><span style="width:${w(lv)};background:${color}"></span><span style="width:${w(sep)};background:color-mix(in srgb, ${color} 45%, transparent)"></span></div>
    <div class="gk-legend"><span><i style="background:${color}"></i>Linked assets <b>${fmt(lv, g.currency, { compact: true })}</b></span>${sep ? `<span><i style="background:color-mix(in srgb, ${color} 45%, transparent)"></i>Saved separately <b>${fmt(sep, g.currency, { compact: true })}</b></span>` : ""}<span><i class="gap"></i>Still needed <b>${fmt(left, g.currency, { compact: true })}</b></span></div>
    <div class="gk-sec"><div class="gk-h"><span>Counting toward this goal${linked.length ? ` · ${linked.length} asset${linked.length > 1 ? "s" : ""}` : ""}${g.linked_pnl_pct != null ? ` · <span class="${signCls(g.linked_pnl_pct)}">${pct(g.linked_pnl_pct)}</span> overall` : ""}</span><button class="btn sm ghost" data-golink="${g.id}" style="color:var(--accent)">${linked.length ? "Edit links" : "Link assets"}</button></div>
      ${linked.length ? linked.slice(0, 5).map(row).join("") + (linked.length > 5 ? `<div class="gk-more" hidden>${linked.slice(5).map(row).join("")}</div><button type="button" class="btn sm ghost gk-toggle" data-n="${linked.length}" style="padding-left:0;color:var(--accent)">Show all ${linked.length}</button>` : "")
        : `<div class="gk-empty">No assets linked yet. Link the investments you are keeping for this goal, such as EPF, a mutual fund or an FD, and their value counts toward it automatically.</div>`}
      ${sep ? `<div class="gk-row"><span class="alloc-ico">₹</span><span class="grow"><b>Saved separately</b><small>entered on the goal</small></span><span class="gk-num"><b>${fmt(sep, g.currency, { compact: true })}</b><small>${((sep / tgt) * 100).toFixed(1)}% of goal</small></span></div>` : ""}</div>
    <div class="gk-foot">${left > 0 ? `<span class="stat-sub" style="margin:0">${g.months_left > 0 ? `At ${numf(g.expected_return ?? 8)}% a year, today's ${fmt(g.saved, g.currency, { compact: true })} grows to <b>${fmt(grown, g.currency, { compact: true })}</b> by the target date` : "Target date reached"}</span>
      <span style="text-align:right"><span class="stat-sub" style="margin:0">Invest per month</span><b style="display:block;font-size:18px;font-variant-numeric:tabular-nums">${fmt(g.required_monthly, g.currency)}</b></span>`
      : `<span class="stat-sub up" style="margin:0">Target reached. Keep the linked assets, or move them to another goal.</span>`}</div></section>`;
}

// dashboard card: the goals that need attention first, each opening its card on the Goals page
function goalProgressCard(s, S) {
  const G = s.goals, SHOW = 4;
  if (!G.length) return `<section class="card c12"><div class="card-h"><h3>Goal progress</h3></div>${emptyState("Set a goal such as a house, education or retirement.", "add-goal", "Add a goal")}</section>`;
  const rank = (g) => ({ down: 0, warn: 1, up: 2 })[goalStatus(g).cls] + (g.saved >= g.target ? 1 : 0);
  const sorted = [...G].sort((a, b) => rank(a) - rank(b) || (a.target_date || "9999").localeCompare(b.target_date || "9999"));
  const monthly = G.reduce((a, g) => a + conv(g.required_monthly || 0, g.currency), 0), ok = G.filter((g) => goalStatus(g).cls === "up").length;
  const tile = (g) => {
    const st = goalStatus(g), base = S[G.indexOf(g) % S.length];  // same colour as on the Goals page
    const color = g.progress >= 1 ? "var(--good)" : st.cls === "down" ? "var(--critical)" : st.cls === "warn" && g.months_left < 24 ? "var(--warning)" : base;
    const lv = conv(g.linked_value || 0, state.cur, g.currency), sep = +g.current_saved || 0, w = (x) => `${Math.min((x / (g.target || 1)) * 100, 100).toFixed(2)}%`;
    const badge = g.saved >= g.target ? `<span class="dchip up gk-need">Reached</span>` : st.cls === "down" ? `<span class="dchip down gk-need">Past target date</span>`
      : g.required_monthly > 0 ? `<span class="dchip gk-need${color === "var(--warning)" ? " behind" : ""}">${fmt(g.required_monthly, g.currency, { compact: true })}/month needed</span>` : `<span class="dchip up gk-need">On track</span>`;
    return `<a class="gp-tile" href="#goals?g=${encodeURIComponent(g.id)}" aria-label="Open ${esc(g.name)}">${ring(g.progress, color)}<div style="min-width:0;flex:1"><b>${esc(g.name)}</b>
      <div class="stat-sub" style="margin:2px 0 0;font-variant-numeric:tabular-nums">${fmt(g.saved, g.currency, { compact: true })} of ${fmt(g.target, g.currency, { compact: true })}</div>
      <div class="gp-bar" title="Linked assets ${fmt(lv, g.currency, { compact: true })} · saved separately ${fmt(sep, g.currency, { compact: true })}"><span style="width:${w(lv)};background:${color}"></span><span style="width:${w(sep)};background:color-mix(in srgb, ${color} 45%, transparent)"></span></div>
      <div class="stat-sub" style="margin:0">${g.linked.length ? `${g.linked.length} linked · ` : ""}${g.target_date ? "By " + new Date(g.target_date + "T00:00:00").toLocaleDateString("en", { month: "short", year: "numeric" }) : "No target date"}</div>${badge}</div></a>`;
  };
  return `<section class="card c12"><div class="card-h"><h3>Goal progress</h3><span class="sub">Invest <b style="color:var(--text-primary)">${fmt(monthly, state.cur, { compact: true })}/month</b> across ${G.length} goal${G.length > 1 ? "s" : ""} · ${ok} on track</span><div class="spacer"></div><a class="btn sm ghost" href="#goals">All goals ${ic("arrow")}</a></div>
    <div class="gp-grid">${sorted.slice(0, SHOW).map(tile).join("")}</div>
    ${G.length > SHOW ? `<a href="#goals" class="btn sm ghost" style="margin-top:12px;padding-left:0;color:var(--accent)">+ ${G.length - SHOW} more goal${G.length - SHOW > 1 ? "s" : ""}</a>` : ""}</section>`;
}

VIEWS.goals = {
  ownHead: true,
  render() {
    const G = state.summary.goals, S = SERIES();
    const tot = G.reduce((a, g) => a + conv(g.target, g.currency), 0), have = G.reduce((a, g) => a + conv(Math.min(g.saved, g.target), g.currency), 0);
    const monthly = G.reduce((a, g) => a + conv(g.required_monthly || 0, g.currency), 0), ok = G.filter((g) => goalStatus(g).cls === "up").length;
    const unlinked = state.data.assets.filter((a) => !a.goal_id).length + state.data.holdings.filter((h) => !h.goal_id).length;
    return pageHeadWith("Goals", "Each goal is funded by the assets you link to it plus anything saved separately. Linked assets count at today's value.", `<button class="btn primary" data-act="add-goal">${ic("plus")} New goal</button>`) +
      (G.length ? `<div class="gk-sum">
          <div><small>Goals</small><b>${G.length}</b><span class="muted">${ok} on track or reached</span></div>
          <div><small>Funded</small><b>${fmt(have, state.cur, { compact: true })}</b><span class="muted">of ${fmt(tot, state.cur, { compact: true })} · ${tot ? Math.round((have / tot) * 100) : 0}%</span></div>
          <div><small>Invest per month</small><b>${fmt(monthly, state.cur, { compact: true })}</b><span class="muted">across all goals</span></div>
          <div><small>Not linked to a goal</small><b>${unlinked}</b><span class="muted">asset${unlinked === 1 ? "" : "s"} and holdings</span></div></div>
        <div class="dgrid" style="margin-top:0">${G.map((g, i) => goalCard(g, S[i % S.length])).join("")}</div>`
        : `<div class="card">${emptyState("No goals yet. Add one, such as a house, your children's education or retirement, then link the assets you are saving for it.", "add-goal", "+ Add goal")}</div>`);
  },
};

VIEWS.goals.after = () => {
  const focus = new URLSearchParams(location.hash.split("?")[1] || "").get("g"), card = focus && document.getElementById(`goal-${focus}`);
  if (card) { card.scrollIntoView({ behavior: "smooth", block: "center" }); card.classList.add("gk-focus"); setTimeout(() => card.classList.remove("gk-focus"), 1800); }
  $$("[data-golink]").forEach((b) => b.addEventListener("click", () => openGoalLinks(b.dataset.golink)));
  $$(".gk-toggle").forEach((b) => b.addEventListener("click", () => {
    const more = b.previousElementSibling, open = more.hidden;
    more.hidden = !open;
    b.textContent = open ? "Show fewer" : `Show all ${b.dataset.n}`;
  }));
};

// checklist of every asset and holding, grouped by class; ticked = counts toward the goal (gid may be null for a goal not yet created)
function goalLinkPicker(gid) {
  const AC = state.meta.asset_classes, goalName = (id) => state.data.goals.find((x) => x.id === id)?.name;
  const rows = [
    ...state.data.assets.map((a) => ({ coll: "assets", id: a.id, name: a.name, grp: AC[a.asset_class] || a.asset_class, v: conv(a.calc_value || 0, a.currency), goal: a.goal_id })),
    ...state.data.holdings.map((h) => ({ coll: "holdings", id: h.id, name: `${h.symbol}${h.name ? " · " + h.name : ""}`, grp: `${h.market} stocks`, v: conv((h.qty || 0) * (h.price || h.avg_cost || 0), h.currency || state.meta.markets[h.market].currency), goal: h.goal_id })),
  ];
  const groups = {};
  rows.forEach((r) => (groups[r.grp] ||= []).push(r));
  const order = Object.entries(groups).sort((x, y) => y[1].reduce((a, r) => a + r.v, 0) - x[1].reduce((a, r) => a + r.v, 0));
  if (!rows.length) return `<div class="muted" style="padding:12px">No assets yet. Add assets first, then link them here.</div>`;
  return `<div class="gl-bar"><input class="ctl" id="gl-q" type="search" placeholder="Search by name or type, e.g. EPF" autocomplete="off"><span class="gl-sum" id="gl-sum"></span><button type="button" class="btn sm" id="gl-shown">Select all shown</button><button type="button" class="btn sm ghost" id="gl-clear">Clear</button></div>
    <div class="gl-chips" id="gl-chips"><button type="button" class="chip on" data-g="">All</button>${order.map(([g, xs]) => `<button type="button" class="chip" data-g="${esc(g)}">${esc(g)} <span class="muted">${xs.length}</span></button>`).join("")}</div>
    <div id="gl-list" class="gl-list">${order.map(([g, xs]) => `<div class="gl-grp" data-g="${esc(g)}"><span>${esc(g)}</span><button type="button" class="gl-all" data-g="${esc(g)}">Select all ${xs.length}</button></div>` + xs.sort((a, b) => b.v - a.v).map((r) => `<label class="gl-row" data-g="${esc(g)}" data-t="${esc((r.name + " " + g).toLowerCase())}" data-v="${r.v}"><input type="checkbox" data-c="${r.coll}" value="${r.id}" ${gid && r.goal === gid ? "checked" : ""}><span class="grow"><b>${esc(r.name)}</b>${r.goal && r.goal !== gid ? `<small>now on “${esc(goalName(r.goal) || "another goal")}”, ticking moves it here</small>` : ""}</span><span class="num">${fmt(r.v, state.cur, { compact: true })}</span></label>`).join("")).join("")}<div class="muted" id="gl-none" hidden style="padding:14px">No match.</div></div>`;
}
function wireGoalPicker() {
  const q = $("#gl-q"); if (!q) return;
  let grp = "";
  const apply = () => {
    const t = q.value.trim().toLowerCase(); let any = false;
    $$(".gl-row").forEach((r) => { r.hidden = !((!t || r.dataset.t.includes(t)) && (!grp || r.dataset.g === grp)); any ||= !r.hidden; });
    $$(".gl-grp").forEach((h) => { h.hidden = !$$(`.gl-row[data-g="${CSS.escape(h.dataset.g)}"]`).some((r) => !r.hidden); });
    $("#gl-none").hidden = any;
  };
  const sum = () => {
    const on = $$(".gl-row").filter((r) => $("input", r).checked), tot = on.reduce((a, r) => a + +r.dataset.v, 0);
    $("#gl-sum").textContent = on.length ? `${on.length} selected · ${fmt(tot, state.cur, { compact: true })}` : "None selected";
    $$(".gl-all").forEach((b) => { const v = $$(`.gl-row[data-g="${CSS.escape(b.dataset.g)}"]`); b.textContent = v.every((r) => $("input", r).checked) ? "Clear all" : `Select all ${v.length}`; });
    on.forEach((r) => r.classList.add("sel")); $$(".gl-row").filter((r) => !$("input", r).checked).forEach((r) => r.classList.remove("sel"));
  };
  q.addEventListener("input", apply);
  q.addEventListener("keydown", (e) => { if (e.key === "Enter") e.preventDefault(); });  // Enter in the search box must not submit the form
  $("#gl-chips").addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; grp = b.dataset.g; $$("#gl-chips .chip").forEach((c) => c.classList.toggle("on", c === b)); apply(); });
  $("#gl-list").addEventListener("change", sum);
  const setRows = (rows, on) => { rows.forEach((r) => ($("input", r).checked = on)); sum(); };
  // "Select all shown" ticks whatever the search and class chip currently show; if they are all ticked already it unticks them
  $("#gl-shown").addEventListener("click", () => { const v = $$(".gl-row").filter((r) => !r.hidden); setRows(v, !v.every((r) => $("input", r).checked)); });
  $("#gl-list").addEventListener("click", (e) => { const b = e.target.closest(".gl-all"); if (!b) return; const v = $$(`.gl-row[data-g="${CSS.escape(b.dataset.g)}"]`).filter((r) => !r.hidden); setRows(v, !v.every((r) => $("input", r).checked)); });
  $("#gl-clear").addEventListener("click", () => { $$("#gl-list input").forEach((i) => (i.checked = false)); sum(); });
  sum();
}
const pickedGoalLinks = () => ({ assets: $$('#gl-list input[data-c="assets"]:checked').map((i) => i.value), holdings: $$('#gl-list input[data-c="holdings"]:checked').map((i) => i.value) });

function openGoalLinks(gid) {
  const g = state.summary.goals.find((x) => x.id === gid) || state.data.goals.find((x) => x.id === gid);
  openModal(`Link assets to “${esc(g.name)}”`, `<form id="item-form"><div class="hint" style="margin-bottom:10px">Tick everything that counts toward this goal, for example EPF for a retirement goal. Each asset can belong to one goal; ticking one that is on another goal moves it here.</div>${goalLinkPicker(gid)}</form>`, async () => {
    try { await api(`/api/goals/${gid}/links`, { method: "PUT", body: pickedGoalLinks() }); toast("Goal links saved"); await refresh(); return true; }
    catch (e) { toast(e.message, "error"); return false; }
  });
  wireGoalPicker();
}

VIEWS.loans = {
  ownHead: true,
  render() {
    const s = state.summary, L = s.loans, sc = fx()[state.cur] / fx().USD;
    const short = (d) => new Date(d + "T00:00:00").toLocaleDateString("en", { month: "short", day: "numeric" });
    const card = (l) => `<section class="card lcard">
      <div style="display:flex;justify-content:space-between;gap:12px;align-items:flex-start"><div style="min-width:0"><b style="font-size:19px">${esc(l.name)}</b><div class="stat-sub" style="margin:3px 0 0;font-size:14px">${esc(memberName(l.owner))} · ${numf(l.rate)}% · ends ${esc((l.end_date || "").slice(0, 4)) || "—"}</div></div>
        <div style="display:flex;gap:4px;align-items:center;white-space:nowrap"><span class="dchip warn" style="font-size:14px;padding:6px 16px">${!l.active ? "Closed" : l.next_due ? "Next " + short(l.next_due) : "Monthly"}</span>${rowTools("loans", l.id)}</div></div>
      <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin:22px 0">
        <div><div class="stat-sub" style="margin:0;font-size:14px">Principal</div><b class="num-b">${fmt(l.principal, l.currency)}</b></div>
        <div><div class="stat-sub" style="margin:0;font-size:14px">EMI</div><b class="num-b">${fmt(l.emi, l.currency)}</b></div>
        <div><div class="stat-sub" style="margin:0;font-size:14px">Outstanding</div><b class="num-b">${fmt(l.outstanding, l.currency)}</b></div></div>
      ${l.emis_total ? `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px" class="stat-sub"><span style="font-size:14px">Repaid${l.emis_paid ? ` · ${l.emis_paid}/${l.emis_total} EMIs` : ""} <button class="btn sm ghost" data-schedule="${l.id}" style="margin-left:6px;color:var(--accent)">Schedule</button></span><span style="font-size:14px">${(l.progress * 100).toFixed(0)}%</span></div><div class="bar"><span style="width:${Math.max(l.progress * 100, 1)}%"></span></div>` : `<span class="dchip">Revolving</span>`}</section>`;
    return pageHeadWith("Loans &amp; EMI", "Outstanding balance comes from each loan's amortisation schedule.", `<button class="btn primary" data-act="add-loan">${ic("plus")} Add loan</button>`) + `
    <div class="dgrid" style="margin-top:0;align-items:start">
      <div style="grid-column:span 7;display:flex;flex-direction:column;gap:20px;min-width:0">${L.length ? L.map(card).join("") : `<div class="card">${emptyState("No loans tracked.", "add-loan", "+ Add loan")}</div>`}</div>
      <section class="card" style="grid-column:span 5"><div class="card-h"><h3>What-if EMI calculator</h3><div class="spacer"></div><span class="dchip" style="background:color-mix(in srgb,var(--ai) 16%,transparent);color:var(--ai)">Advisor</span></div>
        <div class="field-r"><label>Loan amount <b id="vA"></b></label><input class="rng" type="range" id="rA" min="${Math.round(5000 * sc)}" max="${Math.round(200000 * sc)}" step="${Math.round(1000 * sc)}" value="${Math.round(50000 * sc)}"></div>
        <div class="field-r"><label>Interest rate <b id="vR"></b></label><input class="rng" type="range" id="rR" min="3" max="14" step=".1" value="7.5"></div>
        <div class="field-r"><label>Tenure <b id="vT"></b></label><input class="rng" type="range" id="rT" min="1" max="25" step="1" value="10"></div>
        <div class="ai-box" style="background:var(--surface-2);border-color:var(--border);margin-top:6px"><div class="stat-sub" style="margin:0;font-size:14px">Monthly EMI</div><b class="num-b" style="font-size:38px;margin:6px 0 10px" id="oE"></b>
          <div style="display:flex;justify-content:space-between;gap:10px" class="stat-sub"><span>Total interest <b id="oI" style="color:var(--text-primary)"></b></span><span>EMI burden <b id="oB" style="color:var(--text-primary)"></b></span></div></div></section></div>`;
  },
  after() {
    const cf = state.data.cashflow?.incomes || {}, income = Object.values(cf).reduce((a, i) => a + conv(Number(i?.amount) || 0, i?.currency || state.cur), 0);
    const have = state.summary.totals.monthly_emi;
    const run = () => {
      const P = +$("#rA").value, R = +$("#rR").value, T = +$("#rT").value, r = R / 1200, n = T * 12, emi = r ? (P * r * (1 + r) ** n) / ((1 + r) ** n - 1) : P / n;
      $("#vA").textContent = fmt(P); $("#vR").textContent = R.toFixed(1) + "%"; $("#vT").textContent = T + " yrs";
      $("#oE").textContent = fmt(emi); $("#oI").textContent = fmt(emi * n - P);
      $("#oB").textContent = income > 0 ? `${(((have + emi) / income) * 100).toFixed(0)}%` : "—";
      $$(".rng").forEach((i) => i.style.setProperty("--p", `${((i.value - i.min) / (i.max - i.min)) * 100}%`));
    };
    ["rA", "rR", "rT"].forEach((i) => $("#" + i).addEventListener("input", run));
    run();
  },
};
