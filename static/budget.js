/* Family Wealth — Budget: monthly spending by category, statement import (PDF / Excel / CSV), manual entries. */
"use strict";

state.bud = { month: isoDate(new Date()).slice(0, 7), cat: "" };
const CAT = () => ({ ...state.meta.spend_categories, ...state.meta.other_categories });
const isSpend = (c) => c in state.meta.spend_categories;
const budgetCur = () => state.data.budget?.currency || state.data.settings.base_currency || state.cur;
const catOpts = (auto = false) => [...(auto ? [["", "Auto (guess from description)"]] : []),
  ...Object.entries(state.meta.spend_categories), ...Object.entries(state.meta.other_categories).map(([k, v]) => [k, `${v} (not spending)`])];
const catSelect = (val, attrs) => `<select class="ctl compact" ${attrs}>${catOpts().map(([k, v]) => `<option value="${k}" ${k === val ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>`;
const monthLabel = (m) => new Date(m + "-01T00:00:00").toLocaleString("en", { month: "long", year: "numeric" });

FORMS.transactions = () => [
  ["date", "Date", "date", { req: true, def: isoDate(new Date()) }],
  ["direction", "Type", "select", { opts: [["out", "Money spent"], ["in", "Money received / refund"]], def: "out" }],
  ["description", "Description", "text", { req: true, full: true, ph: "e.g. Carrefour, school uniform, maid salary" }],
  ["amount", "Amount", "number", { req: true, step: "0.01" }],
  ["currency", "Currency", "select", { opts: curOpts(), def: budgetCur() }],
  ["category", "Category", "select", { opts: catOpts(true), def: "" }],
  ["owner", "Paid by", "select", { opts: ownerOpts(), def: defOwner() }],
  ["account", "Account / card", "text", { ph: "e.g. ENBD Visa, HDFC savings" }],
  ["notes", "Notes", "textarea", { full: true }],
];

// spending per category for a month, in the display currency; refunds (money in) reduce a category's spend
function monthTotals(month) {
  const tx = (state.data.transactions || []).filter((t) => t.date?.startsWith(month) && visibleToWho(t.owner));
  const by = {}, other = {};
  let spent = 0, income = 0;
  tx.forEach((t) => {
    const v = conv(+t.amount || 0, t.currency || state.cur), sign = t.direction === "in" ? -1 : 1;
    if (isSpend(t.category)) { by[t.category] = (by[t.category] || 0) + sign * v; spent += sign * v; }
    else if (t.direction === "in") { if (t.category === "income") income += v; }  // money back from transfers isn't income
    else other[t.category] = (other[t.category] || 0) + v;
  });
  return { tx, by, other, spent, income };
}

VIEWS.budget = {
  render() {
    const B = state.bud, cur = state.cur, m = monthTotals(B.month), prev = monthTotals(addMonthsIso(B.month + "-01", -1).slice(0, 7));
    const fam = state.who === "family", bc = budgetCur();
    const limits = fam ? Object.fromEntries(Object.entries(state.data.budget?.limits || {}).map(([k, v]) => [k, conv(v, bc)])) : {};
    const totalLimit = Object.values(limits).reduce((a, b) => a + b, 0);
    const now = isoDate(new Date()), isNow = B.month === now.slice(0, 7);
    const daysLeft = isNow ? new Date(+B.month.slice(0, 4), +B.month.slice(5), 0).getDate() - +now.slice(8) : 0;
    const over = Object.keys(limits).filter((k) => (m.by[k] || 0) > limits[k]);
    const change = prev.spent ? m.spent / prev.spent - 1 : null;
    const cats = [...new Set([...Object.keys(m.by), ...Object.keys(limits)])].filter((k) => Math.abs(m.by[k] || 0) > 0.005 || limits[k])
      .sort((a, b) => (m.by[b] || 0) - (m.by[a] || 0));
    const maxBar = Math.max(...cats.map((k) => Math.max(m.by[k] || 0, limits[k] || 0)), 1);
    const bars = cats.map((k) => {
      const s = m.by[k] || 0, l = limits[k], r = l ? s / l : 0, cls = !l ? "" : r > 1 ? "bad" : r > 0.9 ? "warn" : "good";
      return `<button class="bud-row ${B.cat === k ? "on" : ""}" data-budcat="${k}"><div class="bud-top"><span>${esc(CAT()[k] || k)}</span>
        <b class="${l && s > l ? "down" : ""}">${fmt(s)}${l ? ` <span class="muted">/ ${fmt(l)}</span>` : ""}</b></div>
        <div class="bar ${cls}"><span style="width:${Math.max((Math.max(s, 0) / maxBar) * 100, 0.5)}%"></span>${l ? `<i class="mark" style="left:${(l / maxBar) * 100}%"></i>` : ""}</div></button>`;
    }).join("");
    const others = Object.entries(m.other).sort((a, b) => b[1] - a[1]);
    let rows = [...m.tx].sort((a, b) => b.date.localeCompare(a.date) || (b.updated || "").localeCompare(a.updated || ""));
    if (B.cat) rows = rows.filter((t) => t.category === B.cat);
    const body = rows.slice(0, 600).map((t) => {
      const v = +t.amount || 0, inflow = t.direction === "in";
      return `<tr data-text="${esc((t.description + " " + (t.account || "") + " " + (CAT()[t.category] || "")).toLowerCase())}">
        <td class="muted">${fmtDate(t.date)}</td>
        <td style="white-space:normal;min-width:200px"><div style="font-weight:520">${esc(t.description)}</div>${t.account || t.source === "bill" ? `<div class="muted" style="font-size:11.5px">${esc(t.account || "")}${t.source === "bill" ? (t.account ? " · " : "") + "from Bills" : ""}</div>` : ""}</td>
        <td>${ownerChip(t.owner)}</td><td>${catSelect(t.category, `data-txcat="${t.id}" aria-label="Category"`)}</td>
        <td class="num ${inflow ? "up" : ""}">${inflow ? "+" : ""}${fmt(v, t.currency)}${t.currency !== cur ? `<div class="muted" style="font-size:11.5px">≈ ${fmt(conv(v, t.currency))}</div>` : ""}</td>
        <td class="actions"><button class="icon-btn" data-edit="transactions:${t.id}" title="Edit">✎</button><button class="icon-btn" data-del="transactions:${t.id}" title="Delete">✕</button></td></tr>`;
    }).join("");
    return `<div class="toolbar">
        <button class="btn sm ghost" data-budm="-1" title="Previous month">‹</button><b style="min-width:130px;text-align:center">${monthLabel(B.month)}</b><button class="btn sm ghost" data-budm="1" title="Next month">›</button>
        ${isNow ? "" : `<button class="btn sm ghost" data-budm="0">This month</button>`}<div class="spacer"></div>
        ${fam ? `<button class="btn sm" data-act="set-budget">Set budgets</button>` : ""}<button class="btn sm" data-act="add-txn">+ Add expense</button><button class="btn sm primary" data-act="import-statement">⇪ Import statement</button></div>
      <div class="grid kpis">
        ${kpi(`Spent in ${monthLabel(B.month).split(" ")[0]}`, fmt(m.spent), totalLimit ? `of ${fmt(totalLimit, cur, { compact: true })} budget` : fam ? `<a href="#budget" data-act="set-budget">Set a budget</a>` : "your share of spending", "hero")}
        ${kpi("Left to spend", totalLimit ? `<span class="${totalLimit - m.spent >= 0 ? "up" : "down"}">${fmt(totalLimit - m.spent)}</span>` : "—", totalLimit ? (isNow ? `${daysLeft} day(s) to go · ${fmt(Math.max(totalLimit - m.spent, 0) / Math.max(daysLeft, 1))}/day` : "for the month") : fam ? `<a href="#budget" data-act="set-budget">Set a budget</a>` : "Budgets are set in the Family view")}
        ${kpi("Over budget", over.length ? `<span class="down">${over.length} categor${over.length > 1 ? "ies" : "y"}</span>` : totalLimit ? `<span class="up">None</span>` : "—", over.map((k) => esc(CAT()[k])).slice(0, 2).join(", "))}
        ${kpi("Vs last month", change == null ? "—" : `<span class="${change <= 0 ? "up" : "down"}">${pct(change)}</span>`, prev.spent ? `${fmt(prev.spent, cur, { compact: true })} last month` : "no data last month")}
        ${kpi("Money in", `<span class="up">${fmt(m.income)}</span>`, "salary, interest and other income recorded")}
      </div>
      ${m.tx.length || totalLimit ? `<div class="grid cols-2" style="margin-top:16px">
        <div class="card"><div class="card-h"><h3>By category</h3><span class="sub">${totalLimit ? "bar = spent, line = budget · " : ""}click to filter</span></div><div class="bud-list">${bars || `<div class="muted">No spending recorded this month.</div>`}</div></div>
        <div style="display:flex;flex-direction:column;gap:20px;min-width:0"><div class="card"><div class="card-h"><h3>Share of spending</h3><span class="sub">${cur}</span></div>${cats.some((k) => (m.by[k] || 0) > 0) ? `<div class="donut-box" style="width:190px;height:190px"><canvas id="ch-share" aria-label="Share of spending"></canvas><div class="mid"><div class="stat-sub" style="margin:0">Spent</div><b style="font-size:18px">${fmt(m.spent, cur, { compact: true })}</b></div></div><div class="dleg">${cats.filter((k) => (m.by[k] || 0) > 0).slice(0, 6).map((k, i) => `<div><i style="background:${SERIES()[i % 8]}"></i>${esc(CAT()[k] || k)}<span>${((m.by[k] / (m.spent || 1)) * 100).toFixed(0)}%</span></div>`).join("")}</div>` : `<div class="muted">No spending recorded this month.</div>`}</div>
        <div class="card"><div class="card-h"><h3>Not counted as spending</h3></div>
          ${others.length ? others.map(([k, v]) => `<button class="list-row bud-other ${B.cat === k ? "on" : ""}" data-budcat="${k}"><div class="grow t">${esc(CAT()[k])}</div><b>${fmt(v)}</b></button>`).join("") : `<div class="muted" style="font-size:12.5px">Card payments, transfers to your own accounts, investments and loan EMIs land here, so they don't count twice.</div>`}
          <div class="muted" style="font-size:12px;margin-top:12px">Change any transaction's category and the app remembers it for that merchant.</div></div></div></div>` : ""}
      <div class="card" style="margin-top:16px">${m.tx.length ? `<div class="card-h"><h3>Transactions</h3><span class="sub">${rows.length} in ${monthLabel(B.month)}${B.cat ? ` · ${esc(CAT()[B.cat])} <button class="btn sm ghost" data-budcat="">✕ Clear filter</button>` : ""}</span><div class="spacer"></div>
          <input class="ctl" id="tx-q" placeholder="🔍 Search" style="width:200px"></div>
        <div class="table-wrap"><table><thead><tr><th>Date</th><th>Description</th><th>Paid by</th><th>Category</th><th class="num">Amount</th><th></th></tr></thead><tbody>${body}</tbody></table></div>`
        : emptyState(`No transactions in ${monthLabel(B.month)}.<br>Import a bank or card statement (PDF, Excel or CSV), or add expenses by hand.`, "import-statement", "⇪ Import statement")}</div>`;
  },
  after() {
    const B = state.bud, mt = monthTotals(B.month), top = Object.keys(mt.by).filter((k) => mt.by[k] > 0).sort((x, y) => mt.by[y] - mt.by[x]).slice(0, 6);
    if (top.length) mkChart("ch-share", { type: "doughnut", data: { labels: top.map((k) => CAT()[k] || k), datasets: [{ data: top.map((k) => mt.by[k]), backgroundColor: SERIES(), borderColor: cssVar("--surface-1"), borderWidth: 3 }] },
      options: { maintainAspectRatio: false, cutout: "74%", plugins: { tooltip: { callbacks: { label: (c) => ` ${fmt(c.raw)}` } } } } });
    const go = (n) => { state.bud.month = n ? addMonthsIso(state.bud.month + "-01", n).slice(0, 7) : isoDate(new Date()).slice(0, 7); state.bud.cat = ""; renderView(); };
    $$("[data-budm]").forEach((b) => b.addEventListener("click", () => go(+b.dataset.budm)));
    $$("[data-budcat]").forEach((b) => b.addEventListener("click", () => { state.bud.cat = state.bud.cat === b.dataset.budcat ? "" : b.dataset.budcat; renderView(); }));
    $$("[data-txcat]").forEach((s) => s.addEventListener("change", async () => {
      const t = state.data.transactions.find((x) => x.id === s.dataset.txcat);
      try { await api(`/api/transactions/${t.id}`, { method: "PUT", body: { category: s.value } }); toast(`Saved. Similar “${t.description.slice(0, 30)}” entries will be ${CAT()[s.value]} from now on`); await refresh(); }
      catch (e) { toast(e.message, "error"); }
    }));
    $("#tx-q")?.addEventListener("input", (e) => { const q = e.target.value.trim().toLowerCase(); $$("tr[data-text]").forEach((r) => { r.style.display = !q || r.dataset.text.includes(q) ? "" : "none"; }); });
  },
};

// ------------------------------------------------------------------ budgets
function openBudgetForm() {
  const B = state.data.budget || {}, cur = B.currency || budgetCur();
  const avg = {};  // last three full months' spending, in the budget currency
  for (let i = 1; i <= 3; i++) {
    const m = monthTotals(addMonthsIso(isoDate(new Date()).slice(0, 7) + "-01", -i).slice(0, 7));
    Object.entries(m.by).forEach(([k, v]) => { avg[k] = (avg[k] || 0) + v / 3; });
  }
  openModal("Monthly budget", `<form id="item-form" class="form-grid">
      <div class="field full"><label>Budget currency</label><select class="ctl" name="currency">${curOpts().map(([c]) => `<option ${c === cur ? "selected" : ""}>${c}</option>`).join("")}</select>
        <div class="hint">Leave a category empty for no limit. Spending in other currencies is converted at today's rate.</div></div>
      ${Object.entries(state.meta.spend_categories).map(([k, v]) => `<div class="field"><label>${esc(v)}</label><input class="ctl" type="number" step="any" min="0" name="${k}" value="${B.limits?.[k] ?? ""}" placeholder="${avg[k] > 0 ? "avg " + Math.round(conv(avg[k], state.cur, cur)) : ""}"></div>`).join("")}
      ${Object.keys(avg).length ? `<div class="field full"><button type="button" class="btn sm" id="bud-avg">Fill empty boxes from the last 3 months' average</button></div>` : ""}</form>`, async () => {
    const f = $("#item-form"), limits = {};
    Object.keys(state.meta.spend_categories).forEach((k) => { if (+f.elements[k].value > 0) limits[k] = +f.elements[k].value; });
    try { await api("/api/budget", { method: "PUT", body: { currency: f.elements.currency.value, limits } }); toast("Budget saved"); await refresh(); return true; }
    catch (e) { toast(e.message, "error"); return false; }
  }, true);
  $("#bud-avg")?.addEventListener("click", () => {
    const f = $("#item-form"), c = f.elements.currency.value;
    Object.entries(avg).forEach(([k, v]) => { if (f.elements[k] && !f.elements[k].value && v > 0) f.elements[k].value = Math.ceil(conv(v, state.cur, c) / 50) * 50; });
  });
}

// ------------------------------------------------------------------ statement import
function openImport() {
  let parsed = null;
  openModal("Import statement", `<form id="imp-form" class="form-grid">
      <div class="field full"><label>Statement file</label><input class="ctl" type="file" name="file" accept=".pdf,.csv,.xlsx,.xls,.xlsm,.txt" required>
        <div class="hint">PDF, Excel (.xlsx / .xls) or CSV from net banking or your card. Scanned PDFs can't be read.</div></div>
      <div class="field"><label>PDF password (if any)</label><input class="ctl" type="password" name="password" autocomplete="off" placeholder="often date of birth or customer ID"></div>
      <div class="field"><label>Account / card name</label><input class="ctl" name="account" placeholder="e.g. ENBD Visa, HDFC savings"></div>
      <div class="field"><label>Currency</label><select class="ctl" name="currency">${curOpts().map(([c]) => `<option ${c === budgetCur() ? "selected" : ""}>${c}</option>`).join("")}</select></div>
      <div class="field"><label>Whose account</label><select class="ctl" name="owner">${ownerOpts().map(([k, v]) => `<option value="${k}" ${k === defOwner() ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>
    </form><div id="imp-preview" style="margin-top:16px"></div>`, async () => {
    const f = $("#imp-form");
    if (!parsed) {
      const file = f.elements.file.files[0];
      if (!file) { toast("Choose a statement file first", "error"); return false; }
      $("#modal-save").textContent = "Reading…";
      try {
        const data = await new Promise((ok, bad) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = () => bad(new Error("Couldn't read the file")); r.readAsDataURL(file); });
        parsed = await api("/api/statements/parse", { method: "POST", body: { filename: file.name, data, password: f.elements.password.value } });
        if (parsed.currency) f.elements.currency.value = parsed.currency;
        if (!f.elements.account.value) f.elements.account.value = file.name.replace(/\.[^.]+$/, "").slice(0, 40);
        renderImportPreview(parsed);
      } catch (e) { toast(e.message, "error"); parsed = null; $("#modal-save").textContent = "Read file"; }
      return false;
    }
    const rows = $$("#imp-preview tr[data-i]").filter((r) => $("input[type=checkbox]", r).checked).map((r) => {
      const x = parsed.rows[+r.dataset.i];
      return { ...x, category: $("select", r).value, suggested: x.category };
    });
    if (!rows.length) { toast("Tick at least one transaction", "error"); return false; }
    try {
      const res = await api("/api/transactions/bulk", { method: "POST", body: { rows, currency: f.elements.currency.value, owner: f.elements.owner.value, account: f.elements.account.value } });
      toast(`Added ${res.added} transaction(s)${res.skipped ? ` · ${res.skipped} were already there` : ""}`);
      const months = {};
      rows.forEach((x) => { months[x.date.slice(0, 7)] = (months[x.date.slice(0, 7)] || 0) + 1; });
      state.bud.month = Object.entries(months).sort((a, b) => b[1] - a[1])[0][0];  // open the month most rows fall in
      state.bud.cat = "";
      if (state.view !== "budget") location.hash = "budget";
      await refresh();
      return true;
    } catch (e) { toast(e.message, "error"); return false; }
  }, true);
  $("#modal-save").textContent = "Read file";
  $("#imp-form").addEventListener("submit", (e) => { e.preventDefault(); $("#modal-save").click(); });
  $("#imp-form").elements.file.addEventListener("change", () => { parsed = null; $("#imp-preview").innerHTML = ""; $("#modal-save").textContent = "Read file"; });
}

function renderImportPreview(p) {
  const out = p.rows.filter((r) => r.direction === "out" && !r.duplicate), dup = p.rows.filter((r) => r.duplicate).length;
  const dupMonths = [...new Set(p.rows.filter((r) => r.duplicate).map((r) => r.date.slice(0, 7)))].sort().map(monthLabel);
  const from = p.rows[0]?.date, to = p.rows[p.rows.length - 1]?.date;
  $("#imp-preview").innerHTML = `<div class="banner info" style="margin-bottom:10px">✓ <span>Found <b>${p.rows.length}</b> transactions from ${fmtDate(from)} to ${fmtDate(to)}${dup ? ` · <b>${dup}</b> already imported (unticked), in Budget under ${esc(dupMonths.join(", "))}. Switch the person at the top to Family if you don't see them` : ""}. Check the categories, then add them.</span></div>
    <div class="table-wrap" style="max-height:360px;overflow:auto"><table><thead><tr><th><input type="checkbox" id="imp-all" checked aria-label="Select all"></th><th>Date</th><th>Description</th><th class="num">Amount</th><th>Category</th></tr></thead><tbody>
    ${p.rows.map((r, i) => `<tr data-i="${i}" class="${r.duplicate ? "muted" : ""}"><td><input type="checkbox" ${r.duplicate ? "" : "checked"} aria-label="Include"></td>
      <td>${fmtDate(r.date)}</td><td style="white-space:normal;min-width:220px">${esc(r.description)}${r.duplicate ? ` <span class="tag">already added</span>` : ""}</td>
      <td class="num ${r.direction === "in" ? "up" : ""}">${r.direction === "in" ? "+" : ""}${numf(r.amount)}</td><td>${catSelect(r.category, 'aria-label="Category"')}</td></tr>`).join("")}</tbody></table></div>
    <div class="muted" style="font-size:12px;margin-top:8px">${out.length} spends totalling ${numf(out.reduce((a, r) => a + r.amount, 0))} · amounts in money received show with +</div>`;
  // the button counts what is ticked; rows already imported are skipped by the server even when ticked
  const label = () => {
    const ticked = $$("#imp-preview tr[data-i]").filter((r) => $("input[type=checkbox]", r).checked).map((r) => p.rows[+r.dataset.i]);
    const fresh = ticked.filter((r) => !r.duplicate).length, again = ticked.length - fresh;
    $("#modal-save").textContent = `Add ${fresh} transaction${fresh === 1 ? "" : "s"}${again ? ` (${again} already added)` : ""}`;
  };
  $("#imp-all").addEventListener("change", (e) => { $$("#imp-preview tr[data-i] input[type=checkbox]").forEach((c) => { c.checked = e.target.checked; }); label(); });
  $("#imp-preview").addEventListener("change", (e) => { if (e.target.matches("tr[data-i] input[type=checkbox]")) label(); });
  label();
}
