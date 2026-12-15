"""Native Recorder actual-quarter evidence; no fabricated values in production."""
from __future__ import annotations

import importlib.util
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

path = Path(__file__).resolve().parents[1] / "custom_components/robotix_multicharge/history.py"
package = type(sys)("multicharge_history_test")
package.__path__ = [str(path.parent)]
sys.modules[package.__name__] = package
spec = importlib.util.spec_from_file_location("multicharge_history_test.history", path)
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
actual_quarters = mod._quarter_actuals
NOW = datetime(2026, 11, 22, 13, tzinfo=timezone.utc)


def recorded(at, value, units="W"):
    return SimpleNamespace(state=value, last_updated=at,
                           attributes={"unit_of_measurement": units})


class NativeMeasuredHistoryTests(unittest.TestCase):
    def test_day_session_portions_reconcile_crossing_and_external_energy(self):
        first = NOW-timedelta(minutes=30)
        mid = first+timedelta(minutes=15)
        cfg = {"chargers": [{"id": "drive"}, {"id": "external"}],
               "assets": [{"id": "car"}]}
        bindings = {"drive": [{"start": None, "entity": "sensor.drive"}],
                    "external": [{"start": None, "entity": "sensor.external"}]}
        states = {"sensor.drive": [recorded(first, 4000), recorded(mid, 0)],
                  "sensor.external": [recorded(first, 0), recorded(mid, 2000)]}
        receipt = {"charger_id": "drive", "asset_id": "car",
                   "started_at": (first-timedelta(hours=2)).isoformat(),
                   "ended_at": mid.isoformat(), "physical_stop_confirmed": True}
        observed = {"charger_id": "external", "asset_id": None,
                    "started_at": mid.isoformat(), "ended_at": NOW.isoformat()}
        quotes = [self._price(first, NOW, -0.2, basis="spot")]
        result = mod.session_day_partition(states, bindings, cfg, first, NOW,
                                           quotes, [receipt], {}, [observed], {})
        site = result["groups"]["controller"]["site"]["today"]
        self.assertAlmostEqual(site["observed_energy_kwh"], 1.5)
        self.assertAlmostEqual(site["covered_cost"], -0.3)
        key = ("drive", receipt["started_at"], receipt["ended_at"])
        portion = result["session_portions"][key]
        self.assertAlmostEqual(portion["physical"]["observed_energy_kwh"], 1.0)
        self.assertAlmostEqual(portion["asset"]["observed_energy_kwh"], 1.0)
        self.assertAlmostEqual(portion["physical"]["average_price_per_kwh"], -0.2)
        self.assertEqual(result["session_reconciliation"]["controller"]["site"]["energy_kwh"], 0)
        self.assertEqual(result["session_reconciliation"]["controller"]["site"]["covered_cost"], 0)
        # Ambiguous duplicate receipts may not silently allocate physical energy.
        duplicate = {**receipt, "started_at": (first-timedelta(hours=1)).isoformat()}
        ambiguous = mod.session_day_partition(states, bindings, cfg, first, NOW,
                                              quotes, [receipt, duplicate], {}, [observed], {})
        self.assertAlmostEqual(ambiguous["session_reconciliation"]["charger"]["drive"]["energy_kwh"], 1.0)
        self.assertAlmostEqual(ambiguous["session_reconciliation"]["charger"]["drive"]["covered_cost"], -0.2)

    def test_anonymous_confirmed_receipt_blocks_conflicting_vehicle_finance(self):
        first = NOW-timedelta(minutes=15)
        cfg = {"chargers": [{"id": "drive"}], "assets": [{"id": "car"}]}
        bindings = {"drive": [{"start": None, "entity": "sensor.drive"}]}
        states = {"sensor.drive": [recorded(first, 4000)]}
        assigned = {"charger_id": "drive", "asset_id": "car",
                    "started_at": first.isoformat(), "ended_at": NOW.isoformat(),
                    "physical_stop_confirmed": True, "actual_energy_kwh": 1,
                    "energy_quality": "measured"}
        anonymous = {**assigned, "asset_id": None}
        quotes = [self._price(first, NOW, 0.3)]
        receipts = [assigned, anonymous]
        result = mod.daily_costs(states, bindings, cfg, first, NOW, quotes, receipts)
        self.assertAlmostEqual(result["controller"]["site"]["observed_energy_kwh"], 1)
        self.assertAlmostEqual(result["controller"]["site"]["unattributed_energy_kwh"], 1)
        self.assertEqual(result["asset"]["car"]["observed_energy_kwh"], 0)
        rows = mod.reconciled_quarter_history(states, bindings, {}, ["drive"],
                                              receipts, None, first, NOW, NOW)
        self.assertIsNone(rows[0]["asset_id"])
        self.assertEqual(rows[0]["actual_energy_kwh"], 1)
        metrics = mod._receipt_view_metrics(states, bindings, ["drive"], first, NOW, NOW,
                                            receipts, {}, quotes, None)
        self.assertTrue(all("estimated_cost" not in row for row in metrics.values()))
        # The same physical source assigned to two logical chargers cannot
        # establish a separate session valuation for either charger.
        shared = {**bindings, "other": bindings["drive"]}
        metrics = mod._receipt_view_metrics(states, shared, ["drive"], first, NOW, NOW,
                                            [assigned], {}, quotes, None)
        self.assertNotIn("estimated_cost", next(iter(metrics.values())))
        # An exclusive receipt remains eligible for reference valuation.
        metrics = mod._receipt_view_metrics(states, bindings, ["drive"], first, NOW, NOW,
                                            [assigned], {}, quotes, None)
        self.assertAlmostEqual(next(iter(metrics.values()))["estimated_cost"], 0.3)

    def test_receipt_energy_is_independent_of_priced_history(self):
        receipt = {"charger_id": "a", "asset_id": "car",
                   "started_at": (NOW-timedelta(minutes=5)).isoformat(),
                   "ended_at": NOW.isoformat(), "physical_stop_confirmed": True,
                   "energy_quality": "measured", "actual_energy_kwh": 0.144}
        metric = {"estimated_covered_cost": 0.049523,
                  "estimated_covered_energy_kwh": 0.156618,
                  "estimated_cost_currency": "EUR",
                  "estimated_cost_basis": "variable_reference"}
        key = ("a", receipt["started_at"], receipt["ended_at"])
        row = mod.session_financial_evidence({**receipt, **metric}, "last")
        self.assertEqual(row["session_energy_kwh"], 0.144)
        self.assertEqual(row["session_energy_quality"], "measured_receipt")
        self.assertEqual(row["priced_energy_kwh"], 0.156618)
        self.assertEqual(row["energy_kwh"], 0.156618)
        self.assertEqual(row["priced_minus_session_energy_kwh"], 0.012618)
        self.assertEqual(row["energy_comparison"], "different_energy_basis")
        self.assertEqual(row["covered_cost"], 0.049523)
        self.assertIsNone(row["cost"])
        self.assertEqual(mod.session_costs([receipt], {}, [], {}, {key: metric})
                         ["asset"]["car"]["last"], row)
        self.assertEqual(receipt["actual_energy_kwh"], 0.144)
        zero = mod.session_financial_evidence({**receipt, "actual_energy_kwh": 0}, "last")
        self.assertEqual(zero["session_energy_kwh"], 0)
        self.assertEqual(zero["session_energy_quality"], "measured_receipt")
        self.assertIsNone(zero["priced_energy_kwh"])
        self.assertIsNone(zero["cost"])
        self.assertEqual(zero["quality"], "unknown")
        recovered = mod.session_financial_evidence({**receipt, "actual_energy_kwh": None,
            "recovered_meter": {"meter_energy_kwh": 1.1},
            "observed_energy_kwh": 1, "estimated_cost": -0.3,
            "estimated_cost_currency": "EUR", "estimated_cost_basis": "spot"}, "last")
        self.assertEqual(recovered["session_energy_kwh"], 1.1)
        self.assertEqual(recovered["session_energy_quality"], "recovered_meter")
        self.assertEqual(recovered["priced_energy_kwh"], 1)
        self.assertEqual(recovered["average_price_per_kwh"], -0.3)
        self.assertEqual(recovered["energy_comparison"], "different_energy_basis")
        partial = mod.session_financial_evidence({**receipt, "actual_energy_kwh": None,
            "observed_portion": {"energy_kwh": 0.1}, **metric}, "last")
        self.assertIsNone(partial["session_energy_kwh"])
        self.assertEqual(partial["session_energy_quality"], "partial_observation")
        self.assertEqual(partial["priced_energy_kwh"], 0.156618)
        self.assertIsNone(partial["energy_comparison"])

    def test_active_physical_total_requires_all_sessions_not_only_priced_subset(self):
        started = (NOW-timedelta(minutes=15)).isoformat()
        active = {"a": {"started_at": started, "actual_energy_kwh": 0},
                  "b": {"started_at": started, "actual_energy_kwh": 1.2}}
        metrics = {("b", started, None): {"estimated_cost": 0.3,
            "observed_energy_kwh": 1, "estimated_cost_currency": "EUR",
            "estimated_cost_basis": "spot"}}
        row = mod.session_costs([], active, [], {}, metrics)["controller"]["site"]["active"]
        self.assertEqual(row["session_energy_kwh"], 1.2)
        self.assertEqual(row["priced_energy_kwh"], 1)
        self.assertIsNone(row["cost"])
        active["a"]["actual_energy_kwh"] = None
        row = mod.session_costs([], active, [], {}, metrics)["controller"]["site"]["active"]
        self.assertIsNone(row["session_energy_kwh"])
        self.assertEqual(row["session_energy_quality"], "incomplete_coverage")
        self.assertEqual(row["priced_energy_kwh"], 1)

    def test_session_drilldown_reuses_qualified_priced_denominator(self):
        receipt = {"charger_id": "retired_drive", "asset_id": "retired_car",
                   "started_at": (NOW-timedelta(hours=1)).isoformat(),
                   "ended_at": NOW.isoformat(), "physical_stop_confirmed": True,
                   "actual_energy_kwh": 5, "estimated_covered_cost": -0.6,
                   "estimated_covered_energy_kwh": 3, "estimated_cost_currency": "EUR",
                   "estimated_cost_basis": "spot"}
        row = mod.session_financial_evidence(receipt, "last")
        self.assertEqual(row["asset_id"], "retired_car")
        self.assertEqual(row["charger_id"], "retired_drive")
        self.assertIsNone(row["cost"])
        self.assertEqual(row["covered_cost"], -0.6)
        self.assertEqual(row["energy_kwh"], 3)
        self.assertAlmostEqual(row["average_price_per_kwh"], -0.2)
        self.assertEqual(row["quality"], "partial_observation")
        summary = mod.session_costs([receipt], {}, [], {}, {})
        self.assertEqual(summary["asset"]["retired_car"]["last"], row)
        receipt["physical_stop_confirmed"] = False
        self.assertIsNone(mod.session_financial_evidence(receipt, "last")["asset_id"])

    def test_period_reconciliation_is_same_snapshot_and_signed(self):
        def row(energy, amount, basis="variable_reference", unpriced=0):
            return {"observed_seconds": 3600, "observed_energy_kwh": energy,
                    "covered_cost": amount, "covered_energy_kwh": energy-unpriced,
                    "unpriced_energy_kwh": unpriced, "currency": "EUR", "basis": basis}
        periods = {"controller": {"site": {"today": row(5, -2)}},
                   "charger": {"drive": {"today": row(5, -2)}},
                   "asset": {"car": {"today": row(4, -1.5)}}}
        result = mod.period_cost_reconciliation(periods)["today"]
        self.assertEqual(result["charger"]["energy_kwh"], 0)
        self.assertEqual(result["charger"]["covered_cost"], 0)
        self.assertEqual(result["asset"]["energy_kwh"], 1)
        self.assertEqual(result["asset"]["covered_cost"], -0.5)
        periods["asset"]["car"]["today"]["basis"] = "effective"
        self.assertIsNone(mod.period_cost_reconciliation(periods)["today"]["asset"]["covered_cost"])
        periods["controller"]["site"]["today"]["observed_seconds"] = 0
        self.assertIsNone(mod.period_cost_reconciliation(periods)["today"]["charger"]["energy_kwh"])

    def test_recorder_indexes_normalize_once_and_keep_exact_gaps(self):
        from bisect import bisect_right
        from unittest.mock import patch
        first = NOW-timedelta(hours=4)
        # Include dense native readings, a conflicting timestamp and unavailable
        # data. The prior full scan defines the exact interval semantics.
        states = [recorded(first+timedelta(seconds=i*5), str((i % 7)*500))
                  for i in range(2880)]
        states.append(recorded(first+timedelta(seconds=1000), "unavailable"))
        states.append(recorded(first+timedelta(seconds=1500), "900"))
        samples = mod._power_samples(states)
        stamps = [stamp for stamp, _ in samples]

        def prior(a, b):
            edges = sorted({a, b} | {edge for stamp in stamps
                            for edge in (stamp, stamp+mod.MAX_OBSERVATION_AGE)
                            if a < edge < b})
            result = []
            for left, right in zip(edges, edges[1:]):
                index = bisect_right(stamps, left)-1
                value = (samples[index][1] if index >= 0 and
                         right-stamps[index] <= mod.MAX_OBSERVATION_AGE else None)
                result.append((left, right, value))
            return result

        windows = [(first+timedelta(minutes=i*7-15),
                    first+timedelta(minutes=i*7+5)) for i in range(40)]
        expected = [prior(a, b) for a, b in windows]
        with patch.object(mod, "_sample", wraps=mod._sample) as normalize:
            indexed = mod._RecorderSamples(states)
            self.assertEqual([mod._power_spans(indexed, a, b) for a, b in windows],
                             expected)
            self.assertEqual(mod._power_samples(indexed), samples)
            self.assertEqual(normalize.call_count, len(states))
        # A later Recorder result is not hidden by a previous request index.
        replacement = [recorded(first, "7000")]
        self.assertEqual(mod._power_spans(mod._RecorderSamples(replacement),
                         first, first+timedelta(minutes=1)),
                         [(first, first+timedelta(minutes=1), 7.0)])

    def test_request_span_index_matches_direct_ranges_and_builds_once(self):
        from unittest.mock import patch
        start = NOW-timedelta(hours=3)
        data = [recorded(start+timedelta(seconds=i*19), (i%5)*500)
                for i in range(420)]
        data.extend([recorded(start+timedelta(minutes=12), "unavailable"),
                     recorded(start+timedelta(seconds=19), 999)])
        indexed = mod._RecorderSamples(data, (start, NOW))
        intervals = [(start+timedelta(seconds=i*121), start+timedelta(seconds=i*121+777))
                     for i in range(60)]
        expected = [mod._power_spans(data, a, b) for a, b in intervals]
        with patch.object(mod, "_build_power_spans", wraps=mod._build_power_spans) as build:
            self.assertEqual([mod._power_spans(indexed, a, b) for a, b in intervals], expected)
            self.assertEqual(build.call_count, 1)
        self.assertEqual(mod._power_spans(indexed, start-timedelta(minutes=1), NOW),
                         mod._power_spans(data, start-timedelta(minutes=1), NOW))

    def test_owned_run_index_preserves_original_subtraction_and_boundary_flags(self):
        from random import Random
        rng = Random(42)
        first = NOW-timedelta(minutes=60)
        segments = [(first+timedelta(minutes=i), first+timedelta(minutes=i+1), 1+i%3)
                    for i in range(60)]
        run = {"segments": segments, "start_known": True, "end_known": True, "ongoing": False}
        for _ in range(40):
            owned = []
            for _ in range(20):
                left = first+timedelta(seconds=rng.randrange(-120, 3600))
                owned.append((left, left+timedelta(seconds=rng.randrange(1, 300))))
            expected = []
            for start, end, power in segments:
                pieces = [(start, end)]
                for left, right in owned:
                    clipped = []
                    for a, b in pieces:
                        if left >= b or right <= a:
                            clipped.append((a, b))
                        else:
                            if a < left:
                                clipped.append((a, left))
                            if right < b:
                                clipped.append((right, b))
                    pieces = clipped
                for a, b in pieces:
                    if expected and expected[-1][-1][1] == a:
                        expected[-1].append((a, b, power))
                    else:
                        expected.append([(a, b, power)])
            result = mod._unowned_run_parts(run, mod._owned_run_index(owned))
            self.assertEqual([row["segments"] for row in result], expected)
            for row in result:
                self.assertEqual(row["start_known"], row["segments"][0][0] == first)
                self.assertEqual(row["end_known"], row["segments"][-1][1] == NOW)

    def test_indexed_meter_delta_preserves_duplicate_and_reset_rejection(self):
        first = NOW-timedelta(minutes=15)
        power = [recorded(first, "0"), recorded(NOW, "0")]
        meters = [recorded(first, "1", "kWh"), recorded(NOW, "2", "kWh")]
        cached = mod._RecorderSamples(meters)
        self.assertEqual(mod._meter_delta(cached, mod._RecorderSamples(power),
                                         first, NOW, NOW, False),
                         mod._meter_delta(meters, power, first, NOW, NOW, False))
        self.assertEqual(mod._meter_delta(cached, power, first, NOW, NOW, True)
                         ["meter_energy_kwh"], 1)
        for bad in (meters+[recorded(first, "1", "kWh")],
                    meters+[recorded(first+timedelta(minutes=5), "3", "kWh")]):
            self.assertIsNone(mod._meter_delta(mod._RecorderSamples(bad),
                                              power, first, NOW, NOW, False))

    def test_tariff_boundary_sweep_preserves_conflicting_and_missing_evidence(self):
        step = timedelta(minutes=15)
        start, end = NOW, NOW + 192 * step
        prices = [self._price(start+i*step, start+(i+1)*step, i/1000)
                  for i in range(-1, 193) if i != 20]
        prices += [self._price(start+2*step, start+4*step, -0.1),
                   prices[8], self._price(start-step, start+step/2, 0.4)]
        for rows in (prices, list(reversed(prices)), []):
            edges = sorted({start, end} | {stamp for row in rows
                           for stamp in (row.start, row.end) if start < stamp < end})
            expected = []
            for left, right in zip(edges, edges[1:]):
                matches = [row for row in rows if row.start <= left and row.end >= right]
                expected.append((left, right, matches[0] if len(matches) == 1 else None))
            self.assertEqual(mod._price_spans(rows, start, end), expected)

    def test_history_tariff_partition_reused_across_exact_owner_and_day_ranges(self):
        from unittest.mock import patch
        first = NOW - timedelta(hours=1)
        step = timedelta(minutes=15)
        mid = first + step
        quotes = [self._price(first, mid, -0.2, basis="spot"),
                  self._price(mid, mid + step, 0.3, basis="spot"),
                  self._price(mid, mid + step, 0.3, basis="spot"),
                  self._price(mid + 2*step, NOW, 0.5, basis="effective")]
        cfg = {"chargers": [{"id": "drive"}], "assets": [{"id": "car"}]}
        bindings = {"drive": [{"start": None, "entity": "sensor.drive"}]}
        states = {"sensor.drive": [recorded(first, 2000), recorded(mid, 0),
                                   recorded(mid+step, 2000), recorded(mid+2*step, 0)]}
        receipt = {"charger_id": "drive", "asset_id": "car",
                   "started_at": first.isoformat(), "ended_at": mid.isoformat(),
                   "physical_stop_confirmed": True}
        expected = {}
        for a, b in ((first, NOW), (first+step/2, mid+step/2),
                     (mid, mid+2*step), (mid+step, NOW)):
            expected[a, b] = (mod._price_spans(quotes, a, b),
                              mod.daily_costs(states, bindings, cfg, a, b, quotes, [receipt]))
        metrics = mod._receipt_view_metrics(states, bindings, ["drive"], first, NOW, NOW,
                                            [receipt], {}, quotes, None)
        observed = mod._observed_session_rows(states, bindings, ["drive"], first, NOW, NOW,
                                              [receipt], {}, quotes)
        day = mod.session_day_partition(states, bindings, cfg, first, NOW, quotes,
                                        [receipt], {}, observed, {})
        with patch.object(mod, "_price_spans", wraps=mod._price_spans) as sweep:
            shared = mod._price_partition(quotes, first, NOW)
            for (a, b), (spans, costs) in expected.items():
                self.assertEqual(mod._price_partition(quotes, a, b, shared)[0], spans)
                self.assertEqual(mod.daily_costs(states, bindings, cfg, a, b, quotes, [receipt],
                                                 price_partition=shared), costs)
            self.assertEqual(mod._receipt_view_metrics(
                states, bindings, ["drive"], first, NOW, NOW, [receipt], {}, quotes, None,
                price_partition=shared), metrics)
            self.assertEqual(mod._observed_session_rows(
                states, bindings, ["drive"], first, NOW, NOW, [receipt], {}, quotes,
                price_partition=shared), observed)
            self.assertEqual(mod.session_day_partition(
                states, bindings, cfg, first, NOW, quotes, [receipt], {}, observed, {},
                price_partition=shared), day)
            self.assertEqual(sweep.call_count, 1)
        # Never extrapolate a partition beyond its original request scope.
        a = first - step
        self.assertEqual(mod._price_partition(quotes, a, mid, shared)[0],
                         mod._price_spans(quotes, a, mid))

    def test_planned_cost_uses_one_partition_without_propagating_owner_gaps(self):
        from unittest.mock import patch
        mid = NOW+timedelta(minutes=15)
        end = mid+timedelta(minutes=15)
        slots = [
            SimpleNamespace(charger_uid="a", asset_uid="car_a", start=NOW, end=mid, power_kw=4),
            SimpleNamespace(charger_uid="b", asset_uid="car_b", start=mid, end=end, power_kw=4),
        ]
        prices = [self._price(NOW, mid, -0.2, basis="spot")]
        with patch.object(mod, "_price_spans", wraps=mod._price_spans) as partition:
            result = mod.planned_costs(slots, prices, NOW)
        self.assertEqual(partition.call_count, 1)
        self.assertIsNone(result["controller"]["site"]["cost"])
        self.assertIsNone(result["asset"]["car_b"]["cost"])
        self.assertAlmostEqual(result["asset"]["car_a"]["cost"], -0.2)
        self.assertAlmostEqual(result["charger"]["a"]["cost"], -0.2)

    def test_controller_only_plan_valuation_skips_unused_owner_work(self):
        from unittest.mock import patch
        mid = NOW + timedelta(minutes=15)
        end = mid + timedelta(minutes=15)
        slots = [
            SimpleNamespace(charger_uid="a", asset_uid="car_a", start=NOW, end=mid, power_kw=4),
            SimpleNamespace(charger_uid="b", asset_uid="car_b", start=mid, end=end, power_kw=4),
        ]
        prices = [self._price(NOW, mid, -0.2, basis="spot"),
                  self._price(mid, end, 0.3, basis="spot")]
        for quotes, until in ((prices, end), (prices[:1], end), (prices, mid)):
            full = mod.planned_costs(slots, quotes, NOW, until=until)
            with patch.object(mod, "_run_valuation", wraps=mod._run_valuation) as valuation:
                scoped = mod.planned_costs(slots, quotes, NOW, until=until, controller_only=True)
            valuation.assert_called_once()
            self.assertEqual(scoped["controller"], full["controller"])
            self.assertEqual(scoped["asset"], {})
            self.assertEqual(scoped["charger"], {})
        self.assertEqual(mod.planned_costs([], prices, NOW, controller_only=True),
                         mod.planned_costs([], prices, NOW))

    def test_planned_cost_shared_owners_and_negative_prices(self):
        start = NOW
        mid = start + timedelta(minutes=15)
        end = mid + timedelta(minutes=15)
        def slot(uid, asset, a, b):
            return SimpleNamespace(
                charger_uid=uid, asset_uid=asset, start=a, end=b, power_kw=4)
        rows = [slot("a", "car_a", start, mid),
                slot("b", "car_b", mid, end)]
        prices = [self._price(start, mid, -0.10, basis="spot"),
                  self._price(mid, end, 0.30, basis="spot")]
        result = mod.planned_costs(rows, prices, start)
        self.assertAlmostEqual(result["controller"]["site"]["cost"], 0.2)
        self.assertAlmostEqual(result["asset"]["car_a"]["cost"], -0.1)
        self.assertAlmostEqual(result["charger"]["b"]["cost"], 0.3)
        partial = mod.planned_costs(rows, prices[:1], start)
        self.assertIsNone(partial["controller"]["site"]["cost"])
        self.assertEqual(partial["controller"]["site"]["quality"], "incomplete_tariff")
        clipped = mod.planned_costs(rows, prices, mid)
        self.assertAlmostEqual(clipped["controller"]["site"]["cost"], 0.3)
        bounded = mod.planned_costs(rows, prices, start, until=mid)
        self.assertAlmostEqual(bounded["controller"]["site"]["cost"], -0.1)


    def test_session_costs_do_not_reassign_external_or_duplicate_site(self):
        started = (NOW-timedelta(minutes=15)).isoformat()
        active = {"a": {"started_at": started, "asset_id": "car_a"}}
        metrics = {("a", started, None): {
            "estimated_cost": 0.3, "estimated_cost_currency": "EUR",
            "estimated_cost_basis": "spot", "observed_energy_kwh": 1.0}}
        observed = [{"charger_id": "b", "asset_id": "wrong", "started_at": started,
                     "ended_at": NOW.isoformat(), "ongoing": True,
                     "complete_observed_window": True, "estimated_cost": 0.6,
                     "estimated_cost_currency": "EUR", "estimated_cost_basis": "spot",
                     "observed_energy_kwh": 2.0}]
        result = mod.session_costs([], active, observed, {}, metrics)
        self.assertAlmostEqual(result["controller"]["site"]["active"]["cost"], 0.9)
        self.assertAlmostEqual(result["asset"]["car_a"]["active"]["cost"], 0.3)
        self.assertNotIn("wrong", result["asset"])
        self.assertAlmostEqual(result["charger"]["b"]["active"]["average_price_per_kwh"], 0.3)
        observed[0]["complete_observed_window"] = False
        result = mod.session_costs([], active, observed, {}, metrics)
        self.assertIsNone(result["controller"]["site"]["active"]["cost"])
        self.assertEqual(result["charger"]["b"]["active"]["quality"], "partial_observation")
        self.assertIsNone(result["charger"]["b"]["active"]["cost"])
        self.assertAlmostEqual(result["charger"]["b"]["active"]["covered_cost"], 0.6)
        self.assertAlmostEqual(result["controller"]["site"]["active"]["covered_cost"], 0.9)

    def test_long_history_cost_summary_keeps_original_latest_per_owner(self):
        receipts = []
        for index in range(1000):
            ended = NOW-timedelta(days=1000-index)
            receipts.append({
                "charger_id": "drive", "asset_id": "old" if index == 0 else "car",
                "started_at": (ended-timedelta(hours=1)).isoformat(),
                "ended_at": ended.isoformat(), "physical_stop_confirmed": True,
                "actual_energy_kwh": 1, "cost": index/1000, "currency": "EUR",
                "cost_quality": "qualified_effective_tariff",
            })
        # A later unconfirmed stop belongs to the Charger but not the Asset.
        receipts.append({**receipts[-1], "ended_at": NOW.isoformat(),
                         "physical_stop_confirmed": False})
        summary = mod.session_costs(receipts, {}, [], {}, {})
        self.assertEqual(summary["asset"]["old"]["last"]["ended_at"], receipts[0]["ended_at"])
        self.assertEqual(summary["asset"]["car"]["last"]["cost"], 0.999)
        self.assertEqual(summary["charger"]["drive"]["last"]["ended_at"], NOW.isoformat())
        self.assertIsNone(summary["charger"]["drive"]["last"]["cost"])
        self.assertEqual(len(receipts), 1001)
        self.assertFalse(mod.receipt_overlaps(receipts[0], NOW-timedelta(hours=48), NOW))
        self.assertTrue(mod.receipt_overlaps(receipts[-1], NOW-timedelta(hours=48), NOW))

    def test_identical_native_day_tariffs_normalize_once_per_civil_day(self):
        from unittest.mock import patch
        from multicharge_history_test import source_evidence

        first = NOW.replace(hour=0)
        quotes = [{"start": (first+timedelta(hours=i)).isoformat(), "all_in": 0.2}
                  for i in range(24)]
        attrs = {"unit_of_measurement": "EUR/kWh", "time_zone": "UTC",
                 "today": quotes, "snapshot_stale": False}
        states = [SimpleNamespace(state="0.2", attributes=dict(attrs),
                                  last_updated=first+timedelta(minutes=i))
                  for i in range(10)]
        context = SimpleNamespace(config=SimpleNamespace(time_zone="UTC"))
        with patch.object(source_evidence, "intervals_from_state",
                          wraps=source_evidence.intervals_from_state) as normalize:
            result = mod._historical_reference_quotes(context, {"price": states}, "price",
                                                      (), first, first+timedelta(hours=24))
            self.assertEqual(normalize.call_count, 1)
        self.assertEqual(len(result), 24)
        # Later duplicate snapshots cannot add an interval, but an out-of-order
        # earlier report may qualify intervals already ended in the first one.
        later = SimpleNamespace(state="0.2", attributes=dict(attrs),
                                last_updated=first+timedelta(hours=2))
        ordered = [states[0], later, later]
        reversed_order = [later, states[0], later]
        for samples in (ordered, reversed_order):
            deduplicated = mod._historical_reference_quotes(
                context, {"price": samples}, "price", (), first, first+timedelta(hours=24),
            )
            self.assertEqual(set(deduplicated), set(result))
        changed = {**attrs, "today": [{**row, "all_in": 0.3} for row in quotes]}
        states.append(SimpleNamespace(state="0.3", attributes=changed,
                                      last_updated=first+timedelta(minutes=11)))
        result = mod._historical_reference_quotes(context, {"price": states}, "price",
                                                  (), first, first+timedelta(hours=24))
        self.assertEqual(len(result), 48)  # conflicting revisions remain explicit

    def test_tariff_remap_keeps_old_source_and_clips_forecast(self):
        first = NOW-timedelta(minutes=30)
        changed = NOW-timedelta(minutes=10)
        config = {"controller": {"current_price_entity": "sensor.old"}}
        before = mod.reconcile_tariff_bindings(None, config, first)
        config["controller"]["price_entity"] = "sensor.new"
        after = mod.reconcile_tariff_bindings(before, config, changed)
        self.assertEqual(mod._binding_for_interval(after["site"], first, changed), "sensor.old")
        self.assertEqual(mod._binding_for_interval(after["site"], changed, NOW), "sensor.new")
        self.assertIsNone(mod._binding_for_interval(after["site"], first, NOW))
        old = self._price(first, NOW, 0.2, basis="spot")
        new = self._price(first, NOW, 0.6, basis="spot")
        from unittest.mock import patch
        with patch.object(mod, "_historical_reference_quotes",
                          side_effect=lambda hass, historical, entity, current, a, b:
                          (old,) if entity == "sensor.old" else (new,)):
            quotes = mod._quotes_at_binding(None, {}, after["site"], "sensor.new",
                                            [new], first, NOW)
        self.assertEqual([(q.start, q.end, q.effective_price_per_kwh) for q in quotes],
                         [(first, changed, 0.2), (changed, NOW, 0.6)])
        result = mod._run_valuation([(first, NOW, 3.0)], quotes)
        self.assertAlmostEqual(result["estimated_cost"], 0.5)

    def test_unconfirmed_closed_session_cost_is_not_attributed_to_car(self):
        row = {"charger_id": "drive", "asset_id": "car",
               "started_at": (NOW-timedelta(minutes=15)).isoformat(),
               "ended_at": NOW.isoformat(), "physical_stop_confirmed": False}
        result = mod.session_costs([row], {}, [], {}, {})
        self.assertNotIn("car", result["asset"])
        self.assertIn("last", result["charger"]["drive"])

    def test_civil_day_costs_split_actual_session_and_tariff_boundaries(self):
        start = NOW-timedelta(minutes=30)
        mid = start+timedelta(minutes=10)
        remap = start+timedelta(minutes=20)
        config = {"chargers": [{"id": "a"}, {"id": "b"}],
                  "assets": [{"id": "old"}, {"id": "new"}]}
        bindings = {"a": [{"start": None, "entity": "sensor.a"}],
                    "b": [{"start": None, "entity": "sensor.b"}]}
        states = {"sensor.a": [recorded(start, 3000), recorded(mid, 6000), recorded(remap, 0)],
                  "sensor.b": [recorded(start, 0), recorded(remap, 3000)]}
        quotes = [self._price(start, remap, 0.2, basis="spot"),
                  self._price(remap, NOW, -0.1, basis="spot")]
        receipts = [{"charger_id": "a", "asset_id": "old", "started_at": start.isoformat(),
                     "ended_at": mid.isoformat(), "physical_stop_confirmed": True},
                    {"charger_id": "a", "asset_id": "new", "started_at": mid.isoformat(),
                     "ended_at": remap.isoformat(), "physical_stop_confirmed": True}]
        result = mod.daily_costs(states, bindings, config, start, NOW, quotes, receipts)
        key = ("EUR", "spot")
        self.assertAlmostEqual(result["charger"]["a"]["valuations"][key][0], 0.3)
        self.assertAlmostEqual(result["charger"]["b"]["valuations"][key][0], -0.05)
        self.assertAlmostEqual(result["controller"]["site"]["valuations"][key][0], 0.25)
        self.assertAlmostEqual(result["asset"]["old"]["valuations"][key][0], 0.1)
        self.assertAlmostEqual(result["asset"]["new"]["valuations"][key][0], 0.2)
        self.assertAlmostEqual(result["controller"]["site"]["unattributed_energy_kwh"], 0.5)
        days = {"2026-11-21": (start-timedelta(days=1), start),
                "2026-11-22": (start, NOW)}
        periods = mod.civil_period_costs(days, {"2026-11-22": result})
        site = periods["controller"]["site"]
        self.assertAlmostEqual(site["today"]["cost"], 0.25)
        self.assertAlmostEqual(site["today"]["average_price_per_kwh"], 0.125)
        self.assertIsNone(site["month"]["cost"])
        self.assertAlmostEqual(site["month"]["covered_cost"], 0.25)
        self.assertIsNone(periods["asset"]["old"]["today"]["cost"])
        self.assertEqual(periods["asset"]["old"]["today"]["coverage_reasons"],
                         ["ASSET_ATTRIBUTION_UNRESOLVED"])
        self.assertEqual(site["today"]["coverage_reasons"], [])
        self.assertEqual(site["month"]["coverage_reasons"], ["HISTORY_DAYS_MISSING"])
        self.assertAlmostEqual(periods["asset"]["old"]["today"]["covered_cost"], 0.1)

    def test_asset_confirmed_session_coverage_is_independent_of_unrelated_meter(self):
        from multicharge_history_test.cost_archive import (
            archive_records, decode_archive, owner_map, pending_archive_snapshot, restore_pending_archive,
        )

        start = NOW-timedelta(minutes=30)
        cfg = {"chargers": [{"id": "drive"}, {"id": "plug"}], "assets": [{"id": "car"}]}
        bindings = {"drive": [{"start": None, "entity": "sensor.drive"}],
                    "plug": [{"start": None, "entity": "sensor.plug"}]}
        states = {"sensor.drive": [recorded(start, 3000),
                                   recorded(start+timedelta(minutes=15), 0)]}
        receipt = {"charger_id": "drive", "asset_id": "car", "started_at": start.isoformat(),
                   "ended_at": NOW.isoformat(), "physical_stop_confirmed": True}
        quotes = [self._price(start, NOW, 0.4)]
        groups = mod.daily_costs(states, bindings, cfg, start, NOW, quotes, [receipt])
        # The owned session has complete independent evidence, while the
        # whole-site total cannot exclude other unobserved charging.
        def period(data):
            return mod.civil_period_costs({"2026-11-22": (start, NOW)},
                                          {"2026-11-22": data})["asset"]["car"]["today"]
        row = period(groups)
        self.assertEqual(row["confirmed_session_coverage"], {
            "expected_seconds": 1800, "observed_seconds": 1800,
            "scope_complete": True, "quality": "complete_confirmed_sessions",
        })
        self.assertIsNone(row["cost"])
        self.assertEqual(row["covered_cost"], 0.3)
        self.assertIn("PHYSICAL_OBSERVATION_GAPS", row["coverage_reasons"])
        # Competing receipts remain explicitly unresolved.
        duplicate = {**receipt, "started_at": (start+timedelta(minutes=5)).isoformat()}
        ambiguous = mod.daily_costs(states, bindings, cfg, start, NOW, quotes, [receipt, duplicate])
        self.assertEqual(period(ambiguous)["confirmed_session_coverage"]["quality"],
                         "partial_confirmed_sessions")
        # Native archive roundtrip and original v1 compatibility.
        slices = {"slice": (start, NOW)}
        records = archive_records("entry", slices, {"slice": groups})
        raw = {uid: [{"start": item["start"].timestamp(), "mean": item["mean"]}
                     for item in series["rows"]] for uid, series in records.items()}
        restored = decode_archive("entry", slices, raw, owner_map(cfg, bindings, [receipt]))
        self.assertEqual(period(restored["slice"])["confirmed_session_coverage"],
                         row["confirmed_session_coverage"])
        legacy = {uid: rows for uid, rows in raw.items()
                  if not uid.endswith(("_session_expected", "_session_observed", "_session_scope"))}
        restored = decode_archive("entry", slices, legacy, owner_map(cfg, bindings, [receipt]))
        self.assertEqual(period(restored["slice"])["confirmed_session_coverage"]["quality"], "unknown")
        self.assertEqual(period(restored["slice"])["covered_cost"], 0.3)
        # A pending v1 write from an upgraded installation keeps original evidence.
        key = start.isoformat()
        snap = pending_archive_snapshot({"2026-11-22": {
            "start": start, "end": NOW, "projections": {key: groups}}})
        for owners in snap["2026-11-22"]["projections"][key].values():
            for bucket in owners.values():
                for field in mod.SESSION_COVERAGE_FIELDS:
                    del bucket[field]
        pending = restore_pending_archive(snap)
        self.assertEqual(period(pending["2026-11-22"]["projections"][key])
                         ["confirmed_session_coverage"]["quality"], "unknown")

    def test_bound_entities_keep_exact_remap_boundaries_and_shared_sources(self):
        first = NOW
        mid = first+timedelta(minutes=15)
        last = mid+timedelta(minutes=15)
        epochs = [
            {"start": None, "entity": "sensor.old"},
            {"start": first.isoformat(), "entity": "sensor.shared"},
            {"start": mid.isoformat(), "entity": None},
            {"start": last.isoformat(), "entity": "sensor.future"},
        ]
        self.assertEqual(mod._bound_entities(epochs, first, last), {"sensor.shared"})
        self.assertEqual(mod._bound_entities(epochs, mid, last), set())
        self.assertEqual(mod._bound_entities(epochs, first-timedelta(minutes=1), mid),
                         {"sensor.old", "sensor.shared"})
        self.assertEqual(mod._bound_entities([], first, last), set())

    def test_finance_lifecycle_distinguishes_pre_entry_days_without_erasing_history(self):
        first = NOW.replace(hour=0)-timedelta(days=2)
        days = {(first+timedelta(days=i)).date().isoformat():
                (first+timedelta(days=i), first+timedelta(days=i+1)) for i in range(3)}
        keys = list(days)
        bucket = mod._cost_bucket()
        bucket.update(expected_seconds=86400, observed_seconds=86400,
                      observed_energy_kwh=1)
        bucket["valuations"][("EUR", "effective")] = [0.25, 1]
        known = {"controller": {"site": bucket}, "charger": {"drive": bucket}, "asset": {"car": bucket}}
        created = first+timedelta(days=2)
        totals = mod.civil_period_costs(days, {keys[0]: known, keys[2]: known},
                                        entry_created_at=created)
        row = totals["controller"]["site"]["year"]
        for owner in (totals["charger"]["drive"]["year"], totals["asset"]["car"]["year"]):
            self.assertEqual(owner["monitoring_lifecycle"], row["monitoring_lifecycle"])
            self.assertIsNot(owner["monitoring_lifecycle"], row["monitoring_lifecycle"])
            self.assertEqual(owner["days_available"], 2)
            self.assertEqual(owner["covered_cost"], .5)
        self.assertEqual(row["monitoring_lifecycle"], {
            "entry_created_at": created.isoformat(), "days_before_entry_creation": 2,
            "missing_days_before_entry_creation": 1, "missing_days_since_entry_creation": 0})
        self.assertIsNone(row["cost"])  # full calendar year is not complete
        self.assertEqual(row["covered_cost"], .5)  # older evidence is retained
        unknown = mod.civil_period_costs(days, {keys[0]: known})["controller"]["site"]["year"]
        self.assertIsNone(unknown["monitoring_lifecycle"]["missing_days_before_entry_creation"])

    def test_energy_only_owner_finance_matches_exact_quarter_without_fabricated_power(self):
        first = NOW-timedelta(minutes=15)
        cfg = {"chargers": [{"id": "a"}], "assets": [{"id": "car"}]}
        bindings = {"a": [{"start": None, "entity": None}]}
        meters = {"a": [{"start": None, "entity": "sensor.meter"}]}
        states = {"sensor.meter": [recorded(first, 10, "kWh"), recorded(NOW, 10.5, "kWh")]}
        receipt = {"charger_id": "a", "asset_id": "car", "started_at": first.isoformat(),
                   "ended_at": NOW.isoformat(), "physical_stop_confirmed": True}
        quotes = [self._price(first, NOW, 0.4)]
        groups = mod.daily_costs(states, bindings, cfg, first, NOW, quotes, [receipt],
                                 energy_bindings=meters)
        self.assertEqual(groups["charger"]["a"]["observed_seconds"], 900)
        self.assertAlmostEqual(groups["asset"]["car"]["observed_energy_kwh"], 0.5)
        rows = mod.reconciled_quarter_history(states, bindings, meters, {"a"},
                                             [receipt], None, first, NOW, NOW)
        self.assertEqual(rows[0]["quality"], "measured_energy_delta")
        self.assertAlmostEqual(rows[0]["actual_energy_kwh"], 0.5)
        # A missing endpoint or reset is still unknown, never filled with zero.
        for final in (None, recorded(NOW, 9, "kWh")):
            raw = {"sensor.meter": [recorded(first, 10, "kWh")] + ([final] if final else [])}
            missing = mod.daily_costs(raw, bindings, cfg, first, NOW, quotes,
                                      [receipt], energy_bindings=meters)
            self.assertEqual(missing["charger"]["a"]["observed_seconds"], 0)

    def test_meter_repair_skips_dense_complete_power_and_retains_exact_gap(self):
        from unittest.mock import patch
        start = NOW-timedelta(minutes=30)
        mid = start+timedelta(minutes=15)
        meter = {"a": [{"start": None, "entity": "sensor.meter"}]}
        states = {"sensor.meter": [recorded(start, 10, "kWh"),
                                   recorded(mid, 10.5, "kWh"), recorded(NOW, 11, "kWh")]}
        with patch.object(mod, "_energy_index", wraps=mod._energy_index) as index:
            self.assertEqual(mod._meter_gap_blocks(
                states, meter["a"], "a", start, NOW, {}, [], [(start, NOW, 2)], [start], [], [], {}), [])
            index.assert_not_called()
        blocks = mod._meter_gap_blocks(
            states, meter["a"], "a", start, NOW, {}, [], [(start, mid, 2), (mid, NOW, None)],
            [start, mid], [], [], {})
        self.assertEqual(blocks, [(mid, NOW, 0.5, None, None)])

    def test_overlapping_historic_power_claim_is_not_double_counted(self):
        first = NOW-timedelta(minutes=30)
        middle = NOW-timedelta(minutes=15)
        configuration = {"chargers": [{"id": "a"}, {"id": "b"}], "assets": []}
        bindings = {"a": [{"start": None, "entity": "sensor.shared"}],
                    "b": [{"start": middle.isoformat(), "entity": "sensor.shared"}]}
        states = {"sensor.shared": [recorded(first, 4000), recorded(middle, 4000)]}
        result = mod.daily_costs(states, bindings, configuration, first, NOW,
                                 [self._price(first, NOW, 0.3)])
        site = result["controller"]["site"]
        self.assertAlmostEqual(site["observed_energy_kwh"], 1.0)
        self.assertEqual(site["observed_seconds"], 900)
        period = mod.civil_period_costs({"2026-11-22": (first, NOW)}, {"2026-11-22": result})
        self.assertIsNone(period["controller"]["site"]["today"]["cost"])
        self.assertAlmostEqual(period["controller"]["site"]["today"]["covered_cost"], 0.3)

    def test_civil_cost_zero_idle_is_not_missing_or_mixed_with_charged_basis(self):
        first = NOW-timedelta(minutes=15)
        configuration = {"chargers": [{"id": "a"}], "assets": []}
        bindings = {"a": [{"start": None, "entity": "sensor.a"}]}
        idle = mod.daily_costs({"sensor.a": [recorded(first, 0)]}, bindings,
                               configuration, first, NOW, [self._price(first, NOW, 0.4)])
        period = mod.civil_period_costs({"2026-11-22": (first, NOW)}, {"2026-11-22": idle})
        self.assertEqual(period["controller"]["site"]["today"]["cost"], 0)
        self.assertIsNone(period["controller"]["site"]["today"]["average_price_per_kwh"])

    def test_checked_days_do_not_imply_observed_or_complete_days(self):
        first = NOW.replace(hour=0, minute=0)
        days = {f"2026-11-{20+i}": (first+timedelta(days=i), first+timedelta(days=i+1))
                for i in range(4)}
        available = {}
        for day, seconds in zip(days, (0, 3600, 86400)):
            bucket = mod._cost_bucket()
            bucket.update(expected_seconds=86400, observed_seconds=seconds)
            available[day] = {"controller": {"site": bucket},
                              "charger": {"drive": bucket}, "asset": {}}
        selected = mod.civil_period_costs(days, available, {"selected": list(days)})
        for row in (selected["controller"]["site"]["selected"],
                    selected["charger"]["drive"]["selected"]):
            self.assertEqual(row["days_available"], 3)
            self.assertEqual(row["days_expected"], 4)
            self.assertEqual(row["days_with_observations"], 2)
            self.assertEqual(row["days_with_full_observations"], 1)
            self.assertEqual(row["observed_energy_kwh"], 0)
            self.assertIsNone(row["cost"])
        incomplete = mod.civil_period_costs(
            days, available, {"selected": list(days)}, incomplete_days={"2026-11-22"},
        )["controller"]["site"]["selected"]
        self.assertEqual(incomplete["days_with_observations"], 2)
        self.assertEqual(incomplete["days_with_full_observations"], 0)

    def test_selected_finance_range_uses_same_day_aggregation(self):
        at = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
        days = mod.civil_cost_days(at, "Europe/Brussels",
                                  datetime(2025, 12, 31).date(), datetime(2026, 1, 2).date())
        self.assertEqual(list(days), ["2025-12-31", "2026-01-01", "2026-01-02"])
        bucket = mod._cost_bucket()
        bucket.update(expected_seconds=3600, observed_seconds=3600, observed_energy_kwh=2)
        bucket["valuations"][("EUR", "effective")] = [0.6, 2]
        available = {"2025-12-31": {"controller": {"site": bucket}, "charger": {"evse": bucket}, "asset": {}}}
        periods = {"selected": list(days), "2025-12": ["2025-12-31"],
                   "2026-01": ["2026-01-01", "2026-01-02"]}
        totals = mod.civil_period_costs(days, available, periods)
        selected = totals["controller"]["site"]["selected"]
        self.assertEqual(selected["observed_energy_kwh"], 2)
        self.assertEqual(selected["covered_cost"], 0.6)
        self.assertIsNone(selected["cost"])
        self.assertEqual(selected["days_available"], 1)
        self.assertEqual(selected["days_expected"], 3)
        self.assertEqual(totals["controller"]["site"]["2026-01"]["quality"], "history_pending")
        self.assertEqual(mod.period_cost_reconciliation(totals)["selected"]["charger"]["energy_kwh"], 0)
        partial = mod.civil_period_costs({"2025-12-31": days["2025-12-31"]}, available,
            {"selected": ["2025-12-31"]}, incomplete_days={"2025-12-31"})["controller"]["site"]["selected"]
        self.assertEqual(partial["observed_energy_kwh"], 2)
        self.assertEqual(partial["coverage_reasons"], ["ARCHIVE_SLICES_MISSING"])
        self.assertIsNone(partial["cost"])
        self.assertEqual(partial["days_partial"], 1)
        with self.assertRaises(ValueError):
            mod.civil_cost_days(at, "Europe/Brussels", datetime(2024, 1, 1).date(), datetime(2026, 1, 2).date())

    def test_civil_cost_days_respect_dst_and_missing_measurements(self):
        at = datetime(2026, 10, 26, 11, tzinfo=timezone.utc)
        days = mod.civil_cost_days(at, "Europe/Brussels")
        start, end = days["2026-10-25"]
        self.assertEqual(end-start, timedelta(hours=25))
        self.assertEqual(days["2026-10-26"][1], at)
        config = {"chargers": [{"id": "a"}], "assets": []}
        binding = {"a": [{"start": None, "entity": "sensor.a"}]}
        result = mod.daily_costs({"sensor.a": [recorded(start, 2000)]}, binding,
                                 config, start, end, [self._price(start, end, 0.2)])
        day = result["controller"]["site"]
        self.assertEqual(day["observed_seconds"], 1800)
        self.assertEqual(day["expected_seconds"], 25*3600)
        self.assertAlmostEqual(day["valuations"][("EUR", "effective")][0], 0.2)
        period = mod.civil_period_costs({"2026-10-25": (start, end)}, {"2026-10-25": result})
        self.assertIsNone(period["controller"]["site"]["today"]["cost"])
        self.assertAlmostEqual(period["controller"]["site"]["today"]["covered_cost"], 0.2)

    def test_constant_power_gap_uses_exact_cumulative_meter_without_double_counting(self):
        first = NOW-timedelta(hours=2)
        middle = first+timedelta(hours=1)
        cfg = {"chargers": [{"id": "a"}], "assets": [{"id": "car"}]}
        power = {"a": [{"start": None, "entity": "sensor.a"}]}
        energy = {"a": [{"start": None, "entity": "sensor.meter"}]}
        states = {"sensor.a": [recorded(first, 3000)],
                  "sensor.meter": [recorded(first, 10, "kWh"),
                                   recorded(middle, 13, "kWh"),
                                   recorded(NOW, 16, "kWh")]}
        receipts = [{"charger_id": "a", "asset_id": "car",
                     "started_at": first.isoformat(), "ended_at": NOW.isoformat(),
                     "physical_stop_confirmed": True}]
        quotes = [self._price(first, middle, 0.2), self._price(middle, NOW, 0.4)]
        result = mod.daily_costs(states, power, cfg, first, NOW, quotes, receipts,
                                 energy_bindings=energy)
        site = result["controller"]["site"]
        self.assertEqual(site["observed_seconds"], 7200)
        self.assertAlmostEqual(site["observed_energy_kwh"], 6)
        self.assertAlmostEqual(site["valuations"][("EUR", "effective")][0], 1.8)
        self.assertEqual(result["asset"]["car"]["observed_energy_kwh"], 6)
        self.assertEqual(site["unattributed_energy_kwh"], 0)
        # No boundary reading: the known whole meter delta cannot be
        # distributed between differing tariffs by assuming constant power.
        states["sensor.meter"].pop(1)
        mixed = mod.daily_costs(states, power, cfg, first, NOW, quotes, receipts,
                                energy_bindings=energy)["controller"]["site"]
        self.assertEqual(mixed["observed_energy_kwh"], 6)
        self.assertEqual(mixed["unpriced_energy_kwh"], 6)
        self.assertFalse(mixed["valuations"])
        # A reset, conflicting meter or shared source must not repair the gap.
        states["sensor.meter"][-1] = recorded(NOW, 8, "kWh")
        reset = mod.daily_costs(states, power, cfg, first, NOW, quotes, receipts,
                                energy_bindings=energy)["controller"]["site"]
        self.assertEqual(reset["observed_seconds"], 1800)
        self.assertAlmostEqual(reset["observed_energy_kwh"], 1.5)
        states["sensor.meter"][-1] = recorded(NOW, 16, "kWh")
        energy["other"] = [{"start": middle.isoformat(), "entity": "sensor.meter"}]
        ambiguous = mod.daily_costs(states, power, cfg, first, NOW, quotes, receipts,
                                    energy_bindings=energy)["controller"]["site"]
        self.assertEqual(ambiguous["observed_seconds"], 1800)
        # No interpolation of a meter increment crossing an archive boundary.
        clipped = mod.daily_costs(states, power, cfg, first, middle, quotes, receipts,
                                  energy_bindings={"a": energy["a"]})["controller"]["site"]
        self.assertEqual(clipped["observed_seconds"], 1800)

    def test_quarter_history_reconciles_exact_meter_gap_without_proration_or_duplicate_owner(self):
        first = NOW-timedelta(hours=1)
        mid = first+timedelta(minutes=30)
        power = {"a": [{"start": None, "entity": "sensor.power"}]}
        energy = {"a": [{"start": None, "entity": "sensor.meter"}]}
        states = {"sensor.power": [recorded(first, 2000)],
                  "sensor.meter": [recorded(first, 5, "kWh"),
                                   recorded(mid, 6, "kWh"),
                                   recorded(mid+timedelta(minutes=15), 6.5, "kWh"),
                                   recorded(NOW, 7, "kWh")]}
        receipts = [{"charger_id": "a", "asset_id": "car",
                     "started_at": first.isoformat(), "ended_at": NOW.isoformat(),
                     "physical_stop_confirmed": True}]
        rows = mod.reconciled_quarter_history(states, power, energy, ["a"],
                                              receipts, None, first, NOW, NOW)
        self.assertEqual([r["quality"] for r in rows],
                         ["measured_power_integral", "measured_power_integral",
                          "measured_energy_delta", "measured_energy_delta"])
        self.assertEqual([r["actual_energy_kwh"] for r in rows], [0.5]*4)
        self.assertTrue(all(r["asset_id"] == "car" for r in rows))
        # A single meter increment straddles the quarter boundary:
        # do not split the kWh or falsely represent a measured average.
        states["sensor.meter"].pop(2)
        rows = mod.reconciled_quarter_history(states, power, energy, ["a"],
                                              receipts, None, first, NOW, NOW)
        self.assertIsNone(rows[2]["actual_energy_kwh"])
        self.assertIsNone(rows[3]["actual_energy_kwh"])
        power["other"] = [{"start": None, "entity": "sensor.power"}]
        rows = mod.reconciled_quarter_history(states, power, energy, ["a", "other"],
                                              receipts, None, first, NOW, NOW)
        self.assertTrue(all(r["actual_energy_kwh"] is None for r in rows))

    def test_owned_session_valuation_reuses_exact_meter_reconciliation(self):
        first = NOW-timedelta(hours=2)
        middle = first+timedelta(hours=1)
        binding = {"a": [{"start": None, "entity": "sensor.power"}]}
        meter = {"a": [{"start": None, "entity": "sensor.meter"}]}
        states = {"sensor.power": [recorded(first, 3000)],
                  "sensor.meter": [recorded(first, 10, "kWh"),
                                   recorded(middle, 13, "kWh"),
                                   recorded(NOW, 16, "kWh")]}
        receipt = {"charger_id": "a", "asset_id": "car",
                   "started_at": first.isoformat(), "ended_at": NOW.isoformat(),
                   "physical_stop_confirmed": True, "actual_energy_kwh": 6}
        quotes = [self._price(first, middle, 0.2), self._price(middle, NOW, 0.4)]
        metrics = mod._receipt_view_metrics(states, binding, ["a"], first, NOW, NOW,
                                            [receipt], {}, quotes, None, meter)
        row = next(iter(metrics.values()))
        self.assertEqual(row["energy_evidence"], "reconciled_native_meter")
        self.assertNotIn("peak_power_kw", row)
        self.assertAlmostEqual(row["estimated_cost"], 1.8)
        cost = mod.session_costs([receipt], {}, [], {}, metrics)["asset"]["car"]["last"]
        self.assertAlmostEqual(cost["cost"], 1.8)
        self.assertAlmostEqual(cost["average_price_per_kwh"], 0.3)
        # Missing exact tariff boundary: report no complete or guessed cost.
        states["sensor.meter"].pop(1)
        metrics = mod._receipt_view_metrics(states, binding, ["a"], first, NOW, NOW,
                                            [receipt], {}, quotes, None, meter)
        cost = mod.session_costs([receipt], {}, [], {}, metrics)["asset"]["car"]["last"]
        self.assertIsNone(cost["cost"])

    def test_partial_owned_session_preserves_measured_portion_and_cost(self):
        first = NOW-timedelta(minutes=30)
        start = first+timedelta(minutes=10)
        gap = start+timedelta(minutes=10)
        power = {"a": [{"start": None, "entity": "sensor.power"}]}
        states = {"sensor.power": [recorded(start, 2000), recorded(gap, "unavailable"),
                                   recorded(NOW-timedelta(minutes=5), 0)]}
        receipt = {"charger_id": "a", "asset_id": "car",
                   "started_at": first.isoformat(), "actual_energy_kwh": None}
        quotes = [self._price(start, gap, 0.3)]
        for closed in (False, True):
            row = ({**receipt, "ended_at": NOW.isoformat(), "physical_stop_confirmed": True}
                   if closed else receipt)
            metrics = mod._receipt_view_metrics(
                states, power, ["a"], first, NOW, NOW,
                [row] if closed else [], {} if closed else {"a": row}, quotes, None)
            metric = next(iter(metrics.values()))
            self.assertNotIn("observed_energy_kwh", metric)
            self.assertNotIn("peak_power_kw", metric)
            portion = metric["observed_portion"]
            self.assertAlmostEqual(portion["energy_kwh"], 1/3, places=6)
            self.assertEqual(portion["duration_minutes"], 15)
            self.assertAlmostEqual(portion["average_power_kw"], 4/3, places=6)
            self.assertEqual(portion["peak_power_kw"], 2)
            self.assertEqual(portion["power_duration_minutes"], 15)
            self.assertEqual(metric["power_coverage"], {"expected_seconds": 1800,
                                                        "observed_seconds": 900, "as_of": NOW.isoformat()})
            self.assertEqual(metric["observed_draw_minutes"], 10)
            self.assertEqual(metric["draw_duration_quality"], "partial_power_history")
            self.assertAlmostEqual(metric["estimated_covered_cost"], 0.1)
            cost = mod.session_financial_evidence({**row, **metric}, "last" if closed else "active")
            self.assertEqual(cost["quality"], "partial_observation")
            self.assertEqual(cost["observed_portion"], portion)
            self.assertIsNone(row["actual_energy_kwh"])
        # No tariff must not hide measured evidence; competing source or
        # receipt claims must not create a second observed energy amount.
        for bindings, receipts, expected in (
            (power, [], True),
            ({**power, "b": power["a"]}, [], False),
            (power, [{**receipt, "ended_at": gap.isoformat()}], False),
        ):
            metrics = mod._receipt_view_metrics(states, bindings, ["a"], first, NOW, NOW,
                                                receipts, {"a": receipt}, [], None)
            self.assertEqual(any("observed_portion" in m for m in metrics.values()), expected)
        zero = mod._receipt_view_metrics(
            {"sensor.power": [recorded(start, 0)]}, power, ["a"], first, NOW, NOW,
            [], {"a": receipt}, [], None)
        self.assertEqual(next(iter(zero.values()))["observed_portion"]["energy_kwh"], 0)
        full = mod._receipt_view_metrics(
            states, power, ["a"], first, NOW, NOW, [], {"a": {**receipt, "actual_energy_kwh": 0.8}},
            quotes, None)
        self.assertAlmostEqual(next(iter(full.values()))["average_power_kw"], 1.6)
        self.assertEqual(next(iter(full.values()))["observed_portion"]["peak_power_kw"], 2)

    def test_missing_receipt_energy_recovers_meter_without_rewriting_cost_denominator(self):
        first = NOW-timedelta(minutes=30)
        mid = first+timedelta(minutes=15)
        power = {"a": [{"start": None, "entity": "sensor.power"}]}
        meter = {"a": [{"start": None, "entity": "sensor.meter"}]}
        states = {"sensor.power": [recorded(first, 2000), recorded(mid, 2000)],
                  "sensor.meter": [recorded(first, 10, "kWh"),
                                   recorded(NOW, 11.1, "kWh")]}
        receipt = {"charger_id": "a", "asset_id": "car",
                   "started_at": first.isoformat(), "ended_at": NOW.isoformat(),
                   "physical_stop_confirmed": True, "actual_energy_kwh": None}
        quotes = [self._price(first, mid, 0.2), self._price(mid, NOW, 0.4)]
        metrics = mod._receipt_view_metrics(states, power, ["a"], first, NOW, NOW,
                                            [receipt], {}, quotes, None, meter)
        row = next(iter(metrics.values()))
        self.assertAlmostEqual(row["recovered_meter"]["meter_energy_kwh"], 1.1)
        self.assertAlmostEqual(row["average_power_kw"], 2.2)
        self.assertEqual(row["observed_energy_kwh"], 1.0)
        self.assertAlmostEqual(row["estimated_cost"], 0.3)
        self.assertIsNone(receipt["actual_energy_kwh"])
        self.assertNotIn("actual_energy_kwh", row)
        self.assertNotIn("cost", row)
        cost = mod.session_costs([receipt], {}, [], {}, metrics)["asset"]["car"]["last"]
        self.assertAlmostEqual(cost["energy_kwh"], 1.0)
        self.assertAlmostEqual(cost["average_price_per_kwh"], 0.3)

    def test_meter_recovery_requires_original_exclusive_idle_bounded_evidence(self):
        first = NOW-timedelta(minutes=30)
        begin = first+timedelta(minutes=2)
        end = NOW-timedelta(minutes=2)
        power = {"a": [{"start": None, "entity": "sensor.power"}]}
        meter = {"a": [{"start": None, "entity": "sensor.meter"}]}
        power_samples = [recorded(first, 0), recorded(begin, 2000), recorded(end, 0)]
        meter_samples = [recorded(first, 10, "kWh"), recorded(NOW, 10.9, "kWh")]
        receipt = {"charger_id": "a", "asset_id": "car",
                   "started_at": begin.isoformat(), "ended_at": end.isoformat(),
                   "physical_stop_confirmed": True, "actual_energy_kwh": None}
        states = {"sensor.power": power_samples, "sensor.meter": meter_samples}

        def recover(samples, bindings=power, meters=meter, receipts=None):
            rows = mod._receipt_view_metrics(samples, bindings, ["a"], first, NOW, NOW,
                                             receipts if receipts is not None else [receipt],
                                             {}, [], None, meters)
            return rows[("a", begin.isoformat(), end.isoformat())].get("recovered_meter")

        self.assertAlmostEqual(recover(states)["meter_energy_kwh"], 0.9)
        self.assertIsNone(recover({**states, "sensor.power": power_samples[1:]}))
        self.assertIsNone(recover({**states, "sensor.meter": [
            meter_samples[0], recorded(begin+timedelta(minutes=5), 1, "kWh"), meter_samples[1]]}))
        self.assertIsNone(recover(states, meters={**meter, "b": meter["a"]}))
        self.assertIsNone(recover(states, bindings={**power, "b": power["a"]}))
        self.assertIsNone(recover(states, meters={"a": [
            *meter["a"], {"start": end.isoformat(), "entity": "sensor.other"}]}))
        self.assertIsNone(recover(states, receipts=[receipt, {**receipt,
            "started_at": (begin+timedelta(minutes=1)).isoformat()}]))
        self.assertIsNone(recover(states, receipts=[{**receipt, "physical_stop_confirmed": False}]))

    def test_civil_costs_do_not_combine_currencies_or_missing_tariff(self):
        start = NOW-timedelta(minutes=30)
        mid = start+timedelta(minutes=15)
        config = {"chargers": [{"id": "a"}], "assets": []}
        bindings = {"a": [{"start": None, "entity": "sensor.a"}]}
        states = {"sensor.a": [recorded(start, 4000), recorded(mid, 4000)]}
        for quotes, quality in (
            ([self._price(start, mid, 0.2)], "partial_coverage"),
            ([self._price(start, mid, 0.2), self._price(mid, NOW, 0.3, currency="USD")],
             "mixed_price_basis_or_currency"),
        ):
            day = mod.daily_costs(states, bindings, config, start, NOW, quotes)
            result = mod.civil_period_costs({"2026-11-22": (start, NOW)}, {"2026-11-22": day})
            self.assertIsNone(result["controller"]["site"]["today"]["cost"])
            self.assertEqual(result["controller"]["site"]["today"]["quality"], quality)

    def test_historical_attribution_uses_session_at_time_not_new_assignment(self):
        beginning = NOW - timedelta(minutes=45)
        receipts = [{
            "charger_id": "drive", "asset_id": "old_car",
            "started_at": beginning.isoformat(),
            "ended_at": NOW.isoformat(),
            "physical_stop_confirmed": True,
        }]
        self.assertEqual(
            mod._session_asset_at_time(
                receipts, "drive", NOW-timedelta(minutes=30),
                NOW-timedelta(minutes=15),
            ), "old_car"
        )
        self.assertIsNone(mod._session_asset_at_time(
            receipts, "drive", NOW, NOW+timedelta(minutes=15)))
        self.assertIsNone(mod._session_asset_at_time(
            receipts, "new_charger", NOW-timedelta(minutes=30),
            NOW-timedelta(minutes=15)))
        self.assertIsNone(mod._session_asset_at_time(
            [], "drive", NOW-timedelta(minutes=30),
            NOW-timedelta(minutes=15)))

    def test_ambiguous_overlapping_session_receipts_do_not_guess_vehicle(self):
        when = NOW-timedelta(minutes=30)
        evidence = [
            {"charger_id":"drive","asset_id":id,
             "started_at":(when-timedelta(minutes=10)).isoformat(),
             "ended_at":NOW.isoformat(),"physical_stop_confirmed":True}
            for id in ("car_a","car_b")
        ]
        self.assertIsNone(mod._session_asset_at_time(
            evidence, "drive", when, when+timedelta(minutes=15)))

    def test_quarter_attribution_recovers_only_exclusively_measured_vehicle_energy(self):
        first = NOW-timedelta(minutes=15)
        def at(minute):
            return first+timedelta(minutes=minute)
        bindings = {"drive": [{"start": None, "entity": "sensor.power"}]}
        def receipt(asset, a, b):
            return {"charger_id": "drive", "asset_id": asset,
                    "started_at": at(a).isoformat(), "ended_at": at(b).isoformat(),
                    "physical_stop_confirmed": True}
        states = {"sensor.power": [recorded(at(0), 0), recorded(at(2), 2000),
                                    recorded(at(7), 0), recorded(at(9), 2000),
                                    recorded(at(13), 0)]}
        def query(receipts, asset=None, samples=None):
            return mod.reconciled_quarter_history(
                states if samples is None else samples, bindings, {}, ["drive"],
                receipts, asset, first, NOW, NOW,
            )
        same = [receipt("old_car", 2, 7), receipt("old_car", 9, 13)]
        row = query(same)[0]
        self.assertEqual(row["asset_id"], "old_car")
        self.assertAlmostEqual(row["actual_energy_kwh"], 0.3)
        self.assertEqual(query(same, "old_car"), [row])
        self.assertEqual(query(same, "new_car"), [])
        # Preserve one physical quarter plus disjoint, exactly integrated
        # contributions. Vehicle-specific queries must not include other energy.
        for claims, second_owner in (
            ([same[0], receipt("new_car", 9, 13)], "new_car"),
            ([same[0]], None),
        ):
            row = query(claims)[0]
            self.assertIsNone(row["asset_id"])
            self.assertAlmostEqual(row["actual_energy_kwh"], 0.3)
            parts = row["asset_portions"]
            self.assertAlmostEqual(sum(p["actual_energy_kwh"] for p in parts), 0.3, places=5)
            self.assertAlmostEqual(sum(p["actual_energy_kwh"] for p in parts
                                       if p["asset_id"] == "old_car"), 1/6, places=5)
            self.assertAlmostEqual(sum(p["actual_energy_kwh"] for p in parts
                                       if p["asset_id"] == second_owner), 2/15, places=5)
            scoped = query(claims, "old_car")[0]
            self.assertEqual(scoped["asset_id"], "old_car")
            self.assertAlmostEqual(scoped["actual_energy_kwh"], 1/6, places=5)
            self.assertTrue(all(p["asset_id"] == "old_car" for p in scoped["asset_portions"]))
            self.assertEqual(scoped["asset_portions"][0]["start"], at(2).isoformat())
            self.assertEqual(scoped["asset_portions"][0]["end"], at(7).isoformat())
            self.assertEqual(scoped["asset_portions"][0]["actual_power_kw"], 2)
        # Overlapping competing claims remain entirely unattributed.
        for claims in (
            [receipt("old_car", 0, 15), receipt("new_car", 4, 6)],
            [receipt("old_car", 0, 15), receipt("old_car", 4, 6)],
        ):
            with self.subTest(claims=claims):
                result = query(claims)[0]
                self.assertIsNone(result["asset_id"])
                self.assertAlmostEqual(result["actual_energy_kwh"], 0.3)
                self.assertEqual(query(claims, "old_car"), [])
        # A missing start sample cannot prove a zero-power remainder.
        missing = {"sensor.power": states["sensor.power"][1:]}
        result = query(same, samples=missing)[0]
        self.assertIsNone(result["asset_id"])
        self.assertIsNone(result["actual_energy_kwh"])

    def test_partial_receipt_does_not_claim_indivisible_native_meter_delta(self):
        first = NOW-timedelta(minutes=15)
        binding = {"drive": [{"start": None, "entity": "sensor.meter"}]}
        states = {"sensor.meter": [recorded(first, 5, "kWh"),
                                    recorded(NOW, 5.5, "kWh")]}
        receipt = {"charger_id": "drive", "asset_id": "car",
                   "started_at": (first+timedelta(minutes=1)).isoformat(),
                   "ended_at": NOW.isoformat(), "physical_stop_confirmed": True}
        row = mod.reconciled_quarter_history(
            states, {}, binding, ["drive"], [receipt], None, first, NOW, NOW,
        )[0]
        self.assertEqual(row["quality"], "measured_energy_delta")
        self.assertEqual(row["actual_energy_kwh"], 0.5)
        self.assertIsNone(row["asset_id"])

    def test_power_binding_epochs_survive_rebind_and_deletion(self):
        cfg = {"chargers": [{"id": "drive", "power_entity": "sensor.old"}]}
        before = mod.reconcile_power_bindings(None, cfg, NOW)
        change = NOW + timedelta(minutes=7)
        cfg["chargers"][0]["power_entity"] = "sensor.new"
        after = mod.reconcile_power_bindings(before, cfg, change)
        self.assertEqual(mod._binding_for_interval(after["drive"], NOW-timedelta(minutes=15), NOW),
                         "sensor.old")
        self.assertIsNone(mod._binding_for_interval(after["drive"], NOW, NOW+timedelta(minutes=15)))
        self.assertEqual(mod._binding_for_interval(after["drive"], NOW+timedelta(minutes=15),
                                                   NOW+timedelta(minutes=30)), "sensor.new")
        self.assertEqual(after, mod.reconcile_power_bindings(after, cfg, NOW+timedelta(hours=1)))
        deleted = mod.reconcile_power_bindings(after, {"chargers": []}, NOW+timedelta(hours=1))
        self.assertIsNone(mod._binding_for_interval(deleted["drive"], NOW+timedelta(hours=1),
                                                   NOW+timedelta(hours=2)))
        self.assertEqual(mod._binding_for_interval(deleted["drive"], NOW-timedelta(minutes=15), NOW),
                         "sensor.old")

    def test_external_run_energy_and_tariff_overlap_without_attribution(self):
        start = NOW - timedelta(minutes=30)
        mid = start + timedelta(minutes=15)
        first = start - timedelta(minutes=5)
        states = [recorded(first, 0), recorded(start, 2000),
                  recorded(mid, 4000), recorded(NOW, 0)]
        bindings = {"drive": [{"start": None, "entity": "sensor.power"}]}
        quotes = [self._price(start, mid, 0.20, basis="spot"),
                  self._price(mid, NOW, 0.32, basis="spot")]
        rows = mod._observed_session_rows(
            {"sensor.power": states}, bindings, ["drive"], first,
            NOW, NOW, [], {}, quotes)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertTrue(row["complete_observed_window"])
        self.assertTrue(row["end_known"])
        self.assertIsNone(row["asset_id"])
        self.assertAlmostEqual(row["observed_energy_kwh"], 1.5)
        self.assertAlmostEqual(row["average_power_kw"], 3)
        self.assertAlmostEqual(row["peak_power_kw"], 4)
        self.assertAlmostEqual(row["estimated_cost"], 0.42)
        self.assertEqual(row["estimated_cost_basis"], "spot")
        duplicate = mod._observed_session_rows(
            {"sensor.power": states}, bindings, ["drive"], first,
            NOW, NOW, [self._receipt(start, NOW)], {}, quotes)
        self.assertEqual(duplicate, [])
        # Partial ownership never discards the rest of a real external run.
        owned_start = start + timedelta(minutes=5)
        owned_end = NOW - timedelta(minutes=5)
        parts = mod._observed_session_rows(
            {"sensor.power": states}, bindings, ["drive"], first, NOW, NOW,
            [self._receipt(owned_start, owned_end)], {}, quotes)
        self.assertEqual(len(parts), 2)
        self.assertEqual(parts[0]["ended_at"], owned_start.isoformat())
        self.assertEqual(parts[1]["started_at"], owned_end.isoformat())
        self.assertFalse(any(part["complete_observed_window"] for part in parts))
        self.assertAlmostEqual(sum(part["observed_energy_kwh"] for part in parts), 0.5)
        incomplete = mod._observed_session_rows(
            {"sensor.power": states}, bindings, ["drive"], first,
            NOW, NOW, [], {}, quotes[:1])
        self.assertIsNone(incomplete[0]["estimated_cost"])

    def test_stale_observed_run_does_not_invent_completion(self):
        start = NOW - timedelta(hours=2)
        runs = mod._observed_runs(
            [recorded(start-timedelta(minutes=5), 0), recorded(start, 2000)],
            start-timedelta(minutes=5), NOW, NOW)
        self.assertEqual(len(runs), 1)
        self.assertFalse(runs[0]["end_known"])
        self.assertFalse(runs[0]["ongoing"])
        self.assertEqual(runs[0]["segments"][0][1], start+mod.MAX_OBSERVATION_AGE)

    def test_cumulative_meter_delta_requires_monotonic_qualified_boundaries(self):
        start = NOW - timedelta(minutes=15)
        power = [recorded(start, 2000), recorded(NOW, 0)]
        meter = [recorded(start, 10, "kWh"), recorded(NOW, 10.5, "kWh")]
        self.assertAlmostEqual(mod._meter_delta(
            meter, power, start, NOW, NOW, False)["meter_energy_kwh"], 0.5)
        reset = [meter[0], recorded(NOW, 0.5, "kWh")]
        self.assertIsNone(mod._meter_delta(reset, power, start, NOW, NOW, False))

    def test_conflicting_duplicate_power_is_unknown_across_all_projections(self):
        start = NOW-timedelta(minutes=15)
        states = [recorded(start, 1000), recorded(start, 2000), recorded(start, 1000)]
        self.assertIsNone(actual_quarters(states, start, NOW, NOW)[0]["actual_energy_kwh"])
        self.assertIsNone(mod._covered_power_segments(states, start, NOW))
        self.assertEqual(mod._observed_runs(states, start, NOW, NOW), [])
        self.assertEqual(mod._power_spans(states, start, NOW), [(start, NOW, None)])
        # Identical repeated observations do not change the physical value.
        states = [recorded(start, 1000), recorded(start, 1000)]
        self.assertEqual(actual_quarters(states, start, NOW, NOW)[0]["actual_energy_kwh"], 0.25)

    def test_quarter_history_excludes_partial_first_second(self):
        first = NOW-timedelta(minutes=15)+timedelta(microseconds=1)
        self.assertEqual(actual_quarters([recorded(first, 1000)], first, NOW, NOW), [])

    def test_real_meter_integrates_recorded_power_changes(self):
        start = NOW - timedelta(minutes=15)
        row = actual_quarters([
            recorded(start, 2000),
            recorded(start + timedelta(minutes=10), 1000),
        ], start, NOW, NOW)[0]
        self.assertEqual(row["quality"], "measured_power_integral")
        self.assertAlmostEqual(row["actual_energy_kwh"], 25 / 60, places=6)
        self.assertAlmostEqual(row["actual_power_kw"], 25 / 15, places=6)

    def test_measured_zero_is_distinct_from_unknown(self):
        start = NOW - timedelta(minutes=15)
        row = actual_quarters([recorded(start, 0)], start, NOW, NOW)[0]
        self.assertEqual(row["quality"], "measured_power_integral")
        self.assertEqual(row["actual_energy_kwh"], 0)

    def test_missing_prefix_and_stale_measurements_do_not_invent_energy(self):
        start = NOW - timedelta(minutes=15)
        row = actual_quarters(
            [recorded(start + timedelta(minutes=5), 1500)],
            start, NOW, NOW,
        )[0]
        self.assertEqual(row["quality"], "unknown")
        self.assertIsNone(row["actual_energy_kwh"])
        start = NOW - timedelta(hours=1)
        items = actual_quarters([recorded(start, 1000)], start, NOW, NOW)
        self.assertEqual(items[0]["quality"], "measured_power_integral")
        self.assertIsNone(items[2]["actual_power_kw"])

    def test_unavailable_sensor_event_breaks_historical_coverage(self):
        start = NOW - timedelta(minutes=15)
        # The meter goes unavailable five minutes into the same quarter.
        # We must not forward-fill the last known positive reading.
        samples = [
            recorded(start, 2000),
            recorded(start + timedelta(minutes=5), "unavailable"),
        ]
        actual = actual_quarters(samples, start, NOW, NOW)[0]
        self.assertEqual(actual["quality"], "unknown")
        self.assertIsNone(actual["actual_energy_kwh"])

    def test_invalid_numeric_history_breaks_power_and_meter_coverage(self):
        first = NOW-timedelta(minutes=15)
        mid = first+timedelta(minutes=5)
        for invalid in (False, True, [], {}, "nan", "inf"):
            with self.subTest(invalid=invalid):
                samples = [recorded(first, 2000), recorded(mid, invalid)]
                self.assertIsNone(actual_quarters(samples, first, NOW, NOW)[0]["actual_energy_kwh"])
                energy = mod._energy_samples([
                    recorded(first, "5", "kWh"), recorded(mid, invalid, "kWh"),
                    recorded(NOW, "6", "kWh"),
                ])
                self.assertEqual(energy, [(first, 5), (mid, None), (NOW, 6)])
        self.assertEqual(mod._sample(recorded(first, "0")), (first, 0))
        self.assertEqual(mod._energy_samples([recorded(first, "0", "Wh")]), [(first, 0)])

    def test_invalid_unit_and_future_never_claim_actual_power(self):
        start = NOW - timedelta(minutes=15)
        items = actual_quarters(
            [recorded(start, 8, "A")],
            start, NOW + timedelta(minutes=15), NOW,
        )
        self.assertEqual(len(items), 1)
        self.assertIsNone(items[0]["actual_energy_kwh"])

    @staticmethod
    def _receipt(start, end):
        return {
            "charger_id": "drive", "asset_id": "old_car",
            "started_at": start.isoformat(),
            "ended_at": end.isoformat(),
            "physical_stop_confirmed": True,
            "energy_quality": "measured",
            "actual_energy_kwh": 1.5,
        }

    @staticmethod
    def _price(start, end, price, *, currency="EUR", basis="effective"):
        return SimpleNamespace(
            start=start, end=end, effective_price_per_kwh=price,
            currency=currency, basis=basis,
        )

    def _variable_cost(self, samples, receipt, prices, now):
        # Exercise the production projection and its compatibility view,
        # rather than a second independent raw-power valuation implementation.
        first = datetime.fromisoformat(receipt["started_at"])
        end = datetime.fromisoformat(receipt["ended_at"])
        uid = receipt["charger_id"]
        metrics = mod._receipt_view_metrics(
            {"sensor.power": samples}, {uid: [{"start": None, "entity": "sensor.power"}]},
            [uid], first, end, now, [receipt], {}, prices, None,
        )
        return mod._estimated_session_variable_cost(
            receipt, metrics.get((uid, receipt["started_at"], receipt["ended_at"]), {}),
            prices, now,
        )

    def test_two_effective_tariff_intervals_use_actual_metered_power_timeline(self):
        start = NOW - timedelta(minutes=30)
        middle = start + timedelta(minutes=15)
        prices = [self._price(start, middle, 0.20),
                  self._price(middle, NOW, 0.32)]
        samples = [recorded(start, 2000), recorded(middle, 4000)]
        outcome = self._variable_cost(
            samples, self._receipt(start, NOW), prices, NOW
        )
        self.assertIsNotNone(outcome)
        # 0.5 kWh @ 0.20 plus 1.0 kWh @ 0.32: never average session
        # kWh uniformly across two different tariffs.
        self.assertAlmostEqual(outcome["estimated_variable_cost"], 0.42)
        self.assertAlmostEqual(outcome["estimated_variable_cost_energy_kwh"], 1.5)
        self.assertEqual(outcome["estimated_variable_cost_currency"], "EUR")
        self.assertEqual(outcome["estimated_variable_cost_quality"],
                         "observed_power_integral_effective_tariff")
        self.assertEqual(outcome["estimated_variable_cost_basis"],
                         "indicative_variable_energy_only")

    def test_partial_boundary_uses_actual_power_not_prorated_meter_total(self):
        start = NOW - timedelta(minutes=30)
        middle = start + timedelta(minutes=7, seconds=30)
        outcome = self._variable_cost(
            [recorded(start, 2000)],
            self._receipt(start, NOW),
            [self._price(start, middle, 0.2),
             self._price(middle, NOW, 0.4)],
            NOW,
        )
        self.assertAlmostEqual(outcome["estimated_variable_cost"], 0.35)
        self.assertAlmostEqual(outcome["estimated_variable_cost_energy_kwh"], 1.0)
        self.assertEqual(outcome["estimated_variable_cost_basis"],
                         "indicative_variable_energy_only")

    def test_native_variable_cost_fails_closed_for_missing_or_ambiguous_evidence(self):
        start = NOW - timedelta(minutes=30)
        middle = start + timedelta(minutes=15)
        good = [self._price(start, middle, 0.1),
                self._price(middle, NOW, 0.2)]
        samples = [recorded(start, 2000), recorded(middle, 1000)]
        receipt = self._receipt(start, NOW)
        cases = (
            (samples, receipt, [good[0]], "missing final tariff"),
            (samples, receipt, [good[0],
                self._price(middle + timedelta(seconds=1), NOW, 0.2)],
                "one second of missing price"),
            (samples, receipt, [good[0],
                self._price(middle - timedelta(seconds=1), NOW, 0.2)],
                "overlapping prices"),
            (samples, receipt, [good[0],
                self._price(middle, NOW, 0.2, currency="USD")],
                "mixed currency"),
            (samples, receipt, [good[0],
                self._price(middle, NOW, 0.2, basis="spot")],
                "spot quote cannot be billed"),
            ([recorded(start + timedelta(minutes=5), 2000)], receipt,
             good, "missing beginning power"),
            ([recorded(start, 2000), recorded(middle, "unavailable")],
             receipt, good, "provider became unavailable"),
            ([recorded(start, 2000), recorded(middle, -1000)],
             receipt, good, "unphysical negative power"),
            ([recorded(start - timedelta(minutes=40), 2000)],
             receipt, good, "stale physical measurement"),
            ([recorded(start, 2000), recorded(start, 4000)],
             receipt, good, "ambiguous native sample order"),
            (samples, {**receipt, "physical_stop_confirmed": False},
             good, "unconfirmed physical stop"),
            (samples, {**receipt, "energy_quality": "unknown"},
             good, "no independent energy receipt"),
            (samples, {**receipt, "actual_energy_kwh": None},
             good, "no measured delivered kWh"),
        )
        for readings, session, rates, label in cases:
            with self.subTest(label=label):
                self.assertIsNone(self._variable_cost(
                    readings, session, rates, NOW
                ), label)

    def test_negative_effective_tariff_is_preserved_not_rounded_to_zero(self):
        start = NOW - timedelta(minutes=15)
        result = self._variable_cost(
            [recorded(start, 2000)],
            self._receipt(start, NOW),
            [self._price(start, NOW, -0.2)],
            NOW,
        )
        self.assertAlmostEqual(result["estimated_variable_cost"], -0.1)

    def test_fall_dst_real_25_hour_utc_intervals_are_not_flattened(self):
        zone = ZoneInfo("Europe/Brussels")
        start = datetime(2026, 10, 24, 22, tzinfo=timezone.utc)
        end = start + timedelta(hours=25)
        steps = [recorded(start + timedelta(minutes=15*i), 1000)
                 for i in range(100)]
        prices = [self._price(
            (start + timedelta(hours=i)).astimezone(zone),
            (start + timedelta(hours=i+1)).astimezone(zone), 0.1
        ) for i in range(25)]
        outcome = self._variable_cost(
            steps, self._receipt(start, end), prices, end,
        )
        self.assertIsNotNone(outcome)
        self.assertAlmostEqual(outcome["estimated_variable_cost"], 2.5)
        self.assertAlmostEqual(outcome["estimated_variable_cost_energy_kwh"], 25)

    def test_dense_history_scale_reconciles_all_owners_and_sessions(self):
        from time import perf_counter
        from unittest.mock import patch

        first = NOW-timedelta(hours=4)
        quotes = [self._price(first+timedelta(minutes=15*i),
                  first+timedelta(minutes=15*(i+1)), 0.25) for i in range(16)]
        for count in (1, 4, 10):
            cfg = {"chargers": [], "assets": []}
            bindings, history, receipts = {}, {}, []
            for i in range(count):
                uid, asset, entity = f"drive_{i}", f"car_{i}", f"sensor.power_{i}"
                cfg["chargers"].append({"id": uid})
                cfg["assets"].append({"id": asset})
                bindings[uid] = [{"start": None, "entity": entity}]
                history[entity] = mod._RecorderSamples([
                    recorded(first+timedelta(seconds=5*j), 2000 if j % 720 < 360 else 0)
                    for j in range(2881)
                ])
                receipts.extend({"charger_id": uid, "asset_id": asset,
                    "started_at": (first+timedelta(hours=h)).isoformat(),
                    "ended_at": (first+timedelta(hours=h, minutes=30)).isoformat(),
                    "physical_stop_confirmed": True} for h in range(4))
            started = perf_counter()
            with patch.object(mod, "_sample", wraps=mod._sample) as normalized:
                actual = mod.reconciled_quarter_history(
                    history, bindings, {}, list(bindings), receipts, None, first, NOW, NOW)
                partition = mod.session_day_partition(
                    history, bindings, cfg, first, NOW, quotes, receipts, {}, [], {})
                # Exactly once per physical sample across both projections.
                self.assertEqual(normalized.call_count, count*2881)
            site = partition["groups"]["controller"]["site"]["today"]
            self.assertEqual(len(actual), count*16)
            self.assertTrue(all(row["quality"] == "measured_power_integral" for row in actual))
            self.assertAlmostEqual(sum(row["actual_energy_kwh"] for row in actual), count*4)
            self.assertAlmostEqual(site["observed_energy_kwh"], count*4)
            self.assertAlmostEqual(site["covered_cost"], count)
            self.assertAlmostEqual(partition["session_reconciliation"]["controller"]["site"]["energy_kwh"], 0)
            self.assertAlmostEqual(partition["session_reconciliation"]["controller"]["site"]["covered_cost"], 0)
            print("MC_HISTORY_SCALE", count, "samples", count*2881,
                  "projection_ms", round((perf_counter()-started)*1000, 2), flush=True)

    def test_indexed_run_window_preserves_boundary_zero_and_unknown(self):
        first = NOW-timedelta(hours=4)
        data = [recorded(first+timedelta(seconds=5*i), 0) for i in range(1440)]
        begin = first+timedelta(hours=2)
        data += [recorded(begin, 2000), recorded(begin+timedelta(minutes=15), 0)]
        end = begin+timedelta(minutes=15)
        indexed = mod._RecorderSamples(data)
        rows = mod._observed_runs(indexed, begin, end, NOW)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["start_known"])
        self.assertTrue(rows[0]["end_known"])
        self.assertEqual(rows[0]["segments"], [(begin, end, 2.0)])
        self.assertFalse(mod._observed_runs(indexed, begin+timedelta(minutes=1), end, NOW)[0]["start_known"])

    def test_dst_days_are_92_and_100_real_utc_quarters(self):
        zone = ZoneInfo("Europe/Brussels")
        for (y, m, d), count in (
            ((2026, 3, 29), 92), ((2026, 10, 25), 100)
        ):
            start = datetime(y, m, d, tzinfo=zone).astimezone(timezone.utc)
            end = (
                datetime(y, m, d, tzinfo=zone) + timedelta(days=1)
            ).astimezone(timezone.utc)
            rows = actual_quarters((), start, end, end)
            self.assertEqual(len(rows), count)
            self.assertTrue(all(x["actual_energy_kwh"] is None for x in rows))


if __name__ == "__main__":
    unittest.main()
