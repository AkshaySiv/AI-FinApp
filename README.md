# Family Wealth

**Your family's entire financial life on one screen. Private, encrypted, and running only on your Mac.**

Net worth, stocks in three countries, mutual funds, gold, property, loans, bills, budgets and goals, for every member of the family, in AED, INR or USD. No sign-up, no cloud, no subscription. Your numbers never leave your computer.

![Family Wealth dashboard](docs/screenshots/dashboard.png)

<p align="center">
  <b>🔒 AES-256 encrypted vault</b> &nbsp;·&nbsp; <b>🏠 100% local</b> &nbsp;·&nbsp; <b>🌍 AED · INR · USD</b> &nbsp;·&nbsp; <b>📈 Live prices</b> &nbsp;·&nbsp; <b>🤖 Private on-device AI</b>
</p>

---

## Why Family Wealth?

If your money is spread across countries, banks, brokers and family members, you probably know the problem:

- Stocks in **Zerodha**, a few US shares, some **Emaar** on the DFM, mutual funds in India, an FD back home, gold in the locker, a home loan in rupees and a car loan in dirhams.
- A spreadsheet that's always out of date, and a vague feeling about whether you're actually on track.
- Finance apps that want your bank passwords and upload everything to someone else's server.

**Family Wealth puts all of it in one place and keeps it current automatically, without your data ever leaving your Mac.**

- 💡 **See the whole picture**: One net-worth number for the family, plus each person's share, across every asset class and currency.
- ⏱ **Stop updating spreadsheets**: Stock prices, mutual fund NAVs, gold, crypto, FD interest and property growth are all valued automatically.
- 🧭 **Know if you're on track**: Every goal shows its progress and the exact monthly amount needed to get there.
- 🏁 **Get out of debt sooner**: The AI checks everything you own and shows the safest, fastest way to pay off your loans, with dates.
- 🔔 **Never miss a payment**: Credit card bills, school fees, rent cheques, insurance premiums, EMIs and visa renewals in one calendar.
- 🛡 **Keep it private**: One encrypted file on your Mac. No account, no cloud, no tracking.

---

## Highlights

### 📊 A dashboard that answers "how are we doing?"
Total net worth with its trend over time, allocation by asset class, liabilities, stock P&L, monthly EMIs and upcoming payments, all on one screen. Switch the whole app between **AED, INR and USD** with one click, or between the **whole family and one person**.

<p align="center"><img src="docs/screenshots/dashboard-light.png" alt="Dashboard in light mode" width="85%"></p>

### 👨‍👩‍👧 Built for families, not just individuals
Every asset, stock, loan and goal has an owner: any family member, or *joint*. Joint items are split fairly, and each member gets their own net worth and dashboard.

![Family view](docs/screenshots/family.png)

### 🏦 Every asset, valued automatically
Cash, FDs, mutual funds, gold, property, EPF/PPF/NPS, bonds, crypto, insurance and vehicles. Pick how each one is valued (live market price, official AMFI NAV, interest accrual, yearly growth or depreciation) and the app keeps it up to date. You also see where your money sits by currency.

![Assets](docs/screenshots/assets.png)

### 📈 Stocks across India, the US and the UAE
NSE/BSE, NASDAQ/NYSE/ETFs and DFM/ADX holdings in one portfolio: average cost, live price, day change, P&L and weight, by market and by owner. Connect **Zerodha** or **Fyers** and your demat holdings and mutual funds sync on their own.

![Stocks](docs/screenshots/equity.png)

### 🏠 Loans and EMIs, with a plan to be debt-free
See what you owe, what it costs each month and the interest still to pay, with every loan ranked from most to least expensive. Each loan gets clear advice: **Pay down first** if it costs more than your safe money earns, or **Let it run** if it doesn't.

The **AI review** then checks everything you own against your costliest loan and turns it into a dated plan:
- **Uses** money that earns less than the loan costs: fixed deposits as they mature, cash above your emergency fund, part of your monthly surplus, and EMIs freed when another loan closes.
- **Suggests** selling stocks that have trailed their index over the past year, and reminds you about capital-gains tax.
- **Never touches** money set aside for goals, retirement savings (EPF, PPF, NPS) or your 6-month emergency fund.

![Loans & EMI overview](docs/screenshots/loans.png)

The **Payoff plan** lets you switch each source on or off, choose a shorter loan or a lower EMI after each prepayment, and see the result change straight away, with safety checks and a step-by-step timeline. Pick a family member at the top to see only their loans and their share of joint ones, planned against their own income and assets.

<p align="center"><img src="docs/screenshots/loans-plan.png" alt="Payoff plan" width="85%"></p>

### 🎯 Goals that tell you what to do next
Kids' education, retirement, an emergency fund, a family holiday. Link real assets to each goal and it shows how far along you are, what today's money grows to, and **how much to invest each month** to get there.

![Goals](docs/screenshots/goals.png)

### 🧾 Bills and budget, so nothing slips
Recurring bills with reminders and auto-debit tracking, alongside loan EMIs. Import a **bank or card statement (CSV, Excel or PDF)** and spending is categorised for you. The app learns your merchants, skips duplicates and tracks every category against your monthly budget.

<table>
<tr>
<td width="50%"><img src="docs/screenshots/bills.png" alt="Bills"></td>
<td width="50%"><img src="docs/screenshots/budget.png" alt="Budget"></td>
</tr>
</table>

### ✨ Insights and a private AI advisor
**Insights** checks your household's health: emergency cover, EMI burden, savings rate, concentration and goal funding. It also scores each stock against its index over the past year. The **AI Advisor** answers questions like *"Are we on track for our goals?"* or *"Can we afford this loan?"* from your real numbers. On the Loans page, **Ask AI** opens a side panel for questions like *"Which loan should I pay off first?"* It runs on your Mac through [Ollama](https://ollama.com), so nothing is sent to the internet.

<table>
<tr>
<td width="50%"><img src="docs/screenshots/insights.png" alt="Insights"></td>
<td width="50%"><img src="docs/screenshots/advisor.png" alt="AI Advisor"></td>
</tr>
</table>

### 🔐 Private by design
- Everything lives in **one AES-256-GCM encrypted file**, unlocked by a master password that is never stored.
- The app listens on `127.0.0.1` only. Other devices on your network can't reach it.
- Only ticker symbols and currency codes go out for price look-ups. Never your quantities, values or names.
- Auto-lock, encrypted backups, and no third-party scripts, fonts or trackers.

> Screenshots show a fictional demo family. Light and dark themes are both included.

---

## Who is it for?

- **NRI and expat families** with money in India, the UAE and the US who want one honest number in their home currency.
- **Couples** who want a shared view of their finances while still seeing what each person owns.
- **Anyone who cares about privacy** and doesn't want to hand bank logins or portfolio data to a cloud service.
- **Planners** who want to know, not guess, whether they're on track for education, retirement and big purchases.

---

## Getting started

1. Unzip the folder somewhere permanent, e.g. `~/Applications/family-wealth`.
2. Open **Terminal** in that folder and run:
   ```bash
   chmod +x run.sh "Family Wealth.command"
   ./run.sh
   ```
   The first run creates a Python virtual environment (about 30 seconds). After that, your browser opens at **http://127.0.0.1:8765**.
3. Next time, just double-click **`Family Wealth.command`**. If macOS blocks it the first time, right-click it, choose **Open**, then confirm.

You need Python 3.10 or newer. If `python3` is missing, run `xcode-select --install` or `brew install python`.

To stop the app, press `Ctrl+C` in the Terminal window. Stopping it also locks the vault.

## What's inside

| Section | What it does |
|---|---|
| **Dashboard** | Net worth and its trend, assets, liabilities, monthly EMI, stock P&L, allocation by asset class, upcoming payments and goal progress |
| **Family** | Net worth per member, plus a link to each member's own dashboard |
| **Assets** | Cash, FDs, mutual funds, gold, property, EPF/PPF/NPS, bonds, crypto, insurance, vehicles; each one valued automatically (see below) |
| **Stocks** | Indian, US and UAE holdings (NSE/BSE, NASDAQ/NYSE/ETF, DFM/ADX) and mutual funds: average cost, LTP, day change, P&L, weights, split by owner |
| **Broker Sync** | Zerodha and Fyers holdings and mutual funds, synced automatically |
| **Loans & EMI** | Overview with loan health and an AI plan; a **Payoff plan** built from your whole portfolio with safety checks and dated steps; per-loan details with a prepayment calculator, the full schedule and a log of prepayments |
| **Goals** | Target, date, progress (savings plus any linked assets), and the monthly saving needed at your expected return |
| **Cash flow** | Interest and payouts from deposits, month by month on a calendar |
| **Budget** | Monthly limits per category, spending against them, and statement import (CSV, Excel, PDF) with automatic categories |
| **Bills** | Recurring and one-off bills, EMIs and contributions, with reminders, auto-debit tracking and an overdue badge |
| **Insights** | Household health checks and stock health against the Nifty 50 / S&P 500 |
| **AI Advisor** | Questions answered from your own numbers by a local model, plus a loan affordability check |
| **Settings** | FX rates (manual or live), auto-lock, password change, encrypted backup, CSV export |

**Switches in the top bar**
- **Currency (AED / INR / USD):** shows everything in that currency. Tables still show each item's own currency too.
- **Family / member:** shows the whole family or one person on every page. A *Joint* item is split equally between members.
- **Light / Dark:** pick the theme you like.

## Automatic valuation

Every asset has a **"How is it valued?"** setting. It is filled in for you based on the asset class.

| Method | Use it for | How the value is worked out |
|---|---|---|
| **Live market price** | Gold (`XAU`), silver (`XAG`), crypto (`BTC-USD`, `ETH-USD`), ETFs, any Yahoo Finance ticker | quantity × live price. For gold: × karat ÷ 24 × (1 + premium %) |
| **Mutual fund NAV (India)** | Any Indian mutual fund | units × the latest official AMFI NAV. Search by fund name in the form |
| **Interest accrual** | FD, RD, EPF, PPF, bonds | principal grown by the rate and compounding up to today, stopping at maturity |
| **Yearly growth / depreciation** | Property (+5–8%), vehicles (−15%) | reference value × (1 + rate) for each year since the reference date |
| **Manual** | Bank balances, insurance, anything else | the value you type |

- **When prices update:** live prices, NAVs and FX rates refresh when you unlock, every 15 minutes while unlocked (change this in Settings), and whenever you click **↻ Prices** in the top bar. Stocks in all three markets update the same way.
- **Check before saving:** the **Check** button in the form confirms a symbol or scheme code works.
- **When a fetch fails:** the item shows a ⚠ marker and keeps its last known value.
- **Gold price:** it is international spot from COMEX futures, per gram. Indian retail is usually about 6–10% higher (import duty plus GST); enter that as *Premium %* if you want retail value.
- **Existing assets:** items created before this update are set to *Manual*. Edit each one and choose a method.

## Insights and the AI advisor

- **Insights** scores every stock on its own market behaviour over the past year (return against the Nifty 50 or S&P 500, 200-day trend, distance from the 52-week high), not on your buy price. It also reports emergency cover, EMI burden, savings rate, concentration and goal funding. Price history comes from Yahoo Finance, fetched slowly once a day; UAE stocks have no index comparison.
- **Payoff plan** (Loans & EMI page) works month by month across all your loans, in any of the three currencies. Spare money goes to the most expensive loan first, and each EMI freed by a closed loan moves to the next one. A loan is worth paying down when its rate is above what safe money earns: your best deposit rate in that currency, or 7% for INR, 4% for AED and 4.5% for USD. Expected returns are long-run defaults: about 11% for Indian equity and mutual funds, 10% for US stocks and 9% for UAE stocks.
- **Loan check** (AI Advisor page) shows what a new loan does to your EMIs, monthly surplus and emergency cover, and compares borrowing with using your own funds.
- **AI Advisor** answers questions from your real numbers. It runs on your Mac through [Ollama](https://ollama.com); nothing is sent to the internet. The app does the calculations and the model explains them.
- **Set-up:** enter income and expenses under Settings → Cash flow. For the chat: `brew install ollama`, `ollama serve`, then `ollama pull llama3.1:8b` (use `llama3.2:3b` on 8 GB Macs, a larger model on 32 GB+).
- The scores and verdicts are rule-based analysis, not regulated financial advice.

## Broker sync (Zerodha & Fyers)

Open **Broker Sync** in the sidebar. Stocks go to **Indian Stocks** and mutual funds to **Assets** (tagged ⇆). The sync runs when you unlock the app and then every 30 minutes; you can change the interval in Settings.

| | Zerodha | Fyers |
|---|---|---|
| App to create | developers.kite.trade → **Personal** app (free) | myapi.fyers.in → Create App (free) |
| Redirect URL to register | `http://127.0.0.1:8765/connect/zerodha` | `http://127.0.0.1:8765/connect/fyers` |
| What syncs | Demat stocks and ETFs; Coin mutual funds (if Zerodha's free app allows it) | Stocks and ETFs; mutual funds held in demat |
| Daily login? | Only to pick up buys and sells. Sessions end around 6 AM IST; prices keep updating from market data without it | **No**, if you save your PIN: the session renews itself for about 15 days |

- **Mutual fund prices:** each fund is matched to its AMFI scheme code, so its NAV keeps updating daily even after the broker session ends.
- **Sold holdings:** removed from the app on the next sync.
- **Duplicates:** stocks you added by hand earlier aren't touched. Delete any that now duplicate a synced holding; they are flagged ⚠.
- **Family accounts:** add one connection per account, e.g. another family member's Zerodha, and set *Whose account?*. Each needs its own developer app, created while logged in as that person.
- **Your keys:** the API secret, access tokens and PIN are stored only inside the encrypted vault. They are never sent to the browser or anywhere except the broker's own servers.
- **Port:** if you run the app on a different port, use that port in the redirect URLs too.

## How your data is protected

- **Encrypted at rest.** Everything is stored in one file, `vault.enc`, encrypted with **AES-256-GCM**. The key comes from your master password via **scrypt**, which is designed to be slow to brute-force. Your password is never stored.
- **No password recovery.** If you forget the master password, the data cannot be decrypted. Keep it in your password manager.
- **Local only.** The server listens on `127.0.0.1` only, so other devices on your Wi-Fi can't reach it. It also rejects requests from other hostnames and origins, which blocks DNS-rebinding attacks.
- **Auto-lock.** After 10 idle minutes (you can change this) the key is wiped from memory and you must unlock again. Three failed unlock attempts in a row trigger an increasing delay.
- **File permissions.** The vault and backups are readable only by your macOS user (`chmod 600` for files, `700` for the folder).
- **Backups.** An encrypted backup is made automatically at most once an hour, and the last 30 are kept. You can also download one in Settings. These files are safe to keep on iCloud Drive or a USB stick.
- **Network use.** The app only connects to Yahoo Finance, TradingView's scanner feed (Abu Dhabi stocks), xaus.com, gold-api.com, CoinGecko (prices), api.mfapi.in / amfiindia.com (NAVs), open.er-api.com (FX), and — if you connect them — Zerodha and Fyers. It sends only ticker symbols, scheme codes and currency codes — never your quantities, values or names. Charts and fonts are bundled, so there are no CDN calls. To turn price updates off, set auto-update to 0 in Settings.

**Data location:** `~/Library/Application Support/FamilyWealth/`

**Restore a backup:** stop the app, replace `vault.enc` with the backup file (rename it to `vault.enc`), then start the app again.

For extra protection, turn on FileVault in System Settings → Privacy & Security.

## Tips

- **Stock prices:** Indian tickers are fetched as `SYMBOL.NS` (or `.BO` for BSE), and UAE tickers as `SYMBOL.AE`. If a holding shows ⚠, set **Yahoo symbol override** on it.
- **Loans:** enter the principal, rate, tenure and **first EMI date**, plus the **rate type** (floating or fixed) and any **prepayment charge** so the advice is accurate.
- **Prepayments:** use **Log prepayment** and say whether the lender kept the EMI (shorter loan) or lowered it. The balance, schedule and end date update from that date, and you can undo the last one. If the rate changes, edit the loan and enter the **Actual outstanding** from your statement.
- **Credit cards:** choose type *Credit card*, set principal to 0, and enter the due amount as both *Actual outstanding* and *EMI*.
- **Goals:** in any asset or holding, set **Earmarked for goal** so its value counts toward that goal.
- **Net-worth trend:** one snapshot is saved per day whenever you open or edit the app, so the chart fills in over time.

## Options

```bash
FW_PORT=9000 ./run.sh                       # use a different port
FW_DATA_DIR=~/Documents/fw-vault ./run.sh    # store the vault somewhere else
```

## Project layout

```
backend/app.py       API server, security checks, background refresh
backend/pricing.py   price sources: Yahoo Finance, AMFI NAV, FX
backend/insights.py  stock health, household findings, loan check, AI context
backend/payoff.py    whole-portfolio loan review and payoff plan
backend/ai.py        local Ollama client (loopback only)
backend/brokers.py   Zerodha Kite Connect + Fyers API v3 login and holdings sync
backend/vault.py     encryption (AES-256-GCM + scrypt), atomic saves, backups
backend/finance.py   currency conversion, loan amortisation, goal maths, summaries
backend/statements.py bank / card statement import (CSV, Excel, PDF) and categories
static/              dashboard UI (vanilla JS + bundled Chart.js); loans.js is the Loans & EMI page
```

## Security and privacy

- **Local only:** the server binds to `127.0.0.1`, rejects any other `Host` or `Origin` header (blocks DNS rebinding and cross-site requests), and needs a per-session token sent in a header on every `/api` call.
- **Encrypted at rest:** one AES-256-GCM vault, key derived with scrypt, never written to disk. Files are `0600` in a `0700` folder. Backups are encrypted copies.
- **Brute force:** repeated wrong passwords are delayed with growing waits.
- **Browser hardening:** strict Content-Security-Policy (own scripts, fonts and styles only, no inline scripts, no framing), `no-store` on pages and API responses, no referrer, no camera, microphone or location. The UI font is bundled, so nothing is loaded from a third party.
- **What leaves your Mac:** only look-ups for prices, fund NAVs and FX rates (ticker symbols, scheme codes, currency codes) and, if you connect them, calls to Zerodha or Fyers. Quantities, values, names, loans and goals are never sent. The AI advisor talks to Ollama on `127.0.0.1` only.
- **Broker secrets** (API secret, PIN, tokens) live inside the encrypted vault and are never returned by the API.
- **Not covered:** someone with your unlocked Mac and an open session can see the data. Keep auto-lock on, and use FileVault for the disk.
