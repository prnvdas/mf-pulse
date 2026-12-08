"""Backend unit tests: the small pure pieces whose mistakes have cost real money-numbers before.

    python -m unittest discover -s tests -p "test_*.py"      (from the repo root; needs requirements.txt)
"""
import datetime as dt
import json
import pathlib
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

import common  # noqa: E402
import detect_sips  # noqa: E402
import health  # noqa: E402
import import_statement  # noqa: E402
import housekeeping  # noqa: E402
import import_transactions as itx  # noqa: E402
import estimate  # noqa: E402
import fetch_holdings  # noqa: E402
import fund_meta  # noqa: E402
import picks  # noqa: E402
import recap  # noqa: E402
import reconcile  # noqa: E402
import snapshot  # noqa: E402
import tax  # noqa: E402
import trend  # noqa: E402
import validate_data  # noqa: E402

D = dt.date


class ValidateData(unittest.TestCase):
    def test_nan_and_wrong_shapes_are_caught(self):
        with tempfile.TemporaryDirectory() as td:
            t = pathlib.Path(td)
            (t / "ok.json").write_text('{"a": 1}')
            (t / "nan.json").write_text('{"v": NaN}')
            (t / "inf.json").write_text('{"v": -Infinity}')
            (t / "history.json").write_text('{"not": "a list"}')
            (t / "portfolio_history.json").write_text('{"points": [{"d": "2026-01-01", "v": null, "i": 1}]}')
            (t / "broken.json").write_text("{")
            got = {p.name: validate_data.check(p) for p in sorted(t.glob("*.json"))}
        self.assertIsNone(got["ok.json"])
        for name in ("nan.json", "inf.json", "history.json", "portfolio_history.json", "broken.json"):
            self.assertIsNotNone(got[name], name)

    def test_every_committed_data_file_is_valid(self):
        bad = {p.name: w for p in validate_data.DATA.glob("*.json") if (w := validate_data.check(p))}
        self.assertEqual(bad, {})


class DetectSips(unittest.TestCase):
    def rows(self, fund, amounts_by_month):
        return [(D(y, m, day), fund, a) for (y, m, day), a in amounts_by_month]

    def test_amount_day_and_stamp_duty_rounding(self):
        rows = self.rows("f", [((2026, 7, 1), 49997.5), ((2026, 8, 3), 49997.5), ((2026, 9, 1), 49997.5), ((2026, 10, 1), 49997.5), ((2026, 10, 1), 499975.0)])
        sips, checked = detect_sips.detect(rows)
        self.assertEqual(sips, [{"fund_id": "f", "amount": 50000, "day_of_month": 1}])
        self.assertEqual(checked, ["f"])

    def test_old_amount_after_a_step_up_is_not_the_sip(self):
        rows = self.rows("f", [((2026, 4, 1), 24998.0), ((2026, 5, 4), 24998.0), ((2026, 6, 1), 24998.0), ((2026, 7, 1), 49997.0), ((2026, 8, 3), 49997.0), ((2026, 9, 1), 49997.0)])
        self.assertEqual(detect_sips.detect(rows)[0][0]["amount"], 50000)

    def test_stopped_sip_is_dropped_but_fund_is_still_checked(self):
        rows = self.rows("f", [((2026, 3, 1), 10000.0), ((2026, 4, 1), 10000.0), ((2026, 5, 1), 10000.0)]) + [(D(2026, 10, 5), "g", 1000.0)]
        sips, checked = detect_sips.detect(rows)
        self.assertEqual([s["fund_id"] for s in sips], [])
        self.assertEqual(checked, ["f", "g"])

    def test_one_off_lumpsums_are_not_sips(self):
        rows = self.rows("f", [((2026, 8, 5), 100000.0), ((2026, 9, 18), 500000.0), ((2026, 10, 1), 250000.0)])
        self.assertEqual(detect_sips.detect(rows)[0], [])


class Reconcile(unittest.TestCase):
    def test_sip_line_is_appended_once_and_only_if_the_file_exists(self):
        with tempfile.TemporaryDirectory() as td:
            old, reconcile.CONFIG = reconcile.CONFIG, pathlib.Path(td)
            try:
                reconcile.log_sip_transaction("x", D(2026, 11, 2), 50000, 300.1, 166.6)
                self.assertFalse((reconcile.CONFIG / "transactions.csv").exists())
                (reconcile.CONFIG / "transactions.csv").write_text("date,fund_id,amount,units,nav\n2026-10-01,x,1.00,1.0000,1")   # no trailing newline
                reconcile.log_sip_transaction("x", D(2026, 11, 2), 50000, 300.1, 166.6)
                reconcile.log_sip_transaction("x", D(2026, 11, 2), 50000, 300.1, 166.6)
                lines = (reconcile.CONFIG / "transactions.csv").read_text().splitlines()
            finally:
                reconcile.CONFIG = old
        self.assertEqual(lines[-1], "2026-11-02,x,50000.00,300.1000,166.6")
        self.assertEqual(len(lines), 3)


class Snapshot(unittest.TestCase):
    def test_non_finite_values_never_reach_the_file(self):
        with self.assertRaises(AssertionError):
            snapshot.point("2026-01-01", {"a": (float("nan"), 1.0)})
        p = snapshot.point("2026-01-01", {"a": (10.0, 8.0), "b": (5.0, 5.0)})
        self.assertEqual((p["v"], p["i"]), (15.0, 13.0))


class Health(unittest.TestCase):
    def w(self, f1, b1, r1, f3=None, b3=None, r3=None, of=20):
        return {"1Y": {"fund": f1, "bench": b1, "rank": r1, "of": of if r1 else None},
                "3Y": {"fund": f3, "bench": b3, "rank": r3, "of": of if r3 else None}, "5Y": {}}

    def test_verdicts(self):
        self.assertEqual(health.verdict(self.w(5, 3, 4, 14, 12, 3), 5)[0], "good")
        self.assertEqual(health.verdict(self.w(5, 3, 10, 14, 12, 12), 5)[1], "Better than benchmark, middle of its type")
        self.assertEqual(health.verdict(self.w(5, 3, 18, 14, 12, 19), 5)[1], "Better than benchmark, behind similar funds")
        self.assertEqual(health.verdict(self.w(-2, 3, 18, 6, 12, 18), 5)[0], "weak")
        self.assertEqual(health.verdict(self.w(None, None, None), 0.5)[0], "new")

    def test_cagr_needs_enough_history(self):
        import pandas as pd
        s = pd.Series([100.0, 121.0], index=pd.to_datetime(["2024-01-01", "2026-01-01"]))
        self.assertAlmostEqual(health.cagr(s, pd.Timestamp("2026-01-01"), 2), 10.0, places=0)
        self.assertIsNone(health.cagr(s, pd.Timestamp("2026-01-01"), 5))


class ImportTransactions(unittest.TestCase):
    FUNDS = [{"id": "axis", "name": "Axis Small Cap Fund Direct Growth"}, {"id": "jio", "name": "JioBlackRock Flexi Cap Fund Direct Growth"}]

    def report(self, rows):
        import openpyxl
        wb = openpyxl.Workbook(); ws = wb.active
        ws.append(["Name", "TEST USER"]); ws.append(["PAN", "AAAAA0000A"]); ws.append([])
        ws.append(["Scheme Name", "Transaction Type", "Units", "NAV", "Amount", "Date"])
        for r in rows:
            ws.append(r)
        f = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False); wb.save(f.name)
        return f.name

    def test_types_signs_and_strict_matching(self):
        path = self.report([
            ["Axis Small Cap Fund Direct Growth", "PURCHASE", 10, 100, 1000, dt.datetime(2024, 1, 5)],
            ["Axis Small Cap Fund Direct Growth", "REDEEM", 4, 125, 500, "10-Feb-2024"],
            ["Parag Parikh Flexi Cap Fund Direct Growth", "PURCHASE", 5, 60, 300, dt.datetime(2024, 2, 1)],   # must NOT land in JioBlackRock
            ["JioBlackRock Flexi Cap Fund Direct Growth", "PURCHASE", 3, 10, 30, dt.datetime(2025, 10, 13)],
            ["Axis Small Cap Fund Direct Growth", "PURCHASE", 1, 100, 100, dt.datetime(2024, 3, 1)],
        ])
        tx, skipped = itx.parse(path, {"funds": self.FUNDS})
        self.assertEqual([(t["fund_id"], t["amount"], t["units"]) for t in tx],
                         [("axis", 1000.0, 10.0), ("axis", -500.0, -4.0), ("axis", 100.0, 1.0), ("jio", 30.0, 3.0)])
        self.assertTrue(any(n.startswith("Parag Parikh") for n in skipped["unmatched"]))

    def test_a_statement_is_not_a_transaction_report(self):
        import openpyxl
        wb = openpyxl.Workbook(); wb.active.append(["Scheme Name", "Folio No.", "Units", "Invested Value"])
        f = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False); wb.save(f.name)
        self.assertFalse(itx.is_transaction_report(f.name))


class FundChanges(unittest.TestCase):
    def snap(self, **k):
        base = {"expense_ratio": 0.69, "lead_manager": "A Lead", "managers": ["A Lead", "B Co"], "aum_cr": 1000.0}
        base.update(k)
        return base

    def test_first_run_starts_the_history_with_no_events(self):
        r = fund_meta.track_changes(None, self.snap(), "2026-10-16")
        self.assertEqual(r["events"], [])
        self.assertEqual(len(r["history"]), 1)

    def test_manager_cost_and_size_changes_become_events(self):
        old = fund_meta.track_changes(None, self.snap(), "2026-09-01")
        new = fund_meta.track_changes(old, self.snap(lead_manager="C New", managers=["C New", "B Co"], expense_ratio=0.75, aum_cr=1300.0), "2026-10-06")
        kinds = sorted(e["kind"] for e in new["events"])
        self.assertEqual(kinds, ["cost", "manager", "size"])
        self.assertTrue(any("A Lead → C New" in e["text"] for e in new["events"]))

    def test_small_wobbles_are_not_events_and_a_rerun_the_same_day_is_idempotent(self):
        old = fund_meta.track_changes(None, self.snap(), "2026-09-01")
        new = fund_meta.track_changes(old, self.snap(expense_ratio=0.70, aum_cr=1100.0), "2026-10-06")
        self.assertEqual(new["events"], [])
        again = fund_meta.track_changes(new, self.snap(expense_ratio=0.70, aum_cr=1100.0), "2026-10-06")
        self.assertEqual(len(again["history"]), len(new["history"]))


class Recap(unittest.TestCase):
    def test_formatting(self):
        self.assertEqual(recap.money(-17983, True), "−₹17,983")
        self.assertEqual(recap.money(2100000), "₹21.00 L")
        self.assertEqual(recap.money(10500000), "₹1.05 Cr")
        self.assertEqual(recap.pct(-0.173), "−0.17%")
        self.assertEqual(recap.pct(1.6, 1), "+1.6%")

    def test_next_session_skips_weekends_and_holidays_and_says_why(self):
        hol = [{"date": "2026-10-20", "name": "Dussehra"}, {"date": "2026-10-17", "name": "Saturday thing", "weekend": True}]
        self.assertEqual(recap.next_session(D(2026, 10, 16), hol), (D(2026, 10, 19), None))        # Friday -> Monday
        self.assertEqual(recap.next_session(D(2026, 10, 19), hol), (D(2026, 10, 21), "Dussehra"))   # Monday -> Wednesday, because of the holiday


class Benchmarks(unittest.TestCase):
    def test_same_money_same_dates_in_an_index(self):
        import pandas as pd
        import yfinance
        dates = pd.bdate_range("2023-01-02", periods=600)
        prices = pd.Series([10.0] * 2 + [12.0] * 598, index=dates)
        old, yfinance.download = yfinance.download, lambda *a, **k: pd.DataFrame({"Close": prices})
        try:
            pts = [{"d": dates[0].date().isoformat(), "v": 100.0, "i": 100.0}, {"d": dates[2].date().isoformat(), "v": 190.0, "i": 150.0}, {"d": dates[3].date().isoformat(), "v": 200.0, "i": 150.0}]
            pts += [{"d": dates[k].date().isoformat(), "v": 200.0, "i": 150.0} for k in range(4, 600)]
            got = snapshot.add_benchmarks(pts)
        finally:
            yfinance.download = old
        self.assertIn("n", got)
        self.assertEqual(pts[0]["n"], 100)                 # 100 in at price 10 -> 10 units worth 100
        self.assertEqual(pts[2]["n"], round((10 + 50 / 12) * 12))   # +50 on day 3 buys 50/12 units; priced at 12
        self.assertEqual(pts[3]["n"], pts[2]["n"])         # no new money, same price


class SettledSessions(unittest.TestCase):
    def test_nav_published_means_nothing_left_to_estimate(self):
        f = lambda d: {"last_nav_date": d}
        self.assertTrue(estimate.nav_published([f("13-Oct-2026"), f("13-Oct-2026")], D(2026, 10, 13)))
        self.assertFalse(estimate.nav_published([f("13-Oct-2026"), f("12-Oct-2026")], D(2026, 10, 13)))   # one fund still waiting
        self.assertFalse(estimate.nav_published([f("12-Oct-2026")], D(2026, 10, 13)))
        self.assertFalse(estimate.nav_published([{"last_nav_date": None}], D(2026, 10, 13)))
        self.assertFalse(estimate.nav_published([], D(2026, 10, 13)))

    def test_settle_zeroes_a_stale_estimate_stacked_on_a_published_nav(self):
        state = {"x": {"units": 100.0, "last_nav": 10.0}}
        latest = {"funds": [{"id": "x", "last_nav": 10.0, "current_value": 1000.0, "invested": 900.0, "projected_nav": 10.5, "nav_move_pct": 5.0,
                             "rupee_impact": 50.0, "band_rupees": 9.0}], "totals": {}}
        self.assertTrue(reconcile.settle_latest(latest, state))
        f = latest["funds"][0]
        self.assertEqual((f["nav_move_pct"], f["rupee_impact"], f["projected_nav"]), (0.0, 0.0, 10.0))
        self.assertEqual(latest["totals"]["today_impact"], 0.0)
        self.assertFalse(reconcile.settle_latest(latest, state))      # idempotent

    def test_a_fund_whose_nav_is_late_keeps_its_estimate_until_it_is_graded(self):
        # 27 Nov 2026: Axis published, Mirae did not; settling Mirae too wiped its -0.297% estimate, and the next run graded the NAV against 0%
        state = {"a": {"units": 100.0, "last_nav": 11.0, "last_nav_date": "27-Nov-2026"}, "m": {"units": 100.0, "last_nav": 10.0, "last_nav_date": "26-Nov-2026"}}
        fund = lambda i, nav: {"id": i, "last_nav": nav, "current_value": 100 * nav, "invested": 900.0, "projected_nav": nav * 1.01, "nav_move_pct": 1.0, "rupee_impact": nav, "band_rupees": 5.0}
        latest = {"generated_at": "2026-11-27T16:55:31+05:30", "funds": [fund("a", 10.9), fund("m", 10.0)], "totals": {}}
        self.assertTrue(reconcile.settle_latest(latest, state))
        a, m = latest["funds"]
        self.assertEqual((a["nav_move_pct"], a["last_nav"]), (0.0, 11.0))          # published: settled
        self.assertEqual((m["nav_move_pct"], m["rupee_impact"], m["band_rupees"]), (1.0, 10.0, 5.0))   # late: estimate kept for grading
        state["m"].update(last_nav=10.1, last_nav_date="27-Nov-2026")               # Mirae publishes the next morning
        self.assertTrue(reconcile.settle_latest(latest, state))
        self.assertEqual((latest["funds"][1]["nav_move_pct"], latest["funds"][1]["last_nav"]), (0.0, 10.1))

    def test_a_statement_that_changes_units_and_invested_reaches_the_top_of_the_page(self):
        latest = {"funds": [{"id": "f", "name": "F", "current_value": 1000.0, "invested": 800.0, "last_nav": 10.0, "nav_move_pct": 0.0, "rupee_impact": 0.0}],
                  "totals": {"current_value": 1000.0, "invested": 800.0}}
        state = {"f": {"units": 105.0, "last_nav": 10.0, "seed_invested": 880.0, "last_nav_date": "03-Nov-2026"}}   # the statement: 5 more units, 80 more invested
        self.assertTrue(reconcile.settle_latest(latest, state))
        self.assertEqual(latest["funds"][0]["current_value"], 1050.0)
        self.assertEqual(latest["totals"]["current_value"], 1050.0)
        self.assertEqual(latest["totals"]["invested"], 880.0)
        self.assertEqual(latest["totals"]["total_returns"], 170.0)


class Attribution(unittest.TestCase):
    HOLD = {"f1": {"holdings": [{"name": "A Ltd", "ticker": "A.NS", "weight_pct": 30.0}, {"name": "B Ltd", "ticker": "B.NS", "weight_pct": 20.0},
                                {"name": "C Ltd", "ticker": "C.NS", "weight_pct": 10.0}], "cash_pct": 5.0}}
    FUNDA = {"A.NS": {"sector": "Financial Services"}, "B.NS": {"sector": "Healthcare"}}

    def _run(self, moves):
        fund = {"id": "f1", "name": "Test Fund", "units": 10000.0, "last_nav": 100.0, "ter_annual_pct": 0.73, "benchmark_ticker": "^BM", "seed_invested": 900000.0}
        cfg = {"estimator": {"tail_model": "benchmark"}}
        with unittest.mock.patch.object(estimate, "load_holdings", lambda fid: self.HOLD[fid]):
            r = estimate.estimate_fund(fund, cfg, moves)
        return fund, r, estimate.build_attribution([fund], [r], moves, self.FUNDA, "2026-10-30", "final", holdings_of=lambda fid: self.HOLD[fid])

    def test_the_pieces_add_up_to_the_estimate(self):
        fund, r, att = self._run({"A.NS": 2.0, "B.NS": -1.0, "C.NS": None, "^BM": 0.5})
        f = att["funds"][0]
        parts = sum(x["impact"] for x in f["sectors"]) + f["other_sectors_rs"] + f["unpriced_rs"] + f["cost_rs"]
        self.assertAlmostEqual(parts, f["impact"], delta=3)                  # within rounding to whole rupees
        self.assertEqual(f["impact"], round(r["rupee_impact"]))
        self.assertEqual({x["sector"] for x in f["sectors"]}, {"Financials", "Healthcare"})
        self.assertEqual(att["portfolio"]["impact"], f["impact"])

    def test_market_versus_fund_split(self):
        fund, r, att = self._run({"A.NS": 2.0, "B.NS": -1.0, "C.NS": None, "^BM": 0.5})
        f = att["funds"][0]
        self.assertEqual(f["market_rs"], round(1_000_000 * 0.5 / 100))        # what the benchmark did to this much money
        self.assertAlmostEqual(f["market_rs"] + f["selection_rs"], f["impact"], delta=1)
        self.assertAlmostEqual(f["vs_benchmark_pp"], f["nav_move_pct"] - 0.5, places=2)

    def test_benchmark_name_comes_from_the_market_quotes(self):
        fund, r, _ = self._run({"A.NS": 2.0, "B.NS": -1.0, "C.NS": None, "^BM": 0.5})
        att = estimate.build_attribution([fund], [r], {"A.NS": 2.0, "B.NS": -1.0, "^BM": 0.5}, self.FUNDA, "2026-10-30", "final",
                                         holdings_of=lambda fid: self.HOLD[fid], market=[{"ticker": "^BM", "name": "Test Index", "move_pct": 0.5}])
        self.assertEqual(att["funds"][0]["benchmark"]["name"], "Test Index")

    def test_helped_and_hurt_are_the_right_stocks(self):
        fund, r, att = self._run({"A.NS": 2.0, "B.NS": -1.0, "C.NS": None, "^BM": 0.5})
        f = att["funds"][0]
        self.assertEqual([x["name"] for x in f["helped"]], ["A Ltd"])
        self.assertEqual([x["name"] for x in f["hurt"]], ["B Ltd"])

    def test_no_benchmark_quote_means_no_split_not_a_wrong_one(self):
        fund, r, att = self._run({"A.NS": 2.0, "B.NS": -1.0, "C.NS": None})
        f = att["funds"][0]
        self.assertIsNone(f["market_rs"]); self.assertIsNone(f["vs_benchmark_pp"]); self.assertIsNone(att["portfolio"]["market_rs"])


class SipStepUp(unittest.TestCase):
    def _rows(self, extra):
        base = [(D(2026, m, 1), "f", 9999.0) for m in range(5, 11)]            # May to October: the old SIP of about 10,000
        return base + extra

    def test_a_new_amount_on_the_sip_day_is_a_step_up(self):
        sips, _ = detect_sips.detect(self._rows([(D(2026, 11, 2), "f", 10999.0)]))
        self.assertEqual(sips[0]["amount"], 11000)

    def test_a_lump_sum_on_another_day_is_not(self):
        sips, _ = detect_sips.detect(self._rows([(D(2026, 11, 14), "f", 20000.0)]))
        self.assertEqual(sips[0]["amount"], 10000)

    def test_a_purchase_alongside_the_old_sip_is_not(self):
        sips, _ = detect_sips.detect(self._rows([(D(2026, 11, 1), "f", 9999.0), (D(2026, 11, 2), "f", 20000.0)]))
        self.assertEqual(sips[0]["amount"], 10000)

    def test_a_far_off_amount_on_the_sip_day_is_not(self):
        sips, _ = detect_sips.detect(self._rows([(D(2026, 11, 2), "f", 60000.0)]))      # more than double: a lump sum, not a step-up
        self.assertEqual(sips[0]["amount"], 10000)

    def test_two_months_at_the_new_amount_settle_it(self):
        sips, _ = detect_sips.detect(self._rows([(D(2026, 11, 2), "f", 10999.0), (D(2026, 12, 1), "f", 10999.0)]))
        self.assertEqual(sips[0]["amount"], 11000)


class SipEnds(unittest.TestCase):
    SIPS = [{"fund_id": "a", "amount": 1, "day_of_month": 1}, {"fund_id": "b", "amount": 1, "day_of_month": 1}]

    def _at(self, y, m, d):
        return unittest.mock.patch.object(common, "now_ist", lambda: dt.datetime(y, m, d, tzinfo=common.IST))

    def test_a_sip_is_counted_through_its_last_month_then_stops(self):
        with self._at(2026, 10, 31):
            self.assertEqual([s["fund_id"] for s in common.live_sips(self.SIPS, {"a": "2026-10"})], ["a", "b"])
        with self._at(2026, 11, 1):
            self.assertEqual([s["fund_id"] for s in common.live_sips(self.SIPS, {"a": "2026-10"})], ["b"])

    def test_no_end_dates_changes_nothing(self):
        with self._at(2030, 1, 1):
            self.assertEqual(common.live_sips(self.SIPS, None), self.SIPS)
            self.assertEqual(common.live_sips(self.SIPS, {}), self.SIPS)


class HolidayHealth(unittest.TestCase):
    def test_no_prices_on_a_holiday_is_not_a_fault(self):
        self.assertEqual(estimate.holiday_health()["status"], "ok")
        self.assertEqual(estimate.holiday_health()["issues"], [])

    def test_the_same_zero_prices_on_a_trading_day_still_hold_the_estimate_back(self):
        h = estimate.data_health({"tickers": 264, "gap": 0, "repaired": 0, "unverified": 0, "outliers": [], "verifiable": True}, 0, 264, [], [])
        self.assertEqual(h["status"], "bad")


class DataHealth(unittest.TestCase):
    NIFTY = [{"ticker": "^NSEI", "move_pct": 1.6}]
    FUND = [{"name": "A Fund Direct Growth", "coverage_pct": 90, "nav_move_pct": 1.2}]

    def test_clean_data_is_ok(self):
        h = estimate.data_health({"tickers": 100, "gap": 0, "repaired": 0, "unverified": 0, "outliers": [], "verifiable": True}, 100, 100, self.FUND, self.NIFTY)
        self.assertEqual((h["status"], h["issues"]), ("ok", []))

    def test_an_index_frozen_on_yesterdays_close_is_left_out_of_the_ticker(self):
        import datetime as dt
        from unittest import mock
        quote = lambda level: {"level": level, "t": estimate.now_ist()}
        def run(level):
            with mock.patch.object(estimate, "INDICES", [("Sensex", "^BSESN")]), \
                 mock.patch.object(estimate, "index_dates", lambda: [dt.date(2026, 11, 6), dt.date(2026, 11, 8)]), \
                 mock.patch.object(estimate.yf, "download", side_effect=Exception("offline")), \
                 mock.patch.object(estimate, "previous_closes", lambda *a, **k: {"^BSESN": 81028.0}), \
                 mock.patch.object(estimate, "nse_index_closes", lambda d: {}), \
                 mock.patch.object(estimate, "chart_quote", lambda t: quote(level)):
                return estimate.fetch_indices()
        self.assertEqual(run(81028.0), [])                        # Yahoo's Sensex all through the Muhurat session: not a 0.00% day
        self.assertEqual([x["move_pct"] for x in run(81274.41)], [0.3])

    def test_shares_all_frozen_while_the_index_moves_holds_the_estimate(self):
        # the Diwali Muhurat session: indices live, every share still at Friday's close (a move of exactly 0.0)
        base = {"tickers": 264, "gap": 0, "repaired": 0, "unverified": 0, "outliers": [], "verifiable": True}
        h = estimate.data_health({**base, "priced": 264, "flat": 264}, 264, 264, self.FUND, self.NIFTY)
        self.assertEqual(h["status"], "bad")
        self.assertIn("no price change for 264 of 264", h["issues"][0]["text"])
        # a normal day has a few unchanged stocks, and a tiny sample proves nothing
        self.assertEqual(estimate.data_health({**base, "priced": 264, "flat": 12}, 264, 264, self.FUND, self.NIFTY)["status"], "ok")
        self.assertEqual(estimate.data_health({**base, "priced": 10, "flat": 10}, 10, 10, self.FUND, self.NIFTY)["status"], "ok")

    def test_a_yahoo_gap_that_was_fully_repaired_is_only_a_note(self):
        h = estimate.data_health({"tickers": 264, "gap": 261, "repaired": 261, "unverified": 0, "outliers": [], "verifiable": True}, 264, 264, self.FUND, self.NIFTY)
        self.assertEqual(h["status"], "ok")                       # nothing for the front page to say
        self.assertEqual(h["issues"][0]["level"], "info")
        self.assertIn("261", h["issues"][0]["text"])

    def test_a_gap_that_could_not_be_repaired_is_a_warning(self):
        h = estimate.data_health({"tickers": 264, "gap": 261, "repaired": 100, "unverified": 0, "outliers": [], "verifiable": True}, 264, 264, self.FUND, self.NIFTY)
        self.assertEqual(h["status"], "warn")

    def test_unverifiable_closes_or_missing_prices_hold_the_estimate(self):
        self.assertEqual(estimate.data_health({"tickers": 100, "gap": 40, "repaired": 5, "unverified": 35, "outliers": [], "verifiable": True}, 100, 100, self.FUND, self.NIFTY)["status"], "bad")
        self.assertEqual(estimate.data_health({"tickers": 100, "verifiable": True}, 30, 100, self.FUND, self.NIFTY)["status"], "bad")

    def test_oddities_are_flagged(self):
        h = estimate.data_health({"tickers": 100, "gap": 0, "unverified": 0, "outliers": [("ABC.NS", -48.0)], "verifiable": True}, 99, 100,
                                 [{"name": "B Fund", "coverage_pct": 90, "nav_move_pct": -2.5}], self.NIFTY)
        texts = " ".join(i["text"] for i in h["issues"])
        self.assertEqual(h["status"], "warn")
        self.assertIn("ABC -48%", texts)                                        # split/bonus-style price, ignored
        self.assertIn("far from the Nifty", texts)                              # -2.5% against +1.6%
        self.assertEqual(estimate.data_health({"tickers": 1, "verifiable": True}, 1, 1, [], [])["issues"][0]["level"], "warn")   # no Nifty quote


class PreviousCloses(unittest.TestCase):
    def series(self, days, closes):
        import pandas as pd
        return pd.Series(closes, index=pd.to_datetime([f"2026-10-{d:02d}" for d in days]))

    def test_gap_in_yahoos_daily_bars_is_repaired_from_intraday(self):
        sessions = [D(2026, 10, 8), D(2026, 10, 9), D(2026, 10, 12), D(2026, 10, 13)]
        closes = {"GAP": self.series([8, 9, 13], [100.0, 101.0, 110.0]),          # the 12th is missing: 110 vs 101 would be a 2-day move
                  "FULL": self.series([8, 9, 12, 13], [50.0, 51.0, 52.0, 53.0]),
                  "STALE": self.series([8, 9, 12], [10.0, 11.0, 12.0])}           # no bar for the 13th yet
        old, estimate.intraday_close_on = estimate.intraday_close_on, lambda tk, day: {t: 105.0 for t in tk} if day == D(2026, 10, 12) else {}
        try:
            got = estimate.previous_closes(["GAP", "FULL", "STALE", "NONE"], closes, sessions)
        finally:
            estimate.intraday_close_on = old
        self.assertEqual(got["GAP"], 105.0)
        self.assertEqual(got["FULL"], 52.0)
        self.assertEqual(got["STALE"], 12.0)
        self.assertEqual(got["NONE"], 105.0)                                      # no daily data at all: also repaired

    def test_needs_two_sessions(self):
        self.assertEqual(estimate.previous_closes(["A"], {}, [D(2026, 10, 13)]), {})


class Picks(unittest.TestCase):
    def test_track_record_scores_old_picks_against_the_benchmark(self):
        today = dt.date.today()
        old = (today - dt.timedelta(days=35)).isoformat()
        young = (today - dt.timedelta(days=7)).isoformat()
        hist = [{"week_of": old, "generated_at": old, "crypto": [{"id": "a", "price": 10.0}, {"id": "b", "price": 10.0}], "stocks": [], "bench": {"btc": 100.0, "nifty500": 100.0}},
                {"week_of": young, "generated_at": young, "crypto": [{"id": "a", "price": 20.0}], "stocks": [], "bench": {"btc": 100.0, "nifty500": 100.0}}]
        rec = picks.track_record(hist, {"a": 15.0, "b": 8.0}, {}, 110.0, 120.0)
        first = [r for r in rec["rows"] if r["week_of"] == old][0]
        self.assertEqual((first["bench_pct"], first["n"]), (20.0, 2))
        self.assertEqual(first["avg_pct"], 15.0)        # (+50% and -20%) / 2
        self.assertEqual(first["beat"], 1)              # only 'a' beat Bitcoin's +20%
        self.assertEqual(rec["summary"]["crypto"]["weeks"], 1)    # the 7-day-old week is too young for the summary
        self.assertEqual(len([r for r in rec["rows"] if r["week_of"] == young]), 1)

    def test_helpers_survive_bad_numbers(self):
        self.assertIsNone(picks.fnum(float("nan")))
        self.assertIsNone(picks.fnum("x"))
        self.assertEqual(picks.fnum("3.5"), 3.5)
        import pandas as pd
        self.assertEqual(list(picks.pct_rank(pd.Series([1.0, 2.0, 3.0]))), [1 / 3, 2 / 3, 1.0])

    def test_the_crypto_name_filter_drops_copies_of_other_coins(self):
        for bad in ("wrapped-bitcoin Wrapped Bitcoin wbtc", "staked-ether Staked Ether steth", "usd-coin USDC usdc", "tether Tether usdt"):
            self.assertTrue(picks.EXCLUDE_NAME.search(bad), bad)
        for good in ("arbitrum Arbitrum arb", "near NEAR Protocol near"):
            self.assertFalse(picks.EXCLUDE_NAME.search(good), good)

    # the parts of a Screener.in company page the quality screen reads, in the same markup
    PAGE = """<ul id="top-ratios"><li><span class="name">Market Cap</span><span class="number">1,200</span></li>
      <li><span class="name">Current Price</span><span class="number">512</span></li><li><span class="name">Stock P/E</span><span class="number">15.0</span></li>
      <li><span class="name">ROCE</span><span class="number">30.0</span></li></ul>
      <section id="ratios"><table><tbody><tr><td>ROCE %</td><td>10%</td><td>20%</td><td>25%</td><td>30%</td></tr></tbody></table></section>
      <section id="cash-flow"><table><tbody><tr><td>Free Cash Flow</td><td>-50</td><td>-5</td><td>10</td><td>20</td></tr></tbody></table></section>
      <section id="balance-sheet"><table><tbody><tr><td>Equity Capital</td><td>10</td><td>10</td></tr><tr><td>Reserves</td><td>150</td><td>190</td></tr>
        <tr><td>Borrowings +</td><td>90</td><td>40</td></tr></tbody></table></section>
      <section id="shareholding"><table><tbody><tr><td>Promoters +</td><td>60.00%</td><td>61.50%</td></tr></tbody></table>
        <table><tbody><tr><td>Promoters +</td><td>10.00%</td></tr></tbody></table></section>
      <table class="ranges-table"><tr><th>Compounded Sales Growth</th></tr><tr><td>10 Years:</td><td>9%</td></tr><tr><td>3 Years:</td><td>20%</td></tr></table>
      <table class="ranges-table"><tr><th>Compounded Profit Growth</th></tr><tr><td>5 Years:</td><td>12%</td></tr><tr><td>3 Years:</td><td>30%</td></tr></table>"""

    def test_quality_screen_reads_a_screener_page(self):
        f = picks.screener_figures(self.PAGE)
        self.assertEqual((f["mcap"], f["pe"], f["roce"], f["sales3"], f["profit3"]), (1200.0, 15.0, 30.0, 20.0, 30.0))
        self.assertEqual(f["roce3"], 25.0)              # the last three years: 20, 25, 30
        self.assertEqual(f["fcf3"], 25.0)               # -5 + 10 + 20
        self.assertEqual(f["de"], 0.2)                  # latest borrowings 40 / (10 + 190)
        self.assertEqual(f["promoter"], 61.5)           # latest quarter, not the yearly table
        self.assertEqual(f["peg"], 0.5)                 # P/E 15 / 30% profit growth
        self.assertTrue(picks.quality_pass(f))

    def test_quality_screen_needs_every_rule_and_every_figure(self):
        f = picks.screener_figures(self.PAGE)
        for k, v in (("mcap", 250), ("mcap", 15000), ("roce", 20), ("roce3", 18), ("de", 0.5), ("sales3", 15), ("profit3", 18), ("pe", 25), ("pe", -5),
                     ("peg", 1.2), ("promoter", 50), ("fcf3", 0), ("fcf3", None), ("roce3", None)):
            self.assertFalse(picks.quality_pass({**f, k: v}), (k, v))
        self.assertIsNone(picks.screener_figures("<html>blocked</html>"))


class TaxLots(unittest.TestCase):
    def lots(self, tx, units, cost, recorded):
        import pandas as pd
        nav = pd.Series([10.0, 10.0], index=pd.to_datetime(["2020-01-01", "2020-06-01"]))       # the day's NAV, a little off what was really paid
        return tax.build_lots("f", {}, {"f": tx}, nav, units, cost, dt.date(2026, 1, 1), tax.DEFAULT, dt.date(2026, 1, 2), recorded)

    def test_tax_lots_use_the_units_in_the_order_history(self):
        import pandas as pd
        days = [dt.date(2020, 1, 1), dt.date(2020, 6, 1)]
        tx = [(days[0], 1000.0), (days[0], 4000.0), (days[1], 1000.0)]
        rec = {pd.Timestamp(days[0]): 520.0, pd.Timestamp(days[1]): 80.0}      # NAV alone would say 600 units: more than are held
        lots, _, warns = self.lots(tx, 599.99, 5999.0, rec)                     # the statement rounds a hair differently
        self.assertEqual(warns, [])
        self.assertEqual([round(x["units"], 2) for x in lots], [519.99, 80.0])
        self.assertAlmostEqual(sum(x["cost"] for x in lots), 5999.0, places=6)   # exactly the invested total, no extra "older" lot
        self.assertAlmostEqual(sum(x["units"] for x in lots), 599.99, places=6)

    def test_a_sale_takes_the_oldest_units_and_a_real_gap_is_still_an_older_holding(self):
        import pandas as pd
        days = [dt.date(2020, 1, 1), dt.date(2020, 6, 1)]
        rec = {pd.Timestamp(days[0]): 100.0, pd.Timestamp(days[1]): -40.0}
        lots, _, warns = self.lots([(days[0], 1000.0), (days[1], -500.0)], 160.0, 1600.0, rec)
        self.assertEqual(warns, [])
        self.assertTrue(lots[0]["opening"])                                      # 100 units the history doesn't explain
        self.assertEqual((round(lots[0]["units"], 6), round(lots[0]["cost"], 6)), (100.0, 1000.0))
        self.assertEqual((round(lots[1]["units"], 6), round(lots[1]["cost"], 6)), (60.0, 600.0))


class StatementPick(unittest.TestCase):
    def test_the_importer_skips_a_newer_transaction_report_in_the_folder(self):
        import os
        import openpyxl
        with tempfile.TemporaryDirectory() as td:
            def book(name, rows, age):
                wb = openpyxl.Workbook()
                for r in rows:
                    wb.active.append(r)
                p = os.path.join(td, name)
                wb.save(p)
                os.utime(p, (age, age))
                return p
            held = book("holdings.xlsx", [["HOLDINGS AS ON 2026-12-05"], ["Scheme Name", "Folio No.", "Units", "Invested Value", "Current Value"], ["A Fund", "123", 1, 10, 11]], 1000)
            book("orders.xlsx", [["Scheme Name", "Transaction Type", "Units", "NAV", "Amount", "Date"], ["A Fund", "PURCHASE", 1, 10, 10, "01 Dec 2026"]], 2000)
            with unittest.mock.patch.object(import_statement, "STATEMENT_DIR", pathlib.Path(td)):
                self.assertEqual(import_statement.newest_statement(), held)


class RealizedGains(unittest.TestCase):
    def test_fifo_split_between_long_and_short_term(self):
        import openpyxl
        wb = openpyxl.Workbook(); ws = wb.active
        ws.append(["Scheme Name", "Transaction Type", "Units", "NAV", "Amount", "Date"])
        ws.append(["Some Equity Fund Direct Growth", "PURCHASE", 10, 100, 1000, dt.datetime(2024, 1, 10)])
        ws.append(["Some Equity Fund Direct Growth", "PURCHASE", 10, 120, 1200, dt.datetime(2024, 6, 10)])
        ws.append(["Some Equity Fund Direct Growth", "REDEEM", 15, 150, 2250, dt.datetime(2025, 2, 1)])
        ws.append(["Global NASDAQ FoF Direct Growth", "PURCHASE", 5, 10, 50, dt.datetime(2024, 1, 10)])
        ws.append(["Global NASDAQ FoF Direct Growth", "REDEEM", 5, 20, 100, dt.datetime(2025, 3, 1)])
        f = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False); wb.save(f.name)
        ev = itx.realized_events(f.name)
        eq = [e for e in ev if e["equity"]]
        self.assertEqual([(e["term"], e["gain"], e["fy"]) for e in eq], [("long", 500.0, "2024-25"), ("short", 150.0, "2024-25")])
        self.assertEqual([e["equity"] for e in ev if "NASDAQ" in e["scheme"]], [False])
        self.assertEqual(itx.fy_of(dt.date(2026, 3, 31)), "2025-26")
        self.assertEqual(itx.fy_of(dt.date(2026, 4, 1)), "2026-27")


class SoldFunds(unittest.TestCase):
    def test_a_closed_fund_and_its_sip_leave_the_portfolio_unless_asked_for(self):
        with tempfile.TemporaryDirectory() as td:
            t = pathlib.Path(td)
            (t / "portfolio.yaml").write_text("funds:\n  - {id: a, name: A}\n  - {id: b, name: B}\nsips:\n  - {fund_id: a, amount: 1, day_of_month: 1}\n  - {fund_id: b, amount: 2, day_of_month: 1}\n")
            (t / "funds_closed.json").write_text(json.dumps({"closed": [{"id": "b"}]}))
            old, common.CONFIG = common.CONFIG, t
            try:
                now, every = common.load_portfolio(), common.load_portfolio(include_closed=True)
            finally:
                common.CONFIG = old
        self.assertEqual([f["id"] for f in now["funds"]], ["a"])
        self.assertEqual([s["fund_id"] for s in now["sips"]], ["a"])
        self.assertEqual([f["id"] for f in every["funds"]], ["a", "b"])


class LoadPortfolioOverlay(unittest.TestCase):
    def test_learned_values_win_and_yaml_is_the_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            t = pathlib.Path(td)
            (t / "portfolio.yaml").write_text("funds:\n  - {id: a, name: A, ter_annual_pct: 0.5}\n  - {id: b, name: B, ter_annual_pct: 0.4}\nsips:\n  - {fund_id: a, amount: 1000, day_of_month: 3}\n  - {fund_id: b, amount: 2000, day_of_month: 3}\n")
            (t / "fund_meta.json").write_text(json.dumps({"a": {"expense_ratio": 0.9}}))
            (t / "sips_detected.json").write_text(json.dumps({"funds_checked": ["a"], "sips": [{"fund_id": "a", "amount": 5000, "day_of_month": 1}]}))
            (t / "funds_auto.json").write_text(json.dumps([{"id": "c", "name": "C"}, {"id": "a", "name": "dup"}]))
            old, common.CONFIG = common.CONFIG, t
            try:
                cfg = common.load_portfolio()
            finally:
                common.CONFIG = old
        self.assertEqual([f["id"] for f in cfg["funds"]], ["a", "b", "c"])
        self.assertEqual({f["id"]: f["ter_annual_pct"] for f in cfg["funds"] if "ter_annual_pct" in f}, {"a": 0.9, "b": 0.4})
        self.assertEqual(sorted((s["fund_id"], s["amount"], s["day_of_month"]) for s in cfg["sips"]), [("a", 5000, 1), ("b", 2000, 3)])


class Trend(unittest.TestCase):
    def _series(self, vals, start="2010-01-01"):
        import pandas as pd
        return pd.Series(vals, index=pd.bdate_range(start, periods=len(vals)))

    def test_bull_and_bear_phases_use_the_20_percent_rule(self):
        # up to 100, down 25% to 75 (a bear), back up 25% to 94 (the bear ends), on to 150 (a bull from the low)
        path = list(range(50, 101)) + list(range(100, 74, -1)) + list(range(75, 151))
        bulls, bears = trend.phases(self._series(path))
        self.assertEqual(len(bears), 1)
        self.assertAlmostEqual(bears[0]["fall"], -0.25, places=2)
        self.assertEqual(len(bulls), 1)
        self.assertAlmostEqual(bulls[0]["gain"], 150 / 75 - 1, places=2)
        self.assertTrue(bulls[0].get("ongoing"))

    def test_a_dip_under_20_percent_is_not_a_bear_market(self):
        path = list(range(50, 101)) + list(range(100, 85, -1)) + list(range(86, 130))
        _, bears = trend.phases(self._series(path))
        self.assertEqual(bears, [])

    def test_pullbacks_counts_separate_falls(self):
        s = self._series([100, 120, 100, 125, 130, 110, 140])
        self.assertEqual(trend.pullbacks(s), 2)

    def test_year_range_includes_the_bad_years(self):
        import numpy as np
        # three calm rising years, one 50% crash, then a recovery: the 10th percentile of a year must be negative
        v = np.concatenate([np.linspace(100, 160, 750), np.linspace(160, 80, 250), np.linspace(80, 150, 750)])
        y = trend.year_range(self._series(list(v)))
        self.assertLess(y["p10"], 0)
        self.assertLess(y["worst"], -30)
        self.assertLess(y["level_p10"], float(v[-1]))
        self.assertLess(y["p10"], y["p50"])
        self.assertLess(y["p50"], y["p90"])

    def _valuation(self, growth_of):
        # one reading a month for 8 years; the profit of month i is 100 * growth_of(i), the P/E is fixed at 20, so the index is 20 * profit
        rows, eps = {}, 100.0
        for i in range(96):
            eps *= 1 + growth_of(i)
            rows[f"{2018 + i // 12}-{i % 12 + 1:02d}-28"] = [20.0, 3.0, 1.2, 20.0 * eps]
        return {"series": {"Nifty 50": rows}}

    def test_earnings_growth_is_the_year_on_year_change_in_index_profit(self):
        e = trend.earnings(self._valuation(lambda i: 0.01))
        self.assertAlmostEqual(e["growth_pct"], (1.01 ** 12 - 1) * 100, delta=0.1)
        self.assertEqual(e["months"], 72)            # 84 comparisons less the 12 that straddle NSE's March 2021 switch to consolidated profits
        self.assertEqual(e["since"], "2019-01")

    def test_earnings_skips_the_change_of_method_and_impossible_readings(self):
        v = self._valuation(lambda i: 0.01)
        rows = v["series"]["Nifty 50"]
        for d in [d for d in rows if d >= "2021-03"]:
            rows[d][3] *= 1.2                          # NSE's switch to consolidated profits: +20% profit overnight, with no real growth
        rows["2019-06-28"][0] = 44692.09              # a glitch reading like Smallcap 250's in 2016
        e = trend.earnings(v)
        self.assertEqual(e["median_pct"], round((1.01 ** 12 - 1) * 100, 1))    # every comparison left shows only the real 1% a month
        self.assertEqual(e["months"], 70)                                      # 72 less the two that use the glitch month (as start and as end)

    def test_earnings_edge_compares_the_slowest_and_fastest_thirds(self):
        # profits first accelerate, then stall: the fast third and the slow third must both have a forward return
        e = trend.earnings(self._valuation(lambda i: 0.002 + 0.0004 * i if i < 60 else 0.0))
        self.assertTrue(e is None or (e["low"]["months"] >= 20 and e["high"]["months"] >= 20))

    def test_fund_earnings_follow_each_funds_benchmark(self):
        v = self._valuation(lambda i: 0.01)
        v["series"]["Nifty 500"] = v["series"]["Nifty 50"]
        funds = [{"name": "A Fund", "analytics_benchmark": {"name": "Nifty 500"}}, {"name": "B Fund", "analytics_benchmark": {"name": "No Such Index"}}, {"name": "C Fund"}]
        got = trend.fund_earnings(v, funds)
        self.assertEqual([(g["fund"], g["index"]) for g in got], [("A Fund", "Nifty 500")])
        self.assertIn("growth_pct", got[0])

    def test_earnings_says_nothing_without_enough_history(self):
        self.assertIsNone(trend.earnings({}))
        self.assertIsNone(trend.earnings({"series": {"Nifty 50": {"2020-01-31": [20, 3, 1, 10000]}}}))
        v = self._valuation(lambda i: 0.01)
        v["series"]["Nifty 50"] = {d: r for d, r in list(v["series"]["Nifty 50"].items())[:40]}
        self.assertIsNone(trend.earnings(v))

    def test_signal_edge_reports_the_year_after_each_reading(self):
        import numpy as np
        s = self._series(list(100 * np.exp(np.linspace(0, 1.5, 3000) + 0.05 * np.sin(np.arange(3000) / 40))))
        e = trend.signal_edge(trend.indicators(s))
        self.assertTrue(e is None or all(k in e for k in ("up", "mixed", "down", "since")))

    def test_regime_labels(self):
        self.assertEqual(trend.regime(8, 9, -0.02)[0], "strong")
        self.assertEqual(trend.regime(-4, 9, -0.12)[0], "down")
        self.assertEqual(trend.regime(5, 9, -0.25)[0], "bear")          # a 20% fall outranks the signals
        self.assertEqual(trend.regime(0, 9, -0.05)[0], "mixed")

    def test_build_is_finite_json_on_a_long_steady_rise(self):
        import numpy as np
        s = self._series(list(100 * np.exp(np.linspace(0, 1.5, 3000) + 0.01 * np.sin(np.arange(3000) / 7))))
        doc = trend.build(s, s)
        json.dumps(doc, allow_nan=False)                                  # no NaN may reach the page
        self.assertIn(doc["regime"]["code"], ("strong", "up"))
        self.assertEqual(doc["of"], 9)


class SnapshotTodayPoint(unittest.TestCase):
    CFG = {"funds": [{"id": "a", "seed_invested": 100}, {"id": "b", "seed_invested": 50}]}

    def state(self, date_a, date_b):
        return {"a": {"units": 10, "last_nav": 12.0, "last_nav_date": date_a, "seed_invested": 100},
                "b": {"units": 20, "last_nav": 3.0, "last_nav_date": date_b, "seed_invested": 50}}

    def test_a_day_is_written_when_every_fund_has_that_days_nav(self):
        p = snapshot.today_point(self.CFG, self.state("27-Nov-2026", "27-Nov-2026"))
        self.assertEqual((p["d"], round(p["v"])), ("2026-11-27", 10 * 12 + 20 * 3))

    def test_a_late_fund_does_not_write_a_mixed_day(self):
        # Mirae's 27 Nov NAV was published late: the others' 27 Nov values must not land on 26 Nov (or anywhere) next to its old NAV
        self.assertIsNone(snapshot.today_point(self.CFG, self.state("27-Nov-2026", "26-Nov-2026")))

    def test_history_only_has_days_every_fund_can_be_valued_on(self):
        import pandas as pd
        ix = lambda *d: pd.Series(range(len(d)), index=pd.to_datetime(list(d)))
        axis, mirae = ix("2026-11-25", "2026-11-26", "2026-11-27", "2026-11-30"), ix("2026-11-25", "2026-11-26", "2026-11-30")      # Mirae: Friday still missing
        days = sorted(set(axis.index) | set(mirae.index))
        iso = lambda xs: [d.date().isoformat() for d in xs]
        with unittest.mock.patch.object(snapshot, "now_ist", return_value=dt.datetime(2026, 11, 30, 23, 0)):
            self.assertEqual(iso(snapshot.common_days(days, [axis, mirae])), ["2026-11-25", "2026-11-26", "2026-11-30"])       # Friday waits for its real NAV
            late = ix("2026-11-25", "2026-11-26")                                                                               # Mirae has nothing after Thursday
            self.assertEqual(iso(snapshot.common_days(days, [axis, late])), ["2026-11-25", "2026-11-26"])
            mirae2 = ix("2026-11-25", "2026-11-26", "2026-11-27", "2026-11-30")                                                 # once Friday is published the day is in
            self.assertEqual(len(snapshot.common_days(days, [axis, mirae2])), 4)
        with unittest.mock.patch.object(snapshot, "now_ist", return_value=dt.datetime(2026, 12, 20, 23, 0)):                   # an old gap is carried over, as before
            self.assertEqual(len(snapshot.common_days(days, [axis, mirae])), 4)

    def test_recent_days_are_added_and_corrected_from_the_nav_histories(self):
        # stored: 27 Nov never became a point; 26 Nov was built while Mirae's NAV was missing; the newest day (30 Nov) is not in the rebuild yet
        doc = {"points": [{"d": "2026-11-20", "v": 90.0, "i": 80.0}, {"d": "2026-11-26", "v": 101.0, "i": 90.0}, {"d": "2026-12-02", "v": 105.0, "i": 90.0}]}
        rebuilt = [{"d": "2026-11-20", "v": 90.0, "i": 80.0}, {"d": "2026-11-26", "v": 99.0, "i": 90.0}, {"d": "2026-11-27", "v": 103.0, "i": 90.0}]
        with unittest.mock.patch.object(snapshot, "backfill_from_transactions", return_value=rebuilt), \
             unittest.mock.patch.object(snapshot, "now_ist", return_value=dt.datetime(2026, 12, 2, 23, 0)):
            n = snapshot.refresh_recent_days(doc, self.CFG, {}, days=14)
        self.assertEqual(n, 2)                                                                          # 27 Nov added, 26 Nov corrected
        self.assertEqual([(p["d"], p["v"]) for p in doc["points"]], [("2026-11-20", 90.0), ("2026-11-26", 99.0), ("2026-11-27", 103.0), ("2026-12-02", 105.0)])

    def test_days_older_than_the_window_are_left_alone_and_a_failed_rebuild_changes_nothing(self):
        doc = {"points": [{"d": "2026-11-26", "v": 101.0, "i": 90.0}]}
        old = [{"d": "2026-05-04", "v": 1.0, "i": 1.0}]
        with unittest.mock.patch.object(snapshot, "now_ist", return_value=dt.datetime(2026, 12, 2, 23, 0)):
            for kw in ({"return_value": old}, {"return_value": None}, {"side_effect": RuntimeError("mfapi down")}):
                with unittest.mock.patch.object(snapshot, "backfill_from_transactions", **kw):
                    self.assertEqual(snapshot.refresh_recent_days(doc, self.CFG, {}), 0)
        self.assertEqual([(p["d"], p["v"]) for p in doc["points"]], [("2026-11-26", 101.0)])

    def test_missing_state_gives_no_point(self):
        st = self.state("27-Nov-2026", "27-Nov-2026"); st["b"].pop("last_nav")
        self.assertIsNone(snapshot.today_point(self.CFG, st))


class AmfiFetch(unittest.TestCase):
    FILE = "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date\n\nOpen Ended Schemes(Equity Scheme - Flexi Cap Fund)\n" \
           "118834;INF769K01BI1;-;Mirae Asset Large & Midcap Fund;Direct Plan;Growth;184.059;26-Nov-2026\n125354;INF846K01K35;-;Axis Small Cap Fund;Direct Plan;Growth Option;N.A.;27-Nov-2026\n"

    def resp(self, text="", status=200, js=None):
        r = unittest.mock.Mock(status_code=status, text=text); r.json.return_value = js
        r.raise_for_status.side_effect = None if status < 400 else RuntimeError(f"HTTP {status}")
        return r

    def run_with(self, answers):
        def get(url, timeout=None):
            for key, r in answers.items():
                if key in url:
                    if isinstance(r, Exception):
                        raise r
                    return r
            raise RuntimeError("unexpected " + url)
        with unittest.mock.patch.object(common.requests, "get", side_effect=get), unittest.mock.patch.object(common.time, "sleep"):
            return common.fetch_amfi_navs(retries=1, codes=[118834])

    def test_the_new_amfi_address_is_read_and_na_rows_are_skipped(self):
        navs = self.run_with({"portal.amfiindia": self.resp(self.FILE)})
        self.assertEqual(navs["118834"], {"name": "Mirae Asset Large & Midcap Fund Direct Plan Growth", "nav": 184.059, "date": "26-Nov-2026"})
        self.assertNotIn("125354", navs)

    def test_a_page_without_navs_falls_through_to_the_old_address(self):
        navs = self.run_with({"portal.amfiindia": self.resp("<html>maintenance</html>"), "www.amfiindia": self.resp(self.FILE)})
        self.assertEqual(navs["118834"]["nav"], 184.059)

    def test_amfi_down_means_mfapi_with_amfis_date_format(self):
        js = {"meta": {"scheme_name": "Mirae Asset Large & Midcap Fund - Direct Plan - Growth"}, "data": [{"date": "27-11-2026", "nav": "183.51000"}]}
        navs = self.run_with({"amfiindia": RuntimeError("down"), "mfapi": self.resp(js=js)})
        self.assertEqual((navs["118834"]["nav"], navs["118834"]["date"]), (183.51, "27-Nov-2026"))

    def test_nothing_answering_raises(self):
        with self.assertRaises(Exception):
            self.run_with({"amfiindia": RuntimeError("down"), "mfapi": RuntimeError("down too")})


class Housekeeping(unittest.TestCase):
    TODAY = dt.date(2026, 11, 10)

    def reason(self, title, green=True, months=frozenset()):
        return housekeeping.alert_reason(title, self.TODAY, green, set(months))

    def test_test_failure_alerts_close_only_when_the_tests_are_green(self):
        t = "Tests are failing after: Next-session card: use the GIFT-narrowed range only aft"
        self.assertIsNotNone(self.reason(t, green=True))
        self.assertIsNone(self.reason(t, green=False))
        self.assertIsNotNone(self.reason("Undid a change that broke the tests: TEST ONLY", green=True))

    def test_holiday_alerts_close_only_after_the_day(self):
        self.assertIsNotNone(self.reason("Market closed on Tue 20 Oct 2026: Dussehra"))
        self.assertIsNone(self.reason("Market closed on Tue 10 Nov 2026: Diwali-Balipratipada"))       # today
        self.assertIsNone(self.reason("Market closed on Fri 20 Nov 2026: something"))                  # still ahead

    def test_statement_reminder_closes_once_that_months_statement_is_in(self):
        t = "Upload your Groww statement \u2014 November 2026"
        self.assertIsNotNone(self.reason(t, months={"2026-11"}))
        self.assertIsNone(self.reason(t, months={"2026-10"}))
        self.assertEqual(housekeeping.statement_months(["2026-11-04.xlsx.enc", "tx-2026-11-02.xlsx.enc", ".gitkeep"]), {"2026-11"})

    def test_other_issues_are_left_alone(self):
        self.assertIsNone(self.reason("Something a person wrote", months={"2026-11"}))
        self.assertIsNone(self.reason("Upload your Groww statement \u2014 Smarch 2026", months={"2026-11"}))

    HOL = {"2026-11-10"}                                                                             # a weekday holiday (Diwali-Balipratipada)
    at = staticmethod(lambda iso: dt.datetime.fromisoformat(iso).replace(tzinfo=housekeeping.IST))

    def test_fresh_data_raises_nothing(self):
        # Saturday morning: Friday's estimate is in; NAVs for Thursday and Friday (Mirae a day late is not an alarm)
        p = housekeeping.data_problems(self.at("2026-11-28T03:10"), "2026-11-27T23:22:24+05:30", {"Axis": "27-Nov-2026", "Mirae": "26-Nov-2026"}, self.HOL)
        self.assertEqual(p, [])

    def test_an_estimate_that_stopped_is_reported(self):
        p = housekeeping.data_problems(self.at("2026-12-01T03:10"), "2026-11-27T23:22:24+05:30", {"Axis": "30-Nov-2026"}, self.HOL)
        self.assertEqual(len(p), 1); self.assertIn("estimate has not updated since 27 Nov", p[0]); self.assertIn("Mon 30 Nov", p[0])

    def test_a_nav_two_trading_days_behind_is_reported(self):
        p = housekeeping.data_problems(self.at("2026-12-01T03:10"), "2026-11-30T23:00:00+05:30", {"Axis": "30-Nov-2026", "Mirae": "26-Nov-2026"}, self.HOL)
        self.assertEqual(len(p), 1); self.assertTrue(p[0].startswith("Mirae: the newest NAV on file is from 26 Nov")); self.assertIn("Fri 27 Nov", p[0])

    def test_weekends_and_holidays_are_not_trading_days(self):
        # Wednesday 11 Nov, the day after the Tuesday holiday: the previous trading day is Monday 9 Nov, not the holiday
        self.assertEqual(housekeeping.previous_trading_day(dt.date(2026, 11, 11), self.HOL), dt.date(2026, 11, 9))
        self.assertEqual(housekeeping.previous_trading_day(dt.date(2026, 11, 30), self.HOL), dt.date(2026, 11, 27))
        p = housekeeping.data_problems(self.at("2026-11-11T03:10"), "2026-11-09T23:00:00+05:30", {"Axis": "06-Nov-2026"}, self.HOL)
        self.assertEqual(p, [])                                                                       # Monday's estimate and Friday's NAV are on time

    def test_unreadable_values_are_reported_not_crashed_on(self):
        p = housekeeping.data_problems(self.at("2026-12-01T03:10"), None, {"Axis": "soon"}, self.HOL)
        self.assertEqual(len(p), 2)

    def test_the_newest_deployments_are_always_kept(self):
        deps = [{"id": i, "created_at": f"2026-11-{i:02d}T00:00:00Z"} for i in range(1, 11)]
        old = housekeeping.older_deployments(deps, 3)
        self.assertEqual(sorted(d["id"] for d in old), list(range(1, 8)))
        self.assertEqual(housekeeping.older_deployments(deps, 50), [])


class FundShareLists(unittest.TestCase):
    ISINS = {"I1": "ETERNAL", "I2": "TIPSMUSIC", "I3": "VIPIND"}
    NAMES = {"I1": "Eternal Limited", "I2": "Tips Music Limited", "I3": "VIP Industries Limited"}
    RENAMED = [("ETERNAL", "Zomato Limited"), ("TIPSMUSIC", "Tips Industries Limited"), ("999XY27", "Some Bond Limited")]

    def test_a_company_shown_under_its_old_name_is_still_matched(self):
        match = fetch_holdings.build_matcher(self.ISINS, self.NAMES, self.RENAMED)
        self.assertEqual(match("Zomato Ltd"), "ETERNAL")
        self.assertEqual(match("Tips Industries Ltd"), "TIPSMUSIC")   # without the old name this was "close enough" to VIP Industries
        self.assertIsNone(match("Some Bond Ltd"))                     # not a listed share

    def test_the_whole_name_is_tried_before_the_shortened_one(self):
        match = fetch_holdings.build_matcher({"I1": "WELCORP", "I2": "WELSPUNLIV"}, {"I1": "Welspun Corp Limited", "I2": "Welspun Living Limited"},
                                             [("WELSPUNLIV", "Welspun India Limited")])
        self.assertEqual(match("Welspun India Ltd"), "WELSPUNLIV")   # shortened, this was the same "welspun" as Welspun Corp
        self.assertEqual(match("Welspun Corp Ltd"), "WELCORP")

    def test_an_unmatched_share_is_not_counted_as_cash(self):
        rows = [{"company_name": n, "corpus_per": p, "nature_name": k} for n, p, k in
                [("Zomato Ltd", 60, "EQUITY"), ("Unknown Co Ltd", 30, "EQUITY"), ("Others CBLO", 7, "DEBT"), ("Repo", 3, "CASH")]]
        page = '<script id="__NEXT_DATA__">' + json.dumps({"holdings": rows}) + "</script>"
        match = fetch_holdings.build_matcher(self.ISINS, self.NAMES, self.RENAMED)
        with tempfile.TemporaryDirectory() as td, \
                unittest.mock.patch.object(fetch_holdings, "HOLDINGS_DIR", pathlib.Path(td)), \
                unittest.mock.patch.object(fetch_holdings.requests, "get", return_value=unittest.mock.Mock(text=page)):
            self.assertTrue(fetch_holdings.fetch_fund({"id": "x", "groww_slug": "x"}, match))
            doc = fetch_holdings.yaml.safe_load((pathlib.Path(td) / "x.yaml").read_text())
        self.assertEqual([h["ticker"] for h in doc["holdings"]], ["ETERNAL.NS"])
        self.assertEqual(doc["cash_pct"], 10)   # the other 30% is left for the index to move


if __name__ == "__main__":
    unittest.main()
