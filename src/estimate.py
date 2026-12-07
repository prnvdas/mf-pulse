"""Estimate today's NAV move for each fund from live prices of its holdings.

The model, per fund:

    tracked_move  = SUM(weight_i * pct_change_i) / SUM(weight_i)
    tail_move     = benchmark index pct_change        (tail_model: benchmark)
    nav_move      = tracked_w * tracked_move
                  + tail_w    * tail_move
                  + cash_w    * 0
                  - daily TER accrual

Coverage (tracked_w) is reported alongside every number, because a 40%-covered
estimate and a 90%-covered estimate deserve very different levels of trust.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import time
import urllib.parse

import requests
import pandas as pd
import yfinance as yf

from common import (
    IST,
    special_session,
    is_market_window,
    session_end,
    load_holdings,
    load_portfolio,
    now_ist,
    read_json,
    write_json,
)


# Shown in the dashboard's news ticker. fast_info is used because Yahoo's
# daily history for the large-midcap index holds only one bar,
# but it still reports the latest level and the previous close for them.
INDICES = [
    ("Sensex", "^BSESN"),
    ("Nifty 50", "^NSEI"),
    ("Nifty Smallcap 250", "NIFTYSMLCAP250.NS"),
    ("Nifty LargeMidcap 250", "NIFTY_LARGEMID250.NS"),
]


def chart_quote(ticker: str) -> dict | None:
    """Yahoo's chart feed for one symbol: last price, the previous session's close and the time of the last trade."""
    try:
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}", params={"interval": "1m", "range": "1d"},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        m = r.json()["chart"]["result"][0]["meta"]
        return {"level": float(m["regularMarketPrice"]), "prev": float(m["chartPreviousClose"]), "t": dt.datetime.fromtimestamp(m["regularMarketTime"], IST)}
    except Exception:  # noqa: BLE001
        return None


def quote_time(ticker: str) -> str | None:
    """When Yahoo last had a trade for this symbol (ISO, IST). Lets the page say "previous close" instead of passing off
    yesterday's level as live when a feed (the Sensex one is the usual culprit) is late to start the day."""
    q = chart_quote(ticker)
    return q["t"].isoformat() if q else None


NSE_INDEX_NAMES = {"Nifty 50": "nifty 50", "Nifty Smallcap 250": "nifty smallcap 250", "Nifty LargeMidcap 250": "nifty largemidcap 250"}


def nse_index_closes(day: dt.date) -> dict[str, float]:
    """Official closing levels of every NSE index for one session (NSE's own end-of-day file), keyed by lower-case name."""
    try:
        r = requests.get(f"https://archives.nseindia.com/content/indices/ind_close_all_{day.strftime('%d%m%Y')}.csv", headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        if r.status_code != 200:
            return {}
        import csv, io
        out = {}
        for row in csv.DictReader(io.StringIO(r.text)):
            try:
                out[row["Index Name"].strip().lower()] = float(row["Closing Index Value"])
            except (KeyError, ValueError):
                continue
        return out
    except Exception:  # noqa: BLE001
        return {}


def fetch_indices() -> list[dict]:
    """Index levels with the change since the PREVIOUS SESSION's close.

    Yahoo's own `previousClose` fields have been a session behind (Friday's close on a Tuesday), which turned a +1.6% day
    into +0.9%, so the previous close is taken from the daily bars and checked against the real previous trading date
    (and repaired from intraday candles when the bar is missing). The level comes from the chart feed when it has a trade
    from today, so it is as fresh as Yahoo's."""
    out = []
    tickers = [t for _, t in INDICES]
    sessions = index_dates()
    closes = {}
    try:
        d = yf.download(tickers=" ".join(tickers), period="10d", interval="1d", group_by="ticker", progress=False, threads=True, auto_adjust=False, timeout=30)
        for t in tickers:
            try:
                closes[t] = d[t]["Close"].dropna()
            except Exception:  # noqa: BLE001
                continue
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] index daily bars unavailable: {exc}", file=sys.stderr)
    prevs = previous_closes(tickers, closes, sessions) if sessions else {}
    # the official previous close, straight from NSE's end-of-day index file (covers indices Yahoo's history can't verify)
    today = now_ist().date()
    prev_day = next((d for d in reversed(sessions) if d < today), None)
    official = nse_index_closes(prev_day) if prev_day else {}
    for name, ticker in INDICES:
        try:
            q = chart_quote(ticker)
            today = q and q["t"].date() == now_ist().date()
            c = closes.get(ticker)
            last = q["level"] if today else (float(c.iloc[-1]) if c is not None and len(c) else None)
            as_of = q["t"].isoformat() if q else None
            prev = official.get(NSE_INDEX_NAMES.get(name, "")) or prevs.get(ticker)
            if last is None and ticker == "NIFTY_LARGEMID250.NS" and q:
                last = q["level"]
            if last is None or prev is None:
                if sessions:                                # we can validate dates, so an index we can't validate is left out, not guessed
                    print(f"[warn] index {name}: no verifiable previous close; left out of the ticker", file=sys.stderr)
                    continue
                fi = yf.Ticker(ticker).fast_info            # no calendar at all: last resort
                last, prev = float(fi["lastPrice"]), float(fi["previousClose"])
            if last == prev:
                # a live index sitting exactly on yesterday's close is a frozen quote (Yahoo's Sensex all through the Muhurat session), not a 0.00% day
                print(f"[warn] index {name}: level equals the previous close exactly; left out of the ticker", file=sys.stderr)
                continue
            if last and prev:
                out.append({"name": name, "ticker": ticker, "level": round(last, 2), "change": round(last - prev, 2),
                            "move_pct": round((last / prev - 1) * 100, 2), "as_of": as_of, "prev_close": round(prev, 2)})
        except Exception as exc:  # noqa: BLE001 -- a missing chip must not fail the run
            print(f"[warn] index {name} unavailable: {exc}", file=sys.stderr)
    return out


COMMODITIES = [("Brent crude", "BZ=F", "$")]


def fetch_commodities(previous: list[dict] | None = None) -> list[dict]:
    """Brent crude for the front of the ticker. Kept apart from `market` (the equity indices): it is not part of
    "the market rose/fell" sentences. If Yahoo hiccups, the last known price is kept rather than dropping the item."""
    out = []
    for name, ticker, unit in COMMODITIES:
        try:
            fi = yf.Ticker(ticker).fast_info
            last, prev = float(fi["lastPrice"]), float(fi["previousClose"])
            if last and prev:
                out.append({"name": name, "ticker": ticker, "unit": unit, "level": round(last, 2),
                            "change": round(last - prev, 2), "move_pct": round((last / prev - 1) * 100, 2), "as_of": quote_time(ticker)})
                continue
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] {name} unavailable: {exc}", file=sys.stderr)
        old = next((x for x in (previous or []) if x.get("ticker") == ticker), None)
        if old:
            out.append(old)
    return out


def index_dates(retries: int = 2) -> list[dt.date]:
    """Trading dates according to the Nifty 50's own daily bars (every real session has one)."""
    for _ in range(retries + 1):
        try:
            c = yf.download("^NSEI", period="10d", interval="1d", progress=False, auto_adjust=False, timeout=30)["Close"].dropna()
            return [i.date() for i in c.index]
        except Exception:  # noqa: BLE001
            time.sleep(3)
    return []


def intraday_close_on(tickers: list[str], day: dt.date) -> dict[str, float]:
    """Last traded price of `day` for each ticker, from 30-minute candles. Yahoo's daily series sometimes drops a whole
    session for individual stocks (the 12 Oct 2026 bar vanished for most NSE shares while the indices kept it), and a
    move measured against the bar before the gap is a two-day move; the intraday candles still have the missing day."""
    if not tickers:
        return {}
    out: dict[str, float] = {}
    try:
        data = yf.download(tickers=" ".join(tickers), period="10d", interval="30m", group_by="ticker", progress=False, threads=True, auto_adjust=False, timeout=60)
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] intraday repair download failed: {exc}", file=sys.stderr)
        return out
    for t in tickers:
        try:
            c = (data[t] if len(tickers) > 1 else data)["Close"].dropna()
            c = c[[i.tz_convert(IST).date() == day for i in c.index]] if c.index.tz is not None else c[[i.date() == day for i in c.index]]
            if len(c):
                out[t] = float(c.iloc[-1])
        except Exception:  # noqa: BLE001
            continue
    return out


MOVE_STATS: dict = {}          # what the last fetch_moves saw: feeds data_health()


def previous_closes(tickers: list[str], closes: dict[str, "pd.Series"], sessions: list[dt.date], stats: dict | None = None) -> dict[str, float]:
    """The close of the session before the latest one, for every ticker, repaired where Yahoo's daily series has a gap.
    `closes` are daily Close series; `sessions` the market's real trading dates (oldest first)."""
    if len(sessions) < 2:
        return {}
    latest, expected = sessions[-1], sessions[-2]
    out, repair = {}, []
    for t in tickers:
        c = closes.get(t)
        if c is None or len(c) == 0:
            repair.append(t)
            continue
        dates = [i.date() for i in c.index]
        if dates[-1] == latest:                       # the latest session's bar exists: the previous close is the bar before it
            if len(c) >= 2 and dates[-2] == expected:
                out[t] = float(c.iloc[-2])
            else:
                repair.append(t)
        elif dates[-1] == expected:                   # the latest session has not got a daily bar yet
            out[t] = float(c.iloc[-1])
    if repair:
        fixed = intraday_close_on(repair, expected)
        print(f"[info] {len(repair)} tickers had a gap in Yahoo's daily bars before {latest}; repaired {len(fixed)} from intraday candles")
        out.update(fixed)
    if stats is not None:
        stats.update({"gap": len(repair), "repaired": len([t for t in repair if t in out]), "latest": latest.isoformat(), "expected": expected.isoformat()})
    return out


def fetch_moves(
    tickers: list[str], retries: int = 2
) -> tuple[dict[str, float | None], dt.date | None, dict[str, float]]:
    """Percent change vs previous close for each ticker. None when unavailable.

    Also returns the most recent bar date seen across all tickers — the
    simplest available signal for "did the market actually trade today."
    NSE has holidays (Gandhi Jayanti, Diwali, etc.) that fall on weekdays,
    so is_market_window()'s weekday-only check doesn't catch them; deriving
    it straight from the data avoids needing a maintained holiday calendar.

    Retries a couple of times on failure — Yahoo has enough transient blips
    that a single failed call would otherwise silently cost a whole trading
    day's data point (and, if it's the post-close settle run, that day's
    accuracy grading too).
    """
    if not tickers:
        return {}, None, {}

    moves: dict[str, float | None] = {t: None for t in tickers}
    week: dict[str, float] = {}
    data = None
    for attempt in range(retries + 1):
        try:
            data = yf.download(
                tickers=" ".join(tickers),
                period="5d",
                interval="1d",
                group_by="ticker",
                progress=False,
                threads=True,
                auto_adjust=False, timeout=30,
            )
            break
        except Exception as exc:  # noqa: BLE001 — never let a data blip kill the run
            print(f"[warn] price fetch failed (attempt {attempt + 1}/{retries + 1}): {exc}",
                  file=sys.stderr)
            if attempt < retries:
                time.sleep(5)
    if data is None:
        return moves, None, week

    latest_bar_date: dt.date | None = None
    series = {}
    for ticker in tickers:
        try:
            series[ticker] = (data[ticker] if len(tickers) > 1 else data)["Close"].dropna()
        except Exception:  # noqa: BLE001
            continue
    sessions = index_dates()
    MOVE_STATS.clear()
    MOVE_STATS.update({"tickers": len(tickers), "gap": 0, "repaired": 0, "unverified": 0, "outliers": [], "verifiable": bool(sessions)})
    repaired = previous_closes(tickers, series, sessions, MOVE_STATS) if sessions else {}
    for ticker in tickers:
        try:
            closes = series.get(ticker)
            if closes is None or len(closes) < 2:
                continue
            last = float(closes.iloc[-1])
            if sessions and closes.index[-1].date() == sessions[-1] and ticker not in repaired:
                MOVE_STATS["unverified"] += 1               # a bar for today exists but its previous close can't be checked: no move beats a wrong move
                prev = 0.0
            else:
                prev = repaired.get(ticker, float(closes.iloc[-2]))
            if prev:
                moves[ticker] = (last - prev) / prev * 100.0
                if abs(moves[ticker]) > 35:                  # no NSE share moves 35% in a day: a split/bonus/bad print, not a price move
                    MOVE_STATS["outliers"].append((ticker, round(moves[ticker], 1)))
                    moves[ticker] = None
                    continue
            first = float(closes.iloc[0])
            if first:
                week[ticker] = (last - first) / first * 100.0
            bar_date = closes.index[-1].date()
            if latest_bar_date is None or bar_date > latest_bar_date:
                latest_bar_date = bar_date
        except Exception:  # noqa: BLE001
            continue
    priced = [m for m in moves.values() if m is not None]
    MOVE_STATS.update({"priced": len(priced), "flat": sum(1 for m in priced if m == 0.0)})   # exactly 0.0 = Yahoo has no new price, not a flat stock
    return moves, latest_bar_date, week


def holiday_health() -> dict:
    """A market holiday has no prices by definition: that is not a data fault, so there is nothing to grade."""
    return {"status": "ok", "issues": [], "checked_at": now_ist().isoformat(), "repaired": 0, "gap": 0, "ignored": 0}


def data_health(stats: dict, resolved: int, total: int, results: list[dict], market: list[dict]) -> dict:
    """Is the price data behind this estimate trustworthy? status ok / warn / bad, with plain-English reasons.
    `bad` means the estimate is held back (the previous one stays); `warn` is published with a notice on the page."""
    issues: list[dict] = []
    add = lambda level, text: issues.append({"level": level, "text": text})
    if total:
        cov = resolved / total
        if cov < 0.5:
            add("bad", f"Prices came through for only {resolved} of {total} stocks.")
        elif cov < 0.9:
            add("warn", f"Prices came through for {resolved} of {total} stocks, so the estimate leans harder on the benchmark.")
    n = stats.get("tickers") or total or 1
    left = stats.get("gap", 0) - stats.get("repaired", 0)
    if stats.get("gap", 0) > 0.1 * n:
        # a gap that was fully repaired changes nothing about the estimate: noted for the record (footer), not a front-page warning
        add("info" if left <= 0.05 * n else "warn", f"Yahoo's daily history had a hole for {stats['gap']} of {n} stocks; their previous close was rebuilt from intraday prices ({stats.get('repaired', 0)} repaired).")
    if stats.get("priced", 0) >= 20 and stats.get("flat", 0) >= 0.95 * stats["priced"]:
        # seen in the Diwali Muhurat session: Yahoo moved the indices live but left every share at Friday's close, so "no change" was published
        add("bad", f"Yahoo shows no price change for {stats['flat']} of {stats['priced']} stocks, so it is not updating individual shares right now (the indices may still be moving).")
    if stats.get("unverified", 0) > 0.25 * n:
        add("bad", f"{stats['unverified']} of {n} stocks have no previous close that can be verified.")
    elif stats.get("unverified", 0) > 0.05 * n:
        add("warn", f"{stats['unverified']} stocks were left out: their previous close couldn't be verified.")
    if stats.get("outliers"):
        names = ", ".join(f"{t.replace('.NS', '')} {m:+.0f}%" for t, m in stats["outliers"][:4])
        add("warn", f"{len(stats['outliers'])} price(s) moved more than 35% and were ignored (likely a split or bonus): {names}.")
    if stats.get("verifiable") is False:
        add("warn", "The market calendar couldn't be fetched, so previous closes couldn't be date-checked this run.")
    nifty = next((m for m in market if m.get("ticker") == "^NSEI"), None)
    if nifty is None:
        add("warn", "No Nifty 50 quote, so the estimate couldn't be cross-checked against the index.")
    else:
        for r in results:
            if r.get("coverage_pct") and abs(r.get("nav_move_pct", 0) - nifty["move_pct"]) > 3.0:
                add("warn", f"{r['name'].replace(' Direct Growth', '')}: estimate {r['nav_move_pct']:+.2f}% is far from the Nifty's {nifty['move_pct']:+.2f}%; check before trusting it.")
        if abs(nifty["move_pct"]) > 8:
            add("warn", f"The Nifty shows {nifty['move_pct']:+.1f}% for the day, which is unusual: verify the index data.")
    status = "bad" if any(i["level"] == "bad" for i in issues) else "warn" if any(i["level"] == "warn" for i in issues) else "ok"
    return {"status": status, "issues": issues, "checked_at": now_ist().isoformat(), "repaired": stats.get("repaired", 0), "gap": stats.get("gap", 0), "ignored": len(stats.get("outliers", []))}


def build_movers(funds: list[dict], results: list[dict],
                 moves: dict[str, float | None], day: str) -> dict:
    """Top 10 gainers and laggards across the whole portfolio, by rupee impact.

    A stock held in several funds is summed across them -- what matters is how
    much it moved *your* money, not its % move on a tiny position. This reports
    what already happened in the session; it is not a forecast of which stocks
    will rise.
    """
    agg: dict[str, dict] = {}
    for f, r in zip(funds, results):
        for h in load_holdings(f["id"]).get("holdings") or []:
            move = moves.get(h["ticker"])
            if move is None:
                continue
            exposure = r["current_value"] * float(h["weight_pct"]) / 100.0
            row = agg.setdefault(h["ticker"], {
                "name": h["name"], "ticker": h["ticker"], "move_pct": round(move, 2),
                "exposure": 0.0, "impact": 0.0, "funds": [],
            })
            row["exposure"] += exposure
            row["impact"] += exposure * move / 100.0
            row["funds"].append(f["name"].replace(" Direct Growth", "").replace(" Fund", ""))
    rows = [{**v, "exposure": round(v["exposure"]), "impact": round(v["impact"])}
            for v in agg.values()]
    gainers = sorted((x for x in rows if x["impact"] > 0), key=lambda x: -x["impact"])[:10]
    laggards = sorted((x for x in rows if x["impact"] < 0), key=lambda x: x["impact"])[:10]
    return {"date": day, "gainers": gainers, "laggards": laggards}


def estimate_fund(fund: dict, cfg: dict, moves: dict[str, float | None]) -> dict:
    holdings_doc = load_holdings(fund["id"])
    holdings = holdings_doc.get("holdings") or []
    cash_pct = float(holdings_doc.get("cash_pct") or 0.0)

    tracked_weight = 0.0
    weighted_sum = 0.0
    contributors = []

    for h in holdings:
        move = moves.get(h["ticker"])
        if move is None:
            continue
        weight = float(h["weight_pct"])
        tracked_weight += weight
        weighted_sum += weight * move
        contributors.append(
            {
                "name": h["name"],
                "ticker": h["ticker"],
                "weight_pct": round(weight, 2),
                "move_pct": round(move, 2),
                "contribution_pct": round(weight * move / 100.0, 4),
            }
        )

    tracked_move = (weighted_sum / tracked_weight) if tracked_weight else 0.0
    tail_weight = max(0.0, 100.0 - tracked_weight - cash_pct)

    bench_move = moves.get(fund.get("benchmark_ticker"))
    if cfg["estimator"]["tail_model"] == "benchmark" and bench_move is not None:
        tail_move = bench_move
    else:
        tail_move = tracked_move  # fall back to scaling the tracked portion

    ter_daily = float(fund.get("ter_annual_pct", 0.0)) / 365.0

    nav_move = (
        (tracked_weight / 100.0) * tracked_move
        + (tail_weight / 100.0) * tail_move
        - ter_daily
    )

    units = fund.get("units")
    last_nav = fund.get("last_nav")
    if units and last_nav:
        current_value = units * last_nav
    else:
        current_value = float(fund.get("seed_value") or 0.0)

    rupee_impact = current_value * nav_move / 100.0
    projected_nav = last_nav * (1 + nav_move / 100.0) if last_nav else None

    # Wider coverage gap -> wider error band. Rough but honest.
    coverage = tracked_weight / max(1e-9, (100.0 - cash_pct))
    band_pct = 0.10 + (1.0 - coverage) * 0.60

    contributors.sort(key=lambda c: abs(c["contribution_pct"]), reverse=True)

    return {
        "id": fund["id"],
        "name": fund["name"],
        "current_value": round(current_value, 2),
        "invested": float(fund.get("seed_invested") or 0.0),
        "nav_move_pct": round(nav_move, 3),
        "rupee_impact": round(rupee_impact, 2),
        "last_nav": last_nav,
        "projected_nav": round(projected_nav, 4) if projected_nav else None,
        "band_rupees": round(abs(current_value) * band_pct / 100.0, 0),
        "coverage_pct": round(tracked_weight, 1),
        "cash_pct": cash_pct,
        "tail_pct": round(tail_weight, 1),
        "tail_move_pct": round(tail_move, 2) if tail_move is not None else None,
        "holdings_as_of": holdings_doc.get("as_of"),
        "holdings_count": len(holdings),
        "priced_count": len(contributors),
        "top_contributors": contributors[:8],
    }


def build_attribution(funds: list[dict], results: list[dict], moves: dict[str, float | None], funda: dict, day: str, phase: str,
                      holdings_of=load_holdings, market: list[dict] | None = None) -> dict:
    """Where each fund's move came from, as plain arithmetic on the same numbers the estimate uses (so the pieces add up to it):
    every holding's weight x its move, grouped by sector; the part of the fund not priced stock by stock (moves with the benchmark);
    cash and costs. And the market-versus-fund split: how much of the move is what the fund's own benchmark did, and how much is the fund
    doing better or worse than that benchmark. Nothing here is a guess about causes."""
    from analytics import SECTOR_NAMES
    out_funds, sectors_all, market_rs, selection_rs = [], {}, 0.0, 0.0
    for f, r in zip(funds, results):
        value, impact, nav = float(r["current_value"]), float(r["rupee_impact"]), float(r["nav_move_pct"])
        by_sector, stocks = {}, []
        for h in holdings_of(f["id"]).get("holdings") or []:
            m = moves.get(h["ticker"])
            if m is None:
                continue
            c = float(h["weight_pct"]) * m / 100.0                                        # points of this fund's NAV
            sec = (funda.get(h["ticker"]) or {}).get("sector")
            sec = SECTOR_NAMES.get(sec, sec) if sec else "Unclassified"
            by_sector[sec] = by_sector.get(sec, 0.0) + c
            stocks.append((value * c / 100.0, h["name"], m))
        tail = float(r.get("tail_pct") or 0) * float(r.get("tail_move_pct") or 0) / 100.0   # not priced stock by stock: moves with the benchmark
        cost = -float(f.get("ter_annual_pct", 0.0)) / 365.0
        bench = moves.get(f.get("benchmark_ticker"))
        mk = value * bench / 100.0 if bench is not None else None
        stocks.sort()
        for sec, c in by_sector.items():
            sectors_all[sec] = sectors_all.get(sec, 0.0) + value * c / 100.0
        if mk is not None:
            market_rs += mk
            selection_rs += impact - mk
        secs = sorted(({"sector": k, "impact": round(value * c / 100.0), "pp": round(c, 3)} for k, c in by_sector.items()), key=lambda x: -abs(x["impact"]))
        out_funds.append({
            "id": f["id"], "name": f["name"], "value": round(value), "impact": round(impact), "nav_move_pct": nav,
            "benchmark": {"ticker": f.get("benchmark_ticker"), "name": next((m.get("name") for m in market or [] if m.get("ticker") == f.get("benchmark_ticker")), None),
                          "move_pct": round(bench, 2) if bench is not None else None},
            "vs_benchmark_pp": round(nav - bench, 2) if bench is not None else None,
            "market_rs": round(mk) if mk is not None else None, "selection_rs": round(impact - mk) if mk is not None else None,
            "sectors": secs[:6], "other_sectors_rs": round(sum(x["impact"] for x in secs[6:])),
            "unpriced_rs": round(value * tail / 100.0), "cost_rs": round(value * cost / 100.0), "cash_pct": r.get("cash_pct"),
            "helped": [{"name": n, "move_pct": round(m, 2), "impact": round(i)} for i, n, m in stocks[::-1][:2] if i > 0],
            "hurt": [{"name": n, "move_pct": round(m, 2), "impact": round(i)} for i, n, m in stocks[:2] if i < 0],
        })
    total = sum(float(r["rupee_impact"]) for r in results)
    secs = sorted(({"sector": k, "impact": round(v)} for k, v in sectors_all.items()), key=lambda x: -abs(x["impact"]))
    return {"date": day, "phase": phase, "generated_at": now_ist().isoformat(), "portfolio": {
        "value": round(sum(float(r["current_value"]) for r in results)), "impact": round(total),
        "market_rs": round(market_rs) if out_funds and all(x["market_rs"] is not None for x in out_funds) else None,
        "selection_rs": round(selection_rs) if out_funds and all(x["market_rs"] is not None for x in out_funds) else None,
        "sectors": secs}, "funds": out_funds}


def nav_published(funds: list[dict], today: dt.date) -> bool:
    """True when every fund's NAV for `today` is already in state.json (reconcile ran tonight). Estimating after that would
    stack the session's move on top of a NAV that already contains it (a run GitHub delayed past the 23:30 grading did exactly
    that: yesterday's +0.7% reappeared as 'today's estimate' next morning)."""
    try:
        return bool(funds) and all(dt.datetime.strptime(str(f.get("last_nav_date")), "%d-%b-%Y").date() >= today for f in funds)
    except ValueError:
        return False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="run outside market hours")
    args = parser.parse_args()

    cfg = load_portfolio()
    ts = now_ist()

    if not is_market_window(cfg, ts) and not args.force:
        print("[info] outside market window; marking last estimate stale")
        latest = read_json("latest.json", None)
        locked_today = (
            latest
            and latest.get("phase") == "final"
            and str(latest.get("generated_at", ""))[:10] == ts.date().isoformat()
        )
        if latest and not locked_today:
            latest["stale"] = True
            write_json("latest.json", latest)
        return

    # Units and last NAV are written by reconcile.py; merge them in if present.
    state = read_json("state.json", {})
    funds = []
    for f in cfg["funds"]:
        merged = dict(f)
        merged.update(state.get(f["id"], {}))
        funds.append(merged)

    if nav_published(funds, ts.date()):
        print(f"[info] the published NAVs for {ts.date()} are already in; nothing left to estimate for this session (forced or not)")
        return

    tickers: set[str] = set()
    for f in funds:
        for h in load_holdings(f["id"]).get("holdings") or []:
            tickers.add(h["ticker"])
        if f.get("benchmark_ticker"):
            tickers.add(f["benchmark_ticker"])

    moves, latest_bar_date, week = fetch_moves(sorted(tickers))
    resolved = sum(1 for v in moves.values() if v is not None)
    print(f"[info] resolved {resolved}/{len(moves)} tickers, "
          f"latest bar date {latest_bar_date}")

    # Fail-safe: a near-total fetch failure (Yahoo outage, network blip) must
    # not silently overwrite today's estimate with a bogus near-0% number
    # computed from empty data. Refuse to publish instead — the previous
    # latest.json stays in place, its date won't match tonight's NAV, and
    # reconcile.py correctly skips grading rather than scoring a data outage
    # as if it were a real (and misleadingly good-looking) prediction.
    MIN_COVERAGE = 0.20
    if tickers and resolved / len(moves) < MIN_COVERAGE:
        print(f"[error] only {resolved}/{len(moves)} tickers resolved — "
              "refusing to publish a degraded estimate", file=sys.stderr)
        sys.exit(1)

    # NSE holidays (Gandhi Jayanti, Diwali, etc.) land on ordinary weekdays,
    # so is_market_window()'s weekday check alone doesn't catch them. If
    # nothing newer than the last known close exists yet, nothing actually
    # traded today — today's move is 0%, not whatever yesterday's move
    # happened to be (using moves as fetched would silently attribute
    # yesterday's price action to today). current_value/invested still need
    # to reflect the latest state.json, though — a manual correction via
    # adjust_investment.py shouldn't have to wait for the next trading day
    # to show up just because today happens to be a holiday. So: zero out
    # the moves (nav_move_pct comes out to just the day's TER drag, coverage
    # correctly shows 0%) rather than skipping the computation entirely.
    is_holiday = bool(latest_bar_date and latest_bar_date < ts.date())
    # In the opening minutes Yahoo may not have published today's first bar yet, which looks
    # exactly like a holiday. Don't announce "market closed today" on a normal morning; a
    # real holiday is still declared by the first run after 09:45 (or any forced/after-close run).
    # (A forced run does not change this: a manual refresh at 01:55 IST used to land here, call the night a holiday and
    # publish "-₹222", which was nothing but the day's expense-ratio drag on yesterday's closing values.)
    if (is_holiday and not special_session(cfg, ts)
            and ts.hour * 60 + ts.minute < 9 * 60 + 45):
        print("[info] no bar for today yet (opening minutes); not declaring a holiday, keeping last data")
        latest = read_json("latest.json", None)
        if latest and not (latest.get("phase") == "final" and str(latest.get("generated_at", ""))[:10] == ts.date().isoformat()):
            latest["stale"] = True
            write_json("latest.json", latest)
        return
    if is_holiday:
        print(f"[info] no trading data newer than {latest_bar_date} — "
              f"{ts.date()} looks like a market holiday; today's move is 0%")
        moves = {t: None for t in moves}
        resolved = 0

    results = [estimate_fund(f, cfg, moves) for f in funds]
    if is_holiday:
        # nothing traded and no NAV will be published for today, so there is no move to report: not even the expense-ratio drag
        for r in results:
            r.update({"nav_move_pct": 0.0, "rupee_impact": 0.0, "band_rupees": 0.0, "projected_nav": r.get("last_nav")})

    # "final" = a run after the close with today's bar present: the number
    # reconcile.py will grade tonight. Everything else is a live batch.
    market = fetch_indices()
    health = holiday_health() if is_holiday else data_health(MOVE_STATS, resolved, len(moves), results, market)
    print(f"[health] {health['status']}" + "".join(f"\n   - {i['level']}: {i['text']}" for i in health["issues"]))
    if health["status"] == "bad":
        # Hold the estimate back: keep what was published, attach the reason (the page shows it) and stop.
        prev_latest = read_json("latest.json", None)
        if prev_latest:
            prev_latest["health"] = health
            prev_latest["stale"] = True
            prev_latest["market"] = market          # the index chips do not depend on share prices: keep them live while the estimate is held
            write_json("latest.json", prev_latest)
            print("[error] price data looks broken: estimate NOT updated; the previous one stays, with a warning", file=sys.stderr)
            return
    commodities = fetch_commodities((read_json("latest.json", {}) or {}).get("commodities"))
    held = {h["ticker"] for f in funds for h in load_holdings(f["id"]).get("holdings") or []}
    pts = [moves[t] for t in held if moves.get(t) is not None]
    breadth = None if is_holiday or not pts else {
        "up": sum(1 for m in pts if m > 0), "down": sum(1 for m in pts if m < 0), "total": len(pts),
    }
    movers = None if is_holiday else build_movers(funds, results, moves, ts.date().isoformat())
    after_close = ts >= session_end(cfg, ts) + dt.timedelta(minutes=15)   # 15 min after the day's last session
    phase = "holiday" if is_holiday else ("final" if after_close else "live")

    total_value = sum(r["current_value"] for r in results)
    total_invested = sum(r["invested"] for r in results)
    total_impact = sum(r["rupee_impact"] for r in results)
    # Errors are partly independent across funds, so add bands in quadrature
    # rather than straight — straight summing overstates the uncertainty.
    total_band = sum(r["band_rupees"] ** 2 for r in results) ** 0.5

    if movers:
        # kept with each day's record so the "why did the market move" view can
        # still explain a past session (e.g. on a holiday) from the same facts
        movers.update({
            "market": market, "breadth": breadth,
            "portfolio_pct": round(total_impact / total_value * 100.0, 3) if total_value else 0.0,
            "portfolio_impact": round(total_impact),
            "funds": [{"id": r["id"], "name": r["name"], "nav_move_pct": r["nav_move_pct"],
                       "impact": round(r["rupee_impact"])} for r in results],
        })

    payload = {
        "generated_at": ts.isoformat(),
        "generated_label": ts.strftime("%d %b %Y, %H:%M IST"),
        "stale": is_holiday,
        "phase": phase,
        "market_open": is_market_window(cfg, ts) and not is_holiday,
        "totals": {
            "current_value": round(total_value, 2),
            "invested": round(total_invested, 2),
            "total_returns": round(total_value - total_invested, 2),
            "total_returns_pct": round(
                (total_value - total_invested) / total_invested * 100.0, 2
            )
            if total_invested
            else 0.0,
            "today_impact": round(total_impact, 2),
            "today_pct": round(total_impact / total_value * 100.0, 3)
            if total_value
            else 0.0,
            "band_rupees": round(total_band, 0),
        },
        "funds": results,
        "movers": movers,
        "market": market,
        "commodities": commodities,
        "breadth": breadth,
        "health": health,
        "accuracy": read_json("accuracy.json", {"samples": 0}),
        "tickers_resolved": resolved,
        "tickers_total": len(moves),
        "tickers_held": len(held),   # different shares in the lists this estimate used (the total above also has the indices)
    }

    write_json("latest.json", payload)
    if not is_holiday:
        # the breakdown of the day's move: one record per session, the last batch of the day wins
        try:
            att = build_attribution(funds, results, moves, read_json("fundamentals.json", {}), ts.date().isoformat(), phase, market=market)
            days = [d for d in (read_json("attribution.json", {}) or {}).get("days", []) if d.get("date") != att["date"]]
            write_json("attribution.json", {"days": (days + [att])[-10:]})
        except Exception as exc:  # noqa: BLE001 -- the explanation must never stop the estimate
            print(f"[warn] attribution skipped: {exc}", file=sys.stderr)

    # One record per trading day, written only from the post-close run so the
    # history holds each session's final picture, not an intraday snapshot.
    if phase == "final" and movers:
        hist = [m for m in read_json("movers.json", []) if m["date"] != movers["date"]]
        hist.append(movers)
        write_json("movers.json", hist[-60:])
    print(
        f"[ok] today {payload['totals']['today_impact']:+,.0f} "
        f"({payload['totals']['today_pct']:+.2f}%) "
        f"±{payload['totals']['band_rupees']:,.0f}"
    )


if __name__ == "__main__":
    main()
