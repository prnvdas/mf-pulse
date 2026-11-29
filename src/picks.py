"""Weekly ideas: five crypto coins and five Indian stocks that screen best for upside, with the reasons, the risks and a
running track record of how earlier picks did.  ->  docs/data/picks.json (+ docs/data/crypto.json for the ticker)

READ THIS FIRST. Nobody can reliably pick multibaggers in advance, and this does not claim to. It is a transparent,
rules-based screen over public data (CoinGecko for crypto; Yahoo Finance prices and fundamentals for the Nifty 500):
it ranks assets that are already showing strength and have room left, then lists exactly which numbers earned the
rank. Most screened names will not multiply; some will fall hard. The track record (every week's picks scored against
Bitcoin and the Nifty 500 once they are 4+ weeks old) is there so you can see, with evidence, whether the screen
deserves any trust at all. It is not investment advice.

    python src/picks.py            # crypto + stocks + your quality screen
    python src/picks.py --crypto   # only one part
    python src/picks.py --stocks
    python src/picks.py --quality
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import math
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import requests
import yfinance as yf

from common import CONFIG, load_holdings, load_portfolio, now_ist, read_json, write_json

CG = "https://api.coingecko.com/api/v3"
NIFTY500_URL = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
PICKS = 5
HISTORY_KEEP = 60                                    # weekly snapshots kept for the track record


# ------------------------------------------------------------------------------------------------ helpers
def pct_rank(s: pd.Series) -> pd.Series:
    return s.rank(pct=True).fillna(0.5)


def fnum(x) -> float | None:
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def cg(path: str, **params):
    for attempt in range(4):
        try:
            r = requests.get(CG + path, params=params, headers=UA, timeout=30)
            if r.status_code == 429:
                time.sleep(25)
                continue
            r.raise_for_status()
            return r.json()
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] coingecko {path} attempt {attempt + 1}: {exc}", file=sys.stderr)
            time.sleep(4)
    return None


def human(n: float) -> str:
    return f"${n / 1e9:.1f}B" if n >= 1e9 else f"${n / 1e6:.0f}M"


# ------------------------------------------------------------------------------------------------ crypto
EXCLUDE_NAME = re.compile(r"wrapped|staked|bridged|peg|\busd|usd\b|tether|stable|restaked|liquid staking|\bwbtc\b|\bsteth\b|\bweth\b", re.I)


def crypto_universe() -> tuple[list[dict], dict]:
    """Top coins by market cap, minus stablecoins, wrapped/staked/bridged copies and memecoins."""
    rows = cg("/coins/markets", vs_currency="usd", order="market_cap_desc", per_page=250, page=1, price_change_percentage="7d,30d,200d,1y", sparkline="false")
    if not rows:
        return [], {}
    skip: set[str] = set()
    for cat in ("stablecoins", "wrapped-tokens", "liquid-staking-tokens", "meme-token"):
        time.sleep(3)
        part = cg("/coins/markets", vs_currency="usd", category=cat, order="market_cap_desc", per_page=250, page=1)
        skip |= {c["id"] for c in (part or [])}
    return [c for c in rows if c["id"] not in skip and not EXCLUDE_NAME.search(f"{c['id']} {c['name']} {c['symbol']}")], {c["id"]: c for c in rows}


def crypto_picks(prev_btc: dict) -> dict | None:
    universe, everything = crypto_universe()
    if not universe:
        return None
    btc = everything.get("bitcoin") or {}
    b30, b200 = fnum(btc.get("price_change_percentage_30d_in_currency")) or 0.0, fnum(btc.get("price_change_percentage_200d_in_currency")) or 0.0
    df = pd.DataFrame([{
        "id": c["id"], "symbol": str(c["symbol"]).upper(), "name": c["name"], "rank": c.get("market_cap_rank"), "price": fnum(c.get("current_price")),
        "mcap": fnum(c.get("market_cap")), "vol": fnum(c.get("total_volume")), "ath": fnum(c.get("ath")), "ath_chg": fnum(c.get("ath_change_percentage")),
        "ath_date": c.get("ath_date"), "d1": fnum(c.get("price_change_percentage_24h")), "d7": fnum(c.get("price_change_percentage_7d_in_currency")),
        "d30": fnum(c.get("price_change_percentage_30d_in_currency")), "d200": fnum(c.get("price_change_percentage_200d_in_currency")),
        "y1": fnum(c.get("price_change_percentage_1y_in_currency"))} for c in universe])
    n_all = len(df)
    df = df.dropna(subset=["price", "mcap", "vol", "d30", "d200", "ath_chg"])
    df = df[(df["rank"] <= 150) & (df["mcap"] >= 1e9) & (df["vol"] / df["mcap"] >= 0.01)]
    df = df[(df["d200"] > -20) & (df["d30"] > -15)]                       # not a falling knife
    if len(df) < PICKS:
        return None
    df["rs30"], df["rs200"] = df["d30"] - b30, df["d200"] - b200
    df["room"] = (-df["ath_chg"]).clip(0, 85)
    df["liq"] = df["vol"] / df["mcap"]
    df["small"] = -np.log(df["mcap"])                                      # smaller coins have more room to multiply (and more risk)
    heat = (df["d7"].fillna(0) > 60) | (df["d30"] > 150)                   # already vertical: chasing it is how people lose money
    df["score"] = (0.30 * pct_rank(df["rs200"]) + 0.25 * pct_rank(df["rs30"]) + 0.15 * pct_rank(df["small"])
                   + 0.15 * pct_rank(df["room"]) + 0.10 * pct_rank(df["liq"]) + 0.05 * pct_rank(-df["d7"].abs())) * 100
    df.loc[heat, "score"] -= 15
    out = []
    for _, r in df.sort_values("score", ascending=False).head(PICKS).iterrows():
        why = [f"{r['d200']:+.0f}% over 200 days against Bitcoin's {b200:+.0f}%: it has been beating the market, not just riding it",
               f"{r['d30']:+.0f}% in 30 days (Bitcoin {b30:+.0f}%)",
               f"Market cap {human(r['mcap'])}, rank #{int(r['rank'])}: " + ("small enough to grow a lot, big enough to be liquid" if r["mcap"] < 2.5e10 else "large, so the upside is more limited"),
               f"{r['room']:.0f}% below its all-time high" + (f" of ${r['ath']:,.4g}" if r["ath"] else ""),
               f"Trades about {human(r['vol'])} a day ({r['liq'] * 100:.0f}% of its size): easy to buy and sell"]
        risk = ["Coins this size routinely fall 60-80% in a bad market; only money you can lose entirely belongs here"]
        if r["d30"] > 60:
            risk.append(f"Already up {r['d30']:.0f}% in a month: some of the move may be done")
        if r["room"] >= 75:
            risk.append("Far below its high: ask why before assuming it will come back")
        if r["mcap"] < 3e9:
            risk.append("Small market cap: thinner markets, bigger swings, higher failure risk")
        out.append({"id": r["id"], "symbol": r["symbol"], "name": r["name"], "price_usd": r["price"], "rank": int(r["rank"]), "mcap_usd": r["mcap"], "score": round(float(r["score"]), 1),
                    "d30": round(r["d30"], 1), "d200": round(r["d200"], 1), "y1": None if pd.isna(r["y1"]) else round(r["y1"], 1), "why": why[:4], "risk": risk[:3]})
    majors = {k: {"usd": fnum(everything[k].get("current_price")), "chg": fnum(everything[k].get("price_change_percentage_24h"))} for k in ("bitcoin", "ethereum") if k in everything}
    return {"picks": out, "screened": n_all, "eligible": int(len(df)), "bitcoin": {"price": fnum(btc.get("current_price")), "d30": b30, "d200": b200}, "majors": majors,
            "prices": {c["id"]: fnum(c.get("current_price")) for c in everything.values()}}


# ------------------------------------------------------------------------------------------------ stocks
def nifty500() -> pd.DataFrame:
    """Nifty 500 constituents (symbol, name, industry) from NSE; last good copy cached; funds' own holdings as a last resort."""
    cache = CONFIG / "universe_nifty500.csv"
    try:
        r = requests.get(NIFTY500_URL, headers=UA, timeout=30)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        df = df.rename(columns={"Company Name": "name", "Industry": "industry", "Symbol": "symbol"})[["symbol", "name", "industry"]]
        if len(df) > 300:
            df.to_csv(cache, index=False)
            return df
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] NSE Nifty 500 list: {exc}", file=sys.stderr)
    if cache.exists():
        return pd.read_csv(cache)
    seen, rows = set(), []
    for f in load_portfolio()["funds"]:
        for h in load_holdings(f["id"]).get("holdings") or []:
            sym = str(h["ticker"]).replace(".NS", "")
            if sym not in seen:
                seen.add(sym)
                rows.append({"symbol": sym, "name": h["name"], "industry": ""})
    return pd.DataFrame(rows)


def stock_info(sym: str) -> dict | None:
    for attempt in range(4):
        try:
            i = yf.Ticker(sym + ".NS").info
            if not i or i.get("marketCap") is None:
                return None
            return {"symbol": sym, "mcap": fnum(i.get("marketCap")), "pe": fnum(i.get("trailingPE")), "roe": fnum(i.get("returnOnEquity")), "rg": fnum(i.get("revenueGrowth")),
                    "eg": fnum(i.get("earningsGrowth")), "de": fnum(i.get("debtToEquity")), "margin": fnum(i.get("profitMargins")), "price": fnum(i.get("currentPrice") or i.get("regularMarketPrice"))}
        except Exception as exc:  # noqa: BLE001
            if "Rate" in repr(exc) or "429" in repr(exc):
                time.sleep(8 * (attempt + 1))
                continue
            return None
    return None


def held_share(fund_values: dict, symbol: str) -> float:
    """What share of your portfolio sits in this stock through your funds (fund value x its weight there)."""
    tot = sum(fund_values.values()) or 1.0
    amt = 0.0
    for fid, val in fund_values.items():
        for h in load_holdings(fid).get("holdings") or []:
            if str(h["ticker"]).replace(".NS", "") == symbol:
                amt += val * float(h["weight_pct"]) / 100
    return amt / tot * 100


def stock_picks() -> dict | None:
    uni = nifty500()
    if len(uni) < 50:
        return None
    syms = list(uni["symbol"])
    px = yf.download([s + ".NS" for s in syms], period="14mo", interval="1d", group_by="ticker", progress=False, threads=True, auto_adjust=False, timeout=90)
    rows = []
    for s in syms:                                                      # price-based tests first: they need no per-stock request
        try:
            c, v = px[s + ".NS"]["Close"].dropna(), px[s + ".NS"]["Volume"].dropna()
        except Exception:  # noqa: BLE001
            continue
        if len(c) < 200:
            continue
        last = float(c.iloc[-1])
        rows.append({"symbol": s, "last": last, "m6": (last / float(c.iloc[-126]) - 1) * 100, "m12_1": (float(c.iloc[-21]) / float(c.iloc[-252]) - 1) * 100 if len(c) > 252 else np.nan,
                     "dma200": float(c.tail(200).mean()), "hi": float(c.tail(252).max()), "value_cr": float((c.tail(60) * v.tail(60)).mean()) / 1e7})
    pre = pd.DataFrame(rows)
    n_all = len(pre)
    pre = pre[(pre["last"] > pre["dma200"]) & (pre["m6"] > 0) & (pre["last"] >= 0.70 * pre["hi"]) & (pre["value_cr"] >= 3)]
    print(f"[info] stocks: {n_all} priced; {len(pre)} are in an uptrend, near their highs and liquid: fetching fundamentals for those")
    with ThreadPoolExecutor(max_workers=4) as pool:
        info = [x for x in pool.map(stock_info, list(pre["symbol"])) if x]
    df = pre.merge(pd.DataFrame(info), on="symbol").merge(uni, on="symbol")
    df["price"] = df["price"].fillna(df["last"])
    df["eg"] = df["eg"].clip(upper=1.0)                                 # one-off base effects (+900%) must not dominate the growth rank
    df["rg"] = df["rg"].clip(upper=1.0)
    df["mcap_cr"] = df["mcap"] / 1e7
    fin = df["industry"].fillna("").str.contains("Financial", case=False)
    ok = (df["mcap_cr"].between(2000, 80000) & df["pe"].between(0.1, 100) & ((df["roe"] >= 0.12) | (df["roe"].isna() & (df["margin"] >= 0.08))) & ((df["de"].fillna(0) <= 120) | fin) & (df["rg"].fillna(0) >= 0.10) & (df["eg"].fillna(0) >= 0.10))
    print(f"[info] stocks: fundamentals for {len(df)}; passing size {int(df['mcap_cr'].between(2000, 80000).sum())}, roe {int((df['roe'] >= 0.12).sum())} (missing {int(df['roe'].isna().sum())}), "
          f"revenue growth {int((df['rg'].fillna(0) >= 0.10).sum())}, earnings growth {int((df['eg'].fillna(0) >= 0.10).sum())}, ALL {int(ok.sum())}")
    df = df[ok].copy()
    if len(df) < PICKS:
        return None
    df["peg"] = (df["pe"] / (df["eg"].clip(lower=0.05) * 100)).clip(0.1, 5)
    df["score"] = (0.30 * (pct_rank(df["eg"]) + pct_rank(df["rg"])) / 2 + 0.20 * (pct_rank(df["roe"]) + pct_rank(df["margin"])) / 2
                   + 0.25 * (pct_rank(df["m6"]) + pct_rank(df["m12_1"])) / 2 + 0.15 * pct_rank(-df["peg"]) + 0.10 * pct_rank(-np.log(df["mcap_cr"]))) * 100
    state = read_json("state.json", {})
    fund_values = {f["id"]: (state.get(f["id"], {}).get("units") or 0) * (state.get(f["id"], {}).get("last_nav") or 0) for f in load_portfolio()["funds"]}
    out = []
    for _, r in df.sort_values("score", ascending=False).head(PICKS).iterrows():
        near = (1 - r["last"] / r["hi"]) * 100
        why = [f"Earnings growing {'100%+' if r['eg'] >= 1 else format(r['eg'] * 100, '.0f') + '%'} and revenue {'100%+' if r['rg'] >= 1 else format(r['rg'] * 100, '.0f') + '%'} a year",
               (f"Return on equity {r['roe'] * 100:.0f}%, profit margin " if pd.notna(r["roe"]) else "Profit margin ") + f"{r['margin'] * 100:.0f}%" + (f", debt/equity {r['de'] / 100:.2f}" if pd.notna(r["de"]) and not pd.isna(r["de"]) else ""),
               f"Valuation: P/E {r['pe']:.0f}, about {r['peg']:.1f}x its earnings growth (lower is cheaper for the growth)",
               f"Price {r['m6']:+.0f}% in six months, above its 200-day average and {near:.0f}% below its 52-week high: the market is already agreeing",
               f"Market cap about ₹{r['mcap_cr']:,.0f} cr: " + ("small/mid size, room to grow" if r["mcap_cr"] < 30000 else "mid/large size")]
        risk = ["Small and mid-cap stocks can fall 40-60% in a weak market, and quickly"]
        if r["pe"] > 40:
            risk.append(f"P/E of {r['pe']:.0f} already prices in a lot of growth")
        if r["m6"] > 60:
            risk.append(f"Up {r['m6']:.0f}% in six months: a pullback is likely at some point")
        risk.append("Yahoo's fundamentals can lag the latest quarterly results by weeks: read the filings before acting")
        mine = held_share(fund_values, r["symbol"])
        out.append({"symbol": r["symbol"], "name": r["name"], "industry": r["industry"], "price": round(r["price"], 2), "mcap_cr": round(r["mcap_cr"]), "score": round(float(r["score"]), 1),
                    "m6": round(r["m6"], 1), "pe": round(r["pe"], 1), "roe_pct": None if pd.isna(r["roe"]) else round(r["roe"] * 100, 1), "eg_pct": round(r["eg"] * 100, 1), "held_pct": round(mine, 2), "why": why[:4], "risk": risk[:3]})
    return {"picks": out, "screened": n_all, "eligible": int(len(df)), "prices": {r["symbol"]: round(r["last"], 2) for r in rows}}


# ------------------------------------------------------------------------------------------------ quality screen (your own rules)
# Your Screener.in query, checked rule by rule against each company's public Screener page (consolidated figures, as that
# page shows them). Screener's query tool needs a login, so Yahoo's bulk screener makes the first cut by size and P/E, kept
# wider than the rules so Yahoo's slightly different figures don't drop a stock that Screener would pass.
QUALITY_RULES = [("mcap", "Market cap over ₹250 cr", lambda f: f["mcap"] > 250), ("mcap", "Market cap under ₹15,000 cr", lambda f: f["mcap"] < 15000),
                 ("roce", "ROCE over 20%", lambda f: f["roce"] > 20), ("roce3", "3-year average ROCE over 18%", lambda f: f["roce3"] > 18),
                 ("de", "Debt to equity under 0.5", lambda f: f["de"] < 0.5), ("sales3", "Sales growth over 3 years above 15% a year", lambda f: f["sales3"] > 15),
                 ("profit3", "Profit growth over 3 years above 18% a year", lambda f: f["profit3"] > 18), ("pe", "P/E under 25", lambda f: 0 < f["pe"] < 25),
                 ("peg", "PEG under 1.2", lambda f: f["peg"] < 1.2), ("promoter", "Promoters hold over 50%", lambda f: f["promoter"] > 50),
                 ("fcf3", "Free cash flow over the last 3 years above zero", lambda f: f["fcf3"] > 0)]
SCREENER = "https://www.screener.in/company/{}/{}"                     # consolidated/ first; "" is the standalone page


def quality_pass(f: dict) -> bool:
    return all(f.get(k) is not None and test(f) for k, _, test in QUALITY_RULES)        # a missing figure fails its rule


def quality_candidates() -> list[dict] | None:
    """NSE stocks of ₹200-18,000 cr with a P/E of 0-30 on Yahoo, in one bulk request (250 a page)."""
    q = yf.EquityQuery("and", [yf.EquityQuery("eq", ["exchange", "NSI"]), yf.EquityQuery("btwn", ["intradaymarketcap", 2.0e9, 1.8e11]),
                               yf.EquityQuery("btwn", ["peratio.lasttwelvemonths", 0, 30])])
    out, off = [], 0
    try:
        while True:
            r = yf.screen(q, size=250, offset=off, sortField="intradaymarketcap", sortAsc=True)
            page = r.get("quotes") or []
            out += page
            off += 250
            if len(page) < 250 or off >= (r.get("total") or 0):
                break
    except Exception as exc:  # noqa: BLE001
        print(f"::warning title=quality screen::Yahoo's bulk screener failed: {exc}", file=sys.stderr)
        return None
    return [{"symbol": x["symbol"].removesuffix(".NS"), "name": x.get("longName") or x.get("shortName") or x["symbol"], "industry": x.get("industry") or "",
             "price": fnum(x.get("regularMarketPrice"))} for x in out if str(x.get("symbol", "")).endswith(".NS")]


def _num(txt) -> float | None:
    t = str(txt).replace(",", "").replace("%", "").strip()
    return fnum(t) if t else None


def screener_figures(html: str) -> dict | None:
    """The numbers your rules need, from a Screener company page; None for any that is missing."""
    from bs4 import BeautifulSoup
    b = BeautifulSoup(html, "lxml")
    top = {li.select_one(".name").get_text(" ", strip=True): _num(li.select_one(".number").get_text()) for li in b.select("#top-ratios li") if li.select_one(".name") and li.select_one(".number")}

    def row(section: str, label: str) -> list[float]:
        t = b.select_one(f"section#{section} table")                    # the first table: quarterly shareholding, yearly everything else
        for tr in (t.select("tbody tr") if t else []):
            tds = tr.select("td")
            if tds and tds[0].get_text(" ", strip=True).startswith(label):
                return [x for x in (_num(td.get_text()) for td in tds[1:]) if x is not None]
        return []

    def growth(title: str) -> float | None:
        for t in b.select("table.ranges-table"):
            cells = [c.get_text(" ", strip=True) for c in t.select("tr")]
            if cells and cells[0] == title:
                return next((_num(c.split(":", 1)[1]) for c in cells if c.startswith("3 Years:")), None)
        return None

    roce, fcf, prom = row("ratios", "ROCE %"), row("cash-flow", "Free Cash Flow"), row("shareholding", "Promoters")
    cap, res, debt = row("balance-sheet", "Equity Capital"), row("balance-sheet", "Reserves"), row("balance-sheet", "Borrowings")
    eq = cap[-1] + res[-1] if cap and res else None
    f = {"mcap": top.get("Market Cap"), "price": top.get("Current Price"), "pe": top.get("Stock P/E"), "roce": top.get("ROCE"),
         "roce3": sum(roce[-3:]) / 3 if len(roce) >= 3 else None, "de": debt[-1] / eq if debt and eq and eq > 0 else None,
         "sales3": growth("Compounded Sales Growth"), "profit3": growth("Compounded Profit Growth"), "promoter": prom[-1] if prom else None,
         "fcf3": sum(fcf[-3:]) if len(fcf) >= 3 else None}
    f["peg"] = f["pe"] / f["profit3"] if f["pe"] and f["profit3"] and f["profit3"] > 0 else None   # P/E ÷ 3-year profit growth
    return f if f["mcap"] else None


def quality_picks() -> dict | None:
    cands = quality_candidates()
    if not cands:
        return None
    s = requests.Session()
    s.headers.update(UA)
    passed, read, misses = [], 0, 0
    for c in cands:
        f = None
        for view in ("consolidated/", ""):                              # a company with no subsidiaries has a blank consolidated page
            html = None
            for attempt in range(3):
                try:
                    r = s.get(SCREENER.format(c["symbol"], view), timeout=30)
                    if r.status_code == 429:
                        time.sleep(30 * (attempt + 1))
                        continue
                    if r.status_code == 200:
                        html = r.text
                    break
                except requests.RequestException:
                    time.sleep(5)
            time.sleep(1.0)                                             # one page a second or so: polite to Screener
            f = screener_figures(html) if html else None
            if f:
                break
        if not f:
            misses += 1
            if misses >= 40 and not read:
                print("::warning title=quality screen::Screener.in pages could not be read (blocked or changed); quality screen skipped", file=sys.stderr)
                return None
            continue
        read += 1
        if quality_pass(f):
            passed.append({**c, **f, "price": c["price"] or f["price"]})
    print(f"[info] quality: {len(cands)} candidates from Yahoo, {read} Screener pages read, {len(passed)} pass every rule")
    if misses:
        print(f"::warning title=quality screen::{misses} of {len(cands)} Screener pages could not be read; those stocks were not checked", file=sys.stderr)
    state = read_json("state.json", {})
    fund_values = {f["id"]: (state.get(f["id"], {}).get("units") or 0) * (state.get(f["id"], {}).get("last_nav") or 0) for f in load_portfolio()["funds"]}
    out = []
    for p in sorted(passed, key=lambda p: p["peg"]):                   # cheapest for its growth first
        out.append({"symbol": p["symbol"], "name": p["name"], "industry": p["industry"], "price": p["price"], "mcap_cr": round(p["mcap"]), "pe": round(p["pe"], 1), "peg": round(p["peg"], 2),
                    "held_pct": round(held_share(fund_values, p["symbol"]), 2),
                    "why": [f"ROCE {p['roce']:.0f}% (3-year average {p['roce3']:.0f}%): it earns well on the money in the business",
                            f"Sales up {p['sales3']:.0f}% and profit {p['profit3']:.0f}% a year over 3 years",
                            f"P/E {p['pe']:.1f}, PEG {p['peg']:.2f} (P/E ÷ 3-year profit growth: lower is cheaper for the growth)",
                            f"Debt/equity {p['de']:.2f}, free cash flow ₹{p['fcf3']:,.0f} cr over 3 years, promoters hold {p['promoter']:.1f}%"], "risk": []})
    return {"picks": out, "screened": len(cands), "read": read, "eligible": len(out),
            "risk": ["Small companies can fall 40-60% in a weak market, and can be hard to sell in a hurry",           # the same for every name, so said once
                     "Promoter pledges were not checked (no free source could be confirmed): look at the latest shareholding filing",
                     "Screener's figures come from the last annual report and quarterly filings: read them before acting"]}


# ------------------------------------------------------------------------------------------------ track record
def last_close(ticker: str) -> float | None:
    try:
        c = yf.download(ticker, period="5d", interval="1d", progress=False, auto_adjust=False, timeout=30)["Close"].dropna()
        return float(c.iloc[-1].iloc[0] if hasattr(c.iloc[-1], "iloc") else c.iloc[-1])
    except Exception:  # noqa: BLE001
        return None


def track_record(history: list[dict], crypto_now: dict, stock_now: dict, nifty_now: float | None, btc_now: float | None) -> dict:   # stock_now also prices the quality screen
    """Every earlier week's picks, marked to today's prices against Bitcoin / the Nifty 500 over the same stretch."""
    rows = []
    for h in history:
        try:
            age = (now_ist().date() - dt.date.fromisoformat(str(h.get("generated_at") or h["week_of"])[:10])).days
        except (KeyError, ValueError):
            continue
        for kind, key, now, bench_then, bench_now, bname in (("crypto", "crypto", crypto_now, (h.get("bench") or {}).get("btc"), btc_now, "Bitcoin"),
                                                           ("stock", "stocks", stock_now, (h.get("bench") or {}).get("nifty500"), nifty_now, "Nifty 500"),
                                                           ("quality", "quality", stock_now, (h.get("bench") or {}).get("nifty500"), nifty_now, "Nifty 500")):
            rets = []
            for p in h.get(key, []):
                cur = now.get(p.get("id") or p.get("symbol"))
                if cur and p.get("price"):
                    rets.append((cur / p["price"] - 1) * 100)
            if rets and bench_then and bench_now:
                bench = (bench_now / bench_then - 1) * 100
                rows.append({"week_of": h["week_of"], "kind": kind, "age_days": age, "avg_pct": round(float(np.mean(rets)), 1), "bench_pct": round(bench, 1), "bench": bname,
                             "beat": int(sum(r > bench for r in rets)), "n": len(rets)})
    mature = [r for r in rows if r["age_days"] >= 28]
    summ = {}
    for kind in ("crypto", "stock", "quality"):
        m = [r for r in mature if r["kind"] == kind]
        if m:
            summ[kind] = {"weeks": len(m), "avg_pct": round(float(np.mean([r["avg_pct"] for r in m])), 1), "bench_pct": round(float(np.mean([r["bench_pct"] for r in m])), 1),
                          "beat": int(sum(r["beat"] for r in m)), "n": int(sum(r["n"] for r in m))}
    return {"rows": sorted(rows, key=lambda r: (r["week_of"], r["kind"]))[-24:], "summary": summ}


# ------------------------------------------------------------------------------------------------ main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--crypto", action="store_true")
    ap.add_argument("--stocks", action="store_true")
    ap.add_argument("--quality", action="store_true")
    args = ap.parse_args()
    both = not (args.crypto or args.stocks or args.quality)
    ts = now_ist()
    prev = read_json("picks.json", {}) or {}
    history = read_json("picks_history.json", []) or []

    crypto = crypto_picks({}) if (both or args.crypto) else None
    stocks = stock_picks() if (both or args.stocks) else None
    quality = quality_picks() if (both or args.quality) else None
    if not crypto and not stocks and not quality:
        sys.exit("[error] neither screen produced picks; nothing written")

    week_of = (ts.date() - dt.timedelta(days=ts.weekday())).isoformat()            # the Monday of this week
    nifty_now = last_close("^CRSLDX")
    btc_now = (crypto or {}).get("bitcoin", {}).get("price")
    crypto_now = (crypto or {}).get("prices", {})
    stock_now = (stocks or {}).get("prices", {})
    # earlier picks that fell out of the screened universe still need a price to be scored
    need_c = {p["id"] for h in history for p in h.get("crypto", [])} - set(crypto_now)
    if need_c:
        extra = cg("/simple/price", ids=",".join(sorted(need_c)), vs_currencies="usd") or {}
        crypto_now = {**crypto_now, **{k: v.get("usd") for k, v in extra.items()}}
    for h in history:
        for p in h.get("stocks", []) + h.get("quality", []):
            if p["symbol"] not in stock_now:
                px = last_close(p["symbol"] + ".NS")
                if px:
                    stock_now[p["symbol"]] = px
    record = track_record([h for h in history if h.get("week_of") != week_of], crypto_now, stock_now, nifty_now, btc_now)

    snap = {"week_of": week_of, "generated_at": ts.isoformat(),
            "crypto": [{"id": p["id"], "symbol": p["symbol"], "price": p["price_usd"]} for p in (crypto or {}).get("picks", [])],
            "stocks": [{"symbol": p["symbol"], "price": p["price"]} for p in (stocks or {}).get("picks", [])],
            "quality": [{"symbol": p["symbol"], "price": p["price"]} for p in (quality or {}).get("picks", [])],
            "bench": {"btc": btc_now, "nifty500": nifty_now}}
    history = [h for h in history if h.get("week_of") != week_of] + [snap]
    write_json("picks_history.json", history[-HISTORY_KEEP:])

    def strip(d):
        return None if not d else {k: v for k, v in d.items() if k not in ("prices", "majors")}
    write_json("picks.json", {"generated_at": ts.isoformat(), "week_of": week_of,
                              "crypto": strip(crypto) or prev.get("crypto"), "stocks": strip(stocks) or prev.get("stocks"), "track_record": record,
                              "quality": {**quality, "week_of": week_of} if quality else prev.get("quality"),
                              "method": {"crypto": "Top 150 coins by size, minus stablecoins, wrapped/staked copies and memecoins; market cap over $1B; liquid; not in free fall. Ranked on strength against Bitcoin over 200 and 30 days (55%), smallness (15%), distance below the all-time high (15%), liquidity (10%), calm last week (5%); coins that are already vertical lose points.",
                                         "stocks": "Nifty 500 stocks with market cap ₹2,000-80,000 cr, tradable (₹3 cr+ a day), profitable with a P/E under 100, return on equity 12%+ (or, where Yahoo has no figure, a 8%+ profit margin), modest debt, earnings and revenue growing 10%+ (growth capped at 100% so one-off jumps don't dominate), above the 200-day average, up over six months and within 30% of the 52-week high. Ranked on growth (30%), momentum (25%), quality (20%), growth-adjusted valuation (15%) and smallness (10%).",
                                         "quality": "Your own Screener.in rules, every one required: " + "; ".join(t for _, t, _ in QUALITY_RULES) + "; no pledged promoter shares (not checked: no free source could be confirmed). "
                                                    "Figures are Screener's consolidated ones (standalone for companies with no subsidiaries); PEG is worked out as P/E ÷ 3-year profit growth, and debt to equity from the latest balance sheet. "
                                                    "Yahoo first narrows the field to NSE stocks of ₹200-18,000 cr with a P/E of 0-30. Every stock that passes is listed, cheapest for its growth (lowest PEG) first."}})
    if crypto and crypto.get("majors"):
        write_json("crypto.json", {"generated_at": ts.isoformat(), "majors": crypto["majors"]})
    for p in (crypto or {}).get("picks", []):
        print(f"[crypto] {p['symbol']:<8} score {p['score']:>5}  200d {p['d200']:+.0f}%  mcap {human(p['mcap_usd'])}")
    for p in (stocks or {}).get("picks", []):
        print(f"[stock ] {p['symbol']:<12} score {p['score']:>5}  6m {p['m6']:+.0f}%  P/E {p['pe']}  mcap ₹{p['mcap_cr']:,} cr")
    for p in (quality or {}).get("picks", []):
        print(f"[qualty] {p['symbol']:<12} PEG {p['peg']:<5} P/E {p['pe']}  mcap ₹{p['mcap_cr']:,} cr")


if __name__ == "__main__":
    main()
