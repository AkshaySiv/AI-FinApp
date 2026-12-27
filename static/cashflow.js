/* Family Wealth — Cash Flow: passive income calendar (FD / bond interest paid out, maturities). */
"use strict";

state.cf = { month: isoDate(new Date()).slice(0, 7), key: "", data: null };
const cfKey = () => `${state.cur}|${state.who}|${state.cf.month.slice(0, 4)}|${state.data.rev}`;
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function cfChip(e) {
  const p = e.kind === "principal";
  return `<span class="cal-chip ${p ? "principal" : ""}" title="${esc(e.name)} · ${p ? "principal back" : "interest"} · ${esc(fmt(e.amount, e.currency))}">${p ? "↩ " : ""}${fmt(e.amount_conv, state.cur, { compact: true })}</span>`;
}

function cfCalendar(ev) {
  const [y, m] = state.cf.month.split("-").map(Number);
  const lead = (new Date(y, m - 1, 1).getDay() + 6) % 7, days = new Date(y, m, 0).getDate(), today = isoDate(new Date());
  const byDay = {};
  ev.forEach((e) => (byDay[e.date] ||= []).push(e));
  const cells = Array.from({ length: lead }, () => `<div class="cal-day blank"></div>`);
  for (let d = 1; d <= days; d++) {
    const iso = `${state.cf.month}-${String(d).padStart(2, "0")}`, es = byDay[iso] || [];
    cells.push(`<div class="cal-day ${iso === today ? "today" : ""} ${es.length ? "has" : ""}"><span class="cal-n">${d}</span>
      ${es.slice(0, 2).map(cfChip).join("")}${es.length > 2 ? `<span class="cal-more">+${es.length - 2} more</span>` : ""}</div>`);
  }
  return `<div class="cal">${WEEKDAYS.map((w) => `<div class="cal-wd">${w}</div>`).join("")}${cells.join("")}</div>`;
}

function cfYear(events) {
  const y = state.cf.month.slice(0, 4), tot = Array(12).fill(0);
  events.forEach((e) => { if (e.kind === "interest") tot[+e.date.slice(5, 7) - 1] += e.amount_conv; });
  const max = Math.max(...tot, 1);
  return `<div class="cf-year">${tot.map((v, i) => {
    const mm = `${y}-${String(i + 1).padStart(2, "0")}`;
    return `<button class="cf-m ${mm === state.cf.month ? "on" : ""}" data-cfgo="${mm}" title="${monthName(mm + "-01")} ${y}: ${esc(fmt(v))}">
      <span class="cf-bar"><span style="height:${v ? Math.max((v / max) * 100, 4) : 0}%"></span></span>
      <span class="cf-lbl">${monthName(mm + "-01")}</span><span class="cf-amt">${v ? fmt(v, state.cur, { compact: true }) : "—"}</span></button>`; }).join("")}</div>`;
}

function cfSources(src) {
  if (!src.length) return emptyState(`No deposits pay out interest yet.<br>Edit an FD and set <b>Interest is paid</b> to Monthly, Quarterly or Yearly, or give it a maturity date.`, "add-asset", "+ Add a deposit");
  const body = src.map((s) => `<tr class="${s.active ? "" : "muted"}">
    <td><div style="font-weight:560">${esc(s.name)}</div><div class="muted" style="font-size:12px">${esc(s.institution || state.meta.asset_classes[s.asset_class] || "")}</div></td>
    <td>${ownerChip(s.owner)}</td><td class="num">${fmt(s.principal, s.currency)}</td><td class="num">${numf(s.rate)}%</td>
    <td>${s.active ? `<span class="tag ${s.payout ? "ok" : ""}">${esc(s.payout_label)}</span>` : `<span class="tag">Matured</span>`}</td>
    <td class="num">${s.per_payment != null ? fmt(s.per_payment, s.currency) : "—"}</td>
    <td>${s.next_date ? `${fmtDate(s.next_date)}<div class="muted" style="font-size:11.5px">${fmt(s.next_amount, s.currency)}</div>` : "—"}</td>
    <td class="muted">${fmtDate(s.maturity_date)}</td>
    <td class="num up">${fmt(s.received, s.currency)}</td>
    <td class="num">${s.remaining != null ? fmt(s.remaining, s.currency) : "ongoing"}${s.total_interest != null ? `<div class="muted" style="font-size:11.5px">of ${fmt(s.total_interest, s.currency)} · ${s.payments} pay.</div>` : ""}</td>
    <td class="actions"><button class="icon-btn" data-edit="assets:${s.id}" title="Edit">✎</button></td></tr>`).join("");
  return `<div class="table-wrap"><table><thead><tr><th>Deposit</th><th>Owner</th><th class="num">Principal</th><th class="num">Rate</th><th>Interest paid</th><th class="num">Each payment</th><th>Next payment</th><th>Matures</th><th class="num">Received</th><th class="num">Still to come</th><th></th></tr></thead><tbody>${body}</tbody></table></div>`;
}

VIEWS.cashflow = {
  render() {
    const cf = state.cf, d = cf.data;
    if (cf.key !== cfKey() || !d) return `<div class="empty">Loading cash flow…</div>`;
    if (d.error) return `<div class="empty down">${esc(d.error)}</div>`;
    const t = d.totals, cur = state.cur, mName = new Date(cf.month + "-01T00:00:00").toLocaleString("en", { month: "long", year: "numeric" });
    const monthEv = d.events.filter((e) => e.date.startsWith(cf.month));
    const monthInt = monthEv.filter((e) => e.kind === "interest").reduce((a, e) => a + e.amount_conv, 0);
    const monthBack = monthEv.filter((e) => e.kind === "principal").reduce((a, e) => a + e.amount_conv, 0);
    const list = monthEv.length ? `<div class="list">${monthEv.map((e) => `<div class="list-row">
        <div class="datepill"><b>${+e.date.slice(8)}</b><span>${monthName(e.date)}</span></div>
        <div class="grow"><div class="t">${esc(e.name)}</div><div class="s">${e.kind === "principal" ? "Principal back · deposit matures" : "Interest"} · ${esc(memberName(e.owner))}</div></div>
        <div style="text-align:right"><b class="${e.kind === "principal" ? "" : "up"}">${fmt(e.amount, e.currency)}</b>${e.currency !== cur ? `<div class="muted" style="font-size:11.5px">≈ ${fmt(e.amount_conv)}</div>` : ""}</div></div>`).join("")}</div>`
      : `<div class="empty" style="padding:30px 10px">Nothing paid out in ${esc(mName)}.</div>`;
    return `<div class="grid kpis">
      ${kpi("Passive income / month", `<span class="up">${fmt(t.monthly)}</span>`, `${fmt(t.monthly * 12, cur, { compact: true })} a year from deposits paying out`, "hero")}
      ${kpi("This month", fmt(t.this_month), new Date().toLocaleString("en", { month: "long" }))}
      ${kpi("Next 12 months", fmt(t.next_12m), "interest only, principal excluded")}
      ${kpi(`Received in ${new Date().getFullYear()}`, fmt(t.ytd), "up to today")}
      ${kpi("Next payment", d.next ? fmtDate(d.next.date) : "—", d.next ? `${esc(d.next.name)} · ${fmt(d.next.amount, d.next.currency)}` : "none scheduled")}
    </div>
    <div class="grid cols-2" style="margin-top:16px">
      <div class="card"><div class="card-h">
          <button class="btn sm ghost" data-cfm="-1" title="Previous month">‹</button><h3 style="min-width:130px;text-align:center">${esc(mName)}</h3><button class="btn sm ghost" data-cfm="1" title="Next month">›</button>
          <button class="btn sm ghost" data-cfm="0">Today</button><div class="spacer"></div>
          <span class="sub">${monthInt ? `<b class="up">${fmt(monthInt)}</b> interest` : ""}${monthBack ? ` · ${fmt(monthBack, cur, { compact: true })} principal back` : ""}</span></div>
        ${cfCalendar(monthEv)}</div>
      <div class="card"><div class="card-h"><h3>Payments in ${esc(mName)}</h3></div>${list}</div>
    </div>
    <div class="card" style="margin-top:16px"><div class="card-h"><h3>${cf.month.slice(0, 4)} at a glance</h3><span class="sub">interest by month · click a month to open it</span></div>${cfYear(d.events)}</div>
    <div class="card" style="margin-top:16px"><div class="card-h"><h3>Income sources</h3><span class="sub">per deposit, in its own currency</span><div class="spacer"></div><button class="btn sm primary" data-act="add-asset">+ Add deposit</button></div>${cfSources(d.sources)}
      <div class="muted" style="font-size:12px;margin-top:12px">Paid-out interest is principal × rate ÷ 12 for each month. Some banks pay monthly-payout FDs at a slightly discounted rate, so your credit can be a few rupees lower; check the FD receipt. A deposit that pays out interest keeps its principal as its value on the Assets page.</div></div>`;
  },
  async after() {
    const go = (m) => { state.cf.month = m; renderView(); };
    $$("[data-cfm]").forEach((b) => b.addEventListener("click", () => {
      const n = +b.dataset.cfm;
      go(n ? addMonthsIso(state.cf.month + "-01", n).slice(0, 7) : isoDate(new Date()).slice(0, 7));
    }));
    $$("[data-cfgo]").forEach((b) => b.addEventListener("click", () => go(b.dataset.cfgo)));
    const key = cfKey();
    if (state.cf.key === key) return;
    state.cf.key = key;
    state.cf.data = null;
    try { state.cf.data = await api(`/api/passive-income?currency=${state.cur}&who=${state.who}&year=${state.cf.month.slice(0, 4)}`); }
    catch (e) { state.cf.data = { error: e.message }; }
    if (state.view === "cashflow" && state.cf.key === key) renderView();
  },
};
