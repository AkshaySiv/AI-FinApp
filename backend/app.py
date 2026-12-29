"""Family Wealth — local-only personal finance server.

Binds to 127.0.0.1 only. All data is kept in an AES-256-GCM encrypted vault.
"""
from __future__ import annotations

import base64
import csv
import hmac
import io
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import finance as F
from . import pricing as P
from . import brokers as B
from . import insights as INS
from . import payoff as PO
from . import ai as AI
from . import statements as ST
from fastapi.responses import StreamingResponse
from fastapi.responses import RedirectResponse
from .vault import Vault, VaultError

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
DATA_DIR = Path(os.environ.get("FW_DATA_DIR", Path.home() / "Library" / "Application Support" / "FamilyWealth"))
PORT = int(os.environ.get("FW_PORT", "8765"))

vault = Vault(DATA_DIR)
SESSION = {"token": None, "last": 0.0}
STATE = {"rev": 0, "last_refresh": 0.0, "refreshing": False, "pending": False, "last_broker_sync": 0.0}
LOGIN_STATES: dict = {}   # connection id -> (nonce, expires_at) for the OAuth round trip
SYNC_LOCK = threading.Lock()
HEALTH = {"running": False, "last": 0.0, "error": None, "total": 0, "done": 0}
HEALTH_LOCK = threading.Lock()
REFRESH_LOCK = threading.Lock()
FAILED = {"count": 0, "until": 0.0}

app = FastAPI(title="Family Wealth", docs_url=None, redoc_url=None, openapi_url=None)

# ---------------------------------------------------------------- schemas
S, N, I = "str", "num", "int"
SCHEMAS = {
    "members": {"name": S, "color": S, "dob": S},
    "assets": {"name": S, "asset_class": S, "owner": S, "currency": S, "value": N, "invested": N,
               "institution": S, "goal_id": S, "notes": S, "as_of": S,
               "method": S, "units": N, "symbol": S, "purity": N, "premium_pct": N,
               "principal": N, "rate": N, "start_date": S, "maturity_date": S, "compounding": I,
               "payout": S, "tenure_y": I, "tenure_m": I,
               "base_value": N, "base_date": S, "growth_pct": N,
               "contrib_amount": N, "contrib_day": I, "contrib_autopay": I},
    "holdings": {"market": S, "exchange": S, "symbol": S, "name": S, "qty": N, "avg_cost": N, "price": N,
                 "currency": S, "owner": S, "sector": S, "quote_symbol": S, "goal_id": S, "notes": S},
    "loans": {"name": S, "loan_type": S, "lender": S, "owner": S, "currency": S, "principal": N, "rate": N,
              "tenure_months": I, "start_date": S, "emi_override": N, "outstanding_override": N,
              "prepaid": N, "emi_autopay": I, "rate_type": S, "prepay_charge_pct": N, "notes": S},
    "goals": {"name": S, "owner": S, "currency": S, "target": N, "target_date": S, "current_saved": N,
              "expected_return": N, "priority": S, "notes": S},
    "transactions": {"date": S, "description": S, "amount": N, "direction": S, "category": S, "currency": S,
                     "owner": S, "account": S, "notes": S},
    "bills": {"name": S, "category": S, "amount": N, "currency": S, "owner": S, "due_date": S, "repeat": S,
              "remind_days": I, "autopay": I, "notes": S},
}


def clean(coll: str, payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise HTTPException(400, "Expected a JSON object")
    out = {}
    for k, t in SCHEMAS[coll].items():
        if k not in payload:
            continue
        v = payload[k]
        if v is None or v == "":
            out[k] = None if t != S else ""
            continue
        if t == S:
            out[k] = str(v)[:500]
        elif t == N:
            try:
                out[k] = float(v)
            except (TypeError, ValueError):
                raise HTTPException(400, f"{k} must be a number")
        elif t == I:
            try:
                out[k] = int(float(v))
            except (TypeError, ValueError):
                raise HTTPException(400, f"{k} must be a whole number")
    if "currency" in out and out["currency"] and out["currency"] not in F.CURRENCIES:
        raise HTTPException(400, "currency must be AED, INR or USD")
    if coll == "members" and out.get("color") and not re.fullmatch(r"#[0-9a-fA-F]{6}", out["color"]):
        out["color"] = "#7aa7ff"  # the colour is rendered into a style attribute, so only a plain hex value is kept
    if coll == "holdings" and out.get("symbol"):
        out["symbol"] = out["symbol"].strip().upper()
    if coll == "assets" and out.get("asset_class") == "crypto" and out.get("method") == "market" and out.get("symbol"):
        sym = out["symbol"].strip().upper()
        out["symbol"] = sym if "-" in sym else f"{sym}-USD"  # bare "BTC" on Yahoo is an ETF, not Bitcoin
    if coll == "members" and out.get("dob") and not F.parse_date(out["dob"]):
        out["dob"] = ""
    if coll == "assets":
        if out.get("asset_class") == "nps":
            out["asset_class"] = "retirement"  # NPS is valued its own way but belongs with EPF / PPF
        if out.get("contrib_day") is not None:
            out["contrib_day"] = min(max(out["contrib_day"], 1), 28)  # every month has these days
    if coll == "assets" and "payout" in out and out["payout"] not in F.PAYOUTS:
        out["payout"] = ""  # anything unknown means interest stays in the deposit until maturity
    if coll == "loans" and "rate_type" in out and out["rate_type"] not in ("floating", "fixed"):
        out["rate_type"] = ""
    if coll == "transactions":
        if "direction" in out and out["direction"] not in ("in", "out"):
            out["direction"] = "out"
        if out.get("category") and out["category"] not in ST.CATEGORIES:
            out["category"] = "other"
        if out.get("amount") is not None:
            out["amount"] = abs(out["amount"])
    if coll == "bills":
        if "repeat" in out and out["repeat"] not in F.PAYOUTS:
            out["repeat"] = ""  # one-off
        if "category" in out and out["category"] not in F.BILL_CATEGORIES:
            out["category"] = "other"
    if coll == "holdings" and "price" in out and not out["price"]:
        out.pop("price")  # an empty price box must never wipe a fetched price
    return out


def new_data(member_names: list[str]) -> dict:
    palette = ["#7aa7ff", "#a78bfa", "#5b9dff", "#f5b94a"]
    members = [{"id": uuid.uuid4().hex[:8], "name": n.strip(), "color": palette[i % 4]}
               for i, n in enumerate(member_names) if n and n.strip()]
    if not members:
        members = [{"id": uuid.uuid4().hex[:8], "name": "Me", "color": palette[0]}]
    return {"version": 1, "created": datetime.now().isoformat(timespec="seconds"),
            "settings": {"base_currency": "AED", "auto_lock_minutes": 10, "auto_refresh_minutes": 15, "broker_sync_minutes": 30},
            "fx": dict(F.DEFAULT_FX), "fx_updated": None,
            "members": members, "assets": [], "holdings": [], "loans": [], "goals": [], "snapshots": [],
            "connections": []}


def persist() -> None:
    d = vault.data
    snap = F.snapshot(d)
    d["snapshots"] = [s for s in d.get("snapshots", []) if s["date"] != snap["date"]] + [snap]
    d["snapshots"] = sorted(d["snapshots"], key=lambda s: s["date"])[-2000:]
    vault.save()
    STATE["rev"] += 1


# ---------------------------------------------------------------- automatic pricing
def run_refresh(market: str | None = None) -> dict:
    """Fetch live prices / NAVs / FX and apply them. Network calls happen outside the vault lock."""
    if not REFRESH_LOCK.acquire(blocking=False):
        STATE["pending"] = True  # run again as soon as the current refresh finishes
        return {"busy": True}
    STATE["pending"] = False
    STATE["refreshing"] = True
    try:
        with vault.lock:
            if not vault.unlocked:
                return {"locked": True}
            skip = broker_priced_sources()
            jobs = P.collect(vault.data, market, skip)
        res = P.fetch(jobs, with_fx=market is None)
        with vault.lock:
            if not vault.unlocked:
                return {"locked": True}
            stats = P.apply(vault.data, res, skip)
            persist()
        STATE["last_refresh"] = time.time()
        if skip and market in (None, "IN"):  # broker-synced stocks get fresh prices from the broker itself
            synced = sync_all(auto=True)
            STATE["last_broker_sync"] = time.time()
            stats = {**stats, "broker": [{k: r.get(k) for k in ("ok", "stocks", "funds", "error")} for r in synced]}
            with vault.lock:
                if vault.unlocked and broker_priced_sources() != skip:
                    STATE["pending"] = True  # a broker session just ended: price its holdings from market data right away
        return stats
    finally:
        STATE["refreshing"] = False
        REFRESH_LOCK.release()
        if STATE.get("pending"):
            refresh_soon()


def refresh_soon():
    threading.Thread(target=run_refresh, daemon=True).start()


# ---------------------------------------------------------------- broker sync
CONN_FIELDS = {"broker": S, "label": S, "owner": S, "api_key": S, "api_secret": S, "pin": S, "auto_sync": S}
SECRET_FIELDS = ("api_secret", "pin", "access_token", "refresh_token")


def public_conn(c: dict) -> dict:
    out = {k: v for k, v in c.items() if k not in SECRET_FIELDS}
    out["api_key"] = (c.get("api_key") or "")[:4] + "…" if c.get("api_key") else ""
    out["api_key_full"] = c.get("api_key") or ""  # app id / api key is not a secret; secret & tokens are
    out["has_secret"] = bool(c.get("api_secret"))
    out["has_pin"] = bool(c.get("pin"))
    out["logged_in"] = bool(c.get("access_token"))
    out["redirect_uri"] = B.redirect_uri(c.get("broker", "zerodha"), PORT)
    return out


def _conn(cid: str) -> dict:
    c = next((x for x in vault.data.setdefault("connections", []) if x["id"] == cid), None)
    if not c:
        raise HTTPException(404, "connection not found")
    return c


def broker_priced_sources() -> set:
    """Connections whose session is live — their holdings are priced by the broker, not Yahoo."""
    return {c["id"] for c in vault.data.get("connections", []) if c.get("access_token") and c.get("status") == "ok"}


def sync_connection(cid: str) -> dict:
    """Fetch from the broker outside the vault lock, then apply under it."""
    with vault.lock:
        if not vault.unlocked:
            return {"ok": False, "error": "locked"}
        conn = dict(_conn(cid))
    now = datetime.now().isoformat(timespec="minutes")
    upd: dict = {}
    try:
        if conn["broker"] == "zerodha":
            fetched = B.kite_fetch(conn)
        else:
            fetched, tok = B.fyers_fetch(conn)
            upd.update(tok or {})
        with vault.lock:
            c = _conn(cid)
            c.update(upd)
            stats = B.apply_sync(vault.data, c, fetched)
            c.update(status="ok", last_sync=now, last_error=None, warnings=fetched.get("warnings") or [],
                     last_counts=stats)
            persist()
        return {"ok": True, **stats, "warnings": fetched.get("warnings") or []}
    except B.AuthExpired as e:
        with vault.lock:
            c = _conn(cid)
            c.update(status="login_required", last_error=str(e), access_token=None if conn["broker"] == "zerodha" else c.get("access_token"))
            persist()
        return {"ok": False, "login_required": True, "error": str(e)}
    except Exception as e:
        with vault.lock:
            c = _conn(cid)
            c.update(status="error", last_error=(str(e) or type(e).__name__)[:200])
            persist()
        return {"ok": False, "error": (str(e) or type(e).__name__)[:200]}


def sync_all(auto: bool = False) -> list:
    if not SYNC_LOCK.acquire(blocking=False):
        return []
    try:
        with vault.lock:
            if not vault.unlocked:
                return []
            ids = [c["id"] for c in vault.data.get("connections", [])
                   if c.get("access_token") and (not auto or c.get("auto_sync", "1") != "0")]
        return [{"id": i, **sync_connection(i)} for i in ids]
    finally:
        SYNC_LOCK.release()


# ---------------------------------------------------------------- stock health (1-year history)
def run_health(force: bool = False) -> None:
    if not HEALTH_LOCK.acquire(blocking=False):
        return
    HEALTH.update(running=True, done=0, total=0)
    try:
        with vault.lock:
            if not vault.unlocked:
                return
            jobs = INS.health_jobs(vault.data, force)
        HEALTH["total"] = len(jobs)
        err = None
        if jobs:
            out, err = INS.fetch_health(jobs, HEALTH)
            with vault.lock:
                if vault.unlocked:
                    INS.apply_health(vault.data, out)
                    persist()
        HEALTH["error"] = err
        HEALTH["last"] = time.time() - (6 * 3600 - 1800 if err else 0)  # retry in 30 min after a failure
    finally:
        HEALTH["running"] = False
        HEALTH_LOCK.release()


def _refresh_loop():
    while True:
        time.sleep(20)
        try:
            if vault.unlocked:
                mins = F.num(vault.data.get("settings", {}).get("auto_refresh_minutes"), 15)
                if mins > 0 and time.time() - STATE["last_refresh"] > mins * 60:
                    run_refresh()
                if time.time() - HEALTH["last"] > 6 * 3600:
                    threading.Thread(target=run_health, daemon=True).start()
                bmins = F.num(vault.data.get("settings", {}).get("broker_sync_minutes"), 30)
                if bmins > 0 and time.time() - STATE["last_broker_sync"] > bmins * 60:
                    STATE["last_broker_sync"] = time.time()
                    sync_all(auto=True)
        except Exception:
            pass


threading.Thread(target=_refresh_loop, daemon=True).start()


# ---------------------------------------------------------------- security middleware
OPEN_PATHS = {"/api/status", "/api/setup", "/api/unlock"}
PASSIVE_PATHS = {"/api/rev"}  # background polling must not keep the session awake


@app.middleware("http")
async def guard(request: Request, call_next):
    host = (request.headers.get("host") or "").split(":")[0]
    if host not in ("127.0.0.1", "localhost"):
        return JSONResponse({"detail": "Forbidden host"}, 403)  # blocks DNS-rebinding
    origin = request.headers.get("origin")
    if origin and urllib.parse.urlparse(origin).hostname not in ("127.0.0.1", "localhost"):
        return JSONResponse({"detail": "Forbidden origin"}, 403)
    path = request.url.path
    size = request.headers.get("content-length") or "0"
    if not size.isdigit() or int(size) > 25_000_000:
        return JSONResponse({"detail": "Request too large"}, 413)  # statement uploads are capped at 15 MB before encoding
    if request.headers.get("transfer-encoding"):
        return JSONResponse({"detail": "Chunked uploads are not accepted"}, 411)  # would bypass the size cap above
    if path.startswith("/api/") and path not in OPEN_PATHS:
        tok = request.headers.get("x-session") or ""  # header only: a token in a URL would linger in browser history
        if not (vault.unlocked and SESSION["token"] and hmac.compare_digest(tok, SESSION["token"])):
            return JSONResponse({"detail": "locked"}, 401)
        if path not in PASSIVE_PATHS:
            SESSION["last"] = time.time()
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                               "img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; form-action 'self'; "
                                               "frame-ancestors 'none'; base-uri 'none'")
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    resp.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"
    if path.startswith("/api/") or path == "/":
        resp.headers["Cache-Control"] = "no-store"
    elif path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache"  # always revalidate so app updates show up immediately
    return resp


def _auto_lock_loop():
    while True:
        time.sleep(15)
        try:
            if vault.unlocked:
                mins = F.num(vault.data.get("settings", {}).get("auto_lock_minutes"), 10)
                if mins > 0 and time.time() - SESSION["last"] > mins * 60:
                    vault.lock_now()
                    SESSION["token"] = None
        except Exception:
            pass


threading.Thread(target=_auto_lock_loop, daemon=True).start()


def _new_session() -> str:
    SESSION["token"] = secrets.token_urlsafe(32)
    SESSION["last"] = time.time()
    return SESSION["token"]


# ---------------------------------------------------------------- auth
@app.get("/api/status")
def status():
    return {"exists": vault.exists(), "unlocked": vault.unlocked}  # no filesystem paths before sign-in


@app.post("/api/setup")
async def setup(req: Request):
    body = await req.json()
    pw = body.get("password") or ""
    if vault.exists():
        raise HTTPException(400, "Vault already exists")
    if len(pw) < 10:
        raise HTTPException(400, "Use a master password of at least 10 characters")
    data = new_data(body.get("members") or [])
    if body.get("base_currency") in F.CURRENCIES:
        data["settings"]["base_currency"] = body["base_currency"]
    vault.create(pw, data)
    persist()
    return {"token": _new_session()}


@app.post("/api/unlock")
def unlock(body: dict = Body(...)):
    now = time.time()
    if now < FAILED["until"]:
        raise HTTPException(429, f"Too many attempts. Wait {int(FAILED['until'] - now) + 1}s")
    try:
        vault.unlock(body.get("password") or "")
    except VaultError as e:
        FAILED["count"] += 1
        if FAILED["count"] >= 3:
            FAILED["until"] = now + min(2 ** (FAILED["count"] - 2), 300)
        raise HTTPException(401, str(e))
    FAILED["count"] = 0
    for ln in vault.data.get("loans", []):  # EMI tracking starts now: past EMIs are never reported overdue
        ln.setdefault("track_from", datetime.now().date().isoformat())
    for a in vault.data.get("assets", []):  # NPS was briefly its own class; it lives under Retirement
        if a.get("asset_class") == "nps":
            a["asset_class"] = "retirement"
        if a.get("method") == "nps":  # NPS is no longer priced online
            for k in ("nps_navs", "nps_e", "nps_e_units", "nps_c", "nps_c_units", "nps_g", "nps_g_units", "price_error"):
                a.pop(k, None)
    persist()  # records today's snapshot
    STATE["last_refresh"] = 0.0
    STATE["last_broker_sync"] = 0.0
    refresh_soon()
    return {"token": _new_session()}


@app.get("/api/rev")
def rev():
    return {"rev": STATE["rev"], "refreshing": STATE["refreshing"],
            "last_refresh": (vault.data or {}).get("last_refresh")}


@app.post("/api/refresh")
def refresh_all():
    r = run_refresh()
    if r.get("busy"):
        raise HTTPException(409, "A refresh is already running")
    return r


@app.get("/api/mf/search")
def mf_search(q: str):
    if len(q.strip()) < 3:
        return []
    try:
        return P.mf_search(q.strip())
    except Exception as e:
        raise HTTPException(502, f"Fund search unavailable ({type(e).__name__})")


@app.get("/api/quote/test")
def quote_test(symbol: str, kind: str = "market", market: str = "", exchange: str = "", override: str = ""):
    try:
        if kind == "holding":
            symbol = P.holding_symbol({"symbol": symbol, "market": market, "exchange": exchange, "quote_symbol": override})
        q = P.quote("nav" if kind == "nav" else "yahoo", symbol, fresh=True)
        return {"ok": True, "looked_up": symbol, **q}
    except Exception as e:
        return {"ok": False, "looked_up": symbol, "error": str(e)[:150] or type(e).__name__}


@app.post("/api/lock")
def lock():
    vault.lock_now()
    SESSION["token"] = None
    return {"ok": True}


@app.post("/api/change-password")
async def change_password(req: Request):
    body = await req.json()
    new = body.get("new") or ""
    if len(new) < 10:
        raise HTTPException(400, "New password must be at least 10 characters")
    try:
        vault.change_password(body.get("old") or "", new)
    except VaultError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


# ---------------------------------------------------------------- reads
@app.get("/api/ping")
def ping():
    return {"ok": True}


@app.get("/api/meta")
def meta():
    return {"currencies": F.CURRENCIES, "asset_classes": F.ASSET_CLASSES, "markets": F.MARKETS,
            "loan_types": F.LOAN_TYPES, "valuation_methods": F.VALUATION_METHODS, "default_method": F.DEFAULT_METHOD,
            "spend_categories": ST.SPEND_CATEGORIES, "other_categories": ST.OTHER_CATEGORIES,
            "bill_categories": {k: v[0] for k, v in F.BILL_CATEGORIES.items()}}


@app.get("/api/data")
def get_data():
    d = vault.data
    out = {k: d.get(k) for k in ("settings", "fx", "fx_updated", "last_refresh", "members", "holdings", "loans", "goals")}
    fx = d.get("fx") or F.DEFAULT_FX
    out["assets"] = []
    for a in d.get("assets", []):
        v, c, _ = F.asset_value(a, fx)
        out["assets"].append({**a, "calc_value": round(v, 2), "calc_cost": round(c, 2)})
    out["connections"] = [public_conn(c) for c in d.get("connections", [])]
    out["cashflow"] = d.get("cashflow") or {}
    out["transactions"] = d.get("transactions", [])
    out["bills"] = d.get("bills", [])
    out["budget"] = d.get("budget") or {}
    out["rev"] = STATE["rev"]
    return out


@app.get("/api/summary")
def summary(currency: str = "AED", who: str = "family"):
    if currency not in F.CURRENCIES:
        raise HTTPException(400, "bad currency")
    return F.summarize(vault.data, currency, who)


@app.get("/api/loans/{lid}/schedule")
def loan_schedule(lid: str):
    ln = next((x for x in vault.data["loans"] if x["id"] == lid), None)
    if not ln:
        raise HTTPException(404, "not found")
    return {"loan": ln, "status": F.loan_status(ln), "schedule": F.amortization(ln)}


# ---------------------------------------------------------------- insights, loan check, local AI
def _cur(currency: str | None = None) -> str:
    return currency if currency in F.CURRENCIES else vault.data["settings"].get("base_currency", "AED")


@app.get("/api/insights")
def get_insights(currency: str = "", who: str = "family"):
    cur = _cur(currency)
    with vault.lock:
        d = vault.data
        s = F.summarize({**d, "snapshots": []}, cur, who)
        stocks = INS.stock_health(d, cur, who)
        fnd, ratios = INS.findings(s, stocks, INS.cashflow(d, cur), who == "family")
    return {"currency": cur, "stocks": stocks, "findings": fnd, "ratios": ratios,
            "health": {k: HEALTH[k] for k in ("running", "error", "total", "done")}}


@app.get("/api/passive-income")
def get_passive_income(currency: str = "", who: str = "family", year: int = 0):
    with vault.lock:
        return F.passive_income(vault.data, _cur(currency), who, year if 1900 < year < 2200 else None)


@app.post("/api/insights/refresh")
def refresh_insights():
    threading.Thread(target=run_health, kwargs={"force": True}, daemon=True).start()
    return {"ok": True}


@app.put("/api/cashflow")
async def put_cashflow(req: Request):
    body = await req.json()
    ids = {m["id"] for m in vault.data["members"]}
    money = lambda v: {"amount": max(F.num((v or {}).get("amount")), 0.0),
                       "currency": (v or {}).get("currency") if (v or {}).get("currency") in F.CURRENCIES else _cur()}
    with vault.lock:
        vault.data["cashflow"] = {
            "incomes": {k: money(v) for k, v in (body.get("incomes") or {}).items() if k in ids},
            "expenses": money(body.get("expenses")),
            "expected_return": max(0.0, min(F.num(body.get("expected_return"), 10.0), 40.0))}
        persist()
        return vault.data["cashflow"]


@app.post("/api/loan-check")
async def post_loan_check(req: Request):
    body = await req.json()
    if F.num(body.get("amount")) <= 0 or F.num(body.get("tenure_months")) <= 0:
        raise HTTPException(400, "Enter a loan amount and tenure")
    with vault.lock:
        return INS.loan_check(vault.data, body)


@app.get("/api/ai/status")
def ai_status():
    st = AI.status()
    saved = vault.data["settings"].get("ai_model") or ""
    st["model"] = saved if saved in st["models"] else (st["models"][0] if st["models"] else "")
    return st


@app.post("/api/ai/chat")
def ai_chat(body: dict = Body(...)):
    msgs = [{"role": m["role"], "content": str(m.get("content", ""))[:6000]}
            for m in (body.get("messages") or [])[-12:] if m.get("role") in ("user", "assistant")]
    if not msgs:
        raise HTTPException(400, "empty message")
    model = ai_status()["model"]
    if not model:
        raise HTTPException(503, "No local model available. Install Ollama and pull a model first.")
    loan, card = body.get("loan") or None, ""
    if not loan and msgs[-1]["role"] == "user":  # a loan question typed into the chat: the app does the maths
        loan = INS.parse_loan(msgs[-1]["content"], _cur(body.get("currency")))
    with vault.lock:
        ctx = INS.build_context(vault.data, _cur(body.get("currency")), loan, msgs[-1]["content"])
        if loan and not body.get("loan"):
            card = INS.loan_answer(INS.loan_check(vault.data, loan), loan) + "\n\n---\n\n"

    def gen():
        yield card
        try:
            yield from AI.chat_stream(model, [{"role": "system", "content": ctx}] + msgs)
        except Exception as e:
            yield f"\n\n⚠ {e}"

    return StreamingResponse(gen(), media_type="text/plain; charset=utf-8")


# ---------------------------------------------------------------- broker connections
@app.get("/api/connections")
def list_connections():
    return [public_conn(c) for c in vault.data.get("connections", [])]


def _clean_conn(body: dict) -> dict:
    out = {k: str(body[k]).strip()[:300] for k in CONN_FIELDS if k in body and body[k] is not None}
    if "broker" in out and out["broker"] not in ("zerodha", "fyers"):
        raise HTTPException(400, "broker must be zerodha or fyers")
    for k in ("api_secret", "pin"):  # blank = keep existing secret
        if k in out and not out[k]:
            out.pop(k)
    if out.get("pin") and not out["pin"].isdigit():
        raise HTTPException(400, "PIN must be digits")
    return out


@app.post("/api/connections")
async def add_connection(req: Request):
    c = _clean_conn(await req.json())
    if not c.get("broker") or not c.get("api_key") or not c.get("api_secret"):
        raise HTTPException(400, "Broker, API key / App ID and secret are required")
    c.update(id=uuid.uuid4().hex[:10], status="new", created=datetime.now().isoformat(timespec="seconds"))
    with vault.lock:
        vault.data.setdefault("connections", []).append(c)
        persist()
    return public_conn(c)


@app.put("/api/connections/{cid}")
async def edit_connection(cid: str, req: Request):
    patch = _clean_conn(await req.json())
    patch.pop("broker", None)
    with vault.lock:
        c = _conn(cid)
        if ("api_key" in patch and patch["api_key"] != c.get("api_key")) or "api_secret" in patch:
            c.update(access_token=None, refresh_token=None, status="new")  # credentials changed -> log in again
        c.update(patch)
        if "owner" in patch:  # keep synced items' owner in step
            for coll in ("holdings", "assets"):
                for it in vault.data[coll]:
                    if it.get("source") == cid:
                        it["owner"] = patch["owner"]
        persist()
        return public_conn(c)


@app.delete("/api/connections/{cid}")
def delete_connection(cid: str, purge: int = 0):
    with vault.lock:
        _conn(cid)
        vault.data["connections"] = [c for c in vault.data["connections"] if c["id"] != cid]
        for coll in ("holdings", "assets"):
            if purge:
                vault.data[coll] = [x for x in vault.data[coll] if x.get("source") != cid]
            else:  # keep as normal manual items
                for x in vault.data[coll]:
                    if x.get("source") == cid:
                        for k in ("source", "source_key", "source_label"):
                            x.pop(k, None)
                        if x.get("method") == "broker":
                            x["method"] = "manual"
                            x["value"] = round(F.num(x.get("units")) * F.num(x.get("live_price")), 2)
        persist()
    return {"ok": True}


@app.post("/api/connections/{cid}/login")
def connection_login(cid: str):
    c = _conn(cid)
    nonce = secrets.token_urlsafe(16)
    LOGIN_STATES[cid] = (nonce, time.time() + 600)
    url = B.kite_login_url(c, nonce) if c["broker"] == "zerodha" else B.fyers_login_url(c, nonce, PORT)
    return {"url": url}


@app.post("/api/connections/{cid}/sync")
def connection_sync(cid: str):
    _conn(cid)
    return sync_connection(cid)


@app.post("/api/connections/sync-all")
def connections_sync_all():
    return sync_all()


def _check_state(cid: str, nonce: str) -> None:
    st = LOGIN_STATES.pop(cid, None)
    if not st or not hmac.compare_digest(st[0], nonce or "") or time.time() > st[1]:
        raise HTTPException(400, "Login link expired or invalid — start again from the Brokers page")


def _back(msg: str, ok: bool) -> RedirectResponse:
    return RedirectResponse(f"/#brokers?{'ok' if ok else 'err'}={urllib.parse.quote(msg)}", status_code=303)


@app.get("/connect/zerodha")
def zerodha_callback(request_token: str = "", status: str = "", c: str = "", s: str = ""):
    if not vault.unlocked:
        return _back("App was locked — unlock and try again", False)
    try:
        _check_state(c, s)
        if status != "success" or not request_token:
            return _back("Zerodha login cancelled", False)
        conn = dict(_conn(c))
        tok = B.kite_exchange(conn, request_token)
        with vault.lock:
            _conn(c).update(tok, status="ok", last_error=None, token_at=datetime.now().isoformat(timespec="minutes"))
            persist()
    except HTTPException as e:
        return _back(e.detail, False)
    except Exception as e:
        return _back(str(e)[:150], False)
    r = sync_connection(c)
    return _back(f"Zerodha connected · {r.get('stocks', 0)} stocks, {r.get('funds', 0)} funds synced" if r.get("ok") else r.get("error", "sync failed"), r.get("ok", False))


@app.get("/connect/fyers")
def fyers_callback(auth_code: str = "", state: str = "", s: str = ""):
    if not vault.unlocked:
        return _back("App was locked — unlock and try again", False)
    cid, _, nonce = state.partition(".")
    try:
        _check_state(cid, nonce)
        if s != "ok" or not auth_code:
            return _back("Fyers login cancelled", False)
        conn = dict(_conn(cid))
        tok = B.fyers_exchange(conn, auth_code)
        with vault.lock:
            _conn(cid).update(tok, status="ok", last_error=None, token_at=datetime.now().isoformat(timespec="minutes"))
            persist()
    except HTTPException as e:
        return _back(e.detail, False)
    except Exception as e:
        return _back(str(e)[:150], False)
    r = sync_connection(cid)
    return _back(f"Fyers connected · {r.get('stocks', 0)} stocks, {r.get('funds', 0)} funds synced" if r.get("ok") else r.get("error", "sync failed"), r.get("ok", False))


# ---------------------------------------------------------------- budget, statements, bills
def learn_category(desc: str, cat: str, skip_id: str = "") -> None:
    """Remember the merchant's category, and move its other uncategorised transactions along with it."""
    key = ST.merchant_key(desc)
    if not key:
        return
    vault.data.setdefault("merchant_rules", {})[key] = cat
    for t in vault.data.get("transactions", []):
        if t["id"] != skip_id and t.get("category") in ("other", "income") and ST.merchant_key(t.get("description", "")) == key:
            t["category"] = cat


@app.put("/api/budget")
async def put_budget(req: Request):
    body = await req.json()
    with vault.lock:
        vault.data["budget"] = {
            "currency": body.get("currency") if body.get("currency") in F.CURRENCIES else _cur(),
            "limits": {k: max(F.num(v), 0.0) for k, v in (body.get("limits") or {}).items()
                       if k in ST.SPEND_CATEGORIES and F.num(v) > 0}}
        persist()
        return vault.data["budget"]


@app.post("/api/statements/parse")
def parse_statement(body: dict = Body(...)):  # plain def: PDF parsing runs in a worker thread
    try:
        raw = base64.b64decode(str(body.get("data") or "").split(",")[-1])
    except ValueError:
        raise HTTPException(400, "The file didn't upload correctly. Try again.")
    if not raw:
        raise HTTPException(400, "The file is empty.")
    if len(raw) > 15_000_000:
        raise HTTPException(400, "That file is over 15 MB. Export a shorter date range.")
    try:
        res = ST.parse_statement(str(body.get("filename") or ""), raw, str(body.get("password") or ""))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(400, f"Couldn't read this file: {e}")
    if not res["rows"]:
        raise HTTPException(400, "No transactions found. The file needs a date column and an amount column. "
                                 "If this is a PDF, try the Excel or CSV download from your bank instead.")
    with vault.lock:
        rules = vault.data.get("merchant_rules") or {}
        have = {t.get("fp") for t in vault.data.get("transactions", [])}
    seen: dict = {}
    for r in res["rows"]:
        base = (r["date"], r["amount"], r["direction"], ST.merchant_key(r["description"]) or r["description"].lower()[:30])
        k = seen[base] = seen.get(base, -1) + 1
        r["fp"] = ST.fingerprint(r["date"], r["amount"], r["direction"], r["description"], k)
        r["duplicate"] = r["fp"] in have
        r["category"] = ST.categorize(r["description"], r["direction"], rules)
    return res


@app.post("/api/transactions/bulk")
async def add_transactions(req: Request):
    body = await req.json()
    base = clean("transactions", {k: body.get(k) for k in ("currency", "owner", "account")})
    added, skipped = 0, 0
    with vault.lock:
        txns = vault.data.setdefault("transactions", [])
        have = {t.get("fp") for t in txns}
        for r in (body.get("rows") or [])[:20000]:
            item = {**base, **clean("transactions", {k: r.get(k) for k in ("date", "description", "amount", "direction", "category")})}
            if not F.parse_date(item.get("date")) or not item.get("amount"):
                skipped += 1
                continue
            fp = str(r.get("fp") or "") or ST.fingerprint(item["date"], item["amount"], item.get("direction", "out"), item.get("description", ""))
            if fp in have:
                skipped += 1
                continue
            if r.get("suggested") and item.get("category") != r["suggested"]:
                learn_category(item.get("description", ""), item["category"])
            item.update(id=uuid.uuid4().hex[:10], fp=fp, source="import", updated=datetime.now().isoformat(timespec="seconds"))
            txns.append(item)
            have.add(fp)
            added += 1
        persist()
    return {"added": added, "skipped": skipped}


def _loan(lid: str) -> dict:
    ln = next((x for x in vault.data.get("loans", []) if x["id"] == lid), None)
    if not ln:
        raise HTTPException(404, "not found")
    return ln


@app.post("/api/loans/plan")
def loan_plan(body: dict = Body(default={})):
    """The payoff plan across the whole portfolio, for the family or one member (`who`).
    `opts` switches sources on or off; missing keys use the AI plan."""
    opts = body.get("opts") if isinstance(body.get("opts"), dict) else {}
    with vault.lock:
        return PO.plan(vault.data, _cur(body.get("currency")), opts, str(body.get("who") or "family"))


@app.post("/api/loans/{lid}/prepay")
def prepay_loan(lid: str, body: dict = Body(default={})):
    """Record a part-prepayment. The schedule then ends sooner (mode "tenure") or keeps its end date with a lower EMI ("emi")."""
    amount = abs(F.num(body.get("amount")))
    if amount <= 0:
        raise HTTPException(400, "Enter the amount you prepaid")
    paid_on = body.get("date") if F.parse_date(body.get("date")) else datetime.now().date().isoformat()
    with vault.lock:
        ln = _loan(lid)
        ln.setdefault("prepayments", []).append({"date": paid_on, "amount": amount, "mode": "emi" if body.get("mode") == "emi" else "tenure"})
        ln["prepayments"] = ln["prepayments"][-200:]
        persist()
        return ln


@app.post("/api/loans/{lid}/prepay/undo")
def undo_prepay(lid: str):
    with vault.lock:
        ln = _loan(lid)
        if not ln.get("prepayments"):
            raise HTTPException(400, "No prepayment to undo")
        ln["prepayments"].pop()
        persist()
        return ln


@app.post("/api/loans/{lid}/pay")
def pay_emi(lid: str, body: dict = Body(default={})):
    """Mark the oldest unpaid EMI as paid."""
    with vault.lock:
        ln = _loan(lid)
        due = F.unpaid_emi(ln)
        if not due:
            raise HTTPException(400, "No EMI is waiting to be paid on this loan")
        paid_on = body.get("date") if F.parse_date(body.get("date")) else datetime.now().date().isoformat()
        amount = abs(F.num(body.get("amount"), due["emi"]))
        pay = {"due": due["date"], "date": paid_on, "amount": amount}
        if body.get("add_txn") and amount > 0:
            t = {"date": paid_on, "description": f"{ln.get('name', 'Loan')} EMI", "amount": amount, "direction": "out",
                 "category": "loan", "currency": ln.get("currency"), "owner": ln.get("owner", "joint"), "account": "",
                 "id": uuid.uuid4().hex[:10], "source": "loan", "loan_id": lid}
            t["fp"] = ST.fingerprint(t["date"], amount, "out", t["description"])
            vault.data.setdefault("transactions", []).append(t)
            pay["txn_id"] = t["id"]
        ln.setdefault("emi_payments", []).append(pay)
        ln["emi_payments"] = ln["emi_payments"][-600:]
        persist()
        return ln


@app.post("/api/loans/{lid}/undo")
def undo_emi(lid: str):
    with vault.lock:
        ln = _loan(lid)
        if not ln.get("emi_payments"):
            raise HTTPException(400, "Nothing to undo")
        pay = ln["emi_payments"].pop()
        if pay.get("txn_id"):
            vault.data["transactions"] = [t for t in vault.data.get("transactions", []) if t["id"] != pay["txn_id"]]
        persist()
        return ln


def _nps(aid: str) -> dict:
    a = next((x for x in vault.data.get("assets", []) if x["id"] == aid and x.get("method") == "nps"), None)
    if not a:
        raise HTTPException(404, "not found")
    return a


@app.post("/api/assets/{aid}/contribute")
def pay_contribution(aid: str, body: dict = Body(default={})):
    """Mark the oldest unpaid NPS contribution as paid."""
    with vault.lock:
        a = _nps(aid)
        due = F.nps_due(a, F.nps_unlock_date(a, vault.data.get("members", [])))
        if not due:
            raise HTTPException(400, "No contribution is waiting to be paid")
        paid_on = body.get("date") if F.parse_date(body.get("date")) else datetime.now().date().isoformat()
        amount = abs(F.num(body.get("amount"), due["amount"]))
        pay = {"due": due["date"], "date": paid_on, "amount": amount}
        if body.get("add_txn") and amount > 0:
            t = {"date": paid_on, "description": f"{a.get('name', 'NPS')} contribution", "amount": amount, "direction": "out",
                 "category": "investment", "currency": a.get("currency"), "owner": a.get("owner", "joint"), "account": "",
                 "id": uuid.uuid4().hex[:10], "source": "nps", "asset_id": aid}
            t["fp"] = ST.fingerprint(t["date"], amount, "out", t["description"])
            vault.data.setdefault("transactions", []).append(t)
            pay["txn_id"] = t["id"]
        a.setdefault("contributions", []).append(pay)
        a["contributions"] = a["contributions"][-600:]
        persist()
        return a


@app.post("/api/assets/{aid}/undo")
def undo_contribution(aid: str):
    with vault.lock:
        a = _nps(aid)
        if not a.get("contributions"):
            raise HTTPException(400, "Nothing to undo")
        pay = a["contributions"].pop()
        if pay.get("txn_id"):
            vault.data["transactions"] = [t for t in vault.data.get("transactions", []) if t["id"] != pay["txn_id"]]
        persist()
        return a


def _bill(bid: str) -> dict:
    b = next((x for x in vault.data.get("bills", []) if x["id"] == bid), None)
    if not b:
        raise HTTPException(404, "not found")
    return b


@app.post("/api/bills/{bid}/pay")
def pay_bill(bid: str, body: dict = Body(default={})):
    """Mark the current due date paid: repeating bills move to their next due date, one-off bills are done."""
    with vault.lock:
        b = _bill(bid)
        paid_on = body.get("date") if F.parse_date(body.get("date")) else datetime.now().date().isoformat()
        amount = abs(F.num(body.get("amount"), F.num(b.get("amount"))))
        pay = {"date": paid_on, "amount": amount, "due": b.get("due_date"), "status": b.get("status", "")}
        if body.get("add_txn") and amount > 0:
            t = {"date": paid_on, "description": b.get("name", "Bill"), "amount": amount, "direction": "out",
                 "category": F.BILL_CATEGORIES.get(b.get("category"), ("", "other"))[1],
                 "currency": b.get("currency"), "owner": b.get("owner", "joint"), "account": "",
                 "id": uuid.uuid4().hex[:10], "source": "bill", "bill_id": bid}
            t["fp"] = ST.fingerprint(t["date"], amount, "out", t["description"])
            vault.data.setdefault("transactions", []).append(t)
            pay["txn_id"] = t["id"]
        step = F.PAYOUTS.get(b.get("repeat") or "")
        due = F.parse_date(b.get("due_date"))
        if step and due:
            b["due_date"] = F.add_months(due, step).isoformat()
        else:
            b["status"] = "done"
        b.setdefault("payments", []).append(pay)
        b["payments"] = b["payments"][-60:]
        persist()
        return b


@app.post("/api/bills/{bid}/undo")
def undo_bill(bid: str):
    with vault.lock:
        b = _bill(bid)
        if not b.get("payments"):
            raise HTTPException(400, "Nothing to undo")
        pay = b["payments"].pop()
        b["due_date"], b["status"] = pay.get("due") or b.get("due_date"), pay.get("status", "")
        if pay.get("txn_id"):
            vault.data["transactions"] = [t for t in vault.data.get("transactions", []) if t["id"] != pay["txn_id"]]
        persist()
        return b


# ---------------------------------------------------------------- CRUD
@app.post("/api/{coll}")
async def create_item(coll: str, req: Request):
    if coll not in SCHEMAS:
        raise HTTPException(404, "unknown collection")
    item = clean(coll, await req.json())
    item["id"] = uuid.uuid4().hex[:10]
    if coll == "loans" or item.get("method") == "nps":  # dues start from today: history never shows as overdue
        item["track_from"] = datetime.now().date().isoformat()
    if coll == "transactions":
        if not item.get("category"):  # "Auto": guess from the description, using categories the user taught
            item["category"] = ST.categorize(item.get("description", ""), item.get("direction") or "out",
                                             vault.data.get("merchant_rules"))
        item["fp"] = ST.fingerprint(item.get("date") or "", item.get("amount") or 0, item.get("direction") or "out",
                                    item.get("description") or "")
    item["updated"] = datetime.now().isoformat(timespec="seconds")
    with vault.lock:
        vault.data.setdefault(coll, []).append(item)
        persist()
    if coll == "holdings" or item.get("method") in ("market", "nav"):
        refresh_soon()
    return item


@app.put("/api/goals/{gid}/links")
async def set_goal_links(gid: str, req: Request):
    """Map any number of assets and holdings to a goal. Items ticked here move to this goal, unticked ones are released."""
    body = await req.json()
    if not isinstance(body, dict):
        raise HTTPException(400, "Expected a JSON object")
    ids = {c: {str(x) for x in (body.get(c) or []) if isinstance(x, (str, int))} for c in ("assets", "holdings")}
    if any(not isinstance(body.get(c) or [], list) for c in ("assets", "holdings")):
        raise HTTPException(400, "assets and holdings must be lists of ids")
    with vault.lock:
        if not any(g["id"] == gid for g in vault.data.get("goals", [])):
            raise HTTPException(404, "goal not found")
        for coll in ("assets", "holdings"):
            for it in vault.data.get(coll, []):
                if it["id"] in ids[coll]:
                    it["goal_id"] = gid
                elif it.get("goal_id") == gid:
                    it["goal_id"] = ""
        persist()
    return {"ok": True}


@app.put("/api/{coll}/{iid}")
async def update_item(coll: str, iid: str, req: Request):
    if coll not in SCHEMAS:
        raise HTTPException(404, "unknown collection")
    patch = clean(coll, await req.json())
    if coll == "transactions" and not patch.get("category", "x"):
        patch.pop("category")
    with vault.lock:
        for it in vault.data.get(coll, []):
            if it["id"] == iid:
                changed_src = any(k in patch and patch[k] != it.get(k)
                                  for k in ("symbol", "method", "quote_symbol", "exchange", "market"))
                if changed_src:
                    for k in ("live_price", "live_ccy", "live_prev", "live_name", "price_error"):
                        it.pop(k, None)
                if coll == "transactions" and patch.get("category") and patch["category"] != it.get("category"):
                    learn_category(it.get("description", ""), patch["category"], it["id"])
                if coll == "assets" and patch.get("method") == "nps" and not it.get("track_from"):
                    it["track_from"] = datetime.now().date().isoformat()
                if coll == "bills" and patch.get("due_date") and patch["due_date"] != it.get("due_date"):
                    it["status"] = ""  # a new due date brings a finished one-off bill back
                it.update(patch)
                it["updated"] = datetime.now().isoformat(timespec="seconds")
                persist()
                if changed_src and (coll == "holdings" or it.get("method") in ("market", "nav")):
                    refresh_soon()
                return it
    raise HTTPException(404, "not found")


@app.delete("/api/{coll}/{iid}")
def delete_item(coll: str, iid: str):
    if coll not in SCHEMAS:
        raise HTTPException(404, "unknown collection")
    with vault.lock:
        d = vault.data
        if coll == "members":
            if len(d["members"]) <= 1:
                raise HTTPException(400, "At least one member is required")
            for c in ("assets", "holdings", "loans", "goals", "transactions", "bills"):  # orphaned items become joint
                for it in d.get(c, []):
                    if it.get("owner") == iid:
                        it["owner"] = "joint"
        if coll == "goals":
            for c in ("assets", "holdings"):
                for it in d.get(c, []):
                    if it.get("goal_id") == iid:
                        it["goal_id"] = ""
        before = len(d.get(coll, []))
        d[coll] = [x for x in d.get(coll, []) if x["id"] != iid]
        if len(d[coll]) == before:
            raise HTTPException(404, "not found")
        persist()
    return {"ok": True}


# ---------------------------------------------------------------- settings & FX
@app.put("/api/settings")
async def put_settings(req: Request):
    body = await req.json()
    s = vault.data["settings"]
    if body.get("base_currency") in F.CURRENCIES:
        s["base_currency"] = body["base_currency"]
    if "auto_lock_minutes" in body:
        s["auto_lock_minutes"] = max(0, min(int(F.num(body["auto_lock_minutes"], 10)), 240))
    if "ai_model" in body:
        s["ai_model"] = str(body["ai_model"])[:100]
    if "broker_sync_minutes" in body:
        s["broker_sync_minutes"] = max(0, min(int(F.num(body["broker_sync_minutes"], 30)), 1440))
    if "auto_refresh_minutes" in body:
        s["auto_refresh_minutes"] = max(0, min(int(F.num(body["auto_refresh_minutes"], 15)), 1440))
    persist()
    return s


@app.put("/api/fx")
async def put_fx(req: Request):
    body = await req.json()
    for c in ("AED", "INR"):
        v = F.num(body.get(c), 0)
        if v > 0:
            vault.data["fx"][c] = v
    vault.data["fx"]["USD"] = 1.0
    vault.data["fx_updated"] = datetime.now().isoformat(timespec="minutes") + " (manual)"
    persist()
    return {"fx": vault.data["fx"], "fx_updated": vault.data["fx_updated"]}


@app.post("/api/fx/refresh")
def refresh_fx():
    try:
        vault.data["fx"] = P.fx_rates()
        vault.data["fx_updated"] = datetime.now().isoformat(timespec="minutes") + " (open.er-api.com)"
    except Exception as e:
        raise HTTPException(502, f"Could not fetch rates ({type(e).__name__}). Enter them manually in Settings.")
    persist()
    return {"fx": vault.data["fx"], "fx_updated": vault.data["fx_updated"]}


@app.post("/api/prices/refresh")
def refresh_prices(body: dict = Body(default={})):  # plain def: runs in a worker thread, never blocks the server
    r = run_refresh(body.get("market"))
    if r.get("busy"):
        raise HTTPException(409, "A refresh is already running — try again in a few seconds")
    return r


# ---------------------------------------------------------------- export
@app.get("/api/export/encrypted")
def export_encrypted():
    return Response(vault.encrypted_export(), media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="family-wealth-{datetime.now():%Y%m%d}.enc"'})


@app.get("/api/export/csv/{coll}")
def export_csv(coll: str):
    if coll not in SCHEMAS:
        raise HTTPException(404, "unknown collection")
    rows = vault.data.get(coll, [])
    cols = ["id"] + list(SCHEMAS[coll].keys())
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:  # text starting with = + - @ would run as a formula in Excel / Numbers (e.g. a crafted merchant name)
        w.writerow({k: "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v for k, v in r.items()})
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{coll}.csv"'})


# ---------------------------------------------------------------- static
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


def main():
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
