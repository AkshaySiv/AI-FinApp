/* Family Wealth — Loans & EMI: overview, a payoff plan built from the whole portfolio, loan details, and an Ask AI drawer. */
"use strict";

state.loanTab = "overview";
state.loanId = null;
state.planOpts = {};
state.loanPlan = null;

const LOAN_QS = ["Why is this the best plan?", "Which loan should I pay off first?", "Should I use my maturing deposits on the loans?",
  "Should I sell stocks to pay down a loan?", "How can I lower my EMI?"];
const LVL = { good: ["up", "Healthy"], warn: ["warn", "Watch"], bad: ["down", "Act now"], act: ["warn", "Act"], ok: ["", "On track"] };
const monthYr = (iso) => (iso ? new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { month: "short", year: "numeric" }) : "—");
const dayMonYr = (iso) => (!iso ? "Ongoing" : iso.endsWith("-01") ? monthYr(iso)  // plan steps fall on a month, deposits on their maturity day
  : new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }));
const monthsApart = (a, b) => (a && b ? (new Date(b).getFullYear() - new Date(a).getFullYear()) * 12 + new Date(b).getMonth() - new Date(a).getMonth() : 0);
const durText = (m) => { const y = Math.floor(m / 12), r = m % 12; return y ? (r ? `${y} yr ${r} mo` : `${y} yr`) : `${r} mo`; };
const lvlChip = (l) => `<span class="dchip ${LVL[l]?.[0] || ""}">${LVL[l]?.[1] || ""}</span>`;
const lpSwitch = (key, on) => `<label class="lp-sw"><input type="checkbox" data-opt="${key}" ${on ? "checked" : ""}><span></span></label>`;
const emiFor = (P, rate, n) => { const r = rate / 1200; return n <= 0 ? 0 : r ? (P * r * (1 + r) ** n) / ((1 + r) ** n - 1) : P / n; };

VIEWS.loans = {
  ownHead: true,
  render() {
    const tabs = [["overview", "Overview"], ["plan", "Payoff plan"], ["details", "Loan details"]];
    return pageHeadWith("Loans &amp; EMI", "What you owe, what it costs, and the fastest safe way to be debt-free.",
      `<div class="ph-actions"><button class="btn lp-ai" data-lp="ask">✦ Ask AI</button><button class="btn" data-lp="log">Log prepayment</button><button class="btn primary" data-act="add-loan">${ic("plus")} Add loan</button></div>`)
      + `<nav class="lp-tabs" role="tablist">${tabs.map(([k, l]) => `<button role="tab" data-tab="${k}" class="${state.loanTab === k ? "on" : ""}">${l}</button>`).join("")}</nav>
      <div id="lp-body"><div class="card lp-wait">Working out your plan…</div></div>`;
  },
  after() { loadPlan(); },
};

async function loadPlan(keepScroll = false) {
  const y = scrollY;
  try {
    const p = await api("/api/loans/plan", { method: "POST", body: { currency: state.cur, who: state.who, opts: state.planOpts } });
    if (state.view !== "loans") return;
    state.loanPlan = p;
    paintLoans();
    if (keepScroll) scrollTo(0, y);
  } catch (e) { if (e.message !== "locked") $("#lp-body").innerHTML = `<div class="card">${esc(e.message)}</div>`; }
}

function paintLoans() {
  destroyCharts();
  $$(".lp-tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === state.loanTab));
  const body = $("#lp-body");
  if (!state.summary.loans.length) {
    body.innerHTML = `<div class="card">${emptyState(state.who === "family" ? "No loans tracked yet." : `${esc(memberName(state.who))} has no loans of their own or joint loans.`, "add-loan", "+ Add loan")}</div>`;
    return;
  }
  ({ overview: paintOverview, plan: paintPlan, details: paintDetails })[state.loanTab](body);
}

// ------------------------------------------------------------------ overview
function paintOverview(body) {
  const p = state.loanPlan, t = p.totals, sooner = monthsApart(p.base.debt_free, p.plan.debt_free) * -1;
  const sumL = Object.fromEntries(state.summary.loans.map((l) => [l.id, l]));
  const rows = [...p.loans].sort((a, b) => b.rate - a.rate).map((l) => {
    const s = sumL[l.id] || {};
    return `<tr class="lp-click" data-loan="${l.id}">
      <td><div class="lp-nm">${esc(l.name)}<small>${esc([s.lender, memberName(s.owner), l.share < 1 ? `${memberName(state.who)}'s share ${Math.round(l.share * 100)}%` : ""].filter(Boolean).join(" · "))}</small></div>
        ${s.emis_total ? `<div class="bar lp-mini"><span style="width:${Math.max(s.progress * 100, 1)}%"></span></div>` : ""}</td>
      <td class="num"><b>${numf(l.rate)}%</b><div class="muted lp-small">${esc(l.rate_type ? l.rate_type[0].toUpperCase() + l.rate_type.slice(1) : "")}</div></td>
      <td class="num">${fmt(l.bal, l.ccy)}${l.ccy !== state.cur ? `<div class="muted lp-small">≈ ${fmt(conv(l.bal, l.ccy), state.cur, { compact: true })}</div>` : ""}</td>
      <td class="num">${fmt(l.emi, l.ccy)}</td>
      <td class="num">${fmt(l.interest_left, p.currency, { compact: true })}</td>
      <td>${monthYr(l.base_end)}</td>
      <td>${l.target ? `<span class="dchip down">Pay down first</span>` : `<span class="dchip up">Let it run</span>`}</td></tr>`;
  }).join("");
  const acts = p.steps.filter((s) => s.kind !== "done").slice(0, 4);
  const plan = p.plan.saved > 1 ? `<section class="lp-plan">
      <div><span class="lp-badge">✦ ${state.who === "family" ? "Your family's" : esc(memberName(state.who)) + "'s"} AI plan · checked ${p.review.length} things you own</span>
        <h3>Be debt-free ${durText(sooner)} sooner without touching goals, retirement or your emergency fund</h3>
        <div class="lp-acts">${acts.map((s) => `<div class="lp-act"><span>${s.date ? dayMonYr(s.date) : "Ongoing"}</span><div><b>${esc(s.title)}.</b> ${esc(s.text)}</div></div>`).join("")}</div></div>
      <div class="lp-out">
        <div><small>Interest saved</small><b class="up">${fmt(p.plan.saved, p.currency, { compact: true })}</b></div>
        <div><small>Debt-free</small><b>${monthYr(p.plan.debt_free)}</b><small>instead of ${monthYr(p.base.debt_free)}</small></div>
        <button class="btn primary" data-tab="plan">Review and adjust the plan</button>
        <button class="btn lp-ai" data-ask="Why is this the best plan?">✦ Why this plan?</button></div></section>`
    : `<section class="lp-plan one"><div><span class="lp-badge">✦ AI review · checked ${p.review.length} things you own</span>
        <h3>${p.loans.some((l) => l.target) ? "Nothing spare to prepay with right now" : "No need to prepay: every loan costs less than safe money earns"}</h3>
        <p class="muted">${p.loans.some((l) => l.target) ? "Your emergency fund, goal money and retirement savings stay where they are. Add income and expenses in Settings → Cash flow so the plan can use your monthly surplus." : "Keep paying the EMIs and invest spare money instead."}</p></div></section>`;
  body.innerHTML = `
    <div class="lp-kpis">
      ${kpi("You owe", fmt(t.outstanding, p.currency), `${p.loans.length} active loan${p.loans.length === 1 ? "" : "s"} · ${(t.debt_ratio * 100).toFixed(1)}% of your assets`)}
      ${kpi("EMIs each month", fmt(t.monthly_emi, p.currency), t.foir != null ? `<span class="up">${(t.foir * 100).toFixed(1)}% of income</span> · safe below 30%` : "add income in Settings")}
      ${kpi("Interest still to pay", fmt(p.base.interest, p.currency, { compact: true }), "if you only pay EMIs")}
      ${p.plan.saved > 1 ? kpi("Debt-free with the AI plan", `<span class="up">${monthYr(p.plan.debt_free)}</span>`, `instead of ${monthYr(p.base.debt_free)} · ${durText(sooner)} sooner`)
        : kpi("Debt-free", monthYr(p.base.debt_free), "paying EMIs as scheduled")}
    </div>
    ${plan}
    <section class="card"><div class="card-h"><h3>Your loans</h3><span class="sub">most expensive first · click a loan for details</span></div>
      <div class="table-wrap"><table><thead><tr><th>Loan</th><th class="num">Rate</th><th class="num">Balance</th><th class="num">EMI</th><th class="num">Interest left</th><th>Ends</th><th>Advice</th></tr></thead><tbody>${rows}</tbody></table></div></section>
    <div class="grid cols-2 lp-gap">
      <section class="card"><div class="card-h"><h3>Path to debt-free</h3><span class="sub">what you owe, ${p.currency}</span></div>
        <div class="chart-box"><canvas id="ch-lp-path"></canvas></div>
        <div class="legend"><span><i style="background:${cssVar("--text-muted")}"></i>EMIs only</span><span><i style="background:${cssVar("--good")}"></i>AI plan</span></div></section>
      <section class="card"><div class="card-h"><h3>Loan health</h3></div>
        ${p.health.map((h) => `<div class="lp-check"><div><b>${esc(h.title)}</b><small>${esc(h.text)}</small></div>${lvlChip(h.level)}</div>`).join("")}</section>
    </div>`;
  pathChart("ch-lp-path", p.base.path, p.plan.saved > 1 ? p.plan.path : null, p.currency);
}

function pathChart(id, base, plan, cur) {
  const n = Math.max(base.length, plan?.length || 0), now = new Date();
  const labels = Array.from({ length: n }, (_, i) => new Date(now.getFullYear(), now.getMonth() + i, 1).toLocaleDateString("en-GB", { month: "short", year: "numeric" }));
  const ds = [{ data: base, borderColor: cssVar("--text-muted"), borderDash: [5, 5], borderWidth: 1.5, pointRadius: 0, tension: 0.2 }];
  if (plan) ds.push({ data: plan, borderColor: cssVar("--good"), backgroundColor: cssVar("--good") + "22", fill: "origin", borderWidth: 2.2, pointRadius: 0, tension: 0.2 });
  mkChart(id, { type: "line", data: { labels, datasets: ds }, options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
    scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 7, maxRotation: 0, callback(v) { return this.getLabelForValue(v).slice(-4); } } },
      y: { position: "right", beginAtZero: true, grid: { color: cssVar("--grid") }, border: { display: false }, ticks: { maxTicksLimit: 5, callback: (v) => fmt(v, cur, { compact: true }) } } },
    plugins: { tooltip: { callbacks: { label: (c) => ` ${c.datasetIndex ? "AI plan" : "EMIs only"}: ${fmt(c.raw, cur, { compact: true })}` } } } } });
}

// ------------------------------------------------------------------ payoff plan
function paintPlan(body) {
  const p = state.loanPlan, o = p.opts, c = p.currency, sf = p.safety;
  const by = (k) => p.sources.filter((s) => s.key === k);
  const src = (key, title, chip, amount, why) => `<div class="lp-src"><div class="lp-src-t">${title} <span class="dchip ${chip[0]}">${chip[1]}</span></div>${lpSwitch(key, o[key])}<div class="lp-why"><b>${amount}</b> ${why}</div></div>`;
  let rows = "";
  by("deposits").forEach((s, i) => { rows += i ? `<div class="lp-src sub"><div class="lp-why"><b>${fmt(s.native, s.ccy, { compact: true })} on ${dayMonYr(s.date)}.</b> ${esc(s.label)}, earns ${numf(s.rate)}%.</div></div>`
    : src("deposits", by("deposits").length > 1 ? "Deposits as they mature" : esc(s.label), ["up", "Use"], `${fmt(s.native, s.ccy, { compact: true })} on ${dayMonYr(s.date)}.`, `Earns ${numf(s.rate)}%, less than your costliest loan.`); });
  by("cash").forEach((s) => { rows += src("cash", "Cash above your emergency fund", ["up", "Use"], `${fmt(s.amount, c, { compact: true })}.`, "You keep 6 months of costs in cash."); });
  if (p.surplus.spare > 0 && p.loans.some((l) => l.target)) {
    const max = Math.max(Math.ceil(p.surplus.spare / 1000) * 1000, o.extra), step = max > 20000 ? 500 : 100;
    rows += `<div class="lp-src full"><div class="lp-src-t" style="justify-content:space-between"><span>Monthly surplus <span class="dchip up">Use part</span></span><b id="lp-extra-v">${fmt(o.extra, c)} a month</b></div>
      <input type="range" class="rng" id="lp-extra" min="0" max="${max}" step="${step}" value="${o.extra}" aria-label="Extra payment each month">
      <div class="lp-why">You have about ${fmt(p.surplus.spare, c, { compact: true })} spare a month after goals (${fmt(p.surplus.goals_need, c, { compact: true })}). The AI suggests a quarter of it.</div></div>`;
  }
  by("stocks").forEach((s) => { rows += src("stocks", esc(s.label), ["warn", "Optional"], `About ${fmt(s.amount, c, { compact: true })} before tax.`, "These trail their index over the past year."); });
  if (p.loans.length > 1) rows += src("snowball", "EMIs freed when a loan closes", ["up", "Use"], "Move them to the next loan.", "You already budget for them.");
  if (p.loans.some((l) => l.target)) rows += src("yearly", "One extra EMI each year", ["", "Optional"], "Each December.", "A good use of a bonus.");
  rows += `<div class="lp-src"><div class="lp-src-t">After each prepayment</div><div class="seg" id="lp-mode"><button data-mode="tenure" class="${o.mode === "tenure" ? "on" : ""}">Shorter loan</button><button data-mode="emi" class="${o.mode === "emi" ? "on" : ""}">Lower EMI</button></div>
    <div class="lp-why">A shorter loan saves the most interest. A lower EMI frees cash each month.</div></div>`;
  const kept = p.review.filter((i) => i.verdict === "keep");
  const top = p.loans.filter((l) => l.target).sort((a, b) => b.rate - a.rate)[0];
  const sooner = -monthsApart(p.base.debt_free, p.plan.debt_free);
  body.innerHTML = `<div class="grid cols-2 lp-top">
    <div>
      <section class="card"><div class="card-h"><h3>Money you can put towards the loans</h3><span class="sub">picked by the AI review</span><div class="spacer"></div><button class="btn sm lp-ai" data-lp="reset">✦ Reset to AI plan</button></div>
        ${rows}
        <details class="lp-fold"><summary>Kept aside: ${kept.length} item${kept.length === 1 ? "" : "s"} <span class="muted">· why the AI didn't use them</span></summary>
          <div class="lp-kept">${kept.map((i) => `<div><b>${esc(i.name)}</b><span>${esc(i.reason)}</span></div>`).join("")}</div></details></section>
      <section class="card lp-gap"><div class="card-h"><h3>Step by step</h3><span class="sub">what to do, and when</span></div>
        <div class="lp-steps">${p.steps.map((s) => `<div class="lp-step ${s.kind}"><span>${s.date ? dayMonYr(s.date) : "Ongoing"}</span><i></i><div><b>${esc(s.title)}</b><small>${esc(s.text)}</small></div></div>`).join("") || `<p class="muted">Nothing to do beyond paying your EMIs.</p>`}</div></section>
    </div>
    <div class="lp-sticky"><section class="card"><div class="card-h"><h3>Result</h3><span class="sub">compared with paying EMIs only</span></div>
      <div class="lp-res">
        <div><small>Interest saved</small><b class="up">${fmt(p.plan.saved, c, { compact: true })}</b></div>
        <div><small>Debt-free</small><b>${monthYr(p.plan.debt_free)}</b><small class="${sooner > 0 ? "up" : ""}">${sooner > 0 ? durText(sooner) + " sooner" : "no change"}</small></div>
        <div><small>${top ? esc(top.name) + " EMI" : "EMI"}</small><b>${top ? fmt(o.mode === "emi" ? top.plan_emi : top.emi, top.ccy) : "—"}</b><small>${o.mode === "emi" && top && Math.abs(top.plan_emi - top.emi) > 1 ? "after prepaying" : "unchanged"}</small></div></div>
      <div class="chart-box sm lp-gap"><canvas id="ch-lp-plan"></canvas></div>
      <div class="card-h lp-gap" style="margin-bottom:4px"><h3>Safety checks</h3></div>
      ${sf.cover_now != null ? `<div class="lp-check"><div><b>Emergency fund</b><small>${sf.cover_after.toFixed(1)} months of costs${sf.refill_months ? `, back to 6 within ${sf.refill_months} month${sf.refill_months > 1 ? "s" : ""}` : ""}</small></div>${sf.cover_after >= 6 ? lvlChip("good") : `<span class="dchip warn">Refill first</span>`}</div>` : ""}
      ${p.surplus.after != null ? `<div class="lp-check"><div><b>Goals funded</b><small>${fmt(p.surplus.after, c, { compact: true })} a month left after goals and extra payments</small></div>${sf.goals_ok ? `<span class="dchip up">OK</span>` : `<span class="dchip down">Short</span>`}</div>` : ""}
      <div class="lp-check"><div><b>Goal money and retirement</b><small>never used by the plan</small></div><span class="dchip up">Safe</span></div></section></div>
  </div>
  <div class="grid cols-2e lp-gap">
    <section class="card"><div class="card-h"><h3>Also worth doing</h3></div>
      <div class="lp-tips">${p.tips.map((t) => `<div class="lp-tip"><span>${esc(t.icon)}</span><div><b>${esc(t.title)}</b><small>${esc(t.text)}</small></div></div>`).join("")}</div></section>
    <section class="card"><div class="card-h"><h3>Compare strategies</h3><span class="sub">click one to load it</span></div>
      <div class="table-wrap"><table><thead><tr><th>Strategy</th><th class="num">Saves</th><th>Debt-free</th></tr></thead><tbody>
      ${p.strategies.map((s, k) => `<tr class="lp-click ${s.ai ? "lp-best" : ""}" data-strat="${k}"><td><b>${s.ai ? "✦ " : ""}${esc(s.label)}</b></td><td class="num ${s.saved > 1 ? "up" : ""}">${s.saved > 1 ? fmt(s.saved, c, { compact: true }) : "—"}</td><td>${monthYr(s.debt_free)}</td></tr>`).join("")}
      </tbody></table></div></section>
  </div>`;
  pathChart("ch-lp-plan", p.base.path, p.plan.path, c);
}

// ------------------------------------------------------------------ loan details
function simLoan(bal, rate, emi, left, lumpM, lump, mode) {
  const r = rate / 1200; let m = 0, interest = 0, e = emi;
  while (bal > 0.5 && m < 600) {
    m++; const i = bal * r; interest += i; bal = Math.max(bal + i - e, 0);
    if (m === lumpM && bal > 0) { bal = Math.max(bal - lump, 0); if (mode === "emi" && left > m && bal > 0) e = emiFor(bal, rate, left - m); }
    if (e <= i && m > 1) return { months: null, interest, emi: e };
  }
  return { months: m, interest, emi: e };
}
const LP_SIM = { amt: null, month: 1, mode: "tenure" };

function paintDetails(body) {
  const L = state.summary.loans, l = L.find((x) => x.id === state.loanId) || L.find((x) => x.active) || L[0];
  state.loanId = l.id;
  const pl = state.loanPlan.loans.find((x) => x.id === l.id), ccy = l.currency, now = new Date();
  const monthLabel = (m) => new Date(now.getFullYear(), now.getMonth() + m, 1).toLocaleDateString("en-GB", { month: "short", year: "numeric" });
  const charge = l.prepay_charge_pct == null || l.prepay_charge_pct === "" ? "Not set" : +l.prepay_charge_pct ? `${numf(l.prepay_charge_pct)}%` : "None";
  const canSim = l.active && l.emis_left > 0;
  if (LP_SIM.amt == null || LP_SIM.loan !== l.id) { LP_SIM.amt = Math.round(l.outstanding * 0.1 / 1000) * 1000 || 1000; LP_SIM.loan = l.id; }
  const base = canSim ? simLoan(l.outstanding, +l.rate, l.emi, l.emis_left, 0, 0, "tenure") : null;
  const s = canSim ? simLoan(l.outstanding, +l.rate, l.emi, l.emis_left, LP_SIM.month, LP_SIM.amt, LP_SIM.mode) : null;
  const pre = l.prepayments || [];
  body.innerHTML = `
    <div class="lp-picker">${L.map((x) => `<button data-loan="${x.id}" class="${x.id === l.id ? "on" : ""}">${esc(x.name)} · ${numf(x.rate)}%${x.active ? "" : " · closed"}</button>`).join("")}</div>
    <section class="card"><div class="card-h"><h3>${esc(l.name)}</h3><span class="sub">${esc([l.type_label, l.lender, memberName(l.owner)].filter(Boolean).join(" · "))}</span><div class="spacer"></div>
      ${pl ? (pl.target ? `<span class="dchip down">Pay down first</span>` : `<span class="dchip up">Let it run</span>`) : `<span class="dchip">Closed</span>`}${rowTools("loans", l.id)}</div>
      <div class="lp-facts">
        <div><small>Balance</small><b>${fmt(l.outstanding, ccy)}</b></div>
        <div><small>EMI</small><b>${fmt(l.emi, ccy)}</b></div>
        <div><small>Rate</small><b>${numf(l.rate)}%</b><small>${esc(l.rate_type ? l.rate_type[0].toUpperCase() + l.rate_type.slice(1) : "Type not set")}</small></div>
        <div><small>Interest left</small><b>${base ? fmt(base.interest, ccy, { compact: true }) : "—"}</b></div>
        <div><small>Ends</small><b>${monthYr(l.end_date)}</b><small>${l.emis_left} EMIs left</small></div>
        <div><small>Prepayment charge</small><b>${charge}</b>${charge === "Not set" ? `<small>edit the loan to add it</small>` : ""}</div></div>
      ${l.emis_total ? `<div class="bar lp-gap"><span style="width:${Math.max(l.progress * 100, 1)}%"></span></div><div class="muted lp-small" style="margin-top:6px">${l.emis_paid} of ${l.emis_total} EMIs paid · ${(l.progress * 100).toFixed(0)}% of the ${fmt(l.principal, ccy, { compact: true })} borrowed is repaid</div>` : `<p class="muted">Revolving credit: no fixed schedule.</p>`}
    </section>
    <div class="grid cols-2e lp-gap">
      <section class="card"><div class="card-h"><h3>Try a prepayment</h3><span class="sub">what-if, nothing is saved</span></div>
        ${canSim ? `<div class="form-grid" style="grid-template-columns:1fr 1fr">
          <div class="field"><label for="lp-amt">Amount (${ccy})</label><input class="ctl" id="lp-amt" type="number" min="0" step="1000" value="${LP_SIM.amt}"></div>
          <div class="field"><label for="lp-when">When</label><select class="ctl" id="lp-when">${[1, 2, 3, 4, 5, 6, 9, 12].filter((m) => m < l.emis_left).map((m) => `<option value="${m}" ${m === LP_SIM.month ? "selected" : ""}>${monthLabel(m)}</option>`).join("")}</select></div></div>
          <div class="lp-check"><div><b>Then</b></div><div class="seg" id="lp-sim-mode"><button data-simmode="tenure" class="${LP_SIM.mode === "tenure" ? "on" : ""}">Shorter loan</button><button data-simmode="emi" class="${LP_SIM.mode === "emi" ? "on" : ""}">Lower EMI</button></div></div>
          <div class="lp-res">
            <div><small>Interest saved</small><b class="up">${fmt(base.interest - s.interest, ccy, { compact: true })}</b></div>
            <div><small>${LP_SIM.mode === "emi" ? "New EMI" : "Ends"}</small><b>${LP_SIM.mode === "emi" ? fmt(s.emi, ccy) : s.months ? monthLabel(s.months - 1) : "—"}</b><small class="up">${LP_SIM.mode === "emi" ? `${fmt(l.emi - s.emi, ccy)} less` : `${durText(base.months - s.months)} sooner`}</small></div>
            <div><small>Return</small><b>${numf(l.rate)}%</b><small>guaranteed</small></div></div>
          <div class="lp-btns"><button class="btn sm primary" data-lp="log-sim">Log this prepayment</button><button class="btn sm" data-edit="loans:${l.id}">Rate changed?</button>${l.emis_total ? `<button class="btn sm" data-schedule="${l.id}">Full schedule</button>` : ""}</div>`
        : `<p class="muted">${l.active ? "No EMIs left to plan with." : "This loan is closed."}</p>`}
        ${pre.length ? `<div class="lp-fold-list"><b>Prepayments logged</b>${pre.slice(-5).reverse().map((x) => `<div><span>${dayMonYr(x.date)}</span><span>${fmt(x.amount, ccy)} · ${x.mode === "emi" ? "lower EMI" : "shorter loan"}</span></div>`).join("")}<button class="btn sm ghost" data-lp="undo-prepay">Undo last</button></div>` : ""}
      </section>
      <section class="card"><div class="card-h"><h3>Where your EMIs go</h3><span class="sub">by year</span></div>
        <div class="chart-box sm"><canvas id="ch-lp-years"></canvas></div>
        <div class="legend"><span><i style="background:${cssVar("--s1")}"></i>Principal</span><span><i style="background:${cssVar("--s2")}"></i>Interest</span></div>
        <p class="lp-note" id="lp-int-note"></p></section>
    </div>
    <section class="card lp-gap"><div class="card-h"><h3>Next EMIs</h3><span class="sub">from the amortisation schedule</span></div><div class="table-wrap" id="lp-next"><p class="muted">Loading…</p></div></section>`;
  if (l.emis_total) loadSchedule(l);
  else { $("#lp-next").innerHTML = `<p class="muted">No schedule for revolving credit.</p>`; }
}

async function loadSchedule(l) {
  const r = await api(`/api/loans/${l.id}/schedule`).catch(() => null);
  if (!r || state.loanTab !== "details" || state.loanId !== l.id) return;
  const today = new Date().toISOString().slice(0, 10), ccy = l.currency, fut = r.schedule.filter((x) => x.date > today);
  const yrs = {};
  fut.forEach((x) => { const y = x.date.slice(0, 4); yrs[y] ??= { p: 0, i: 0 }; yrs[y].p += x.principal; yrs[y].i += x.interest; });
  const ys = Object.keys(yrs);
  mkChart("ch-lp-years", { type: "bar", data: { labels: ys, datasets: [
      { label: "Principal", data: ys.map((y) => yrs[y].p), backgroundColor: cssVar("--s1"), borderRadius: 3 },
      { label: "Interest", data: ys.map((y) => yrs[y].i), backgroundColor: cssVar("--s2"), borderRadius: 3 }] },
    options: { maintainAspectRatio: false, scales: { x: { stacked: true, grid: { display: false }, ticks: { maxRotation: 0, autoSkip: true, callback(v) { return "’" + this.getLabelForValue(v).slice(2); } } }, y: { stacked: true, position: "right", grid: { color: cssVar("--grid") }, border: { display: false }, ticks: { maxTicksLimit: 4, callback: (v) => fmt(v, ccy, { compact: true }) } } },
      plugins: { tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${fmt(c.raw, ccy, { compact: true })}` } } } } });
  const share = fut[0] ? Math.round((fut[0].interest / fut[0].emi) * 100) : 0;
  $("#lp-int-note").innerHTML = fut[0] ? (share >= 50 ? `<b>${share}%</b> of your next EMI is interest. Prepaying now cuts the most.` : `<b>${share}%</b> of your next EMI is interest, so prepaying now saves less than it would have earlier.`) : "";
  $("#lp-next").innerHTML = `<table><thead><tr><th>Date</th><th class="num">EMI</th><th class="num">Principal</th><th class="num">Interest</th><th class="num">Balance after</th></tr></thead><tbody>
    ${fut.slice(0, 6).map((x) => `<tr><td>${fmtDate(x.date)}</td><td class="num">${fmt(x.emi, ccy)}</td><td class="num">${fmt(x.principal, ccy)}</td><td class="num">${fmt(x.interest, ccy)}</td><td class="num">${fmt(x.balance, ccy)}</td></tr>`).join("")}</tbody></table>`;
}

// ------------------------------------------------------------------ actions
function onLoansClick(e) {
  const t = e.target.closest("[data-tab],[data-loan],[data-strat],[data-lp],[data-ask],[data-mode],[data-simmode]");
  if (!t || state.view !== "loans" || !t.closest("#view")) return;
  if (t.dataset.tab) { state.loanTab = t.dataset.tab; paintLoans(); scrollTo(0, 0); return; }
  if (t.dataset.loan) { state.loanId = t.dataset.loan; state.loanTab = "details"; paintLoans(); scrollTo(0, 0); return; }
  if (t.dataset.strat) { state.planOpts = { ...state.loanPlan.strategies[+t.dataset.strat].opts }; loadPlan(true); return; }
  if (t.dataset.mode) { state.planOpts = { ...state.loanPlan.opts, mode: t.dataset.mode }; loadPlan(true); return; }
  if (t.dataset.simmode) { LP_SIM.mode = t.dataset.simmode; keepY(paintLoans); return; }
  if (t.dataset.ask) { openAskDrawer(t.dataset.ask); return; }
  const a = t.dataset.lp;
  if (a === "ask") openAskDrawer();
  if (a === "reset") { state.planOpts = {}; loadPlan(true); }
  if (a === "log") openPrepayForm();
  if (a === "log-sim") openPrepayForm(state.loanId, LP_SIM.amt, LP_SIM.mode);
  if (a === "undo-prepay") undoPrepay(state.loanId);
}
function onLoansChange(e) {
  const t = e.target;
  if (state.view !== "loans" || !t.closest("#view")) return;
  if (t.dataset.opt) { state.planOpts = { ...state.loanPlan.opts, [t.dataset.opt]: t.checked }; loadPlan(true); }
  if (t.id === "lp-extra") { state.planOpts = { ...state.loanPlan.opts, extra: +t.value }; loadPlan(true); }
  if (t.id === "lp-amt") { LP_SIM.amt = Math.max(+t.value || 0, 0); keepY(paintLoans); }
  if (t.id === "lp-when") { LP_SIM.month = +t.value; keepY(paintLoans); }
}
document.addEventListener("click", onLoansClick);
document.addEventListener("change", onLoansChange);
document.addEventListener("input", (e) => {
  if (e.target.id === "lp-extra") { $("#lp-extra-v").textContent = `${fmt(+e.target.value, state.loanPlan.currency)} a month`; e.target.style.setProperty("--p", `${(e.target.value / e.target.max) * 100}%`); }
});
const keepY = (fn) => { const y = scrollY; fn(); scrollTo(0, y); };

function openPrepayForm(id = null, amount = "", mode = "tenure") {
  const L = state.summary.loans.filter((l) => l.active);
  if (!L.length) return toast("No active loans to prepay", "error");
  const today = new Date().toISOString().slice(0, 10);
  openModal("Log a prepayment", `<form id="item-form" class="form-grid">
    <div class="field full"><label>Loan</label><select class="ctl" name="loan">${L.map((l) => `<option value="${l.id}" ${l.id === id ? "selected" : ""}>${esc(l.name)} · ${fmt(l.outstanding, l.currency)} left</option>`).join("")}</select></div>
    <div class="field"><label>Amount</label><input class="ctl" name="amount" type="number" min="0" step="any" required value="${amount}"></div>
    <div class="field"><label>Paid on</label><input class="ctl" name="date" type="date" value="${today}"></div>
    <div class="field full"><label>What did the lender do?</label><select class="ctl" name="mode"><option value="tenure" ${mode === "tenure" ? "selected" : ""}>Kept the EMI, shortened the loan</option><option value="emi" ${mode === "emi" ? "selected" : ""}>Lowered the EMI, kept the end date</option></select></div>
    <p class="muted full" style="font-size:12.5px;margin:0">The schedule, balance and end date update from this date onwards.</p></form>`, async () => {
    const f = new FormData($("#item-form"));
    try {
      await api(`/api/loans/${f.get("loan")}/prepay`, { method: "POST", body: { amount: +f.get("amount"), date: f.get("date"), mode: f.get("mode") } });
      toast("Prepayment logged"); state.loanId = f.get("loan"); await refresh(); return true;
    } catch (err) { toast(err.message, "error"); return false; }
  });
}
async function undoPrepay(id) {
  try { await api(`/api/loans/${id}/prepay/undo`, { method: "POST" }); toast("Last prepayment removed"); await refresh(); }
  catch (err) { toast(err.message, "error"); }
}

// ------------------------------------------------------------------ Ask AI drawer (shares the AI Advisor conversation)
function openAskDrawer(q) {
  if (!$("#lp-drawer")) {
    document.body.insertAdjacentHTML("beforeend", `<div class="lp-scrim" id="lp-scrim"></div>
      <aside class="lp-drawer" id="lp-drawer" role="dialog" aria-label="Ask about your loans">
        <div class="lp-dh"><h3>✦ Ask about your loans</h3><button class="icon-btn" id="lp-dx" aria-label="Close">✕</button></div>
        <div class="muted lp-small" id="lp-ai-st">Runs on this Mac through Ollama. Nothing leaves it.</div>
        <div class="chat-log" id="chat-log"></div>
        <div class="lp-sugg">${LOAN_QS.map((x) => `<button class="chip" data-q="${esc(x)}">${esc(x)}</button>`).join("")}</div>
        <form class="lp-form" id="lp-chat-form"><textarea class="ctl" id="lp-q" rows="2" placeholder="Ask about your loans…"></textarea><button class="btn primary" id="chat-send">Send</button></form>
        <div class="muted lp-small">The app does the maths; the AI explains it. Not regulated financial advice.</div></aside>`);
    $("#lp-dx").addEventListener("click", closeAskDrawer);
    $("#lp-scrim").addEventListener("click", closeAskDrawer);
    $$("#lp-drawer [data-q]").forEach((b) => b.addEventListener("click", () => sendChat(b.dataset.q)));
    $("#lp-chat-form").addEventListener("submit", (e) => { e.preventDefault(); const v = $("#lp-q").value; $("#lp-q").value = ""; sendChat(v); });
    $("#lp-q").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#lp-chat-form").requestSubmit(); } });
    api("/api/ai/status").then((s) => { if (!s.running || !s.models.length) $("#lp-ai-st").innerHTML = `<span class="down">Local AI is off.</span> Start Ollama (<code>ollama serve</code>) and pull a model to chat.`; }).catch(() => {});
  }
  paintChat();
  if (q) sendChat(q);
  $("#lp-q").focus();
}
function closeAskDrawer() { $("#lp-drawer")?.remove(); $("#lp-scrim")?.remove(); }
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeAskDrawer(); });
window.addEventListener("hashchange", closeAskDrawer);
