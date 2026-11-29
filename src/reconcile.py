"""Nightly job: pull the real NAV from AMFI, then grade today's estimate.

This is the part that makes the dashboard trustworthy. Every night it asks:
"what did I predict at 15:30, and what actually happened?" — and keeps score.
After a month you know the real error band instead of guessing at one.

Also back-solves units on first run, and applies SIP purchases.
"""

from __future__ import annotations

import datetime as dt

from common import (
    CONFIG,
    fetch_amfi_navs,
    load_portfolio,
    now_ist,
    read_json,
    write_json,
)


def _parse_amfi_date(s: str) -> dt.date:
    return dt.datetime.strptime(s, "%d-%b-%Y").date()


def log_sip_transaction(fund_id: str, day: dt.date, amount: float, units: float, nav: float) -> None:
    """Keep config/transactions.csv (the imported order history) current: one line per SIP the dashboard counts,
    so the exact XIRR, tax lots and money-over-time chart stay exact without re-importing every month."""
    path = CONFIG / "transactions.csv"
    if not path.exists():
        return
    line = f"{day.isoformat()},{fund_id},{amount:.2f},{units:.4f},{nav}"
    text = path.read_text()
    if f"{day.isoformat()},{fund_id},{amount:.2f}," in text:
        return
    path.write_text(text + ("" if text.endswith("\n") else "\n") + line + "\n")


def main() -> None:
    cfg = load_portfolio()
    ts = now_ist()
    today = ts.date().isoformat()

    navs = fetch_amfi_navs(codes=[f["amfi_code"] for f in cfg["funds"] if f.get("amfi_code")])
    print(f"[info] AMFI returned {len(navs)} schemes")

    state = read_json("state.json", {})
    latest = read_json("latest.json", None)
    history = read_json("history.json", [])

    updated_any = False

    for fund in cfg["funds"]:
        fid = fund["id"]
        code = fund.get("amfi_code")
        if code is None:
            print(f"[warn] {fid}: no amfi_code set, skipping")
            continue

        row = navs.get(str(code))
        if not row:
            print(f"[warn] {fid}: scheme code {code} not found in AMFI file")
            continue

        entry = state.setdefault(fid, {})
        prev_nav = entry.get("last_nav")
        new_nav = row["nav"]

        if entry.get("last_nav_date") == row["date"]:
            print(f"[info] {fid}: NAV unchanged ({row['date']}), no new trading day")
            continue

        # First run: back-solve units from the seed value in config.
        if not entry.get("units"):
            seed = float(fund.get("seed_value") or 0.0)
            entry["units"] = round(seed / new_nav, 4) if new_nav else 0.0
            print(f"[info] {fid}: seeded {entry['units']:.4f} units @ {new_nav}")

        # Captured before any SIP purchase below, so the actual-vs-predicted
        # rupee P&L grading further down compares like for like: estimate.py
        # computed its predicted rupee impact off this same pre-SIP unit
        # count (state.json isn't touched with new units until tonight), so
        # crediting today's new SIP units into the "actual" P&L would inflate
        # it with money that was never at risk of the day's price move.
        units_before_sip = entry.get("units")

        # Apply the SIP around its allocation day. A strict "today == exact
        # day" match means a single missed run (a workflow gap, a weekend,
        # AMFI publishing late) silently loses that whole month's purchase
        # forever, with no way to recover it later. Instead: buy it the
        # first time reconcile.py runs on or within a few days after the
        # target day, and use `sip_applied_month` to guarantee it happens
        # exactly once per month even if reconcile.py runs daily across
        # that whole window.
        SIP_GRACE_DAYS = 4
        # Judged on the NAV's own date, not on when this job happens to run: a run just after midnight still carries
        # the previous day's NAV, and the order is priced at the NAV of the day it executes.
        nav_day = _parse_amfi_date(row["date"])
        this_month = nav_day.strftime("%Y-%m")
        for sip in cfg.get("sips", []):
            if sip["fund_id"] != fid:
                continue
            day = sip["day_of_month"]
            due = day <= nav_day.day <= day + SIP_GRACE_DAYS
            if due and entry.get("sip_applied_month") != this_month:
                bought = sip["amount"] / new_nav
                entry["units"] = round(entry["units"] + bought, 4)
                entry["seed_invested"] = float(
                    entry.get("seed_invested", fund.get("seed_invested", 0))
                ) + sip["amount"]
                entry["sip_applied_month"] = this_month
                log_sip_transaction(fid, _parse_amfi_date(row["date"]), float(sip["amount"]), bought, new_nav)
                print(f"[info] {fid}: SIP +{bought:.4f} units (NAV of {nav_day}, target day {day})")

        # Grade the estimate we made earlier today. `stale` is a display-only
        # flag (estimate.py's post-close run sets it on every close estimate
        # to warn the UI it's not live) — it is NOT a signal that the number
        # underneath is untrustworthy, so grading must not gate on it. What
        # actually matters is whether `latest.json` holds an estimate from
        # the same trading day AMFI just published a NAV for.
        graded_day = _parse_amfi_date(row["date"])
        generated_at = latest.get("generated_at") if latest else None
        generated_day = (
            dt.datetime.fromisoformat(generated_at).date() if generated_at else None
        )
        if prev_nav and latest and generated_day == graded_day:
            actual_pct = (new_nav - prev_nav) / prev_nav * 100.0
            latest_fund = next(
                (f for f in latest["funds"] if f["id"] == fid), None
            )
            predicted = latest_fund["nav_move_pct"] if latest_fund else None
            if predicted is not None:
                actual_pl = (
                    round(units_before_sip * (new_nav - prev_nav), 2)
                    if units_before_sip
                    else None
                )
                history.append(
                    {
                        # The session being graded (the NAV's own date), not the date this job
                        # happened to run -- a late run past midnight IST used to label every row
                        # a day after the session it scored.
                        "date": graded_day.isoformat(),
                        "fund_id": fid,
                        "predicted_pct": predicted,
                        "actual_pct": round(actual_pct, 3),
                        "error_pct": round(abs(predicted - actual_pct), 3),
                        "direction_hit": (predicted >= 0) == (actual_pct >= 0),
                        "predicted_nav": latest_fund.get("projected_nav"),
                        "actual_nav": new_nav,
                        "predicted_pl_rupees": latest_fund.get("rupee_impact"),
                        "data_health": (latest.get("health") or {}).get("status"),
                        "band_rupees": latest_fund.get("band_rupees"),
                        "actual_pl_rupees": actual_pl,
                    }
                )
                print(
                    f"[score] {fid}: predicted {predicted:+.3f}% "
                    f"actual {actual_pct:+.3f}%"
                )

        entry["last_nav"] = new_nav
        entry["last_nav_date"] = row["date"]
        entry["amfi_name"] = row["name"]
        updated_any = True

    # Keep a rolling year; the git history holds the rest.
    cutoff = (ts.date() - dt.timedelta(days=365)).isoformat()
    history = [h for h in history if h["date"] >= cutoff]

    write_json("state.json", state)
    write_json("history.json", history)
    write_json("accuracy.json", summarise(history))
    if settle_latest(latest, state):
        write_json("latest.json", latest)

    if updated_any:
        print("[ok] reconciled")


def settle_latest(latest: dict | None, state: dict) -> bool:
    """Bring latest.json's money figures up to the NAVs reconcile just recorded.

    The dashboard reads latest.json, which estimate.py builds from the *previous* NAV plus an
    estimated move for the session. Once the real NAV is published (overnight) that estimate
    has been graded; leaving it would keep showing last night's pre-NAV value (and the graded
    session's "today" move) until the next session's first run. So: value, invested and
    NAV follow the new NAV, and the settled session's move is reset to zero. Idempotent --
    it only acts when a fund's NAV or units differ from state.
    """
    if not latest or not latest.get("funds"):
        return False
    try:
        session = dt.datetime.fromisoformat(latest["generated_at"]).date()
    except (KeyError, TypeError, ValueError):
        session = None
    changed = False
    for f in latest["funds"]:
        st = state.get(f["id"]) or {}
        units, nav = st.get("units"), st.get("last_nav")
        if not units or not nav:
            continue
        if session and st.get("last_nav_date") and _parse_amfi_date(st["last_nav_date"]) < session:
            continue            # this fund's NAV for the estimated session is not out yet (fund house late): keep its estimate, it still has to be graded
        if f.get("last_nav") is not None and abs(f["last_nav"] - nav) < 1e-9 \
                and abs(f["current_value"] - units * nav) < 1.0 \
                and not f.get("nav_move_pct") and not f.get("rupee_impact"):
            continue            # already settled (a stale estimate re-applied on top of the new NAV is not: it gets zeroed again)
        f["current_value"] = round(units * nav, 2)
        f["invested"] = float(st.get("seed_invested") or f.get("invested") or 0.0)
        f["last_nav"] = nav
        f["projected_nav"] = round(nav, 4)
        f["nav_move_pct"] = 0.0
        f["rupee_impact"] = 0.0
        f["band_rupees"] = 0.0
        changed = True
    if not changed:
        return False
    t = latest.setdefault("totals", {})
    value = sum(f["current_value"] for f in latest["funds"])
    invested = sum(f["invested"] for f in latest["funds"])
    t.update({
        "current_value": round(value, 2), "invested": round(invested, 2),
        "total_returns": round(value - invested, 2),
        "total_returns_pct": round((value - invested) / invested * 100.0, 2) if invested else 0.0,
        "today_impact": 0.0, "today_pct": 0.0, "band_rupees": 0.0,
    })
    latest["nav_settled"] = max((st.get("last_nav_date") or "") for st in state.values()) if state else None
    return True


def summarise(history: list[dict]) -> dict:
    """Rolling 30-sample accuracy, overall and per fund."""
    if not history:
        return {"samples": 0}

    def stats(rows: list[dict]) -> dict:
        rows = rows[-30:]
        n = len(rows)
        return {
            "samples": n,
            "mae_pct": round(sum(r["error_pct"] for r in rows) / n, 3),
            "direction_accuracy_pct": round(
                sum(1 for r in rows if r["direction_hit"]) / n * 100.0, 1
            ),
            "worst_error_pct": round(max(r["error_pct"] for r in rows), 3),
        }

    per_fund = {}
    for row in history:
        per_fund.setdefault(row["fund_id"], []).append(row)

    return {
        **stats(history),
        "per_fund": {fid: stats(rows) for fid, rows in per_fund.items()},
    }


if __name__ == "__main__":
    main()
