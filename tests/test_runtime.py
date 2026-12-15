"""Runtime observation and plan behavior with injected native HA states."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "robotix_multicharge"
ROOT = "multicharge_runtime_test"
package = type(sys)(ROOT)
package.__path__ = [str(PKG)]
sys.modules[ROOT] = package
for name in ("domain", "contracts", "configuration", "planner",
             "source_evidence", "runtime", "const", "diagnostics"):
    spec = importlib.util.spec_from_file_location(f"{ROOT}.{name}", PKG / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

from multicharge_runtime_test.configuration import default_configuration, validate_configuration  # noqa: E402 - imported after isolated pure-module bootstrap
from multicharge_runtime_test.runtime import MultiChargeRuntime as _ProductionRuntime  # noqa: E402


MultiChargeRuntime = _ProductionRuntime

NOW = datetime(2026, 11, 22, 12, tzinfo=timezone.utc)


def state(value, unit=None):
    return SimpleNamespace(
        state=value,
        attributes={"unit_of_measurement": unit} if unit else {},
        last_updated=NOW,
        last_changed=NOW,
    )


def sample():
    cfg = default_configuration()
    cfg["controller"].update(max_power_kw=4, mode="Ready By")
    cfg["assets"] = [{
        "id": "car", "name": "Car", "soc_entity": "sensor.soc",
        "target_soc": 80, "capacity_kwh": 20, "charge_efficiency": 1,
        "ready_by": (NOW + timedelta(hours=2)).isoformat(),
    }]
    cfg["chargers"] = [{
        "id": "drive", "name": "Drive", "kind": "on_off", "rated_power_kw": 4,
        "asset": "car", "connected_entity": "binary_sensor.cable",
        "power_entity": "sensor.power", "control_owner": "multicharge",
        "control_entity": "switch.drive",
    }]
    return validate_configuration(cfg)


class RuntimeTests(unittest.TestCase):
    def test_native_plan_status_omits_unused_history_and_keeps_default_summary(self):
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get={}.get)), sample())
        rt.refresh(NOW)
        full = rt.summary()
        self.assertIn("completed_sessions", full)
        self.assertIn("accepted_slots", full)
        capabilities = rt.projected_capabilities()
        with patch.object(rt.executor, "completed_sessions", side_effect=AssertionError("unused history")), \
                patch.object(rt.executor, "session_snapshot", side_effect=AssertionError("unused sessions")), \
                patch.object(rt.executor, "accepted_slots", side_effect=AssertionError("unused receipts")), \
                patch.object(rt, "projected_capabilities", return_value=capabilities), \
                patch.object(rt, "live_state", side_effect=AssertionError("unused live summary")):
            brief = rt.summary(include_details=False)
        self.assertEqual(brief, {key: value for key, value in full.items()
                                if key not in ("live", "active_sessions", "completed_sessions", "accepted_slots")})

    def test_notification_reuses_revision_and_clears_failed_projection(self):
        from multicharge_runtime_test import runtime as module
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get={}.get)), sample())
        rt.refresh(NOW)
        revisions = []
        rt.subscribe(lambda: revisions.extend([rt.projected_configuration_revision(),
                                                rt.projected_configuration_revision()]))
        with patch.object(module, "configuration_revision", wraps=module.configuration_revision) as revision:
            rt.notify()
            self.assertEqual(revision.call_count, 1)
        self.assertEqual(len(revisions), 2)
        self.assertEqual(revisions[0], revisions[1])
        rt.configuration["controller"]["name"] = "Changed"
        self.assertNotEqual(rt.projected_configuration_revision(), revisions[0])
        with patch.object(rt, "charger_states", side_effect=RuntimeError("projection failed")):
            with self.assertRaises(RuntimeError):
                rt.notify()
        self.assertIsNone(rt._notification_capabilities)
        self.assertIsNone(rt._notification_live)
        self.assertIsNone(rt._notification_charger_states)

    def test_configuration_only_notifications_preserve_live_and_timezone_updates(self):
        hass = SimpleNamespace(states=SimpleNamespace(get={}.get),
                               config=SimpleNamespace(time_zone="UTC"))
        rt = MultiChargeRuntime(hass, sample())
        rt.refresh(NOW)
        static, live = [], []
        remove_static = rt.subscribe(lambda: static.append(rt.projected_configuration_revision()),
                                     configuration_only=True)
        remove_live = rt.subscribe(lambda: live.append(True))
        rt.notify()
        rt.notify()
        self.assertEqual(len(static), 1)
        self.assertEqual(len(live), 2)
        rt.configuration["controller"]["name"] = "Changed"
        rt.notify()
        self.assertEqual(len(static), 2)
        self.assertNotEqual(static[0], static[1])
        hass.config.time_zone = "Europe/Brussels"
        rt.notify()
        self.assertEqual(len(static), 3)
        self.assertEqual(static[1], static[2])
        remove_static()
        rt.configuration["controller"]["name"] = "Changed again"
        rt.notify()
        self.assertEqual(len(static), 3)
        self.assertEqual(len(live), 5)
        remove_live()
        self.assertEqual(rt._listeners, set())

    def test_native_session_projection_is_shared_only_inside_notification(self):
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get={}.get)), sample())
        rt.refresh(NOW)
        seen = []
        def read_sessions():
            seen.append(rt.projected_sessions())
            seen.append(rt.projected_sessions(charger_id="unknown"))
        rt.subscribe(read_sessions)
        with patch.object(rt.executor, "session_snapshot", wraps=rt.executor.session_snapshot) as snapshot:
            rt.notify()
            self.assertEqual(snapshot.call_count, 1)
            self.assertEqual(seen, [{}, {}])
            self.assertIsNone(rt._notification_sessions)
            rt.projected_sessions(charger_id="unknown")
            self.assertEqual(snapshot.call_count, 2)
            with patch.object(rt, "charger_states", side_effect=RuntimeError("projection failed")):
                with self.assertRaises(RuntimeError):
                    rt.notify()
            self.assertIsNone(rt._notification_sessions)
            self.assertIsNone(rt._notification_configuration_identity)

    def test_history_identity_uses_only_qualified_session_ownership(self):
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get={}.get)), sample())
        executor = rt.executor
        executor._sessions.update({
            "drive": {"started_at": NOW, "asset_id": "car", "actual_energy_kwh": 0.5},
            "other": {"started_at": NOW, "asset_id": None},
        })
        executor._control_gaps["other"] = NOW
        expected = tuple(sorted((uid, row.get("started_at"), row.get("asset_id"))
                                for uid, row in executor.session_snapshot().items()))
        self.assertEqual(expected, (("drive", NOW.isoformat(), "car"),))
        with patch.object(executor, "session_snapshot", side_effect=AssertionError("unused full session projection")):
            before = rt._current_session_cost_identity()
            self.assertEqual(before[2], expected)
            executor._sessions["drive"]["actual_energy_kwh"] = 1.0
            self.assertEqual(rt._current_session_cost_identity(), before)
            executor._control_gaps["drive"] = NOW
            self.assertEqual(rt._current_session_cost_identity()[2], ())
            executor._control_gaps.pop("drive")
            executor.session_history_revision += 1
            self.assertNotEqual(rt._current_session_cost_identity(), before)

    def test_exact_binding_receipt_never_relabels_an_existing_plan(self):
        from multicharge_runtime_test.configuration import configuration_revision

        cfg = sample()
        cfg["controller"]["binding_entity"] = "sensor.capacity"
        cfg = validate_configuration(cfg)
        provider = state("ready")
        provider.attributes.update({
            "kind": "binding_power_envelope", "authority": "binding",
            "provider_id": "site-energy", "revision": "A",
            "controller_id": cfg["controller"]["id"],
            "configuration_revision": configuration_revision(cfg),
            "issued_at": NOW.isoformat(),
            "valid_until": (NOW + timedelta(hours=2)).isoformat(),
            "intervals": [{"start": NOW.isoformat(),
                           "end": (NOW + timedelta(hours=2)).isoformat(),
                           "max_charging_kw": 2.0}],
        })
        states = {"sensor.capacity": provider}
        runtime = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=states.get)), cfg)
        runtime.refresh(NOW)
        first = runtime.binding_receipt(NOW)
        self.assertEqual(first["status"], "applied")
        self.assertEqual(first["provider_revision"], "A")
        self.assertTrue(first["scope"]["attested"])
        self.assertEqual(first["plan_revision"], runtime.assessment.plan.revision)
        snapshot = runtime._plan_binding
        provider.attributes["revision"] = "B"
        changed = runtime.binding_receipt(NOW)
        self.assertEqual((changed["status"], changed["provider_revision"]), ("changed", "A"))
        runtime.refresh(NOW)
        second = runtime.binding_receipt(NOW)
        self.assertEqual((second["status"], second["provider_revision"]), ("applied", "B"))
        self.assertNotEqual(second["plan_revision"], first["plan_revision"])
        old = runtime.binding_receipt(NOW, snapshot=snapshot)
        self.assertEqual((old["status"], old["provider_revision"]), ("changed", "A"))
        provider.attributes["intervals"][0]["max_charging_kw"] = 1.0
        self.assertEqual(runtime.binding_receipt(NOW)["status"], "changed")
        runtime.refresh(NOW)
        self.assertEqual(runtime.binding_receipt(NOW)["intervals"][0]["max_charging_kw"], 1.0)
        self.assertEqual(runtime.binding_receipt(NOW + timedelta(minutes=3))["status"], "stale_plan")
        self.assertEqual(runtime.binding_receipt(NOW + timedelta(hours=2))["status"], "expired")
        provider.attributes["controller_id"] = "other"
        self.assertEqual(runtime.binding_receipt(NOW)["status"], "invalid")
        runtime.refresh(NOW)
        invalid = runtime.binding_receipt(NOW)
        self.assertEqual(invalid["reason"], "ENVELOPE_SCOPE_MISMATCH")
        self.assertIsNone(invalid["provider_revision"])
        provider.attributes["controller_id"] = cfg["controller"]["id"]
        provider.attributes["configuration_revision"] = "old-config"
        self.assertEqual(runtime.binding_receipt(NOW)["reason"], "ENVELOPE_SCOPE_MISMATCH")
        del provider.attributes["controller_id"]
        del provider.attributes["configuration_revision"]
        runtime.refresh(NOW)
        self.assertFalse(runtime.binding_receipt(NOW)["scope"]["attested"])
        self.assertEqual(runtime.binding_receipt(NOW)["status"], "applied")
        states.pop("sensor.capacity")
        self.assertEqual(runtime.binding_receipt(NOW)["status"], "missing")
        runtime.configuration["controller"].pop("binding_entity")
        self.assertEqual(runtime.binding_receipt(NOW)["status"], "changed")
        runtime.refresh(NOW)
        self.assertEqual(runtime.binding_receipt(NOW)["status"], "not_required")
        restarted = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=states.get)), cfg)
        self.assertNotEqual(restarted.binding_receipt(NOW)["status"], "applied")

    def test_native_action_cache_respects_current_registry_identity_and_explicit_source_loss(self):
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.contracts import PriceSlot

        at = datetime.now(timezone.utc)
        cfg = sample()
        cfg["controller"]["price_entity"] = "sensor.market"
        sensor = state("0.12", "EUR/kWh")
        sensor.last_updated = at
        services = SimpleNamespace(has_service=lambda *_: True)
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(
            get={"sensor.market": sensor}.get), services=services), cfg)
        selected = ("entry", "BE", "EUR")
        prices = (PriceSlot(at-timedelta(minutes=1), at+timedelta(hours=1),
                            -0.02, "EUR", basis="spot"),)
        rt.nordpool_prices = ("sensor.market", selected, prices, "OK", at)
        with patch.object(module, "native_nordpool_selection", return_value=(selected, "OK")) as selection:
            self.assertEqual(rt.qualified_tariff(at)[:2], (prices, "OK"))
            sensor.state = "unavailable"
            self.assertEqual(rt.qualified_tariff(at)[:2], ((), "SOURCE_UNAVAILABLE"))
            sensor.state = "0.12"
            sensor.attributes["raw_today"] = [{"start": at.isoformat(),
                "end": (at+timedelta(hours=1)).isoformat(), "value": False}]
            self.assertEqual(rt.qualified_tariff(at)[:2], ((), "INTERVAL_PAYLOAD_INVALID"))
            del sensor.attributes["raw_today"]
            sensor.attributes["snapshot_stale"] = True
            self.assertEqual(rt.qualified_tariff(at)[:2], ((), "INTERVAL_SOURCE_STALE"))
            del sensor.attributes["snapshot_stale"]
            for altered in (("other", "BE", "EUR"), ("entry", "NL", "EUR"),
                            ("entry", "BE", "SEK")):
                selection.return_value = (altered, "OK")
                self.assertEqual(rt.qualified_tariff(at)[:2], ((), "NORDPOOL_SELECTION_CHANGED"))
            selection.return_value = (None, None)
            self.assertEqual(rt.qualified_tariff(at)[:2], ((), "NORDPOOL_SELECTION_CHANGED"))
            selection.return_value = (selected, "OK")
            services.has_service = lambda *_: False
            self.assertEqual(rt.qualified_tariff(at)[:2], ((), "NORDPOOL_ACTION_UNAVAILABLE"))
            services.has_service = lambda *_: True
            for stamp in (at-timedelta(minutes=46), at+timedelta(hours=1)):
                rt.nordpool_prices = ("sensor.market", selected, prices, "OK", stamp)
                self.assertEqual(rt.qualified_tariff(at)[:2], ((), "NORDPOOL_FORECAST_EXPIRED"))
            rt.nordpool_prices = ("sensor.market", selected, prices, "OK", at)
            self.assertEqual(rt.qualified_tariff(at)[:2], (prices, "OK"))

    def test_only_unaliased_display_meter_updates_can_skip_planning(self):
        from multicharge_runtime_test.runtime import display_only_power_sources
        cfg = sample()
        cfg["controller"].update(home_power_entity="sensor.house", solar_power_entity="sensor.pv")
        states = {"sensor.soc": state("65", "%"), "sensor.power": state("0", "W"),
                  "binary_sensor.cable": state("on"), "sensor.house": state("100", "W"),
                  "sensor.pv": state("500", "W")}
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=states.get)), cfg)
        rt.refresh(NOW)
        original = rt.assessment
        self.assertEqual(display_only_power_sources(cfg), {"sensor.house", "sensor.pv"})
        notifications = []
        rt.subscribe(lambda: notifications.append(True))
        states["sensor.pv"].state = "900"
        rt.refresh_display_power(NOW)
        self.assertEqual(notifications, [])
        self.assertIs(rt.assessment, original)
        self.assertEqual(rt.observations["sources"]["solar_power"]["value"], 0.9)
        measured = rt.performance_snapshot()
        self.assertEqual(measured["full_refresh"]["count"], 1)
        self.assertEqual(measured["display_refresh"]["count"], 1)
        self.assertGreaterEqual(measured["full_refresh"]["p95_ms"], 0)
        cfg["controller"]["grid_power_entity"] = "sensor.pv"
        self.assertEqual(display_only_power_sources(cfg), {"sensor.house"})
        cfg["chargers"][0]["power_entity"] = "sensor.house"
        self.assertFalse(display_only_power_sources(cfg))
        rt.refresh(NOW)
        self.assertEqual(notifications, [True])

    def test_unselected_solar_meters_update_without_replanning(self):
        from multicharge_runtime_test.runtime import display_only_power_sources
        cfg = sample()
        ctl = cfg["controller"]
        ctl.update(solar_source_kind="direct_surplus",
                   grid_power_direction="import_positive",
                   grid_power_entity="sensor.grid",
                   solar_surplus_entity="sensor.surplus")
        states = {"sensor.soc": state("65", "%"), "sensor.power": state("0", "W"),
                  "binary_sensor.cable": state("on"), "sensor.grid": state("0", "W"),
                  "sensor.surplus": state("500", "W")}
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=states.get)), cfg)
        rt.refresh(NOW)
        original = rt.assessment
        self.assertEqual(display_only_power_sources(cfg), {"sensor.grid"})
        for value in (500, -1200, 1000):
            states["sensor.grid"].state = str(value)
            rt.refresh_display_power(NOW)
            self.assertIs(rt.assessment, original)
            self.assertEqual(rt.observations["sources"]["grid_power"]["value"], value / 1000)
        self.assertEqual(rt.performance_snapshot()["full_refresh"]["count"], 1)
        self.assertEqual(rt.performance_snapshot()["display_refresh"]["count"], 3)
        ctl["solar_source_kind"] = "grid_export"
        self.assertEqual(display_only_power_sources(cfg), {"sensor.surplus"})
        ctl["solar_source_kind"] = "none"
        self.assertEqual(display_only_power_sources(cfg), {"sensor.grid", "sensor.surplus"})
        cfg["chargers"][0]["power_entity"] = "sensor.grid"
        self.assertEqual(display_only_power_sources(cfg), {"sensor.surplus"})

    def test_assigned_vehicle_plans_on_fresh_connection_without_extra_confirmation(self):
        config = sample()
        observations = {"sensor.soc": state("65", "%"),
                        "sensor.power": state("0", "W"),
                        "binary_sensor.cable": state("on")}
        rt = _ProductionRuntime(SimpleNamespace(states=SimpleNamespace(get=observations.get)), config)
        rt.refresh(NOW)
        self.assertTrue(rt.assessment.plan.slots)
        self.assertFalse(rt.goal_assessments["drive"]["conditional"])
        observations["binary_sensor.cable"].state = "off"
        rt.refresh(NOW)
        self.assertFalse(rt.assessment.plan.slots)
        observations["binary_sensor.cable"].state = "on"
        observations["binary_sensor.cable"].last_changed = NOW + timedelta(seconds=2)
        rt.refresh(NOW + timedelta(seconds=3))
        self.assertTrue(rt.assessment.plan.slots)
        restarted = _ProductionRuntime(SimpleNamespace(states=SimpleNamespace(get=observations.get)), config)
        restarted.refresh(NOW + timedelta(seconds=3))
        self.assertTrue(restarted.assessment.plan.slots)

    def test_resident_status_is_derived_from_backend_evidence(self):
        cfg = sample()
        cfg["controller"]["mode"] = "Automatic"
        # The live projection checks the same current connection epoch as the
        # executor. Use actual current native source timestamps in this test.
        at = datetime.now(timezone.utc)
        cfg["assets"][0]["ready_by"] = (at + timedelta(hours=2)).isoformat()
        data = {"sensor.soc": state("80", "%"), "sensor.power": state("0", "W"),
                "binary_sensor.cable": state("on"), "switch.drive": state("off")}
        for source in data.values():
            source.last_updated = source.last_changed = at
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg)
        rt.refresh(at)
        row = rt.charger_states()["drive"]
        self.assertEqual(row["asset_operational_status"]["status"], "ready")
        self.assertEqual(row["asset_operational_status"]["reason"], "TARGET_MET")
        # A reached SoC never proves current idle power or connection.
        data["sensor.power"].last_updated = at - timedelta(hours=1)
        rt.refresh(at)
        self.assertEqual(rt.charger_states()["drive"]["asset_operational_status"]["status"],
                         "problem")
        data["sensor.power"].last_updated = at
        rt.refresh(at)
        self.assertEqual(rt.charger_states()["drive"]["asset_operational_status"]["status"],
                         "ready")
        data["sensor.soc"].last_updated = at - timedelta(hours=3)
        rt.refresh(at)
        row = rt.charger_states()["drive"]
        self.assertNotEqual(row["asset_operational_status"]["status"], "problem")
        self.assertNotEqual(row["operational_status"]["status"], "problem")
        soc = rt.observations["assets"]["car"]["soc"]
        self.assertEqual(soc.quality, "stale")
        self.assertIsNone(soc.value)
        self.assertEqual(soc.last_value, 80)
        self.assertNotEqual(rt.goal_assessments["drive"]["status"], "target_met")
        data["sensor.soc"].state = "50"
        rt.refresh(at)
        self.assertFalse(rt.assessment.plan.slots)
        self.assertEqual(rt.forecast_assumptions["drive"]["assumption"], "IF_LAST_SOC_CONFIRMED")
        self.assertFalse(rt.forecast_assumptions["drive"]["may_execute"])
        self.assertFalse(rt.forecast_assumptions["drive"]["reserves_capacity"])
        self.assertTrue(rt.forecast_assessment.plan.slots)
        data["sensor.soc"].last_updated = at
        data["sensor.soc"].state = "80"
        rt.refresh(at)
        self.assertEqual(rt.goal_assessments["drive"]["status"], "target_met")
        data.pop("switch.drive")
        rt.refresh(at)
        row = rt.charger_states()["drive"]
        self.assertEqual(row["asset_operational_status"]["status"], "problem")
        self.assertEqual(row["operational_status"]["status"], "problem")

    def test_inactive_adjustable_kw_preview_without_guessed_current(self):
        cfg = sample()
        cfg["controller"]["mode"] = "Automatic"
        cfg["assets"][0].pop("ready_by")
        cfg["chargers"][0].update(kind="variable_current", control_owner="external",
                                  physical_commissioned=False, rated_power_kw=11)
        data = {"sensor.soc": state("65", "%"), "sensor.power": state("0", "W"),
                "binary_sensor.cable": state("on")}
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg)
        rt.refresh(NOW)
        self.assertFalse(rt.assessment.plan.slots)
        self.assertTrue(rt.forecast_assessment.plan.slots)
        self.assertTrue(all(s.current_a is None and s.power_kw <= 4 for s in rt.forecast_assessment.plan.slots))
        cfg["assets"][0].pop("capacity_kwh")
        rt.refresh(NOW)
        self.assertIsNone(rt.forecast_assessment)
        self.assertEqual(rt.forecast_excluded["drive"], "BATTERY_CAPACITY_NOT_CONFIGURED")

    def test_active_confirmed_variable_charger_retains_nonbinding_kw_preview(self):
        cfg = sample()
        cfg["controller"]["mode"] = "Automatic"
        cfg["chargers"][0].update(kind="variable_current", rated_power_kw=3.6)
        data = {"sensor.soc": state("65", "%"), "sensor.power": state("0", "W"),
                "binary_sensor.cable": state("on")}
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg)
        rt.refresh(NOW)
        self.assertEqual(rt.excluded["drive"], "VARIABLE_CURRENT_CAPABILITY_UNVERIFIED")
        self.assertFalse(rt.assessment.plan.slots)
        self.assertTrue(rt.forecast_assessment.plan.slots)
        self.assertEqual(rt.goal_assessments["drive"]["status"], "cannot_assess")
        self.assertIsNone(rt.goal_assessments["drive"]["shortfall_grid_kwh"])
        self.assertFalse(rt.goal_assessments["drive"]["power_capability_verified"])
        self.assertEqual(rt.goal_assessments["drive"]["assumption"], "IF_CAPABILITY_VERIFIED")
        self.assertTrue(all(slot.current_a is None for slot in rt.forecast_assessment.plan.slots))
        cfg["controller"]["phase_limits_a"] = {"L1": 16}
        rt.refresh(NOW)
        self.assertFalse(rt.forecast_assessment.plan.slots)
        self.assertEqual(rt.goal_assessments["drive"]["status"], "cannot_assess")

    def test_assignment_cannot_mask_unverified_power(self):
        cfg = sample()
        cfg["controller"]["mode"] = "Automatic"
        cfg["chargers"][0].update(kind="variable_current", rated_power_kw=3.6)
        data = {"sensor.soc": state("65", "%"), "sensor.power": state("0", "W"),
                "binary_sensor.cable": state("on")}
        rt = _ProductionRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg)
        rt.refresh(NOW)
        goal = rt.goal_assessments["drive"]
        self.assertEqual(rt.excluded["drive"], "VARIABLE_CURRENT_CAPABILITY_UNVERIFIED")
        self.assertTrue(rt.forecast_assessment.plan.slots)
        self.assertFalse(goal["power_capability_verified"])
        self.assertAlmostEqual(goal["minimum_planning_power_kw"], 1.38)
        self.assertTrue(all(s.power_kw == 1.38 for s in rt.forecast_assessment.plan.slots))
        self.assertEqual(goal["status"], "cannot_assess")
        self.assertIsNone(goal["shortfall_grid_kwh"])
        self.assertEqual(goal["reason"], "VARIABLE_CURRENT_CAPABILITY_UNVERIFIED")

    def test_goal_feasibility_uses_full_plan_not_chart_visibility(self):
        cfg = sample()
        cfg["controller"].update(mode="Automatic", max_power_kw=3.6,
                                 show_indicative_forecast=False)
        cfg["assets"][0].update(target_soc=95, capacity_kwh=20, charge_efficiency=0.9,
                               ready_by=(NOW+timedelta(hours=2)).isoformat())
        cfg["chargers"][0].update(control_owner="external", physical_commissioned=False,
                                  rated_power_kw=3.6)
        data = {"sensor.soc": state("88", "%"), "sensor.power": state("0", "W"),
                "binary_sensor.cable": state("on")}
        rt = _ProductionRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg)
        from multicharge_runtime_test import runtime as runtime_module
        with patch.object(runtime_module, "minimum_planning_power",
                          wraps=runtime_module.minimum_planning_power) as minimum:
            rt.refresh(NOW)
        minimum.assert_called_once()
        result = rt.read_plan(NOW, NOW+timedelta(minutes=15))
        self.assertEqual(result["slots"], [])
        self.assertEqual(result["forecast_slots"], [])
        # Visual suppression must never alter the native technical plan.
        technical = rt.read_plan(NOW, NOW+timedelta(hours=2), technical=True)
        self.assertTrue(technical["forecast_slots"])
        self.assertTrue(all(not row["may_execute"] and not row["reserves_capacity"]
                            for row in technical["forecast_slots"]))
        cfg["controller"]["show_indicative_forecast"] = True
        visible = rt.read_plan(NOW, NOW+timedelta(hours=2))
        self.assertEqual(technical["forecast_slots"], visible["forecast_slots"])
        self.assertEqual(technical["goal_assessments"], visible["goal_assessments"])
        cfg["controller"]["show_indicative_forecast"] = False
        goal = result["goal_assessments"]["drive"]
        self.assertEqual(goal["status"], "achievable")
        self.assertTrue(goal["conditional"])
        self.assertAlmostEqual(goal["required_grid_kwh"], 1.4/0.9)
        self.assertEqual(goal["shortfall_grid_kwh"], 0)
        cfg["assets"][0]["ready_by"] = (NOW+timedelta(minutes=15)).isoformat()
        rt.refresh(NOW)
        self.assertEqual(rt.goal_assessments["drive"]["status"], "shortfall")
        self.assertGreater(rt.goal_assessments["drive"]["shortfall_grid_kwh"], 0)
        cfg["assets"][0].pop("capacity_kwh")
        rt.refresh(NOW)
        self.assertEqual(rt.goal_assessments["drive"]["status"], "cannot_assess")
        self.assertEqual(rt.goal_assessments["drive"]["reason"], "BATTERY_CAPACITY_NOT_CONFIGURED")
        data["sensor.soc"] = state("96", "%")
        data["binary_sensor.cable"] = state("off")
        cfg["controller"]["mode"] = "Off"
        rt.refresh(NOW)
        self.assertEqual(rt.goal_assessments["drive"]["status"], "target_met")
        self.assertEqual(rt.goal_assessments["drive"]["required_grid_kwh"], 0)

    def test_goal_exposes_the_applied_opportunistic_cap_not_selected_quote(self):
        cfg = sample()
        cfg["controller"].update(mode="Automatic", current_price_entity="sensor.price")
        cfg["assets"][0].update(maximum_price_per_kwh=0.35, price_currency="EUR",
                               opportunistic_kind="type2", opportunistic_level_pct=90)
        data = {"sensor.soc": state("65", "%"), "sensor.power": state("0", "W"),
                "binary_sensor.cable": state("on"), "sensor.price": state("0.18", "EUR/kWh")}
        midnight = NOW.replace(hour=0, minute=0)
        data["sensor.price"].attributes.update(prices_today=[
            {"time": (midnight + timedelta(minutes=15*i)).isoformat(),
             "price": 0.18 if i == 48 else 0.30 if i == 55 else 0.50}
            for i in range(96)
        ], prices_tomorrow=[
            {"time": (midnight + timedelta(days=1, minutes=15*i)).isoformat(), "price": 0.50}
            for i in range(96)
        ])
        rt = _ProductionRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get),
                                config=SimpleNamespace(time_zone="UTC")), cfg)
        rt.refresh(NOW)
        goal = rt.read_plan(NOW, NOW + timedelta(hours=2))["goal_assessments"]["drive"]
        self.assertEqual(goal["reason"], "PRICE_LIMIT_BLOCKED")
        self.assertAlmostEqual(goal["configured_price_cap"], 0.35)
        self.assertAlmostEqual(goal["effective_price_cap"], 0.27)
        self.assertEqual(goal["price_currency"], "EUR")
        self.assertEqual(goal["planning_mode"], "Automatic")
        self.assertAlmostEqual(goal["planned_grid_kwh"], 1.0)
        self.assertAlmostEqual(goal["shortfall_grid_kwh"], 2.0)
        data["sensor.price"].state = "unavailable"
        rt.refresh(NOW)
        goal = rt.goal_assessments["drive"]
        self.assertIsNone(goal["effective_price_cap"])
        self.assertEqual(goal["configured_price_cap"], 0.35)

    def test_recreated_runtime_never_plans_or_completes_from_restored_soc(self):
        for value in ("50", "90"):
            with self.subTest(value=value):
                data = {"sensor.soc": state(value, "%"), "sensor.power": state("0", "W"),
                        "binary_sensor.cable": state("on")}
                data["sensor.soc"].attributes["restored"] = True
                data["sensor.soc"].last_reported = NOW
                rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get)), sample())
                rt.refresh(NOW)
                self.assertEqual(rt.observations["assets"]["car"]["soc"].reason, "SOURCE_RESTORED")
                self.assertFalse(rt.assessment.plan.slots)
                self.assertEqual(rt.excluded["drive"], "SOC_SOURCE_UNAVAILABLE")
                self.assertNotEqual(rt.goal_assessments["drive"]["status"], "target_met")
                data["sensor.soc"].attributes.pop("restored")
                rt.refresh(NOW)
                self.assertEqual(rt.observations["assets"]["car"]["soc"].quality, "ok")
                self.assertEqual(rt.goal_assessments["drive"]["status"] == "target_met", value == "90")
                if value == "50":
                    self.assertTrue(rt.assessment.plan.slots)

    def test_field_shaped_daily_goal_with_192_reference_price_quarters(self):
        # Representative test data, not the physical vehicle's battery spec.
        zone = ZoneInfo("Europe/Brussels")
        at = datetime(2026, 11, 24, 20, 45, tzinfo=zone).astimezone(timezone.utc)
        cfg = sample()
        cfg["controller"].update(mode="Automatic", max_power_kw=3.6,
                                 current_price_entity="sensor.price")
        cfg["assets"][0].update(target_soc=95, capacity_kwh=20, charge_efficiency=0.9,
            ready_by=datetime(2026, 11, 24, 6, tzinfo=zone).isoformat(),
            ready_by_repeat="daily")
        cfg["chargers"][0].update(kind="variable_current", control_owner="external",
                                  physical_commissioned=False, rated_power_kw=3.6)
        data = {"sensor.soc": state("88", "%"), "sensor.power": state("0", "W"),
                "binary_sensor.cable": state("on"), "sensor.price": state("0.39", "EUR/kWh")}
        first = datetime(2026, 11, 24, tzinfo=zone).astimezone(timezone.utc)
        for source in data.values():
            source.last_updated = source.last_changed = at
        data["sensor.price"].attributes.update(
            prices_today=[{"time": (first+timedelta(minutes=15*i)).isoformat(), "price": 0.39}
                          for i in range(96)],
            prices_tomorrow=[{"time": (first+timedelta(days=1, minutes=15*i)).isoformat(),
                              "price": 0.05 if 8 <= i < 12 else 0.30}
                             for i in range(96)],
        )
        rt = _ProductionRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get),
                      config=SimpleNamespace(time_zone="Europe/Brussels")), cfg)
        from multicharge_runtime_test import runtime
        with patch.object(runtime, "resolve_asset_ready_by",
                          wraps=runtime.resolve_asset_ready_by) as resolver:
            rt.refresh(at)
        self.assertEqual(resolver.call_count, 1)
        self.assertEqual(rt.goal_assessments["drive"]["deadline"],
                         rt.observations["assets"]["car"]["next_ready_by"])
        self.assertEqual(len(rt.price_slots), 192)
        result = rt.read_plan(first, first+timedelta(days=2))
        self.assertEqual(result["slots"], [])
        self.assertTrue(result["forecast_slots"])
        goal = result["goal_assessments"]["drive"]
        self.assertEqual(goal["status"], "cannot_assess")
        self.assertTrue(goal["conditional"])
        self.assertAlmostEqual(goal["required_grid_kwh"], 1.4/0.9)
        self.assertIsNone(goal["shortfall_grid_kwh"])
        self.assertTrue(all(s["indicative_power_kw"] == 1.38 for s in result["forecast_slots"]))
        self.assertTrue(any(datetime.fromisoformat(s["start"]).astimezone(zone).hour == 2
                            for s in result["forecast_slots"]))
        self.assertLessEqual(datetime.fromisoformat(goal["planned_finish_at"]),
                             datetime.fromisoformat(goal["deadline"]))
        self.assertTrue(goal["timeline_windows"])
        self.assertEqual(goal["timeline_windows"][0]["start"], goal["next_charge_at"])
        self.assertEqual(goal["timeline_windows"][-1]["end"], goal["planned_finish_at"])
        self.assertEqual(rt.read_plan(first, first+timedelta(days=1))["goal_assessments"]["drive"]["timeline_windows"],
                         goal["timeline_windows"])
        self.assertTrue(all(not s["may_execute"] and s["indicative_current_a"] is None
                            for s in result["forecast_slots"]))
        cfg["assets"][0]["capacity_kwh"] = 1000
        rt.refresh(at)
        self.assertEqual(rt.goal_assessments["drive"]["status"], "cannot_assess")
        self.assertIsNone(rt.goal_assessments["drive"]["shortfall_grid_kwh"])
        self.assertGreater(rt.forecast_assessment.shortfall_kwh["drive"], 0)
        self.assertFalse(rt.assessment.plan.slots)

    def test_unresolved_dst_deadline_never_becomes_unrestricted_demand(self):
        zone = ZoneInfo("Europe/Brussels")
        at = datetime(2027, 3, 27, 21, tzinfo=timezone.utc)
        cfg = sample()
        cfg["assets"][0].update(
            ready_by=datetime(2027, 3, 27, 2, 30, tzinfo=zone).isoformat(),
            ready_by_repeat="daily",
        )
        data = {"sensor.soc": state("65", "%"), "sensor.power": state("0", "W"),
                "binary_sensor.cable": state("on")}
        for source in data.values():
            source.last_updated = source.last_changed = at
        rt = MultiChargeRuntime(SimpleNamespace(
            states=SimpleNamespace(get=data.get),
            config=SimpleNamespace(time_zone="Europe/Brussels")), cfg)
        rt.refresh(at)
        observed = rt.observations["assets"]["car"]
        self.assertIsNone(observed["next_ready_by"])
        self.assertEqual(observed["deadline_quality"], "DEADLINE_DST_UNRESOLVED")
        self.assertEqual(rt.excluded["drive"], observed["deadline_quality"])
        self.assertEqual(rt.forecast_excluded["drive"], observed["deadline_quality"])
        self.assertFalse(rt.assessment.plan.slots)

    def test_prior_session_draw_forecast_matches_goal_energy(self):
        cfg = sample()
        charger = cfg["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.68,
                       voltage_v=230, phase_count=1, min_current_a=6,
                       max_current_a=16, current_step_a=1,
                       current_control_entity="number.charge_limit",
                       current_readback_entity="sensor.amps")
        asset = cfg["assets"][0]
        data = {"sensor.soc": state("65", "%"), "sensor.power": state("0", "W"),
                "binary_sensor.cable": state("off"), "switch.drive": state("off"),
                "sensor.amps": state("0", "A"), "number.charge_limit": state("6", "A")}
        data["number.charge_limit"].attributes.update(min=6, max=16, step=1)
        rt = _ProductionRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg)
        stamp = NOW-timedelta(days=1)
        draw = {"power_kw": 1.1, "setpoint_kw": 3.68, "current_a": 16,
                "soc_min": 64, "soc_max": 66, "observed_at": stamp.isoformat(),
                "sample_count": 4, "basis": "sustained_current_session",
                "binding": rt.executor._draw_binding(rt.executor.effective_charger(charger), asset)}
        snapshot = rt.executor.export_state()
        snapshot["sessions"] = [{"charger_id": "drive", "asset_id": "car",
                                "started_at": (stamp-timedelta(minutes=6)).isoformat(),
                                "ended_at": (stamp+timedelta(minutes=1)).isoformat(),
                                "physical_stop_confirmed": True, "draw_evidence": draw}]
        rt.executor.restore_state(snapshot)
        rt.refresh(NOW)
        result = rt.read_plan(NOW, NOW+timedelta(hours=2))
        self.assertEqual(result["slots"], [])
        self.assertEqual(rt.observations["chargers"]["drive"]["session_draw_estimate"]["basis"],
                         "qualified_prior_session")
        slots = result["forecast_slots"]
        self.assertTrue(slots)
        self.assertTrue(all(s["indicative_power_kw"] <= 1.1 and not s["reserves_capacity"]
                            for s in slots))
        self.assertAlmostEqual(sum(s["indicative_energy_kwh"] for s in slots),
                               result["goal_assessments"]["drive"]["planned_grid_kwh"], places=4)

    def test_stale_solar_last_report_is_display_only(self):
        cfg = sample()
        cfg["controller"].update(solar_power_entity="sensor.pv",
                                 solar_source_kind="direct_surplus",
                                 solar_surplus_entity="sensor.pv")
        pv = state("0", "W")
        pv.last_updated = NOW - timedelta(minutes=5)
        data = {"sensor.pv": pv}
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg)
        rt.refresh(NOW)
        reading = rt.observations["sources"]["solar_power"]
        self.assertEqual(reading["quality"], "stale")
        self.assertIsNone(reading["value"])
        self.assertEqual(reading["last_reported_value"], 0)
        self.assertEqual(rt.native_surplus_power(NOW), (None, "SOURCE_STALE"))

    def test_unchanged_solar_surplus_requires_real_native_report(self):
        cfg = sample()
        cfg["controller"].update(solar_source_kind="direct_surplus",
                                 solar_surplus_entity="sensor.surplus")
        pv = state("1500", "W")
        pv.last_updated = NOW - timedelta(minutes=5)
        pv.last_reported = NOW
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(
            get={"sensor.surplus": pv}.get)), cfg)
        self.assertEqual(rt.native_surplus_power(NOW), (1.5, "OK"))
        pv.last_reported = NOW - timedelta(minutes=3)
        self.assertEqual(rt.native_surplus_power(NOW), (None, "SOURCE_STALE"))
        pv.last_reported = NOW
        pv.state = "0"
        self.assertEqual(rt.native_surplus_power(NOW), (0.0, "OK"))

    def test_inactive_demand_never_displaces_active_charger(self):
        cfg = sample()
        cfg["controller"]["max_parallel"] = 1
        cfg["assets"].append({**cfg["assets"][0], "id": "other", "name": "Other", "priority": 100})
        cfg["chargers"].append({**cfg["chargers"][0], "id": "inactive", "name": "Inactive",
                                "asset": "other", "control_owner": "external",
                                "physical_commissioned": False, "connected_entity": "binary_sensor.other",
                                "power_entity": "sensor.other_power", "control_entity": "switch.other"})
        data = {"sensor.soc": state("65", "%"), "sensor.power": state("0", "W"),
                "sensor.other_power": state("0", "W"), "binary_sensor.cable": state("on"),
                "binary_sensor.other": state("on")}
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg)
        rt.refresh(NOW)
        self.assertTrue(rt.assessment.plan.slots)
        self.assertEqual({slot.charger_uid for slot in rt.assessment.plan.slots}, {"drive"})
        self.assertEqual(rt.excluded["inactive"], "CHARGER_INACTIVE")
        self.assertFalse(rt.goal_assessments["drive"]["conditional"])
        self.assertTrue(rt.goal_assessments["inactive"]["conditional"])
        # Check each goal against its own complete planner result rather than
        # chart visibility or the other charger's slots.
        for uid, assessment in (("drive", rt.assessment),
                                ("inactive", rt.forecast_assessment)):
            slots = [slot for slot in assessment.plan.slots
                     if slot.charger_uid == uid and slot.end > NOW] if assessment else []
            goal = rt.goal_assessments[uid]
            self.assertEqual(goal["next_charge_at"],
                             min(slot.start for slot in slots).isoformat() if slots else None)
            self.assertEqual(goal["planned_finish_at"],
                             max(slot.end for slot in slots).isoformat() if slots else None)
            for window in goal["timeline_windows"]:
                first = datetime.fromisoformat(window["start"])
                last = datetime.fromisoformat(window["end"])
                covered = [slot for slot in slots if first <= slot.start and slot.end <= last]
                self.assertEqual(sum((slot.end-slot.start).total_seconds() for slot in covered),
                                 (last-first).total_seconds())

    def test_selected_current_price_can_supply_native_interval_forecast(self):
        cfg = sample()
        cfg["controller"]["current_price_entity"] = "sensor.price"
        quote = state("0.3", "EUR/kWh")
        quote.attributes.update(kind="effective_price_kwh", currency="EUR",
            valid_until=(NOW + timedelta(hours=2)).isoformat(),
            intervals=[{"start": NOW.isoformat(), "end": (NOW + timedelta(hours=2)).isoformat(), "value": 0.3}])
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get={"sensor.price": quote}.get)), cfg)
        rt.refresh(NOW)
        self.assertEqual(rt.observations["sources"]["tariff_quality"], "OK")
        self.assertTrue(rt.price_slots)

    def test_current_import_price_remains_separate_from_forecast(self):
        cfg = sample()
        cfg["controller"].update(current_price_entity="sensor.import_price",
                                 price_entity="sensor.forecast_price")
        forecast = state("0.11", "EUR/kWh")
        zone = ZoneInfo("Europe/Brussels")
        first = NOW.astimezone(zone).replace(hour=0, minute=0, second=0).astimezone(timezone.utc)
        forecast.attributes.update(
            prices_today=[{"time": (first+timedelta(hours=i)).isoformat(), "price": 0.11}
                          for i in range(24)],
            prices_tomorrow=[{"time": (first+timedelta(days=1)).isoformat(), "price": 0.2}],
        )
        data = {"sensor.import_price": state("0.32", "EUR/kWh"),
                "sensor.forecast_price": forecast}
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get),
                                                config=SimpleNamespace(time_zone="Europe/Brussels")), cfg)
        rt.refresh(NOW)
        sources = rt.observations["sources"]
        self.assertEqual(sources["current_price"], {
            "quality": "ok", "value": 0.32, "currency": "EUR", "basis": "current_only",
        })
        self.assertEqual(sources["tariff_quality"], "OK")
        self.assertEqual(sources["tariff_tomorrow_quality"], "INTERVAL_COVERAGE_INCOMPLETE")
        self.assertEqual(len(rt.price_slots), 24)
        self.assertTrue(all(s.effective_price_per_kwh == 0.11 and
                            s.basis == "variable_reference" for s in rt.price_slots))
        data["sensor.import_price"] = state("unavailable", "EUR/kWh")
        rt.refresh(NOW)
        self.assertIsNone(rt.observations["sources"]["current_price"]["value"])
        self.assertEqual(rt.observations["sources"]["current_price"]["quality"], "unavailable")
        self.assertEqual(len(rt.price_slots), 24)
        cfg["controller"].pop("current_price_entity")
        rt.refresh(NOW)
        self.assertEqual(rt.observations["sources"]["current_price"]["value"], 0.11)
        self.assertEqual(rt.observations["sources"]["current_price"]["basis"], "variable_reference")

    def test_native_entity_inventory_distinguishes_registry_and_source_states(self):
        import json
        from multicharge_runtime_test.diagnostics import _native_entity_inventory

        cfg = sample()
        rows = []
        readings = {}

        def add(kind, uid, metric, domain, value, *, disabled=None, attrs=None):
            entity_id = f"{domain}.private_{len(rows)}"
            rows.append(SimpleNamespace(
                platform="robotix_multicharge", unique_id=f"robotix_multicharge:{kind}:{uid}:{metric}",
                entity_id=entity_id, disabled_by=disabled, entity_category=None,
            ))
            if value is not None:
                readings[entity_id] = SimpleNamespace(state=value, attributes=attrs or {})

        add("asset", "car", "soc", "sensor", "unavailable",
            attrs={"quality": "stale", "reason": "SOURCE_STALE", "state_class": "measurement"})
        add("asset", "car", "target_soc", "number", "80")
        add("asset", "car", "requested_kwh", "number", "unknown")
        add("asset", "car", "ready_day_mon", "select", "off")
        add("asset", "car", "current_import_price", "sensor", None, disabled="integration")
        add("asset", "private_retired", "power", "sensor", "unavailable", attrs={"restored": True})
        add("charger", "drive", "power", "sensor", None)
        add("controller", "home", "solar_entity", "text", "")
        result = _native_entity_inventory(
            SimpleNamespace(states=SimpleNamespace(get=readings.get)), cfg, rows)
        self.assertEqual(result["registered"], 8)
        self.assertEqual(result["counts"], {
            "unavailable": 1, "reported": 2, "unknown": 1, "disabled": 1,
            "registry_only": 1, "missing": 1, "empty": 1,
        })
        metrics = {row["metric"]: row for row in result["entities"] if row["owner_status"] == "configured"}
        self.assertTrue(metrics["target_soc"]["direct_configuration_key_present"])
        self.assertFalse(metrics["requested_kwh"]["direct_configuration_key_present"])
        self.assertIsNone(metrics["ready_day_mon"]["direct_configuration_key_present"])
        self.assertEqual(metrics["soc"]["reason"], "SOURCE_STALE")
        self.assertEqual(metrics["soc"]["state_class"], "measurement")
        self.assertEqual(sum(row["owner_status"] == "removed_or_unknown" for row in result["entities"]), 1)
        self.assertNotIn("private_", json.dumps(result))

    def test_native_diagnostics_capture_errors_without_leaking_names(self):
        import json
        from multicharge_runtime_test.diagnostics import build_diagnostics

        cfg = sample()
        cfg["controller"]["name"] = "Private test home"
        cfg["controller"]["current_price_entity"] = "sensor.private_tariff"
        cfg["assets"][0]["name"] = "Personal vehicle"
        states = {
            "sensor.soc": state("65", "%"),
            "sensor.private_tariff": state("0.2", "EUR/kWh"),
            "sensor.power": state("unavailable", "W"),
            "binary_sensor.cable": state("on"),
            "sensor.private_origin": state("Connected"),
        }
        states["binary_sensor.cable"].attributes["source_entity_id"] = "sensor.private_origin"
        states["binary_sensor.cable"].last_reported = NOW
        states["sensor.private_origin"].last_reported = NOW - timedelta(seconds=5)
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=states.get)), cfg
        )
        rt.refresh(NOW)
        result = build_diagnostics(
            rt, SimpleNamespace(source="user", version=1), captured_at=NOW
        )
        rendered = json.dumps(result)
        self.assertFalse(result["integration"]["configuration_pending"])
        self.assertEqual(result["integration"]["saved_configuration_revision"],
                         result["integration"]["configuration_revision"])
        self.assertIn("energy_meter_metadata", next(iter(result["observations"]["chargers"].values())))
        reports = result["observations"]["native_source_reports"]
        bindings = result["chargers"][0]["bindings"]
        cable_report = reports[bindings["connected_entity"]]
        self.assertEqual(cable_report["last_reported"], NOW.isoformat())
        self.assertEqual(reports[cable_report["declared_origin"]]["last_reported"],
                         (NOW - timedelta(seconds=5)).isoformat())
        self.assertEqual(reports[bindings["power_entity"]]["state_status"], "unavailable")
        self.assertIsNone(reports[bindings["power_entity"]]["last_reported"])
        self.assertEqual(result["finance_coverage"]["periods"], {})
        charger = next(iter(result["observations"]["chargers"].values()))
        self.assertEqual(charger["connected"]["age_seconds"], 0.0)
        self.assertTrue(result["historical_source_epochs"]["power"])
        self.assertIn("recorder_workload", result["performance_context"])
        self.assertEqual(result["schema_major"], 1)
        self.assertEqual(result["observations"]["chargers"][
            next(iter(result["observations"]["chargers"]))
        ]["power_kw"]["quality"], "unavailable")
        self.assertIn("source", rendered)
        self.assertEqual(result["observations"]["sources"]["tariff_source"],
                         result["controller"]["bindings"]["current_price_entity"])
        for sensitive in ("Private test home", "Personal vehicle",
                          "sensor.soc", "sensor.power", "binary_sensor.cable",
                          "sensor.private_tariff", "sensor.private_origin",
                          '"asset_id": "car"', '"charger_id": "drive"'):
            self.assertNotIn(sensitive, rendered)
        self.assertIsNone(rt.live_state()["actual_power_kw"])
        self.assertEqual(result["execution"]["action_health"], "idle")
        self.assertEqual(result["execution"]["command_outcome_samples_count"], 0)
        self.assertEqual(result["execution"]["legacy_request_receipts"], 0)
        self.assertEqual(result["execution"]["scoped_request_receipts"], 0)
        self.assertEqual(result["performance"]["full_refresh"]["count"], 1)
        rt.executor._inflight["car"] = "private-intent-fingerprint"
        held = build_diagnostics(rt, SimpleNamespace(source="user", version=1), captured_at=NOW)
        self.assertEqual(held["execution"]["inflight_intent_count"], 1)
        self.assertEqual(held["execution"]["intent_holds_without_checkpoint"],
                         [held["assets"][0]["id"]])
        self.assertNotIn("private-intent-fingerprint", json.dumps(held))

    def test_performance_samples_remain_bounded(self):
        from time import perf_counter
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=lambda _: None)), sample())
        for _ in range(300):
            rt._record_performance("full_refresh", perf_counter())
        measured = rt.performance_snapshot()["full_refresh"]
        self.assertEqual(measured["count"], 300)
        self.assertEqual(measured["sample_count"], 256)
        self.assertGreaterEqual(measured["max_sample_ms"], measured["p95_ms"])

    def test_controller_live_projection_is_source_qualified_not_guessed(self):
        cfg = sample()
        cfg["controller"]["mode"] = "Off"
        data = {
            "sensor.soc": state("65", "%"),
            "sensor.power": state("0", "W"),
            "binary_sensor.cable": state("off"),
        }
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg
        )
        rt.refresh(NOW)
        live = rt.live_state()
        self.assertEqual(live["connected_chargers"], 0)
        self.assertEqual(live["charging_chargers"], 0)
        self.assertEqual(live["actual_power_kw"], 0)
        self.assertEqual(live["observed_connected_chargers"], 0)
        self.assertEqual(live["observed_charging_chargers"], 0)
        self.assertEqual(live["observed_connection_chargers"], 1)
        self.assertEqual(live["mode"], "Off")
        self.assertEqual(live["action_health"], "idle")
        self.assertIsNone(live["last_action"])
        self.assertEqual(rt.read_plan(NOW, NOW+timedelta(hours=1))["live"], live)
        data["sensor.power"].state = "unavailable"
        rt.refresh(NOW)
        incomplete = rt.live_state()
        self.assertIsNone(incomplete["charging_chargers"])
        self.assertIsNone(incomplete["actual_power_kw"])
        self.assertIsNone(incomplete["observed_charging_chargers"])
        self.assertEqual(incomplete["observed_power_chargers"], 0)
        self.assertEqual(incomplete["power_quality"], "unknown")
        self.assertEqual(incomplete["connected_chargers"], 0)

    def test_restored_unresolved_intent_is_controller_hold_not_idle(self):
        cfg = sample()
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get={}.get)), cfg
        )
        rt.executor._inflight["car"] = "unresolved-intent"
        self.assertEqual(rt.live_state()["action_health"], "hold")
        rt.executor._inflight.clear()
        rt.executor._persistence_verified = False
        self.assertEqual(rt.live_state()["action_health"], "hold")

    def test_multiple_chargers_unknown_connection_must_not_fake_aggregate_count(self):
        cfg = sample()
        cfg["chargers"].append({
            "id": "other", "name": "Other", "kind": "on_off",
            "rated_power_kw": 1.5, "connected_entity": "binary_sensor.other",
            "power_entity": "sensor.other_power",
        })
        data = {
            "sensor.soc": state("65", "%"),
            "sensor.power": state("2300", "W"),
            "binary_sensor.cable": state("on"),
            "sensor.other_power": state("0", "W"),
        }
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg
        )
        rt.refresh(NOW)
        live = rt.live_state()
        self.assertIsNone(live["connected_chargers"])
        self.assertEqual(live["charging_chargers"], 1)
        self.assertEqual(live["actual_power_kw"], 2.3)
        self.assertEqual(live["observed_connected_chargers"], 1)
        self.assertEqual(live["observed_connection_chargers"], 1)
        self.assertEqual(live["observed_charging_chargers"], 1)
        self.assertEqual(live["observed_power_chargers"], 2)
        data["sensor.power"].state = "unavailable"
        data["binary_sensor.cable"].state = "off"
        rt.refresh(NOW)
        partial = rt.live_state()
        self.assertIsNone(partial["connected_chargers"])
        self.assertIsNone(partial["charging_chargers"])
        self.assertEqual(partial["observed_connected_chargers"], 0)
        self.assertEqual(partial["observed_charging_chargers"], 0)
        self.assertEqual(partial["observed_power_chargers"], 1)
        self.assertEqual(partial["observed_power_subtotal_kw"], 0)

    def test_rejected_settings_action_is_never_confirmed_by_matching_revision(self):
        cfg = sample()
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get={}.get)), cfg
        )
        from multicharge_runtime_test.configuration import configuration_revision
        rt.record_settings_action(
            "controller", cfg["controller"]["id"], "save",
            {"mode": "Economy"}, configuration_revision(cfg),
            status="rejected", reason="SETTINGS_VALIDATION_OR_SAFETY_HOLD",
        )
        action = rt.live_state()["settings_action"]
        self.assertEqual(action["status"], "rejected")
        self.assertEqual(action["reason"], "SETTINGS_VALIDATION_OR_SAFETY_HOLD")

    def test_controller_settings_receipt_is_not_confirmed_before_config_reload(self):
        from multicharge_runtime_test.configuration import (
            apply_settings_change, configuration_revision
        )
        cfg = sample()
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get={}.get)), cfg
        )
        updated = apply_settings_change(cfg, "controller", cfg["controller"]["id"], {
            "mode": "Economy",
        })
        expected = configuration_revision(updated)
        notifications = []
        rt.subscribe(lambda: notifications.append(rt.live_state()["settings_action"]))
        rt.record_settings_action("controller", cfg["controller"]["id"], "save", {
            "mode": "Economy"
        }, expected)
        pending = rt.live_state()["settings_action"]
        self.assertEqual(pending["status"], "accepted_unconfirmed")
        self.assertEqual(pending["fields"], ["mode"])
        self.assertEqual(notifications[-1]["status"], "accepted_unconfirmed")
        saved = {**rt.executor.export_state(), "settings_action": rt._settings_action}
        new = MultiChargeRuntime(rt.hass, updated)
        new.attach_control_store(None, saved)
        self.assertEqual(new.live_state()["settings_action"]["status"], "confirmed")
        self.assertEqual(new.live_state()["mode"], "Economy")
        unchanged = MultiChargeRuntime(rt.hass, cfg)
        unchanged.attach_control_store(None, saved)
        self.assertEqual(unchanged.live_state()["settings_action"]["status"],
                         "accepted_unconfirmed")

    def test_two_calendar_days_cover_dst_47_and_49_hours(self):
        """Basic-style 48h means two civil days, not always 48 UTC hours."""
        cfg = sample()
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get={}.get)), cfg
        )
        zone = ZoneInfo("Europe/Brussels")
        for start_day, end_day, hours in (
            (datetime(2026, 3, 28, tzinfo=zone),
             datetime(2026, 3, 30, tzinfo=zone), 47),
            (datetime(2026, 10, 24, tzinfo=zone),
             datetime(2026, 10, 26, tzinfo=zone), 49),
        ):
            with self.subTest(day=start_day.date()):
                self.assertEqual(
                    (end_day.astimezone(timezone.utc)
                     - start_day.astimezone(timezone.utc)).total_seconds(),
                    hours * 3600,
                )
                result = rt.read_plan(start_day, end_day)
                self.assertEqual(result["start"],
                                 start_day.astimezone(timezone.utc).isoformat())
                self.assertEqual(result["end"],
                                 end_day.astimezone(timezone.utc).isoformat())
        with self.assertRaisesRegex(ValueError, "49h"):
            rt.read_plan(
                datetime(2026, 10, 24, tzinfo=zone),
                datetime(2026, 10, 26, tzinfo=zone)+timedelta(minutes=15),
            )

    def test_plan_query_uses_single_config_palette(self):
        from multicharge_runtime_test.configuration import PLAN_COLORS
        cfg = sample()
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get={}.get)), cfg
        )
        rt.refresh(NOW)
        plan = rt.read_plan(NOW, NOW + timedelta(hours=1))
        self.assertEqual(plan["plan_palette"], PLAN_COLORS)
        self.assertIn(plan["configuration"]["assets"][0]["plan_color"], PLAN_COLORS)
        self.assertIn(plan["configuration"]["chargers"][0]["plan_color"], PLAN_COLORS)

    def test_real_source_soc_produces_read_only_plan(self):
        data = {
            "sensor.soc": state("50", "%"),
            "sensor.power": state("2300", "W"),
            "binary_sensor.cable": state("on"),
        }
        hass = SimpleNamespace(states=SimpleNamespace(get=data.get))
        rt = MultiChargeRuntime(hass, sample())
        rt.refresh(NOW)
        self.assertEqual(len(rt.assessment.plan.slots), 6)
        self.assertEqual(rt.observations["chargers"]["drive"]["power_kw"].value, 2.3)
        self.assertEqual(rt.summary()["status"], "proposed")
        self.assertEqual(
            rt.summary()["strategy_by_charger"]["drive"], "Ready By"
        )
        self.assertFalse(rt.summary()["physical_actuation_authorized"])

    def test_asset_charging_power_requires_live_confirmed_assignment(self):
        cfg = sample()
        data = {
            "sensor.soc": state("50", "%"),
            "sensor.power": state("2300", "W"),
            "binary_sensor.cable": state("on"),
        }
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg
        )
        rt.refresh(NOW)
        self.assertIsNone(
            rt.observations["assets"]["car"]["effective_power_kw"].value
        )
        self.assertEqual(
            rt.observations["chargers"]["drive"]["power_kw"].value, 2.3
        )
        rt.executor._sessions["drive"] = {
            "asset_id": "car", "started_at": NOW
        }
        rt.refresh(NOW)
        reading = rt.observations["assets"]["car"]["effective_power_kw"]
        self.assertEqual(reading.value, 2.3)
        self.assertIs(reading, rt.observations["chargers"]["drive"]["power_kw"])
        view = rt.read_plan(NOW, NOW + timedelta(hours=1))
        self.assertEqual(
            view["observations"]["assets"]["car"]["effective_power_kw"]["value"],
            2.3
        )
        data["binary_sensor.cable"].state = "off"
        rt.refresh(NOW)
        self.assertIsNone(
            rt.observations["assets"]["car"]["effective_power_kw"].value
        )
        data["binary_sensor.cable"].state = "on"
        data["sensor.power"].state = "unavailable"
        rt.refresh(NOW)
        self.assertIsNone(
            rt.observations["assets"]["car"]["effective_power_kw"].value
        )
        data["sensor.power"].state = "0"
        rt.executor._sessions["drive"]["asset_id"] = "other"
        rt.refresh(NOW)
        self.assertIsNone(
            rt.observations["assets"]["car"]["effective_power_kw"].value
        )

    def test_all_asset_types_share_one_planner_without_soc(self):
        plans = []
        for kind in ("car", "bicycle", "motorcycle", "scooter", "other"):
            cfg = sample()
            asset = cfg["assets"][0]
            for field in ("soc_entity", "target_soc", "capacity_kwh",
                          "charge_efficiency"):
                asset.pop(field, None)
            asset["requested_kwh"] = 2.0
            asset["kind"] = kind
            cfg = validate_configuration(cfg)
            data = {
                "sensor.power": state("0", "W"),
                "binary_sensor.cable": state("on"),
            }
            rt = MultiChargeRuntime(
                SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg
            )
            rt.refresh(NOW)
            self.assertTrue(rt.assessment.plan.slots, kind)
            self.assertFalse(rt.summary()["physical_actuation_authorized"])
            plans.append(tuple(
                (slot.start, slot.end, slot.power_kw, slot.asset_uid)
                for slot in rt.assessment.plan.slots
            ))
        for result in plans[1:]:
            self.assertEqual(result, plans[0])

    def test_unassigned_asset_still_exposes_source_observation(self):
        cfg = sample()
        cfg["assets"].append({
            "id": "bike", "name": "Bike", "soc_entity": "sensor.bike",
        })
        readings = {
            "sensor.soc": state("50", "%"),
            "sensor.bike": state("0", "%"),
            "binary_sensor.cable": state("on"),
        }
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=readings.get)), cfg
        )
        rt.refresh(NOW)
        self.assertEqual(rt.observations["assets"]["bike"]["soc"].value, 0)
        self.assertEqual(rt.observations["assets"]["bike"]["soc"].quality, "ok")

    def test_true_negative_effective_tariff_reaches_native_view_without_fake_cost(self):
        cfg = sample()
        cfg["controller"]["price_entity"] = "sensor.effective_tariff"
        price_state = state("ready")
        price_state.attributes = {
            "kind": "effective_price_kwh",
            "currency": "EUR",
            "valid_until": (NOW + timedelta(hours=1)).isoformat(),
            "intervals": [{
                "start": NOW.isoformat(),
                "end": (NOW + timedelta(minutes=30)).isoformat(),
                "value": -0.05,
            }],
        }
        data = {
            "sensor.soc": state("50", "%"),
            "binary_sensor.cable": state("on"),
            "sensor.power": state("1200", "W"),
            "sensor.effective_tariff": price_state,
        }
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg
        )
        rt.refresh(NOW)
        response = rt.read_plan(NOW, NOW + timedelta(minutes=45))
        self.assertEqual(response["observations"]["sources"]["current_price"], {
            "quality": "ok", "value": -0.05, "currency": "EUR", "basis": "effective"
        })
        self.assertEqual(response["price_slots"][0]["currency"], "EUR")
        self.assertEqual(response["price_slots"][0]["price_per_kwh"], -0.05)
        self.assertTrue(response["read_only"])
        self.assertIsNone(response["slots"][0]["actual_energy_kwh"])

    def test_expired_guest_is_excluded_from_charging_proposals(self):
        cfg = sample()
        cfg["assets"][0]["temporary"] = True
        cfg["assets"][0]["expires_at"] = (NOW - timedelta(minutes=1)).isoformat()
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get={
                "sensor.soc": state("45", "%"),
                "binary_sensor.cable": state("on"),
                "sensor.power": state("0", "W"),
            }.get)), cfg
        )
        rt.refresh(NOW)
        self.assertEqual(rt.assessment.plan.slots, ())
        self.assertEqual(rt.excluded["drive"], "TEMPORARY_ASSET_EXPIRED")

    def test_unplugged_vehicle_is_indicative_only_never_in_executable_plan(self):
        cfg = sample()
        cfg["controller"]["max_power_kw"] = 4.0
        data = {
            "sensor.soc": state("50", "%"),
            "binary_sensor.cable": state("off"),
            "sensor.power": state("0", "W"),
        }
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg
        )
        rt.refresh(NOW)
        self.assertFalse(rt.assessment.plan.slots)
        self.assertTrue(rt.forecast_assessment.plan.slots)
        view = rt.read_plan(NOW, NOW + timedelta(hours=2))
        self.assertEqual(view["slots"], [])
        self.assertTrue(view["forecast_slots"])
        self.assertEqual(view["forecast_slots"][0]["status"], "indicative_only")
        summary = rt.summary()
        self.assertIn("drive", summary["forecast_kwh_by_charger"])
        self.assertNotIn("drive", summary["planned_kwh_by_charger"])
        self.assertFalse(view["forecast_slots"][0]["may_execute"])
        self.assertFalse(view["forecast_slots"][0]["reserves_capacity"])
        self.assertEqual(view["forecast_assumptions"]["drive"]["assumption"],
                         "IF_CONNECTED_NOW")
        data["binary_sensor.cable"].state = "unavailable"
        rt.refresh(NOW)
        self.assertFalse(rt.forecast_assessment)
        self.assertEqual(rt.forecast_excluded["drive"], "CONNECTION_UNCONFIRMED")

    def test_forecast_expected_connection_time_and_off_mode(self):
        cfg = sample()
        cfg["controller"]["max_power_kw"] = 4.0
        cfg["assets"][0]["expected_connection_at"] = (
            NOW + timedelta(hours=1)).isoformat()
        data = {
            "sensor.soc": state("50", "%"),
            "binary_sensor.cable": state("off"),
            "sensor.power": state("0", "W"),
        }
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg
        )
        rt.refresh(NOW)
        self.assertTrue(rt.forecast_assessment.plan.slots)
        self.assertTrue(all(
            s.start >= NOW + timedelta(hours=1)
            for s in rt.forecast_assessment.plan.slots
        ))
        cfg["controller"]["mode"] = "Off"
        rt.refresh(NOW)
        self.assertEqual(rt.forecast_assessment.plan.slots, ())
        self.assertFalse(rt.assessment.plan.slots)

    def test_no_connection_never_proposes_charging(self):
        cfg = sample()
        rt = MultiChargeRuntime(SimpleNamespace(
            states=SimpleNamespace(get=lambda _: None)), cfg)
        rt.refresh(NOW)
        self.assertEqual(rt.excluded["drive"], "CONNECTION_UNCONFIRMED")
        self.assertEqual(rt.assessment.plan.slots, ())

    def test_no_soc_with_explicit_energy_is_supported(self):
        cfg = default_configuration()
        cfg["controller"].update(max_power_kw=2, mode="Ready By")
        cfg["assets"] = [{
            "id": "bike", "name": "Bike", "requested_kwh": 1,
            "ready_by": (NOW + timedelta(hours=1)).isoformat(),
        }]
        cfg["chargers"] = [{
            "id": "plug", "name": "Plug", "kind": "on_off", "rated_power_kw": 2,
            "asset": "bike", "connected_entity": "sensor.plug_connected",
            "control_owner": "multicharge", "control_entity": "switch.plug",
        }]
        data = {"sensor.plug_connected": state("connected")}
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=data.get)),
            validate_configuration(cfg),
        )
        rt.refresh(NOW)
        self.assertEqual(len(rt.assessment.plan.slots), 2)
        self.assertEqual(rt.assessment.proposed_kwh["plug"], 1)

    def test_bounded_plan_read_does_not_fake_actual_energy(self):
        data = {
            "sensor.soc": state("50", "%"),
            "sensor.power": state("2300", "W"),
            "binary_sensor.cable": state("on"),
        }
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=data.get)), sample()
        )
        rt.refresh(NOW)
        result = rt.read_plan(NOW, NOW + timedelta(hours=2), charger_id="drive")
        self.assertEqual(result["schema_major"], 1)
        self.assertEqual(result["timezone"], "UTC")
        self.assertIn("binding_quality", result["quality"])
        self.assertEqual(
            result["valid_until"],
            (NOW + timedelta(minutes=2)).isoformat(),
        )
        self.assertEqual(len(result["slots"]), 6)
        self.assertIsNone(result["slots"][0]["actual_power_kw"])
        self.assertIsNone(result["slots"][0]["accepted_power_kw"])
        self.assertFalse(result["physical_actuation_authorized"])
        self.assertEqual(result["configuration"]["controller"]["id"], "home")
        self.assertEqual(result["observations"]["assets"]["car"]["soc"]["value"], 50.0)
        self.assertEqual(result["observations"]["chargers"]["drive"]["power_kw"]["value"], 2.3)
        self.assertEqual(result["observations"]["chargers"]["drive"]["connected"]["value"], True)
        self.assertEqual(result["observations"]["sources"]["binding_quality"], "NOT_CONFIGURED")

    def test_technical_plan_reuses_canonical_slots_without_dashboard_work(self):
        from unittest.mock import patch
        data = {
            "sensor.soc": state("50", "%"),
            "sensor.power": state("2300", "W"),
            "binary_sensor.cable": state("on"),
        }
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=data.get)), sample()
        )
        rt.refresh(NOW)
        end = NOW+timedelta(hours=2)
        with patch.object(rt.executor, "capabilities", wraps=rt.executor.capabilities) as capability_read:
            dashboard = rt.read_plan(NOW, end, charger_id="drive")
        capability_read.assert_called_once_with()
        self.assertEqual(dashboard["physical_actuation_authorized"], any(
            row["start_allowed"] or row["stop_allowed"]
            for row in dashboard["command_capabilities"].values()
        ))
        with patch.object(rt.executor, "capabilities", side_effect=AssertionError("UI capability query")), \
                patch.object(rt.executor, "connection_confirmation", side_effect=AssertionError("UI identity reconciliation")), \
                patch.object(rt, "live_state", side_effect=AssertionError("UI aggregate query")):
            technical = rt.read_plan(NOW, end, charger_id="drive", technical=True)
        self.assertTrue(technical["slots"])
        self.assertEqual(technical, {key: dashboard[key] for key in technical})
        for field in ("command_capabilities", "connection_identity", "live",
                      "period_costs", "plan_palette", "observations"):
            self.assertNotIn(field, technical)

    def test_legacy_accepted_receipt_never_reassigned_to_current_asset(self):
        from unittest.mock import patch
        data = {"sensor.soc": state("50", "%"),
                "sensor.power": state("0", "W"),
                "binary_sensor.cable": state("on")}
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get)), sample())
        rt.refresh(NOW)
        first = rt.assessment.plan.slots[0]
        receipt = {"charger_id": "drive", "asset_id": "retired_car",
                   "start": first.start, "end": first.end,
                   "power_kw": 2.3, "current_a": None}
        with patch.object(rt.executor, "accepted_slots", return_value={("drive", first.start): receipt}):
            view = rt.read_plan(first.start, first.end, technical=True)
            self.assertEqual(len(view["slots"]), 2)
            old = next(row for row in view["slots"] if row["asset_id"] == "retired_car")
            new = next(row for row in view["slots"] if row["asset_id"] == "car")
            self.assertEqual(old["accepted_power_kw"], 2.3)
            self.assertIsNone(old["proposed_power_kw"])
            self.assertIsNone(new["accepted_power_kw"])
            self.assertEqual(new["proposed_power_kw"], first.expected_power_kw)
            filtered = rt.read_plan(first.start, first.end, asset_id="car", technical=True)
            self.assertEqual(filtered["slots"], [new])
            receipt["asset_id"] = "car"
            merged = rt.read_plan(first.start, first.end, technical=True)
            self.assertEqual(len(merged["slots"]), 1)
            self.assertEqual(merged["slots"][0]["accepted_power_kw"], 2.3)

    def test_plan_projection_keeps_confirmed_intervals_and_exact_legacy_receipts_separate(self):
        data = {"sensor.soc": state("50", "%"),
                "sensor.power": state("0", "W"),
                "binary_sensor.cable": state("on")}
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get=data.get)), sample())
        rt.refresh(NOW)
        first, second = rt.assessment.plan.slots[:2]
        confirmed_from = first.start + timedelta(minutes=5)
        changed_at = first.start + timedelta(minutes=8)
        closed_at = first.end - timedelta(minutes=2)
        receipt = {"charger_id": "drive", "asset_id": "car",
                   "start": first.start, "end": first.end,
                   "power_kw": 2.3, "current_a": None,
                   "confirmed_from": confirmed_from.isoformat(),
                   "changes": [{"at": changed_at.isoformat(),
                                "power_kw": 1.8, "current_a": None}],
                   "closed_at": closed_at.isoformat()}
        legacy = {"charger_id": "drive", "asset_id": "car",
                  "start": second.start, "end": second.end,
                  "power_kw": 3.1, "current_a": None}
        with patch.object(rt.executor, "accepted_slots", return_value={
                ("drive", first.start): receipt, ("drive", second.start): legacy}):
            rows = rt.read_plan(first.start, second.end, charger_id="drive",
                                asset_id="car", technical=True)["slots"]
        self.assertEqual(len(rows), 4)
        proposal = next(row for row in rows if row["start"] == first.start.isoformat())
        self.assertEqual(proposal["proposed_power_kw"], first.expected_power_kw)
        self.assertIsNone(proposal["accepted_power_kw"])
        intervals = [row for row in rows if row.get("accepted_timing_quality") == "confirmed_interval"]
        self.assertEqual([(row["start"], row["end"], row["accepted_power_kw"]) for row in intervals], [
            (confirmed_from.isoformat(), changed_at.isoformat(), 2.3),
            (changed_at.isoformat(), closed_at.isoformat(), 1.8),
        ])
        self.assertTrue(all(row["proposed_power_kw"] is None for row in intervals))
        merged = next(row for row in rows if row["start"] == second.start.isoformat())
        self.assertEqual(merged["proposed_power_kw"], second.expected_power_kw)
        self.assertEqual(merged["accepted_power_kw"], 3.1)
        self.assertEqual(merged["accepted_timing_quality"], "legacy_quarter_receipt")

    def test_executor_owned_manual_reservations_keep_original_ceiling_and_boundary(self):
        from multicharge_runtime_test.domain import Charger
        rt = MultiChargeRuntime(SimpleNamespace(states=SimpleNamespace(get={}.get)), sample())
        charger = Charger(uid="drive", name="Drive", controller_uid="home",
                          control_kind="on_off", rated_power_kw=4)
        rt.executor._sessions["drive"] = {
            "asset_id": "car", "manual_mode": "Ready By",
            "started_at": NOW, "hard_stop_at": NOW+timedelta(minutes=35),
        }
        copy = rt.executor.owned_session("drive")
        copy["asset_id"] = "other"
        self.assertEqual(rt.executor.owned_session("drive")["asset_id"], "car")
        rows = rt.executor.manual_capacity_reservations({"drive": charger}, NOW+timedelta(minutes=1))
        self.assertEqual([(row.start, row.end, row.power_kw, row.asset_uid) for row in rows], [
            (NOW+timedelta(minutes=15), NOW+timedelta(minutes=30), 4, "car"),
            (NOW+timedelta(minutes=30), NOW+timedelta(minutes=45), 4, "car"),
        ])
        rt.executor._accepted["drive"] = {"end": NOW}
        self.assertTrue(rt.executor.has_adjacent_accepted_grant(NOW))
        self.assertFalse(rt.executor.has_adjacent_accepted_grant(NOW+timedelta(minutes=15)))

    def test_plan_read_rejects_unknown_and_oversized_ranges(self):
        rt = MultiChargeRuntime(None, sample())
        with self.assertRaises(ValueError):
            rt.read_plan(NOW, NOW + timedelta(hours=49, minutes=15))
        with self.assertRaises(ValueError):
            rt.read_plan(NOW.replace(tzinfo=None), NOW + timedelta(hours=1))
        with self.assertRaises(ValueError):
            rt.read_plan(NOW, NOW + timedelta(hours=1), charger_id="not-real")

    def test_selected_site_capacity_never_silently_ignored(self):
        cfg = sample()
        cfg["controller"]["site_power_entity"] = "sensor.available"
        readings = {
            "sensor.soc": state("50", "%"),
            "binary_sensor.cable": state("on"),
        }
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=readings.get)), cfg
        )
        rt.refresh(NOW)
        self.assertEqual(rt.assessment.plan.slots, ())
        self.assertEqual(rt.excluded["controller"], "BINDING_CAPACITY_UNAVAILABLE")

    def test_selected_but_unavailable_ems_never_becomes_unlimited(self):
        cfg = sample()
        cfg["controller"]["binding_entity"] = "sensor.supervision"
        # The runtime works on already-validated structured configuration.
        data = {
            "sensor.soc": state("50", "%"),
            "binary_sensor.cable": state("on"),
        }
        rt = MultiChargeRuntime(
            SimpleNamespace(states=SimpleNamespace(get=data.get)), cfg
        )
        rt.refresh(NOW)
        self.assertEqual(rt.assessment.plan.slots, ())
        self.assertEqual(rt.excluded["controller"], "BINDING_CAPACITY_UNAVAILABLE")

    def test_no_silent_energization_after_unload(self):
        rt = MultiChargeRuntime(None, sample())
        events = []
        rt.set_unsubscribe(lambda: events.append("unsubscribed"))
        rt.subscribe(lambda: events.append("notified"))
        rt.stop()
        self.assertEqual(events, ["unsubscribed"])
        self.assertEqual(rt._listeners, set())


class CostArchiveRetryTests(unittest.IsolatedAsyncioTestCase):
    async def test_completed_history_cache_expires_and_never_reuses_current_evidence(self):
        import asyncio
        from unittest.mock import AsyncMock, patch
        from multicharge_runtime_test import runtime as module
        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(async_create_task=asyncio.create_task)
        end = datetime.now(timezone.utc) - timedelta(days=1)
        first = end - timedelta(hours=1)
        entities = ["sensor.power"]
        with patch.object(module, "read_recorder_samples",
                          new=AsyncMock(return_value={"sensor.power": [1]})) as reader:
            await rt._read_recorder_samples(first, end, entities)
            await rt._read_recorder_samples(first, end, entities)
            self.assertEqual(reader.await_count, 1)
            self.assertEqual(rt.performance_snapshot()["recorder_completed_cache_hit"]["count"], 1)
            key = (first, end, tuple(entities))
            rt._recorder_completed[key] = (0, {"sensor.power": [1]})
            await rt._read_recorder_samples(first, end, entities)
            self.assertEqual(reader.await_count, 2)
            rt.executor.session_history_revision += 1
            await rt._read_recorder_samples(first, end, entities)
            self.assertEqual(reader.await_count, 3)
            rt.configuration["controller"]["name"] = "Changed"
            await rt._read_recorder_samples(first, end, entities)
            self.assertEqual(reader.await_count, 4)
            now = datetime.now(timezone.utc)
            await rt._read_recorder_samples(first, now, entities)
            await rt._read_recorder_samples(first, now, entities)
            self.assertEqual(reader.await_count, 6)

    async def test_concurrent_history_isolation_and_bounded_completed_cache(self):
        import asyncio
        from unittest.mock import patch
        from multicharge_runtime_test import runtime as module

        rt = _ProductionRuntime(None, sample())
        readings = {"sensor.soc": state("50", "%"), "sensor.power": state("0", "W"),
                    "binary_sensor.cable": state("on")}
        rt.hass = SimpleNamespace(async_create_task=asyncio.create_task,
                                  states=SimpleNamespace(get=readings.get))
        now = datetime.now(timezone.utc)
        start, end = now-timedelta(days=2), now-timedelta(days=1)
        entered, release = asyncio.Event(), asyncio.Event()
        calls = []

        async def read(hass, a, b, entities):
            calls.append((a, b, entities))
            entered.set()
            await release.wait()
            return {"sensor.power": [1]}

        with patch.object(module, "read_recorder_samples", side_effect=read):
            first = asyncio.create_task(rt._read_recorder_samples(start, end, ["sensor.power"]))
            await asyncio.wait_for(entered.wait(), timeout=2)
            second = asyncio.create_task(rt._read_recorder_samples(start, end, ["sensor.power"]))
            cancelled = asyncio.create_task(rt._read_recorder_samples(start, end, ["sensor.power"]))
            await asyncio.sleep(0)
            cancelled.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await cancelled
            self.assertEqual(len(calls), 1)
            rt.refresh(NOW)
            self.assertEqual(rt.performance_snapshot()["full_refresh"]["count"], 1)
            self.assertFalse(first.done())
            release.set()
            self.assertEqual(await first, await second)
            self.assertEqual(rt._recorder_inflight, {})
            self.assertEqual(rt.performance_snapshot()["recorder_inflight_cache_hit"]["count"], 2)
            for i in range(1, 12):
                await rt._read_recorder_samples(start+timedelta(minutes=i), end, ["sensor.power"])
            self.assertEqual(len(rt._recorder_completed), 4)
            self.assertEqual(len(calls), 12)
            self.assertEqual(rt._recorder_inflight, {})
        rt.stop()
        self.assertEqual(rt._recorder_completed, {})

    async def test_recorder_inflight_revision_change_does_not_reuse_old_evidence(self):
        import asyncio
        from multicharge_runtime_test import runtime as module

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(async_create_task=asyncio.create_task)
        end = datetime.now(timezone.utc)-timedelta(days=1)
        first = end-timedelta(hours=1)
        entities = ["sensor.power"]
        entered = [asyncio.Event(), asyncio.Event()]
        release = [asyncio.Event(), asyncio.Event()]
        calls = []

        async def read(_hass, *_args):
            index = len(calls)
            calls.append(index)
            entered[index].set()
            await release[index].wait()
            return {"sensor.power": [index]}

        with patch.object(module, "read_recorder_samples", side_effect=read):
            old = asyncio.create_task(rt._read_recorder_samples(first, end, entities))
            await asyncio.wait_for(entered[0].wait(), timeout=2)
            rt.executor.session_history_revision += 1
            new = asyncio.create_task(rt._read_recorder_samples(first, end, entities))
            try:
                await asyncio.wait_for(entered[1].wait(), timeout=2)
                release[1].set()
                self.assertEqual(await new, {"sensor.power": [1]})
                release[0].set()
                self.assertEqual(await old, {"sensor.power": [0]})
                self.assertEqual(await rt._read_recorder_samples(first, end, entities),
                                 {"sensor.power": [1]})
                self.assertEqual(calls, [0, 1])
                self.assertEqual(rt._recorder_inflight, {})
            finally:
                for event in release:
                    event.set()
                await asyncio.gather(old, new, return_exceptions=True)
        rt.stop()

    async def test_idle_finance_reuses_exact_snapshot_without_skipping_changed_native_power(self):
        from unittest.mock import AsyncMock
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket

        now = datetime.now(timezone.utc)
        days = module.civil_cost_days(now, "UTC")
        day = next(reversed(days))
        cutoff = max(days[day][0], now-timedelta(seconds=60))
        power = state("0", "W")
        power.last_updated = cutoff
        power.last_changed = cutoff
        readings = {"sensor.power": power}
        cfg = sample()
        rt = _ProductionRuntime(SimpleNamespace(states=SimpleNamespace(get=readings.get),
                                                config=SimpleNamespace(time_zone="UTC")), cfg)
        bucket = _cost_bucket()
        bucket.update(expected_seconds=60, observed_seconds=60, observed_energy_kwh=0)
        row = {"controller": {"site": bucket}, "charger": {}, "asset": {}}
        rt._daily_costs[day] = row
        rt._cost_time_zone = "UTC"
        rt._session_cost_identity = rt._current_session_cost_identity()
        rt._cost_snapshot_at = cutoff
        rt._archive_checked_days.update(days)
        rt._closed_cost_days.update(key for key in days if key != day)
        with patch.object(rt, "read_history", new=AsyncMock(
                return_value=([], "MEASURED", {}, [], {}, {day: row}))) as reader:
            await rt.refresh_session_costs()
            reader.assert_not_awaited()
            self.assertEqual(rt.period_costs["controller"]["site"]["today"]["end"], cutoff.isoformat())
            self.assertEqual(rt.performance_snapshot()["idle_finance_snapshot_reused"]["count"], 1)
            # Even a completed external power excursion returning to zero
            # changes native state history and must invalidate idle reuse.
            power.last_updated = now + timedelta(microseconds=1)
            await rt.refresh_session_costs()
            self.assertEqual(reader.await_count, 1)
            self.assertGreater(rt._cost_snapshot_at, cutoff)
        identity = rt._current_session_cost_identity()
        self.assertFalse(rt._reuse_idle_finance_snapshot(
            rt._cost_snapshot_at+timedelta(minutes=5), day, days[day][0], identity, {}))
        self.assertFalse(rt._reuse_idle_finance_snapshot(
            rt._cost_snapshot_at, day, days[day][0], identity, {"drive": {}}))
        power.state = "unavailable"
        self.assertFalse(rt._reuse_idle_finance_snapshot(
            rt._cost_snapshot_at, day, days[day][0], identity, {}))

    async def test_native_finance_invalidation_keeps_closed_day_subtotals(self):
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="Europe/Brussels"))
        now = NOW
        days = module.civil_cost_days(now, "Europe/Brussels")

        class FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return now.astimezone(tz) if tz else now.replace(tzinfo=None)

        today = next(reversed(days))
        previous = list(days)[-2]
        closed = _cost_bucket()
        closed.update(expected_seconds=60, observed_seconds=60, observed_energy_kwh=1)
        closed["valuations"][("EUR", "effective")] = [0.25, 1]
        current = _cost_bucket()
        current.update(expected_seconds=60, observed_seconds=60, observed_energy_kwh=2)
        current["valuations"][("EUR", "effective")] = [0.50, 2]
        rt._daily_costs = {
            previous: {"controller": {"site": closed}, "charger": {}, "asset": {}},
            today: {"controller": {"site": current}, "charger": {}, "asset": {}},
        }
        rt._closed_cost_days.add(previous)
        rt._cost_time_zone = "Europe/Brussels"
        rt._session_cost_identity = rt._current_session_cost_identity()
        rt._cost_snapshot_at = now
        rt.session_costs = {"old": "session"}
        rt.executor.session_history_revision += 1
        with patch.object(module, "datetime", FixedDateTime):
            rt.notify()
        self.assertEqual(rt.session_costs, {})
        self.assertIsNone(rt._cost_snapshot_at)
        self.assertIsNone(rt._session_cost_identity)
        totals = rt.period_costs["controller"]["site"]
        self.assertIsNone(totals["today"]["cost"])
        self.assertEqual(totals["today"]["quality"], "history_pending")
        self.assertIsNone(totals["year"]["cost"])
        self.assertEqual(totals["year"]["covered_cost"], 0.25)
        self.assertEqual(totals["year"]["quality"], "partial_coverage")
        # A later civil-zone change must not reuse even the retained subtotal.
        rt.hass.config.time_zone = "Asia/Kolkata"
        with patch.object(module, "datetime", FixedDateTime):
            rt.notify()
        self.assertEqual(rt.period_costs, {})

    async def test_finance_archive_write_cannot_republish_stale_current_snapshot(self):
        from unittest.mock import AsyncMock
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="UTC"))
        at = NOW
        days = module.civil_cost_days(at, "UTC")
        today = next(reversed(days))
        previous = list(days)[-2]
        hour = next(iter(module.hour_slices(*days[previous])))
        bucket = _cost_bucket()
        bucket.update(expected_seconds=3600, observed_seconds=3600, observed_energy_kwh=1)
        bucket["valuations"][("EUR", "effective")] = [0.25, 1]
        row = {"controller": {"site": bucket}, "charger": {}, "asset": {}}

        class FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return at.astimezone(tz) if tz else at.replace(tzinfo=None)

        async def change_identity_during_write():
            rt.executor.session_history_revision += 1
            rt.notify()
            return True

        with patch.object(module, "datetime", FixedDateTime), patch.object(
                module, "read_archive", new=AsyncMock(return_value={})), patch.object(
                rt, "read_history", new=AsyncMock(side_effect=[
                    ([], "MEASURED", {}, [], {}, {today: row}),
                    ([], "FINANCIAL_DAY", {hour: row}),
                ])), patch.object(rt, "persist_control_state",
                                   new=AsyncMock(side_effect=change_identity_during_write)) as persist, patch.object(
                module, "write_archive") as write:
            await rt.refresh_session_costs()
            persist.assert_awaited_once()
            write.assert_called_once()
        self.assertIsNone(rt._cost_snapshot_at)
        self.assertIsNone(rt._session_cost_identity)
        self.assertEqual(rt.period_costs, {})
        self.assertEqual(rt._archive_pending[previous]["projections"], {hour: row})

    async def test_finance_query_does_not_reuse_previous_timezone_partial_slices(self):
        from unittest.mock import AsyncMock
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="Europe/Brussels", components={"recorder"}))
        at = NOW
        selected = at.date()-timedelta(days=1)
        day = selected.isoformat()
        old_days = module.civil_cost_days(at, "UTC", selected, selected)
        first, last = old_days[day]
        hour = next(iter(module.hour_slices(first, last)))
        bucket = _cost_bucket()
        bucket.update(expected_seconds=3600, observed_seconds=3600, observed_energy_kwh=1)
        bucket["valuations"][("EUR", "effective")] = [0.25, 1]
        row = {"controller": {"site": bucket}, "charger": {}, "asset": {}}
        rt._cost_time_zone = "UTC"
        rt._daily_costs[day] = row
        rt._archive_partial[day] = {hour: row}
        rt._archive_pending[day] = {"start": first, "end": last, "projections": {hour: row}}

        class FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return at.astimezone(tz) if tz else at.replace(tzinfo=None)

        with patch.object(module, "datetime", FixedDateTime), patch.object(
                module, "read_archive", new=AsyncMock(return_value={})):
            result = await rt.read_finance_period(selected, selected)
        period = result["period_costs"]["controller"]["site"]["selected"]
        self.assertEqual(period["quality"], "history_pending")
        self.assertEqual(period["days_partial"], 0)
        self.assertIsNone(period["cost"])
        self.assertTrue(all(row["cost"] is None for row in
                            result["finance_hourly"]["period_costs"]["controller"]["site"].values()))
        self.assertEqual(rt._archive_pending[day]["projections"], {hour: row})

    async def test_previous_live_day_is_not_complete_after_midnight(self):
        from unittest.mock import AsyncMock
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="UTC"))
        at = datetime(2026, 11, 23, 0, 1, tzinfo=timezone.utc)
        previous = "2026-11-22"
        cutoff = at-timedelta(minutes=2)
        bucket = _cost_bucket()
        bucket.update(expected_seconds=60, observed_seconds=60, observed_energy_kwh=1)
        bucket["valuations"][("EUR", "effective")] = [0.25, 1]
        row = {"controller": {"site": bucket}, "charger": {}, "asset": {}}
        rt._daily_costs[previous] = row
        rt._cost_time_zone = "UTC"
        rt._session_cost_identity = rt._current_session_cost_identity()
        rt._cost_snapshot_at = cutoff

        class FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return at.astimezone(tz) if tz else at.replace(tzinfo=None)

        selected = cutoff.date()
        with patch.object(module, "datetime", FixedDateTime), patch.object(
                module, "read_archive", new=AsyncMock(return_value={})):
            response = await rt.read_finance_period(selected, selected)
            self.assertEqual(response["period_costs"]["controller"]["site"]["selected"]["quality"],
                             "history_pending")
            self.assertIsNone(response["period_costs"]["controller"]["site"]["selected"]["cost"])
            rt._closed_cost_days.add(previous)
            response = await rt.read_finance_period(selected, selected)
            self.assertEqual(response["period_costs"]["controller"]["site"]["selected"]["cost"], 0.25)

    async def test_finance_conflict_not_reintroduced_by_hourly_query(self):
        from unittest.mock import AsyncMock
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="UTC", components={"recorder"}))
        at = datetime(2026, 11, 23, 12, tzinfo=timezone.utc)
        day = "2026-11-22"
        first = datetime(2026, 11, 22, tzinfo=timezone.utc)
        last = first + timedelta(days=1)
        keys = list(module.hour_slices(first, last))
        bucket = _cost_bucket()
        bucket.update(expected_seconds=3600, observed_seconds=3600, observed_energy_kwh=1)
        bucket["valuations"][("EUR", "effective")] = [0.25, 1]
        row = {"controller": {"site": bucket}, "charger": {}, "asset": {}}
        rt._cost_time_zone = "UTC"
        rt._daily_costs[day] = row
        rt._archive_partial[day] = {keys[1]: row}
        rt._archive_pending[day] = {"start": first, "end": last, "projections": {keys[0]: row}}

        class FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return at.astimezone(tz) if tz else at.replace(tzinfo=None)

        with patch.object(module, "datetime", FixedDateTime), patch.object(
                module, "read_archive", new=AsyncMock(return_value={keys[0]: row, keys[1]: row})):
            result = await rt.read_finance_period(first.date(), first.date())
        hourly = result["finance_hourly"]["period_costs"]["controller"]["site"]
        self.assertIsNone(hourly[keys[0]]["cost"])
        self.assertEqual(hourly[keys[0]]["quality"], "history_pending")
        self.assertEqual(hourly[keys[1]]["cost"], 0.25)
        self.assertIsNone(result["period_costs"]["controller"]["site"]["selected"]["cost"])
        self.assertEqual(rt._archive_pending[day]["projections"], {keys[0]: row})

    async def test_current_finance_period_keeps_actual_evidence_cutoff_and_rejects_stale_identity(self):
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="Europe/Brussels"))
        now = datetime.now(timezone.utc)
        cutoff = now-timedelta(seconds=1)
        days = module.civil_cost_days(now, "Europe/Brussels")
        day = next(reversed(days))
        if cutoff < days[day][0]:
            cutoff = days[day][0]
        bucket = _cost_bucket()
        bucket.update(expected_seconds=60, observed_seconds=60, observed_energy_kwh=1)
        bucket["valuations"][("EUR", "effective")] = [0.25, 1]
        rt._daily_costs[day] = {"controller": {"site": bucket}, "charger": {}, "asset": {}}
        rt._cost_time_zone = "Europe/Brussels"
        rt._session_cost_identity = rt._current_session_cost_identity()
        rt._cost_snapshot_at = cutoff
        local_day = datetime.fromisoformat(day).date()
        result = await rt.read_finance_period(local_day, local_day)
        today = result["period_costs"]["controller"]["site"]["selected"]
        self.assertEqual(today["end"], cutoff.isoformat())
        self.assertEqual(today["cost"], 0.25)
        rt.executor.session_history_revision += 1
        result = await rt.read_finance_period(local_day, local_day)
        today = result["period_costs"]["controller"]["site"]["selected"]
        self.assertEqual(today["quality"], "history_pending")
        self.assertIsNone(today["cost"])

    async def test_finance_hourly_reads_exact_snapshot_once_without_prorating(self):
        from unittest.mock import AsyncMock, patch
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(
            time_zone="Europe/Brussels", components={"recorder"}))
        now = datetime.now(timezone.utc)
        days = module.civil_cost_days(now, "Europe/Brussels")
        day = next(reversed(days))
        first = days[day][0]
        cutoff = now-timedelta(seconds=1)
        if cutoff <= first:
            cutoff = now
        bounds = module.hour_slices(first, cutoff)
        if not bounds:
            self.skipTest("local midnight instant")
        raw = {}
        for index, (key, (a, b)) in enumerate(bounds.items()):
            if index != 0:
                continue  # explicit unknown remaining bins
            bucket = _cost_bucket()
            span = (b-a).total_seconds()
            bucket.update(expected_seconds=span, observed_seconds=span, observed_energy_kwh=1)
            bucket["valuations"][("EUR", "variable_reference")] = [-0.2, 1]
            raw[key] = {"controller": {"site": bucket}, "charger": {}, "asset": {}}
        # The period may contain a whole meter increment not allocatable to
        # an hour. Keep the independent total, do not manufacture a bin.
        total = _cost_bucket()
        total.update(expected_seconds=(cutoff-first).total_seconds(),
                     observed_seconds=(cutoff-first).total_seconds(), observed_energy_kwh=2)
        total["valuations"][("EUR", "variable_reference")] = [0.4, 2]
        rt._daily_costs[day] = {"controller": {"site": total}, "charger": {}, "asset": {}}
        rt._cost_time_zone = "Europe/Brussels"
        rt._session_cost_identity = rt._current_session_cost_identity()
        rt._cost_snapshot_at = cutoff
        selected = datetime.fromisoformat(day).date()
        with patch.object(rt, "read_history", new=AsyncMock(return_value=([], "FINANCIAL_DAY", raw))) as read:
            result = await rt.read_finance_period(selected, selected)
            read.assert_awaited_once()
            self.assertEqual(read.call_args.args[1:], (first, cutoff))
            self.assertEqual(read.call_args.kwargs["financial_days"], bounds)
            self.assertFalse(read.call_args.kwargs["include_quarters"])
            self.assertEqual(read.call_args.kwargs["as_of"], cutoff)
        chart = result["finance_hourly"]
        self.assertEqual(len(chart["finance_slices"]), len(bounds))
        self.assertFalse(chart["matches_period"])
        self.assertEqual(result["period_costs"]["controller"]["site"]["selected"]["cost"], 0.4)
        first_key = next(iter(bounds))
        self.assertEqual(chart["period_costs"]["controller"]["site"][first_key]["cost"], -0.2)
        for key in list(bounds)[1:]:
            row = chart["period_costs"]["controller"]["site"][key]
            self.assertEqual(row["quality"], "history_pending")
            self.assertIsNone(row["cost"])

    async def test_tariff_history_normalization_runs_off_event_loop_with_stage_timings(self):
        import asyncio
        import threading
        from unittest.mock import AsyncMock, patch
        from multicharge_runtime_test import runtime as module, source_evidence

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="Europe/Brussels",
                                  components={"recorder"}),
                                  async_create_task=asyncio.create_task,
                                  async_add_executor_job=AsyncMock(side_effect=asyncio.to_thread))
        now = datetime.now(timezone.utc)
        first = now-timedelta(minutes=15)
        price = SimpleNamespace(state="0.25", last_updated=first, attributes={
            "kind": "effective_price_kwh", "currency": "EUR",
            "valid_until": (now+timedelta(minutes=15)).isoformat(),
            "intervals": [{"start": first.isoformat(), "end": now.isoformat(), "value": 0.25}],
        })
        raw = {"sensor.power": [SimpleNamespace(state="2000", last_updated=first,
                                               attributes={"unit_of_measurement":"W"})],
               "sensor.tariff": [price]}
        loop_thread = threading.get_ident()
        parser_threads = []
        parse = source_evidence.intervals_from_state

        def observe(*args, **kwargs):
            parser_threads.append(threading.get_ident())
            return parse(*args, **kwargs)

        with patch.object(module, "read_recorder_samples", new=AsyncMock(return_value=raw)), \
                patch.object(source_evidence, "intervals_from_state", side_effect=observe):
            _, _, daily = await rt.read_history(rt.configuration, first, now, as_of=now,
                tariff_entity="sensor.tariff", financial_days={"day": (first, now)},
                energy_bindings={})
        self.assertTrue(parser_threads)
        self.assertTrue(all(thread != loop_thread for thread in parser_threads))
        self.assertAlmostEqual(daily["day"]["controller"]["site"]["observed_energy_kwh"], 0.5)
        metrics = rt.performance_snapshot()
        self.assertEqual(rt.hass.async_add_executor_job.await_count, 1)
        for name in ("recorder_query", "history_projection", "history_executor",
                     "history_executor_queue", "history_executor_worker", "history_executor_resume",
                     "history_tariff_projection_worker", "history_day_projection_worker"):
            self.assertEqual(metrics[name]["count"], 1)
        self.assertAlmostEqual(metrics["history_executor"]["last_ms"],
            sum(metrics["history_executor_" + part]["last_ms"]
                for part in ("queue", "worker", "resume")), delta=0.004)

        # Same native evidence, combined graph/day/session request. All four
        # dependent stages use exactly one executor dispatch.
        rt.hass.async_add_executor_job.reset_mock()
        with patch.object(module, "read_recorder_samples", new=AsyncMock(return_value=raw)):
            combined = await rt.read_history(rt.configuration, first, now, as_of=now,
                tariff_entity="sensor.tariff", financial_days={"day": (first, now)},
                include_valuations=True, include_observed_sessions=True,
                include_session_partition=True, energy_bindings={})
        self.assertEqual(rt.hass.async_add_executor_job.await_count, 1)
        self.assertEqual(combined[-1], daily)
        self.assertEqual(len(combined), 7)
        metrics = rt.performance_snapshot()
        for name in ("history_quarter_projection_worker", "history_session_projection_worker"):
            self.assertEqual(metrics[name]["count"], 1)
        self.assertEqual(metrics["history_executor"]["count"], 2)

        # Missing Recorder evidence still returns financial buckets with the
        # same shape, without inventing samples or a zero measured history.
        rt.hass.config.components = set()
        rt.hass.async_add_executor_job.reset_mock()
        empty = await rt.read_history(rt.configuration, first, now, as_of=now,
            financial_days={"day": (first, now)}, energy_bindings={})
        self.assertEqual(empty[:2], ([], "RECORDER_NOT_LOADED"))
        self.assertEqual(empty[2]["day"]["controller"]["site"]["observed_seconds"], 0)
        self.assertEqual(rt.hass.async_add_executor_job.await_count, 1)
        rt.hass.async_add_executor_job.reset_mock()
        self.assertEqual(await rt.read_history(rt.configuration, first, now, as_of=now),
                         ([], "RECORDER_NOT_LOADED"))
        rt.hass.async_add_executor_job.assert_not_awaited()

    async def test_cancelled_history_worker_does_not_publish_partial_timings(self):
        import asyncio
        import threading
        from unittest.mock import AsyncMock, patch
        from multicharge_runtime_test import runtime as module, history

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="Europe/Brussels",
                                  components={"recorder"}),
                                  async_create_task=asyncio.create_task,
                                  async_add_executor_job=asyncio.to_thread)
        now = datetime.now(timezone.utc)
        first = now-timedelta(minutes=15)
        entered = asyncio.Event()
        release = threading.Event()
        finished = threading.Event()
        loop = asyncio.get_running_loop()
        original = history.reconciled_quarter_history

        def slow(*args):
            loop.call_soon_threadsafe(entered.set)
            try:
                if not release.wait(timeout=2):
                    raise RuntimeError("test worker was not released")
                return original(*args)
            finally:
                finished.set()

        try:
            with patch.object(module, "read_recorder_samples",
                              new=AsyncMock(return_value={})), \
                    patch.object(history, "reconciled_quarter_history", side_effect=slow):
                task = asyncio.create_task(rt.read_history(rt.configuration, first, now, as_of=now))
                await asyncio.wait_for(entered.wait(), timeout=2)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                metrics = rt.performance_snapshot()
                self.assertEqual(metrics["history_executor"]["count"], 1)
                self.assertNotIn("history_executor_worker", metrics)
                self.assertNotIn("history_executor_resume", metrics)
                self.assertNotIn("history_quarter_projection_worker", metrics)
        finally:
            release.set()
            await asyncio.to_thread(finished.wait, 2)

    async def test_history_projection_error_preserves_exception_and_records_completed_work(self):
        import asyncio
        from unittest.mock import AsyncMock, patch
        from multicharge_runtime_test import runtime as module, history

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="Europe/Brussels",
                                  components={"recorder"}),
                                  async_create_task=asyncio.create_task,
                                  async_add_executor_job=asyncio.to_thread)
        now = datetime.now(timezone.utc)
        with patch.object(module, "read_recorder_samples", new=AsyncMock(return_value={})), \
                patch.object(history, "reconciled_quarter_history", side_effect=ValueError("projection failure")):
            with self.assertRaisesRegex(ValueError, "projection failure"):
                await rt.read_history(rt.configuration, now-timedelta(minutes=15), now, as_of=now)
        metrics = rt.performance_snapshot()
        for key in ("history_executor", "history_executor_worker", "history_executor_resume",
                    "history_quarter_projection_worker"):
            self.assertEqual(metrics[key]["count"], 1)

    async def test_civil_timezone_change_invalidates_cached_days_not_pending_utc_writes(self):
        from unittest.mock import AsyncMock, patch
        from multicharge_runtime_test import runtime as module
        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="Europe/Brussels"))
        now = datetime.now(timezone.utc)
        old_days = module.civil_cost_days(now, "Europe/Brussels")
        day = list(old_days)[-2]
        old_bounds = old_days[day]
        rt._cost_time_zone = "Europe/Brussels"
        rt._daily_costs[day] = {"old": "projection"}
        rt._archive_checked_days.add(day)
        rt._closed_cost_days.add(day)
        rt._archive_partial[day] = {"old": "partial"}
        rt._archive_pending[day] = {"start": old_bounds[0], "end": old_bounds[1],
                                    "projections": {}}
        original = rt._archive_pending[day].copy()
        identity = rt._current_session_cost_identity()
        rt.hass.config.time_zone = "Asia/Kolkata"
        self.assertNotEqual(identity, rt._current_session_cost_identity())
        with patch.object(module, "read_actual_history",
                          new=AsyncMock(return_value=([], "RECORDER_NOT_LOADED", {}, [], {}, {}))), \
                patch.object(module, "read_archive", new=AsyncMock(return_value=None)) as reader:
            await rt.refresh_session_costs()
        self.assertNotIn(day, rt._daily_costs)
        self.assertNotIn(day, rt._archive_checked_days)
        self.assertNotIn(day, rt._closed_cost_days)
        self.assertNotIn(day, rt._archive_partial)
        self.assertEqual(rt._archive_pending[day], original)
        self.assertEqual(reader.call_args.args[2], {day: old_bounds})
        self.assertEqual(reader.call_args.kwargs["exact_keys"], tuple(original["projections"]))

    async def test_partial_cached_archive_is_not_reported_complete_in_selected_period(self):
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="UTC"))
        now = datetime.now(timezone.utc)
        days = module.civil_cost_days(now, "UTC")
        day = list(days)[-2]
        first, last = days[day]
        bucket = _cost_bucket()
        bucket.update(expected_seconds=3600, observed_seconds=3600, observed_energy_kwh=1)
        bucket["valuations"][("EUR", "effective")] = [0.25, 1]
        row = {"controller": {"site": bucket}, "charger": {}, "asset": {}}
        rt._daily_costs[day] = row
        rt._archive_partial[day] = {next(iter(module.hour_slices(first, last))): row}
        rt._cost_time_zone = "UTC"
        selected = datetime.fromisoformat(day).date()
        result = await rt.read_finance_period(selected, selected)
        total = result["period_costs"]["controller"]["site"]["selected"]
        self.assertEqual(total["days_partial"], 1)
        self.assertIsNone(total["cost"])
        self.assertEqual(total["covered_cost"], .25)
        self.assertIn("ARCHIVE_SLICES_MISSING", total["coverage_reasons"])

    async def test_checked_empty_day_can_recover_native_archive_on_explicit_read(self):
        from unittest.mock import AsyncMock, patch
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="UTC", components={"recorder"}))
        selected = datetime.now(timezone.utc).date()-timedelta(days=1)
        day = selected.isoformat()
        days = module.civil_cost_days(datetime.now(timezone.utc), "UTC", selected, selected)
        first, last = days[day]
        empty = _cost_bucket()
        empty["expected_seconds"] = 86400
        original = {"controller": {"site": empty}, "charger": {}, "asset": {}}
        rt._daily_costs[day] = original
        rt._cost_time_zone = "UTC"
        rt._archive_checked_days.add(day)
        rt._closed_cost_days.add(day)
        bucket = _cost_bucket()
        bucket.update(expected_seconds=3600, observed_seconds=3600, observed_energy_kwh=1)
        bucket["valuations"][("EUR", "effective")] = [0.25, 1]
        recovered = {"controller": {"site": bucket}, "charger": {}, "asset": {}}
        hour = next(iter(module.hour_slices(first, last)))
        with patch.object(module, "read_archive", new=AsyncMock(side_effect=[
                {}, {hour: recovered}])) as reader, patch.object(module, "write_archive") as writer:
            before = await rt.read_finance_period(selected, selected)
            absent = before["period_costs"]["controller"]["site"]["selected"]
            self.assertEqual(absent["days_with_observations"], 0)
            self.assertIsNone(absent["cost"])
            after = await rt.read_finance_period(selected, selected)
            actual = after["period_costs"]["controller"]["site"]["selected"]
            self.assertEqual(actual["days_with_observations"], 1)
            self.assertEqual(actual["days_partial"], 1)
            self.assertIsNone(actual["cost"])
            self.assertEqual(actual["covered_cost"], 0.25)
            self.assertEqual(actual["observed_energy_kwh"], 1)
            self.assertEqual(reader.await_count, 2)
            writer.assert_not_called()
        self.assertIs(rt._daily_costs[day], original)
        self.assertEqual(original["controller"]["site"]["observed_seconds"], 0)
        self.assertFalse(rt._archive_pending)

    async def test_archive_conflicting_readback_retains_original_and_missing_coverage(self):
        from copy import deepcopy
        from unittest.mock import AsyncMock, patch
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket
        rt = _ProductionRuntime(None, sample())
        first = NOW.replace(hour=0)
        last = first+timedelta(hours=2)
        day = first.date().isoformat()
        days = {day: (first, last)}
        keys = list(module.hour_slices(first, last))
        bucket = _cost_bucket()
        bucket.update(expected_seconds=3600, observed_seconds=3600, observed_energy_kwh=1)
        bucket["valuations"][("EUR", "effective")] = [0.25, 1]
        original = {"controller": {"site": bucket}, "charger": {}, "asset": {}}
        conflict = deepcopy(original)
        conflict["controller"]["site"]["valuations"][("EUR", "effective")][0] = 0.50
        rt._archive_pending[day] = {"start": first, "end": last,
                                    "projections": {keys[0]: original}}
        rt._closed_cost_days.add(day)
        identity = rt._current_session_cost_identity()
        with patch.object(module, "read_archive",
                          new=AsyncMock(return_value={keys[0]: conflict})), \
                patch.object(module, "write_archive") as writer:
            await rt._retry_cost_archive(days, rt.configuration, [], identity)
        writer.assert_not_called()
        self.assertEqual(rt._archive_pending[day]["projections"], {keys[0]: original})
        self.assertNotIn(day, rt._closed_cost_days)
        self.assertIsNone(module.civil_period_costs(
            days, rt._daily_costs)["controller"]["site"]["today"]["cost"])
        self.assertEqual(rt._daily_costs[day]["controller"]["site"]["observed_seconds"], 0)

    async def test_restart_archive_conflict_not_published_and_does_not_starve_other_days(self):
        from copy import deepcopy
        from unittest.mock import AsyncMock
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="UTC", components={"recorder"}))
        first = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        first -= timedelta(days=2)
        second = first + timedelta(days=1)
        today = (second+timedelta(days=1)).date().isoformat()
        days = {first.date().isoformat(): (first, first+timedelta(days=1)),
                second.date().isoformat(): (second, second+timedelta(days=1))}
        day, later = days
        key = next(iter(module.hour_slices(*days[day])))
        other_key = next(iter(module.hour_slices(*days[later])))
        bucket = _cost_bucket()
        bucket.update(expected_seconds=3600, observed_seconds=3600, observed_energy_kwh=1)
        bucket["valuations"][("EUR", "effective")] = [0.25, 1]
        original = {"controller": {"site": bucket}, "charger": {}, "asset": {}}
        conflict = deepcopy(original)
        conflict["controller"]["site"]["valuations"][("EUR", "effective")][0] = 0.50
        for d, k in ((day, key), (later, other_key)):
            rt._archive_pending[d] = {"start": days[d][0], "end": days[d][1],
                                      "projections": {k: original}}
        identity = rt._current_session_cost_identity()
        rt._cost_time_zone = "UTC"
        # Before the first background retry, a direct finance read must
        # reconcile the original pending evidence, not trust either amount.
        with patch.object(module, "read_archive", new=AsyncMock(return_value={key: conflict})):
            result = await rt.read_finance_period(first.date(), first.date())
        total = result["period_costs"]["controller"]["site"]["selected"]
        self.assertIsNone(total["cost"])
        self.assertEqual(total["days_partial"], 1)
        self.assertEqual(total["observed_energy_kwh"], 0)
        self.assertIsNone(result["finance_hourly"]["period_costs"]["controller"]["site"][key]["cost"])

        with patch.object(module, "read_archive", new=AsyncMock(side_effect=[
                {key: conflict, other_key: original}, {key: conflict}, {other_key: original},
        ])) as reader, patch.object(module, "write_archive") as writer, patch.object(
                rt, "persist_control_state", new=AsyncMock(return_value=True)) as persist:
            await rt._recover_cost_archive(days, today, rt.configuration, [], identity)
            self.assertEqual(rt._archive_partial[day], {})
            self.assertEqual(rt._daily_costs[day]["controller"]["site"]["observed_seconds"], 0)
            self.assertNotIn(day, rt._closed_cost_days)
            self.assertEqual(set(reader.call_args.kwargs["exact_keys"]), {key, other_key})
            await rt._retry_cost_archive(days, rt.configuration, [], identity)
            await rt._retry_cost_archive(days, rt.configuration, [], identity)
            self.assertEqual(reader.call_args.args[2], {later: days[later]})
            writer.assert_not_called()
            persist.assert_awaited_once()
        self.assertEqual(rt._archive_pending[day]["projections"], {key: original})
        self.assertNotIn(later, rt._archive_pending)

    async def test_archive_recovery_bounds_sparse_dates_to_one_month(self):
        from unittest.mock import AsyncMock
        from multicharge_runtime_test import runtime as module

        rt = _ProductionRuntime(None, sample())
        rt.hass = SimpleNamespace(config=SimpleNamespace(time_zone="UTC"))
        at = NOW.replace(hour=0)
        starts = [at-timedelta(days=60), at-timedelta(days=2), at-timedelta(days=1)]
        days = {a.date().isoformat(): (a, a+timedelta(days=1)) for a in starts}
        identity = rt._current_session_cost_identity()
        with patch.object(module, "read_archive", new=AsyncMock(return_value={})) as reader:
            await rt._recover_cost_archive(days, at.date().isoformat(), rt.configuration, [], identity)
            self.assertEqual(set(reader.call_args.args[2]), {a.date().isoformat() for a in starts[1:]})
            await rt._recover_cost_archive(days, at.date().isoformat(), rt.configuration, [], identity)
            self.assertEqual(set(reader.call_args.args[2]), {starts[0].date().isoformat()})

    async def test_readback_retries_only_original_missing_slices(self):
        from unittest.mock import AsyncMock, patch
        from multicharge_runtime_test import runtime as module

        rt = _ProductionRuntime(None, sample())
        rt.statistics_namespace = "entry"
        first = NOW.replace(hour=0)
        last = first+timedelta(hours=2)
        day = first.date().isoformat()
        days = {day: (first, last)}
        keys = list(module.hour_slices(first, last))
        from multicharge_runtime_test.history import _cost_bucket
        def sample_slice(value):
            bucket = _cost_bucket()
            bucket.update(expected_seconds=3600, observed_seconds=3600,
                          observed_energy_kwh=value)
            bucket["valuations"][("EUR", "effective")] = [value*0.25, value]
            return {"controller": {"site": bucket}, "charger": {}, "asset": {}}
        original = {keys[0]: sample_slice(1), keys[1]: sample_slice(2)}
        rt._archive_pending[day] = {"start": first, "end": last, "projections": original}
        identity = rt._current_session_cost_identity()
        with patch.object(module, "read_archive", new=AsyncMock(side_effect=[
                None, {keys[0]: original[keys[0]]}, dict(original)])), \
                patch.object(module, "write_archive") as writer:
            await rt._retry_cost_archive(days, rt.configuration, [], identity)
            self.assertEqual(rt._archive_pending[day]["projections"], original)
            writer.assert_not_called()
            await rt._retry_cost_archive(days, rt.configuration, [], identity)
            self.assertEqual(rt._archive_pending[day]["projections"], {keys[1]: original[keys[1]]})
            self.assertEqual(writer.call_args.args[-1], {keys[1]: original[keys[1]]})
            await rt._retry_cost_archive(days, rt.configuration, [], identity)
            self.assertFalse(rt._archive_pending)
            self.assertEqual(writer.call_count, 1)

    async def test_pending_cost_archive_survives_store_restart_and_year_rollover(self):
        import json
        from unittest.mock import AsyncMock, patch
        from multicharge_runtime_test import runtime as module
        from multicharge_runtime_test.history import _cost_bucket
        first = datetime(2025, 12, 31, 23, tzinfo=timezone.utc)
        last = first+timedelta(hours=1)
        day = "2025-12-31"
        key = first.isoformat()
        bucket = _cost_bucket()
        bucket.update(expected_seconds=3600, observed_seconds=3600,
                      observed_energy_kwh=2)
        bucket["valuations"][("EUR", "effective")] = [-0.1, 2]
        original = {key: {"controller": {"site": bucket}, "charger": {}, "asset": {}}}
        rt = _ProductionRuntime(None, sample())
        store = SimpleNamespace(async_save=AsyncMock())
        rt.attach_control_store(store, None)
        rt._archive_pending[day] = {"start": first, "end": last, "projections": original}
        self.assertTrue(await rt.persist_control_state())
        snapshot = json.loads(json.dumps(store.async_save.call_args.args[0]))
        restarted = _ProductionRuntime(None, sample())
        restarted.attach_control_store(store, snapshot)
        self.assertEqual(restarted._archive_pending, rt._archive_pending)
        identity = restarted._current_session_cost_identity()
        with patch.object(module, "read_archive", new=AsyncMock(side_effect=[{}, original, original])), \
                patch.object(module, "write_archive") as writer:
            # Native write failure does not discard the durable receipt.
            writer.side_effect = RuntimeError("recorder failed")
            await restarted._retry_cost_archive({}, restarted.configuration, [], identity)
            self.assertEqual(writer.call_args.args[-1], original)
            self.assertIn(day, restarted._archive_pending)
            # Acknowledgement alone is not sufficient if Store cleanup fails.
            store.async_save.side_effect = OSError("store failed")
            await restarted._retry_cost_archive({}, restarted.configuration, [], identity)
            self.assertIn(day, restarted._archive_pending)
            store.async_save.side_effect = None
            await restarted._retry_cost_archive({}, restarted.configuration, [], identity)
            self.assertFalse(restarted._archive_pending)
            self.assertEqual(writer.call_count, 1)
            self.assertEqual(store.async_save.call_args.args[0]["pending_cost_archive"], {})


if __name__ == "__main__":
    unittest.main()
