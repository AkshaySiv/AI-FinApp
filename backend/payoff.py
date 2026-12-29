"""Loan payoff planning across the whole portfolio. The app does the arithmetic; the AI only explains it.

- Review: every asset and holding gets a verdict (use / consider / keep) against the costliest loan.
- Plan: money judged usable is pointed at the loans, highest rate first, month by month.
- Safety: the emergency fund, goal money and locked retirement savings are never used.
"""
from __future__ import annotations

import math
from datetime import date

from . import finance as F
from . import insights as INS

EMERGENCY_MONTHS = 6
SAFE_DEFAULT = {"INR": 7.0, "AED": 4.0, "USD": 4.5}  # what safe money earns when no deposit says otherwise
EXPECTED = {"cash": 3.0, "mutual_fund": 11.0, "stocks_in": 11.0, "stocks_us": 10.0, "stocks_uae": 9.0,
            "real_estate": 6.0, "retirement": 8.0, "insurance": 5.0, "vehicle": -15.0}  # long-run yearly return, %
LAG_PTS = 0.10  # a stock trailing its index by more than this over a year is a candidate to sell
MAX_MONTHS = 600
DEFAULT_OPTS = {"deposits": True, "cash": True, "stocks": True, "snowball": True, "yearly": False, "extra": None, "mode": "tenure"}


def _nice(x: float) -> float:
    """Round down to two significant figures, so a suggested amount reads like one a person would pick."""
    if x <= 0:
        return 0.0
    p = 10 ** (math.floor(math.log10(x)) - 1)
    return math.floor(x / p) * p


def _month_start(today: date, m: int) -> date:
    return F.add_months(date(today.year, today.month, 1), m)


# ================================================================ inputs
def _loans(data: dict, s: dict, who: str) -> list[dict]:
    """Active loans for `who`: a member gets their own loans plus their equal share of joint ones."""
    fx, members = data.get("fx") or F.DEFAULT_FX, data.get("members", [])
    deposits = [a for a in data.get("assets", []) if a.get("asset_class") in ("fixed_deposit", "bonds") and a.get("method") == "accrual"]
    out = []
    for l in s["loans"]:
        if not l["active"]:
            continue
        ccy, sh = l.get("currency", "AED"), F.share_for(l.get("owner", "joint"), members, who)
        safe = max([F.num(a.get("rate")) for a in deposits if a.get("currency") == ccy] + [SAFE_DEFAULT.get(ccy, 4.0)])
        out.append({"id": l["id"], "name": l.get("name") or "Loan", "lender": l.get("lender") or "", "ccy": ccy,
                    "rate": F.num(l.get("rate")), "bal": l["outstanding"] * sh, "emi": l["emi"] * sh, "left": l["emis_left"], "share": sh,
                    "safe": safe, "target": F.num(l.get("rate")) > safe, "type": l.get("loan_type"),
                    "rate_type": l.get("rate_type") or "", "charge": l.get("prepay_charge_pct"), "fx": fx})
    return out


def _cashflow(data: dict, cur: str, who: str) -> dict:
    """Household cash flow, or one member's: their own income and an equal share of household expenses."""
    cf = INS.cashflow(data, cur)
    members = data.get("members", [])
    if who == "family" or not members:
        return cf
    fx, raw = data.get("fx") or F.DEFAULT_FX, (data.get("cashflow") or {}).get("incomes") or {}
    inc = raw.get(who) or {}
    income = F.convert(F.num(inc.get("amount")), inc.get("currency") or cur, cur, fx)
    return {**cf, "income": income, "set": cf["set"] and income > 0, "expenses": cf["expenses"] / len(members)}


def _household(data: dict, cur: str, who: str) -> dict:
    s = F.summarize({**data, "snapshots": []}, cur, who)
    cf = _cashflow(data, cur, who)
    t, members = s["totals"], data.get("members", [])
    outgo = cf["expenses"] + t["monthly_emi"]
    goals_need = sum(g["required_monthly_conv"] * F.share_for(g.get("owner", "joint"), members, who) for g in s["goals"])
    surplus = cf["income"] - outgo if cf["set"] else None
    cash = sum(c["value"] for c in s["by_class"] if c["key"] == "cash")
    liquid = cash + sum(c["value"] for c in s["by_class"] if c["key"] == "fixed_deposit")
    return {"s": s, "cf": cf, "t": t, "outgo": outgo, "goals_need": goals_need, "surplus": surplus,
            "spare_monthly": (surplus - goals_need) if surplus is not None else None,
            "cash": cash, "liquid": liquid, "need": EMERGENCY_MONTHS * outgo}


# ================================================================ review
def review(data: dict, cur: str, H: dict, loans: list[dict], who: str = "family") -> dict:
    """A verdict for everything `who` owns (joint items at their share), and the money that can go to the loans."""
    fx, today, members = data.get("fx") or F.DEFAULT_FX, date.today(), data.get("members", [])
    share = lambda o: F.share_for(o or "joint", members, who)
    goals = {g["id"]: g.get("name") or "a goal" for g in data.get("goals", [])}
    targets = sorted([l for l in loans if l["target"]], key=lambda l: -l["rate"])
    top = targets[0] if targets else None
    top_rate = top["rate"] if top else None
    horizon = max([l["left"] for l in targets] + [0])
    items, sources = [], []
    C = lambda v, ccy: F.convert(v, ccy, cur, fx)
    add = lambda name, cls, owner, value, ret, verdict, label, reason: items.append(
        {"name": name, "cls": cls, "owner": owner, "value": value, "ret": ret, "verdict": verdict, "label": label, "reason": reason})
    names = {m["id"]: m["name"] for m in data.get("members", [])}
    own = lambda o: names.get(o, "Joint")
    total_assets = H["t"]["assets"] or 1

    # cash: anything above the emergency fund is spare
    cash_items = [a for a in data.get("assets", []) if a.get("asset_class") == "cash" and share(a.get("owner"))]
    spare_cash = max(H["cash"] - H["need"], 0.0) if H["cf"]["set"] else 0.0
    if cash_items:
        if spare_cash > 1 and top:
            add(f"Cash and bank ({len(cash_items)})", "Cash", "Family" if who == "family" else own(who), H["cash"], 3.0, "use", "Use part",
                f"Keep {EMERGENCY_MONTHS} months of costs ({F.num(H['need']):,.0f} {cur}); the {spare_cash:,.0f} above that earns less than your loans cost.")
            sources.append({"key": "cash", "label": "Cash above your emergency fund", "amount": spare_cash, "month": 1,
                            "note": f"{spare_cash:,.0f} {cur} above {EMERGENCY_MONTHS} months of costs"})
        else:
            add(f"Cash and bank ({len(cash_items)})", "Cash", "Family" if who == "family" else own(who), H["cash"], 3.0, "keep", "Keep",
                f"Your emergency fund. Keep {EMERGENCY_MONTHS} months of costs in cash; money prepaid into a loan can't come back out."
                if H["cf"]["set"] else "Kept as your emergency fund. Add income and expenses in Settings to size it.")

    stocks = {r["id"]: r for r in INS.stock_health(data, cur, who)}
    for a in data.get("assets", []):
        cls, sh = a.get("asset_class", "other"), share(a.get("owner"))
        if cls == "cash" or not sh:
            continue
        v, _, ccy = F.asset_value(a, fx)
        v *= sh
        val, name, owner = C(v, ccy), a.get("name") or "Asset", own(a.get("owner"))
        label = F.ASSET_CLASSES.get(cls, "Other")
        rate = F.num(a.get("rate")) if a.get("method") == "accrual" else None
        ret = rate if rate is not None else EXPECTED.get(cls)
        if a.get("goal_id"):
            add(name, label, owner, val, ret, "keep", "Keep", f"Earmarked for {goals.get(a['goal_id'], 'a goal')}. Using it would set that goal back.")
        elif cls == "retirement" or a.get("method") == "nps":
            add(name, label, owner, val, ret, "keep", "Keep", "Locked retirement savings with tax benefits.")
        elif cls in ("fixed_deposit", "bonds") and a.get("method") == "accrual":
            mat = F.parse_date(a.get("maturity_date"))
            if not top:
                add(name, label, owner, val, ret, "keep", "Keep", "No loan costs more than this earns.")
            elif not mat or mat <= today:
                add(name, label, owner, val, ret, "keep", "Keep", "No maturity date set. Add one to plan with it.")
            elif rate is not None and rate >= top_rate:
                add(name, label, owner, val, ret, "keep", "Keep", f"Earns {rate:g}%, at least as much as your costliest loan ({top_rate:g}%).")
            else:
                month = max(F.months_between(today, mat), 1)
                if month > horizon:
                    add(name, label, owner, val, ret, "keep", "Keep", f"Matures {mat:%b %Y}, after your loans are due to end.")
                    continue
                mv, _, mccy = F.asset_value(a, fx, today=mat)
                mv *= sh
                amt = C(mv, mccy)
                add(name, label, owner, val, ret, "use", "Use at maturity",
                    f"Matures {mat:%d %b %Y} at about {mv:,.0f} {mccy}. Earns {rate:g}%, less than the {top_rate:g}% {top['name']} costs.")
                sources.append({"key": "deposits", "label": name, "amount": amt, "month": month, "date": mat.isoformat(),
                                "native": mv, "ccy": mccy, "rate": rate, "now": val})
        elif cls == "gold":
            add(name, label, owner, val, None, "keep", "Keep", f"A hedge against shocks, {val / total_assets * 100:.1f}% of your assets.")
        elif cls == "crypto":
            add(name, label, owner, val, None, "keep", "Your call", "Too volatile to plan around. Selling it is a personal choice.")
        elif cls == "real_estate":
            add(name, label, owner, val, ret, "keep", "Keep", "Property. Not a source of cash for prepaying.")
        elif cls == "vehicle":
            add(name, label, owner, val, ret, "keep", "Keep", "In use, and loses value every year.")
        elif cls == "insurance":
            add(name, label, owner, val, ret, "keep", "Keep", "Surrendering a policy early usually loses money.")
        elif ret is not None:
            add(name, label, owner, val, ret, "keep", "Keep", f"Expected to earn about {ret:g}% a year over 5+ years"
                + (f", more than the {top_rate:g}% loan costs." if top_rate and ret >= top_rate else "; long-term investments usually stay invested."))
        else:
            add(name, label, owner, val, None, "keep", "Keep", "Not checked. Ask the AI if it can be sold.")

    lagging = []
    for h in data.get("holdings", []):
        sh = share(h.get("owner"))
        if not sh:
            continue
        v, _, ccy = F.item_value_native("holding", h, fx)
        v *= sh
        val, mk = C(v, ccy), h.get("market", "US")
        label, name, owner = F.MARKETS.get(mk, F.MARKETS["US"])["label"].rstrip("s"), h.get("name") or h.get("symbol"), own(h.get("owner"))
        ret = EXPECTED.get(F.MARKETS.get(mk, F.MARKETS["US"])["cls"])
        r = stocks.get(h["id"]) or {}
        ex = r.get("excess_1y")
        if h.get("goal_id"):
            add(name, label, owner, val, ret, "keep", "Keep", f"Earmarked for {goals.get(h['goal_id'], 'a goal')}.")
        elif top and r.get("label") in ("Weak", "Poor") and ex is not None and ex < -LAG_PTS:
            add(name, label, owner, val, ret, "consider", "Consider selling",
                f"Trailed the {r.get('bench') or 'index'} by {abs(ex) * 100:.0f} points over a year. Prepaying earns a sure {top_rate:g}% instead. Check capital-gains tax first.")
            lagging.append({"name": h.get("symbol") or name, "value": val})
        else:
            add(name, label, owner, val, ret, "keep", "Keep", f"Expected to earn about {ret:g}% a year over 5+ years"
                + (f", more than the {top_rate:g}% loan costs." if top_rate and ret is not None and ret >= top_rate else "."))
    if lagging:
        sources.append({"key": "stocks", "label": "Sell " + ", ".join(x["name"] for x in lagging[:4]) + (" and others" if len(lagging) > 4 else ""),
                        "amount": sum(x["value"] for x in lagging), "month": 1, "names": [x["name"] for x in lagging]})

    order = {"use": 0, "consider": 1, "keep": 2}
    items.sort(key=lambda i: (order[i["verdict"]], -i["value"]))
    return {"items": items, "sources": sources, "spare_cash": spare_cash, "top": top}


# ================================================================ simulation
def simulate(loans: list[dict], cur: str, fx: dict, opts: dict, sources: list[dict], extra: float) -> dict:
    """Month by month across every loan. Spare money goes to the highest-rate loan worth paying down."""
    st = [{**l, "b": l["bal"], "e": l["emi"], "end": None, "interest": 0.0} for l in loans]
    lumps: dict[int, float] = {}
    for src in sources:
        if opts.get(src["key"]):
            lumps[src["month"]] = lumps.get(src["month"], 0.0) + src["amount"]
    today, freed, path, m = date.today(), 0.0, [sum(F.convert(l["b"], l["ccy"], cur, fx) for l in st)], 0
    targets = sorted([l for l in st if l["target"]], key=lambda l: -l["rate"])
    while m < MAX_MONTHS and any(l["b"] > 0.5 for l in st):
        m += 1
        for l in st:
            if l["b"] <= 0.5:
                continue
            i = l["b"] * l["rate"] / 1200
            l["interest"] += F.convert(i, l["ccy"], cur, fx)
            l["b"] = max(l["b"] + i - l["e"], 0.0)
            if l["b"] <= 0.5 and l["end"] is None:
                l["end"] = m
                if opts.get("snowball"):
                    freed += F.convert(l["e"], l["ccy"], cur, fx)
        live = [l for l in targets if l["b"] > 0.5]
        pool = (extra + (freed if live else 0.0) + lumps.get(m, 0.0)) if live else 0.0
        if live and opts.get("yearly") and _month_start(today, m).month == 12:
            pool += F.convert(live[0]["emi"], live[0]["ccy"], cur, fx)
        for l in live:
            if pool <= 0:
                break
            amt = min(F.convert(pool, cur, l["ccy"], fx), l["b"])
            l["b"] -= amt
            pool -= F.convert(amt, l["ccy"], cur, fx)
            if l["b"] <= 0.5:
                l["b"], l["end"] = 0.0, m
                if opts.get("snowball"):
                    freed += F.convert(l["e"], l["ccy"], cur, fx)
            elif opts.get("mode") == "emi" and lumps.get(m) and l["left"] > m:
                l["e"] = F.emi_amount(l["b"], l["rate"], l["left"] - m)
        path.append(sum(F.convert(l["b"], l["ccy"], cur, fx) for l in st))
    done = all(l["b"] <= 0.5 for l in st)
    return {"months": m if done else None, "interest": sum(l["interest"] for l in st), "path": path,
            "loans": {l["id"]: {"end": l["end"], "emi": l["e"], "interest": l["interest"]} for l in st}}


# ================================================================ the plan
def plan(data: dict, cur: str, opts: dict | None = None, who: str = "family") -> dict:
    fx, today = data.get("fx") or F.DEFAULT_FX, date.today()
    if who != "family" and not any(m["id"] == who for m in data.get("members", [])):
        who = "family"
    H = _household(data, cur, who)
    loans = _loans(data, H["s"], who)
    R = review(data, cur, H, loans, who)
    spare_m = H["spare_monthly"]
    ai_extra = _nice(spare_m * 0.25) if spare_m and spare_m > 0 and R["top"] else 0.0
    ai = {**DEFAULT_OPTS, "extra": ai_extra}
    o = {**ai, **{k: v for k, v in (opts or {}).items() if k in DEFAULT_OPTS and v is not None}}
    o["extra"] = max(F.num(o["extra"]), 0.0)
    if o["mode"] not in ("tenure", "emi"):
        o["mode"] = "tenure"
    none = {k: False for k in ("deposits", "cash", "stocks", "snowball", "yearly")}
    run = lambda p: simulate(loans, cur, fx, p, R["sources"], p["extra"])
    base, mine = run({**none, "extra": 0.0, "mode": "tenure"}), run(o)
    when = lambda m: _month_start(today, m).isoformat() if m else None

    strategies = [("Pay EMIs only", {**none, "extra": 0.0, "mode": "tenure"}),
                  ("One extra EMI a year", {**none, "yearly": True, "extra": 0.0, "mode": "tenure"})]
    if any(s["key"] == "deposits" for s in R["sources"]):
        strategies.append(("Use deposits as they mature", {**none, "deposits": True, "extra": 0.0, "mode": "tenure"}))
    if ai_extra:
        strategies.append((f"Add {ai_extra:,.0f} {cur} a month", {**none, "extra": ai_extra, "mode": "tenure"}))
    strategies.append(("AI plan", ai))
    strat = []
    for label, p in strategies:
        r = base if label == "Pay EMIs only" else mine if p == o else run(p)
        strat.append({"label": label, "opts": p, "interest": r["interest"], "saved": base["interest"] - r["interest"],
                      "debt_free": when(r["months"]), "ai": label == "AI plan"})

    # what using deposits and cash does to the emergency fund
    used_dep_now = sum(s["now"] for s in R["sources"] if s["key"] == "deposits") if o["deposits"] else 0.0
    liquid_after = H["liquid"] - used_dep_now - (R["spare_cash"] if o["cash"] else 0.0)
    spare_after = (spare_m - o["extra"]) if spare_m is not None else None
    cover_now = H["liquid"] / H["outgo"] if H["outgo"] else None
    cover_after = liquid_after / H["outgo"] if H["outgo"] else None
    refill = math.ceil(max(H["need"] - liquid_after, 0) / spare_after) if spare_after and spare_after > 0 and cover_after is not None and cover_after < EMERGENCY_MONTHS else 0

    steps = []
    srcs = [s for s in R["sources"] if o.get(s["key"])]
    for s in sorted(srcs, key=lambda s: s["month"]):
        if s["key"] == "stocks":
            steps.append({"date": when(1), "kind": "act", "title": s["label"], "text": f"Prepay about {s['amount']:,.0f} {cur}. They trail their index. Check capital-gains tax first."})
        elif s["key"] == "cash":
            steps.append({"date": when(1), "kind": "act", "title": "Prepay spare cash", "text": f"About {s['amount']:,.0f} {cur} above your {EMERGENCY_MONTHS}-month emergency fund."})
        else:
            steps.append({"date": s["date"], "kind": "act", "title": f"Prepay from {s['label']}",
                          "text": f"About {s['native']:,.0f} {s['ccy']} at maturity. " + ("Ask the lender to lower the EMI." if o["mode"] == "emi" else "Ask the lender to keep the EMI and shorten the loan.")})
    if o["extra"]:
        steps.append({"date": when(1), "kind": "act", "title": f"Add {o['extra']:,.0f} {cur} a month",
                      "text": "Set a standing instruction for part-prepayment on " + (R["top"]["name"] if R["top"] else "the loan") + "."})
    if refill:
        used = [s for s in srcs if s["key"] in ("deposits", "cash")]
        steps.append({"date": max((s.get("date") or when(s["month"]) for s in used), default=when(1)), "kind": "warn", "title": "Refill the emergency fund",
                      "text": f"{refill} month{'s' if refill > 1 else ''} of surplus brings cover back to {EMERGENCY_MONTHS} months."})
    for l in sorted(loans, key=lambda l: mine["loans"][l["id"]]["end"] or MAX_MONTHS):
        e = mine["loans"][l["id"]]["end"]
        if e and (mine["months"] is None or e < mine["months"]):
            steps.append({"date": when(e), "kind": "done", "title": f"{l['name']} closes",
                          "text": f"Its {l['emi']:,.0f} {l['ccy']} EMI moves to the next loan." if o["snowball"] else "Collect the closure letter from the lender."})
    if o["yearly"] and R["top"]:
        steps.append({"date": next(when(m) for m in range(1, 13) if _month_start(today, m).month == 12), "kind": "act", "title": "Each December, pay one extra EMI", "text": f"{R['top']['emi']:,.0f} {R['top']['ccy']} on {R['top']['name']}."})
    if mine["months"]:
        steps.append({"date": when(mine["months"]), "kind": "done", "title": "Debt-free",
                      "text": f"Total interest {mine['interest']:,.0f} {cur} instead of {base['interest']:,.0f} {cur}."})
    steps.sort(key=lambda x: (x["date"] or "9999", {"act": 0, "warn": 1, "done": 2}[x["kind"]]))

    tips = []
    if R["top"]:
        t = R["top"]
        cut = simulate([{**t, "rate": max(t["rate"] - 0.5, 0)}], cur, fx, {}, [], 0.0)
        one = simulate([t], cur, fx, {}, [], 0.0)
        tips.append({"icon": "%", "title": f"Ask {t['lender'] or 'your lender'} for a lower rate",
                     "text": f"If {t['name']} drops to {t['rate'] - 0.5:g}% with the same EMI, you save about {one['interest'] - cut['interest']:,.0f} {cur}"
                             + (" more. Floating-rate loans can often be repriced for a small fee; if not, compare a balance transfer." if t["rate_type"] != "fixed" else ".")})
    for l in loans:
        if not l["target"]:
            ch = F.num(l["charge"])
            tips.append({"icon": "✓", "title": f"Don't prepay {l['name']}",
                         "text": f"At {l['rate']:g}% it costs less than safe money earns ({l['safe']:g}%)" + (f", and early settlement costs {ch:g}%." if ch else ".")})
    if R["top"]:
        tips.append({"icon": "◷", "title": "Prepay just after an EMI date", "text": "Interest runs on the daily balance, so early in the month saves a little more."})
    if any(l["ccy"] == "INR" and l["type"] == "home" for l in loans):
        tips.append({"icon": "₹", "title": "Check Section 24(b) first", "text": "If you claim home-loan interest against Indian income, the loan's real cost is lower than its rate."})
    if not H["cf"]["set"]:
        tips.insert(0, {"icon": "!", "title": "Add income and expenses", "text": "Settings → Cash flow. The plan needs them to size your surplus and emergency fund."})

    t, nxt = H["t"], (H["s"]["upcoming_emis"] or [None])[0]
    foir = t["monthly_emi"] / H["cf"]["income"] if H["cf"]["set"] and H["cf"]["income"] else None
    health = []
    if foir is not None:
        health.append({"title": "EMI burden", "text": f"{foir * 100:.1f}% of income; lenders worry above 40%",
                       "level": "good" if foir <= 0.3 else "warn" if foir <= 0.4 else "bad"})
    if t["assets"]:
        health.append({"title": "Debt to assets", "text": f"{t['debt_ratio'] * 100:.1f}%; under 30% is comfortable",
                       "level": "good" if t["debt_ratio"] <= 0.3 else "warn" if t["debt_ratio"] <= 0.5 else "bad"})
    if cover_now is not None and H["cf"]["set"]:
        health.append({"title": "Emergency cover", "text": f"{cover_now:.1f} months of costs in cash and deposits",
                       "level": "good" if cover_now >= EMERGENCY_MONTHS else "warn" if cover_now >= 3 else "bad"})
    if R["top"]:
        health.append({"title": "Costliest debt", "text": f"{R['top']['name']} at {R['top']['rate']:g}%, above what safe money earns ({R['top']['safe']:g}%)", "level": "act"})
    elif loans:
        health.append({"title": "Costliest debt", "text": "Every loan costs less than safe money earns", "level": "good"})
    if nxt:
        health.append({"title": "Next EMI", "text": f"{nxt['name']} · {nxt['emi']:,.0f} {nxt['currency']} on {F.parse_date(nxt['date']):%d %b}",
                       "level": "bad" if nxt.get("overdue") else "ok"})

    return {
        "currency": cur, "who": who, "opts": o, "ai_opts": ai, "cashflow_set": H["cf"]["set"],
        "loans": [{**{k: l[k] for k in ("id", "name", "ccy", "rate", "bal", "emi", "left", "safe", "target", "rate_type", "charge", "share")},
                   "base_end": when(base["loans"][l["id"]]["end"]), "plan_end": when(mine["loans"][l["id"]]["end"]),
                   "interest_left": base["loans"][l["id"]]["interest"], "plan_emi": mine["loans"][l["id"]]["emi"]} for l in loans],
        "totals": {"outstanding": t["liabilities"], "monthly_emi": t["monthly_emi"], "foir": foir, "debt_ratio": t["debt_ratio"]},
        "base": {"interest": base["interest"], "debt_free": when(base["months"]), "months": base["months"], "path": base["path"]},
        "plan": {"interest": mine["interest"], "debt_free": when(mine["months"]), "months": mine["months"], "path": mine["path"],
                 "saved": base["interest"] - mine["interest"]},
        "review": R["items"], "sources": R["sources"],
        "surplus": {"monthly": H["surplus"], "goals_need": H["goals_need"], "spare": spare_m, "after": spare_after},
        "safety": {"cover_now": cover_now, "cover_after": cover_after, "refill_months": refill, "goals_ok": spare_after is None or spare_after >= 0,
                   "protected": sum(1 for i in R["items"] if i["verdict"] == "keep")},
        "steps": steps, "tips": tips, "health": health, "strategies": strat,
    }


def context_lines(data: dict, cur: str) -> list[str]:
    """The plan in plain lines for the AI. Numbers come from here; the model must not recompute them."""
    p = plan(data, cur)
    if not p["loans"]:
        return []
    n, fx = (lambda x: f"{x:,.0f}"), data.get("fx") or F.DEFAULT_FX
    both = lambda x, ccy: f"{n(x)} {ccy}" + (f" (= {n(F.convert(x, ccy, cur, fx))} {cur})" if ccy != cur else "")
    L = ["", f"== LOAN PAYOFF PLAN ACROSS THE WHOLE PORTFOLIO (computed by the app, amounts in {cur} — use these numbers, do not recompute) =="]
    for l in p["loans"]:
        L.append(f"- {l['name']}: {l['rate']:g}% ({l['rate_type'] or 'rate type not set'}), balance {both(l['bal'], l['ccy'])}, EMI {both(l['emi'], l['ccy'])}, "
                 f"ends {l['base_end'] or 'n/a'} if only EMIs are paid; " + ("worth paying down (costs more than safe money earns)" if l["target"] else
                 f"leave it (costs less than the {l['safe']:g}% safe money earns)"))
    L.append(f"Paying only EMIs: debt-free {p['base']['debt_free'] or 'never'}, total interest {n(p['base']['interest'])}.")
    L.append(f"AI plan: debt-free {p['plan']['debt_free'] or 'never'}, total interest {n(p['plan']['interest'])}, saves {n(p['plan']['saved'])}.")
    L.append("Money the plan uses:")
    L += [f"- {s['label']}: about {n(s['amount'])}" + (f" on {s['date']}" if s.get("date") else " now") for s in p["sources"]] or ["- none found"]
    if p["opts"]["extra"]:
        L.append(f"- {n(p['opts']['extra'])} a month from the surplus (surplus {n(p['surplus']['monthly'] or 0)}, goals need {n(p['surplus']['goals_need'])}).")
    L.append("Review of everything owned (verdict: reason):")
    L += [f"- {i['name']} [{i['cls']}], {n(i['value'])}: {i['label']}. {i['reason']}" for i in p["review"][:40]]
    L.append("Steps: " + " | ".join(f"{s['date'] or 'ongoing'}: {s['title']}" for s in p["steps"]))
    sf = p["safety"]
    if sf["cover_now"] is not None:
        L.append(f"Emergency cover {sf['cover_now']:.1f} months now, {sf['cover_after']:.1f} after the plan; refill takes {sf['refill_months']} month(s).")
    L.append(f"Every amount above is already converted where needed; compare amounts only in {cur} and never convert currencies yourself.")
    L.append("When asked about loans: explain this plan, why each item is used or kept, and the trade-off between a shorter loan and a lower EMI. "
             "Never suggest using goal money, retirement savings or the emergency fund.")
    return L
