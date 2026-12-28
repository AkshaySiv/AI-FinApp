/* Family Wealth — Bills & renewals: due dates with reminders, plus EMIs, NPS contributions and FD maturities pulled in automatically. */
"use strict";

const REPEAT_LABEL = { "": "One-off", monthly: "Every month", quarterly: "Every 3 months", half_yearly: "Every 6 months", yearly: "Every year" };

FORMS.bills = () => [
  ["name", "Name", "text", { req: true, full: true, ph: "e.g. ENBD credit card, DEWA, School fees term 2, Passport renewal" }],
  ["category", "Type", "select", { opts: Object.entries(state.meta.bill_categories), def: "utility" }],
  ["due_date", "Next due date", "date", { req: true }],
  ["repeat", "Repeats", "select", { opts: Object.entries(REPEAT_LABEL), def: "monthly" }],
  ["remind_days", "Remind me (days before)", "number", { def: 3, step: "1" }],
  ["amount", "Usual amount (optional)", "number", { step: "0.01", hint: "Leave empty if it changes every time, like a card bill. You enter it when you pay." }],
  ["currency", "Currency", "select", { opts: curOpts(), def: state.data.settings.base_currency || state.cur }],
  ["owner", "Whose bill", "select", { opts: ownerOpts(), def: defOwner() }],
  ["autopay", "Paid automatically?", "select", { opts: [["0", "No, I pay it myself"], ["1", "Yes, autopay / standing instruction"]], def: "0", hint: "Autopay bills move to their next date by themselves and never show as overdue." }],
  ["notes", "Notes", "textarea", { full: true, ph: "Account number, how to pay, documents needed…" }],
];

const daysUntil = (iso) => Math.round((new Date(iso + "T00:00:00") - new Date(isoDate(new Date()) + "T00:00:00")) / 864e5);

// every upcoming item: your bills, loan EMIs from Loans, NPS contributions and FD maturities from Assets
function billItems() {
  const today = isoDate(new Date()), items = [];
  (state.data.bills || []).filter((b) => b.status !== "done" && visibleToWho(b.owner) && b.due_date).forEach((b) => {
    let due = b.due_date;
    const step = PAYOUT_MONTHS[b.repeat];
    if (+b.autopay && step) { let k = 0; while (due < today && k++ < 600) due = addMonthsIso(due, step); }  // autopay rolls itself forward
    items.push({ kind: "bill", id: b.id, name: b.name, date: due, amount: +b.amount || 0, currency: b.currency || state.cur, owner: b.owner,
      cat: state.meta.bill_categories[b.category] || "Bill", repeat: b.repeat || "", autopay: +b.autopay, remind: b.remind_days ?? 3 });
  });
  (state.summary.upcoming_emis || []).forEach((e) => {
    const ln = state.data.loans.find((l) => l.id === e.id);
    items.push({ kind: "emi", id: e.id, name: e.name, date: e.date, amount: e.emi, currency: e.currency, owner: ln?.owner, cat: "Loan EMI", repeat: "monthly", autopay: e.manual ? 0 : 1, remind: 3 });
  });
  (state.summary.upcoming_contribs || []).forEach((c) => {
    items.push({ kind: "nps", id: c.id, name: c.name, date: c.date, amount: c.amount, currency: c.currency, owner: c.owner, cat: "NPS contribution", repeat: "monthly", autopay: c.manual ? 0 : 1, remind: 3 });
  });
  return items.sort((a, b) => a.date.localeCompare(b.date));
}
function maturityValue(a) {  // what lands in the account: principal, plus the interest kept in a cumulative deposit
  const P = +a.principal || 0, r = (+a.rate || 0) / 100, n = a.compounding == null ? 4 : +a.compounding;
  if (PAYOUT_MONTHS[a.payout] || !a.start_date) return P;
  const t = (new Date(a.maturity_date) - new Date(a.start_date)) / 864e5 / 365.25;
  return n > 0 ? P * (1 + r / n) ** (n * t) : P * (1 + r * t);
}
const dueSoon = () => billItems().filter((i) => ["bill", "emi", "nps"].includes(i.kind) && !i.autopay && daysUntil(i.date) <= i.remind);

const SOON_DAYS = 10;  // gold when due within this many days, grey further out, red when overdue
function billPill(i) {
  const n = daysUntil(i.date);
  if (n < 0) return i.autopay ? `<span class="dchip">Autopay</span>` : `<span class="dchip down">${-n} day${n === -1 ? "" : "s"} overdue</span>`;
  if (n === 0) return `<span class="dchip warn">Due today</span>`;
  if (i.autopay) return `<span class="dchip${n <= SOON_DAYS ? " warn" : ""}">Auto-debit${n <= SOON_DAYS ? ` in ${n} day${n === 1 ? "" : "s"}` : ""}</span>`;
  return `<span class="dchip${n <= SOON_DAYS || n <= i.remind ? " warn" : ""}">Due in ${n} day${n === 1 ? "" : "s"}</span>`;
}

function billRow(i) {
  const d = new Date(i.date + "T00:00:00");
  const src = i.kind === "emi" ? `<button class="btn sm ghost" data-nav-go="loans" title="Manage in Loans" style="color:var(--accent)">Loans ${ic("arrow")}</button>`
    : i.kind === "nps" ? `<button class="btn sm ghost" data-edit="assets:${i.id}" title="Edit the NPS account" style="color:var(--accent)">NPS ${ic("arrow")}</button>` : "";
  const paid = i.kind === "bill" ? `<button class="btn sm" data-pay="${i.id}">✓ Paid</button>` : i.kind === "emi" && !i.autopay ? `<button class="btn sm" data-payemi="${i.id}">✓ Paid</button>`
    : i.kind === "nps" && !i.autopay ? `<button class="btn sm" data-paynps="${i.id}">✓ Paid</button>` : "";
  const tools = i.kind === "bill" ? `<button class="icon-btn" data-edit="bills:${i.id}" title="Edit">✎</button><button class="icon-btn" data-del="bills:${i.id}" title="Delete">✕</button>` : src;
  return `<div class="bitem"><div class="bdate"><b>${d.getDate()}</b><small>${d.toLocaleString("en", { month: "short" })}</small></div>
    <div class="grow"><b>${esc(i.name)}</b><small>${esc(i.cat)} · ${esc(memberName(i.owner))}${i.repeat ? " · " + REPEAT_LABEL[i.repeat].toLowerCase() : ""}</small></div>
    <div class="bchip">${billPill(i)}</div><div class="bamt"><b>${i.amount ? fmt(i.amount, i.currency) : "—"}</b>${i.amount && i.currency !== state.cur ? `<small>≈ ${fmt(conv(i.amount, i.currency))}</small>` : ""}</div>
    <div class="bpaid">${paid}</div><div class="btools">${tools}</div></div>`;
}

VIEWS.bills = {
  render() {
    const items = billItems(), cur = state.cur;
    const sum = (xs) => xs.reduce((a, i) => a + conv(i.amount || 0, i.currency), 0);
    const overdue = items.filter((i) => !i.autopay && daysUntil(i.date) < 0);
    const week = items.filter((i) => daysUntil(i.date) >= 0 && daysUntil(i.date) <= 7);
    const month = items.filter((i) => daysUntil(i.date) >= 0 && daysUntil(i.date) <= 30);
        const groups = {};
    items.filter((i) => !overdue.includes(i)).forEach((i) => (groups[i.date.slice(0, 7)] ||= []).push(i));
    const paid = [
      ...(state.data.bills || []).filter((b) => visibleToWho(b.owner)).flatMap((b) => (b.payments || []).map((p, k) => ({ ...p, bill: b, last: k === b.payments.length - 1 }))),
      ...(state.data.loans || []).filter((l) => visibleToWho(l.owner)).flatMap((l) => (l.emi_payments || []).map((p, k) => ({ ...p, bill: { ...l, name: `${l.name} EMI` }, src: "loans", last: k === l.emi_payments.length - 1 }))),
      ...(state.data.assets || []).filter((a) => a.method === "nps" && visibleToWho(a.owner)).flatMap((a) => (a.contributions || []).map((p, k) => ({ ...p, bill: { ...a, name: `${a.name} contribution` }, src: "assets", last: k === a.contributions.length - 1 }))),
    ].sort((a, b) => b.date.localeCompare(a.date)).slice(0, 12);
    const mine = (state.data.bills || []).length;
    return `      <div class="toolbar"><span class="muted">Loan EMIs and NPS contributions come in automatically. Add card bills, utilities, school fees, insurance premiums and document renewals below.</span><div class="spacer"></div><button class="btn primary" data-act="add-bill">${ic("plus")} Add bill</button></div>
      ${overdue.length ? `<div class="card" style="margin-bottom:20px;border-color:color-mix(in srgb,var(--critical) 40%,var(--border))"><div class="card-h"><h3 class="down">Overdue</h3><div class="spacer"></div><span class="sub">Total <b style="color:var(--text-primary)">${fmt(sum(overdue))}</b></span></div>${overdue.map(billRow).join("")}</div>` : ""}
      <div class="card">${Object.keys(groups).length ? `<div class="card-h"><h3>Next 30 days</h3><div class="spacer"></div><span class="sub">Total due <b style="color:var(--text-primary)">${fmt(sum(month))}</b></span></div>` + Object.entries(groups).map(([m, xs]) => `<div class="bill-month"><div class="nav-section" style="padding-left:0">${monthLabel(m)} <span class="muted">· ${fmt(sum(xs), cur, { compact: true })} due</span></div>${xs.map(billRow).join("")}</div>`).join("")
        : emptyState("Nothing coming up.", "add-bill", "+ Add your first bill")}</div>
      ${!mine ? `<div class="card" style="margin-top:16px"><div class="card-h"><h3>Quick add</h3><span class="sub">common bills, edit the details after</span></div><div class="chips">${[
        ["Credit card bill", "card", "monthly"], ["DEWA", "utility", "monthly"], ["Mobile / internet", "utility", "monthly"], ["Rent cheque", "rent", "quarterly"],
        ["School fees", "education", "quarterly"], ["Car insurance", "insurance", "yearly"], ["Term insurance premium", "insurance", "yearly"],
        ["Car registration (Mulkiya)", "document", "yearly"], ["Emirates ID renewal", "document", ""], ["Passport renewal", "document", ""], ["UAE visa renewal", "document", ""]]
        .map(([n, c, r]) => `<button class="chip" data-quickbill="${esc(JSON.stringify({ name: n, category: c, repeat: r }))}">+ ${esc(n)}</button>`).join("")}</div></div>` : ""}
      ${paid.length ? `<div class="card" style="margin-top:16px"><div class="card-h"><h3>Paid recently</h3></div>${paid.map((p) => `<div class="list-row"><span class="tag ok">✓ paid</span>
        <div class="grow"><div class="t">${esc(p.bill.name)}</div><div class="s">${fmtDate(p.date)}${p.due ? ` · was due ${fmtDate(p.due)}` : ""}${p.txn_id ? " · added to Budget" : ""}</div></div>
        <b>${p.amount ? fmt(p.amount, p.bill.currency) : "—"}</b>${p.last ? `<button class="btn sm ghost" data-undopay="${p.src || "bills"}/${p.bill.id}">Undo</button>` : `<span style="width:58px"></span>`}</div>`).join("")}</div>` : ""}`;
  },
  after() {
    $$("[data-pay]").forEach((b) => b.addEventListener("click", () => openPay(b.dataset.pay)));
    $$("[data-payemi]").forEach((b) => b.addEventListener("click", () => openPayEmi(b.dataset.payemi)));
    $$("[data-paynps]").forEach((b) => b.addEventListener("click", () => openPayNps(b.dataset.paynps)));
    $$("[data-undopay]").forEach((b) => b.addEventListener("click", async () => {
      try { await api(`/api/${b.dataset.undopay}/undo`, { method: "POST" }); toast("Payment undone"); await refresh(); } catch (e) { toast(e.message, "error"); }
    }));
    $$("[data-quickbill]").forEach((b) => b.addEventListener("click", () => { openForm("bills"); prefillBill(JSON.parse(b.dataset.quickbill)); }));
  },
};

function prefillBill(v) {
  const f = $("#item-form");
  if (!f) return;
  Object.entries(v).forEach(([k, x]) => { if (f.elements[k]) f.elements[k].value = x; });
  f.elements.due_date.focus();
}

function openPay(id) {
  const b = state.data.bills.find((x) => x.id === id), cat = b.category === "card" ? "" : state.meta.spend_categories[{ utility: "utilities", rent: "rent", education: "education", insurance: "insurance", subscription: "subscriptions", tax: "fees", document: "fees", household: "household" }[b.category] || "other"];
  openModal(`Mark paid · ${esc(b.name)}`, `<form id="item-form" class="form-grid">
      <div class="field"><label>Paid on</label><input class="ctl" type="date" name="date" value="${isoDate(new Date())}" required></div>
      <div class="field"><label>Amount paid (${esc(b.currency || state.cur)})</label><input class="ctl" type="number" step="0.01" name="amount" value="${b.amount ?? ""}"></div>
      <div class="field full"><label class="chk"><input type="checkbox" name="add_txn" ${cat ? "checked" : "disabled"}> Add to Budget as spending${cat ? ` (${esc(cat)})` : ""}</label>
        <div class="hint">${cat ? "Untick if you import statements for the account you paid from, so it isn't counted twice." : "Card bills aren't added: the purchases on the card statement are the spending."}</div></div>
      <div class="field full hint">${b.repeat ? `Next due date moves to <b>${fmtDate(addMonthsIso(b.due_date, PAYOUT_MONTHS[b.repeat]))}</b>.` : "This one-off item will be marked done."}</div></form>`, async () => {
    const f = $("#item-form");
    try {
      await api(`/api/bills/${id}/pay`, { method: "POST", body: { date: f.elements.date.value, amount: f.elements.amount.value, add_txn: f.elements.add_txn.checked } });
      toast(`${b.name} marked paid`); await refresh(); return true;
    } catch (e) { toast(e.message, "error"); return false; }
  });
}

function openPayEmi(id) {
  const e = state.summary.upcoming_emis.find((x) => x.id === id);
  openModal(`Mark EMI paid · ${esc(e.name)}`, `<form id="item-form" class="form-grid">
      <div class="field full hint">EMI due <b>${fmtDate(e.date)}</b>${e.overdue ? ` <span class="tag err">overdue</span>` : ""}</div>
      <div class="field"><label>Paid on</label><input class="ctl" type="date" name="date" value="${isoDate(new Date())}" required></div>
      <div class="field"><label>Amount paid (${esc(e.currency)})</label><input class="ctl" type="number" step="0.01" name="amount" value="${(+e.emi).toFixed(2)}"></div>
      <div class="field full"><label class="chk"><input type="checkbox" name="add_txn" checked> Record in Budget under Loan EMIs</label>
        <div class="hint">Loan EMIs are listed under “Not counted as spending”. Untick if you import statements for the account it's paid from.</div></div>
      <div class="field full hint">The loan's outstanding balance follows its schedule either way. If you paid a different amount or prepaid, update the loan's actual outstanding.</div></form>`, async () => {
    const f = $("#item-form");
    try {
      await api(`/api/loans/${id}/pay`, { method: "POST", body: { date: f.elements.date.value, amount: f.elements.amount.value, add_txn: f.elements.add_txn.checked } });
      toast(`${e.name} EMI for ${fmtDate(e.date)} marked paid`); await refresh(); return true;
    } catch (err) { toast(err.message, "error"); return false; }
  });
}

function openPayNps(id) {
  const c = state.summary.upcoming_contribs.find((x) => x.id === id);
  openModal(`Mark contribution paid · ${esc(c.name)}`, `<form id="item-form" class="form-grid">
      <div class="field full hint">Contribution due <b>${fmtDate(c.date)}</b>${c.overdue ? ` <span class="tag err">overdue</span>` : ""}</div>
      <div class="field"><label>Paid on</label><input class="ctl" type="date" name="date" value="${isoDate(new Date())}" required></div>
      <div class="field"><label>Amount paid (${esc(c.currency)})</label><input class="ctl" type="number" step="0.01" name="amount" value="${(+c.amount).toFixed(2)}"></div>
      <div class="field full"><label class="chk"><input type="checkbox" name="add_txn" checked> Record in Budget under Investments</label>
        <div class="hint">Investments are listed under “Not counted as spending”. Untick if you import statements for the account it's paid from.</div></div>
      <div class="field full hint">The amount is added to the NPS value until you update the units from your next statement.</div></form>`, async () => {
    const f = $("#item-form");
    try {
      await api(`/api/assets/${id}/contribute`, { method: "POST", body: { date: f.elements.date.value, amount: f.elements.amount.value, add_txn: f.elements.add_txn.checked } });
      toast(`${c.name} contribution for ${fmtDate(c.date)} marked paid`); await refresh(); return true;
    } catch (e) { toast(e.message, "error"); return false; }
  });
}

// reminders: a sidebar badge everywhere, and a banner on the Dashboard
function billsBanner() {
  const due = dueSoon();
  if (!due.length) return "";
  const txt = due.slice(0, 3).map((i) => { const n = daysUntil(i.date); return `<b>${esc(i.name)}</b> ${n < 0 ? `${-n}d overdue` : n === 0 ? "today" : `in ${n}d`}`; }).join(", ");
  return `<div class="banner ${due.some((i) => daysUntil(i.date) < 0) ? "warn" : "info"}">⏰ <span>${due.length} bill${due.length > 1 ? "s" : ""} need${due.length > 1 ? "" : "s"} paying: ${txt}${due.length > 3 ? "…" : ""}</span><button class="btn sm" data-nav-go="bills">Open bills</button></div>`;
}
const BADGE_DAYS = 7;  // the sidebar counts what you pay yourself that is overdue or due within a week
function updateBillsBadge() {
  const el = $('.nav-item[data-nav="bills"]');
  if (!el) return;
  const due = billItems().filter((i) => ["bill", "emi", "nps"].includes(i.kind) && !i.autopay && daysUntil(i.date) <= Math.max(BADGE_DAYS, i.remind));
  const late = due.filter((i) => daysUntil(i.date) < 0).length;
  let badge = $(".nav-badge", el);
  if (!due.length) { badge?.remove(); return; }
  if (!badge) { badge = document.createElement("span"); badge.className = "nav-badge"; el.appendChild(badge); }
  badge.textContent = due.length;
  badge.classList.toggle("soon", !late);
  badge.title = late ? `${late} overdue, ${due.length - late} due this week` : `${due.length} due within ${BADGE_DAYS} days`;
}
