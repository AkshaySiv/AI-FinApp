"""Deterministic portfolio analysis. The app does the arithmetic; the AI only explains it.

- Stock health: scored on the stock's own market behaviour (1-year return vs its index,
  trend, distance from 52-week high) — independent of what you paid for it.
- Household findings: emergency cover, EMI burden, savings rate, concentration, goals.
- Loan check: what a new loan does to cash flow, cover and goals.
"""
from __future__ import annotations

import math
import re
import statistics
import time
from datetime import date

from . import finance as F
from . import pricing as P

BENCH = {"IN": ("^NSEI", "Nifty 50"), "US": ("^GSPC", "S&P 500")}
HEALTH_TTL = 20 * 3600
PAUSE = 3.0  # seconds between history requests — stay well under Yahoo's limits


# ================================================================ stock health
def metrics_from_closes(closes: list[float]) -> dict | None:
    c = [x for x in closes if x]
    if len(c) < 60:
        return None
    last = c[-1]
    ret = lambda n: (last / c[-1 - n] - 1) if len(c) > n else None
    rets = [c[i] / c[i - 1] - 1 for i in range(1, len(c))]
    peak, mdd = c[0], 0.0
    for x in c:
        peak = max(peak, x)
        mdd = min(mdd, x / peak - 1)
    return {
        "ret_1y": (last / c[0] - 1) if len(c) >= 200 else None, "ret_6m": ret(126), "ret_3m": ret(63),
        "from_high": last / max(c) - 1, "max_dd": mdd,
        "above_200": (last > statistics.fmean(c[-200:])) if len(c) >= 200 else None,
        "golden": (statistics.fmean(c[-50:]) > statistics.fmean(c[-200:])) if len(c) >= 200 else None,
        "vol": statistics.pstdev(rets) * math.sqrt(252), "days": len(c),
    }


def score(m: dict, b: dict | None, bname: str | None) -> dict:
    pct = lambda x: f"{x * 100:+.0f}%"
    s, why, ex1 = 50.0, [], None
    r1, r6 = m.get("ret_1y"), m.get("ret_6m")
    clamp = lambda x, lim: max(-lim, min(lim, x))
    if r1 is not None:
        if b and b.get("ret_1y") is not None:
            ex1 = r1 - b["ret_1y"]
            s += clamp(ex1 * 80, 25)
            why.append(f"1-year {pct(r1)} vs {bname} {pct(b['ret_1y'])}")
        else:
            s += clamp(r1 * 50, 20)
            why.append(f"1-year return {pct(r1)}")
    if r6 is not None:
        ex6 = r6 - b["ret_6m"] if b and b.get("ret_6m") is not None else r6
        s += clamp(ex6 * 60, 10)
    if m.get("above_200") is not None:
        s += 8 if m["above_200"] else -8
        why.append("above its 200-day average" if m["above_200"] else "below its 200-day average")
    if m.get("golden") is not None:
        s += 5 if m["golden"] else -5
    fh = m["from_high"]
    s += 5 if fh > -0.10 else -10 if fh < -0.30 else -5 if fh < -0.20 else 0
    if fh < -0.15:
        why.append(f"{abs(fh) * 100:.0f}% below its 52-week high")
    s = max(0, min(100, round(s)))
    label = "Strong" if s >= 65 else "Neutral" if s >= 45 else "Weak" if s >= 30 else "Poor"
    return {"score": s, "label": label, "why": why, "excess_1y": ex1}


def health_jobs(data: dict, force: bool = False) -> list[str]:
    now, cache = time.time(), data.get("health", {})
    syms, markets = [], set()
    for h in data.get("holdings", []):
        if h.get("symbol"):
            syms.append(P.holding_symbol(h))
            markets.add(h.get("market"))
    want = [BENCH[m][0] for m in markets if m in BENCH] + list(dict.fromkeys(syms))
    return [s for s in want if force or now - cache.get(s, {}).get("ts", 0) > HEALTH_TTL]


def fetch_health(symbols: list[str], progress: dict) -> tuple[dict, str | None]:
    out, err = {}, None
    for i, s in enumerate(symbols):
        progress["done"] = i
        try:
            m = P.tv_metrics(s) if s.upper().startswith(P.TV_PREFIXES) else metrics_from_closes(P.yahoo_history(s))
            out[s] = {"ts": time.time(), "m": m, "error": None if m else "not enough price history"}
        except ValueError as e:  # unknown symbol: remember the miss, don't keep retrying
            out[s] = {"ts": time.time(), "m": None, "error": str(e)}
        except Exception as e:  # rate limit / offline: stop and retry later
            err = (str(e) or type(e).__name__)[:160]
            break
        time.sleep(PAUSE)
    progress["done"] = len(out)
    return out, err


def apply_health(data: dict, out: dict) -> None:
    cache = data.setdefault("health", {})
    cache.update(out)
    keep = {P.holding_symbol(h) for h in data.get("holdings", []) if h.get("symbol")} | {b[0] for b in BENCH.values()}
    for k in [k for k in cache if k not in keep]:
        cache.pop(k)


def stock_health(data: dict, cur: str, who: str) -> list[dict]:
    fx, members, cache = data.get("fx") or F.DEFAULT_FX, data.get("members", []), data.get("health", {})
    names = {m["id"]: m["name"] for m in members}
    groups: dict = {}
    for h in data.get("holdings", []):
        sh = F.share_for(h.get("owner", "joint"), members, who)
        if sh == 0 or not h.get("symbol"):
            continue
        v, c, ccy = F.item_value_native("holding", h, fx)
        g = groups.setdefault(P.holding_symbol(h), {"h": h, "v": 0.0, "c": 0.0, "owners": []})  # same stock held twice = one row
        g["v"] += F.convert(v, ccy, cur, fx) * sh
        g["c"] += F.convert(c, ccy, cur, fx) * sh
        o = names.get(h.get("owner"), "Joint")
        if o not in g["owners"]:
            g["owners"].append(o)
    rows = []
    for sym, g in groups.items():
        h, e = g["h"], cache.get(sym) or {}
        m = e.get("m")
        bench = BENCH.get(h.get("market"))
        b = (cache.get(bench[0]) or {}).get("m") if bench else None
        row = {"id": h["id"], "symbol": h["symbol"], "name": h.get("name") or "", "market": h.get("market"),
               "owner": " + ".join(g["owners"]), "value": g["v"],
               "pnl_pct": (g["v"] / g["c"] - 1) if g["c"] else None, "bench": bench[1] if bench else None,
               "error": e.get("error"), "score": None, "label": None, "why": [], "excess_1y": None}
        if m:
            row.update({k: m.get(k) for k in ("ret_1y", "ret_6m", "ret_3m", "from_high", "above_200", "vol")})
            row.update(score(m, b, bench[1] if bench else None))
        rows.append(row)
    total = sum(r["value"] for r in rows) or 1
    for r in rows:
        r["weight"] = r["value"] / total
    return sorted(rows, key=lambda r: (r["score"] is None, r["score"] or 0))


# ================================================================ household
def cashflow(data: dict, cur: str) -> dict:
    cf, fx = data.get("cashflow") or {}, data.get("fx") or F.DEFAULT_FX
    ids = {m["id"]: m["name"] for m in data.get("members", [])}
    incomes = {ids[k]: F.convert(F.num(v.get("amount")), v.get("currency") or cur, cur, fx)
               for k, v in (cf.get("incomes") or {}).items() if k in ids and F.num(v.get("amount")) > 0}
    e = cf.get("expenses") or {}
    income = sum(incomes.values())
    return {"income": income, "incomes": incomes, "set": income > 0,
            "expenses": F.convert(F.num(e.get("amount")), e.get("currency") or cur, cur, fx),
            "expected_return": F.num(cf.get("expected_return"), 10.0)}


def _class(s: dict, *keys) -> float:
    return sum(c["value"] for c in s["by_class"] if c["key"] in keys)


def findings(s: dict, stocks: list[dict], cf: dict, family: bool) -> tuple[list[dict], dict]:
    t, out = s["totals"], []
    add = lambda level, title, detail: out.append({"level": level, "title": title, "detail": detail})
    p = lambda x: f"{x * 100:.0f}%"
    liquid = _class(s, "cash", "fixed_deposit")
    ratios: dict = {"liquid": liquid, "cashflow_set": cf["set"] and family}

    if cf["set"] and family:
        outgo = cf["expenses"] + t["monthly_emi"]
        surplus = cf["income"] - outgo
        ratios.update(surplus=surplus, foir=t["monthly_emi"] / cf["income"], savings_rate=surplus / cf["income"])
        if outgo > 0:
            months = liquid / outgo
            ratios["emergency_months"] = months
            lvl = "good" if months >= 6 else "warn" if months >= 3 else "bad"
            add(lvl, f"Emergency cover: {months:.1f} months",
                "Cash and deposits against monthly expenses plus EMIs. Six months is the usual target."
                if lvl != "good" else "Cash and deposits cover six months or more of expenses and EMIs.")
        f = ratios["foir"]
        if t["monthly_emi"] > 0:
            add("bad" if f > 0.4 else "warn" if f > 0.3 else "good", f"EMIs take {p(f)} of income",
                "Lenders usually cap total EMIs at 40–50% of income; under 30% leaves comfortable room.")
        sr = ratios["savings_rate"]
        add("good" if sr >= 0.2 else "warn" if sr >= 0.05 else "bad", f"Savings rate: {p(sr)} of income",
            "What is left each month after expenses and EMIs.")
        need = sum(g["required_monthly_conv"] for g in s["goals"])
        ratios["goals_need"] = need
        if need > 0:
            add("good" if need <= surplus else "warn", "Goals are fully funded by your surplus" if need <= surplus
                else "Goals need more than you save",
                f"Goals together need {need:,.0f} a month; your monthly surplus is {surplus:,.0f}.")
    elif family:
        add("info", "Add income and expenses", "Set them in Settings → Cash flow to unlock emergency cover, "
            "EMI burden, savings rate and loan affordability.")

    if t["assets"] > 0:
        dr = t["debt_ratio"]
        if t["liabilities"] > 0:
            add("bad" if dr > 0.5 else "warn" if dr > 0.3 else "good", f"Debt is {p(dr)} of assets", "Total outstanding loans against everything you own.")
        big = max(s["by_class"], key=lambda c: c["value"], default=None)
        if big and big["value"] / t["assets"] > 0.5:
            add("warn", f"{big['label']} is {p(big['value'] / t['assets'])} of your assets",
                "More than half your wealth sits in one asset class.")
        ccy = max(s["by_currency"], key=lambda c: c["value"])
        if ccy["value"] / t["assets"] > 0.8:
            add("info", f"{p(ccy['value'] / t['assets'])} of assets are in {ccy['currency']}", "Your wealth moves almost entirely with one currency.")

    if stocks:
        top = max(stocks, key=lambda r: r["weight"])
        ratios["top_holding"] = {"symbol": top["symbol"], "weight": top["weight"]}
        if top["weight"] > 0.2:
            add("bad" if top["weight"] > 0.35 else "warn", f"{top['symbol']} is {p(top['weight'])} of your stocks",
                "A single company above 20% of the equity portfolio is concentration risk.")
        scored = [r for r in stocks if r["score"] is not None]
        weak = [r for r in scored if r["label"] in ("Weak", "Poor")]
        ratios["weak"] = {"count": len(weak), "share": sum(r["weight"] for r in weak), "scored": len(scored), "total": len(stocks)}
        if weak:
            add("warn", f"{len(weak)} holding(s) are lagging the market",
                ", ".join(r["symbol"] for r in weak[:8]) + f" — {p(ratios['weak']['share'])} of your stocks by value.")
        div = [r["symbol"] for r in weak if (r["pnl_pct"] or 0) > 0.10]
        if div:
            add("warn", "In profit, but losing momentum", ", ".join(div[:8]) + ": you are up on these, yet the stocks themselves are trailing their index.")
        rec = [r["symbol"] for r in scored if r["label"] == "Strong" and (r["pnl_pct"] or 0) < -0.10]
        if rec:
            add("info", "At a loss, but the stock is strong", ", ".join(rec[:8]) + ": you are down on these, though they are currently beating their index.")
    return out, ratios


# ================================================================ loan check
def loan_check(data: dict, p: dict) -> dict:
    lc = p.get("currency") if p.get("currency") in F.CURRENCIES else data.get("settings", {}).get("base_currency", "AED")
    amount, rate, n = F.num(p.get("amount")), F.num(p.get("rate")), int(F.num(p.get("tenure_months")))
    s = F.summarize({**data, "snapshots": []}, lc, "family")
    t, cf = s["totals"], cashflow(data, lc)
    emi = F.emi_amount(amount, rate, n)
    liquid, invest = _class(s, "cash", "fixed_deposit"), t["stocks_value"] + _class(s, "mutual_fund")
    goals_need = sum(g["required_monthly_conv"] for g in s["goals"])
    # buying something: the part the bank won't lend plus stamp duty / fees comes out of your own cash first
    price = F.num(p.get("price"))
    down = max(price - amount, 0.0) if price else 0.0
    costs = price * F.num(p.get("costs_pct")) / 100 if price else 0.0
    upfront = down + costs

    def state(emis: float, cash: float) -> dict:
        outgo = cf["expenses"] + emis
        return {"emis": emis, "foir": emis / cf["income"] if cf["set"] else None,
                "surplus": cf["income"] - outgo if cf["set"] else None,
                "cover": max(cash, 0.0) / outgo if outgo > 0 else None}

    before, after = state(t["monthly_emi"], liquid), state(t["monthly_emi"] + emi, liquid - upfront)
    bad, warn, good = [], [], []
    pc = lambda x: f"{x * 100:.0f}%"
    if upfront:
        if upfront > liquid + invest:
            bad.append(f"You need {upfront:,.0f} {lc} upfront (down payment + costs) but hold only {liquid + invest:,.0f} in cash, deposits, stocks and funds.")
        elif upfront > liquid:
            warn.append(f"The {upfront:,.0f} {lc} upfront is more than your {liquid:,.0f} in cash and deposits — you would have to sell about {upfront - liquid:,.0f} of investments.")
        else:
            good.append(f"Your cash and deposits ({liquid:,.0f}) cover the {upfront:,.0f} upfront.")
    if not cf["set"]:
        verdict = "avoid" if bad else "unknown"
        warn.append("Add your monthly income and expenses in Settings → Cash flow to judge affordability.")
    else:
        if after["surplus"] < 0:
            bad.append(f"Monthly cash flow turns negative: short by {-after['surplus']:,.0f} {lc} after this EMI.")
        if after["foir"] > 0.5:
            bad.append(f"Total EMIs would be {pc(after['foir'])} of income — above the 50% most lenders allow.")
        elif after["foir"] > 0.4:
            warn.append(f"Total EMIs would be {pc(after['foir'])} of income — above the 40% comfort line.")
        else:
            good.append(f"Total EMIs stay at {pc(after['foir'])} of income, inside the 40% comfort line.")
        if after["cover"] is not None:
            if after["cover"] < 1:
                bad.append(f"Cash and deposits would cover only {after['cover']:.1f} months of expenses and EMIs.")
            elif after["cover"] < 3:
                warn.append(f"Emergency cover falls to {after['cover']:.1f} months; three to six is the usual minimum.")
            else:
                good.append(f"Emergency cover remains {after['cover']:.1f} months.")
        if goals_need > 0 and after["surplus"] >= 0:
            if goals_need > after["surplus"]:
                warn.append(f"Your goals need {goals_need:,.0f} {lc} a month but only {after['surplus']:,.0f} would be left.")
            else:
                good.append("Your goals stay fully funded from the remaining surplus.")
        assets_after = t["assets"] + price - upfront  # what you buy becomes an asset; the upfront cash leaves
        if assets_after > 0 and (t["liabilities"] + amount) / assets_after > 0.6:
            warn.append(f"Debt would rise to {pc((t['liabilities'] + amount) / assets_after)} of your assets"
                        + (" (including the new purchase)." if price else "."))
        verdict = "avoid" if bad else "caution" if warn else "ok"

    r = rate / 1200
    max_emi = max(0.4 * cf["income"] - t["monthly_emi"], 0) if cf["set"] else None
    max_loan = None
    if max_emi is not None and n > 0:
        max_loan = max_emi * n if r == 0 else max_emi * ((1 + r) ** n - 1) / (r * (1 + r) ** n)
    exp = cf["expected_return"]
    if rate > exp + 0.5:
        alt = (f"The loan costs {rate:g}% a year, more than the {exp:g}% you expect investments to earn. "
               f"Paying part of it from your own funds would be cheaper, as long as emergency cash stays intact.")
    elif rate < exp - 0.5:
        alt = (f"The loan costs {rate:g}%, less than the {exp:g}% you expect investments to earn, so borrowing and "
               f"staying invested can come out ahead — but loan interest is certain and investment returns are not.")
    else:
        alt = f"The loan rate ({rate:g}%) is close to your expected investment return ({exp:g}%); neither route has a clear cost advantage."
    return {"currency": lc, "amount": amount, "rate": rate, "tenure_months": n, "purpose": p.get("purpose") or "",
            "emi": emi, "total_interest": emi * n - amount, "total_payable": emi * n,
            "before": before, "after": after, "verdict": verdict, "bad": bad, "warn": warn, "good": good,
            "alternative": alt, "liquid": liquid, "investments": invest, "goals_need": goals_need,
            "max_emi": max_emi, "max_loan": max_loan, "income": cf["income"], "expenses": cf["expenses"],
            "price": price, "down": down, "costs": costs, "upfront": upfront, "net_worth": t["net_worth"],
            "emi_rate_up": F.emi_amount(amount, rate + 1, n), "liabilities": t["liabilities"],
            "prepay": prepay_plan(data, amount, rate, n, emi, lc, after["surplus"],
                                  max(liquid - upfront - 6 * (cf["expenses"] + t["monthly_emi"] + emi), 0.0) if cf["set"] else 0.0,
                                  lambda x: _money(x, lc)),
            "expected_return": exp}


# ================================================================ loan questions typed into the chat
_NUM = r"(\d[\d,]*(?:\.\d+)?)"
_UNITS = {"lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "lak": 1e5, "laks": 1e5, "l": 1e5,
          "crore": 1e7, "crores": 1e7, "cr": 1e7, "k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6}
_AMOUNT = re.compile(_NUM + r"\s*(" + "|".join(sorted(_UNITS, key=len, reverse=True)) + r")\b", re.I)
_BARE = re.compile(r"(?:₹|rs\.?|inr|aed|usd|\$)\s*" + _NUM + r"|" + _NUM + r"\s*(?:₹|rs\b|inr|aed|usd|dirhams?|rupees?|dollars?)", re.I)
_RATE = re.compile(_NUM + r"\s*(?:%|percent|per cent)", re.I)
_TENURE = re.compile(_NUM + r"\s*(years?|yrs?|months?|mo)\b", re.I)
_HOME = re.compile(r"\b(flat|apartment|house|home|villa|property|plot|land)\b", re.I)
_CAR = re.compile(r"\b(car|vehicle|bike|suv)\b", re.I)
_BUY = re.compile(r"\b(worth|cost(?:s|ing)?|price[ds]?|buy(?:ing)?|purchas\w*|valued)\b", re.I)
_LOAN = re.compile(r"\b(loan|borrow\w*|emi|mortgage|finance)\b", re.I)
TYPICAL_RATE = {"INR": {"Home": 8.5, "Car": 9.5}, "AED": {"Home": 4.5, "Car": 4.0}, "USD": {"Home": 6.5, "Car": 7.0}}


def _ltv(purpose: str, price: float, cur: str) -> float:
    """Share of the price a bank will usually lend (RBI slabs for Indian home loans)."""
    if purpose == "Home":
        if cur == "INR":
            return 0.9 if price <= 30e5 else 0.8 if price <= 75e5 else 0.75
        return 0.8
    return 0.85 if purpose == "Car" else 1.0


def parse_loan(text: str, cur: str) -> dict | None:
    """Pull amount / rate / tenure out of a question like 'buy a flat worth 50 lakh at 10% for 20 years'."""
    if not (_LOAN.search(text) or (_BUY.search(text) and (_HOME.search(text) or _CAR.search(text)))):
        return None
    f = lambda x: float(x.replace(",", ""))
    amount = None
    if (m := _AMOUNT.search(text)):
        amount = f(m.group(1)) * _UNITS[m.group(2).lower()]
    elif (m := _BARE.search(text)):
        amount = f(m.group(1) or m.group(2))
    if not amount:
        return None
    low = text.lower()
    ccy = ("INR" if re.search(r"₹|\brs\b|\binr\b|rupee|lakh|lac|\blak|crore|\bcr\b", low) else
           "AED" if re.search(r"\baed\b|dirham", low) else "USD" if re.search(r"\$|\busd\b|dollar", low) else cur)
    purpose = "Home" if _HOME.search(text) else "Car" if _CAR.search(text) else "Other"
    assumed = []
    rate = f(m.group(1)) if (m := _RATE.search(text)) else None
    if rate is None:
        rate = TYPICAL_RATE.get(ccy, {}).get(purpose, 10.0)
        assumed.append(f"interest rate {rate:g}% (not given — a typical rate)")
    if (m := _TENURE.search(text)):
        months = round(f(m.group(1)) * (1 if m.group(2).lower().startswith("mo") else 12))
    else:
        months = 240 if purpose == "Home" else 60
        assumed.append(f"tenure {months // 12} years (not given)")
    out = {"amount": amount, "rate": rate, "tenure_months": months, "currency": ccy, "purpose": purpose, "assumed": assumed}
    buying = _BUY.search(text) and not re.search(r"\bloan (?:of|amount)\b|\bborrow\w*\s+" + _NUM, text, re.I)
    if buying and purpose in ("Home", "Car"):
        ltv = _ltv(purpose, amount, ccy)
        out.update(price=amount, amount=round(amount * ltv, 2), ltv=ltv,
                   costs_pct=(7.0 if ccy == "INR" else 6.0 if ccy == "AED" else 3.0) if purpose == "Home" else 0.0)
    return out


# ================================================================ closing a loan faster
_PREPAY = re.compile(r"\b(prepay\w*|pre-pay\w*|part[- ]?pay\w*|foreclos\w*|close|clear|pay (?:it )?off|faster|early|sooner|reduce (?:the |my )?(?:emi|tenure|loan)|maturing|matures?)\b", re.I)


def simulate(P: float, rate: float, emi: float, extra: float = 0.0, lumps: dict | None = None,
             yearly_extra_emi: bool = False, keep_tenure: int = 0) -> dict:
    """Month-by-month payoff. lumps = {month number: amount}. keep_tenure > 0: after a lump, re-compute the EMI
    for the remaining months (lower EMI, same end date) instead of keeping the EMI (earlier end date)."""
    r, bal, interest, m, lumps = rate / 1200, P, 0.0, 0, lumps or {}
    first_emi, emis = emi, []
    while bal > 0.5 and m < 1200:
        m += 1
        i = bal * r
        interest += i
        pay = emi + extra + (emi if yearly_extra_emi and m % 12 == 0 else 0.0)
        bal = bal + i - min(pay, bal + i)
        if m in lumps and bal > 0:
            bal = max(bal - lumps[m], 0.0)
            if keep_tenure and bal > 0 and keep_tenure > m:
                emi = F.emi_amount(bal, rate, keep_tenure - m)
                emis.append((m, emi))
        if emi + extra <= i and m > 1:
            break  # payment never covers the interest
    return {"months": m, "interest": interest, "first_emi": first_emi, "emi_changes": emis}


def maturing_fds(data: dict, cur: str, horizon_months: int) -> list[dict]:
    """Fixed deposits that mature within the loan's life, valued at maturity in `cur`."""
    fx, today, out = data.get("fx") or F.DEFAULT_FX, date.today(), []
    for a in data.get("assets", []):
        mat = F.parse_date(a.get("maturity_date"))
        if a.get("asset_class") != "fixed_deposit" or a.get("method") != "accrual" or not mat or mat <= today:
            continue
        month = max(F.months_between(today, mat), 1)
        if month > horizon_months:
            continue
        v, _, ccy = F.asset_value(a, fx, today=mat)
        out.append({"name": a.get("name") or "FD", "date": mat.isoformat(), "month": month, "amount": F.convert(v, ccy, cur, fx)})
    return sorted(out, key=lambda x: x["month"])


def prepay_plan(data: dict, P: float, rate: float, months: int, emi: float, cur: str, surplus: float | None,
                spare_cash: float = 0.0, money=None) -> dict:
    """Ways to close a loan sooner, each compared with simply paying the EMI to the end."""
    M = money or (lambda x: f"{x:,.0f} {cur}")
    base = simulate(P, rate, emi)
    fds = maturing_fds(data, cur, months)
    lumps: dict = {}
    for f in fds:
        lumps[f["month"]] = lumps.get(f["month"], 0.0) + f["amount"]
    opts = []
    add = lambda label, sim, note="": opts.append({"label": label, "months": sim["months"], "interest": sim["interest"],
                                                   "saved": base["interest"] - sim["interest"],
                                                   "months_saved": base["months"] - sim["months"], "note": note,
                                                   "emi_changes": sim["emi_changes"]})
    add("One extra EMI every year", simulate(P, rate, emi, yearly_extra_emi=True))
    if surplus and surplus > 0:
        x = round(surplus * 0.5, -2) or surplus * 0.5
        add(f"Pay {M(x)} extra every month (half your monthly surplus)", simulate(P, rate, emi, extra=x))
    if spare_cash > 0:
        add(f"Prepay {M(spare_cash)} now from cash above a 6-month emergency fund", simulate(P, rate, emi, lumps={1: spare_cash}))
    if lumps:
        add("Put each FD into the loan when it matures — keep EMI, finish earlier", simulate(P, rate, emi, lumps=lumps))
        add("Put each FD into the loan when it matures — keep end date, lower EMI", simulate(P, rate, emi, lumps=lumps, keep_tenure=months))
        both = simulate(P, rate, emi, lumps=lumps, yearly_extra_emi=True)
        add("FDs at maturity + one extra EMI a year", both)
    return {"base": base, "options": opts, "fds": fds}


def prepay_text(plan: dict, cur: str, rate: float, exp_return: float, money=None) -> list[str]:
    M = money or (lambda x: f"{x:,.0f} {cur}")
    yr = lambda m: f"{m} months" if m < 12 else f"{m // 12} y {m % 12} m" if m % 12 else f"{m // 12} years"
    b = plan["base"]
    L = [f"Paying only the EMI: {yr(b['months'])}, total interest {M(b['interest'])}."]
    for f in plan["fds"]:
        L.append(f"FD maturing: {f['name']} on {f['date']}, about {M(f['amount'])} at maturity.")
    for o in plan["options"]:
        t = f"{o['label']}: closes in {yr(o['months'])} ({o['months_saved']} months sooner), saves {M(o['saved'])} interest"
        if o["emi_changes"]:
            t += "; EMI drops to " + " → ".join(f"{M(e)} from month {m}" for m, e in o["emi_changes"])
        L.append(t + ".")
    if rate > exp_return + 0.5:
        L.append(f"The loan costs {rate:g}%, more than the {exp_return:g}% expected on investments: prepaying is a guaranteed {rate:g}% return.")
    elif rate >= exp_return - 0.5:
        L.append(f"The loan rate ({rate:g}%) is about the same as the {exp_return:g}% expected on investments: prepaying gives the same return with no risk.")
    else:
        L.append(f"The loan costs {rate:g}%, less than the {exp_return:g}% expected on investments: prepaying is safer but may earn less than investing.")
    return L


def _money(x: float, ccy: str) -> str:
    if ccy != "INR":
        return f"{x:,.0f} {ccy}"
    s = f"{abs(x):.0f}"
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:  # Indian grouping: 12,34,56,789
        tail, head = head[-2:] + "," + tail, head[:-2]
    words = f" ({abs(x) / 1e7:.2f} Cr)" if abs(x) >= 1e7 else f" ({abs(x) / 1e5:.2f} L)" if abs(x) >= 1e5 else ""
    return ("−" if x < 0 else "") + "₹" + (head + "," if head else "") + tail + words


def loan_answer(k: dict, q: dict) -> str:
    """The calculation shown to the user before the AI's commentary — exact, so the model never does the maths."""
    c, M = k["currency"], lambda x: _money(x, k["currency"])
    n, rate = k["tenure_months"], k["rate"]
    r = rate / 1200
    V = {"ok": "✅ **Looks affordable**", "caution": "⚠️ **Possible, but risky — read the warnings**",
         "avoid": "❌ **Not advisable as things stand**", "unknown": "❓ **Can't judge yet — your monthly income is missing**"}[k["verdict"]]
    L = [f"### {V}", ""]
    if q.get("assumed"):
        L.append("Assumed: " + "; ".join(q["assumed"]) + ".")
    if k["price"]:
        L += [f"**Purchase price:** {M(k['price'])}",
              f"- Bank loan ({q['ltv'] * 100:.0f}% of price): **{M(k['amount'])}**",
              f"- Down payment from your own money: {M(k['down'])}",
              f"- Stamp duty, registration and fees (~{q['costs_pct']:g}%): {M(k['costs'])}",
              f"- **Cash needed upfront: {M(k['upfront'])}**", ""]
    L += ["**EMI formula:** EMI = P × r × (1+r)ⁿ ÷ ((1+r)ⁿ − 1)",
          f"- P = {M(k['amount'])}, r = {rate:g}% ÷ 12 = {r:.6f}, n = {n} months",
          f"- (1+r)ⁿ = {(1 + r) ** n:.4f}" if r else "- interest-free: EMI = P ÷ n",
          f"- **EMI = {M(k['emi'])} per month**",
          f"- Total interest: {M(k['total_interest'])} · Total paid to the bank: {M(k['total_payable'])}", ""]
    pc = lambda x: "—" if x is None else f"{x * 100:.0f}%"
    mo = lambda x: "—" if x is None else f"{x:.1f} months"
    L += ["**Your situation**", f"- Net worth: {M(k['net_worth'])} · existing debt: {M(k['liabilities'])}",
          f"- Cash & deposits: {M(k['liquid'])} · stocks & funds: {M(k['investments'])}"]
    if k["income"]:
        L += [f"- Monthly income {M(k['income'])}, expenses {M(k['expenses'])}",
              f"- EMIs: {M(k['before']['emis'])} → **{M(k['after']['emis'])}** ({pc(k['before']['foir'])} → **{pc(k['after']['foir'])}** of income)",
              f"- Money left each month: {M(k['before']['surplus'])} → **{M(k['after']['surplus'])}**"]
    L.append(f"- Emergency cover: {mo(k['before']['cover'])} → **{mo(k['after']['cover'])}**" + (" (after paying the upfront cash)" if k["upfront"] else ""))
    if k["max_loan"] is not None:
        L.append(f"- Largest loan that keeps all EMIs within 40% of income: {M(k['max_loan'])}")
    L.append("")
    if k["bad"] or k["warn"]:
        L += ["**Warnings**"] + [f"- ❌ {x}" for x in k["bad"]] + [f"- ⚠️ {x}" for x in k["warn"]]
    L.append(f"- ⚠️ If the rate rises by 1% (floating loans do), the EMI becomes {M(k['emi_rate_up'])}.")
    if k["good"]:
        L += ["", "**In your favour**"] + [f"- ✅ {x}" for x in k["good"]]
    L += ["", "**Closing it faster**"] + [f"- {x}" for x in prepay_text(k["prepay"], c, rate, k["expected_return"], M)]
    if not k["prepay"]["fds"]:
        L.append("- No FDs maturing during the loan. Add FDs with a maturity date to see how they could cut the loan.")
    return "\n".join(L)


# ================================================================ context for the AI
def build_context(data: dict, cur: str, loan: dict | None = None, ask: str = "") -> str:
    s = F.summarize({**data, "snapshots": []}, cur, "family")
    t, cf = s["totals"], cashflow(data, cur)
    stocks = stock_health(data, cur, "family")
    fnd, ratios = findings(s, stocks, cf, True)
    fx = data.get("fx") or F.DEFAULT_FX
    n = lambda x: f"{x:,.0f}"
    pc = lambda x: "n/a" if x is None else f"{x * 100:+.0f}%"
    L = [f"Today is {date.today():%d %b %Y}. All amounts are in {cur} unless another currency is shown.",
         f"FX: 1 USD = {fx['AED']:.4f} AED = {fx['INR']:.2f} INR.", "", "== HOUSEHOLD =="]
    L.append("Members: " + ", ".join(f"{m['name']} (net worth {n(m['net'])})" for m in s["by_member"]))
    if cf["set"]:
        L.append("Monthly income: " + n(cf["income"]) + " (" + ", ".join(f"{k} {n(v)}" for k, v in cf["incomes"].items()) + ")")
        L.append(f"Monthly expenses: {n(cf['expenses'])}. Existing EMIs: {n(t['monthly_emi'])}. Monthly surplus: {n(ratios.get('surplus', 0))}.")
    else:
        L.append("Monthly income and expenses: NOT PROVIDED (ask the user to add them in Settings → Cash flow).")
    L += ["", "== BALANCE SHEET ==", f"Net worth {n(t['net_worth'])} = assets {n(t['assets'])} − liabilities {n(t['liabilities'])}.",
          "By asset class: " + "; ".join(f"{c['label']} {n(c['value'])} ({c['value'] / t['assets'] * 100:.0f}%)"
                                         for c in sorted(s["by_class"], key=lambda c: -c["value"])) if t["assets"] else "No assets.",
          "By currency: " + "; ".join(f"{c['currency']} {n(c['value'])}" for c in s["by_currency"] if c["value"] > 0)]
    L += ["", "== STOCKS (market health is about the stock itself, not the user's buy price; score 0-100) =="]
    for r in sorted(stocks, key=lambda r: -r["value"])[:60]:
        h = (f"health {r['score']}/100 {r['label']}; " + "; ".join(r["why"])) if r["score"] is not None else "health: no market data yet"
        L.append(f"- {r['symbol']} [{r['market']}, {r['owner']}]: value {n(r['value'])}, {r['weight'] * 100:.1f}% of stocks, user's P&L {pc(r['pnl_pct'])}; {h}")
    if not stocks:
        L.append("(none)")
    L += ["", "== OTHER ASSETS =="]
    members = data.get("members", [])
    for a in data.get("assets", []):
        v, c, ccy = F.asset_value(a, fx)
        L.append(f"- {a.get('name')} [{F.ASSET_CLASSES.get(a.get('asset_class'), 'Other')}]: {n(v)} {ccy}" + (f", invested {n(c)}" if abs(v - c) > 1 else ""))
    L += ["", "== LOANS =="]
    for l in s["loans"]:
        L.append(f"- {l.get('name')} [{l['type_label']}]: outstanding {n(l['outstanding'])} {l.get('currency')}, {F.num(l.get('rate')):g}% p.a., "
                 f"EMI {n(l['emi'])}, {l['emis_left']} EMIs left, ends {l['end_date'] or 'n/a'}")
    if not s["loans"]:
        L.append("(none)")
    L += ["", "== GOALS =="]
    for g in s["goals"]:
        L.append(f"- {g.get('name')}: target {n(F.num(g.get('target')))} {g.get('currency')} by {g.get('target_date')}, "
                 f"{g['progress'] * 100:.0f}% funded, needs {n(g['required_monthly'])} {g.get('currency')}/month")
    if not s["goals"]:
        L.append("(none)")
    L += ["", "== AUTOMATED FINDINGS (computed by the app) =="] + [f"- [{f['level']}] {f['title']}. {f['detail']}" for f in fnd]
    if ask and _PREPAY.search(ask) and s["loans"] and not loan:
        surplus = ratios.get("surplus") if cf["set"] else None
        spare = max(ratios.get("liquid", 0) - 6 * (cf["expenses"] + t["monthly_emi"]), 0.0) if cf["set"] else 0.0
        L += ["", "== WAYS TO CLOSE EXISTING LOANS FASTER (computed by the app — use these numbers, do not recompute) =="]
        for l in s["loans"]:
            if not l["active"] or not l["emis_left"]:
                continue
            c = l.get("currency")
            mc = lambda x, c=c: _money(x, c)
            plan = prepay_plan(data, l["outstanding"], F.num(l.get("rate")), l["emis_left"], l["emi"], c,
                               F.convert(surplus, cur, c, fx) if surplus else None, F.convert(spare, cur, c, fx), mc)
            L.append(f"- {l.get('name')} ({c}), outstanding {mc(l['outstanding'])}, EMI {mc(l['emi'])}:")
            L += [f"  - {x}" for x in prepay_text(plan, c, F.num(l.get("rate")), cf["expected_return"], mc)]
        L.append("Recommend the best option for this household, explain the trade-off between lower EMI and earlier "
                 "closure, and keep at least six months of expenses as an emergency fund before any prepayment.")
    if loan:
        k = loan_check(data, loan)
        c = k["currency"]
        st = lambda d: (f"EMIs {n(d['emis'])}, EMI/income {pc(d['foir']).replace('+', '')}, surplus {n(d['surplus'])}, "
                        f"emergency cover {d['cover']:.1f} months") if d["foir"] is not None and d["cover"] is not None else f"EMIs {n(d['emis'])}"
        L += ["", f"== LOAN BEING CONSIDERED (amounts in {c}; computed by the app — use these numbers) ==",
              f"Amount {n(k['amount'])}, {k['rate']:g}% p.a., {k['tenure_months']} months, purpose: {k['purpose'] or 'not stated'}.",
              f"EMI {n(k['emi'])}; total interest {n(k['total_interest'])}; total payable {n(k['total_payable'])}.",
              f"Before: {st(k['before'])}.", f"After: {st(k['after'])}.",
              f"Rule-based verdict: {k['verdict']}. Concerns: {' '.join(k['bad'] + k['warn']) or 'none'} Positives: {' '.join(k['good']) or 'none'}",
              f"Own funds available: cash+deposits {n(k['liquid'])}, stocks+mutual funds {n(k['investments'])}. {k['alternative']}"]
        if k["price"]:
            L.append(f"Purchase price {n(k['price'])}: bank lends {n(k['amount'])}, down payment {n(k['down'])}, "
                     f"stamp duty/fees {n(k['costs'])}, cash needed upfront {n(k['upfront'])}.")
        if k["max_loan"] is not None:
            L.append(f"Largest loan that keeps EMIs within 40% of income at this rate and tenure: {n(k['max_loan'])}"
                     + (f" — roughly a {n(k['max_loan'] / (k['amount'] / k['price']))} purchase at the same loan-to-value." if k["price"] and k["amount"] else "."))
        alt = [(y, F.emi_amount(k["amount"], k["rate"], y * 12)) for y in (10, 15, 20, 25, 30) if y * 12 != k["tenure_months"]]
        L.append("EMI at other tenures: " + "; ".join(f"{y} yrs {n(e)} (total interest {n(e * y * 12 - k['amount'])})" for y, e in alt) + ".")
        L.append(f"If the rate rises 1%: EMI {n(k['emi_rate_up'])}.")
        L += ["Ways to close it faster:"] + [f"- {x}" for x in prepay_text(k["prepay"], c, k["rate"], k["expected_return"], lambda x: _money(x, c))]
        L.append("The user has ALREADY been shown the full calculation (formula, EMI, before/after table, warnings). Do not repeat "
                 "or recompute those numbers. Give: a one-line verdict (take it / take it with changes / don't), the two or three "
                 "reasons that decide it, the biggest risk, a concrete safer plan (price ceiling, bigger down payment, "
                 "tenure, building the emergency fund first), and which way of closing it faster suits them best "
                 "(lower EMI vs earlier closure, using maturing FDs) — using only the figures above.")
    rules = ("You are the private financial analyst inside Family Wealth, a personal finance app running on the user's own "
             "computer. Answer using ONLY the data below. Rules: quote the actual figures; never invent numbers, prices, "
             "news or company facts — you have no internet access, so say so if asked about news or fundamentals; if data "
             "needed for the answer is missing, say exactly what to add. Be direct and specific to this household: give a "
             "clear view, the two or three numbers that drive it, and concrete next steps. Keep answers short and use plain "
             "language. Stock 'health' reflects market performance versus the index, not the user's purchase price. "
             "When you give a recommendation, add one line that this is analysis, not regulated financial advice.")
    return rules + "\n\n" + "\n".join(L)
