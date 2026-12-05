"""Market and mutual-fund headlines, plus a plain-language "why did the market
move" explanation, written to docs/data/news.json.

Two kinds of points, kept deliberately separate so neither is passed off as
the other:

  * "fact" points come from this project's own data (index moves, how many of
    your stocks rose or fell, which holdings moved your money). They are
    computed, so they are right whenever the underlying data is.
  * "reason" points are what the news is *saying*, found by matching keywords
    in recent headlines to a short list of common causes (foreign selling,
    global markets, crude oil, rupee, results, interest rates...). They are
    shown with the headline that triggered them so you can read the source.
    This is pattern matching, not verified causation -- the page says so.

Runs after each estimate as a non-blocking step; a feed that is down is
skipped, and if every feed fails the previous news.json is left in place.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import json
import re
import sys
import xml.etree.ElementTree as ET

import requests

from common import DATA_DIR, now_ist, read_json, write_json

UA = {"User-Agent": "Mozilla/5.0 (mf-pulse news fetch)"}
GN = "https://news.google.com/rss/search?hl=en-IN&gl=IN&ceid=IN:en&q="

MARKET_FEEDS = [
    ("Economic Times", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
    ("Economic Times", "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"),
    ("Mint", "https://www.livemint.com/rss/markets"),
    ("Google News", GN + "Sensex+Nifty+today"),
]
MAX_AGE_HOURS = 72
KEEP = 30


# --- headlines ------------------------------------------------------------------

def fetch_feed(default_source: str, url: str) -> list[dict]:
    try:
        r = requests.get(url, timeout=20, headers=UA)
        r.raise_for_status()
        root = ET.fromstring(r.content)
    except Exception as exc:  # noqa: BLE001 -- one dead feed must not stop the rest
        print(f"[warn] {default_source} feed failed ({url[:60]}...): {exc}", file=sys.stderr)
        return []
    out = []
    for it in root.findall(".//item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        if not title or not link:
            continue
        source = default_source
        if default_source == "Google News":
            # Google titles end with " - Publisher"
            m = re.match(r"^(.*) - ([^-]{2,40})$", title)
            if m:
                title, source = m.group(1).strip(), m.group(2).strip()
        try:
            published = email.utils.parsedate_to_datetime(it.findtext("pubDate") or "")
            if published.tzinfo is None:
                published = published.replace(tzinfo=dt.timezone.utc)
        except (TypeError, ValueError):
            continue
        out.append({"title": title.replace("&#39;", "'").replace("&amp;", "&"),
                    "link": link, "source": source, "published": published})
    return out


RELEVANT = re.compile(r"sensex|nifty|stock|share|market|fund|sip\b|nav\b|mutual|sebi|rbi|fii|fpi|ipo|equity|"
                      r"invest|rupee|crude|dividend|etf|bank|earnings|results", re.I)
JUNK = re.compile(r"live share|stock market news & updates|quotes[- ]|official site|homepage|^nse\b", re.I)


def is_good(row: dict) -> bool:
    """Google News search also returns site landing pages and loose matches."""
    t = row["title"]
    return len(t) >= 25 and not JUNK.search(t) and bool(RELEVANT.search(t))


def collect(feeds: list[tuple[str, str]], now: dt.datetime) -> list[dict]:
    seen, rows = set(), []
    cutoff = now - dt.timedelta(hours=MAX_AGE_HOURS)
    for source, url in feeds:
        for row in fetch_feed(source, url):
            key = re.sub(r"[^a-z0-9]", "", row["title"].lower())[:60]
            if key in seen or row["published"] < cutoff or not is_good(row):
                continue
            seen.add(key)
            rows.append(row)
    rows.sort(key=lambda r: r["published"], reverse=True)
    return rows[:KEEP]


def public(rows: list[dict]) -> list[dict]:
    return [{"title": r["title"], "link": r["link"], "source": r["source"],
             "published": r["published"].astimezone(dt.timezone.utc).isoformat()} for r in rows]


# --- explainer articles ------------------------------------------------------------

def explainers(headlines: list[dict]) -> list[dict]:
    """Articles whose own headline asks 'why did the market ...'."""
    out = []
    for h in headlines:
        t = h["title"].lower()
        if "why" in t and any(k in t for k in ("market", "sensex", "nifty", "stocks")) and \
                any(k in t for k in ("fall", "fell", "crash", "drop", "rise", "rally", "surge", "jump", "tank", "slump")):
            out.append({"title": h["title"], "link": h["link"], "source": h["source"]})
    return out[:2]


# --- facts from our own data ------------------------------------------------------

def money(n: float) -> str:
    n = abs(n)
    return f"₹{n / 100000:.1f}L" if n >= 100000 else f"₹{round(n):,}"


def sg(v: float, d: int = 1) -> str:
    return f"{'+' if v >= 0 else '−'}{abs(v):.{d}f}%"


def short(name: str) -> str:
    return name.replace(" Direct Growth", "").replace(" Fund", "")


def pick_session(latest: dict | None, movers_hist: list[dict]) -> tuple[dict | None, str, str | None]:
    """Today's data if the market traded, else the most recent stored session."""
    if latest and latest.get("phase") in ("live", "final") and latest.get("movers"):
        m = dict(latest["movers"])
        m.setdefault("market", latest.get("market"))
        m.setdefault("breadth", latest.get("breadth"))
        m.setdefault("portfolio_pct", latest["totals"]["today_pct"])
        m.setdefault("portfolio_impact", latest["totals"]["today_impact"])
        # After the overnight NAV settle, latest.json's own per-fund move is reset to 0; the session's
        # real per-fund figures live in the movers block written at the close, so prefer those.
        if not m.get("funds"):
            m["funds"] = [{"id": f["id"], "name": f["name"], "nav_move_pct": f["nav_move_pct"],
                           "impact": round(f["rupee_impact"])} for f in latest["funds"]]
        return m, "today", m.get("date")
    if movers_hist:
        m = sorted(movers_hist, key=lambda x: x["date"])[-1]
        return m, "last", m["date"]
    return None, "none", None


def facts(m: dict) -> tuple[list[dict], str]:
    pts: list[dict] = []
    market = m.get("market") or []
    nifty = next((x for x in market if x["name"] == "Nifty 50"), None)
    gain_sum = sum(x["impact"] for x in m.get("gainers", [])) + sum(x["impact"] for x in m.get("laggards", []))
    if nifty:
        basis = nifty["move_pct"]
    elif m.get("portfolio_pct") is not None:
        basis = m["portfolio_pct"]
    else:
        basis = 1.0 if gain_sum > 0 else -1.0
    direction = "up" if basis > 0.15 else "down" if basis < -0.15 else "flat"
    word = {"up": "went up", "down": "went down", "flat": "hardly moved"}[direction]

    if market:
        line = ", ".join(f"{x['name']} {sg(x['move_pct'])}" for x in market)
        pts.append({"kind": "fact", "text": f"The market {word}: {line}."})
        small = next((x for x in market if "Smallcap" in x["name"]), None)
        if nifty and small and nifty["move_pct"] * small["move_pct"] > 0 \
                and abs(small["move_pct"]) > abs(nifty["move_pct"]) + 0.3:
            pts.append({"kind": "fact", "text": "Small companies moved more than big ones "
                        f"({sg(small['move_pct'])} vs {sg(nifty['move_pct'])}). Small and medium company shares go up and down more."})
        elif nifty and small and nifty["move_pct"] * small["move_pct"] < 0:
            pts.append({"kind": "fact", "text": "Big and small companies went different ways "
                        f"(Nifty 50 {sg(nifty['move_pct'])}, small companies {sg(small['move_pct'])}), so your result depends on what you own."})

    b = m.get("breadth")
    if b and b["total"]:
        up, down, tot = b["up"], b["down"], b["total"]
        if direction == "down" and up / tot < 0.25:
            txt = f"Almost everything went down: only {up} of the {tot} shares in your funds went up. Many shares fell, not just one."
        elif direction == "down" and down > up:
            txt = f"In your funds, more shares went down than up ({down} down, {up} up)."
        elif direction == "up" and up / tot > 0.75:
            txt = f"Almost everything went up: {up} of the {tot} shares in your funds went up. Many shares rose."
        elif direction == "up" and up > down:
            txt = f"In your funds, more shares went up than down ({up} up, {down} down)."
        else:
            txt = f"A mixed day: in your funds, {up} shares went up and {down} went down."
        pts.append({"kind": "fact", "text": txt})

    lag = m.get("laggards") or []
    gai = m.get("gainers") or []
    if lag:
        x = lag[0]
        pts.append({"kind": "fact", "text": f"The share that lost you the most money: {x['name']} ({sg(x['move_pct'])}). "
                    f"You lost about {money(x['impact'])}, because you have about {money(x['exposure'])} in it."})
    if gai and (direction != "up" or len(pts) < 5):
        x = gai[0]
        pts.append({"kind": "fact", "text": f"The share that helped you the most: {x['name']} ({sg(x['move_pct'])}). It added about {money(x['impact'])} to your money."})
    if len(lag) >= 3 and direction == "down":
        names = ", ".join(x["name"] for x in lag[:3])
        pts.append({"kind": "fact", "text": f"Your 3 worst shares ({names}) together lost you about {money(sum(x['impact'] for x in lag[:3]))}."})

    funds = m.get("funds") or []
    if funds and m.get("portfolio_pct") is not None:
        parts = ", ".join(f"{short(f['name'])} {sg(f['nav_move_pct'], 2)}" for f in funds)
        total = m.get("portfolio_impact") or 0
        pts.append({"kind": "fact", "text": f"Estimate for your funds: {parts}. In total your money changed by about "
                    f"{'+' if total >= 0 else '−'}{money(total)} ({sg(m['portfolio_pct'], 2)})."})
        worst = min(funds, key=lambda f: f["nav_move_pct"]) if direction == "down" else max(funds, key=lambda f: f["nav_move_pct"])
        spread = max(f["nav_move_pct"] for f in funds) - min(f["nav_move_pct"] for f in funds)
        if spread > 0.2:
            pts.append({"kind": "fact", "text": f"{short(worst['name'])} moved the most. Funds with more small and medium companies go up and down more than funds with big companies."})
    return pts, direction


def build_why(latest, movers_hist, headlines, now) -> dict | None:
    m, which, date = pick_session(latest, movers_hist)
    if not m:
        return None
    pts, direction = facts(m)
    day = dt.date.fromisoformat(date).strftime("%a %-d %b") if date else ""
    word = {"up": "went up", "down": "went down", "flat": "hardly moved"}[direction]
    if which == "today":
        title = {"up": "Why the market went up today", "down": "Why the market went down today", "flat": "How the market did today"}[direction]
        session = "Today"
    else:
        title = f"Why the market {word} on the last market day ({day})" if direction != "flat" else f"How the market did on the last market day ({day})"
        session = f"Last market day ({day})"
    nifty = next((x for x in (m.get("market") or []) if x["name"] == "Nifty 50"), None)
    rich: dict = {}
    prev = (read_json("news.json", {}) or {}).get("why") or {}
    RICH = ("sectors", "broad", "breadth", "flows", "macro", "portfolio", "headlines", "summary", "sources_ok", "rich_at")
    try:
        # The heavy layers (NSE, Yahoo, ~10 Google News queries) are reused for 30 min (10 min if a source
        # failed last time), since this step runs with every 15-minute estimate.
        age = (now - dt.datetime.fromisoformat(prev["rich_at"])).total_seconds() / 60 if prev.get("rich_at") else 1e9
        ttl = 30 if all((prev.get("sources_ok") or {"x": False}).values()) else 10
        if prev.get("date") == date and age < ttl and prev.get("sectors") is not None:
            rich = {k: prev[k] for k in RICH if k in prev}
        else:
            import why                               # measured sectors/flows/macro + real headlines
            rich = why.build(m, date, direction, nifty["move_pct"] if nifty else None, headlines, now)
            rich["rich_at"] = now.isoformat()
    except Exception as exc:  # noqa: BLE001 -- the card must degrade, never disappear
        print(f"[warn] rich 'why' layers failed: {exc}", file=sys.stderr)
        rich = {k: prev[k] for k in RICH if k in prev and prev.get("date") == date}
    summary = rich.get("summary") or f"The market {word}."
    return {"session": session, "date": date, "direction": direction, "title": title, "summary": summary,
            "points": pts, "reads": explainers(headlines), **{k: v for k, v in rich.items() if k != "summary"}}


# --- main -------------------------------------------------------------------------

def main() -> None:
    now = dt.datetime.now(dt.timezone.utc)
    market = collect(MARKET_FEEDS, now)
    if not market:
        print("[warn] every news feed failed; leaving the previous news.json in place", file=sys.stderr)
        return

    why = build_why(read_json("latest.json", None), read_json("movers.json", []), market, now)
    body = {"market": public(market), "why": why}

    old = read_json("news.json", {})
    if {k: old.get(k) for k in body} == body:
        print("[info] news unchanged")
        return
    write_json("news.json", {"generated_at": now_ist().isoformat(), **body})
    print(f"[ok] news.json — {len(market)} market headlines; "
          f"why: {why['direction'] if why else None}, {len(why['points']) if why else 0} points")


if __name__ == "__main__":
    main()
