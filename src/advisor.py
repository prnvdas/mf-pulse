"""A plain-language read of "should I buy or sell today?" -> docs/data/advisor.json.

Rules-based and fully transparent: every line shows the number it rests on. It combines
  * the market mood (Tickertape's index, a popular contrarian gauge: fear tends to be a better time to invest than greed),
  * how expensive each part of the market is against its own history, weighted by what you actually hold,
  * the trend (Nifty against its moving averages) and foreign/domestic flows,
  * your own position: drawdown, SIP, tax situation.
and then says what each means for a long-term SIP investor. It never says "sell everything": selling is only raised
for money needed soon, or when mood and valuations are both stretched.

Honest about its limits: the back-test in mood.json shows valuation has been a weak guide to average returns (though
a better guide to how bad the worst year could be), and the mood index's own history is not public to test. So the
output is a reasoned tilt for patience and staging, not a prediction. Educational, not personalised financial advice.
"""
from __future__ import annotations

from common import load_portfolio, now_ist, read_json, write_json


def lakh(n: float) -> str:
    n = abs(n)
    if n >= 1e7:
        c = n / 1e7
        return f"₹{c:,.0f} crore" if c >= 100 else f"₹{c:.2f} crore".replace(".00 ", " ")
    if n >= 1e5:
        return f"₹{n / 1e5:.2f} lakh".replace(".00 ", " ")
    return f"₹{round(n):,}"


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def main() -> None:
    cfg, ts = load_portfolio(), now_ist()
    mood_d = read_json("mood.json", {}) or {}
    mood, val = mood_d.get("mood") or {}, mood_d.get("valuation") or []
    risk, tax, outlook = read_json("risk.json", {}) or {}, read_json("tax.json", {}) or {}, read_json("outlook.json", {}) or {}
    latest, news = read_json("latest.json", {}) or {}, read_json("news.json", {}) or {}
    flows = ((news.get("why") or {}).get("flows")) or {}
    sip_total = sum(float(s["amount"]) for s in cfg.get("sips", []))
    if not mood and not val:
        print("[error] no mood or valuation data; leaving advisor.json unchanged")
        raise SystemExit(1)

    # ---- 1. mood: contrarian mapping
    mv = mood.get("value")
    if mv is None:
        m_score = 0.0
    else:
        m_score = 2.0 if mv < 20 else 1.5 if mv < 30 else 0.5 if mv < 45 else 0.0 if mv < 55 else -0.5 if mv < 70 else -1.5 if mv < 80 else -2.0

    # ---- 2. valuation, weighted by what you hold (each fund's own benchmark)
    by = {r["index"]: r for r in val}
    fund_rows, wsum, v_score = [], 0.0, 0.0
    for f in cfg["funds"]:
        name = (f.get("analytics_benchmark") or {}).get("name", "")
        r = next((x for x in val if f["name"] in (x.get("mine") or [])), None)
        value = (read_json("state.json", {}).get(f["id"], {}).get("units") or 0) * (read_json("state.json", {}).get(f["id"], {}).get("last_nav") or 0)
        if r and value:
            fund_rows.append((f, r, value))
    total_val = sum(v for _, _, v in fund_rows) or 1
    for f, r, v in fund_rows:
        v_score += (v / total_val) * clamp((50 - r["score_pct"]) / 25, -2, 2)

    # ---- 3. trend
    vs_long, vs_short = mood.get("vs_long_avg_pct"), mood.get("vs_short_avg_pct")
    t_score = 0.0
    if vs_long is not None:
        t_score = -0.5 if vs_long < -2 and (vs_short is None or vs_short < 0) else 0.3 if vs_long > 2 else 0.0

    total = m_score + v_score + t_score
    if total >= 2.5:
        key, stance = "buy", "A good time to invest more, a little at a time"
    elif total >= 1.0:
        key, stance = "lean_buy", "You can invest a bit more, a little at a time"
    elif total > -1.0:
        key, stance = "hold", "Do not sell. Keep your SIPs going"
    elif total > -2.5:
        key, stance = "hold_no_add", "Do not sell. Do not add big one-time amounts now"
    else:
        key, stance = "trim", "Be careful: you could take some profit, a little at a time"
    headline = {
        "buy": "Do not sell. Keep your SIPs going. If you have extra money, invest it in 3 or 4 parts over the next 2 months.",
        "lean_buy": "Do not sell. Keep your SIPs going. If you have extra money, invest it in 3 or 4 parts, not all at once.",
        "hold": "You do not need to do anything today. Keep your SIPs going and do not sell.",
        "hold_no_add": "Keep your SIPs going, but do not add a big one-time amount now.",
        "trim": "Shares look costly. Keep your SIPs, do not add big amounts, and if you need money in the next few years, you could take some profit in parts.",
    }[key]

    # ---- reasons, each with its number
    reasons = []
    if mv is not None:
        extra = f" One month ago it was {mood['month_ago']:.0f}. One year ago it was {mood['year_ago']:.0f}." if mood.get("month_ago") is not None and mood.get("year_ago") is not None else ""
        reasons.append({"key": "mood", "title": "Market mood", "value": f"{mv:.0f} · {mood['zone']}", "effect": "+" if m_score > 0 else "-" if m_score < 0 else "=",
                        "text": f"The Market Mood Index ({mood['source'].split(' (')[0]}) is {mv:.0f} out of 100: {mood['zone'].lower()}.{extra} People are often most scared when prices are low, and most confident when prices are high. So fear is usually a better time to invest, and greed is a time to be careful. This often happens, but not always."})
    for f, r, v in sorted(fund_rows, key=lambda x: -x[2]):
        reasons.append({"key": "val_" + f["id"], "title": f"{r['label'].split(' (')[0]} · your {f['name'].split(' Fund')[0].replace(' Direct Growth', '')}",
                        "value": f"P/E {r['pe']} · {r['verdict'].lower()}", "effect": "+" if r["score_pct"] < 35 else "-" if r["score_pct"] > 65 else "=",
                        "text": f"The group of shares this fund is compared with has a P/E of {r['pe']} now. In the last 10 years it was usually {r['median_pe']}. So it is {abs(r['premium_pct']):.0f}% {'cheaper' if r['premium_pct'] < 0 else 'costlier'} than usual. It was cheaper than today only {r['pct_10y']}% of the time in the last 10 years, and {r['pct_5y']}% of the time in the last 5 years. Result: {r['verdict'].lower()}."})
    if vs_long is not None:
        reasons.append({"key": "trend", "title": "Direction", "value": f"Nifty {vs_long:+.1f}% vs its long average", "effect": "-" if t_score < 0 else "+" if t_score > 0 else "=",
                        "text": f"The Nifty ({mood.get('nifty'):,.0f}) is {abs(vs_long):.1f}% {'below' if vs_long < 0 else 'above'} its long-term average ({mood.get('long_avg'):,})"
                                + (f" and {abs(vs_short):.1f}% {'below' if vs_short < 0 else 'above'} its short-term average" if vs_short is not None else "")
                                + (". Prices are still falling, so they can get even cheaper. That is why new money should go in slowly over some weeks, not in one day." if t_score < 0 else ".")})
    if flows.get("fii") is not None or flows.get("dii") is not None:
        fii, dii = flows.get("fii"), flows.get("dii")
        bits = [f"foreign investors {'sold' if fii < 0 else 'bought'} {lakh(abs(fii) * 1e7)}" if fii is not None else None, f"big Indian investors {'sold' if dii < 0 else 'bought'} {lakh(abs(dii) * 1e7)}" if dii is not None else None]
        reasons.append({"key": "flows", "title": "Who is buying and selling", "value": " · ".join(b for b in bits if b), "effect": "=",
                        "text": "On the last market day, " + " and ".join(b for b in bits if b) + ". When foreign investors sell a lot, prices often feel pressure, and Indian investors may buy those shares. This helps explain the mood. It does not tell you what happens next."})
    dd = (risk.get("risk") or {}).get("current_drawdown_pct")
    if dd is not None:
        worst = (risk.get("risk") or {}).get("max_drawdown_pct")
        reasons.append({"key": "you", "title": "Your money", "value": f"{dd:+.1f}% from its top", "effect": "=",
                        "text": f"Your mix of funds is {abs(dd):.1f}% below its recent top. This is a normal small fall. The same mix fell as much as {abs(worst):.0f}% before and then came back. If you sell after a fall, a short-term fall becomes a real loss."})
    call = outlook.get("call") or {}
    if call:
        reasons.append({"key": "tomorrow", "title": "Next market day", "value": f"{call['colour'].upper()} · {call['p_call']:.0f}% chance", "effect": "=",
                        "text": "The guess for the next market day is only a chance, not much better than a coin toss. It may help a person who trades daily. It does not matter if you invest for many years. Do not buy or sell because of it."})

    # ---- where new money looks best (cheapest first among the categories your funds map to)
    where = sorted([{"label": r["label"], "fund": [m.split(" Fund")[0].replace(" Direct Growth", "") for m in r.get("mine") or []], "pe": r["pe"], "verdict": r["verdict"], "score_pct": r["score_pct"]}
                    for r in val], key=lambda x: x["score_pct"])
    mine_where = [w for w in where if w["fund"]]
    tilt = ""
    if len(mine_where) >= 2:
        a, z = mine_where[0], mine_where[-1]
        if z["score_pct"] - a["score_pct"] >= 25:
            tilt = (f"Of the share groups your funds invest in, {a['label'].split(' (')[0].lower()} look cheapest ({a['verdict'].lower()}) and {z['label'].split(' (')[0].lower()} look costliest ({z['verdict'].lower()}). "
                    f"So if you add extra money, put it more into {', '.join(a['fund'])} than into {', '.join(z['fund'])}. You can keep your regular SIPs as they are.")

    sell = []
    plan = (tax.get("harvest") or {}).get("plan") or []
    sa = tax.get("sell_all") or {}
    if tax:
        sell.append(f"If you sell everything today, you would pay about {lakh(sa.get('tax', 0))} in tax. This is a good reason not to sell just because of a market guess.")
    sell.append("Only sell money that you need in the next 3 years or so. Money for later goals is better left invested, even when prices fall.")
    if plan:
        p = plan[0]
        which = p['fund'].split(' Fund')[0].replace(' Direct Growth', '') + (f" folio {p['folio']}" if p.get('folio') else "")
        sell.append(f"If you need cash, first sell the units you bought long ago (for example in {which}). Their profit counts as long-term, and the first {lakh((tax.get('rates') or {}).get('ltcg_exempt_inr', 125000))} of long-term profit each year has no tax. Units bought recently may still be short-term (taxed at 20%).")
    sell.append("If you need a large amount, sell in 2 or 3 parts over some weeks, not all at once.")

    do_today = [f"Keep your {lakh(sip_total)} monthly SIP going. When prices are low, the same money buys more units. That is why SIPs work." if sip_total else "Keep your SIPs going."]
    if key in ("buy", "lean_buy"):
        do_today.append("If you have extra money: split it into 3 or 4 equal parts. Invest one part now and the others every 2 to 3 weeks. Prices are still going down, so this protects you if they fall more.")
    elif key in ("hold_no_add", "trim"):
        do_today.append("Wait with big one-time amounts until the mood calms down and prices are less costly.")
    else:
        do_today.append("If you have extra money, there is no hurry. It is fine to invest it slowly.")
    if tilt:
        do_today.append(tilt)
    do_today.append("Do not sell because of today's fall or because of the red or green guess for the next day.")

    watch = ["If the Market Mood goes above 70 (extreme greed) and small companies look costly compared with their past, stop adding big amounts and think about taking some profit.",
             "If it stays below 30, nothing changes: keep investing a little at a time. After a time of fear, prices usually take months, not days, to come back.",
             (f"If the Nifty closes above its long-term average ({mood['long_avg']:,}) again, the direction has changed: invest any remaining parts." if mood.get("long_avg") else "Watch if the Nifty goes back above its long-term average.")]

    bt = mood_d.get("valuation_backtest") or {}
    evidence = None
    if bt.get("buckets"):
        b = {x["bucket"]: x for x in bt["buckets"]}
        c, d = b.get("Cheapest third"), b.get("Dearest third")
        if c and d:
            evidence = (f"How much can you trust this? We looked at the Nifty 50 since {bt['from'][:4]}. After months when it looked cheap, it usually gave {c['median_3y']:.1f}% a year over the next 3 years. "
                        f"After months when it looked costly, it gave {d['median_3y']:.1f}%. So cheap or costly did not tell much about the usual return. But it did tell about bad cases: the worst next year after cheap months was {c['worst_1y']:.0f}%, and after costly months {d['worst_1y']:.0f}%. "
                        "So use these signs to be patient and to invest new money slowly. They do not predict the future.")

    # ---- the one-glance version: three short lines and a few signal chips
    short = {"buy": "Extra money? Invest it in 3-4 parts, 2-3 weeks apart.", "lean_buy": "Extra money? Invest it in 3-4 parts, 2-3 weeks apart.",
             "hold": "Extra money? No hurry. Invest it slowly.", "hold_no_add": "Do not add big amounts now.", "trim": "Do not add big amounts. Take some profit in parts if you need money soon."}[key]
    quick = [f"Keep your {lakh(sip_total)} monthly SIP going." if sip_total else "Keep your SIPs going.", short]
    if tilt and mine_where and len(mine_where) >= 2:
        quick.append(f"Put extra money into {', '.join(mine_where[0]['fund'])} rather than {', '.join(mine_where[-1]['fund'])}.")
    quick.append("Do not sell because of today's fall or the next-day guess.")
    chips = []
    if mv is not None:
        chips.append({"label": "Market mood", "value": f"{mv:.0f} · {mood['zone'].lower()}", "effect": "+" if m_score > 0 else "-" if m_score < 0 else "="})
    for f, r, v in sorted(fund_rows, key=lambda x: -x[2]):
        chips.append({"label": r["label"].split(" (")[0], "value": r["verdict"].lower(), "effect": "+" if r["score_pct"] < 35 else "-" if r["score_pct"] > 65 else "="})
    if vs_long is not None:
        chips.append({"label": "Direction", "value": f"{abs(vs_long):.1f}% {'below' if vs_long < 0 else 'above'} average", "effect": "-" if t_score < 0 else "+" if t_score > 0 else "="})

    write_json("advisor.json", {"quick": quick, "chips": chips,"generated_at": ts.isoformat(), "mood_as_of": mood.get("as_of"), "stance": stance, "stance_key": key, "headline": headline,
                                "score": {"mood": round(m_score, 1), "valuation": round(v_score, 1), "trend": round(t_score, 1), "total": round(total, 1)},
                                "reasons": reasons, "do_today": do_today, "where_to_add": where, "if_you_sell": sell, "watch": watch, "evidence": evidence,
                                "disclaimer": "This is general information from public market data. It is not personal advice and not from a SEBI-registered adviser. It does not know your goals, your timeline or your income. Shares can stay cheap or costly for a long time."})
    print(f"[ok] advisor.json: {stance} (score {total:+.1f}: mood {m_score:+.1f}, valuation {v_score:+.1f}, trend {t_score:+.1f})")


if __name__ == "__main__":
    main()
