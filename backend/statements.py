"""Bank and card statements: read CSV / Excel / PDF into transactions, and guess each one's category."""
from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import date, datetime

SPEND_CATEGORIES = {
    "groceries": "Groceries", "dining": "Dining & food delivery", "transport": "Transport & fuel",
    "utilities": "Utilities & phone", "rent": "Rent & housing", "education": "Education", "shopping": "Shopping",
    "health": "Health", "subscriptions": "Subscriptions", "travel": "Travel", "insurance": "Insurance",
    "household": "Household help & services", "personal": "Personal care", "gifts": "Gifts & donations",
    "fees": "Bank fees & charges", "cash": "Cash withdrawals", "other": "Other",
}
OTHER_CATEGORIES = {  # money that moves but isn't spending: never counted against the budget
    "income": "Income", "transfer": "Transfers & card payments", "investment": "Investments", "loan": "Loan EMIs",
}
CATEGORIES = {**SPEND_CATEGORIES, **OTHER_CATEGORIES}

# checked in this order; the first category with a matching keyword wins
KEYWORDS = {
    "transfer": "credit card payment, card payment, cc payment, payment received, payment - thank you, thank you for your payment, "
                "autopay, auto debit cc, own account, self transfer, transfer to own, remittance, western union, al ansari, "
                "lulu exchange, al fardan, wise, directremit, instant remit",
    "investment": "zerodha, groww, kuvera, coin by zerodha, mutual fund, bse star, nse clearing, sip, icici pru mf, hdfc mf, "
                  "sbi mf, cams, kfintech, nps, ppf, sarwa, interactive brokers, stashaway, upstox, indmoney",
    "loan": "emi, loan, home loan, car loan, personal loan, mortgage",
    "income": "salary, sal cr, payroll, wages, interest credit, int.pd, int pd, interest paid, dividend, cashback",
    "groceries": "carrefour, lulu hypermarket, lulu, spinneys, waitrose, union coop, choithrams, grandiose, viva, nesto, "
                 "west zone, al maya, bigbasket, blinkit, zepto, dmart, reliance fresh, more retail, nature's basket, "
                 "instashop, kibsons, supermarket, hypermarket, grocery",
    "dining": "talabat, deliveroo, zomato, swiggy, noon food, careem food, starbucks, costa, tim hortons, mcdonald, kfc, "
              "burger king, pizza, domino, subway, shake shack, restaurant, cafe, coffee, bakery, eatery, grill, kitchen",
    "transport": "enoc, adnoc, eppco, emarat, salik, rta, nol, uber, careem, hala, taxi, parking, mawaqif, ola, rapido, "
                 "indian oil, iocl, hpcl, bpcl, petrol, fuel, metro, fastag",
    "utilities": "dewa, sewa, addc, aadc, fewa, etisalat, e&, du, virgin mobile, airtel, jio, vodafone, bsnl, kseb, "
                 "bescom, tata power, adani electricity, electricity, water bill, gas, internet, broadband, empower, tabreed",
    "rent": "rent, ejari, landlord, housing society, maintenance charges, service charge, chiller",
    "education": "school, tuition, gems, university, college, academy, nursery, byju, coursera, udemy, books",
    "subscriptions": "netflix, spotify, youtube premium, youtube, icloud, apple.com/bill, google one, google storage, "
                     "amazon prime, prime video, osn, shahid, disney, hotstar, jiocinema, anghami, chatgpt, openai, "
                     "anthropic, claude.ai, microsoft 365, adobe, dropbox, notion",
    "travel": "emirates airline, emirates.com, emirates ticket, flydubai, air arabia, air india, indigo, etihad, vistara, akasa, spicejet, booking.com, agoda, "
              "airbnb, marriott, hilton, hyatt, makemytrip, cleartrip, yatra, expedia, hotel, airline, airways, irctc",
    "insurance": "insurance, lic of india, lic, hdfc life, icici lombard, star health, niva bupa, policy, premium, axa, "
                 "orient insurance, daman",
    "health": "pharmacy, aster, life pharmacy, boots, bin sina, hospital, clinic, medical, dental, apollo, practo, "
              "1mg, pharmeasy, netmeds, mediclinic, nmc, diagnostic, lab",
    "household": "maid, housemaid, cleaning, justmop, urbanclap, urban company, laundry, washmen, dry clean, plumber, "
                 "electrician, pest control, ikea, home centre, ace hardware, danube",
    "personal": "salon, barber, spa, gym, fitness, sephora, faces, nykaa, grooming",
    "gifts": "donation, charity, gift, temple, church, mosque, red crescent",
    "fees": "charges, charge, fee, fees, vat on, gst on, interest charged, finance charge, late payment, annual fee, penalty",
    "cash": "atm, cash withdrawal, cash wdl, cwdr, atw",
    "shopping": "amazon, amzn, noon, namshi, zara, h&m, centrepoint, max fashion, splash, flipkart, myntra, ajio, nykaa fashion, "
                "sharaf dg, jumbo, emax, virgin megastore, decathlon, apple store, mall, store, mart",
}
_RX = {cat: re.compile("|".join(rf"(?<![a-z0-9]){re.escape(k.strip())}(?![a-z0-9])" for k in kws.split(",") if k.strip()))
       for cat, kws in KEYWORDS.items()}

NOISE = set("pos purchase upi debit credit card txn trx ref no visa mastercard master rupay ecom ecommerce payment pymt online "
            "www com ae uae are ind india in dubai abu dhabi sharjah ajman llc fz fze co ltd pvt the to from by at via neft "
            "imps rtgs ach nach mb ib int inr aed usd ae dxb auh pur purchase".split())


def merchant_key(desc: str) -> str:
    """A short, stable name for the merchant, used to remember categories the user picked."""
    words = [w for w in re.findall(r"[a-z][a-z&']+", (desc or "").lower()) if w not in NOISE and len(w) > 1]
    return " ".join(words[:3])


def categorize(desc: str, direction: str, rules: dict | None = None) -> str:
    key = merchant_key(desc)
    if rules and key and rules.get(key) in CATEGORIES:
        return rules[key]
    low = (desc or "").lower()
    for cat, rx in _RX.items():
        if cat == "income" and direction != "in":
            continue
        if rx.search(low):
            return cat
    return "income" if direction == "in" else "other"


def fingerprint(d: str, amount: float, direction: str, desc: str, k: int = 0) -> str:
    """Same transaction → same fingerprint, so importing a statement twice adds nothing.
    `k` counts identical rows within one file (two coffees, same day, same price)."""
    base = f"{d}|{round(float(amount), 2):.2f}|{direction}|{merchant_key(desc) or (desc or '').lower()[:30]}|{k}"
    return hashlib.sha1(base.encode(), usedforsecurity=False).hexdigest()[:16]


# ---------------------------------------------------------------- cell parsing
_DATE_PAT = (r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}[ \-/]?[A-Za-z]{3,9}[ \-/,]*\d{2,4}"
             r"|[A-Za-z]{3,9} \d{1,2},? \d{4}")
_DATE_RX = re.compile(_DATE_PAT)
DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y", "%d.%m.%y",
                "%d %b %Y", "%d-%b-%Y", "%d/%b/%Y", "%d %b %y", "%d-%b-%y", "%d/%b/%y", "%d%b%Y", "%d%b%y",
                "%d %B %Y", "%d-%B-%Y", "%d %B %y", "%b %d %Y", "%B %d %Y", "%m/%d/%Y"]


def parse_date(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    m = _DATE_RX.search(str(v or ""))
    if not m:
        return None
    t = re.sub(r"[\s,]+", " ", m.group(0)).strip()
    for f in DATE_FORMATS:  # day-first before month-first: statements here are Indian or Emirati
        try:
            d = datetime.strptime(t, f).date()
        except ValueError:
            continue
        if 2000 <= d.year <= 2100:
            return d
    return None


def parse_amount(v) -> tuple[float | None, str]:
    """(value, marker) where a negative value means the cell was negative and marker is 'cr' / 'dr' / ''."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v), ""
    s = str(v or "").strip()
    if not s or not re.search(r"\d", s):
        return None, ""
    low = s.lower()
    mark = "cr" if re.search(r"\bcr\b|\bcredit\b", low) else "dr" if re.search(r"\bdr\b|\bdebit\b", low) else ""
    body = re.sub(r"[^\d.\-()]", "", s)
    neg = body.startswith("-") or (body.startswith("(") and body.endswith(")")) or s.endswith("-")
    num = body.strip("-()")
    if not re.fullmatch(r"\d+(\.\d+)?", num):
        return None, ""
    val = float(num)
    return (-val if neg else val), mark


def _text(v) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


SKIP_RX = re.compile(r"opening balance|closing balance|^total|brought forward|carried forward|\bb/f\b|\bc/f\b|balance b/?f", re.I)

HEADERS = {
    "date": ("transaction date", "txn date", "tran date", "trans date", "txn. date", "transaction dt", "date",
             "posting date", "post date", "booking date", "value date", "value dt"),
    "desc": ("description", "narration", "particulars", "transaction details", "details", "remarks", "merchant",
             "payee", "transaction description", "transaction remarks", "merchant name"),
    "debit": ("debit", "withdrawal", "withdrawals", "withdrawal amt", "withdrawal amount", "dr", "debit amount",
              "debit amt", "money out", "paid out", "spent"),
    "credit": ("credit", "deposit", "deposits", "deposit amt", "deposit amount", "cr", "credit amount", "credit amt",
               "money in", "paid in", "received"),
    "amount": ("amount", "transaction amount", "txn amount", "billing amount", "amt", "amount in aed", "amount in inr",
               "local amount", "value"),
    "drcr": ("dr/cr", "cr/dr", "dr / cr", "debit/credit", "type", "transaction type", "txn type"),
    "balance": ("balance", "closing balance", "running balance", "available balance", "balance amount"),
}


def _field(cell: str) -> str | None:
    c = re.sub(r"\(.*?\)|[.:]", " ", cell.lower())
    c = re.sub(r"\s+", " ", c).strip()
    if not c:
        return None
    for f, keys in HEADERS.items():
        if c in keys:
            return f
    for f, keys in HEADERS.items():  # "withdrawal amt (inr)", "transaction date & time"
        if any(len(k) >= 4 and (c.startswith(k + " ") or c.endswith(" " + k)) for k in keys):
            return f
    return None


def _find_header(rows: list[list]) -> tuple[int, dict] | None:
    for i, row in enumerate(rows[:80]):
        cols: dict[str, int] = {}
        for j, cell in enumerate(row):
            f = _field(_text(cell))
            if not f:
                continue
            if f == "date" and "date" in cols and "value" not in _text(cell).lower():
                if "value" in _text(row[cols["date"]]).lower():
                    cols["date"] = j  # prefer the transaction date over the value date
                continue
            cols.setdefault(f, j)
        if "date" in cols and ({"debit", "credit", "amount"} & cols.keys()):
            return i, cols
    return None


def _guess_columns(rows: list[list]) -> dict | None:
    """No header row: pick the column that is mostly dates, the money columns and the longest text column."""
    sample = [r for r in rows if any(_text(c) for c in r)][:200]
    if not sample:
        return None
    width = max(len(r) for r in sample)
    score = lambda pred, j: sum(1 for r in sample if j < len(r) and pred(r[j]))
    dates = [score(lambda c: parse_date(c) is not None, j) for j in range(width)]
    di = max(range(width), key=lambda j: dates[j])
    if dates[di] < max(3, len(sample) // 4):
        return None
    nums = [j for j in range(width) if j != di and score(lambda c: parse_amount(c)[0] is not None and not parse_date(c), j) >= dates[di] // 3]
    texts = [j for j in range(width) if j != di and j not in nums]
    if not nums:
        return None
    cols = {"date": di, "amount": nums[0]}
    if len(nums) >= 2:
        cols["balance"] = nums[-1]
    if texts:
        cols["desc"] = max(texts, key=lambda j: sum(len(_text(r[j])) for r in sample if j < len(r)))
    return cols


def rows_to_txns(rows: list[list]) -> list[dict]:
    found = _find_header(rows)
    start, cols = (found[0] + 1, found[1]) if found else (0, _guess_columns(rows))
    if not cols:
        return []
    get = lambda r, f: r[cols[f]] if f in cols and cols[f] < len(r) else None
    out, raw = [], []
    for r in rows[start:]:
        d = parse_date(get(r, "date"))
        desc = _text(get(r, "desc")) if "desc" in cols else " ".join(
            _text(c) for j, c in enumerate(r) if j not in cols.values() and _text(c))
        if not d:
            if raw and desc and all(parse_amount(get(r, f))[0] is None for f in ("debit", "credit", "amount")):
                raw[-1]["description"] = (raw[-1]["description"] + " " + desc).strip()  # narration wrapped onto the next line
            continue
        if SKIP_RX.search(desc):
            continue
        dv, dm = parse_amount(get(r, "debit"))
        cv, cm = parse_amount(get(r, "credit"))
        av, am = parse_amount(get(r, "amount"))
        kind = _text(get(r, "drcr")).lower()
        if dv:
            raw.append({"date": d, "description": desc, "value": abs(dv), "direction": "out"})
        elif cv:
            raw.append({"date": d, "description": desc, "value": abs(cv), "direction": "in"})
        elif av:
            mark = am or ("cr" if kind.startswith(("cr", "c")) and "debit" not in kind else "dr" if kind.startswith(("dr", "d")) else "")
            raw.append({"date": d, "description": desc, "value": av, "mark": mark})
    # a single signed amount column: negatives are money out when any negatives exist; otherwise it's a card
    # statement where plain amounts are spends and only rows marked CR are money in
    signed = any(x.get("value", 0) < 0 and not x.get("mark") for x in raw if "direction" not in x)
    for x in raw:
        if "direction" not in x:
            v, mark = x.pop("value"), x.pop("mark")
            x["direction"] = "in" if mark == "cr" else "out" if mark == "dr" else ("out" if v < 0 else "in") if signed else "out"
            x["value"] = abs(v)
        if x["value"] > 0:
            out.append(x)
    return out


_LINE_RX = re.compile(rf"^\s*(?P<date>{_DATE_PAT})\s+(?:(?:{_DATE_PAT})\s+)?(?P<desc>.+?)\s+(?:AED|INR|USD|Rs\.?|₹)?\s*"
                      r"(?P<amt>-?[\d,]+\.\d{2})\s*(?P<m>cr|dr|CR|DR|Cr|Dr)?"
                      r"(?:\s+(?P<bal>-?[\d,]+\.\d{2})\s*(?:cr|dr|CR|DR|Cr|Dr)?)?\s*$")


def text_to_txns(text: str) -> list[dict]:
    """PDF statements without detectable tables: one transaction per line that starts with a date and ends in amounts.
    When a running balance follows the amount, its change tells money in from money out."""
    out, prev_bal, last_matched = [], None, False
    for line in text.splitlines():
        m = _LINE_RX.match(line)
        if not m:
            if last_matched and out and 0 < len(line.strip()) < 60 and not re.search(r"\d[\d,]*\.\d{2}|page \d", line, re.I):
                out[-1]["description"] += " " + line.strip()
            last_matched = False
            continue
        last_matched = True
        d = parse_date(m["date"])
        desc = _text(m["desc"])
        if not d or SKIP_RX.search(desc):
            if m["bal"]:
                prev_bal = parse_amount(m["bal"])[0]
            continue
        amt = abs(parse_amount(m["amt"])[0] or 0)
        bal = parse_amount(m["bal"])[0] if m["bal"] else None
        direction = "in" if (m["m"] or "").lower() == "cr" else "out"
        if bal is not None and prev_bal is not None:
            if abs(prev_bal + amt - bal) < 0.011:
                direction = "in"
            elif abs(prev_bal - amt - bal) < 0.011:
                direction = "out"
        prev_bal = bal if bal is not None else prev_bal
        if amt > 0:
            out.append({"date": d, "description": desc, "value": amt, "direction": direction})
    return out


# ---------------------------------------------------------------- file readers
def _csv_rows(data: bytes) -> list[list]:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialect = csv.Sniffer().sniff(text[:5000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [r for r in csv.reader(io.StringIO(text), dialect)]


def _xlsx_rows(data: bytes) -> list[list]:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    best: list[list] = []
    for ws in wb.worksheets:  # the sheet with the most transactions wins
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        if len(rows_to_txns(rows)) > len(rows_to_txns(best)):
            best = rows
    return best


def _xls_rows(data: bytes) -> list[list]:
    import xlrd
    book = xlrd.open_workbook(file_contents=data)
    best: list[list] = []
    for sh in book.sheets():
        rows = []
        for i in range(sh.nrows):
            row = []
            for c in sh.row(i):
                if c.ctype == xlrd.XL_CELL_DATE:
                    row.append(xlrd.xldate.xldate_as_datetime(c.value, book.datemode))
                else:
                    row.append(c.value)
            rows.append(row)
        if len(rows_to_txns(rows)) > len(rows_to_txns(best)):
            best = rows
    return best


def _pdf(data: bytes, password: str) -> tuple[list[dict], str]:
    import pdfplumber
    try:
        pdf = pdfplumber.open(io.BytesIO(data), password=password or "")
        with pdf:
            table_rows, text = [], []
            for page in pdf.pages:
                for t in page.extract_tables() or []:
                    table_rows.extend(t)
                text.append(page.extract_text() or "")
    except Exception as e:
        if "password" in type(e).__name__.lower() or "password" in str(e).lower() or "decrypt" in str(e).lower():
            raise ValueError("This PDF is password-protected. Enter its password (banks often use your date of birth "
                             "or customer ID) and try again." if not password else "That PDF password didn't work.")
        raise ValueError(f"Couldn't read this PDF: {e}")
    full = "\n".join(text)
    a, b = rows_to_txns(table_rows), text_to_txns(full)
    if not a and not b and not full.strip():
        raise ValueError("This PDF has no text in it (it is probably a scan). Download the statement from net banking as "
                         "a PDF, Excel or CSV instead.")
    return (a if len(a) >= len(b) else b), full


def parse_statement(filename: str, data: bytes, password: str = "") -> dict:
    """Read a statement file. Returns rows (date, description, amount, direction) and a currency guess."""
    name = (filename or "").lower()
    text = ""
    if name.endswith(".pdf") or data[:5] == b"%PDF-":
        txns, text = _pdf(data, password)
    elif name.endswith((".xlsx", ".xlsm")) or data[:2] == b"PK":
        txns = rows_to_txns(_xlsx_rows(data))
    elif name.endswith(".xls") or data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        try:
            txns = rows_to_txns(_xls_rows(data))
        except Exception:  # many banks' ".xls" downloads are really HTML or CSV
            txns = rows_to_txns(_html_or_csv_rows(data))
    else:
        txns = rows_to_txns(_html_or_csv_rows(data))
    if not text:
        text = data[:200000].decode("utf-8", "ignore")
    counts = {c: len(re.findall(p, text)) for c, p in (("AED", r"\bAED\b|\bDhs?\b"), ("INR", r"\bINR\b|₹|\bRs\.?\s"), ("USD", r"\bUSD\b|US\$"))}
    ccy = max(counts, key=counts.get) if any(counts.values()) else ""
    txns.sort(key=lambda x: x["date"])
    return {"rows": [{"date": x["date"].isoformat(), "description": x["description"][:300], "amount": round(x["value"], 2),
                      "direction": x["direction"]} for x in txns], "currency": ccy}


def _html_or_csv_rows(data: bytes) -> list[list]:
    head = data[:2000].lower()
    if b"<table" in head or b"<html" in head:
        from html.parser import HTMLParser

        class P(HTMLParser):
            def __init__(self):
                super().__init__()
                self.rows, self.row, self.cell, self.in_cell = [], None, [], False

            def handle_starttag(self, tag, attrs):
                if tag == "tr":
                    self.row = []
                elif tag in ("td", "th"):
                    self.in_cell, self.cell = True, []

            def handle_endtag(self, tag):
                if tag in ("td", "th") and self.row is not None:
                    self.row.append(" ".join(self.cell).strip())
                    self.in_cell = False
                elif tag == "tr" and self.row is not None:
                    self.rows.append(self.row)
                    self.row = None

            def handle_data(self, d):
                if self.in_cell:
                    self.cell.append(d.strip())

        p = P()
        p.feed(data.decode("utf-8", "ignore"))
        return p.rows
    return _csv_rows(data)
