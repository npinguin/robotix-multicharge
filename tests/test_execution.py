"""Real executor source tests against recording HA state/service contract.

These execute the actual production NativeSwitchExecutor, including its
async_call and fresh power-readback path; no simulated production actuator.
Target HA installation and hardware acceptance are separate requirements.
"""
from __future__ import annotations

import asyncio
import importlib.util
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from time import monotonic

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "robotix_multicharge"
ROOT = "multicharge_physical_execution_test"
package = type(sys)(ROOT)
package.__path__ = [str(PKG)]
sys.modules[ROOT] = package
for name in ("domain", "contracts", "configuration", "planner",
             "source_evidence", "execution", "runtime"):
    spec = importlib.util.spec_from_file_location(f"{ROOT}.{name}", PKG / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

from multicharge_physical_execution_test.configuration import validate_configuration  # noqa: E402
from multicharge_physical_execution_test.runtime import MultiChargeRuntime  # noqa: E402


def state(value, unit=None):
    return SimpleNamespace(
        state=str(value),
        attributes={"unit_of_measurement": unit} if unit is not None else {},
        last_updated=datetime.now(timezone.utc) - timedelta(seconds=1),
        last_changed=datetime.now(timezone.utc) - timedelta(seconds=1),
    )


class NativeServices:
    """Recording HA service boundary with independent observed physical states."""

    def __init__(self, sources):
        self.sources = sources
        self.calls = []
        self.fail = False
        self.reconcile_observations = True

    async def async_call(self, domain, service, data, *, blocking, context):
        self.calls.append((domain, service, dict(data), blocking, context))
        if self.fail:
            raise RuntimeError("Native HA service failed")
        if self.reconcile_observations and domain == "number":
            entity = data["entity_id"]
            self.sources[entity].state = str(data["value"])
            self.sources[entity].last_updated = datetime.now(timezone.utc)
            if "sensor.actual_current" in self.sources:
                self.sources["sensor.actual_current"].state = str(data["value"])
                self.sources["sensor.actual_current"].last_updated = datetime.now(timezone.utc)
                self.sources["sensor.actual_power"].state = str(
                    round(float(data["value"]) * 230)
                    if self.sources["switch.evse_control"].state == "on" else 0
                )
                self.sources["sensor.actual_power"].last_updated = datetime.now(timezone.utc)
            elif ("sensor.actual_power" in self.sources and
                  self.sources["switch.evse_control"].state == "on"):
                # Fixture models separately reported measured power from a
                # device with native limit control but no independent amp sensor.
                self.sources["sensor.actual_power"].state = str(round(float(data["value"]) * 230))
                self.sources["sensor.actual_power"].last_updated = datetime.now(timezone.utc)
            return
        if self.reconcile_observations:
            entity = data["entity_id"]
            self.sources[entity].state = "on" if service == "turn_on" else "off"
            self.sources[entity].last_updated = datetime.now(timezone.utc)
            self.sources["sensor.actual_power"].state = (
                str(round(float(self.sources["sensor.actual_current"].state) * 230))
                if service == "turn_on" and "sensor.actual_current" in self.sources
                else "1600" if service == "turn_on" else "0"
            )
            self.sources["sensor.actual_power"].last_updated = datetime.now(timezone.utc)


def rig(*, owner="multicharge", commissioned=True, group_kw=4.0,
        mode="Force Charge"):
    cfg = {
        "controller": {"id": "site", "name": "Site", "max_parallel": 1,
                       "max_power_kw": group_kw, "mode": mode},
        "assets": [{"id": "car", "name": "Car", "kind": "car",
                    "requested_kwh": 1.0}],
        "chargers": [{"id": "evse", "name": "EVSE", "kind": "on_off",
                      "rated_power_kw": 2.0, "phase_count": 1, "asset": "car",
                      "control_entity": "switch.evse_control",
                      "power_entity": "sensor.actual_power",
                      "energy_entity": "sensor.meter",
                      "connected_entity": "binary_sensor.cable",
                      "control_owner": owner,
                      "physical_commissioned": commissioned}],
    }
    cfg = validate_configuration(cfg)
    sources = {
        "switch.evse_control": state("off"),
        "sensor.actual_power": state(0, "W"),
        "sensor.meter": state(5, "kWh"),
        "binary_sensor.cable": state("on"),
    }
    services = NativeServices(sources)
    hass = SimpleNamespace(
        states=SimpleNamespace(get=sources.get),
        services=services,
        config=SimpleNamespace(time_zone="Europe/Brussels"),
    )
    runtime = MultiChargeRuntime(hass, cfg)
    runtime.refresh()
    return runtime, sources, services


class PhysicalNativeExecutorTests(unittest.IsolatedAsyncioTestCase):
    async def test_scoped_command_snapshot_keeps_original_owner_and_copy(self):
        rt, _, _ = rig()
        rt.executor._outcomes.update({"evse": {"status": "confirmed"}, "other": {"status": "rejected"}})
        scoped = rt.executor.snapshot(charger_id="evse")
        self.assertEqual(scoped, {"evse": {"status": "confirmed"}})
        scoped["evse"]["status"] = "changed"
        self.assertEqual(rt.executor.snapshot()["evse"]["status"], "confirmed")
        self.assertEqual(rt.executor.snapshot(charger_id="missing"), {})


    async def test_finance_attribution_window_tracks_observed_session_only(self):
        rt, sources, _ = rig()
        rt.executor._finance_meter_identity = lambda source: "registry-meter-a"
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        charger = rt.configuration["chargers"][0]
        now = datetime.now(timezone.utc)
        from multicharge_physical_execution_test.source_evidence import number, connection
        def observe(at, value):
            sources["sensor.meter"].state = str(value)
            for key in ("sensor.meter", "sensor.actual_power", "binary_sensor.cable"):
                sources[key].last_updated = at
            rt.executor.observe_finance_window(charger, at,
                number(rt.hass, charger["power_entity"], "power", at),
                connection(rt.hass, charger["connected_entity"], at))
            return rt.executor.finance_window("evse", at)
        # Explicit source outage clears any observation made by START's own refresh.
        self.assertIsNone(observe(now, "unavailable"))
        first = now + timedelta(seconds=1)
        self.assertIsNone(observe(first, 5))
        later = now + timedelta(seconds=30)
        window = observe(later, 5.1)
        self.assertEqual(window["asset_id"], "car")
        self.assertEqual(window["meter_registry_id"], "registry-meter-a")
        self.assertEqual(window["start_at"], first.isoformat())
        self.assertEqual(window["end_at"], later.isoformat())
        self.assertEqual(window["phase"], "active")
        self.assertNotIn("_finance_window", rt.executor.session_snapshot()["evse"])
        self.assertEqual(rt.executor.session_snapshot(charger_id="evse"),
                         {"evse": rt.executor.session_snapshot()["evse"]})
        self.assertEqual(rt.executor.session_snapshot(charger_id="unknown"), {})
        self.assertIsNone(rt.executor.finance_window("evse", later+timedelta(minutes=2)))
        self.assertIsNone(observe(later+timedelta(seconds=1), 5.05))
        self.assertIsNone(observe(later+timedelta(seconds=2), 5.2))
        resumed = observe(later+timedelta(seconds=3), 5.3)
        self.assertEqual(resumed["start_at"], (later+timedelta(seconds=2)).isoformat())
        self.assertEqual(resumed["activity_id"], window["activity_id"])
        sources["binary_sensor.cable"].state = "off"
        self.assertIsNone(observe(later+timedelta(seconds=4), 5.4))



    async def test_same_session_soc_advice_does_not_replace_actual_soc(self):
        rt, sources, services = rig()
        asset = rt.configuration["assets"][0]
        asset.update(soc_entity="sensor.car_soc", capacity_kwh=50.0, charge_efficiency=0.9)
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        charger = rt.configuration["chargers"][0]
        now = datetime.now(timezone.utc)
        sources["sensor.car_soc"] = state(40, "%")
        sources["sensor.car_soc"].last_updated = now
        sources["sensor.meter"].last_updated = now
        from multicharge_physical_execution_test.source_evidence import soc_with_health
        reading = soc_with_health(rt.hass, asset["soc_entity"], None, now)
        self.assertIsNone(rt.executor.observe_session_soc(charger, asset, now, reading))
        later = now + timedelta(minutes=1)
        sources["sensor.car_soc"].state = "unavailable"
        sources["sensor.car_soc"].last_updated = later
        sources["sensor.meter"].state = "6"
        sources["sensor.meter"].last_updated = later
        reading = soc_with_health(rt.hass, asset["soc_entity"], None, later)
        advice = rt.executor.observe_session_soc(charger, asset, later, reading)
        self.assertEqual(advice["estimated_soc_pct"], 41.8)
        self.assertEqual(advice["delivered_grid_kwh"], 1)
        self.assertIs(advice["execution_authorized"], False)
        self.assertEqual(reading.quality, "unavailable")
        self.assertNotIn("_planning_soc_anchor", rt.executor.session_snapshot()["evse"])
        # A meter reset above its original baseline must still invalidate the anchor.
        sources["sensor.meter"].state = "5.5"
        sources["sensor.meter"].last_updated = later + timedelta(seconds=1)
        self.assertIsNone(rt.executor.observe_session_soc(
            charger, asset, later + timedelta(seconds=1), reading))
        sources["sensor.meter"].state = "7"
        sources["sensor.meter"].last_updated = later + timedelta(seconds=2)
        self.assertIsNone(rt.executor.observe_session_soc(
            charger, asset, later + timedelta(seconds=2), reading))
        self.assertEqual(len([c for c in services.calls if c[1] == "turn_on"]), 1)


    async def test_session_soc_fallback_enters_only_indicative_planner(self):
        rt, sources, _ = rig()
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset.update(soc_entity="sensor.car_soc", target_soc=80.0,
                     capacity_kwh=50.0, charge_efficiency=0.9)
        sources["sensor.car_soc"] = state(40, "%")
        # A real confirmed session supplies the anchor; no physical action
        # can be derived from the later advisory fallback.
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        now = datetime.now(timezone.utc)
        sources["sensor.car_soc"].last_updated = now
        sources["sensor.meter"].last_updated = now
        rt.refresh(now)
        later = now + timedelta(minutes=1)
        sources["sensor.car_soc"].state = "unavailable"
        sources["sensor.car_soc"].last_updated = later
        sources["sensor.meter"].state = "6"
        sources["sensor.meter"].last_updated = later
        rt.refresh(later)
        self.assertFalse(rt.assessment.plan.slots)
        self.assertEqual(rt.forecast_assumptions["evse"]["assumption"],
                         "IF_SESSION_SOC_ESTIMATE_CONFIRMED")
        self.assertIs(rt.forecast_assumptions["evse"]["may_execute"], False)
        self.assertIs(rt.forecast_assumptions["evse"]["reserves_capacity"], False)
        self.assertIs(rt.goal_assessments["evse"]["conditional"], True)
        self.assertNotEqual(rt.goal_assessments["evse"]["status"], "target_met")

    async def test_native_terminal_outcome_preserves_actual_timestamp_and_scope(self):
        rt, sources, services = rig()
        before = datetime.now(timezone.utc)
        context = SimpleNamespace(id="native-action-context", user_id="admin")
        outcome = await rt.executor.execute("evse", "start", context=context)
        after = datetime.now(timezone.utc)
        self.assertEqual(outcome["status"], "confirmed")
        self.assertEqual(outcome["controller_id"], "site")
        self.assertEqual(outcome["charger_id"], "evse")
        self.assertEqual(outcome["action"], "start")
        self.assertTrue(before <= datetime.fromisoformat(outcome["outcome_at"]) <= after)
        self.assertEqual(outcome["request_id"], rt.executor.snapshot()["evse"]["request_id"])
        self.assertEqual(outcome["outcome_at"], rt.executor.snapshot()["evse"]["outcome_at"])
        self.assertEqual(outcome["ha_context_id"], context.id)
        self.assertEqual(rt.executor.snapshot()["evse"]["ha_context_id"], context.id)
        later = await rt.executor.execute("evse", "stop")
        self.assertNotIn("ha_context_id", later)

    async def test_native_goal_evidence_bounded_to_current_plan_and_configuration(self):
        rt, sources, services = rig()
        now = datetime.now(timezone.utc)
        rt.refresh(now)
        evidence = rt.current_goal_evidence("evse", "car", now)
        self.assertEqual(evidence["asset_id"], "car")
        self.assertEqual(evidence["charger_id"], "evse")
        self.assertEqual(evidence["revision"], rt.assessment.plan.revision)
        self.assertEqual(datetime.fromisoformat(evidence["valid_until"]), now+timedelta(minutes=2))
        self.assertIsNone(rt.current_goal_evidence("evse", "other", now))
        self.assertIsNone(rt.current_goal_evidence("evse", "car", now+timedelta(minutes=2)))
        rt.configuration["controller"]["name"] = "Changed configuration"
        self.assertIsNone(rt.current_goal_evidence("evse", "car", now))

    async def test_unapplied_file_source_keeps_original_protective_stop_owner(self):
        rt, states, services = rig()
        rt.file_source_verified = False
        rt.refresh()
        self.assertEqual(rt.executor.capabilities()["evse"]["reason"], "FILE_SOURCE_NOT_APPLIED")
        denied = await rt.executor.execute("evse", "start")
        self.assertEqual(denied["reason"], "FILE_SOURCE_NOT_APPLIED")
        self.assertFalse(services.calls)
        states["switch.evse_control"].state = "on"
        states["sensor.actual_power"].state = "1600"
        await rt.executor.supervise()
        self.assertEqual(states["switch.evse_control"].state, "off")
        self.assertTrue(services.calls)
        self.assertTrue(all(call[1] == "turn_off" for call in services.calls))
        self.assertEqual(rt.executor._admission_block_reason, "FILE_SOURCE_NOT_APPLIED")

    async def test_native_energy_dashboard_power_sources_monitor_and_bound_solar(self):
        """HA W/kW native PV, home, grid and prices need no Robotix templates."""
        rt, sources, calls = rig(mode="Solar")
        ctl = rt.configuration["controller"]
        ctl.update(
            solar_source_kind="grid_export",
            grid_power_direction="import_positive",
            solar_power_entity="sensor.pv_live",
            home_power_entity="sensor.house_live",
            grid_power_entity="sensor.meter_live",
            current_price_entity="sensor.price_now",
        )
        sources.update({
            "sensor.pv_live": state("3000", "W"),
            "sensor.house_live": state("1200", "W"),
            "sensor.meter_live": state("-1600", "W"),
            "sensor.price_now": state("-0.08", "EUR/kWh"),
        })
        now = datetime.now(timezone.utc)
        available, quality = rt.native_surplus_power(now)
        self.assertEqual(quality, "OK")
        self.assertAlmostEqual(available, 1.6)
        rt.refresh(now)
        metrics = rt.observations["sources"]
        self.assertEqual(metrics["solar_power"]["value"], 3)
        self.assertEqual(metrics["home_power"]["value"], 1.2)
        self.assertEqual(metrics["grid_power"]["value"], -1.6)
        self.assertEqual(metrics["current_price"]["basis"], "current_only")
        self.assertEqual(metrics["current_price"]["currency"], "EUR")
        self.assertNotEqual(metrics["tariff_quality"], "OK")
        self.assertEqual(rt.executor._physical_budget(
            rt.configuration["chargers"][0], now, 2.0, None,
        ), "NATIVE_SOLAR_SURPLUS_INSUFFICIENT")
        sources["sensor.meter_live"].state = "-2500"
        sources["sensor.meter_live"].last_updated = datetime.now(timezone.utc)
        self.assertEqual(rt.executor._physical_budget(
            rt.configuration["chargers"][0],
            datetime.now(timezone.utc), 2.0, None,
        ), None)
        ctl["grid_power_direction"] = "export_positive"
        sources["sensor.meter_live"].state = "2500"
        self.assertEqual(rt.native_surplus_power(
            datetime.now(timezone.utc))[0], 2.5)
        sources["sensor.meter_live"].state = "unavailable"
        self.assertIsNone(rt.native_surplus_power(
            datetime.now(timezone.utc))[0])
        self.assertEqual(rt.executor._physical_budget(
            rt.configuration["chargers"][0],
            datetime.now(timezone.utc), 2.0, None,
        ), "NATIVE_SOLAR_SOURCE_UNQUALIFIED")
        self.assertEqual(calls.calls, [])

    async def test_owned_sessions_added_back_only_once_to_live_grid_surplus(self):
        rt, sources, services = rig()
        ctl = rt.configuration["controller"]
        ctl["solar_source_kind"] = "grid_export"
        ctl["grid_power_direction"] = "import_positive"
        ctl["grid_power_entity"] = "sensor.grid_meter"
        sources["sensor.grid_meter"] = state("-500", "W")
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        # The charger is delivering 1.6kW and grid currently exports 0.5kW.
        # Solar budget for this ONE already-owned session is 2.1kW, not 0.5.
        source = rt.configuration["chargers"][0]
        self.assertEqual(source["control_owner"], "multicharge")
        value, quality = rt.native_surplus_power(datetime.now(timezone.utc))
        self.assertEqual(quality, "OK")
        self.assertAlmostEqual(value, 2.1)
        sources["sensor.grid_meter"].state = "0"
        sources["sensor.grid_meter"].last_updated = datetime.now(timezone.utc)
        self.assertAlmostEqual(rt.native_surplus_power(
            datetime.now(timezone.utc))[0], 1.6)
        # Import consumes part or all of the owned charging allowance.
        # With 1.6 kW owned draw and 1 kW net import only 0.6 kW of the
        # draw is supported by the reconstructed surplus.
        for direction, sign in (("import_positive", 1), ("export_positive", -1)):
            ctl["grid_power_direction"] = direction
            for watts, expected in ((1000, 0.6), (1600, 0.0), (5171, 0.0)):
                with self.subTest(direction=direction, watts=watts):
                    sources["sensor.grid_meter"].state = str(sign * watts)
                    now = datetime.now(timezone.utc)
                    sources["sensor.grid_meter"].last_updated = now
                    measured, quality = rt.native_surplus_power(now)
                    self.assertEqual(quality, "OK")
                    self.assertAlmostEqual(measured, expected)
        # A stale owned meter cannot be added back or treated as free kW.
        sources["sensor.actual_power"].last_updated = (
            datetime.now(timezone.utc) - timedelta(minutes=5)
        )
        result, reason = rt.native_surplus_power(datetime.now(timezone.utc))
        self.assertIsNone(result)
        self.assertEqual(reason, "OWNED_CHARGER_POWER_UNKNOWN")

    async def test_native_spot_price_cannot_be_billed_as_effective_session_cost(self):
        """Source-neutral Economy quotes are NOT all-in monetary evidence."""
        from multicharge_physical_execution_test.contracts import PriceSlot

        runtime, sources, services = rig()
        started = await runtime.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        sources["sensor.meter"].state = "5.5"
        sources["sensor.meter"].last_updated = datetime.now(timezone.utc)
        now = datetime.now(timezone.utc)
        runtime.price_slots = (PriceSlot(
            now - timedelta(hours=1), now + timedelta(hours=1),
            -0.04, "EUR", basis="spot",
        ),)
        runtime.observations["sources"]["tariff_quality"] = "OK"
        finished = await runtime.executor.execute("evse", "stop")
        self.assertEqual(finished["status"], "confirmed")
        result = runtime.executor.completed_sessions()[-1]
        self.assertAlmostEqual(result["actual_energy_kwh"], 0.5)
        self.assertIsNone(result["cost"])
        self.assertIsNone(result["currency"])
        self.assertEqual(result["cost_quality"], "unknown")
        self.assertTrue(result["physical_stop_confirmed"])

    async def test_direct_native_evse_enum_connected_status_controls_real_executor(self):
        """No site template: the guarded sole executor reads native raw status."""
        runtime, sources, services = rig()
        charger = runtime.configuration["chargers"][0]
        charger["connected_entity"] = "sensor.native_charger_state"
        charger["connected_states"] = ["charging", "preparing"]
        charger["disconnected_states"] = ["available"]
        sources["sensor.native_charger_state"] = state("Charging")
        runtime.executor._plug_confirmations.clear()
        self.assertEqual(
            runtime.executor.confirm_current_connection("evse")["status"],
            "confirmed",
        )
        runtime.refresh()
        self.assertEqual(
            (await runtime.executor.execute("evse", "start"))["status"],
            "confirmed",
        )
        self.assertEqual(
            (await runtime.executor.execute("evse", "stop"))["status"],
            "confirmed",
        )
        before = len(services.calls)
        sources["sensor.native_charger_state"].state = "Available"
        sources["sensor.native_charger_state"].last_updated = datetime.now(timezone.utc)
        sources["sensor.native_charger_state"].last_changed = datetime.now(timezone.utc)
        runtime.refresh()
        rejected = await runtime.executor.execute("evse", "start")
        self.assertEqual(rejected["reason"], "PHYSICAL_CONNECTION_UNVERIFIED")
        self.assertEqual(len(services.calls), before)

    async def test_current_plug_confirmation_survives_witnessed_substate_not_replug(self):
        """Only an ordered HA positive->positive event can retain the same plug."""
        runtime, sources, services = rig()
        charger = runtime.configuration["chargers"][0]
        charger["connected_entity"] = "sensor.native_charger_state"
        charger["connected_states"] = ["preparing", "charging"]
        charger["disconnected_states"] = ["available"]
        original = state("Preparing")
        sources["sensor.native_charger_state"] = original
        runtime.refresh()
        record = runtime.executor.confirm_current_connection("evse")
        self.assertEqual(record["status"], "confirmed")
        first_epoch = record["connected_at"]

        charging = state("Charging")
        sources["sensor.native_charger_state"] = charging
        # Same plug: genuine HA event carries both the previous and new
        # qualified physical states, even when scheduled refresh is delayed.
        runtime.executor.observe_connection_event(charger, original, charging)
        runtime.refresh()
        kept = runtime.executor.connection_confirmation(
            charger, datetime.now(timezone.utc)
        )
        self.assertIsNotNone(kept)
        self.assertEqual(kept["connected_at"], first_epoch)

        # Two physical transitions can happen before the next refresh.
        available = state("Available")
        preparing_again = state("Preparing")
        sources["sensor.native_charger_state"] = preparing_again
        runtime.executor.observe_connection_event(charger, charging, available)
        runtime.executor.observe_connection_event(charger, available, preparing_again)
        runtime.refresh()
        new_plug = runtime.executor.connection_confirmation(charger, datetime.now(timezone.utc))
        self.assertIsNotNone(new_plug)
        self.assertNotEqual(new_plug["connected_at"], first_epoch)
        self.assertEqual(new_plug["basis"], "user_assignment")
        self.assertEqual(services.calls, [])

    async def test_unwitnessed_native_substate_jump_never_retains_vehicle_identity(self):
        """A raw snapshot change alone cannot prove no unplug occurred."""
        runtime, sources, services = rig()
        charger = runtime.configuration["chargers"][0]
        charger["connected_entity"] = "sensor.native_charger_state"
        charger["connected_states"] = ["preparing", "charging"]
        charger["disconnected_states"] = ["available"]
        sources["sensor.native_charger_state"] = state("Preparing")
        runtime.refresh()
        first = runtime.executor.connection_confirmation(charger, datetime.now(timezone.utc))
        sources["sensor.native_charger_state"] = state("Charging")
        # No witnessed transition: new idle epoch, never reuse old identity.
        runtime.refresh()
        current = runtime.executor.connection_confirmation(charger, datetime.now(timezone.utc))
        self.assertNotEqual(current["connected_at"], first["connected_at"])
        self.assertEqual(current["basis"], "user_assignment")
        self.assertEqual(services.calls, [])

    async def test_native_same_status_refresh_vs_provider_recreation(self):
        """Same raw label is continuous only when HA preserves last_changed."""
        runtime, sources, services = rig()
        charger = runtime.configuration["chargers"][0]
        charger["connected_entity"] = "sensor.native_status"
        charger["connected_states"] = ["charging", "preparing"]
        charger["disconnected_states"] = ["available"]
        original = state("Charging")
        original.last_changed = datetime.now(timezone.utc) - timedelta(seconds=4)
        sources["sensor.native_status"] = original
        runtime.refresh()
        first = runtime.executor.confirm_current_connection("evse")
        self.assertEqual(first["status"], "confirmed")

        # Ordinary attribute-only refresh keeps last_changed and may retain
        # the explicitly identified current plug; it creates no new session.
        reported = state("Charging")
        reported.last_changed = original.last_changed
        reported.last_updated = datetime.now(timezone.utc)
        sources["sensor.native_status"] = reported
        runtime.executor.observe_connection_event(charger, original, reported)
        runtime.refresh()
        self.assertIsNotNone(runtime.executor.connection_confirmation(
            charger, datetime.now(timezone.utc)
        ))

        # Recreated provider state with the same raw label but a NEW native
        # last_changed cannot prove uninterrupted physical connector identity.
        restarted = state("Charging")
        restarted.last_changed = original.last_changed + timedelta(seconds=2)
        restarted.last_updated = datetime.now(timezone.utc)
        sources["sensor.native_status"] = restarted
        runtime.executor.observe_connection_event(charger, reported, restarted)
        runtime.refresh()
        recreated = runtime.executor.connection_confirmation(charger, datetime.now(timezone.utc))
        self.assertNotEqual(recreated["connected_at"], first["connected_at"])
        self.assertEqual(recreated["basis"], "user_assignment")
        self.assertEqual(services.calls, [])

    async def test_manual_force_start_is_durably_held_across_restart(self):
        rt, states, services = rig()
        class MemoryStore:
            def __init__(self):
                self.data = None
            async def async_save(self, payload):
                self.data = payload

        store = MemoryStore()
        rt.attach_control_store(store, None)
        started = await rt.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        self.assertIn("car", store.data["inflight"])
        restarted = MultiChargeRuntime(rt.hass, rt.configuration)
        restarted.attach_control_store(store, store.data)
        self.assertIn("car", restarted.executor._inflight)
        # A restart cannot reuse previous connection identity as evidence.
        self.assertEqual(
            restarted.executor.confirm_current_connection("evse")["status"],
            "confirmed",
        )
        before = len(services.calls)
        states["switch.evse_control"].state = "off"
        states["sensor.actual_power"].state = "0"
        states["sensor.actual_power"].last_updated = datetime.now(timezone.utc)
        blocked = await restarted.executor.execute("evse", "start")
        self.assertEqual(blocked["reason"], "UNRESOLVED_PREVIOUS_CHARGE_INTENT")
        self.assertEqual(len(services.calls), before)

    async def test_interrupted_session_checkpoint_recovers_only_same_source_epoch(self):
        from copy import deepcopy
        rt, states, services = rig()
        started = await rt.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        snapshot = deepcopy(rt.executor.export_state())
        self.assertIn("evse", snapshot["interrupted_sessions"])
        states["sensor.meter"].state = "5.4"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        restored = MultiChargeRuntime(rt.hass, rt.configuration)
        restored.executor.restore_state(snapshot)
        self.assertFalse(restored.executor._sessions)
        self.assertIn("car", restored.executor._inflight)
        restored.refresh()
        self.assertEqual(restored.excluded["evse"], "UNRESOLVED_PREVIOUS_CHARGE_INTENT")
        await restored.executor.supervise()
        self.assertEqual([call[1] for call in services.calls], ["turn_on", "turn_off"])
        receipts = restored.executor.completed_sessions()
        self.assertEqual(len(receipts), 1)
        self.assertAlmostEqual(receipts[0]["actual_energy_kwh"], 0.4)
        self.assertNotIn("car", restored.executor._inflight)
        self.assertNotIn("evse", restored.executor._interrupted_sessions)

        # A new plug epoch cannot prove the previous vehicle consumed the
        # meter delta. Retain an explicitly unqualified intent receipt.
        rt2, states2, services2 = rig()
        self.assertEqual((await rt2.executor.execute("evse", "start"))["status"], "confirmed")
        snapshot2 = deepcopy(rt2.executor.export_state())
        states2["binary_sensor.cable"].last_changed = datetime.now(timezone.utc)
        restarted = MultiChargeRuntime(rt2.hass, rt2.configuration)
        restarted.executor.restore_state(snapshot2)
        restarted.refresh()
        await restarted.executor.supervise()
        self.assertEqual([call[1] for call in services2.calls], ["turn_on", "turn_off"])
        receipts = restarted.executor.completed_sessions()
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0]["continuity_quality"], "unknown")
        self.assertIsNone(receipts[0]["actual_energy_kwh"])
        self.assertIsNone(receipts[0]["duration_minutes"])
        self.assertFalse(receipts[0]["physical_stop_confirmed"])
        self.assertNotIn("car", restarted.executor._inflight)
        self.assertNotIn("evse", restarted.executor._interrupted_sessions)
        self.assertEqual((await restarted.executor.execute("evse", "start"))["reason"],
                         "ASSET_MEASURED_PROGRESS_UNAVAILABLE")
        restarted.configuration["assets"][0]["requested_kwh"] = 2
        restarted.refresh()
        self.assertEqual((await restarted.executor.execute("evse", "start"))["status"], "confirmed")

    async def test_recreated_native_epochs_soc_replans_after_verified_idle(self):
        rt, states, services = rig()
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset.update(target_soc=80, capacity_kwh=40, charge_efficiency=0.9,
                     soc_entity="sensor.car_soc")
        states["sensor.car_soc"] = state(40, "%")
        rt.refresh()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        snapshot = rt.executor.export_state()
        # Native integration recreated its state on restart; old physical
        # interval continuity is NOT known. STOP is already independently idle.
        states["switch.evse_control"] = state("off")
        states["sensor.actual_power"] = state(0, "W")
        states["binary_sensor.cable"] = state("on")
        states["sensor.car_soc"] = state(50, "%")
        for row in states.values():
            row.last_updated = row.last_changed = datetime.now(timezone.utc)
        new = MultiChargeRuntime(rt.hass, rt.configuration)
        new.executor.restore_state(snapshot)
        new.refresh()
        await new.executor.supervise()
        self.assertNotIn("car", new.executor._inflight)
        self.assertEqual(new.executor.completed_sessions()[0]["continuity_quality"], "unknown")
        self.assertEqual((await new.executor.execute("evse", "start"))["status"], "confirmed")

    async def test_manual_force_start_fails_closed_when_intent_persistence_fails(self):
        rt, sources, services = rig()
        class RejectingStore:
            async def async_save(self, payload):
                raise OSError("storage unavailable")
        rt.attach_control_store(RejectingStore(), None)
        result = await rt.executor.execute("evse", "start")
        self.assertEqual(result["reason"], "MANUAL_INTENT_NOT_PERSISTED")
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(services.calls, [])
        self.assertFalse(rt.executor._persistence_verified)

    async def test_transient_store_failure_recovers_without_user_or_replaying_command(self):
        from unittest.mock import patch
        rt, sources, services = rig(mode="Automatic")

        class RecoveringStore:
            def __init__(self):
                self.calls = 0
                self.available = False
                self.data = None

            async def async_save(self, payload):
                self.calls += 1
                if not self.available:
                    raise OSError("temporary storage outage")
                self.data = payload

        store = RecoveringStore()
        rt.attach_control_store(store, None)
        # Same initial mapping-write failure as native setup.
        with patch("multicharge_physical_execution_test.runtime.monotonic", return_value=100):
            self.assertFalse(await rt.persist_control_state())
            rt.executor._persistence_verified = False
            await rt.executor.supervise()
            self.assertEqual(store.calls, 1)
            self.assertFalse(rt.executor._persistence_verified)
        store.available = True
        with patch("multicharge_physical_execution_test.runtime.monotonic", return_value=160):
            await rt.executor.supervise()
        self.assertTrue(rt.executor._persistence_verified)
        self.assertFalse(rt._control_write_failed)
        self.assertEqual(store.data["inflight"], {})
        self.assertEqual(services.calls, [])
        # No user confirmation or replay: normal eligible quarter owns START.
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=(at.minute // 15) * 15, second=0, microsecond=0)
        for source in sources.values():
            source.last_updated = quarter + timedelta(seconds=1)
        rt.refresh(quarter)
        await rt.executor.advance_plan(quarter)
        self.assertEqual([row[1] for row in services.calls], ["turn_on"])
        self.assertIn("car", store.data["inflight"])

    async def test_transient_store_read_preserves_original_and_recovers(self):
        from copy import deepcopy
        from unittest.mock import patch
        rt, _, services = rig(mode="Automatic")
        snapshot = rt.executor.export_state()
        snapshot["paused"] = ["evse"]
        snapshot["completed"] = {"car": "previous-completion"}
        original = deepcopy(snapshot)

        class DeferredStore:
            def __init__(self):
                self.available = False
                self.reads = 0
                self.saved = []

            async def async_load(self):
                self.reads += 1
                if not self.available:
                    raise OSError("temporary read outage")
                return deepcopy(original)

            async def async_save(self, payload):
                self.saved.append(deepcopy(payload))

        store = DeferredStore()
        with patch(ROOT + ".runtime.monotonic", return_value=100):
            rt.defer_control_store_read(store)
            self.assertFalse(await rt.persist_control_state())
            await rt.executor.supervise()
        self.assertEqual(store.reads, 0)
        self.assertEqual(store.saved, [])
        self.assertFalse(rt.executor._persistence_verified)
        with patch(ROOT + ".runtime.monotonic", return_value=160):
            await rt.executor.supervise()
        self.assertEqual(store.reads, 1)
        self.assertEqual(store.saved, [])
        store.available = True
        with patch(ROOT + ".runtime.monotonic", return_value=220):
            await rt.executor.supervise()
        self.assertTrue(rt.executor._persistence_verified)
        self.assertFalse(rt._control_read_failed)
        self.assertEqual(store.saved[-1]["paused"], ["evse"])
        self.assertEqual(store.saved[-1]["completed"], original["completed"])
        self.assertEqual(services.calls, [])

    async def test_deferred_read_does_not_replace_corrupt_store(self):
        from unittest.mock import AsyncMock, patch
        rt, _, services = rig()
        store = SimpleNamespace(async_load=AsyncMock(return_value={"schema_major": -1}),
                                async_save=AsyncMock())
        with patch(ROOT + ".runtime.monotonic", return_value=100):
            rt.defer_control_store_read(store)
        with patch(ROOT + ".runtime.monotonic", return_value=160):
            await rt.executor.supervise()
        self.assertTrue(rt._control_restore_failed)
        self.assertFalse(rt.executor._persistence_verified)
        store.async_save.assert_not_called()
        self.assertEqual(services.calls, [])

    async def test_store_retry_never_overwrites_invalid_original_evidence(self):
        from unittest.mock import AsyncMock
        rt, _, services = rig()
        store = SimpleNamespace(async_save=AsyncMock())
        rt.attach_control_store(store, {"schema_major": 100})
        # Even if a transient-write signal exists, corrupt restore is authoritative.
        rt._control_write_failed = True
        await rt.executor.supervise()
        store.async_save.assert_not_called()
        self.assertFalse(rt.executor._persistence_verified)
        self.assertEqual(services.calls, [])

    async def test_charger_only_manual_intent_is_durable_until_measured_stop(self):
        rt, sources, services = rig()
        rt.configuration["chargers"][0].pop("asset")
        rt.refresh()
        before = rt.executor.export_state()["inflight"]
        self.assertEqual(before, {})
        started = await rt.executor.execute(
            "evse", "start", manual_request={"energy_kwh": 2.0}
        )
        self.assertEqual(started["status"], "confirmed")
        key = "charger:evse"
        self.assertIn(key, rt.executor.export_state()["inflight"])
        restored = MultiChargeRuntime(rt.hass, rt.configuration)
        restored.executor.restore_state(rt.executor.export_state())
        self.assertIn(key, restored.executor._inflight)
        sources["sensor.meter"].state = "6"
        sources["sensor.meter"].last_updated = datetime.now(timezone.utc)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"],
                         "confirmed")
        self.assertNotIn(key, rt.executor.export_state()["inflight"])
        self.assertEqual(rt.executor.completed_sessions()[-1]["actual_energy_kwh"],
                         1.0)

    async def test_resident_start_stop_auto_preserves_global_strategy(self):
        rt, sources, services = rig(mode="Automatic")
        original = rt.configuration["assets"][0].copy()
        self.assertTrue(rt.executor.capabilities()["evse"]["resident_start_allowed"])
        result = await rt.executor.execute("evse", "manual_start",
                                           manual_request={"duration_minutes": 30})
        self.assertEqual(result["status"], "confirmed", result)
        self.assertEqual(rt.executor.capabilities()["evse"]["control_mode"], "Manual")
        self.assertEqual(rt.executor.session_snapshot()["evse"]["requested_duration_minutes"], 30)
        self.assertEqual(rt.configuration["controller"]["mode"], "Automatic")
        self.assertEqual(rt.configuration["assets"][0], original)
        self.assertEqual((await rt.executor.execute("evse", "manual_stop"))["status"], "confirmed")
        self.assertEqual(sources["switch.evse_control"].state, "off")
        self.assertEqual(rt.executor.capabilities()["evse"]["control_mode"], "Stopped")
        stored = rt.executor.export_state()
        self.assertEqual(stored["paused"], ["evse"])
        restored, _, calls = rig(mode="Automatic")
        restored.executor.restore_state(stored)
        self.assertEqual(restored.executor.capabilities()["evse"]["control_mode"], "Stopped")
        self.assertEqual((await restored.executor.execute("evse", "auto"))["status"], "confirmed")
        self.assertEqual(calls.calls, [])
        self.assertEqual(restored.executor.capabilities()["evse"]["control_mode"], "Automatic")

    async def test_resident_default_duration_without_asset(self):
        rt, sources, services = rig(mode="Automatic")
        charger = rt.configuration["chargers"][0]
        charger.pop("asset", None)
        charger.pop("dedicated_asset_id", None)
        rt.refresh()
        cap = rt.executor.capabilities()["evse"]
        self.assertEqual(cap["resident_default_kind"], "duration")
        self.assertEqual(cap["resident_default_reason"], "READY")
        result = await rt.executor.execute("evse", "manual_start")
        self.assertEqual(result["status"], "confirmed", result)
        self.assertEqual(rt.executor.session_snapshot()["evse"]["requested_duration_minutes"],
                         cap["resident_duration_default_minutes"])
        self.assertEqual([call[1] for call in services.calls], ["turn_on"])

    async def test_resident_default_completed_soc_starts_bounded_manual_session(self):
        rt, sources, services = rig(mode="Automatic")
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset.update(soc_entity="sensor.soc", target_soc=90,
                     capacity_kwh=20, charge_efficiency=0.9)
        sources["sensor.soc"] = state(92, "%")
        rt.refresh()
        original = asset.copy()
        cap = rt.executor.capabilities()["evse"]
        self.assertEqual(cap["resident_goal_reasons"]["goal"], "TARGET_ALREADY_MET")
        self.assertEqual(cap["resident_default_kind"], "duration")
        self.assertEqual(cap["resident_default_reason"], "READY")
        outcome = await rt.executor.execute("evse", "manual_start")
        self.assertEqual(outcome["status"], "confirmed", outcome)
        self.assertEqual(rt.executor.session_snapshot()["evse"]["requested_duration_minutes"],
                         cap["resident_duration_default_minutes"])
        self.assertEqual(asset, original)
        self.assertEqual(rt.configuration["controller"]["mode"], "Automatic")
        self.assertEqual([call[1] for call in services.calls], ["turn_on"])

    async def test_restored_soc_blocks_native_default_start_until_real_report(self):
        for value in (50, 92):
            with self.subTest(value=value):
                rt, sources, services = rig(mode="Automatic")
                asset = rt.configuration["assets"][0]
                asset.pop("requested_kwh")
                asset.update(soc_entity="sensor.soc", target_soc=90,
                             capacity_kwh=20, charge_efficiency=0.9)
                sources["sensor.soc"] = state(value, "%")
                sources["sensor.soc"].attributes["restored"] = True
                sources["sensor.soc"].last_reported = datetime.now(timezone.utc)
                rt = MultiChargeRuntime(rt.hass, rt.configuration)
                rt.refresh()
                cap = rt.executor.capabilities()["evse"]
                self.assertEqual(cap["resident_default_kind"], "goal")
                self.assertNotEqual(cap["resident_default_reason"], "READY")
                outcome = await rt.executor.execute("evse", "manual_start")
                self.assertEqual(outcome["status"], "rejected", outcome)
                self.assertEqual(services.calls, [])
                sources["sensor.soc"].attributes.pop("restored")
                rt.refresh()
                cap = rt.executor.capabilities()["evse"]
                self.assertEqual(cap["resident_default_kind"], "duration" if value == 92 else "goal")
                self.assertEqual(cap["resident_default_reason"], "READY")

    async def test_stale_soc_allows_explicit_bounded_start_without_changing_goal(self):
        rt, sources, services = rig(mode="Automatic")
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset.update(soc_entity="sensor.soc", target_soc=80,
                     capacity_kwh=20, charge_efficiency=0.9)
        sources["sensor.soc"] = state(40, "%")
        sources["sensor.soc"].last_updated -= timedelta(hours=3)
        rt.refresh()
        original = asset.copy()
        cap = rt.executor.capabilities()["evse"]
        self.assertEqual(cap["resident_goal_reasons"]["duration"], "READY")
        self.assertNotEqual(cap["resident_default_reason"], "READY")
        self.assertTrue(cap["resident_start_allowed"])
        denied = await rt.executor.execute("evse", "manual_start")
        self.assertEqual(denied["status"], "rejected")
        self.assertFalse(services.calls)
        started = await rt.executor.execute("evse", "manual_start",
                                            manual_request={"duration_minutes": 30})
        self.assertEqual(started["status"], "confirmed", started)
        self.assertEqual(rt.configuration["assets"][0], original)
        stopped = await rt.executor.execute("evse", "manual_stop")
        self.assertEqual(stopped["status"], "confirmed", stopped)
        self.assertEqual(sources["switch.evse_control"].state, "off")

    async def test_resident_default_completed_soc_does_not_override_unknown_or_disconnected(self):
        for soc, connected in (("unavailable", "on"), (92, "off")):
            with self.subTest(soc=soc, connected=connected):
                rt, sources, services = rig(mode="Automatic")
                asset = rt.configuration["assets"][0]
                asset.pop("requested_kwh")
                asset.update(soc_entity="sensor.soc", target_soc=90,
                             capacity_kwh=20, charge_efficiency=0.9)
                sources["sensor.soc"] = state(soc, "%")
                sources["binary_sensor.cable"] = state(connected)
                rt.refresh()
                cap = rt.executor.capabilities()["evse"]
                self.assertNotEqual(cap["resident_default_reason"], "READY")
                outcome = await rt.executor.execute("evse", "manual_start")
                self.assertEqual(outcome["status"], "rejected", outcome)
                self.assertEqual(services.calls, [])

    async def test_resident_default_does_not_replace_blocked_configured_goal(self):
        rt, sources, services = rig(mode="Automatic")
        sources["sensor.meter"].state = "unavailable"
        rt.refresh()
        cap = rt.executor.capabilities()["evse"]
        self.assertEqual(cap["resident_default_kind"], "goal")
        self.assertNotEqual(cap["resident_default_reason"], "READY")
        self.assertEqual(cap["resident_goal_reasons"]["duration"], "READY")
        result = await rt.executor.execute("evse", "manual_start")
        self.assertEqual(result["status"], "rejected", result)
        self.assertEqual(services.calls, [])

    async def test_resident_manual_goal_and_auto_active_stop(self):
        rt, sources, services = rig(mode="Automatic")
        result = await rt.executor.execute("evse", "manual_start")
        self.assertEqual(result["status"], "confirmed", result)
        self.assertEqual(rt.executor.session_snapshot()["evse"]["requested_kwh"], 1.0)
        result = await rt.executor.execute("evse", "auto")
        self.assertEqual(result["status"], "confirmed", result)
        self.assertEqual(sources["switch.evse_control"].state, "off")
        self.assertEqual(rt.executor.capabilities()["evse"]["control_mode"], "Automatic")

    async def test_resident_manual_start_from_stopped_and_finite_completion(self):
        rt, sources, services = rig(mode="Automatic")
        self.assertEqual((await rt.executor.execute("evse", "manual_stop"))["status"], "confirmed")
        result = await rt.executor.execute("evse", "manual_start",
                                           manual_request={"duration_minutes": 1})
        self.assertEqual(result["status"], "confirmed", result)
        self.assertTrue(rt.executor.capabilities()["evse"]["paused"])
        self.assertFalse(rt.executor.capabilities()["evse"]["automation_enabled"])
        self.assertTrue(rt.executor.capabilities()["evse"]["resident_manual_active"])
        await rt.executor.supervise()
        self.assertEqual(sources["switch.evse_control"].state, "on")
        rt.executor._sessions["evse"]["hard_stop_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
        await rt.executor.supervise()
        self.assertEqual(sources["switch.evse_control"].state, "off")
        self.assertEqual(rt.executor.capabilities()["evse"]["control_mode"], "Stopped")

    async def test_resident_manual_completion_keeps_automatic_enabled(self):
        rt, sources, services = rig(mode="Automatic")
        result = await rt.executor.execute("evse", "manual_start",
                                           manual_request={"duration_minutes": 1})
        self.assertEqual(result["status"], "confirmed", result)
        cap = rt.executor.capabilities()["evse"]
        self.assertTrue(cap["automation_enabled"])
        self.assertTrue(cap["resident_manual_active"])
        rt.executor._sessions["evse"]["hard_stop_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
        await rt.executor.supervise()
        self.assertEqual(sources["switch.evse_control"].state, "off")
        cap = rt.executor.capabilities()["evse"]
        self.assertTrue(cap["automation_enabled"])
        self.assertFalse(cap["resident_manual_active"])
        self.assertEqual(cap["control_mode"], "Automatic")
        self.assertEqual(rt.executor.export_state()["paused"], [])
        self.assertEqual([c[1] for c in services.calls], ["turn_on", "turn_off"])

    async def test_return_auto_during_manual_with_prior_hold_releases_after_stop(self):
        rt, sources, services = rig(mode="Automatic")
        self.assertEqual((await rt.executor.execute("evse", "manual_stop"))["status"], "confirmed")
        result = await rt.executor.execute("evse", "manual_start",
                                           manual_request={"duration_minutes": 30})
        self.assertEqual(result["status"], "confirmed", result)
        self.assertFalse(rt.executor.capabilities()["evse"]["automation_enabled"])
        result = await rt.executor.execute("evse", "auto")
        self.assertEqual(result["status"], "confirmed", result)
        self.assertEqual(sources["switch.evse_control"].state, "off")
        self.assertEqual(rt.executor.export_state()["paused"], [])
        self.assertTrue(rt.executor.capabilities()["evse"]["automation_enabled"])

    async def test_adjust_resident_session_preserves_identity_and_meter(self):
        rt, sources, services = rig(mode="Automatic")
        original = rt.configuration["assets"][0].copy()
        result = await rt.executor.execute("evse", "manual_start", manual_request={"duration_minutes": 30})
        self.assertEqual(result["status"], "confirmed", result)
        before = rt.executor.session_snapshot()["evse"]
        sources["sensor.meter"].state = "5.25"
        sources["sensor.meter"].last_updated = datetime.now(timezone.utc)
        request = {"session_started_at": before["started_at"], "energy_kwh": 1.5}
        result = await rt.executor.execute("evse", "manual_adjust", manual_request=request)
        self.assertEqual(result["status"], "confirmed", result)
        after = rt.executor.session_snapshot()["evse"]
        self.assertEqual(after["started_at"], before["started_at"])
        self.assertEqual(after["intent_key"], before["intent_key"])
        self.assertEqual(after["starting_energy_kwh"], before["starting_energy_kwh"])
        self.assertEqual(after["actual_energy_kwh"], 0.25)
        self.assertEqual(after["requested_kwh"], 1.5)
        self.assertEqual(rt.configuration["assets"][0], original)
        self.assertEqual([x[1] for x in services.calls], ["turn_on"])
        stale = await rt.executor.execute("evse", "manual_adjust",
            manual_request={"session_started_at": "stale", "duration_minutes": 60})
        self.assertEqual(stale["status"], "rejected")
        rejected = await rt.executor.execute("evse", "manual_adjust",
            manual_request={"session_started_at": before["started_at"], "cost_amount": 5, "currency": "EUR"})
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(rt.executor.session_snapshot()["evse"]["requested_kwh"], 1.5)
        configured = await rt.executor.execute("evse", "manual_adjust",
            manual_request={"session_started_at": before["started_at"], "use_asset_goal": True})
        self.assertEqual(configured["status"], "confirmed", configured)
        self.assertEqual(rt.executor.session_snapshot()["evse"]["requested_kwh"], original["requested_kwh"])
        self.assertEqual(rt.executor.session_snapshot()["evse"]["actual_energy_kwh"], 0.25)
        self.assertEqual(rt.configuration["assets"][0], original)
        stopped = await rt.executor.execute("evse", "manual_adjust",
            manual_request={"session_started_at": before["started_at"], "energy_kwh": 0.2})
        self.assertEqual(stopped["status"], "confirmed", stopped)
        self.assertEqual([x[1] for x in services.calls], ["turn_on", "turn_off"])
        self.assertEqual(len(rt.executor.completed_sessions()), 1)

    async def test_resident_manual_restart_holds_auto_until_reconciled(self):
        rt, sources, _ = rig(mode="Automatic")
        result = await rt.executor.execute("evse", "manual_start",
                                           manual_request={"duration_minutes": 30})
        self.assertEqual(result["status"], "confirmed", result)
        original = rt.executor.session_snapshot()["evse"]
        result = await rt.executor.execute("evse", "manual_adjust",
            manual_request={"session_started_at": original["started_at"], "duration_minutes": 60})
        self.assertEqual(result["status"], "confirmed", result)
        snapshot = rt.executor.export_state()
        checkpoint = snapshot["interrupted_sessions"]["evse"]["session"]
        self.assertEqual(checkpoint["started_at"], original["started_at"])
        self.assertEqual(checkpoint["intent_key"], original["intent_key"])
        self.assertEqual(checkpoint["requested_duration_minutes"], 60)
        restored, observed, services = rig(mode="Automatic")
        restored.executor.restore_state(snapshot)
        self.assertEqual(restored.executor.export_state()["interrupted_sessions"]["evse"]["session"], checkpoint)
        self.assertFalse(restored.executor.capabilities()["evse"]["paused"])
        self.assertIsNone(restored.executor.capabilities()["evse"]["automation_enabled"])
        self.assertFalse(restored.executor.capabilities()["evse"]["auto_allowed"])
        self.assertEqual(restored.executor.session_snapshot(), {})
        self.assertEqual(services.calls, [])
        result = await restored.executor.execute("evse", "auto")
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(services.calls, [])

    async def test_resident_manual_reserves_other_charger_capacity(self):
        rt, sources, services = rig(mode="Automatic")
        cfg = rt.configuration
        cfg["assets"].append({"id": "other_car", "name": "Other car", "kind": "car", "requested_kwh": 1.0})
        cfg["chargers"].append({**cfg["chargers"][0], "id": "other", "name": "Other",
            "asset": "other_car", "dedicated_asset_id": "other_car", "control_entity": "switch.other",
            "connected_entity": "binary_sensor.other", "power_entity": "sensor.other_power",
            "energy_entity": "sensor.other_meter"})
        sources.update({"switch.other": state("off"), "binary_sensor.other": state("on"),
                        "sensor.other_power": state(0, "W"), "sensor.other_meter": state(0, "kWh")})
        rt.configuration = validate_configuration(cfg)
        rt.refresh()
        result = await rt.executor.execute("evse", "manual_start",
                                           manual_request={"duration_minutes": 60})
        self.assertEqual(result["status"], "confirmed", result)
        end = rt.executor._sessions["evse"]["hard_stop_at"]
        slots = rt.assessment.plan.slots
        self.assertFalse(any(slot.charger_uid == "evse" for slot in slots))
        self.assertFalse(any(slot.start < end for slot in slots))
        self.assertTrue(any(slot.charger_uid == "other" for slot in slots))
        self.assertEqual([call[1] for call in services.calls], ["turn_on"])

    async def test_resident_adjust_current_increase_uses_native_readback_and_caps(self):
        rt, sources, services = rig(mode="Automatic", group_kw=3.6)
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.6,
                       voltage_v=230, min_current_a=6, max_current_a=16,
                       current_step_a=1, dedicated_asset_id="car",
                       current_control_entity="number.charge_limit",
                       current_readback_entity="sensor.actual_current")
        native = state(6, "A")
        native.attributes.update(min=6, max=16, step=1)
        sources["number.charge_limit"] = native
        sources["sensor.actual_current"] = state(0, "A")
        rt.configuration = validate_configuration(rt.configuration)
        rt.refresh()
        started = await rt.executor.execute("evse", "manual_start",
            manual_request={"duration_minutes": 30}, current_a=10)
        self.assertEqual(started["status"], "confirmed", started)
        before = rt.executor.session_snapshot()["evse"]
        request = {"session_started_at": before["started_at"], "duration_minutes": 60}
        changed = await rt.executor.execute("evse", "manual_adjust", manual_request=request, current_a=12)
        self.assertEqual(changed["status"], "confirmed", changed)
        after = rt.executor.session_snapshot()["evse"]
        self.assertEqual(after["started_at"], before["started_at"])
        self.assertEqual(after["target_current_a"], 12)
        self.assertEqual(after["requested_duration_minutes"], 60)
        rejected = await rt.executor.execute("evse", "manual_adjust", manual_request=request, current_a=16)
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 12)
        self.assertEqual([x[1] for x in services.calls], ["set_value", "turn_on", "set_value"])

    async def test_failed_protective_stop_after_current_timeout_is_not_reported_sent(self):
        rt, sources, services = rig(group_kw=4)
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.68, voltage_v=230,
                       min_current_a=6, max_current_a=16, current_step_a=1,
                       current_control_entity="number.charge_limit",
                       current_readback_entity="sensor.actual_current")
        native = state(6, "A")
        native.attributes.update(min=6, max=16, step=1)
        sources["number.charge_limit"] = native
        sources["sensor.actual_current"] = state(0, "A")
        rt.configuration = validate_configuration(rt.configuration)
        rt.refresh()
        started = await rt.executor.execute("evse", "start", current_a=6)
        self.assertEqual(started["status"], "confirmed", started)

        async def unconfirmed_current_and_failed_stop(domain, service, data, **kwargs):
            services.calls.append((domain, service, dict(data), True, None))
            if service == "turn_off":
                raise RuntimeError("native STOP delivery failed")

        services.async_call = unconfirmed_current_and_failed_stop
        outcome = await rt.executor.execute("evse", "set_current", current_a=10,
                                             readback_seconds=0)
        self.assertEqual(outcome["status"], "execution_unknown", outcome)
        self.assertEqual(outcome["reason"], "CURRENT_READBACK_TIMEOUT;PROTECTIVE_STOP_UNCONFIRMED")
        self.assertEqual(sources["switch.evse_control"].state, "on")
        self.assertEqual([call[1] for call in services.calls][-2:], ["set_value", "turn_off"])
        self.assertFalse(rt.executor._current_pending)

    async def test_stop_preempts_resident_adjust_checkpoint(self):
        rt, states, services = rig(mode="Automatic")
        started = await rt.executor.execute("evse", "manual_start",
            manual_request={"duration_minutes": 30})
        self.assertEqual(started["status"], "confirmed", started)
        before = rt.executor.session_snapshot()["evse"]
        entered, release = asyncio.Event(), asyncio.Event()
        original = rt.persist_control_state
        first = True
        async def blocked_save():
            nonlocal first
            if first:
                first = False
                entered.set()
                await release.wait()
            return await original()
        rt.persist_control_state = blocked_save
        adjust = asyncio.create_task(rt.executor.execute("evse", "manual_adjust",
            manual_request={"session_started_at": before["started_at"], "duration_minutes": 60}))
        await asyncio.wait_for(entered.wait(), timeout=1)
        stop = asyncio.create_task(rt.executor.execute("evse", "manual_stop"))
        await asyncio.sleep(0)
        release.set()
        changed, stopped = await asyncio.gather(adjust, stop)
        self.assertEqual(changed["status"], "execution_unknown", changed)
        self.assertEqual(stopped["status"], "confirmed", stopped)
        self.assertFalse(rt.executor.session_snapshot())
        self.assertEqual(states["switch.evse_control"].state, "off")
        self.assertEqual(sum(call[1] == "turn_on" for call in services.calls), 1)
        self.assertFalse(rt.executor._current_pending)
        self.assertFalse(rt.executor._stop_requested)

    async def test_resident_manual_current_ceiling_is_session_local(self):
        rt, sources, services = rig(mode="Automatic", group_kw=3.6)
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.6,
                       voltage_v=230, min_current_a=6, max_current_a=16,
                       current_step_a=1, dedicated_asset_id="car",
                       current_control_entity="number.charge_limit",
                       current_readback_entity="sensor.actual_current")
        native = state(6, "A")
        native.attributes.update(min=6, max=16, step=1)
        sources["number.charge_limit"] = native
        sources["sensor.actual_current"] = state(0, "A")
        rt.configuration = validate_configuration(rt.configuration)
        rt.refresh()
        result = await rt.executor.execute("evse", "manual_start",
            manual_request={"duration_minutes": 30}, current_a=10)
        self.assertEqual(result["status"], "confirmed", result)
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 10)
        self.assertEqual(rt.configuration["chargers"][0]["max_current_a"], 16)
        self.assertEqual(services.calls[0][2]["value"], 10)

    async def test_utility_stale_sources_do_not_claim_equipment_fault(self):
        rt, sources, _ = rig(mode="Automatic")
        charger = rt.configuration["chargers"][0]
        charger.pop("asset")
        charger.pop("dedicated_asset_id", None)
        old = datetime.now(timezone.utc) - timedelta(hours=1)
        for name in ("binary_sensor.cable", "sensor.actual_power"):
            sources[name].last_updated = old
            sources[name].last_changed = old
        rt.refresh()
        cap = rt.executor.capabilities()["evse"]
        self.assertEqual(cap["resident_goal_reasons"]["duration"], "READY")
        self.assertNotEqual(rt.charger_states()["evse"]["operational_status"]["status"], "problem")
        self.assertEqual(rt.charger_states()["evse"]["connection_state"], "unknown")

    async def test_resident_assigned_on_off_duration_without_optional_sources(self):
        rt, sources, services = rig(mode="Automatic")
        charger = rt.configuration["chargers"][0]
        for field in ("connected_entity", "power_entity", "energy_entity", "dedicated_asset_id"):
            charger.pop(field, None)
        rt.refresh()
        result = await rt.executor.execute("evse", "manual_start",
                                           manual_request={"duration_minutes": 20})
        self.assertEqual(result["status"], "confirmed", result)
        self.assertIsNone(result["measured_power_kw"])
        self.assertTrue(rt.executor.session_snapshot()["evse"]["duration_without_connection"])
        self.assertEqual((await rt.executor.execute("evse", "manual_stop"))["status"], "confirmed")
        self.assertEqual(rt.executor.completed_sessions()[-1]["asset_id"], "car")
        self.assertIsNone(rt.executor.completed_sessions()[-1]["actual_energy_kwh"])
        self.assertEqual((await rt.executor.execute("evse", "auto"))["status"], "confirmed")

    async def test_resident_manual_denied_off_external_and_capacity(self):
        for args in ({"mode": "Off"}, {"owner": "external", "commissioned": False}, {"group_kw": 0.5}):
            rt, _, services = rig(**args)
            result = await rt.executor.execute("evse", "manual_start",
                                               manual_request={"duration_minutes": 30})
            self.assertEqual(result["status"], "rejected", result)
            self.assertEqual(services.calls, [])

    async def test_pause_persists_hold_and_resume_never_starts_hardware(self):
        rt, sources, services = rig()
        outcome = await rt.executor.execute("evse", "pause")
        self.assertEqual(outcome["status"], "confirmed")
        self.assertTrue(rt.executor.capabilities()["evse"]["paused"])
        self.assertEqual(
            (await rt.executor.execute("evse", "start"))["reason"],
            "USER_PAUSED",
        )
        stored = rt.executor.export_state()
        self.assertEqual(stored["paused"], ["evse"])
        other, other_sources, other_services = rig()
        other.executor.restore_state(stored)
        self.assertTrue(other.executor.capabilities()["evse"]["paused"])
        self.assertEqual(other.executor.capabilities()["evse"]["start_allowed"], False)
        self.assertEqual(other_services.calls, [])
        resumed = await other.executor.execute("evse", "resume")
        self.assertEqual(resumed["status"], "confirmed")
        self.assertEqual(resumed["reason"], "PAUSE_RELEASED_NO_PHYSICAL_START")
        self.assertEqual(other_services.calls, [], "Resume must never energize")
        self.assertEqual(other.executor.export_state()["paused"], [])
        self.assertEqual(
            (await other.executor.execute("evse", "start"))["status"],
            "confirmed",
        )

    async def test_pause_physically_stops_and_preserves_measured_remaining_need(self):
        rt, sources, services = rig()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        sources["sensor.meter"].state = "5.4"
        sources["sensor.meter"].last_updated = datetime.now(timezone.utc)
        paused = await rt.executor.execute("evse", "pause")
        self.assertEqual(paused["status"], "confirmed")
        self.assertEqual(sources["switch.evse_control"].state, "off")
        self.assertEqual(rt.executor.completed_sessions()[-1]["actual_energy_kwh"], 0.4)
        self.assertEqual(rt.executor.measured_intent_usage(
            rt.configuration["assets"][0], rt.configuration["chargers"][0],
            None)["energy_kwh"], 0.4)
        self.assertEqual((await rt.executor.execute("evse", "resume"))["status"],
                         "confirmed")
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        self.assertAlmostEqual(
            rt.executor.session_snapshot()["evse"]["requested_kwh"], 0.6
        )

    async def test_failed_pause_stop_keeps_durable_hold_and_blocks_resume(self):
        rt, sources, services = rig()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        services.fail = True
        unknown = await rt.executor.execute("evse", "pause")
        self.assertEqual(unknown["status"], "execution_unknown")
        self.assertEqual(rt.executor.export_state()["paused"], ["evse"])
        self.assertEqual(
            (await rt.executor.execute("evse", "resume"))["reason"],
            "UNCONFIRMED_SESSION_CANNOT_RESUME",
        )
        before = len(services.calls)
        self.assertEqual(
            (await rt.executor.execute("evse", "start"))["status"], "rejected"
        )
        self.assertEqual(len(services.calls), before)

    async def test_pause_does_not_confirm_while_power_remains_high(self):
        """Switch OFF alone is never physical Pause / STOP readback."""
        rt, sources, services = rig()
        started = await rt.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        self.assertEqual(sources["switch.evse_control"].state, "on")

        async def switch_off_but_power_stays(domain, service, data, *,
                                            blocking, context):
            services.calls.append((domain, service, dict(data), blocking, context))
            self.assertEqual((domain, service), ("switch", "turn_off"))
            source = sources["switch.evse_control"]
            source.state = "off"
            source.last_updated = datetime.now(timezone.utc)
            # Independent physical meter still indicates an energized EVSE.
            power = sources["sensor.actual_power"]
            power.state = "1600"
            power.last_updated = datetime.now(timezone.utc)

        services.async_call = switch_off_but_power_stays
        paused = await rt.executor.execute(
            "evse", "pause", readback_seconds=0.05
        )
        self.assertEqual(paused["status"], "execution_unknown")
        self.assertIn("PHYSICAL_READBACK_TIMEOUT", paused["reason"])
        self.assertEqual(rt.executor.export_state()["paused"], ["evse"])
        self.assertIn("evse", rt.executor._quarantine)
        self.assertEqual(
            (await rt.executor.execute("evse", "resume"))["status"], "rejected"
        )
        self.assertTrue(
            any(action == "turn_off" for _, action, *_ in services.calls)
        )

    async def test_confirmed_stop_releases_physical_lock_but_unknown_energy_blocks_original_goal(self):
        rt, sources, services = rig()
        charger = rt.configuration["chargers"][0]
        asset = rt.configuration["assets"][0]
        key = rt.executor._intent_key(asset, charger, None)
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        rt.executor._inflight[asset["id"]] = key
        sources["sensor.meter"].state = "5.2"
        sources["sensor.meter"].last_updated = datetime.now(timezone.utc)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"],
                         "confirmed")
        self.assertNotIn(asset["id"], rt.executor._inflight)
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        rt.executor._inflight[asset["id"]] = key
        sources["sensor.meter"].state = "unknown"
        sources["sensor.meter"].last_updated = datetime.now(timezone.utc)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"],
                         "confirmed")
        self.assertNotIn(asset["id"], rt.executor._inflight)
        self.assertIsNone(rt.executor.completed_sessions()[-1]["actual_energy_kwh"])
        self.assertIsNone(rt.executor.measured_intent_usage(asset, charger, None)["energy_kwh"])
        self.assertEqual((await rt.executor.execute("evse", "start"))["reason"],
                         "ASSET_MEASURED_PROGRESS_UNAVAILABLE")

    async def test_receipts_beyond_ui_limit_preserve_original_intent_and_identity(self):
        rt, sources, _ = rig()
        asset = rt.configuration["assets"][0]
        charger = rt.configuration["chargers"][0]
        asset["requested_kwh"] = 1
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        sources["sensor.meter"].state = "5.8"
        sources["sensor.meter"].last_updated = datetime.now(timezone.utc)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"],
                         "confirmed")
        original = rt.executor.completed_sessions()[0]
        # Other real historical receipt identities must not evict progress
        # of the original still-valid finite intent.
        for index in range(205):
            a = datetime.now(timezone.utc)-timedelta(days=1, minutes=206-index)
            rt.executor._session_history.append({
                **original, "asset_id": "retired_car", "intent_key": "other",
                "started_at": a.isoformat(),
                "ended_at": (a+timedelta(seconds=30)).isoformat(),
            })
        snapshot = rt.executor.export_state()
        self.assertEqual(len(snapshot["sessions"]), 206)
        restored = MultiChargeRuntime(rt.hass, rt.configuration)
        restored.executor.restore_state(snapshot)
        self.assertTrue(restored.executor._persistence_verified)
        self.assertEqual(restored.executor.completed_sessions()[0], original)
        self.assertEqual(len(restored.executor.completed_sessions(limit=200)), 200)
        self.assertAlmostEqual(restored.executor.measured_intent_usage(
            asset, charger, None)["energy_kwh"], 0.8)
        self.assertEqual(restored.executor.export_state()["sessions"], snapshot["sessions"])

    async def test_verified_vehicle_energy_follows_asset_not_charger(self):
        rt, states, services = rig()
        asset = rt.configuration["assets"][0]
        asset["requested_kwh"] = 2.0
        charger = rt.configuration["chargers"][0]
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        states["sensor.meter"].state = "5.8"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"],
                         "confirmed")
        receipt = rt.executor.completed_sessions()[0]
        self.assertEqual(receipt["actual_energy_kwh"], 0.8)
        another = {**charger, "id": "replacement"}
        self.assertEqual(rt.executor._intent_key(asset, charger, None),
                         rt.executor._intent_key(asset, another, None))
        self.assertEqual(rt.executor.measured_intent_usage(
            asset, another, None)["energy_kwh"], 0.8)
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        self.assertAlmostEqual(
            rt.executor.session_snapshot()["evse"]["requested_kwh"], 1.2
        )

    async def test_unknown_prior_measured_energy_blocks_incorrect_replay(self):
        rt, states, services = rig()
        rt.configuration["assets"][0]["requested_kwh"] = 2.0
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        states["sensor.meter"].state = "unavailable"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"],
                         "confirmed")
        states["sensor.meter"].state = "6.2"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        reject = await rt.executor.execute("evse", "start")
        self.assertEqual(reject["reason"], "ASSET_MEASURED_PROGRESS_UNAVAILABLE")
        self.assertEqual([x[1] for x in services.calls], ["turn_on", "turn_off"])

    async def test_charger_only_measured_kwh_stops_and_keeps_asset_unattributed(self):
        rt, sources, services = rig()
        rt.configuration["chargers"][0].pop("asset")
        rt.refresh()
        self.assertTrue(rt.executor.capabilities()["evse"]["manual_one_off_allowed"])
        result = await rt.executor.execute(
            "evse", "start", manual_request={"energy_kwh": 2.0}
        )
        self.assertEqual(result["status"], "confirmed")
        self.assertIsNone(rt.executor.session_snapshot()["evse"]["asset_id"])
        sources["sensor.meter"].state = "7"
        sources["sensor.meter"].last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertEqual([x[1] for x in services.calls], ["turn_on", "turn_off"])
        completed = rt.executor.completed_sessions()
        self.assertEqual(len(completed), 1)
        self.assertIsNone(completed[0]["asset_id"])
        self.assertEqual(completed[0]["actual_energy_kwh"], 2.0)
        self.assertTrue(completed[0]["physical_stop_confirmed"])
        saved = rt.executor.export_state()
        rt2, _, _ = rig()
        rt2.executor.restore_state(saved)
        self.assertIsNone(rt2.executor.completed_sessions()[0]["asset_id"])

    async def test_charger_only_duration_without_meter_is_real_and_finite(self):
        rt, sources, services = rig()
        rt.configuration["chargers"][0].pop("asset")
        rt.configuration["chargers"][0].pop("energy_entity")
        rt.refresh()
        result = await rt.executor.execute(
            "evse", "start", manual_request={"duration_minutes": 30}
        )
        self.assertEqual(result["status"], "confirmed")
        rt.executor._sessions["evse"]["started_at"] -= timedelta(minutes=31)
        await rt.executor.supervise()
        self.assertEqual([x[1] for x in services.calls], ["turn_on", "turn_off"])
        receipt = rt.executor.completed_sessions()[0]
        self.assertIsNone(receipt["asset_id"])
        self.assertIsNone(receipt["actual_energy_kwh"])
        self.assertEqual(receipt["energy_quality"], "unknown")

    async def test_utility_guest_duration_with_unknown_manual_connection_source(self):
        rt, sources, services = rig()
        charger = rt.configuration["chargers"][0]
        charger.pop("asset")
        charger["connected_entity"] = "sensor.manual_cable"
        sources["sensor.manual_cable"] = state("unknown")
        rt.refresh()
        outcome = await rt.executor.execute("evse", "start", manual_request={"duration_minutes": 10})
        self.assertEqual(outcome["status"], "confirmed")
        self.assertEqual(rt.charger_states()["evse"]["connection_state"], "unknown")
        await rt.executor.supervise()
        self.assertEqual(sources["switch.evse_control"].state, "on")
        sources["sensor.manual_cable"] = state("fault")
        await rt.executor.supervise()
        self.assertEqual(sources["switch.evse_control"].state, "off")
        self.assertEqual([c[1] for c in services.calls], ["turn_on", "turn_off"])

    async def test_expired_manual_presence_does_not_authorize_energy_goal(self):
        rt, sources, services = rig()
        charger = rt.configuration["chargers"][0]
        charger["connected_entity"] = "sensor.manual_cable"
        manual = state("manual_confirmed")
        manual.last_changed = datetime.now(timezone.utc)-timedelta(minutes=31)
        manual.last_reported = datetime.now(timezone.utc)
        sources["sensor.manual_cable"] = manual
        rt.refresh()
        self.assertIsNone(rt.executor.connection_confirmation(charger, datetime.now(timezone.utc)))
        self.assertEqual(rt.charger_states()["evse"]["connection_state"], "unknown")
        rejected = await rt.executor.execute("evse", "start")
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(services.calls, [])
        # The separately authorized resident finite on/off duration is still
        # supported without pretending that the relay proves presence.
        # The legacy one-off START is intentionally unassigned-only.
        outcome = await rt.executor.execute("evse", "manual_start",
                                           manual_request={"duration_minutes": 10})
        self.assertEqual(outcome["status"], "confirmed", outcome)
        self.assertEqual(rt.charger_states()["evse"]["connection_state"], "unknown")
        rt.executor._sessions["evse"]["started_at"] -= timedelta(minutes=11)
        await rt.executor.supervise()
        self.assertEqual([call[1] for call in services.calls], ["turn_on", "turn_off"])
        self.assertEqual(sources["switch.evse_control"].state, "off")

    async def test_assigned_guest_duration_without_optional_connection_or_meter(self):
        rt, sources, services = rig()
        charger = rt.configuration["chargers"][0]
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset["requested_duration_minutes"] = 20
        for field in ("connected_entity", "power_entity", "energy_entity"):
            charger.pop(field, None)
        rt.refresh()
        outcome = await rt.executor.execute("evse", "start")
        self.assertEqual(outcome["status"], "confirmed")
        self.assertEqual(rt.charger_states()["evse"]["connection_state"], "unknown")
        self.assertEqual(rt.charger_states()["evse"]["charging_session"], "unknown")
        await rt.executor.supervise()
        self.assertEqual(sources["switch.evse_control"].state, "on")
        rt.executor._sessions["evse"]["started_at"] -= timedelta(minutes=21)
        await rt.executor.supervise()
        self.assertEqual(sources["switch.evse_control"].state, "off")
        self.assertEqual([c[1] for c in services.calls], ["turn_on", "turn_off"])
        self.assertIsNone(rt.executor.completed_sessions()[-1]["actual_energy_kwh"])
        self.assertGreaterEqual(rt.executor.measured_intent_usage(asset, charger, None)["duration_minutes"], 20)
        self.assertEqual((await rt.executor.execute("evse", "start"))["reason"], "TARGET_ALREADY_MET")

    async def test_guest_switch_only_automatic_bounded_duration_and_truthful_receipt(self):
        rt, sources, services = rig(mode="Automatic")
        charger = rt.configuration["chargers"][0]
        for field in ("asset", "phase_count", "power_entity", "energy_entity", "connected_entity"):
            charger.pop(field, None)
        rt.configuration["controller"].pop("max_power_kw")
        rt.refresh()
        first = await rt.executor.execute("evse", "start", manual_request={"duration_minutes": 30})
        self.assertEqual(first["status"], "confirmed")
        self.assertEqual(first["reason"], "NATIVE_SWITCH_STATE")
        self.assertIsNone(first["measured_power_kw"])
        self.assertIsNone(rt.live_state()["actual_power_kw"])
        states = rt.charger_states()["evse"]
        self.assertEqual(states["activation"], "active")
        self.assertEqual(states["connection_state"], "unknown")
        self.assertEqual(states["charging_session"], "unknown")
        self.assertEqual(states["switch_state"], "on")
        self.assertTrue(rt.executor.session_snapshot()["evse"]["switch_only"])
        await rt.executor.supervise()
        self.assertEqual([c[1] for c in services.calls], ["turn_on"])
        rt.executor._sessions["evse"]["started_at"] -= timedelta(minutes=31)
        await rt.executor.supervise()
        self.assertEqual([c[1] for c in services.calls], ["turn_on", "turn_off"])
        receipt = rt.executor.completed_sessions()[0]
        self.assertFalse(receipt["physical_stop_confirmed"])
        self.assertTrue(receipt["switch_stop_confirmed"])
        self.assertIsNone(receipt["actual_energy_kwh"])
        self.assertFalse(rt.executor._inflight)
        self.assertFalse(rt.executor._sessions)
        self.assertEqual(sources["switch.evse_control"].state, "off")

    async def test_switch_only_restart_reconciles_without_replaying_start(self):
        rt, sources, services = rig(mode="Automatic")
        charger = rt.configuration["chargers"][0]
        for field in ("asset", "power_entity", "energy_entity", "connected_entity"):
            charger.pop(field, None)
        rt.refresh()
        started = await rt.executor.execute("evse", "start", manual_request={"duration_minutes": 30})
        self.assertEqual(started["status"], "confirmed")
        persisted = rt.executor.export_state()
        restored = MultiChargeRuntime(rt.hass, rt.configuration)
        restored.executor.restore_state(persisted)
        restored.refresh()
        await restored.executor.supervise()
        self.assertEqual(sources["switch.evse_control"].state, "off")
        self.assertEqual([c[1] for c in services.calls], ["turn_on", "turn_off"])
        self.assertFalse(restored.executor._inflight)
        self.assertFalse(restored.executor._sessions)

    async def test_stale_optional_meter_at_start_explains_unknown_energy(self):
        rt, sources, services = rig()
        rt.configuration["chargers"][0].pop("asset")
        sources["sensor.meter"].last_updated = datetime.now(timezone.utc)-timedelta(hours=2)
        started = await rt.executor.execute(
            "evse", "start", manual_request={"duration_minutes": 30})
        self.assertEqual(started["status"], "confirmed")
        row = rt.executor.session_snapshot()["evse"]
        self.assertIsNone(row["starting_energy_kwh"])
        self.assertEqual(row["energy_evidence_reason"], "SOURCE_STALE")
        self.assertEqual([call[1] for call in services.calls], ["turn_on"])

    async def test_optional_energy_meter_loss_does_not_stop_duration(self):
        rt, sources, services = rig()
        rt.configuration["chargers"][0].pop("asset")
        started = await rt.executor.execute(
            "evse", "start", manual_request={"duration_minutes": 30}
        )
        self.assertEqual(started["status"], "confirmed")
        sources["sensor.meter"].state = "unavailable"
        await rt.executor.supervise()
        self.assertEqual([call[1] for call in services.calls], ["turn_on"])
        self.assertIsNone(rt.executor.session_snapshot()["evse"]["actual_energy_kwh"])
        self.assertEqual(rt.executor.session_snapshot()["evse"]["energy_evidence_reason"],
                         "SOURCE_UNAVAILABLE")
        rt.executor._sessions["evse"]["started_at"] -= timedelta(minutes=31)
        await rt.executor.supervise()
        self.assertEqual([call[1] for call in services.calls], ["turn_on", "turn_off"])
        self.assertIsNone(rt.executor.completed_sessions()[0]["actual_energy_kwh"])
        self.assertEqual(rt.executor.completed_sessions()[0]["energy_evidence_reason"],
                         "SOURCE_UNAVAILABLE")

    async def test_external_adjustable_kw_only_does_not_require_amp_readback(self):
        rt, sources, services = rig(group_kw=5)
        rt.configuration["controller"]["max_parallel"] = 2
        rt.configuration["chargers"].append({
            "id": "other", "name": "External EVSE",
            "kind": "variable_current", "rated_power_kw": 2,
            "power_entity": "sensor.other_power",
            "control_owner": "external", "physical_commissioned": False,
        })
        sources["sensor.other_power"] = state(1500, "W")
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        self.assertEqual([call[1] for call in services.calls], ["turn_on"])
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"],
                         "confirmed")
        # A configured aggregate phase limit genuinely needs amp evidence.
        rt.configuration["controller"]["phase_limits_a"] = {"L1": 32}
        self.assertEqual(rt.executor._physical_budget(
            rt.configuration["chargers"][0], datetime.now(timezone.utc), 2, 10
        ), "OTHER_CHARGER_CURRENT_UNAVAILABLE")

    async def test_charger_only_rejects_unbounded_invalid_or_assigned_requests(self):
        rt, _, services = rig()
        refused = await rt.executor.execute(
            "evse", "start", manual_request={"duration_minutes": 30}
        )
        self.assertEqual(refused["reason"], "MANUAL_ONE_OFF_REQUIRES_UNASSIGNED_CHARGER")
        rt.configuration["chargers"][0].pop("asset")
        for intent in ({}, {"duration_minutes": 0},
                       {"energy_kwh": 0}, {"duration_minutes": 1441},
                       {"energy_kwh": 2, "duration_minutes": 30}):
            refused = await rt.executor.execute(
                "evse", "start", manual_request=intent,
            )
            self.assertEqual(refused["status"], "rejected")
        self.assertFalse(services.calls)

    async def test_low_power_bicycle_uses_relative_physical_start_stop_thresholds(self):
        rt, source, services = rig(group_kw=0.5)
        charger = rt.configuration["chargers"][0]
        charger["rated_power_kw"] = 0.08
        charger["kind"] = "on_off"
        original = services.async_call

        async def measured_small_charge(domain, action, args, *, blocking, context):
            await original(domain, action, args, blocking=blocking, context=context)
            if domain == "switch" and action == "turn_on":
                source["sensor.actual_power"].state = "65"
                source["sensor.actual_power"].last_updated = datetime.now(timezone.utc)

        services.async_call = measured_small_charge
        rt.refresh()
        started = await rt.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        self.assertAlmostEqual(started["measured_power_kw"], 0.065)
        # A residual 30W is meaningful for an 80W bike charger, not STOP.
        source["switch.evse_control"].state = "off"
        source["sensor.actual_power"].state = "30"
        source["sensor.actual_power"].last_updated = datetime.now(timezone.utc)
        self.assertIsNone(rt.executor._readback(
            charger, "stop", datetime.now(timezone.utc) - timedelta(seconds=1)
        ))
        stopped = await rt.executor.execute("evse", "stop")
        self.assertEqual(stopped["status"], "confirmed")
        self.assertAlmostEqual(stopped["measured_power_kw"], 0)

    async def test_assignment_and_native_connection_need_no_extra_confirmation(self):
        rt, states, services = rig()
        rt.executor._plug_confirmations.clear()
        rt.refresh()
        self.assertTrue(rt.assessment.plan.slots)
        self.assertEqual(rt.executor.connection_confirmation(
            rt.configuration["chargers"][0], datetime.now(timezone.utc)
        )["basis"], "user_assignment")
        states["binary_sensor.cable"].state = "off"
        rt.refresh()
        self.assertFalse(rt.assessment.plan.slots)
        denied = await rt.executor.execute("evse", "start")
        self.assertEqual(denied["reason"], "PHYSICAL_CONNECTION_UNVERIFIED")
        self.assertEqual(services.calls, [])


    async def test_indicative_unplugged_vehicle_never_reaches_physical_writer(self):
        rt, states, services = rig(mode="Automatic")
        states["binary_sensor.cable"].state = "off"
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=(at.minute // 15) * 15,
                             second=0, microsecond=0)
        for sample in states.values():
            sample.last_updated = quarter + timedelta(seconds=1)
        rt.refresh(quarter)
        self.assertFalse(rt.assessment.plan.slots)
        self.assertTrue(rt.forecast_assessment.plan.slots)
        await rt.executor.advance_plan(quarter)
        self.assertEqual(services.calls, [])
        self.assertFalse(rt.executor.accepted_slots())
        self.assertEqual(rt.executor.session_snapshot(), {})

    async def test_assigned_vehicle_reconnects_without_manual_confirmation(self):
        rt, states, services = rig(mode="Automatic")
        rt.executor._plug_confirmations.clear()
        states["binary_sensor.cable"].state = "off"
        rt.refresh()
        self.assertFalse(rt.assessment.plan.slots)
        states["binary_sensor.cable"].state = "on"
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=at.minute//15*15, second=0, microsecond=0)
        for source in states.values():
            source.last_updated = quarter+timedelta(seconds=1)
        states["binary_sensor.cable"].last_changed = quarter
        rt.refresh(quarter)
        self.assertTrue(rt.assessment.plan.slots)
        self.assertEqual(rt.executor.connection_confirmation(
            rt.configuration["chargers"][0], quarter)["basis"], "user_assignment")
        await rt.executor.advance_plan(quarter)
        self.assertEqual([row[1] for row in services.calls], ["turn_on"])
        self.assertTrue(rt.executor.accepted_slots())
        # Replug during a running session must stop the old intent, not adopt it.
        states["binary_sensor.cable"].last_changed = datetime.now(timezone.utc)+timedelta(seconds=1)
        self.assertEqual(rt.executor._session_stop_reason(rt.configuration["chargers"][0],
            datetime.now(timezone.utc)), "CURRENT_PLUG_ASSET_UNCONFIRMED")

    async def test_automatic_quarter_applies_only_physically_confirmed_plan(self):
        rt, states, services = rig(mode="Automatic")
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=(at.minute // 15) * 15, second=0, microsecond=0)
        for source in states.values():
            source.last_updated = quarter + timedelta(seconds=1)
        rt.refresh(quarter)
        self.assertTrue(rt.assessment.plan.slots)
        await rt.executor.advance_plan(quarter)
        self.assertEqual([x[1] for x in services.calls], ["turn_on"])
        accepted = rt.executor.accepted_slots()
        self.assertEqual(len(accepted), 1)
        self.assertIsNotNone(list(accepted.values())[0]["revision"])
        view = rt.read_plan(quarter, quarter + timedelta(minutes=15))
        admitted = [row for row in view["slots"] if row["accepted_power_kw"] is not None]
        self.assertEqual(len(admitted), 1)
        self.assertEqual(admitted[0]["accepted_power_kw"], 2)
        self.assertGreater(datetime.fromisoformat(admitted[0]["start"]), quarter)
        self.assertEqual(admitted[0]["accepted_timing_quality"], "confirmed_interval")
        await rt.executor.advance_plan(quarter)
        self.assertEqual(len(services.calls), 1)
        rt.configuration["controller"]["mode"] = "Off"
        await rt.executor.supervise()
        self.assertEqual(services.calls[-1][1], "turn_off")

    async def test_two_adjustable_chargers_admit_same_quarter_and_share_regulation(self):
        rt, states, _ = rig(group_kw=4.6, mode="Automatic")
        cfg = rt.configuration
        cfg["controller"]["max_parallel"] = 2
        cfg["assets"][0]["requested_kwh"] = 2
        cfg["assets"].append({"id": "car_b", "name": "Car B", "kind": "car",
                              "requested_kwh": 2})
        a = cfg["chargers"][0]
        a.update(kind="variable_current", rated_power_kw=3.68, voltage_v=230,
                 min_current_a=6, max_current_a=16, current_step_a=1,
                 dedicated_asset_id="car", current_control_entity="number.limit_a",
                 current_readback_entity="sensor.current_a")
        cfg["chargers"].append({
            **a, "id": "evse_b", "name": "EVSE B", "asset": "car_b",
            "dedicated_asset_id": "car_b", "control_entity": "switch.evse_b",
            "connected_entity": "binary_sensor.cable_b", "power_entity": "sensor.power_b",
            "energy_entity": "sensor.meter_b", "current_control_entity": "number.limit_b",
            "current_readback_entity": "sensor.current_b",
        })
        for name in ("a", "b"):
            states["number.limit_"+name] = state(6, "A")
            states["number.limit_"+name].attributes.update(min=6, max=16, step=1)
            states["sensor.current_"+name] = state(0, "A")
        states.update({"switch.evse_b": state("off"),
                       "binary_sensor.cable_b": state("on"),
                       "sensor.power_b": state(0, "W"),
                       "sensor.meter_b": state(5, "kWh")})
        rt.configuration = validate_configuration(cfg)
        rt.executor._plug_confirmations.clear()

        class TwoNativeServices(NativeServices):
            async def async_call(self, domain, service, data, *, blocking, context):
                entity = data["entity_id"]
                self.calls.append((domain, service, dict(data), blocking, context))
                suffix = "b" if entity.endswith("_b") else "a"
                switch = "switch.evse_b" if suffix == "b" else "switch.evse_control"
                power = "sensor.power_b" if suffix == "b" else "sensor.actual_power"
                current = "sensor.current_"+suffix
                limit = "number.limit_"+suffix
                now = datetime.now(timezone.utc)
                if domain == "number":
                    states[limit].state = str(data["value"])
                    states[limit].last_updated = now
                else:
                    states[switch].state = "on" if service == "turn_on" else "off"
                    states[switch].last_updated = now
                amps = float(states[limit].state) if states[switch].state == "on" else 0
                states[current].state, states[current].last_updated = str(amps), now
                states[power].state, states[power].last_updated = str(amps*230), now

        services = TwoNativeServices(states)
        rt.hass.services = services
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=at.minute//15*15, second=0, microsecond=0)
        for source in states.values():
            source.last_updated = quarter+timedelta(seconds=1)
        for cable in ("binary_sensor.cable", "binary_sensor.cable_b"):
            states[cable].last_changed = quarter
        rt.refresh(quarter)
        selected = {s.charger_uid: s for s in rt.assessment.plan.slots if s.start == quarter}
        self.assertEqual(set(selected), {"evse", "evse_b"})
        self.assertLessEqual(sum(s.power_kw for s in selected.values()), 4.6)
        await rt.executor.advance_plan(quarter)
        self.assertEqual(set(rt.executor.session_snapshot()), {"evse", "evse_b"})
        self.assertEqual(sum(call[1] == "turn_on" for call in services.calls), 2)
        self.assertEqual(len(rt.executor.accepted_slots()), 2)
        self.assertLessEqual(sum(float(states[k].state) for k in (
            "sensor.actual_power", "sensor.power_b")), 4600)
        # Finish one vehicle, then allow the other to reuse released headroom.
        by_current = sorted(rt.executor.session_snapshot(),
                            key=lambda uid: rt.executor.session_snapshot()[uid]["target_current_a"])
        remaining, complete = by_current
        meter = "sensor.meter_b" if complete == "evse_b" else "sensor.meter"
        states[meter].state = "7.1"
        states[meter].last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertEqual(set(rt.executor.session_snapshot()), {remaining})
        before = len(services.calls)
        await rt.executor.regulate_active_plan()
        self.assertEqual(len(services.calls), before)
        rt.executor._last_power_adjustment_tick = monotonic()-5*60
        await rt.executor.regulate_active_plan()
        self.assertEqual(rt.executor.session_snapshot()[remaining]["target_current_a"], 16)
        self.assertEqual(sum(call[1] == "turn_on" for call in services.calls), 2)

    async def test_continuing_peer_keeps_session_when_other_evse_stops_at_boundary(self):
        from unittest.mock import patch
        from multicharge_physical_execution_test import execution, runtime
        real_datetime = datetime
        quarter = real_datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)

        class Clock(real_datetime):
            current = quarter + timedelta(seconds=2)

            @classmethod
            def now(cls, tz=None):
                return cls.fromtimestamp(cls.current.timestamp(), tz)

        with patch.object(execution, "datetime", Clock), patch.object(runtime, "datetime", Clock), \
                patch.dict(globals(), {"datetime": Clock}):
            rt, states, _ = rig(group_kw=4.6, mode="Automatic")
            cfg = rt.configuration
            cfg["controller"]["max_parallel"] = 2
            cfg["assets"][0]["requested_kwh"] = 2
            cfg["assets"].append({"id": "car_b", "name": "Car B", "kind": "car",
                                  "requested_kwh": 2})
            a = cfg["chargers"][0]
            a.update(kind="variable_current", rated_power_kw=3.68, voltage_v=230,
                     min_current_a=6, max_current_a=16, current_step_a=1,
                     dedicated_asset_id="car", current_control_entity="number.limit_a",
                     current_readback_entity="sensor.current_a")
            cfg["chargers"].append({
                **a, "id": "evse_b", "name": "EVSE B", "asset": "car_b",
                "dedicated_asset_id": "car_b", "control_entity": "switch.evse_b",
                "connected_entity": "binary_sensor.cable_b", "power_entity": "sensor.power_b",
                "energy_entity": "sensor.meter_b", "current_control_entity": "number.limit_b",
                "current_readback_entity": "sensor.current_b",
            })
            for name in ("a", "b"):
                states["number.limit_"+name] = state(6, "A")
                states["number.limit_"+name].attributes.update(min=6, max=16, step=1)
                states["sensor.current_"+name] = state(0, "A")
            states.update({"switch.evse_b": state("off"),
                           "binary_sensor.cable_b": state("on"),
                           "sensor.power_b": state(0, "W"),
                           "sensor.meter_b": state(5, "kWh")})
            rt.configuration = validate_configuration(cfg)
            rt.executor._plug_confirmations.clear()

            class TwoNativeServices(NativeServices):
                async def async_call(self, domain, service, data, *, blocking, context):
                    entity = data["entity_id"]
                    self.calls.append((domain, service, dict(data), blocking, context))
                    suffix = "b" if entity.endswith("_b") else "a"
                    switch = "switch.evse_b" if suffix == "b" else "switch.evse_control"
                    power = "sensor.power_b" if suffix == "b" else "sensor.actual_power"
                    current = "sensor.current_"+suffix
                    limit = "number.limit_"+suffix
                    now = datetime.now(timezone.utc)
                    if domain == "number":
                        states[limit].state = str(data["value"])
                        states[limit].last_updated = now
                    else:
                        states[switch].state = "on" if service == "turn_on" else "off"
                        states[switch].last_updated = now
                    amps = float(states[limit].state) if states[switch].state == "on" else 0
                    states[current].state, states[current].last_updated = str(amps), now
                    states[power].state, states[power].last_updated = str(amps*230), now
                    if service == "turn_off":
                        rt.executor.schedule_pending_protection(asyncio.create_task)
                        await asyncio.sleep(0)

            services = TwoNativeServices(states)
            rt.hass.services = services
            at = datetime.now(timezone.utc)
            quarter = at.replace(minute=at.minute//15*15, second=0, microsecond=0)
            for source in states.values():
                source.last_updated = quarter+timedelta(seconds=1)
            for cable in ("binary_sensor.cable", "binary_sensor.cable_b"):
                states[cable].last_changed = quarter
            rt.refresh(quarter)
            selected = {s.charger_uid: s for s in rt.assessment.plan.slots if s.start == quarter}
            self.assertEqual(set(selected), {"evse", "evse_b"})
            self.assertLessEqual(sum(s.power_kw for s in selected.values()), 4.6)
            await rt.executor.advance_plan(quarter)
            self.assertEqual(set(rt.executor.session_snapshot()), {"evse", "evse_b"})
            self.assertEqual(sum(call[1] == "turn_on" for call in services.calls), 2)
            self.assertEqual(len(rt.executor.accepted_slots()), 2)
            self.assertLessEqual(sum(float(states[k].state) for k in (
                "sensor.actual_power", "sensor.power_b")), 4600)
            next_quarter = quarter + timedelta(minutes=15)
            Clock.current = next_quarter + timedelta(seconds=2)
            for source in states.values():
                source.last_updated = Clock.current
            states["sensor.meter"].state = "7.1"
            original = rt.executor.session_snapshot()["evse_b"]["started_at"]
            rt.refresh(next_quarter)
            # First peer pre-admission can be temporarily denied before
            # the other native STOP/readback frees capacity. Its eligible
            # adjacent candidate must survive that readback without a
            # second writer, grace period or fabricated accepted receipt.
            accept = rt.executor._accept_slot
            deferred = []
            def defer_once(charger, slot, revision):
                if charger["id"] == "evse_b" and not deferred:
                    deferred.append(charger["id"])
                    return False
                return accept(charger, slot, revision)
            with patch.object(rt.executor, "_accept_slot", side_effect=defer_once):
                await rt.executor.advance_plan(next_quarter)
            self.assertEqual(deferred, ["evse_b"])
            await asyncio.sleep(0)
            await asyncio.gather(*rt.executor._source_stop_tasks.values())
            self.assertEqual(set(rt.executor.session_snapshot()), {"evse_b"})
            self.assertEqual(rt.executor.session_snapshot()["evse_b"]["started_at"], original)
            self.assertEqual(sum(call[1] == "turn_on" for call in services.calls), 2)
            self.assertEqual(sum(call[1] == "turn_off" for call in services.calls), 1)

    async def test_quarter_order_releases_previous_boost_before_new_start(self):
        rt, states, _ = rig(mode="Automatic")
        executor = rt.executor
        drive = rt.configuration["chargers"][0]
        other = {**drive, "id": "other", "control_entity": "switch.other"}
        states["switch.evse_control"].state = "on"
        states["switch.other"] = state("off")
        executor._sessions["evse"] = {"asset_id": "car", "target_current_a": 15}
        executor._accepted["evse"] = {}
        slot = SimpleNamespace(asset_uid="car", current_a=6)
        self.assertEqual([row["id"] for row in executor._quarter_order(
            [other, drive], {"evse": slot})], ["evse", "other"])
        self.assertEqual([row["id"] for row in executor._quarter_order(
            [other, drive], {})], ["evse", "other"])

    async def test_automatic_boost_stops_on_measured_goal_before_reserved_finish(self):
        rt, states, services = rig(group_kw=3.6, mode="Automatic")
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.6,
                       voltage_v=230, min_current_a=6, max_current_a=16,
                       current_step_a=1, dedicated_asset_id="car",
                       current_control_entity="number.charge_limit",
                       current_readback_entity="sensor.actual_current")
        native = state(6, "A")
        native.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = native
        states["sensor.actual_current"] = state(0, "A")
        rt.configuration = validate_configuration(rt.configuration)
        rt.executor._plug_confirmations.clear()
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=at.minute//15*15, second=0, microsecond=0)
        for source in states.values():
            source.last_updated = quarter+timedelta(seconds=1)
        states["binary_sensor.cable"].last_changed = quarter
        rt.refresh(quarter)
        slots = rt.assessment.plan.slots
        self.assertEqual(len(slots), 3)
        self.assertTrue(all(s.expected_power_kw == 1.38 and s.current_a == 15 for s in slots))
        await rt.executor.advance_plan(quarter)
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 15)
        states["sensor.meter"].state = "5.5"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertEqual(states["switch.evse_control"].state, "on")
        states["sensor.meter"].state = "6.02"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertEqual(states["switch.evse_control"].state, "off")
        self.assertFalse(rt.executor.session_snapshot())
        self.assertEqual(services.calls[-1][1], "turn_off")

    async def test_boost_falls_back_when_other_physical_load_appears(self):
        rt, states, services = rig(group_kw=3.6, mode="Automatic")
        rt.configuration["controller"]["max_parallel"] = 2
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.6,
                       voltage_v=230, min_current_a=6, max_current_a=16,
                       current_step_a=1, dedicated_asset_id="car",
                       current_control_entity="number.charge_limit",
                       current_readback_entity="sensor.actual_current")
        rt.configuration["chargers"].append({
            "id": "external", "name": "External", "kind": "on_off",
            "rated_power_kw": 1.3, "control_owner": "external",
            "physical_commissioned": False, "control_entity": "switch.external",
            "power_entity": "sensor.external_power",
        })
        rt.configuration = validate_configuration(rt.configuration)
        native = state(6, "A")
        native.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = native
        states["sensor.actual_current"] = state(0, "A")
        states["switch.external"] = state("off")
        states["sensor.external_power"] = state(0, "W")
        rt.executor._plug_confirmations.clear()
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=at.minute//15*15, second=0, microsecond=0)
        for source in states.values():
            source.last_updated = quarter+timedelta(seconds=1)
        states["binary_sensor.cable"].last_changed = quarter
        rt.refresh(quarter)
        self.assertEqual(rt.assessment.plan.slots[0].current_a, 15)
        states["switch.external"].state = "on"
        states["sensor.external_power"].state = "1300"
        states["sensor.external_power"].last_updated = datetime.now(timezone.utc)
        await rt.executor.advance_plan(quarter)
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 10)
        accepted = list(rt.executor.accepted_slots().values())[0]
        self.assertEqual(accepted["current_a"], 10)
        self.assertAlmostEqual(accepted["power_kw"], 2.3)
        self.assertTrue(all(call[2]["entity_id"] != "switch.external" for call in services.calls))
        # Released external capacity may restore the original authorized
        # setpoint, but only after the selected regulation interval.
        states["switch.external"].state = "off"
        states["sensor.external_power"].state = "0"
        states["sensor.external_power"].last_updated = datetime.now(timezone.utc)
        rt.configuration["controller"]["power_adjustment_interval_minutes"] = 7
        before = len(services.calls)
        rt.executor._last_power_adjustment_tick = monotonic()-6*60
        await rt.executor.regulate_active_plan()
        self.assertEqual(len(services.calls), before)
        rt.executor._last_power_adjustment_tick = monotonic()-7*60
        await rt.executor.regulate_active_plan()
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 15)
        receipt = list(rt.executor.accepted_slots().values())[0]
        self.assertEqual(receipt["current_a"], 10)
        self.assertEqual(receipt["changes"][-1]["current_a"], 15)
        self.assertGreater(datetime.fromisoformat(receipt["changes"][-1]["at"]), quarter)
        before = len(services.calls)
        await rt.executor.regulate_active_plan()
        self.assertEqual(len(services.calls), before)
        # Protective reduction is not delayed by the normal seven-minute cadence.
        states["switch.external"].state = "on"
        states["sensor.external_power"].state = "1300"
        states["sensor.external_power"].last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 10)
        receipt = list(rt.executor.accepted_slots().values())[0]
        self.assertEqual(receipt["changes"][-1]["current_a"], 10)
        view = rt.read_plan(quarter, quarter+timedelta(minutes=15))
        segments = [row for row in view["slots"] if row["accepted_power_kw"] is not None]
        self.assertEqual([row["accepted_current_a"] for row in segments], [10, 15, 10])
        self.assertEqual(segments[0]["start"], receipt["confirmed_from"])
        self.assertEqual(segments[0]["end"], segments[1]["start"])
        self.assertEqual(segments[1]["end"], segments[2]["start"])
        saved = rt.executor.export_state()
        restored = MultiChargeRuntime(rt.hass, rt.configuration)
        restored.executor.restore_state(saved)
        self.assertTrue(restored.executor._persistence_verified)
        self.assertEqual(restored.executor.accepted_slots(), rt.executor.accepted_slots())
        # Restored history is evidence, not live authorization.
        self.assertFalse(restored.executor._accepted)

    async def test_interval_requalifies_new_binding_headroom_without_new_start(self):
        rt, states, services = rig(group_kw=3.6, mode="Automatic")
        rt.configuration["controller"]["binding_entity"] = "sensor.capacity"
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.6,
                       voltage_v=230, min_current_a=6, max_current_a=16,
                       current_step_a=1, dedicated_asset_id="car",
                       current_control_entity="number.charge_limit",
                       current_readback_entity="sensor.actual_current")
        native = state(6, "A")
        native.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = native
        states["sensor.actual_current"] = state(0, "A")
        rt.configuration = validate_configuration(rt.configuration)
        rt.executor._plug_confirmations.clear()
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=at.minute//15*15, second=0, microsecond=0)
        envelope = state("ready")
        envelope.attributes.update({
            "kind": "binding_power_envelope", "authority": "binding",
            "provider_id": "capacity", "revision": "1",
            "issued_at": (quarter-timedelta(minutes=1)).isoformat(),
            "valid_until": (quarter+timedelta(hours=2)).isoformat(),
            "intervals": [{
                "start": quarter.isoformat(),
                "end": (quarter+timedelta(hours=2)).isoformat(),
                "max_charging_kw": 2.3,
            }],
        })
        states["sensor.capacity"] = envelope
        for source in states.values():
            source.last_updated = quarter+timedelta(seconds=1)
        states["binary_sensor.cable"].last_changed = quarter
        rt.refresh(quarter)
        self.assertEqual(rt.assessment.plan.slots[0].current_a, 10)
        await rt.executor.advance_plan(quarter)
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 10)
        envelope.attributes["revision"] = "2"
        envelope.attributes["intervals"][0]["max_charging_kw"] = 3.6
        envelope.last_updated = datetime.now(timezone.utc)
        rt.refresh()
        before = len(services.calls)
        rt.executor._last_power_adjustment_tick = monotonic()-4*60
        await rt.executor.regulate_active_plan()
        self.assertEqual(len(services.calls), before)
        rt.executor._last_power_adjustment_tick = monotonic()-5*60
        await rt.executor.regulate_active_plan()
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 15)
        self.assertEqual(len([call for call in services.calls if call[1] == "turn_on"]), 1)
        # A malformed mandatory binding must fail closed even during an
        # already owned and independently confirmed charging session.
        envelope.attributes["revision"] = []
        envelope.last_updated = datetime.now(timezone.utc)
        rt.refresh()
        self.assertEqual(rt.observations["sources"]["binding_quality"],
                         "ENVELOPE_PAYLOAD_INVALID")
        await rt.executor.supervise()
        self.assertEqual(states["switch.evse_control"].state, "off")
        self.assertEqual(len([call for call in services.calls if call[1] == "turn_off"]), 1)
        self.assertEqual(rt.executor.snapshot()["evse"]["status"], "confirmed")

    async def test_seven_minute_regulation_keeps_cadence_across_quarter_and_expiry(self):
        for finite in (False, True):
            with self.subTest(finite_duration=finite):
                await self._exercise_seven_minute_regulation(finite)

    async def test_source_first_continuation_preserves_grant_history_and_native_start_authority(self):
        for finite in (False, True):
            with self.subTest(finite_duration=finite):
                await self._exercise_seven_minute_regulation(finite, source_first=True)

    async def test_source_first_adjacent_lower_grant_reduces_without_restart(self):
        await self._exercise_seven_minute_regulation(False, source_first=True, lower_grant=True)

    async def test_source_first_continuation_across_twelve_quarters_and_midnight(self):
        await self._exercise_seven_minute_regulation(False, source_first=True, long_run=True)

    async def _exercise_seven_minute_regulation(self, finite, *, source_first=False,
                                                lower_grant=False, long_run=False):
        from unittest.mock import patch
        from multicharge_physical_execution_test import execution, runtime
        real_datetime = datetime
        quarter = real_datetime.now(timezone.utc).replace(
            minute=0, second=0, microsecond=0,
        )
        if long_run:
            quarter = real_datetime(2026, 11, 26, 21, tzinfo=timezone.utc)

        class Clock(real_datetime):
            current = quarter+timedelta(seconds=2)

            @classmethod
            def now(cls, tz=None):
                return cls.fromtimestamp(cls.current.timestamp(), tz)

        with patch.object(execution, "datetime", Clock), patch.object(runtime, "datetime", Clock), \
                patch.object(execution, "monotonic", lambda: Clock.current.timestamp()), \
                patch.dict(globals(), {"datetime": Clock}):
            rt, states, services = rig(group_kw=3.6, mode="Automatic")
            rt.configuration["controller"].update(
                binding_entity="sensor.capacity", power_adjustment_interval_minutes=7,
            )
            if finite:
                rt.configuration["assets"][0].pop("requested_kwh")
                rt.configuration["assets"][0]["requested_duration_minutes"] = 60
            else:
                rt.configuration["assets"][0]["requested_kwh"] = 15 if long_run else 8
            charger = rt.configuration["chargers"][0]
            charger.update(kind="variable_current", rated_power_kw=3.6, voltage_v=230,
                           min_current_a=6, max_current_a=16, current_step_a=1,
                           dedicated_asset_id="car", current_control_entity="number.charge_limit",
                           current_readback_entity="sensor.actual_current")
            native = state(6, "A")
            native.attributes.update(min=6, max=16, step=1)
            states["number.charge_limit"] = native
            states["sensor.actual_current"] = state(0, "A")
            envelope = state("ready")
            envelope.attributes.update({
                "kind": "binding_power_envelope", "authority": "binding",
                "provider_id": "capacity", "revision": "1",
                "issued_at": (quarter-timedelta(minutes=1)).isoformat(),
                "valid_until": (quarter+timedelta(hours=4 if long_run else 2)).isoformat(),
                "intervals": [{"start": quarter.isoformat(),
                               "end": (quarter+timedelta(hours=4 if long_run else 2)).isoformat(),
                               "max_charging_kw": 2.3}],
            })
            states["sensor.capacity"] = envelope
            rt.configuration = validate_configuration(rt.configuration)
            rt.executor._plug_confirmations.clear()
            states["binary_sensor.cable"].last_changed = Clock.fromtimestamp(quarter.timestamp(), timezone.utc)

            async def tick(minute, *, admit=False, renew=False):
                Clock.current = quarter+timedelta(minutes=minute, seconds=2)
                for source in states.values():
                    source.last_updated = Clock.current
                at = quarter+timedelta(minutes=minute) if admit or renew else Clock.current
                rt.refresh(at)
                if admit or renew:
                    await rt.executor.advance_plan(at, continuation_only=renew)
                await rt.executor.supervise()
                await rt.executor.regulate_active_plan()

            if source_first:
                await tick(0, renew=True)
                self.assertEqual(states["switch.evse_control"].state, "off")
                self.assertEqual(services.calls, [])
            await tick(0, admit=True)
            self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 10)
            await tick(7)
            await tick(14)
            envelope.attributes["revision"] = "2"
            envelope.attributes["intervals"][0]["max_charging_kw"] = 3.6
            count = len(services.calls)
            if source_first:
                started_at = rt.executor.session_snapshot()["evse"]["started_at"]
                await tick(15, renew=True)
                self.assertEqual(states["switch.evse_control"].state, "on")
                self.assertEqual(rt.executor.session_snapshot()["evse"]["started_at"], started_at)
                self.assertEqual(rt.executor._accepted["evse"]["end"], quarter+timedelta(minutes=30))
                history_key = ("evse", quarter+timedelta(minutes=15))
                original = rt.executor._accepted_history[history_key].copy()
            await tick(15, admit=True)
            if source_first:
                self.assertEqual(rt.executor._accepted_history[history_key], original)
            self.assertEqual(len(services.calls), count)
            self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 10)
            await tick(20)
            self.assertEqual(len(services.calls), count)
            await tick(21)
            self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 15)
            self.assertEqual(len(services.calls), count+1)
            self.assertEqual(sum(call[1] == "turn_on" for call in services.calls), 1)
            # A qualified lower adjacent grant should reduce the ceiling,
            # not physically stop/restart the continuing owned session.
            if lower_grant:
                envelope.attributes["revision"] = "3"
                envelope.attributes["intervals"][0]["max_charging_kw"] = 2.3
                started = rt.executor.session_snapshot()["evse"]["started_at"]
                await tick(30, renew=True)
                self.assertEqual(states["switch.evse_control"].state, "on")
                self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 10)
                self.assertEqual(rt.executor.session_snapshot()["evse"]["started_at"], started)
                self.assertEqual(sum(call[1] == "turn_on" for call in services.calls), 1)
                self.assertFalse(any(call[1] == "turn_off" for call in services.calls))
                receipt = rt.executor._accepted_history[("evse", quarter+timedelta(minutes=30))].copy()
                await tick(30, admit=True)
                self.assertEqual(rt.executor._accepted_history[("evse", quarter+timedelta(minutes=30))], receipt)
            if long_run:
                for index in range(2, 13):
                    minute = 15 * index
                    states["sensor.meter"].state = str(5 + 0.6 * index)
                    await tick(minute, renew=True)
                    key = ("evse", quarter+timedelta(minutes=minute))
                    receipt = rt.executor._accepted_history[key].copy()
                    await tick(minute, admit=True)
                    self.assertEqual(rt.executor._accepted_history[key], receipt)
                    self.assertEqual(rt.executor._accepted["evse"]["end"],
                                     quarter+timedelta(minutes=minute+15))
                    self.assertEqual(rt.executor.session_snapshot()["evse"]["started_at"], started_at)
                    self.assertEqual(states["switch.evse_control"].state, "on")
                    self.assertEqual(sum(call[1] == "turn_on" for call in services.calls), 1)
                    self.assertFalse(any(call[1] == "turn_off" for call in services.calls))
                self.assertEqual(rt.executor.completed_sessions(), [])
            # Expiration without qualified renewal must not retain the old grant.
            if source_first:
                envelope.state = "unavailable"
                await tick(195 if long_run else 45 if lower_grant else 30, renew=True)
            else:
                await tick(30)
            self.assertEqual(states["switch.evse_control"].state, "off")
            self.assertEqual(services.calls[-1][1], "turn_off")

    async def test_regulation_uses_elapsed_time_not_wall_clock(self):
        from unittest.mock import patch
        from multicharge_physical_execution_test import execution
        rt, _, _ = rig()
        rt.configuration["controller"]["power_adjustment_interval_minutes"] = 20
        with patch.object(execution, "monotonic", side_effect=[1000, 1001, 2199, 2200]):
            self.assertTrue(rt.executor._power_adjustment_due())
            self.assertFalse(rt.executor._power_adjustment_due())
            self.assertFalse(rt.executor._power_adjustment_due())
            self.assertTrue(rt.executor._power_adjustment_due())

    async def test_economy_republished_equivalent_quote_preserves_owned_quarter(self):
        from unittest.mock import patch
        from multicharge_physical_execution_test import execution, runtime
        real_datetime = datetime
        quarter = real_datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)

        class Clock(real_datetime):
            current = quarter+timedelta(seconds=2)

            @classmethod
            def now(cls, tz=None):
                return cls.fromtimestamp(cls.current.timestamp(), tz)

        for change in ("equivalent", "equivalent_opportunistic", "future_changed",
                       "rate", "currency", "basis", "coverage", "unavailable"):
            with self.subTest(change=change), patch.object(execution, "datetime", Clock), \
                    patch.object(runtime, "datetime", Clock), patch.dict(globals(), {"datetime": Clock}):
                Clock.current = quarter+timedelta(seconds=2)
                rt, states, services = rig(mode="Economy")
                rt.configuration["assets"][0].update(maximum_price_per_kwh=0.25, price_currency="EUR")
                provider = state("ready")
                provider.attributes = {
                    "kind": "effective_price_kwh", "currency": "EUR",
                    "valid_until": (quarter+timedelta(hours=2)).isoformat(),
                    "intervals": [{"start": quarter.isoformat(),
                                   "end": (quarter+timedelta(hours=2)).isoformat(),
                                   "value": 0.15}],
                }
                if change in ("equivalent_opportunistic", "future_changed"):
                    rt.configuration["assets"][0].update(opportunistic_kind="type1",
                                                          opportunistic_level_pct=90.0)
                    provider.attributes["intervals"] = [
                        {"start": quarter.isoformat(),
                         "end": (quarter+timedelta(minutes=15)).isoformat(), "value": 0.15},
                        {"start": (quarter+timedelta(minutes=15)).isoformat(),
                         "end": (quarter+timedelta(hours=2)).isoformat(), "value": 0.30},
                    ]
                states["sensor.tariff"] = provider
                rt.configuration["controller"]["price_entity"] = "sensor.tariff"
                rt.refresh(quarter)
                await rt.executor.advance_plan(quarter)
                self.assertEqual(states["switch.evse_control"].state, "on")
                original = rt.executor.accepted_slots()
                Clock.current = quarter+timedelta(minutes=3)
                provider.last_updated = Clock.current
                provider.attributes["intervals"][0]["start"] = Clock.current.isoformat()
                if change == "future_changed":
                    provider.attributes["intervals"][1]["value"] = 0.35
                elif change == "rate":
                    provider.attributes["intervals"][0]["value"] = 0.30
                elif change == "currency":
                    provider.attributes["currency"] = "USD"
                elif change == "basis":
                    # Explicit timestamped prices are spot, not effective.
                    from multicharge_physical_execution_test.contracts import PriceSlot
                    fresh = (PriceSlot(Clock.current, quarter+timedelta(hours=2),
                                       0.15, "EUR", "spot"),)
                    with patch.object(rt, "qualified_tariff", return_value=(fresh, "OK", {})):
                        await rt.executor.supervise()
                    self.assertEqual(states["switch.evse_control"].state, "off")
                    continue
                elif change == "coverage":
                    provider.attributes["intervals"][0]["end"] = (Clock.current+timedelta(minutes=1)).isoformat()
                elif change == "unavailable":
                    provider.state = "unavailable"
                # Deliberately no planner refresh: safety reads native evidence.
                await rt.executor.supervise()
                if change in ("equivalent", "equivalent_opportunistic"):
                    self.assertEqual(states["switch.evse_control"].state, "on")
                    self.assertEqual(rt.executor.accepted_slots(), original)
                    self.assertEqual([call[1] for call in services.calls], ["turn_on"])
                else:
                    self.assertEqual(states["switch.evse_control"].state, "off")
                    self.assertEqual([call[1] for call in services.calls], ["turn_on", "turn_off"])

    async def test_price_policy_uses_fresh_native_source_not_stale_plan_snapshot(self):
        rt, states, _ = rig(mode="Automatic")
        asset = rt.configuration["assets"][0]
        asset.update(maximum_price_per_kwh=0.25, price_currency="EUR")
        at = datetime.now(timezone.utc)
        provider = state("ready")
        provider.attributes = {
            "kind": "effective_price_kwh", "currency": "EUR",
            "valid_until": (at+timedelta(hours=2)).isoformat(),
            "intervals": [{"start": (at-timedelta(hours=1)).isoformat(),
                           "end": (at+timedelta(hours=2)).isoformat(), "value": 0.15}],
        }
        states["sensor.tariff"] = provider
        rt.configuration["controller"]["price_entity"] = "sensor.tariff"
        # Planner snapshot predates the provider's valid publication.
        self.assertNotEqual(rt.observations["sources"]["tariff_quality"], "OK")
        self.assertIsNone(rt.executor._asset_price_policy_issue(asset, at))
        self.assertEqual(rt.executor._qualified_budget_price(at, "EUR").effective_price_per_kwh, 0.15)
        rt.refresh(at)
        provider.attributes["intervals"][0]["value"] = 0.35
        self.assertEqual(rt.executor._asset_price_policy_issue(asset, at), "PRICE_LIMIT_BLOCKED")
        self.assertEqual(rt.executor._qualified_budget_price(at, "EUR").effective_price_per_kwh, 0.35)
        provider.attributes["intervals"][0]["value"] = False
        self.assertEqual(rt.executor._asset_price_policy_issue(asset, at), "PRICE_SOURCE_UNAVAILABLE")
        self.assertIsNone(rt.executor._qualified_budget_price(at, "EUR"))
        provider.state = "unavailable"
        self.assertEqual(rt.executor._asset_price_policy_issue(asset, at), "PRICE_SOURCE_UNAVAILABLE")
        self.assertIsNone(rt.executor._qualified_budget_price(at, "EUR"))

    async def test_economy_tariff_loss_stops_between_adjustments(self):
        for loss in ("unavailable", "malformed"):
            with self.subTest(loss=loss):
                rt, states, services = rig(mode="Economy")
                at = datetime.now(timezone.utc)
                quarter = at.replace(minute=(at.minute//15)*15, second=0, microsecond=0)
                provider = state("ready")
                provider.attributes.update({
                    "kind": "effective_price_kwh", "currency": "EUR",
                    "valid_until": (quarter+timedelta(hours=2)).isoformat(),
                    "intervals": [{"start": quarter.isoformat(),
                                   "end": (quarter+timedelta(hours=2)).isoformat(), "value": 0.15}],
                })
                states["sensor.tariff"] = provider
                rt.configuration["controller"]["price_entity"] = "sensor.tariff"
                rt.configuration["controller"]["power_adjustment_interval_minutes"] = 60
                for source in states.values():
                    source.last_updated = quarter+timedelta(seconds=1)
                rt.refresh(quarter)
                await rt.executor.advance_plan(quarter)
                self.assertEqual(states["switch.evse_control"].state, "on")
                if loss == "unavailable":
                    provider.state = "unavailable"
                else:
                    provider.attributes["intervals"][0]["value"] = False
                # A malformed tariff is not free energy. Do not depend on a
                # prior planner refresh to revoke live authority.
                await rt.executor.supervise()
                self.assertEqual(states["switch.evse_control"].state, "off")
                self.assertEqual([call[1] for call in services.calls], ["turn_on", "turn_off"])

    async def test_quarter_grant_rechecks_changed_configuration_before_start(self):
        rt, states, services = rig(mode="Automatic")
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=(at.minute // 15) * 15, second=0, microsecond=0)
        for source in states.values():
            source.last_updated = quarter + timedelta(seconds=1)
        rt.refresh(quarter)
        self.assertTrue(rt.assessment.plan.slots)
        original = rt.persist_control_state
        changed = False

        async def settings_during_commit():
            nonlocal changed
            if not changed:
                changed = True
                rt.configuration["assets"][0]["priority"] = 10
            return await original()

        rt.persist_control_state = settings_during_commit
        await rt.executor.advance_plan(quarter)
        self.assertEqual(services.calls, [])
        self.assertEqual(rt.executor.snapshot()["evse"]["reason"], "PLAN_SLOT_NOT_AUTHORIZED")
        self.assertFalse(rt.executor.accepted_slots())

    async def test_quarter_admission_rechecks_grant_after_physical_start_checkpoint(self):
        rt, states, services = rig(mode="Automatic")
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=at.minute//15*15, second=0, microsecond=0)
        for source in states.values():
            source.last_updated = quarter+timedelta(seconds=1)
        rt.refresh(quarter)
        original = rt.persist_control_state
        changed = False

        async def settings_after_readback():
            nonlocal changed
            if rt.executor._sessions and not changed:
                changed = True
                rt.configuration["assets"][0]["priority"] = 10
            return await original()

        rt.persist_control_state = settings_after_readback
        await rt.executor.advance_plan(quarter)
        self.assertTrue(changed)
        self.assertEqual([call[1] for call in services.calls], ["turn_on", "turn_off"])
        self.assertEqual(states["switch.evse_control"].state, "off")
        self.assertFalse(rt.executor._accepted)
        self.assertFalse(rt.executor.accepted_slots())
        self.assertEqual(len(rt.executor.completed_sessions()), 1)

    async def test_economy_solar_without_sources_never_auto_start(self):
        for mode in ("Economy", "Solar"):
            rt, states, services = rig(mode=mode)
            at = datetime.now(timezone.utc)
            quarter = at.replace(minute=(at.minute // 15) * 15, second=0, microsecond=0)
            for source in states.values():
                source.last_updated = quarter + timedelta(seconds=1)
            rt.refresh(quarter)
            await rt.executor.advance_plan(quarter)
            self.assertEqual(services.calls, [])
            self.assertFalse(rt.executor.accepted_slots())

    async def test_adjustable_charger_without_unselected_site_phase_or_circuit_limits(self):
        rt, states, services = rig(group_kw=3.6)
        cfg = rt.configuration["chargers"][0]
        cfg.update(kind="variable_current", rated_power_kw=3.68,
                   voltage_v=230, min_current_a=6, max_current_a=16,
                   current_step_a=1, current_control_entity="number.charge_limit",
                   current_readback_entity="sensor.actual_current")
        rt.configuration = validate_configuration(rt.configuration)
        number_state = state(6, "A")
        number_state.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = number_state
        states["sensor.actual_current"] = state(0, "A")
        rt.refresh()
        started = await rt.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        self.assertEqual(services.calls[0][2]["value"], 15)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")

    async def test_sustained_draw_qualification_rejects_single_sample_and_changed_setpoint(self):
        rt, states, _ = rig(group_kw=3.6)
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.68,
                       voltage_v=230, min_current_a=6, max_current_a=16, current_step_a=1,
                       current_control_entity="number.charge_limit",
                       current_readback_entity="sensor.actual_current")
        native = state(6, "A")
        native.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = native
        states["sensor.actual_current"] = state(0, "A")
        self.assertEqual((await rt.executor.execute("evse", "start", current_a=15))["status"],
                         "confirmed")
        from multicharge_physical_execution_test.source_evidence import number, Evidence
        start = datetime.now(timezone.utc)
        asset = rt.configuration["assets"][0]
        def estimate(minute):
            at = start+timedelta(minutes=minute)
            states["sensor.actual_power"].state = "1610"
            states["sensor.actual_current"].state = "7"
            for source in states.values():
                source.last_updated = at
            return rt.executor.qualified_session_draw(
                charger, asset, at, number(rt.hass, "sensor.actual_power", "power", at),
                Evidence(None, "unknown", None, "SOC_SOURCE_NOT_SELECTED"),
            )
        self.assertIsNone(estimate(0))
        self.assertIsNone(estimate(2))
        self.assertIsNone(estimate(4))
        draw = estimate(6)
        self.assertAlmostEqual(draw["power_kw"], 1.61)
        self.assertEqual(draw["sample_count"], 4)
        for second in range(1, 61):
            draw = estimate(6+second/60)
        self.assertIsNotNone(draw)
        self.assertLess(draw["sample_count"], 10)
        rt.executor._sessions["evse"]["target_current_a"] = 10
        states["number.charge_limit"].state = "10"
        self.assertIsNone(estimate(7))

    async def test_long_lived_receipt_views_filter_without_truncating_originals(self):
        rt, _, _ = rig()
        at = datetime.now(timezone.utc)
        history = []
        for index in range(1001):
            end = at-timedelta(days=1000-index)
            history.append({"charger_id": "evse", "asset_id": "car" if index % 2 else "old",
                            "started_at": (end-timedelta(hours=1)).isoformat(),
                            "ended_at": end.isoformat()})
        # Restore exercises the same retained history path as native Store.
        snapshot = rt.executor.export_state()
        snapshot["sessions"] = history
        revision = rt.executor.session_history_revision
        rt.executor.restore_state(snapshot)
        self.assertGreater(rt.executor.session_history_revision, revision)
        self.assertEqual(len(rt.executor.completed_sessions()), 1001)
        recent = rt.executor.completed_sessions(limit=200, asset_id="car")
        self.assertEqual(len(recent), 200)
        self.assertEqual(recent[-1], history[-2])
        self.assertEqual(rt.executor.completed_sessions(limit=0), [])
        self.assertEqual(rt.executor.completed_sessions(
            start=at-timedelta(hours=48), end=at+timedelta(hours=1)), history[-3:])
        self.assertEqual(rt.executor.export_state()["sessions"], history)

    async def test_prior_session_draw_receipt_reuse_and_changed_context(self):
        rt, states, _ = rig(group_kw=3.6)
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.68,
                       voltage_v=230, min_current_a=6, max_current_a=16, current_step_a=1,
                       current_control_entity="number.charge_limit",
                       current_readback_entity="sensor.actual_current")
        asset = rt.configuration["assets"][0]
        asset["soc_entity"] = "sensor.car_soc"
        states["number.charge_limit"] = native = state(6, "A")
        native.attributes.update(min=6, max=16, step=1)
        states["sensor.actual_current"] = state(0, "A")
        states["sensor.car_soc"] = state(50, "%")
        self.assertEqual((await rt.executor.execute("evse", "start", current_a=15))["status"],
                         "confirmed")
        from multicharge_physical_execution_test.source_evidence import number, Evidence
        now = datetime.now(timezone.utc)
        # Clock-controlled source reports in a completed six-minute window.
        session = rt.executor._sessions["evse"]
        session["started_at"] = session["confirmed_at"] = now-timedelta(minutes=6)
        for minute in (6, 4, 2, 0):
            at = now-timedelta(minutes=minute)
            states["sensor.actual_power"].state = "1610"
            states["sensor.actual_current"].state = "7"
            for source in states.values():
                source.last_updated = at
            draw = rt.executor.qualified_session_draw(
                charger, asset, at, number(rt.hass, "sensor.actual_power", "power", at),
                Evidence(50, "ok", at, "NATIVE_SOC"),
            )
        self.assertIsNotNone(draw)
        self.assertAlmostEqual(draw["setpoint_kw"], 3.45)
        stopped = await rt.executor.execute("evse", "stop")
        self.assertEqual(stopped["status"], "confirmed")
        self.assertEqual(len(rt.executor.completed_sessions()), 1)
        snapshot = rt.executor.export_state()
        rt.executor.restore_state(snapshot)
        at = datetime.now(timezone.utc)
        def prior(c=charger, a=asset, level=52, stamp=at):
            return rt.executor.prior_session_draw(
                c, a, stamp, Evidence(level, "ok", stamp, "NATIVE_SOC"),
            )
        self.assertEqual(prior()["basis"], "qualified_prior_session")
        self.assertAlmostEqual(prior()["power_kw"], 1.61)
        self.assertIsNone(prior(level=70))
        self.assertIsNone(prior(c={**charger, "voltage_v": 240}))
        self.assertIsNone(prior(a={**asset, "id": "different"}))
        self.assertIsNone(prior(a={**asset, "soc_entity": "sensor.other_soc"}))
        self.assertIsNone(prior(stamp=at+timedelta(days=31)))
        # Unknown/missing context does not inherit a prior observation.
        self.assertIsNone(rt.executor.prior_session_draw(
            charger, asset, at, Evidence(None, "unknown", None, "NO_SOC")))
        rt.executor._session_history.append({
            **rt.executor._session_history[-1], "draw_evidence": None,
        })
        self.assertIsNone(prior())

    async def test_adjustable_native_ceiling_accepts_lower_actual_vehicle_draw(self):
        rt, states, services = rig(group_kw=3.6)
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.68,
                       voltage_v=230, min_current_a=6, max_current_a=16, current_step_a=1,
                       current_control_entity="number.charge_limit",
                       current_readback_entity="sensor.actual_current")
        entity = state(6, "A")
        entity.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = entity
        states["sensor.actual_current"] = state(0, "A")
        original = services.async_call
        async def vehicle_draw(domain, service, data, **kwargs):
            await original(domain, service, data, **kwargs)
            if service == "turn_on" or (service == "set_value"
                                        and states["switch.evse_control"].state == "on"):
                states["sensor.actual_current"].state = "7"
                states["sensor.actual_current"].last_updated = datetime.now(timezone.utc)
                states["sensor.actual_power"].state = "1610"
                states["sensor.actual_power"].last_updated = datetime.now(timezone.utc)
        services.async_call = vehicle_draw
        started = await rt.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        self.assertEqual(started["measured_power_kw"], 1.61)
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 15)
        await rt.executor.supervise()
        self.assertEqual(states["switch.evse_control"].state, "on")
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")

    async def test_native_adjustable_bounds_and_setpoint_with_power_without_amp_sensor(self):
        rt, states, services = rig(group_kw=3.6)
        cfg = rt.configuration["chargers"][0]
        cfg.update(kind="variable_current", rated_power_kw=3.68,
                   voltage_v=230, current_control_entity="number.charge_limit")
        rt.configuration = validate_configuration(rt.configuration)
        entity = state(6, "A")
        entity.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = entity
        rt.refresh()
        started = await rt.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        self.assertEqual(services.calls[0][2]["value"], 15)
        self.assertNotIn("min_current_a", rt.configuration["chargers"][0])
        self.assertEqual((await rt.executor.execute("evse", "set_current", current_a=10))["reason"],
                         "NATIVE_SETPOINT_AND_POWER_READBACK")
        await rt.executor.supervise()
        self.assertEqual(states["switch.evse_control"].state, "on")
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")

    async def test_zero_origin_native_current_starts_without_extra_resident_action(self):
        rt, states, services = rig(group_kw=3.6, mode="Automatic")
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.6,
                       current_control_entity="number.charge_limit")
        # Known installation facts, no duplicate current or resident settings.
        charger["voltage_v"] = 230
        rt.executor._plug_confirmations.clear()
        native = state(16, "A")
        native.attributes.update(min=0, max=16, step=1)
        states["number.charge_limit"] = native
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=at.minute//15*15, second=0, microsecond=0)
        for sample in states.values():
            sample.last_updated = quarter+timedelta(seconds=1)
        rt.refresh(quarter)
        effective = rt.executor.effective_charger(charger)
        self.assertEqual((effective["min_current_a"], effective["max_current_a"],
                          effective["current_step_a"]), (6, 16, 1))
        self.assertTrue(rt.assessment.plan.slots)
        self.assertTrue(all(6 <= slot.current_a <= 15 for slot in rt.assessment.plan.slots))
        await rt.executor.advance_plan(quarter)
        self.assertEqual([call[1] for call in services.calls], ["set_value", "turn_on"])
        self.assertTrue(rt.executor.accepted_slots())
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")
        self.assertNotIn("min_current_a", charger)
        self.assertNotIn("dedicated_asset_id", charger)
        self.assertEqual((effective["phase_count"], effective["voltage_v"]), (1, 230))
        # A fresh runtime with the unchanged existing config needs no button.
        restarted = MultiChargeRuntime(rt.hass, rt.configuration)
        restarted.refresh(quarter)
        self.assertTrue(restarted.assessment.plan.slots)
        self.assertEqual(restarted.executor.connection_confirmation(charger, quarter)["basis"],
                         "user_assignment")

    async def test_ac_defaults_respect_native_floor_and_configured_topology(self):
        rt, states, services = rig()
        charger = rt.configuration["chargers"][0]
        charger.pop("phase_count", None)
        charger.update(kind="variable_current", current_control_entity="number.limit")
        native = state(16, "A")
        native.attributes.update(min=2, max=16, step=1)
        states["number.limit"] = native
        effective = rt.executor.effective_charger(charger)
        self.assertEqual(effective["min_current_a"], 6)
        self.assertIsNone(effective.get("phase_count"))
        self.assertIsNone(effective.get("voltage_v"))
        rt.refresh()
        self.assertEqual(rt.excluded["evse"], "ELECTRICAL_WIRING_UNVERIFIED")
        self.assertFalse(rt.assessment.plan.slots)
        self.assertEqual(services.calls, [])
        charger["min_current_a"] = 2
        charger["max_current_a"] = 16
        self.assertEqual(rt.executor.effective_charger(charger)["min_current_a"], 6)
        native.attributes.update(min=8)
        self.assertEqual(rt.executor.effective_charger(charger)["min_current_a"], 8)
        charger.update(phase_count=3, voltage_v=240)
        effective = rt.executor.effective_charger(charger)
        self.assertEqual((effective["phase_count"], effective["voltage_v"]), (3, 240))
        charger.pop("phase_count")
        charger.pop("voltage_v")
        charger["circuit_id"] = "shared"
        effective = rt.executor.effective_charger(charger)
        self.assertIsNone(effective.get("phase_count"))
        self.assertIsNone(effective.get("voltage_v"))
        self.assertEqual(rt.executor._requested_current(effective, 8,
                         datetime.now(timezone.utc))[0], "ELECTRICAL_WIRING_UNVERIFIED")
        self.assertEqual(services.calls, [])

    async def test_zero_origin_grid_respects_native_step_and_no_positive_range(self):
        rt, states, services = rig()
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", current_control_entity="number.limit")
        native = state(16, "A")
        native.attributes.update(min=0, max=16, step=4)
        states["number.limit"] = native
        effective = rt.executor.effective_charger(charger)
        self.assertEqual((effective["min_current_a"], effective["max_current_a"],
                          effective["current_step_a"]), (8, 16, 4))
        native.attributes.update(max=4)
        self.assertIsNone(rt.executor.effective_charger(charger)["min_current_a"])
        self.assertEqual(services.calls, [])

    async def test_effective_current_intersects_native_and_configured_grid(self):
        rt, states, services = rig(group_kw=7.5, mode="Automatic")
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=7.36,
                       voltage_v=230, min_current_a=6, max_current_a=32,
                       current_step_a=2, current_control_entity="number.charge_limit")
        native = state(6, "A")
        native.attributes.update(min=6, max=15, step=1)
        states["number.charge_limit"] = native
        effective = rt.executor.effective_charger(charger)
        self.assertEqual((effective["min_current_a"], effective["max_current_a"],
                          effective["current_step_a"]), (6, 14, 2))
        self.assertEqual(charger["max_current_a"], 32)
        rt.refresh()
        self.assertTrue(rt.assessment.plan.slots)
        self.assertTrue(all(slot.current_a <= 14 for slot in rt.assessment.plan.slots))
        native.attributes.update(min=7, max=15, step=2)
        effective = rt.executor.effective_charger(charger)
        self.assertIsNone(effective["max_current_a"])
        rt.refresh()
        self.assertFalse(rt.assessment.plan.slots)
        self.assertTrue(rt.forecast_assessment.plan.slots)
        self.assertEqual(services.calls, [])

    async def test_native_capability_loss_invalidates_firm_plan_and_recovers(self):
        rt, states, services = rig(group_kw=7.5, mode="Automatic")
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=7.36,
                       voltage_v=230, phase_count=1, min_current_a=6, max_current_a=32,
                       current_step_a=1, current_control_entity="number.charge_limit")
        native = state(6, "A")
        native.attributes.update(min=0, max=16, step=1)
        states["number.charge_limit"] = native
        rt.refresh()
        self.assertTrue(rt.assessment.plan.slots)
        for reason, invalid in (
            ("CURRENT_CONTROL_UNAVAILABLE", state("unavailable", "A")),
            ("NATIVE_CURRENT_UNIT_UNSUPPORTED", state(6, "kW")),
            ("NATIVE_CURRENT_CAPABILITY_UNVERIFIED", state(6, "A")),
        ):
            if reason == "NATIVE_CURRENT_UNIT_UNSUPPORTED":
                invalid.attributes.update(min=0, max=16, step=1)
            states["number.charge_limit"] = invalid
            rt.refresh()
            self.assertEqual(rt.excluded["evse"], reason)
            self.assertFalse(rt.assessment.plan.slots)
            self.assertIsNone(rt.executor.effective_charger(charger)["max_current_a"])
            self.assertEqual(charger["max_current_a"], 32)
        states["number.charge_limit"] = native
        rt.refresh()
        self.assertTrue(rt.assessment.plan.slots)
        self.assertEqual(rt.executor.effective_charger(charger)["max_current_a"], 16)
        self.assertEqual(services.calls, [])

    async def test_late_native_controls_requalify_without_reload_or_write(self):
        rt, states, services = rig(group_kw=7.5, mode="Automatic")
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.68,
                       voltage_v=230, phase_count=1, min_current_a=6,
                       max_current_a=16, current_step_a=1,
                       current_control_entity="number.charge_limit")
        switch_id, power_id, cable_id = (charger[k] for k in (
            "control_entity", "power_entity", "connected_entity"))
        original = {key: states.pop(key) for key in (switch_id, power_id, cable_id)}
        ex = rt.executor
        def capability():
            rt.refresh()
            return ex.capabilities()["evse"]

        self.assertEqual(capability()["resident_default_reason"], "NATIVE_SWITCH_UNAVAILABLE")
        states[switch_id] = original[switch_id]
        self.assertFalse(capability()["resident_start_allowed"])
        states[cable_id] = original[cable_id]
        self.assertFalse(capability()["resident_start_allowed"])
        native = state(6, "A")
        native.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = native
        self.assertFalse(capability()["resident_start_allowed"])
        states[power_id] = original[power_id]
        self.assertTrue(capability()["resident_start_allowed"])
        states[switch_id] = state("unavailable")
        self.assertEqual(capability()["resident_default_reason"], "NATIVE_SWITCH_UNAVAILABLE")
        states[switch_id] = original[switch_id]
        self.assertTrue(capability()["resident_start_allowed"])
        self.assertEqual(services.calls, [])

    async def test_control_loss_is_transition_logged_and_recovers_idle_without_write(self):
        rt, sources, services = rig()
        ex = rt.executor
        switch_id = "switch.evse_control"
        sources.pop(switch_id)
        with self.assertLogs(ex.__class__.__module__, level="INFO") as logs:
            await ex.supervise()
            await ex.supervise()
            sources[switch_id] = state("unavailable")
            await ex.supervise()
            await ex.supervise()
            sources[switch_id] = state("unknown")
            await ex.supervise()
            sources[switch_id] = state("invalid")
            await ex.supervise()
            sources[switch_id] = state("off")
            await ex.supervise()
        self.assertEqual(len(logs.records), 5)
        self.assertEqual(services.calls, [])
        self.assertTrue(ex.capabilities()["evse"]["start_allowed"])

    async def test_owned_control_gap_with_source_return_preserves_unknown_interruption(self):
        rt, sources, services = rig()
        ex = rt.executor
        self.assertEqual((await ex.execute("evse", "start"))["status"], "confirmed")
        charger = rt.configuration["chargers"][0]
        sources["switch.evse_control"] = state("unavailable")
        ex.observe_control_source(charger, sources["switch.evse_control"])
        # Both events may be coalesced before supervision runs. Do not recover
        # the previous live session merely because the same ON state returns.
        sources["switch.evse_control"] = state("on")
        sources["sensor.meter"] = state(5.5, "kWh")
        self.assertEqual(ex.session_snapshot(), {})
        self.assertIsNotNone(ex.export_state()["interrupted_sessions"]["evse"]["control_lost_at"])
        await ex.supervise()
        self.assertEqual([row[1] for row in services.calls], ["turn_on", "turn_off"])
        self.assertEqual(ex.session_snapshot(), {})
        receipt = ex.completed_sessions()[-1]
        self.assertEqual(receipt["continuity_quality"], "unknown")
        self.assertIsNone(receipt["actual_energy_kwh"])
        self.assertTrue(receipt["recovery_stop_confirmed"])
        await ex.supervise()
        self.assertEqual(len(services.calls), 2)

    async def test_resident_stop_during_control_loss_preserves_hold_and_reconciles(self):
        rt, sources, services = rig()
        ex = rt.executor
        self.assertEqual((await ex.execute("evse", "start"))["status"], "confirmed")
        sources["switch.evse_control"] = state("unavailable")
        outcome = await ex.execute("evse", "manual_stop")
        self.assertEqual(outcome["status"], "execution_unknown")
        self.assertFalse(outcome["service_sent"])
        self.assertEqual(ex.export_state()["paused"], ["evse"])
        self.assertIn("evse", ex.export_state()["interrupted_sessions"])
        await ex.supervise()
        self.assertEqual([row[1] for row in services.calls], ["turn_on"])
        sources["switch.evse_control"] = state("on")
        await ex.supervise()
        self.assertEqual([row[1] for row in services.calls], ["turn_on", "turn_off"])
        self.assertEqual(ex.export_state()["paused"], ["evse"])
        self.assertEqual(ex.completed_sessions()[-1]["continuity_quality"], "unknown")

    async def test_control_loss_checkpoint_restart_requires_post_gap_readback(self):
        rt, sources, services = rig()
        ex = rt.executor
        self.assertEqual((await ex.execute("evse", "start"))["status"], "confirmed")
        charger = rt.configuration["chargers"][0]
        sources["switch.evse_control"] = state("unavailable")
        ex.observe_control_source(charger, sources["switch.evse_control"])
        await ex.supervise()
        snapshot = ex.export_state()
        restored = MultiChargeRuntime(rt.hass, rt.configuration)
        restored.executor.restore_state(snapshot)
        self.assertTrue(restored.executor._persistence_verified)
        self.assertEqual(restored.executor.session_snapshot(), {})
        await restored.executor.supervise()
        self.assertEqual([row[1] for row in services.calls], ["turn_on"])
        # The provider offers OFF and zero, but both observations predate the
        # detected gap. The existing STOP executor must obtain new readback.
        sources["switch.evse_control"] = state("off")
        sources["sensor.actual_power"] = state(0, "W")
        await restored.executor.supervise()
        self.assertEqual([row[1] for row in services.calls], ["turn_on", "turn_off"])
        receipt = restored.executor.completed_sessions()[-1]
        self.assertEqual(receipt["continuity_quality"], "unknown")
        self.assertIsNone(receipt["duration_minutes"])
        self.assertFalse(restored.executor.capabilities()["evse"]["recovery_required"])

    async def test_control_loss_fresh_idle_recovery_needs_no_duplicate_stop(self):
        rt, sources, services = rig()
        ex = rt.executor
        self.assertEqual((await ex.execute("evse", "start"))["status"], "confirmed")
        charger = rt.configuration["chargers"][0]
        sources["switch.evse_control"] = state("unavailable")
        ex.observe_control_source(charger, sources["switch.evse_control"])
        await ex.supervise()
        for key, value, unit in (("switch.evse_control", "off", None),
                                 ("sensor.actual_power", 0, "W")):
            sources[key] = state(value, unit)
            sources[key].last_updated = datetime.now(timezone.utc)
        await ex.supervise()
        self.assertEqual([row[1] for row in services.calls], ["turn_on"])
        self.assertTrue(ex.completed_sessions()[-1]["recovery_stop_confirmed"])
        self.assertFalse(ex.capabilities()["evse"]["recovery_required"])

    async def test_unselected_connection_never_queries_native_state_with_none(self):
        rt, states, services = rig()
        charger = rt.configuration["chargers"][0]
        charger.pop("connected_entity")

        def get(entity_id):
            # Real HA StateMachine.get requires a string, unlike dict.get.
            self.assertIsInstance(entity_id, str)
            return states.get(entity_id)

        rt.hass.states.get = get
        at = datetime.now(timezone.utc)
        self.assertIsNone(rt.executor.connection_confirmation(charger, at))
        self.assertEqual(services.calls, [])

    async def test_observed_origin_outage_replaces_unchanged_bridge_epoch(self):
        rt, states, services = rig()
        charger = rt.configuration["chargers"][0]
        charger["connected_entity"] = "sensor.bridge"
        bridge = state("connected")
        native = state("Preparing")
        bridge.attributes.update(source_type="native_charger_status",
                                 source_entity_id="sensor.native", raw_status="Preparing")
        states.update({"sensor.bridge": bridge, "sensor.native": native})
        at = datetime.now(timezone.utc)
        ex = rt.executor
        first = ex.connection_confirmation(charger, at)
        self.assertIsNotNone(first)
        ex.invalidate_connection_origin(charger)
        native.state = "unavailable"
        self.assertIsNone(ex.connection_confirmation(charger, at))
        native.state = "Preparing"
        native.last_updated = at + timedelta(seconds=1)
        native.last_changed = native.last_updated
        result = ex.connection_confirmation(charger, at + timedelta(seconds=1))
        self.assertIsNotNone(result)
        self.assertNotEqual(first["connected_at"], result["connected_at"])
        self.assertEqual(ex.connection_confirmation(charger, at + timedelta(seconds=2)), result)
        self.assertEqual(services.calls, [])

    async def test_wrong_native_current_unit_rejected_before_service(self):
        rt, states, services = rig(group_kw=3.6)
        charger = rt.configuration["chargers"][0]
        charger.update(kind="variable_current", rated_power_kw=3.68,
                       voltage_v=230, min_current_a=6, max_current_a=16,
                       current_step_a=1, current_control_entity="number.charge_limit")
        native = state(6, "kW")
        native.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = native
        reason, _ = rt.executor._requested_current(charger, 10, datetime.now(timezone.utc))
        self.assertEqual(reason, "NATIVE_CURRENT_UNIT_UNSUPPORTED")
        self.assertFalse(services.calls)

    async def test_verified_adjustable_native_setpoint_and_physical_start(self):
        rt, states, services = rig(group_kw=7.5)
        cfg = rt.configuration["chargers"][0]
        cfg.update(kind="variable_current", rated_power_kw=3.7,
                   phase_ids=["L1"], voltage_v=230,
                   min_current_a=6, max_current_a=16, current_step_a=1,
                   circuit_id="drive", circuit_limit_a=16,
                   current_control_entity="number.charge_limit",
                   current_readback_entity="sensor.actual_current")
        number_state = state(6, "A")
        number_state.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = number_state
        states["sensor.actual_current"] = state(0, "A")
        rt.configuration["controller"]["phase_limits_a"] = {"L1": 16}
        self.assertTrue(rt.executor.capabilities()["evse"]["start_allowed"])
        started = await rt.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        self.assertEqual([x[1] for x in services.calls[:2]], ["set_value", "turn_on"])
        adjusted = await rt.executor.execute("evse", "set_current", current_a=8)
        self.assertEqual(adjusted["status"], "confirmed")
        self.assertEqual(services.calls[-1][:2], ("number", "set_value"))
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 8)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")

    async def test_user_charger_power_limit_bounds_real_amp_commands(self):
        rt, states, services = rig(group_kw=7.5)
        rt.configuration["controller"]["phase_limits_a"] = {"L1": 16}
        rt.configuration["chargers"][0].update(
            kind="variable_current", rated_power_kw=3.68,
            phase_ids=["L1"], voltage_v=230,
            min_current_a=6, max_current_a=16, current_step_a=1,
            min_charging_power_kw=1.84, max_charging_power_kw=2.76,
            circuit_id="drive", circuit_limit_a=16,
            current_control_entity="number.charge_limit",
            current_readback_entity="sensor.actual_current",
        )
        limit = state(6, "A")
        limit.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = limit
        states["sensor.actual_current"] = state(0, "A")
        result = await rt.executor.execute("evse", "start")
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(services.calls[0][2]["value"], 12)
        too_high = await rt.executor.execute("evse", "set_current", current_a=13)
        too_low = await rt.executor.execute("evse", "set_current", current_a=7)
        self.assertEqual(too_high["reason"], "ABOVE_USER_CHARGING_POWER_MAXIMUM")
        self.assertEqual(too_low["reason"], "BELOW_USER_CHARGING_POWER_MINIMUM")
        self.assertEqual(len(services.calls), 2)
        valid = await rt.executor.execute("evse", "set_current", current_a=10)
        self.assertEqual(valid["status"], "confirmed")
        self.assertEqual(services.calls[-1][2]["value"], 10)

    async def test_force_charge_selects_highest_safe_verified_current(self):
        rt, states, services = rig(group_kw=3)
        rt.configuration["controller"]["phase_limits_a"] = {"L1": 12}
        rt.configuration["chargers"][0].update(
            kind="variable_current", rated_power_kw=3.7,
            phase_ids=["L1"], voltage_v=230,
            min_current_a=6, max_current_a=16, current_step_a=1,
            circuit_id="drive", circuit_limit_a=14,
            current_control_entity="number.charge_limit",
            current_readback_entity="sensor.actual_current",
        )
        entity = state(6, "A")
        entity.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = entity
        states["sensor.actual_current"] = state(0, "A")
        outcome = await rt.executor.execute("evse", "start")
        self.assertEqual(outcome["status"], "confirmed")
        self.assertEqual(services.calls[0][2]["value"], 12)
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 12)


    async def test_automatic_modes_require_qualified_interval_sources(self):
        for mode in ("Automatic", "Economy", "Solar", "Ready By"):
            rt, states, services = rig(mode=mode)
            at = datetime.now(timezone.utc)
            quarter = at.replace(minute=(at.minute // 15) * 15,
                                 second=0, microsecond=0)
            rt.configuration["assets"][0]["ready_by"] = (
                quarter + timedelta(hours=1)
            ).isoformat()
            if mode == "Economy":
                rt.configuration["controller"]["price_entity"] = "sensor.price"
                meter = state("ready")
                meter.attributes = {
                    "kind": "effective_price_kwh", "currency": "EUR",
                    "valid_until": (quarter + timedelta(hours=1)).isoformat(),
                    "intervals": [{"start": quarter.isoformat(),
                                   "end": (quarter + timedelta(hours=1)).isoformat(),
                                   "value": -0.04}],
                }
                states["sensor.price"] = meter
            if mode == "Solar":
                rt.configuration["controller"]["solar_entity"] = "sensor.solar"
                available = state("ready")
                available.attributes = {
                    "kind": "solar_limit_kw",
                    "valid_until": (quarter + timedelta(hours=1)).isoformat(),
                    "intervals": [{"start": quarter.isoformat(),
                                   "end": (quarter + timedelta(hours=1)).isoformat(),
                                   "value": 2.5}],
                }
                states["sensor.solar"] = available
            for row in states.values():
                row.last_updated = quarter + timedelta(seconds=1)
            rt.refresh(quarter)
            await rt.executor.advance_plan(quarter)
            self.assertEqual([c[1] for c in services.calls], ["turn_on"], mode)
            self.assertEqual(len(rt.executor.accepted_slots()), 1, mode)
            self.assertTrue(rt.executor._inflight, mode)

    async def test_persisted_intent_blocks_restart_replay_until_reconciled(self):
        class MemoryStore:
            def __init__(self):
                self.data = None
            async def async_save(self, data):
                self.data = data

        rt, states, services = rig(mode="Automatic")
        store = MemoryStore()
        rt.attach_control_store(store, None)
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=(at.minute // 15) * 15,
                             second=0, microsecond=0)
        for row in states.values():
            row.last_updated = quarter + timedelta(seconds=1)
        rt.refresh(quarter)
        await rt.executor.advance_plan(quarter)
        self.assertEqual(store.data["schema_major"], 1)
        self.assertTrue(store.data["inflight"])
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"],
                         "confirmed")
        new = MultiChargeRuntime(rt.hass, rt.configuration)
        new.attach_control_store(store, store.data)
        new.refresh(quarter)
        before = len(services.calls)
        await new.executor.advance_plan(quarter)
        self.assertEqual(len(services.calls), before)
        self.assertFalse(new.executor.accepted_slots() == {})

    async def test_unresolved_owner_hold_remains_visible_during_peer_session(self):
        rt, _, services = rig()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        self.assertEqual(rt.executor.unresolved_intent_keys(), set())
        self.assertEqual(rt.live_state()["action_health"], "confirmed")
        rt.executor._inflight["other_asset"] = "unresolved-fingerprint"
        self.assertEqual(rt.executor.unresolved_intent_keys(), {"other_asset"})
        self.assertEqual(rt.live_state()["action_health"], "hold")
        self.assertEqual(rt.executor.session_snapshot()["evse"]["asset_id"], "car")
        self.assertEqual([row[1] for row in services.calls], ["turn_on"])

    async def test_soc_vehicle_waits_then_draws_without_repeat_start(self):
        for kind in ("on_off", "variable_current"):
            with self.subTest(kind=kind):
                rt, sources, services = rig(group_kw=8, mode="Automatic")
                asset, charger = rt.configuration["assets"][0], rt.configuration["chargers"][0]
                asset.pop("requested_kwh")
                asset.update(soc_entity="sensor.battery", target_soc=75,
                             capacity_kwh=20, charge_efficiency=0.9)
                sources["sensor.battery"] = state(50, "%")
                if kind == "variable_current":
                    charger.update(kind=kind, rated_power_kw=3.68, voltage_v=230,
                        min_current_a=6, max_current_a=16, current_step_a=1,
                        current_control_entity="number.charge_limit",
                        current_readback_entity="sensor.actual_current")
                    sources["number.charge_limit"] = state(6, "A")
                    sources["number.charge_limit"].attributes.update(min=6, max=16, step=1)
                    sources["sensor.actual_current"] = state(0, "A")
                original = services.async_call

                async def waiting(*args, **kwargs):
                    await original(*args, **kwargs)
                    if args[1] == "turn_on":
                        sources["sensor.actual_power"] = state(0, "W")
                        sources["sensor.actual_power"].last_updated = datetime.now(timezone.utc)
                        if kind == "variable_current":
                            sources["sensor.actual_current"] = state(0, "A")
                            sources["sensor.actual_current"].last_updated = datetime.now(timezone.utc)

                services.async_call = waiting
                at = datetime.now(timezone.utc)
                quarter = at.replace(minute=(at.minute // 15) * 15, second=0, microsecond=0)
                for source in sources.values():
                    source.last_updated = quarter + timedelta(seconds=1)
                rt.refresh(quarter)
                await rt.executor.advance_plan(quarter)
                self.assertEqual(rt.executor.snapshot()["evse"]["reason"],
                                 "ENABLED_WAITING_FOR_VEHICLE")
                self.assertIn("evse", rt.executor.session_snapshot())
                self.assertEqual(rt.charger_states()["evse"]["operational_status"],
                                 {"status": "idle", "reason": "ENABLED_WAITING_FOR_VEHICLE"})
                await rt.executor.supervise()
                self.assertEqual(sources["switch.evse_control"].state, "on")
                sources["sensor.actual_power"] = state(1000, "W")
                if kind == "variable_current":
                    sources["sensor.actual_current"] = state(4, "A")
                rt.refresh()
                await rt.executor.supervise()
                self.assertEqual(rt.charger_states()["evse"]["operational_status"]["status"],
                                 "charging")
                self.assertEqual([row[1] for row in services.calls].count("turn_on"), 1)
                sources["sensor.battery"] = state(75, "%")
                sources["sensor.meter"] = state(5.5, "kWh")
                sources["sensor.meter"].last_updated = datetime.now(timezone.utc)
                rt.refresh()
                await rt.executor.supervise()
                self.assertEqual(sources["switch.evse_control"].state, "off")
                receipt = rt.executor.completed_sessions()[-1]
                self.assertIsNone(receipt["duration_minutes"])
                self.assertEqual(receipt["actual_energy_kwh"], 0.5)
                self.assertEqual(rt.executor._inflight, {})

    async def test_external_setpoint_change_is_not_confused_with_vehicle_taper(self):
        rt, sources, services = rig(group_kw=8)
        rt.configuration["chargers"][0].update(
            kind="variable_current", rated_power_kw=3.68, voltage_v=230,
            min_current_a=6, max_current_a=16, current_step_a=1,
            current_control_entity="number.charge_limit",
            current_readback_entity="sensor.actual_current",
        )
        native = state(6, "A")
        native.attributes.update(min=6, max=16, step=1)
        sources["number.charge_limit"] = native
        sources["sensor.actual_current"] = state(0, "A")
        self.assertEqual((await rt.executor.execute("evse", "start", current_a=6))["status"],
                         "confirmed")
        # The car can taper or suspend acceptance without changing its grant.
        sources["sensor.actual_current"] = state(0, "A")
        sources["sensor.actual_power"] = state(0, "W")
        await rt.executor.supervise()
        self.assertIn("evse", rt.executor.session_snapshot())
        self.assertEqual(sources["switch.evse_control"].state, "on")
        # A second app changes the EVSE ceiling while actual draw is still zero.
        native.state = "16"
        native.last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertEqual(sources["switch.evse_control"].state, "off")
        self.assertNotIn("evse", rt.executor.session_snapshot())
        self.assertEqual([row[1] for row in services.calls],
                         ["set_value", "turn_on", "turn_off"])

    async def test_external_off_on_gap_does_not_claim_continuous_finite_progress(self):
        rt, sources, services = rig()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        # The coalesced source callback sees a new ON epoch, not the
        # intermediate OFF. Do not assign the intervening energy to our run.
        sources["switch.evse_control"].last_changed = datetime.now(timezone.utc)
        sources["sensor.meter"] = state(5.5, "kWh")
        await rt.executor.supervise()
        self.assertEqual([row[1] for row in services.calls], ["turn_on", "turn_off"])
        self.assertEqual(rt.executor.session_snapshot(), {})
        receipt = rt.executor.completed_sessions()[-1]
        self.assertEqual(receipt["continuity_quality"], "unknown")
        self.assertIsNone(receipt["actual_energy_kwh"])
        self.assertIsNone(receipt["duration_minutes"])
        self.assertTrue(receipt["recovery_stop_confirmed"])
        self.assertEqual(rt.executor._inflight, {})
        self.assertEqual((await rt.executor.execute("evse", "start"))["reason"],
                         "ASSET_MEASURED_PROGRESS_UNAVAILABLE")

    async def test_external_off_with_draw_is_reconciled_without_owned_session(self):
        rt, sources, services = rig(mode="Automatic")
        sources["sensor.actual_power"] = state(1600, "W")
        self.assertEqual(rt.executor.session_snapshot(), {})
        await rt.executor.supervise()
        self.assertEqual([row[1] for row in services.calls], ["turn_off"])
        self.assertEqual(sources["sensor.actual_power"].state, "0")
        self.assertEqual(rt.executor.completed_sessions(), [])
        await rt.executor.supervise()
        self.assertEqual(len(services.calls), 1)

    async def test_external_owner_off_with_draw_is_never_commanded(self):
        rt, sources, services = rig(owner="external", commissioned=False)
        sources["sensor.actual_power"] = state(1600, "W")
        await rt.executor.supervise()
        self.assertEqual(services.calls, [])

    async def test_idle_quarantine_recovers_automatically_with_new_observation(self):
        rt, sources, services = rig()
        rt.executor._quarantine.add("evse")
        request_at = datetime.now(timezone.utc)
        rt.executor._outcomes["evse"] = {
            "status": "execution_unknown", "requested_at": request_at.isoformat(),
        }
        # The idle reading predates the uncertain action; verify a real STOP.
        await rt.executor.supervise()
        self.assertEqual([row[1] for row in services.calls], ["turn_off"])
        self.assertNotIn("evse", rt.executor._quarantine)
        self.assertEqual(rt.executor.completed_sessions(), [])
        rt.executor._quarantine.add("evse")
        rt.executor._outcomes["evse"] = {
            "status": "execution_unknown", "requested_at": request_at.isoformat(),
        }
        sources["sensor.actual_power"].last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertNotIn("evse", rt.executor._quarantine)
        self.assertEqual(len(services.calls), 1)

    async def test_orphaned_soc_intent_reconciles_only_with_verified_stop(self):
        for physical in ("idle", "on", "off_with_draw"):
            with self.subTest(physical=physical):
                rt, sources, services = rig(mode="Automatic")
                asset = rt.configuration["assets"][0]
                asset.pop("requested_kwh")
                asset.update({"soc_entity": "sensor.battery", "target_soc": 75,
                              "capacity_kwh": 20, "charge_efficiency": 0.9})
                sources["sensor.battery"] = state(50, "%")
                charger = rt.configuration["chargers"][0]
                fingerprint = rt.executor._intent_key(asset, charger, None)
                snapshot = rt.executor.export_state()
                snapshot["inflight"] = {"car": fingerprint}
                saved = []

                class MemoryStore:
                    async def async_save(self, data):
                        saved.append(data)

                rt.attach_control_store(MemoryStore(), snapshot)
                if physical == "on":
                    sources["switch.evse_control"] = state("on")
                if physical != "idle":
                    sources["sensor.actual_power"] = state(1600, "W")
                rt.refresh()
                self.assertEqual(rt.excluded["evse"], "UNRESOLVED_PREVIOUS_CHARGE_INTENT")
                goal = rt.goal_assessments["evse"]
                self.assertAlmostEqual(goal["required_grid_kwh"], 25 * 20 / 100 / 0.9)
                self.assertIsNone(goal["planned_grid_kwh"])
                self.assertIsNone(goal["shortfall_grid_kwh"])
                self.assertEqual(goal["status"], "cannot_assess")
                await rt.executor.supervise()
                self.assertEqual(rt.executor._inflight, {})
                self.assertEqual(rt.executor.completed_sessions(), [])
                self.assertEqual(rt.executor.session_snapshot(), {})
                self.assertEqual(saved[-1]["inflight"], {})
                self.assertEqual([c[1] for c in services.calls],
                                 ["turn_off"] if physical != "idle" else [])
                self.assertNotEqual(rt.excluded.get("evse"),
                                    "UNRESOLVED_PREVIOUS_CHARGE_INTENT")
                restored = MultiChargeRuntime(rt.hass, rt.configuration)
                restored.attach_control_store(MemoryStore(), saved[-1])
                self.assertEqual(restored.executor._inflight, {})

    async def test_orphaned_daily_soc_intent_recovers_after_deadline_rollover(self):
        from multicharge_physical_execution_test.planner import resolve_recurring_ready_by
        rt, sources, services = rig(mode="Automatic")
        at = datetime.now(timezone.utc)
        asset, charger = rt.configuration["assets"][0], rt.configuration["chargers"][0]
        asset.pop("requested_kwh")
        anchor = at - timedelta(days=3, minutes=30)
        asset.update({"soc_entity": "sensor.battery", "target_soc": 75,
                      "capacity_kwh": 20, "charge_efficiency": 0.9,
                      "ready_by": anchor.isoformat(), "ready_by_repeat": "daily"})
        sources["sensor.battery"] = state(50, "%")
        previous, _ = resolve_recurring_ready_by(
            anchor, at-timedelta(days=1), "daily", rt.hass.config.time_zone,
        )
        current, _ = resolve_recurring_ready_by(
            anchor, at, "daily", rt.hass.config.time_zone,
        )
        self.assertLess(previous, at)
        self.assertGreater(current, at)
        snapshot = rt.executor.export_state()
        snapshot["inflight"] = {"car": rt.executor._intent_key(asset, charger, previous)}
        rt.executor.restore_state(snapshot)
        rt.refresh()
        self.assertEqual(rt.excluded["evse"], "UNRESOLVED_PREVIOUS_CHARGE_INTENT")
        await rt.executor.supervise()
        self.assertEqual(rt.executor._inflight, {})
        self.assertEqual(rt.executor.completed_sessions(), [])
        self.assertEqual(services.calls, [])
        self.assertNotEqual(rt.excluded.get("evse"), "UNRESOLVED_PREVIOUS_CHARGE_INTENT")

    async def test_orphaned_intent_does_not_replay_unknown_progress(self):
        for case in ("finite", "mismatch", "unknown_soc", "unknown_power"):
            with self.subTest(case=case):
                rt, sources, services = rig(mode="Automatic")
                asset, charger = rt.configuration["assets"][0], rt.configuration["chargers"][0]
                if case != "finite":
                    asset.pop("requested_kwh")
                    asset.update({"soc_entity": "sensor.battery", "target_soc": 75,
                                  "capacity_kwh": 20, "charge_efficiency": 0.9})
                    sources["sensor.battery"] = state(
                        "unavailable" if case == "unknown_soc" else 50, "%")
                if case == "unknown_power":
                    sources["sensor.actual_power"] = state("unavailable", "W")
                fingerprint = ("old-unknown-fingerprint" if case == "mismatch"
                               else rt.executor._intent_key(asset, charger, None))
                snapshot = rt.executor.export_state()
                snapshot["inflight"] = {"car": fingerprint}
                rt.executor.restore_state(snapshot)
                await rt.executor.supervise()
                self.assertEqual(rt.executor._inflight, {"car": fingerprint})
                self.assertEqual(services.calls, [])
                self.assertEqual(rt.executor.completed_sessions(), [])

    async def test_orphaned_soc_recovery_persistence_failure_blocks_start(self):
        rt, sources, services = rig()
        asset, charger = rt.configuration["assets"][0], rt.configuration["chargers"][0]
        asset.pop("requested_kwh")
        asset.update({"soc_entity": "sensor.battery", "target_soc": 75,
                      "capacity_kwh": 20, "charge_efficiency": 0.9})
        sources["sensor.battery"] = state(50, "%")
        snapshot = rt.executor.export_state()
        snapshot["inflight"] = {"car": rt.executor._intent_key(asset, charger, None)}

        class FailingStore:
            async def async_save(self, data):
                raise OSError("store unavailable")

        rt.attach_control_store(FailingStore(), snapshot)
        await rt.executor.supervise()
        self.assertFalse(rt.executor._persistence_verified)
        self.assertEqual((await rt.executor.execute("evse", "start"))["reason"],
                         "CONTROL_STATE_UNVERIFIED")
        self.assertEqual(services.calls, [])

    async def test_corrupt_persisted_control_state_fails_closed(self):
        rt, _, services = rig()
        rt.executor.restore_state({"schema_major": 100, "inflight": {}})
        denied = await rt.executor.execute("evse", "start")
        self.assertEqual(denied["reason"], "CONTROL_STATE_UNVERIFIED")
        self.assertEqual(services.calls, [])
        self.assertTrue(rt.executor.capabilities()["evse"]["stop_allowed"])

    async def test_corrupt_store_is_not_overwritten_by_physical_stop_or_settings_save(self):
        from copy import deepcopy
        from unittest.mock import AsyncMock
        for corrupt_binding in (False, True):
            rt, states, services = rig()
            snapshot = rt.executor.export_state()
            if corrupt_binding:
                snapshot["power_bindings"] = {"evse": [
                    {"start": "bad-time", "entity": "sensor.actual_power"},
                ]}
            else:
                snapshot["sessions"] = [{"charger_id": "evse", "asset_id": "car",
                                         "started_at": "bad-time"}]
            original = deepcopy(snapshot)
            store = SimpleNamespace(async_save=AsyncMock())
            rt.attach_control_store(store, snapshot)
            self.assertFalse(rt.executor._persistence_verified)
            self.assertEqual((await rt.executor.execute("evse", "start"))["reason"],
                             "CONTROL_STATE_UNVERIFIED")
            # An already energized owned charger must still be stoppable.
            states["switch.evse_control"] = state("on")
            states["sensor.actual_power"] = state(1600, "W")
            stopped = await rt.executor.execute("evse", "stop")
            self.assertEqual(stopped["status"], "confirmed")
            self.assertEqual(states["sensor.actual_power"].state, "0")
            self.assertEqual([call[1] for call in services.calls], ["turn_off"])
            self.assertFalse(await rt.persist_control_state())
            store.async_save.assert_not_called()
            self.assertEqual(snapshot, original)
            self.assertTrue(await rt.executor.shutdown())
            store.async_save.assert_not_called()

    async def test_minimal_unassigned_charger_exposes_specific_manual_start_holds(self):
        """UC05/11/17: no SoC, price or PV prerequisite; no fake cable proof."""
        rt, sources, services = rig(owner="external", commissioned=False)
        charger = rt.configuration["chargers"][0]
        charger.pop("asset")
        cap = rt.executor.capabilities()["evse"]
        self.assertFalse(cap["manual_one_off_allowed"])
        self.assertEqual(cap["manual_one_off_reason"],
                         "EXTERNAL_WRITER_OWNS_CHARGER")

        charger["control_owner"] = "multicharge"
        charger["physical_commissioned"] = False
        cap = rt.executor.capabilities()["evse"]
        self.assertEqual(cap["manual_one_off_reason"],
                         "PHYSICAL_COMMISSIONING_REQUIRED")

        charger["physical_commissioned"] = True
        sources["binary_sensor.cable"] = state("off")
        cap = rt.executor.capabilities()["evse"]
        self.assertEqual(cap["manual_one_off_reason"], "PHYSICAL_CONNECTION_UNVERIFIED")
        denied = await rt.executor.execute(
            "evse", "start", manual_request={"duration_minutes": 15},
        )
        self.assertEqual(denied["status"], "rejected")
        self.assertEqual(services.calls, [], "Observed disconnect still prevents START")

        # A missing optional cable source is not a physical disconnect.
        sources.pop("binary_sensor.cable")
        cap = rt.executor.capabilities()["evse"]
        self.assertTrue(cap["manual_one_off_allowed"])
        self.assertEqual(cap["manual_one_off_reason"], "READY")
        self.assertEqual(cap["manual_goal_reasons"]["energy"], "PHYSICAL_CONNECTION_UNVERIFIED")
        outcome = await rt.executor.execute(
            "evse", "start", manual_request={"duration_minutes": 15},
        )
        self.assertEqual(outcome["status"], "confirmed")
        self.assertEqual(rt.executor.session_snapshot()["evse"]["asset_id"], None)
        self.assertEqual(
            rt.executor.session_snapshot()["evse"]["requested_duration_minutes"],
            15,
        )
        self.assertEqual(services.calls[0][1], "turn_on")

    async def test_corrupt_trailing_receipt_never_partially_restores_control_state(self):
        """UC23/26: validate every persisted field before mutating live truth."""
        rt, _, services = rig()
        rt.executor._completed["car"] = "prior-valid-intent"
        rt.executor._inflight["car"] = "prior-unresolved-intent"
        rt.executor._paused.add("evse")
        rt.executor._session_history = [{
            "charger_id": "evse", "asset_id": "car",
            "started_at": "2026-11-22T12:00:00+00:00",
            "ended_at": "2026-11-22T12:30:00+00:00",
            "duration_minutes": 30.0, "actual_energy_kwh": 0.3,
            "physical_stop_confirmed": True,
        }]
        original = rt.executor.export_state()
        candidate = {
            **original,
            "completed": {"car": "replacement-intent"},
            "inflight": {"car": "replacement-unsafe-intent"},
            "paused": [],
            "sessions": [
                dict(original["sessions"][0]),
                {**original["sessions"][0],
                 "ended_at": "not-an-ISO-date"},
            ],
        }
        rt.executor.restore_state(candidate)
        self.assertFalse(rt.executor._persistence_verified)
        self.assertEqual(rt.executor.export_state(), original,
                         "Late corrupt receipt cannot partially adopt intent/holds/history")
        denied = await rt.executor.execute("evse", "start")
        self.assertEqual(denied["reason"], "CONTROL_STATE_UNVERIFIED")
        self.assertEqual(services.calls, [])

    async def test_completed_measured_demand_is_retained_after_restart(self):
        class MemoryStore:
            def __init__(self):
                self.data = None
            async def async_save(self, data):
                self.data = data

        rt, states, services = rig(mode="Automatic")
        store = MemoryStore()
        rt.attach_control_store(store, None)
        at = datetime.now(timezone.utc)
        quarter = at.replace(minute=(at.minute // 15) * 15,
                             second=0, microsecond=0)
        for row in states.values():
            row.last_updated = quarter + timedelta(seconds=1)
        rt.refresh(quarter)
        await rt.executor.advance_plan(quarter)
        self.assertEqual(services.calls[0][1], "turn_on")
        states["sensor.meter"].state = "6.1"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertEqual(services.calls[-1][1], "turn_off")
        self.assertTrue(store.data["completed"])
        self.assertEqual(store.data["inflight"], {})
        rt.refresh(quarter)
        self.assertFalse(rt.assessment.plan.slots)
        restarted = MultiChargeRuntime(rt.hass, rt.configuration)
        restarted.attach_control_store(store, store.data)
        restarted.refresh(quarter)
        self.assertFalse(restarted.assessment.plan.slots)

    async def test_shared_phase_and_circuit_excess_block_without_any_write(self):
        rt, states, services = rig(group_kw=4)
        rt.configuration["controller"]["phase_limits_a"] = {"L1": 16}
        rt.configuration["controller"]["max_parallel"] = 2
        rt.configuration["chargers"][0].update(
            phase_ids=["L1"], voltage_v=230, fixed_current_a=10,
            circuit_id="common", circuit_limit_a=16)
        rt.configuration["chargers"].append({
            "id": "other", "name": "Other", "kind": "on_off",
            "rated_power_kw": 2, "phase_count": 1, "phase_ids": ["L1"],
            "voltage_v": 230, "fixed_current_a": 10,
            "circuit_id": "common", "circuit_limit_a": 16,
            "control_entity": "switch.other",
            "power_entity": "sensor.other_power",
            "control_owner": "external", "physical_commissioned": False,
        })
        states["switch.other"] = state("on")
        states["sensor.other_power"] = state(2000, "W")
        denied = await rt.executor.execute("evse", "start")
        self.assertEqual(denied["reason"], "SITE_PHASE_CURRENT_EXCEEDED")
        self.assertFalse(services.calls)


    async def test_binding_reduction_modulates_qualified_current_without_unsafe_stop(self):
        rt, states, services = rig(group_kw=4)
        rt.configuration["controller"]["phase_limits_a"] = {"L1": 16}
        rt.configuration["chargers"][0].update(
            kind="variable_current", rated_power_kw=3.7,
            phase_ids=["L1"], voltage_v=230,
            min_current_a=6, max_current_a=16, current_step_a=1,
            circuit_id="drive", circuit_limit_a=16,
            current_control_entity="number.charge_limit",
            current_readback_entity="sensor.actual_current",
        )
        entity = state(6, "A")
        entity.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = entity
        states["sensor.actual_current"] = state(0, "A")
        started = await rt.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 16)
        rt.configuration["controller"]["max_power_kw"] = 2.3
        await rt.executor.supervise()
        self.assertEqual(rt.executor.session_snapshot()["evse"]["target_current_a"], 10)
        self.assertEqual(services.calls[-1][:2], ("number", "set_value"))
        self.assertEqual(services.calls[-1][2]["value"], 10)

    async def test_auto_mode_cannot_bypass_accepted_plan_with_manual_current_increase(self):
        rt, states, services = rig(group_kw=4)
        rt.configuration["controller"]["phase_limits_a"] = {"L1": 16}
        rt.configuration["chargers"][0].update(
            kind="variable_current", rated_power_kw=3.7,
            phase_ids=["L1"], voltage_v=230,
            min_current_a=6, max_current_a=16, current_step_a=1,
            circuit_id="drive", circuit_limit_a=16,
            current_control_entity="number.charge_limit",
            current_readback_entity="sensor.actual_current",
        )
        entity = state(6, "A")
        entity.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = entity
        states["sensor.actual_current"] = state(0, "A")
        self.assertEqual((await rt.executor.execute(
            "evse", "start", current_a=6
        ))["status"], "confirmed")
        rt.configuration["controller"]["mode"] = "Automatic"
        before = len(services.calls)
        denied = await rt.executor.execute("evse", "set_current", current_a=16)
        self.assertEqual(denied["reason"], "CURRENT_INCREASE_REQUIRES_ACCEPTED_SLOT")
        self.assertEqual(len(services.calls), before)

    async def test_invalid_adjustable_current_is_rejected_without_physical_write(self):
        rt, states, services = rig(group_kw=7.5)
        rt.configuration["chargers"][0].update(
            kind="variable_current", rated_power_kw=3.7,
            phase_ids=["L1"], voltage_v=230,
            min_current_a=6, max_current_a=16, current_step_a=1,
            circuit_id="drive", circuit_limit_a=16,
            current_control_entity="number.charge_limit",
            current_readback_entity="sensor.actual_current",
        )
        entity = state(6, "A")
        entity.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = entity
        states["sensor.actual_current"] = state(0, "A")
        result = await rt.executor.execute("evse", "set_current", current_a=20)
        self.assertEqual(result["status"], "rejected")
        self.assertFalse(services.calls)

    async def test_completed_session_is_measured_persisted_and_stable_after_reload(self):
        rt, states, services = rig()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        states["sensor.meter"].state = "5.8"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")
        receipts = rt.executor.completed_sessions()
        self.assertEqual(len(receipts), 1)
        self.assertEqual(receipts[0]["charger_id"], "evse")
        self.assertEqual(receipts[0]["asset_id"], "car")
        self.assertAlmostEqual(receipts[0]["actual_energy_kwh"], 0.8, places=6)
        self.assertEqual(receipts[0]["energy_quality"], "measured")
        self.assertIsNone(receipts[0]["cost"])
        self.assertEqual(receipts[0]["cost_quality"], "unknown")
        self.assertTrue(receipts[0]["physical_stop_confirmed"])
        reloaded = MultiChargeRuntime(rt.hass, rt.configuration)
        reloaded.executor.restore_state(rt.executor.export_state())
        self.assertEqual(reloaded.executor.completed_sessions(), receipts)

    async def test_unqualified_meter_keeps_closed_session_energy_unknown(self):
        rt, states, _ = rig()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        states["sensor.meter"].state = "unavailable"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")
        receipt = rt.executor.completed_sessions()[0]
        self.assertIsNone(receipt["actual_energy_kwh"])
        self.assertIsNone(receipt["cost"])
        self.assertEqual(receipt["energy_quality"], "unknown")

    async def test_urgent_stop_other_evse_dispatched_before_unconfirmed_start_timeout(self):
        rt, sources, services = rig(group_kw=8.0)
        rt.configuration["controller"]["max_parallel"] = 2
        rt.configuration["chargers"].append({
            "id": "other", "name": "Other", "kind": "on_off",
            "rated_power_kw": 2.0, "phase_count": 1,
            "control_owner": "multicharge",
            "physical_commissioned": True,
            "control_entity": "switch.other_control",
            "power_entity": "sensor.other_power",
            "connected_entity": "binary_sensor.other_cable",
        })
        sources["switch.other_control"] = state("on")
        sources["sensor.other_power"] = state("1600", "W")
        sources["binary_sensor.other_cable"] = state("on")
        # Keep A's physical START unconfirmed, holding the global lock.
        # B already charges; its urgent physical STOP must not await A.
        services.reconcile_observations = False
        pending_a = asyncio.create_task(
            rt.executor.execute("evse", "start", readback_seconds=0.65))
        for _ in range(80):
            if "evse" in rt.executor._start_pending:
                break
            await asyncio.sleep(0.005)
        self.assertIn("evse", rt.executor._start_pending)
        rt.executor._grants["other"] = object()
        pending_b = asyncio.create_task(
            rt.executor.execute("other", "stop", readback_seconds=0.05))
        await asyncio.sleep(0.05)
        self.assertNotIn("other", rt.executor._grants,
                         "STOP revokes B's outstanding quarter admission")
        self.assertTrue(any(
            action == "turn_off" and args.get("entity_id") ==
            "switch.other_control"
            for domain, action, args, *_ in services.calls
            if domain == "switch"
        ), "B physical STOP must be issued before A readback timeout")
        self.assertFalse(pending_a.done(),
                         "A still awaits independent source confirmation")
        result_a, result_b = await asyncio.gather(pending_a, pending_b)
        self.assertNotEqual(result_a["status"], "confirmed")
        self.assertNotEqual(result_b["status"], "confirmed")
        # A second request cannot bypass physical confirmation of B's STOP.

    async def test_peer_stop_does_not_wait_for_another_stop_readback(self):
        rt, sources, services = rig(group_kw=8)
        rt.configuration["controller"]["max_parallel"] = 2
        rt.configuration["chargers"].append({
            "id": "other", "name": "Other", "kind": "on_off",
            "rated_power_kw": 2, "phase_count": 1, "control_owner": "multicharge",
            "physical_commissioned": True, "control_entity": "switch.other",
            "power_entity": "sensor.other_power", "connected_entity": "binary_sensor.other_cable",
        })
        for entity in ("switch.evse_control", "switch.other"):
            sources[entity] = state("on")
        sources["sensor.actual_power"] = state(1600, "W")
        sources["sensor.other_power"] = state(1600, "W")
        sources["binary_sensor.other_cable"] = state("off")
        original = services.async_call

        async def readback(domain, service, data, **kwargs):
            if data["entity_id"] == "switch.other":
                services.calls.append((domain, service, dict(data), True, None))
                sources["switch.other"].state = "off"
                sources["switch.other"].last_updated = datetime.now(timezone.utc)
                sources["sensor.other_power"].state = "0"
                sources["sensor.other_power"].last_updated = datetime.now(timezone.utc)
            else:
                await original(domain, service, data, **kwargs)

        services.reconcile_observations = False
        services.async_call = readback
        first = asyncio.create_task(rt.executor.execute("evse", "stop", readback_seconds=0.6))
        for _ in range(80):
            if "evse" in rt.executor._stop_pending:
                break
            await asyncio.sleep(0.005)
        self.assertIn("evse", rt.executor._stop_pending)
        rt.executor.schedule_pending_protection(asyncio.create_task, "binary_sensor.other_cable")
        await asyncio.sleep(0.03)
        self.assertEqual(sources["switch.other"].state, "off")
        self.assertFalse(first.done())
        self.assertEqual((await first)["status"], "execution_unknown")
        await asyncio.gather(*rt.executor._source_stop_tasks.values())
        self.assertEqual(rt.executor.snapshot()["other"]["status"], "confirmed")
        self.assertEqual(rt.executor._stop_pending, set())

    async def test_other_charger_stop_preempts_pending_current_readback(self):
        rt, states, services = rig(group_kw=8)
        rt.configuration["controller"]["max_parallel"] = 2
        rt.configuration["chargers"][0].update(
            kind="variable_current", rated_power_kw=3.68, voltage_v=230,
            min_current_a=6, max_current_a=16, current_step_a=1,
            current_control_entity="number.charge_limit",
            current_readback_entity="sensor.actual_current",
        )
        native = state(6, "A")
        native.attributes.update(min=6, max=16, step=1)
        states["number.charge_limit"] = native
        states["sensor.actual_current"] = state(0, "A")
        self.assertEqual((await rt.executor.execute("evse", "start", current_a=6))["status"],
                         "confirmed")
        rt.configuration["chargers"].append({
            "id": "other", "name": "Other", "kind": "on_off",
            "rated_power_kw": 2, "phase_count": 1, "control_owner": "multicharge",
            "physical_commissioned": True, "control_entity": "switch.other",
            "power_entity": "sensor.other_power",
        })
        states["switch.other"] = state("on")
        states["sensor.other_power"] = state(1600, "W")
        original = services.async_call

        async def slow_current(domain, service, data, **kwargs):
            if data["entity_id"] == "switch.other":
                services.calls.append((domain, service, dict(data), True, None))
                states["switch.other"].state = "off"
                states["sensor.other_power"].state = "0"
                states["sensor.other_power"].last_updated = datetime.now(timezone.utc)
            elif domain == "number":
                services.calls.append((domain, service, dict(data), True, None))
            else:
                await original(domain, service, data, **kwargs)
        services.async_call = slow_current
        pending = asyncio.create_task(rt.executor.execute(
            "evse", "set_current", current_a=10, readback_seconds=0.6))
        for _ in range(80):
            if rt.executor._current_pending:
                break
            await asyncio.sleep(0.005)
        self.assertIn("evse", rt.executor._current_pending)
        stop = asyncio.create_task(rt.executor.execute("other", "stop"))
        await asyncio.sleep(0.03)
        self.assertEqual(states["switch.other"].state, "off")
        self.assertFalse(pending.done())
        first, second = await asyncio.gather(pending, stop)
        self.assertEqual(first["status"], "execution_unknown")
        self.assertEqual(second["status"], "confirmed")
        self.assertFalse(rt.executor._current_pending)

    async def test_peer_source_disconnect_dispatches_stop_during_pending_start(self):
        rt, states, services = rig(group_kw=8)
        rt.configuration["controller"]["max_parallel"] = 2
        rt.configuration["chargers"].append({
            "id": "other", "name": "Other", "kind": "on_off",
            "rated_power_kw": 2, "phase_count": 1, "control_owner": "multicharge",
            "physical_commissioned": True, "control_entity": "switch.other",
            "power_entity": "sensor.other_power", "connected_entity": "binary_sensor.other_cable",
        })
        states["switch.other"] = state("on")
        states["sensor.other_power"] = state(1600, "W")
        states["binary_sensor.other_cable"] = state("off")
        original = services.async_call
        async def readback(domain, service, data, **kwargs):
            if data["entity_id"] == "switch.other":
                services.calls.append((domain, service, dict(data), True, None))
                states["switch.other"].state = "off"
                states["sensor.other_power"].state = "0"
                states["sensor.other_power"].last_updated = datetime.now(timezone.utc)
            else:
                await original(domain, service, data, **kwargs)
        services.reconcile_observations = False
        services.async_call = readback
        first = asyncio.create_task(rt.executor.execute("evse", "start", readback_seconds=0.6))
        for _ in range(80):
            if rt.executor._start_pending:
                break
            await asyncio.sleep(0.005)
        self.assertIn("evse", rt.executor._start_pending)
        rt.executor.schedule_pending_protection(asyncio.create_task, "binary_sensor.other_cable")
        rt.executor.schedule_pending_protection(asyncio.create_task, "binary_sensor.other_cable")
        await asyncio.sleep(0.03)
        self.assertEqual(states["switch.other"].state, "off")
        self.assertFalse(first.done())
        await first
        await asyncio.gather(*rt.executor._source_stop_tasks.values())
        self.assertEqual(sum(call[1] == "turn_off" and call[2]["entity_id"] == "switch.other"
                             for call in services.calls), 1)

    async def test_peer_bridge_origin_dispatches_stop_during_pending_start(self):
        rt, states, services = rig(group_kw=8)
        rt.configuration["controller"]["max_parallel"] = 2
        rt.configuration["chargers"].append({
            "id": "other", "name": "Other", "kind": "on_off",
            "rated_power_kw": 2, "phase_count": 1, "control_owner": "multicharge",
            "physical_commissioned": True, "control_entity": "switch.other",
            "power_entity": "sensor.other_power", "connected_entity": "sensor.other_bridge",
        })
        states["switch.other"] = state("on")
        states["sensor.other_power"] = state(1600, "W")
        bridge = state("connected")
        bridge.attributes.update(source_type="native_charger_status",
                                 source_entity_id="sensor.other_native", raw_status="Preparing")
        states["sensor.other_bridge"] = bridge
        states["sensor.other_native"] = state("Available")
        original = services.async_call
        async def readback(domain, service, data, **kwargs):
            if data["entity_id"] == "switch.other":
                services.calls.append((domain, service, dict(data), True, None))
                states["switch.other"].state = "off"
                states["sensor.other_power"].state = "0"
                states["sensor.other_power"].last_updated = datetime.now(timezone.utc)
            else:
                await original(domain, service, data, **kwargs)
        services.reconcile_observations = False
        services.async_call = readback
        first = asyncio.create_task(rt.executor.execute("evse", "start", readback_seconds=0.6))
        for _ in range(80):
            if rt.executor._start_pending:
                break
            await asyncio.sleep(0.005)
        self.assertIn("evse", rt.executor._start_pending)
        rt.executor.schedule_pending_protection(asyncio.create_task, "sensor.unrelated")
        await asyncio.sleep(0)
        self.assertEqual(states["switch.other"].state, "on")
        rt.executor.schedule_pending_protection(asyncio.create_task, "sensor.other_native")
        rt.executor.schedule_pending_protection(asyncio.create_task, "sensor.other_native")
        await asyncio.sleep(0.03)
        self.assertEqual(states["switch.other"].state, "off")
        self.assertFalse(first.done())
        await first
        await asyncio.gather(*rt.executor._source_stop_tasks.values())
        self.assertEqual(sum(call[1] == "turn_off" and call[2]["entity_id"] == "switch.other"
                             for call in services.calls), 1)

    async def test_pause_during_start_persistence_prevents_energization(self):
        rt, states, services = rig()
        entered, release = asyncio.Event(), asyncio.Event()
        original = rt.persist_control_state
        first = True
        async def blocked_save():
            nonlocal first
            if first:
                first = False
                entered.set()
                await release.wait()
            return await original()
        rt.persist_control_state = blocked_save
        start = asyncio.create_task(rt.executor.execute("evse", "start"))
        await asyncio.wait_for(entered.wait(), timeout=1)
        pause = asyncio.create_task(rt.executor.execute("evse", "pause"))
        await asyncio.sleep(0)
        release.set()
        outcome, paused = await asyncio.gather(start, pause)
        self.assertEqual(outcome["status"], "rejected", outcome)
        self.assertIn("STOP_REQUESTED_DURING_START", outcome["reason"])
        self.assertEqual(paused["status"], "confirmed", paused)
        self.assertIn("evse", rt.executor._paused)
        self.assertFalse(any(call[1] == "turn_on" for call in services.calls))
        self.assertFalse(rt.executor._start_pending)
        self.assertFalse(rt.executor._stop_requested)

    async def test_lost_connection_during_unconfirmed_start_stops_before_timeout(self):
        rt, states, services = rig()
        original = services.async_call
        async def disconnect(domain, service, data, **kwargs):
            await original(domain, service, data, **kwargs)
            if service == "turn_on":
                states["binary_sensor.cable"].state = "off"
                states["binary_sensor.cable"].last_updated = datetime.now(timezone.utc)
                states["sensor.actual_power"].state = "0"
        services.async_call = disconnect
        outcome = await asyncio.wait_for(
            rt.executor.execute("evse", "start", readback_seconds=5), timeout=1,
        )
        self.assertEqual(outcome["status"], "execution_unknown", outcome)
        self.assertIn("PHYSICAL_CONNECTION_UNVERIFIED", outcome["reason"])
        self.assertEqual(states["switch.evse_control"].state, "off")
        self.assertFalse(rt.executor._start_pending)

    async def test_same_charger_stop_revokes_pending_start_readback(self):
        rt, states, services = rig()
        services.reconcile_observations = False
        original = services.async_call
        async def native_readback(domain, service, data, **kwargs):
            # START never confirms; the independent provider does report
            # fresh idle power when a protective STOP reaches it.
            services.reconcile_observations = service == "turn_off"
            await original(domain, service, data, **kwargs)
        services.async_call = native_readback
        start = asyncio.create_task(rt.executor.execute("evse", "start", readback_seconds=2))
        for _ in range(80):
            if rt.executor._start_pending:
                break
            await asyncio.sleep(0.005)
        self.assertIn("evse", rt.executor._start_pending)
        stop = asyncio.create_task(rt.executor.execute("evse", "stop"))
        result, stopped = await asyncio.wait_for(asyncio.gather(start, stop), timeout=1.5)
        self.assertEqual(stopped["status"], "confirmed")
        self.assertNotEqual(result["status"], "confirmed")
        self.assertIn("STOP_REQUESTED_DURING_START", result["reason"])
        self.assertFalse(rt.executor._sessions)
        self.assertFalse(rt.executor._start_pending)
        self.assertEqual([c[1] for c in services.calls].count("turn_on"), 1)
        self.assertFalse(rt.executor._inflight)
        self.assertEqual(rt.executor.completed_sessions()[-1]["continuity_quality"], "unknown")

    async def test_resident_adjust_to_budget_preserves_accrued_qualified_cost(self):
        rt, states, service = rig(mode="Automatic")
        now = datetime.now(timezone.utc)
        provider = state("ready")
        provider.attributes = {"kind": "effective_price_kwh", "currency": "EUR",
            "valid_until": (now + timedelta(hours=3)).isoformat(),
            "intervals": [{"start": (now - timedelta(hours=1)).isoformat(),
                           "end": (now + timedelta(hours=3)).isoformat(), "value": 2.0}]}
        states["sensor.effective_price"] = provider
        rt.configuration["controller"]["price_entity"] = "sensor.effective_price"
        rt.refresh()
        started = await rt.executor.execute("evse", "manual_start", manual_request={"duration_minutes": 30})
        self.assertEqual(started["status"], "confirmed", started)
        original = rt.executor.session_snapshot()["evse"]
        states["sensor.meter"].state = "5.5"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        result = await rt.executor.execute("evse", "manual_adjust", manual_request={
            "session_started_at": original["started_at"], "cost_amount": 5.0, "currency": "EUR"})
        self.assertEqual(result["status"], "confirmed", result)
        active = rt.executor.session_snapshot()["evse"]
        self.assertEqual(active["started_at"], original["started_at"])
        self.assertAlmostEqual(active["budget_cost"], 1.0)
        self.assertEqual(active["requested_budget_amount"], 5.0)
        self.assertEqual(rt.executor.capabilities()["evse"]["resident_remaining"]["budget"], 4.0)
        self.assertEqual([x[1] for x in service.calls], ["turn_on"])

    async def test_qualified_eur_budget_physically_stops_with_measured_kwh(self):
        rt, states, service = rig()
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset["requested_budget_amount"] = 10.0
        asset["requested_budget_currency"] = "EUR"
        now = datetime.now(timezone.utc)
        provider = state("ready")
        provider.attributes = {
            "kind": "effective_price_kwh", "currency": "EUR",
            "valid_until": (now + timedelta(hours=3)).isoformat(),
            "intervals": [{
                "start": (now - timedelta(hours=1)).isoformat(),
                "end": (now + timedelta(hours=3)).isoformat(),
                "value": 10.0,
            }],
        }
        states["sensor.effective_price"] = provider
        rt.configuration["controller"]["price_entity"] = "sensor.effective_price"
        rt.refresh()
        self.assertEqual(rt.observations["sources"]["tariff_quality"], "OK")
        result = await rt.executor.execute("evse", "start")
        self.assertEqual(result["status"], "confirmed")
        snapshot = rt.executor.session_snapshot()["evse"]
        self.assertEqual(snapshot["requested_budget_amount"], 10)
        states["sensor.meter"].state = "6"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertEqual(service.calls[-1][1], "turn_off")
        self.assertFalse(rt.executor.session_snapshot())
        receipt = rt.executor.completed_sessions()[0]
        self.assertEqual(receipt["budget_cost_quality"],
                         "qualified_effective_meter_increments")
        self.assertAlmostEqual(receipt["budget_accrued_cost"], 10.0)
        self.assertEqual(receipt["actual_energy_kwh"], 1.0)
        self.assertTrue(receipt["physical_stop_confirmed"])
        blocked_repeat = await rt.executor.execute("evse", "start")
        self.assertEqual(blocked_repeat["reason"], "TARGET_ALREADY_MET",
                         "Verified €10 must not be silently charged twice")
        # Historical receipt does not change when later a different asset
        # is selected on the same physical Charger.
        rt.configuration["chargers"][0]["asset"] = None
        self.assertEqual(rt.executor.completed_sessions()[0]["asset_id"], "car")

    async def test_partial_budget_resume_only_grants_remaining_amount(self):
        rt, states, _ = rig()
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset.update(requested_budget_amount=10.0, requested_budget_currency="EUR")
        now = datetime.now(timezone.utc)
        provider = state("ready")
        provider.attributes = {"kind": "effective_price_kwh", "currency": "EUR",
            "valid_until": (now + timedelta(hours=3)).isoformat(),
            "intervals": [{"start": (now - timedelta(hours=1)).isoformat(),
                           "end": (now + timedelta(hours=3)).isoformat(), "value": 4.0}]}
        states["sensor.price"] = provider
        rt.configuration["controller"]["price_entity"] = "sensor.price"
        rt.refresh()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        states["sensor.meter"].state = "6"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")
        self.assertAlmostEqual(rt.executor.completed_sessions()[0]["budget_accrued_cost"], 4.0)
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        self.assertAlmostEqual(rt.executor.session_snapshot()["evse"]["requested_budget_amount"], 6.0)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")

    async def test_live_soc_target_reduction_closes_own_session(self):
        rt, states, services = rig()
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset.update(soc_entity="sensor.soc", target_soc=80)
        states["sensor.soc"] = state(65, "%")
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        asset["target_soc"] = 60
        await rt.executor.supervise()
        self.assertEqual(services.calls[-1][1], "turn_off")
        self.assertFalse(rt.executor.session_snapshot())

    async def test_money_meter_delta_across_dynamic_price_boundary_is_upper_bound(self):
        from multicharge_physical_execution_test.contracts import PriceSlot
        rt, sources, _ = rig()
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset.update(requested_budget_amount=10.0,
                     requested_budget_currency="EUR")
        now = datetime.now(timezone.utc)
        provider = state("ready")
        provider.attributes = {
            "kind": "effective_price_kwh", "currency": "EUR",
            "valid_until": (now + timedelta(hours=3)).isoformat(),
            "intervals": [{
                "start": (now - timedelta(hours=1)).isoformat(),
                "end": (now + timedelta(hours=3)).isoformat(),
                "value": 0.2,
            }],
        }
        sources["sensor.price"] = provider
        rt.configuration["controller"]["price_entity"] = "sensor.price"
        rt.refresh()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        session = rt.executor._sessions["evse"]
        now = datetime.now(timezone.utc)
        session["budget_last_meter_value"] = 5.0
        session["budget_last_meter_at"] = now - timedelta(minutes=1)
        rt.price_slots = (
            PriceSlot(now - timedelta(hours=1), now - timedelta(seconds=30),
                      0.2, "EUR", "effective"),
            PriceSlot(now - timedelta(seconds=30), now + timedelta(hours=1),
                      0.4, "EUR", "effective"),
        )
        sources["sensor.meter"].state = "6.0"
        sources["sensor.meter"].last_updated = now
        reason = rt.executor._session_stop_reason(
            rt.configuration["chargers"][0], now)
        self.assertIsNone(reason)
        self.assertEqual(session["budget_quality"],
                         "conservative_effective_upper_bound")
        self.assertAlmostEqual(session["budget_cost"], 0.4, places=4)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"],
                         "confirmed")
        receipt = rt.executor.completed_sessions()[0]
        self.assertEqual(receipt["budget_cost_quality"],
                         "conservative_effective_upper_bound")
        self.assertAlmostEqual(receipt["budget_accrued_cost"], 0.4)
        self.assertAlmostEqual(
            rt.executor.measured_intent_usage(
                asset, rt.configuration["chargers"][0], None)["budget_amount"],
            0.4)

    async def test_price_ceiling_physically_blocks_start_and_stops_active_after_rate_change(self):
        rt, states, services = rig()
        asset = rt.configuration["assets"][0]
        asset.update(maximum_price_per_kwh=0.20, price_currency="EUR")
        now = datetime.now(timezone.utc)
        price = state("ready")
        price.attributes = {
            "kind": "effective_price_kwh", "currency": "EUR",
            "valid_until": (now + timedelta(hours=3)).isoformat(),
            "intervals": [{
                "start": (now - timedelta(hours=1)).isoformat(),
                "end": (now + timedelta(hours=3)).isoformat(),
                "value": 0.30,
            }],
        }
        states["sensor.price"] = price
        rt.configuration["controller"]["price_entity"] = "sensor.price"
        rt.refresh()
        blocked = await rt.executor.execute("evse", "start")
        self.assertEqual(blocked["reason"], "PRICE_LIMIT_BLOCKED")
        self.assertEqual(services.calls, [])
        price.attributes["intervals"][0]["value"] = 0.10
        price.last_updated = datetime.now(timezone.utc)
        rt.refresh()
        running = await rt.executor.execute("evse", "start")
        self.assertEqual(running["status"], "confirmed")
        price.attributes["intervals"][0]["value"] = 0.30
        price.last_updated = datetime.now(timezone.utc)
        rt.refresh()
        self.assertEqual(rt.executor._session_stop_reason(
            rt.configuration["chargers"][0], datetime.now(timezone.utc)),
            "PRICE_LIMIT_BLOCKED")
        await rt.executor.supervise()
        self.assertEqual(services.calls[-1][1], "turn_off")
        self.assertFalse(rt.executor.session_snapshot())

    async def test_earliest_start_and_low_soc_price_override_are_source_bound(self):
        rt, states, services = rig()
        asset = rt.configuration["assets"][0]
        asset["earliest_start_at"] = (
            datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        result = await rt.executor.execute("evse", "start")
        self.assertEqual(result["reason"], "EARLIEST_START_NOT_REACHED")
        self.assertEqual(services.calls, [])
        asset.pop("earliest_start_at")
        asset.pop("requested_kwh")
        asset.update(target_soc=80, capacity_kwh=50,
                     charge_efficiency=0.9, soc_entity="sensor.car_soc",
                     minimum_soc_pct=30,
                     maximum_price_per_kwh=0.20, price_currency="EUR")
        states["sensor.car_soc"] = state("25", "%")
        now = datetime.now(timezone.utc)
        price = state("ready")
        price.attributes = {
            "kind": "effective_price_kwh", "currency": "EUR",
            "valid_until": (now + timedelta(hours=3)).isoformat(),
            "intervals": [{
                "start": (now - timedelta(hours=1)).isoformat(),
                "end": (now + timedelta(hours=3)).isoformat(),
                "value": 0.30,
            }],
        }
        states["sensor.price"] = price
        rt.configuration["controller"]["price_entity"] = "sensor.price"
        rt.refresh()
        active = await rt.executor.execute("evse", "start")
        self.assertEqual(active["status"], "confirmed")
        states["sensor.car_soc"].state = "40"
        states["sensor.car_soc"].last_updated = datetime.now(timezone.utc)
        rt.refresh()
        self.assertEqual(rt.executor._session_stop_reason(
            rt.configuration["chargers"][0], datetime.now(timezone.utc)),
            "PRICE_LIMIT_BLOCKED",
            "Minimum SoC may bypass economic cap only while actually below minimum")
        await rt.executor.supervise()
        self.assertEqual(services.calls[-1][1], "turn_off")

    async def test_money_negative_tariff_does_not_make_unlimited_24h_intent(self):
        rt, states, service = rig()
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset["requested_budget_amount"] = 10.0
        asset["requested_budget_currency"] = "EUR"
        now = datetime.now(timezone.utc)
        provider = state("ready")
        provider.attributes = {
            "kind": "effective_price_kwh", "currency": "EUR",
            "valid_until": (now + timedelta(hours=3)).isoformat(),
            "intervals": [{
                "start": (now - timedelta(hours=1)).isoformat(),
                "end": (now + timedelta(hours=3)).isoformat(),
                "value": -0.08,
            }],
        }
        states["sensor.price"] = provider
        rt.configuration["controller"]["price_entity"] = "sensor.price"
        rt.refresh()
        self.assertEqual(
            rt.observations["sources"]["tariff_quality"], "OK")
        # Earlier independently-confirmed session receipts exhaust a
        # combined 24h money-intent safety ceiling even at zero price.
        target_key = rt.executor._intent_key(
            asset, rt.configuration["chargers"][0], None)
        rt.executor._session_history.append({
            "charger_id": "evse", "asset_id": "car",
            "intent_key": target_key,
            "started_at": (now - timedelta(hours=24)).isoformat(),
            "ended_at": now.isoformat(),
            "duration_minutes": 1440,
            "actual_energy_kwh": 0.0,
            "budget_accrued_cost": 0.0,
            "budget_cost_quality": "qualified_effective_meter_increments",
            "budget_currency": "EUR",
            "physical_stop_confirmed": True,
        })
        rt.refresh()
        self.assertFalse(rt.assessment.plan.slots)
        blocked = await rt.executor.execute("evse", "start")
        self.assertEqual(blocked["reason"], "TARGET_ALREADY_MET")
        self.assertEqual(service.calls, [])
        # An incomplete retained receipt must not grant a replacement intent.
        # Exercise the actual plan and command, not the balance helper.
        rt.executor._session_history[-1]["duration_minutes"] = None
        rt.refresh()
        self.assertFalse(rt.assessment.plan.slots)
        self.assertEqual(rt.excluded["evse"], "BUDGET_MEASURED_PROGRESS_UNAVAILABLE")
        blocked = await rt.executor.execute("evse", "start")
        self.assertEqual(blocked["status"], "rejected")
        self.assertEqual(blocked["reason"], "BUDGET_MEASURED_PROGRESS_UNAVAILABLE")
        self.assertEqual(service.calls, [])

    async def test_money_stop_remains_safe_if_meter_entity_removed(self):
        rt, states, _ = rig()
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset.update(requested_budget_amount=10.0,
                     requested_budget_currency="EUR")
        now = datetime.now(timezone.utc)
        provider = state("ready")
        provider.attributes = {
            "kind": "effective_price_kwh", "currency": "EUR",
            "valid_until": (now + timedelta(hours=3)).isoformat(),
            "intervals": [{
                "start": (now - timedelta(hours=1)).isoformat(),
                "end": (now + timedelta(hours=3)).isoformat(),
                "value": 0.15,
            }],
        }
        states["sensor.price"] = provider
        rt.configuration["controller"]["price_entity"] = "sensor.price"
        rt.refresh()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        rt.configuration["chargers"][0].pop("energy_entity")
        result = await rt.executor.execute("evse", "stop")
        self.assertEqual(result["status"], "confirmed")
        receipt = rt.executor.completed_sessions()[0]
        self.assertIsNone(receipt["budget_accrued_cost"])
        self.assertEqual(receipt["budget_cost_quality"], "unknown")
        self.assertIsNone(receipt["actual_energy_kwh"])
        self.assertTrue(receipt["physical_stop_confirmed"])

    async def test_eur_budget_spot_reference_and_missing_meter_fail_closed(self):
        rt, states, service = rig()
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset["requested_budget_amount"] = 10
        asset["requested_budget_currency"] = "EUR"
        rt.refresh()
        self.assertEqual((await rt.executor.execute("evse", "start"))["reason"],
                         "BUDGET_EFFECTIVE_TARIFF_UNAVAILABLE")
        now = datetime.now(timezone.utc)
        from multicharge_physical_execution_test.contracts import PriceSlot
        for basis in ("spot", "variable_reference"):
            rt.price_slots = (PriceSlot(
                now - timedelta(hours=1), now + timedelta(hours=3),
                0.25, "EUR", basis=basis,
            ),)
            rt.observations["sources"]["tariff_quality"] = "OK"
            self.assertIsNone(rt.executor._qualified_budget_price(now, "EUR"))
            self.assertEqual((await rt.executor.execute("evse", "start"))["reason"],
                             "BUDGET_EFFECTIVE_TARIFF_UNAVAILABLE")
        self.assertFalse(service.calls)
        rt.configuration["chargers"][0]["energy_entity"] = None
        blocked = await rt.executor.execute("evse", "start")
        self.assertEqual(blocked["reason"], "BUDGET_ENERGY_METER_REQUIRED")
        self.assertFalse(service.calls)

    async def test_charger_only_money_one_off_remains_anonymous(self):
        rt, states, service = rig()
        rt.configuration["chargers"][0]["asset"] = None
        now = datetime.now(timezone.utc)
        provider = state("ready")
        provider.attributes = {
            "kind": "effective_price_kwh", "currency": "EUR",
            "valid_until": (now + timedelta(hours=3)).isoformat(),
            "intervals": [{
                "start": (now - timedelta(hours=1)).isoformat(),
                "end": (now + timedelta(hours=3)).isoformat(),
                "value": 1.0,
            }],
        }
        states["sensor.effective_price"] = provider
        rt.configuration["controller"]["price_entity"] = "sensor.effective_price"
        rt.refresh()
        result = await rt.executor.execute(
            "evse", "start",
            manual_request={"cost_amount": 10.0, "currency": "EUR"},
        )
        self.assertEqual(result["status"], "confirmed")
        self.assertIsNone(rt.executor.session_snapshot()["evse"]["asset_id"])
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"],
                         "confirmed")
        self.assertIsNone(rt.executor.completed_sessions()[0]["asset_id"])
        self.assertTrue(service.calls)

    async def test_charging_weekday_window_blocks_start_and_stops_running_session(self):
        from zoneinfo import ZoneInfo
        from multicharge_physical_execution_test.configuration import WEEKDAYS
        rt, states, services = rig()
        today = datetime.now(ZoneInfo(rt.hass.config.time_zone))
        other = WEEKDAYS[(today.weekday() + 2) % 7]
        asset = rt.configuration["assets"][0]
        asset["charging_windows"] = {
            other: {"start": "09:00", "end": "10:00"}
        }
        rejected = await rt.executor.execute("evse", "start")
        self.assertEqual(rejected["reason"], "CHARGING_WINDOW_CLOSED")
        self.assertEqual(services.calls, [])
        asset.pop("charging_windows")
        rt.refresh()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        asset["charging_windows"] = {
            other: {"start": "09:00", "end": "10:00"}
        }
        self.assertEqual(
            rt.executor._session_stop_reason(
                rt.configuration["chargers"][0], datetime.now(timezone.utc)),
            "CHARGING_WINDOW_CLOSED",
        )
        await rt.executor.supervise()
        self.assertEqual(services.calls[-1][1], "turn_off")
        self.assertFalse(rt.executor.session_snapshot())

    async def test_temporary_guest_expiry_rejects_start_and_stops_active_guest(self):
        rt, states, services = rig()
        guest = rt.configuration["assets"][0]
        guest["temporary"] = True
        guest["expires_at"] = (datetime.now(timezone.utc)
                                + timedelta(hours=1)).isoformat()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        guest["expires_at"] = (datetime.now(timezone.utc)
                                - timedelta(seconds=1)).isoformat()
        await rt.executor.supervise()
        self.assertEqual(services.calls[-1][1], "turn_off")
        self.assertFalse(rt.executor.session_snapshot())
        before = len(services.calls)
        rejected = await rt.executor.execute("evse", "start")
        self.assertEqual(rejected["reason"], "TEMPORARY_ASSET_EXPIRED")
        self.assertEqual(before, len(services.calls))

    async def test_measured_session_uses_only_full_qualified_effective_tariff(self):
        rt, states, _ = rig()
        now = datetime.now(timezone.utc)
        price = state("ready")
        price.attributes = {
            "kind": "effective_price_kwh", "currency": "EUR",
            "valid_until": (now + timedelta(hours=2)).isoformat(),
            "intervals": [{
                "start": (now - timedelta(hours=1)).isoformat(),
                "end": (now + timedelta(hours=2)).isoformat(),
                "value": -0.08,
            }],
        }
        states["sensor.effective_price"] = price
        rt.configuration["controller"]["price_entity"] = "sensor.effective_price"
        rt.refresh()
        self.assertEqual(rt.observations["sources"]["tariff_quality"], "OK")
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        states["sensor.meter"].state = "5.5"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")
        receipt = rt.executor.completed_sessions()[0]
        self.assertEqual(receipt["cost_quality"], "qualified_effective_tariff")
        self.assertEqual(receipt["currency"], "EUR")
        self.assertAlmostEqual(receipt["actual_energy_kwh"], 0.5)
        self.assertAlmostEqual(receipt["cost"], -0.04)

    async def test_rebinding_does_not_rewrite_completed_session_asset_identity(self):
        rt, states, _ = rig()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        states["sensor.meter"].state = "5.25"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")
        rt.configuration["assets"].append({
            "id": "guest", "name": "Guest", "kind": "car", "requested_kwh": 2
        })
        rt.configuration["chargers"][0]["asset"] = "guest"
        rt.refresh()
        self.assertEqual(rt.executor.completed_sessions()[0]["asset_id"], "car")
        at = datetime.now(timezone.utc)
        result = rt.read_plan(at - timedelta(hours=1), at + timedelta(minutes=1),
                              asset_id="car")
        self.assertEqual(result["completed_sessions"][0]["asset_id"], "car")

    async def test_external_charger_without_switch_uses_verified_real_power_budget(self):
        """A provider-neutral external Charger can coexist without a writable switch."""
        rt, states, services = rig(group_kw=4.0)
        rt.configuration["controller"]["max_parallel"] = 2
        rt.configuration["chargers"].append({
            "id": "external", "name": "Other provider",
            "kind": "on_off", "rated_power_kw": 1.5,
            "power_entity": "sensor.external_power",
            "connected_entity": "binary_sensor.external_connected",
            "control_owner": "external", "physical_commissioned": False,
        })
        states["sensor.external_power"] = state(0, "W")
        states["binary_sensor.external_connected"] = state("off")
        rt.refresh()
        self.assertTrue(rt.executor.capabilities()["evse"]["start_allowed"])
        first = await rt.executor.execute("evse", "start")
        self.assertEqual(first["status"], "confirmed")
        # Recorder-quality energy evidence must be independently fresh after
        # the start, or a second request correctly refuses unknown progress.
        states["sensor.meter"].state = "5.1"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        await rt.executor.execute("evse", "stop")
        # Actual external power must now consume the shared budget even if
        # its native provider has no switch entity exposed to MultiCharge.
        states["sensor.external_power"].state = "2500"
        states["sensor.external_power"].last_updated = datetime.now(timezone.utc)
        rt.refresh()
        blocked = await rt.executor.execute("evse", "start")
        self.assertEqual(blocked["reason"], "SITE_CAPACITY_EXCEEDED")
        self.assertEqual([call[1] for call in services.calls],
                         ["turn_on", "turn_off"])

    async def test_independent_charger_actions_remain_scoped_in_controller_projection(self):
        rt, sources, services = rig()
        cfg = rt.configuration
        cfg["controller"]["max_parallel"] = 2
        cfg["controller"]["max_power_kw"] = 4.0
        cfg["chargers"].append({
            "id": "second", "name": "Second", "kind": "on_off",
            "rated_power_kw": 2.0, "phase_count": 1,
            "control_entity": "switch.second",
            "power_entity": "sensor.second_power",
            "connected_entity": "binary_sensor.second_cable",
            "control_owner": "external", "physical_commissioned": False,
        })
        sources["switch.second"] = state("off")
        sources["sensor.second_power"] = state(0, "W")
        sources["binary_sensor.second_cable"] = state("off")
        rt.refresh()
        self.assertEqual(rt.live_state()["connected_chargers"], 1)
        result = await rt.executor.execute("evse", "start")
        self.assertEqual(result["status"], "confirmed")
        summary = rt.live_state()
        self.assertEqual(summary["charging_chargers"], 1)
        self.assertEqual(summary["last_action"]["charger_id"], "evse")
        self.assertEqual(summary["command_outcomes"]["evse"]["status"], "confirmed")
        self.assertNotIn("second", summary["command_outcomes"])

    async def test_controller_action_projection_updates_on_requested_and_confirmed(self):
        rt, _, services = rig()
        observed = []
        rt.subscribe(lambda: observed.append(rt.live_state()))
        confirmed = await rt.executor.execute("evse", "start")
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertGreaterEqual(len(observed), 2)
        self.assertEqual(observed[0]["action_health"], "pending")
        self.assertEqual(observed[0]["last_action"]["action"], "start")
        self.assertEqual(observed[-1]["action_health"], "confirmed")
        self.assertEqual(observed[-1]["charging_chargers"], 1)
        self.assertEqual(observed[-1]["last_action"]["readback_at"],
                         confirmed["readback_at"])
        self.assertEqual(observed[-1]["last_action"]["charger_id"], "evse")
        await rt.executor.execute("evse", "stop")
        self.assertEqual(rt.live_state()["charging_chargers"], 0)
        self.assertEqual(rt.live_state()["last_action"]["action"], "stop")

    async def test_real_on_and_off_calls_require_independent_power_confirmation(self):
        runtime, states, services = rig()
        self.assertTrue(runtime.executor.capabilities()["evse"]["start_allowed"])
        first = await runtime.executor.execute("evse", "start", request_id="start-001")
        self.assertEqual(first["status"], "confirmed")
        self.assertEqual(first["reason"], "INDEPENDENT_POWER_READBACK")
        self.assertTrue(first["service_sent"])
        self.assertIsNotNone(first["readback_at"])
        self.assertEqual(services.calls[0][:2], ("switch", "turn_on"))
        self.assertEqual(services.calls[0][2], {"entity_id": "switch.evse_control"})
        second = await runtime.executor.execute("evse", "stop", request_id="stop-001")
        self.assertEqual(second["status"], "confirmed")
        self.assertEqual(second["measured_power_kw"], 0)
        self.assertEqual([x[1] for x in services.calls], ["turn_on", "turn_off"])

    async def test_idempotent_request_does_not_reissue_physical_service(self):
        rt, _, services = rig()
        first = await rt.executor.execute("evse", "start", request_id="fixed-key")
        repeated = await rt.executor.execute("evse", "start", request_id="fixed-key")
        self.assertEqual(first, repeated)
        self.assertEqual(len(services.calls), 1)
        with self.assertRaisesRegex(ValueError, "different command"):
            await rt.executor.execute("evse", "stop", request_id="fixed-key")

    async def test_pending_request_identity_is_reserved_before_any_side_effect(self):
        rt, _, services = rig()
        entered, release = asyncio.Event(), asyncio.Event()
        original = services.async_call

        async def delayed(*args, **kwargs):
            entered.set()
            await release.wait()
            await original(*args, **kwargs)

        services.async_call = delayed
        first = asyncio.create_task(rt.executor.execute("evse", "start", request_id="same"))
        await asyncio.wait_for(entered.wait(), timeout=2)
        retry = asyncio.create_task(rt.executor.execute("evse", "start", request_id="same"))
        await asyncio.sleep(0)
        with self.assertRaisesRegex(ValueError, "different command"):
            await rt.executor.execute("evse", "stop", request_id="same")
        self.assertNotIn("evse", rt.executor._stop_requested)
        # Cancelling a duplicate waiter cannot cancel the real native writer.
        cancelled = asyncio.create_task(rt.executor.execute("evse", "start", request_id="same"))
        await asyncio.sleep(0)
        cancelled.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await cancelled
        release.set()
        result, repeated = await asyncio.wait_for(asyncio.gather(first, retry), timeout=2)
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result, repeated)
        self.assertEqual([row[1] for row in services.calls], ["turn_on"])

    async def test_internal_commands_do_not_grow_external_retry_registry(self):
        rt, _, services = rig()
        for _ in range(300):
            outcome = await rt.executor.execute("evse", "stop")
            self.assertEqual(outcome["status"], "confirmed")
        self.assertEqual(rt.executor._requests, {})
        self.assertEqual(services.calls, [])
        first = await rt.executor.execute("evse", "stop", request_id="public")
        self.assertEqual(await rt.executor.execute("evse", "stop", request_id="public"), first)
        self.assertEqual(len(rt.executor._requests), 1)
        self.assertEqual(rt.executor.snapshot()["evse"]["request_id"], first["request_id"])

    async def test_rejected_setpoint_retry_keeps_original_requested_identity(self):
        rt, _, services = rig()
        first = await rt.executor.execute("evse", "set_current", current_a=10, request_id="amps")
        self.assertEqual(first["reason"], "ON_OFF_CANNOT_MODULATE")
        self.assertEqual(await rt.executor.execute(
            "evse", "set_current", current_a=10, request_id="amps"), first)
        with self.assertRaisesRegex(ValueError, "different command"):
            await rt.executor.execute("evse", "set_current", current_a=11, request_id="amps")
        self.assertEqual(services.calls, [])

    async def test_shared_configuration_guard_preserves_live_writer_and_recovery(self):
        from copy import deepcopy
        from multicharge_physical_execution_test.execution import (
            _assert_safe_expert_import, _assert_safe_yaml_ui_commit,
        )

        rt, sources, services = rig()
        updated = deepcopy(rt.configuration)
        updated["chargers"][0]["power_entity"] = "sensor.replacement_power"
        sources["sensor.replacement_power"] = state(0, "W")
        _assert_safe_expert_import(rt, updated)
        _assert_safe_yaml_ui_commit(rt, updated)
        for pending in (rt.executor._current_pending, rt.executor._stop_pending):
            pending.add("evse")
            with self.assertRaisesRegex(ValueError, "RECONCILED_CONTROL_STATE"):
                _assert_safe_yaml_ui_commit(rt, updated)
            pending.clear()
        rt.executor._interrupted_sessions["evse"] = {"pending": True}
        with self.assertRaisesRegex(ValueError, "RECONCILED_CONTROL_STATE"):
            _assert_safe_expert_import(rt, updated)
        rt.executor._interrupted_sessions.clear()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        for guard in (_assert_safe_expert_import, _assert_safe_yaml_ui_commit):
            with self.assertRaisesRegex(ValueError, "RECONCILED_CONTROL_STATE|VERIFIED_IDLE"):
                guard(rt, updated)
        renamed = deepcopy(rt.configuration)
        renamed["chargers"][0]["name"] = "Renamed EVSE"
        _assert_safe_yaml_ui_commit(rt, renamed)
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")
        sources["sensor.replacement_power"] = state("unavailable", "W")
        for guard in (_assert_safe_expert_import, _assert_safe_yaml_ui_commit):
            with self.assertRaisesRegex(ValueError, "VERIFIED_IDLE"):
                guard(rt, updated)
        self.assertEqual([row[1] for row in services.calls], ["turn_on", "turn_off"])

    async def test_scoped_request_epoch_rotation_never_replays_old_start(self):
        from unittest.mock import patch

        rt, _, services = rig()
        ex = rt.executor
        epoch = ex.request_epoch
        start = f"mc1:{epoch}:start"
        stop = f"mc1:{epoch}:stop"
        now = datetime.now(timezone.utc)
        self.assertEqual(rt.read_plan(now, now + timedelta(hours=1))["command_request_epoch"], epoch)
        with patch(ROOT + ".execution.REQUEST_EPOCH_CAPACITY", 2):
            first = await ex.execute("evse", "start", request_id=start)
            self.assertEqual(first["status"], "confirmed")
            self.assertEqual(await ex.execute("evse", "start", request_id=start), first)
            self.assertEqual((await ex.execute("evse", "stop", request_id=stop))["status"], "confirmed")
            self.assertNotEqual(ex.request_epoch, epoch)
            self.assertEqual(ex._epoch_requests, {})
            for action, key in (("start", start), ("stop", stop)):
                with self.assertRaisesRegex(ValueError, "REQUEST_EPOCH_EXPIRED"):
                    await ex.execute("evse", action, request_id=key)
            self.assertEqual([row[1] for row in services.calls], ["turn_on", "turn_off"])
            fresh = f"mc1:{ex.request_epoch}:new"
            # A new explicit bounded resident intent is distinct from the
            # completed/stopped legacy automatic goal.
            outcome = await ex.execute("evse", "manual_start", request_id=fresh,
                                       manual_request={"duration_minutes": 5})
            self.assertEqual(outcome["status"], "confirmed", outcome)
            await ex.execute("evse", "stop")
            restored, _, restored_services = rig()
            restored.executor.restore_state(ex.export_state())
            with self.assertRaisesRegex(ValueError, "REQUEST_EPOCH_EXPIRED"):
                await restored.executor.execute("evse", "manual_start", request_id=fresh,
                                                manual_request={"duration_minutes": 5})
            self.assertEqual(restored_services.calls, [])

    async def test_scoped_capacity_preserves_pending_waiters_and_native_stop(self):
        from unittest.mock import patch

        rt, _, services = rig()
        ex = rt.executor
        epoch = ex.request_epoch
        key = f"mc1:{epoch}:pending"
        entered, release = asyncio.Event(), asyncio.Event()
        original = services.async_call

        async def delayed(*args, **kwargs):
            entered.set()
            await release.wait()
            await original(*args, **kwargs)

        services.async_call = delayed
        with patch(ROOT + ".execution.REQUEST_EPOCH_CAPACITY", 1):
            first = asyncio.create_task(ex.execute("evse", "start", request_id=key))
            await asyncio.wait_for(entered.wait(), timeout=2)
            retry = asyncio.create_task(ex.execute("evse", "start", request_id=key))
            await asyncio.sleep(0)
            with self.assertRaisesRegex(ValueError, "REQUEST_RETRY_CAPACITY"):
                await ex.execute("evse", "start", request_id=f"mc1:{epoch}:other")
            self.assertEqual(ex.request_epoch, epoch)
            self.assertEqual(len(ex._epoch_requests), 1)
            release.set()
            result, repeated = await asyncio.wait_for(asyncio.gather(first, retry), timeout=2)
            self.assertEqual(result, repeated)
            self.assertNotEqual(ex.request_epoch, epoch)
            await ex.execute("evse", "stop")
            self.assertEqual([row[1] for row in services.calls], ["turn_on", "turn_off"])

    async def test_legacy_capacity_fails_closed_without_blocking_new_native_stop(self):
        from unittest.mock import patch

        rt, _, services = rig()
        ex = rt.executor
        with patch(ROOT + ".execution.LEGACY_REQUEST_CAPACITY", 1):
            first = await ex.execute("evse", "start", request_id="legacy")
            self.assertEqual(first["status"], "confirmed")
            with self.assertRaisesRegex(ValueError, "REQUEST_RETRY_CAPACITY"):
                await ex.execute("evse", "start", request_id="another-legacy")
            self.assertEqual(await ex.execute("evse", "start", request_id="legacy"), first)
            self.assertEqual((await ex.execute("evse", "stop"))["status"], "confirmed")
            self.assertEqual(await ex.execute("evse", "start", request_id="legacy"), first)
            self.assertEqual([row[1] for row in services.calls], ["turn_on", "turn_off"])
            self.assertEqual(len(ex._requests), 1)
            self.assertEqual(ex._epoch_requests, {})

    async def test_external_writer_default_blocks_start_and_stop(self):
        rt, _, services = rig(owner="external", commissioned=False)
        for action in ("start", "stop"):
            outcome = await rt.executor.execute("evse", action)
            self.assertEqual(outcome["status"], "rejected")
            self.assertEqual(outcome["reason"], "EXTERNAL_WRITER_OWNS_CHARGER")
        self.assertEqual(services.calls, [])

    async def test_commissioning_is_not_implicit_and_start_is_force_only(self):
        rt, _, services = rig(commissioned=False)
        self.assertEqual(
            (await rt.executor.execute("evse", "start"))["reason"],
            "EXTERNAL_WRITER_OWNS_CHARGER",
        )
        self.assertEqual(services.calls, [])
        rt, _, services = rig(mode="Automatic")
        self.assertEqual(
            (await rt.executor.execute("evse", "start"))["reason"],
            "MANUAL_START_REQUIRES_FORCE_CHARGE",
        )
        self.assertEqual(services.calls, [])

    async def test_missing_physical_connection_rejects_start_but_stop_can_run(self):
        rt, sources, services = rig()
        sources["binary_sensor.cable"].state = "off"
        denied = await rt.executor.execute("evse", "start")
        self.assertEqual(denied["reason"], "PHYSICAL_CONNECTION_UNVERIFIED")
        self.assertFalse(services.calls)
        sources["switch.evse_control"].state = "on"
        sources["sensor.actual_power"].state = "500"
        stop = await rt.executor.execute("evse", "stop")
        self.assertEqual(stop["status"], "confirmed")
        self.assertEqual(services.calls[0][1], "turn_off")

    async def test_binding_guard_covers_adjacent_slots_without_grace(self):
        rt, sources, services = rig()
        at = datetime.now(timezone.utc)
        middle = at+timedelta(seconds=10)
        end = at+timedelta(minutes=2)
        source = state("ready")
        source.attributes.update({
            "kind": "binding_power_envelope", "authority": "binding",
            "provider_id": "capacity", "revision": "1",
            "issued_at": (at-timedelta(minutes=1)).isoformat(),
            "valid_until": end.isoformat(),
            "intervals": [
                {"start": (at-timedelta(minutes=1)).isoformat(),
                 "end": middle.isoformat(), "max_charging_kw": 3},
                {"start": middle.isoformat(), "end": end.isoformat(), "max_charging_kw": 3},
            ],
        })
        sources["sensor.capacity"] = source
        rt.configuration["controller"]["binding_entity"] = "sensor.capacity"
        charger = rt.executor.effective_charger(rt.configuration["chargers"][0])
        def check():
            return rt.executor._physical_budget(charger, at, 2, None)
        self.assertIsNone(check())
        source.attributes["intervals"][1]["max_charging_kw"] = 1
        self.assertEqual(check(), "SITE_CAPACITY_EXCEEDED")
        source.attributes["intervals"][1]["max_charging_kw"] = 3
        source.attributes["intervals"][1]["start"] = (middle+timedelta(seconds=1)).isoformat()
        self.assertEqual(check(), "BINDING_CAPACITY_SLOT_MISSING")
        source.attributes["intervals"][1]["start"] = (middle-timedelta(seconds=1)).isoformat()
        self.assertEqual(check(), "BINDING_CAPACITY_UNAVAILABLE")
        source.attributes["intervals"][1]["start"] = middle.isoformat()
        source.attributes["valid_until"] = (at+timedelta(seconds=20)).isoformat()
        source.attributes["intervals"][1]["end"] = source.attributes["valid_until"]
        self.assertEqual(check(), "BINDING_CAPACITY_SLOT_MISSING")
        self.assertEqual(services.calls, [])

    async def test_source_stale_capacity_and_offline_never_start(self):
        rt, sources, services = rig(group_kw=1.0)
        self.assertEqual((await rt.executor.execute("evse", "start"))["reason"],
                         "SITE_CAPACITY_EXCEEDED")
        self.assertEqual(services.calls, [])
        rt, sources, services = rig()
        sources["binary_sensor.cable"].last_updated -= timedelta(hours=1)
        self.assertEqual((await rt.executor.execute("evse", "start"))["reason"],
                         "PHYSICAL_CONNECTION_UNVERIFIED")
        self.assertEqual(services.calls, [])
        rt, sources, services = rig()
        sources["switch.evse_control"].state = "unavailable"
        self.assertEqual((await rt.executor.execute("evse", "stop"))["reason"],
                         "NATIVE_SWITCH_UNAVAILABLE")
        self.assertEqual(services.calls, [])

    async def test_native_exception_is_unknown_and_blocks_repeated_start(self):
        rt, _, services = rig()
        services.fail = True
        outcome = await rt.executor.execute("evse", "start")
        self.assertEqual(outcome["status"], "execution_unknown")
        self.assertIn("NATIVE_SERVICE_EXCEPTION", outcome["reason"])
        self.assertEqual((await rt.executor.execute("evse", "start"))["reason"],
                         "PREVIOUS_COMMAND_UNCONFIRMED")
        self.assertEqual(len(services.calls), 2)
        self.assertEqual(services.calls[-1][1], "turn_off")

    async def test_timeout_does_not_forge_success_and_quarantines_start(self):
        rt, _, services = rig()
        services.reconcile_observations = False
        result = await rt.executor.execute("evse", "start", readback_seconds=0.015)
        self.assertEqual(result["status"], "execution_unknown")
        self.assertTrue(result["reason"].startswith("PHYSICAL_READBACK_TIMEOUT"))
        self.assertIn("PROTECTIVE_STOP_SENT", result["reason"])
        self.assertIsNone(result["readback_at"])
        self.assertFalse(rt.executor.capabilities()["evse"]["start_allowed"])
        self.assertEqual([x[1] for x in services.calls], ["turn_on", "turn_off"])

    async def test_stop_does_not_claim_positive_command_with_old_power(self):
        rt, sources, services = rig()
        sources["switch.evse_control"].state = "on"
        sources["sensor.actual_power"].state = "1200"
        services.reconcile_observations = False
        result = await rt.executor.execute("evse", "stop", readback_seconds=0.015)
        self.assertEqual(result["status"], "execution_unknown")
        self.assertIsNone(result["readback_at"])
        self.assertEqual(services.calls[0][1], "turn_off")

    async def test_stop_after_timeout_can_reconcile_quarantine(self):
        rt, sources, services = rig()
        services.reconcile_observations = False
        first = await rt.executor.execute("evse", "start", readback_seconds=0.015)
        self.assertEqual(first["status"], "execution_unknown")
        self.assertFalse(rt.executor.capabilities()["evse"]["start_allowed"])
        # The native physical source eventually confirms a stopped charger.
        sources["switch.evse_control"].state = "off"
        sources["sensor.actual_power"].state = "0"
        sources["sensor.actual_power"].last_updated = datetime.now(timezone.utc)
        stopped = await rt.executor.execute("evse", "stop")
        self.assertEqual(stopped["status"], "confirmed")
        # There was no confirmed START/session meter baseline before the
        # timeout. Even an independently confirmed STOP cannot establish how
        # much energy the earlier uncertain request actually delivered.
        self.assertFalse(rt.executor.capabilities()["evse"]["start_allowed"])
        self.assertEqual(
            rt.executor.capabilities()["evse"]["reason"],
            "ASSET_MEASURED_PROGRESS_UNAVAILABLE",
        )
        self.assertFalse(rt.executor._inflight)
        self.assertFalse(rt.executor._interrupted_sessions)
        self.assertEqual(rt.executor.completed_sessions()[-1]["continuity_quality"], "unknown")
        rt.configuration["assets"][0]["requested_kwh"] = 2
        services.reconcile_observations = True
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")

    async def test_command_readback_metrics_separate_native_service_and_result(self):
        rt, _, _ = rig()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"], "confirmed")
        metrics = rt.performance_snapshot()
        for action, service in (("start", "turn_on"), ("stop", "turn_off")):
            self.assertEqual(metrics["command_"+action+"_readback_wait"]["count"], 1)
            self.assertEqual(metrics["native_"+service]["count"], 1)
            self.assertGreaterEqual(metrics["command_"+action+"_outcome"]["last_ms"],
                                    metrics["command_"+action+"_readback_wait"]["last_ms"])

    async def test_measured_idle_inactive_charger_does_not_reserve_parallel_slot(self):
        rt, sources, services = rig()
        rt.configuration["chargers"].append({
            "id": "other", "name": "Another charger", "kind": "on_off",
            "rated_power_kw": 1.0, "asset": "car",
            "power_entity": "sensor.other_power",
            "control_entity": "switch.other",
            "control_owner": "external",
        })
        sources["sensor.other_power"] = state(0, "W")
        outcome = await rt.executor.execute("evse", "start")
        self.assertEqual(outcome["status"], "confirmed")
        self.assertEqual(services.calls[0][1], "turn_on")

    async def test_unreadable_managed_peer_reserves_full_capacity_or_fails_closed(self):
        rt, sources, services = rig()
        rt.configuration["controller"]["max_parallel"] = 2
        rt.configuration["chargers"].append({
            "id": "other", "name": "Other", "kind": "on_off",
            "rated_power_kw": 1.5, "power_entity": "sensor.other_power",
            "control_entity": "switch.other", "control_owner": "multicharge",
        })
        sources["switch.other"] = state("unavailable")
        sources["sensor.other_power"] = state(0, "W")
        ex = rt.executor
        charger = rt.configuration["chargers"][0]

        def budget():
            return ex._physical_budget(charger, datetime.now(timezone.utc), 2, None)

        # The unreadable peer uses a full 1.5 kW and one parallel slot,
        # even though its currently observed independent draw is zero.
        self.assertIsNone(budget())
        rt.configuration["controller"]["max_power_kw"] = 3
        self.assertEqual(budget(), "SITE_CAPACITY_EXCEEDED")
        rt.configuration["controller"]["max_power_kw"] = 4
        rt.configuration["controller"]["max_parallel"] = 1
        self.assertEqual(budget(), "MAX_PARALLEL_REACHED")
        rt.configuration["controller"]["max_parallel"] = 2
        sources["sensor.other_power"].state = "2500"
        self.assertEqual(budget(), "SITE_CAPACITY_EXCEEDED")
        sources["sensor.other_power"].state = "0"
        sources["sensor.other_power"].last_updated -= timedelta(hours=1)
        self.assertEqual(budget(), "OTHER_CHARGER_OWNER_OR_STATE_UNKNOWN")
        sources["sensor.other_power"].last_updated = datetime.now(timezone.utc)
        ex._stop_pending.add("other")
        self.assertEqual(budget(), "OTHER_CHARGER_OWNER_OR_STATE_UNKNOWN")
        ex._stop_pending.clear()
        rt.configuration["controller"]["phase_limits_a"] = {"L1": 16}
        self.assertEqual(budget(), "OTHER_CHARGER_CURRENT_UNAVAILABLE")
        rt.configuration["controller"].pop("phase_limits_a")
        self.assertEqual((await ex.execute("evse", "start"))["status"], "confirmed")
        self.assertEqual([call[1] for call in services.calls], ["turn_on"])
        self.assertEqual(sources["switch.other"].state, "unavailable")

    async def test_unconfirmed_peer_stop_cannot_release_capacity_from_stale_power(self):
        rt, sources, services = rig()
        rt.configuration["chargers"].append({
            "id": "other", "name": "Other", "kind": "on_off",
            "rated_power_kw": 1.0, "power_entity": "sensor.other_power",
            "control_entity": "switch.other", "control_owner": "multicharge",
        })
        sources["switch.other"] = state("off")
        sources["sensor.other_power"] = state(0, "W")
        sources["sensor.other_power"].last_updated -= timedelta(hours=1)
        rt.executor._stop_pending.add("other")
        outcome = await rt.executor.execute("evse", "start")
        self.assertEqual(outcome["reason"], "OTHER_CHARGER_STOP_UNCONFIRMED")
        self.assertEqual(services.calls, [])
        rt.executor._stop_pending.clear()
        # Known idle with stale optional power and no owned operation stays
        # compatible with the existing verified-idle configuration path.
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")

    async def test_zero_demand_and_only_relevant_phase_constraints_block_start(self):
        rt, _, services = rig()
        rt.configuration["assets"][0]["requested_kwh"] = 0
        self.assertEqual(
            (await rt.executor.execute("evse", "start"))["reason"],
            "TARGET_ALREADY_MET",
        )
        rt, _, services = rig()
        rt.configuration["chargers"][0].pop("phase_count")
        rt.configuration["controller"]["phase_limits_a"] = {"L1": 16}
        self.assertEqual(
            (await rt.executor.execute("evse", "start"))["reason"],
            "PHYSICAL_PHASES_UNVERIFIED",
        )
        self.assertFalse(services.calls)
        rt.configuration["controller"].pop("phase_limits_a")
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"],
                         "confirmed")
        self.assertEqual((await rt.executor.execute("evse", "stop"))["status"],
                         "confirmed")

    async def test_mode_off_physically_stops_a_qualified_active_switch(self):
        rt, states, services = rig(mode="Off")
        states["switch.evse_control"].state = "on"
        states["sensor.actual_power"].state = "1600"
        await rt.executor.supervise()
        self.assertEqual([c[1] for c in services.calls], ["turn_off"])
        self.assertEqual(rt.executor.snapshot()["evse"]["status"], "confirmed")
        self.assertEqual(states["sensor.actual_power"].state, "0")

    async def test_unowned_charger_is_stopped_after_restart_even_if_limits_good(self):
        rt, states, services = rig(mode="Force Charge")
        states["switch.evse_control"].state = "on"
        states["sensor.actual_power"].state = "1600"
        await rt.executor.supervise()
        self.assertEqual([c[1] for c in services.calls], ["turn_off"])

    async def test_missing_binding_forces_real_stop_not_unlimited_fallback(self):
        rt, states, services = rig(mode="Force Charge")
        rt.configuration["controller"]["binding_entity"] = "sensor.expired"
        states["switch.evse_control"].state = "on"
        states["sensor.actual_power"].state = "1600"
        await rt.executor.supervise()
        self.assertEqual([x[1] for x in services.calls], ["turn_off"])
        self.assertEqual(rt.executor.snapshot()["evse"]["status"], "confirmed")

    async def test_protective_site_limit_includes_external_charger(self):
        rt, states, services = rig(mode="Force Charge", group_kw=3.0)
        rt.configuration["chargers"].append({
            "id": "other", "name": "External", "kind": "on_off",
            "rated_power_kw": 2.0, "power_entity": "sensor.other",
            "control_entity": "switch.other", "control_owner": "external",
        })
        states["switch.other"] = state("on")
        states["sensor.other"] = state(1500, "W")
        states["switch.evse_control"].state = "on"
        states["sensor.actual_power"].state = "1600"
        await rt.executor.supervise()
        self.assertEqual([x[1] for x in services.calls], ["turn_off"])
        self.assertEqual(rt.executor.snapshot()["evse"]["status"], "confirmed")

    async def test_no_protective_action_for_externally_owned_charger(self):
        rt, states, services = rig(owner="external", commissioned=False, mode="Off")
        states["switch.evse_control"].state = "on"
        states["sensor.actual_power"].state = "1600"
        await rt.executor.supervise()
        self.assertEqual(services.calls, [])

    async def test_energy_delivered_before_start_readback_counts_towards_target(self):
        rt, states, _ = rig()
        class DelayedMeter(NativeServices):
            async def async_call(self, domain, service, data, *, blocking, context):
                await super().async_call(domain, service, data, blocking=blocking, context=context)
                if service == "turn_on":
                    states["sensor.meter"].state = "5.4"
                    states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        rt.hass.services = DelayedMeter(states)
        outcome = await rt.executor.execute("evse", "start")
        self.assertEqual(outcome["status"], "confirmed", outcome)
        session = rt.executor.session_snapshot()["evse"]
        self.assertEqual(session["starting_energy_kwh"], 5)
        self.assertAlmostEqual(session["actual_energy_kwh"], 0.4)
        self.assertLessEqual(datetime.fromisoformat(session["started_at"]),
                             datetime.fromisoformat(session["confirmed_at"]))
        states["sensor.meter"].state = "6.01"
        states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertEqual(states["switch.evse_control"].state, "off")
        self.assertAlmostEqual(rt.executor.completed_sessions()[-1]["actual_energy_kwh"], 1.01)

    async def test_unqualified_meter_reset_during_start_does_not_rebase_finite_goal(self):
        rt, states, _ = rig()
        class ResetMeter(NativeServices):
            async def async_call(self, domain, service, data, *, blocking, context):
                await super().async_call(domain, service, data, blocking=blocking, context=context)
                if service == "turn_on":
                    states["sensor.meter"].state = "0.1"
                    states["sensor.meter"].last_updated = datetime.now(timezone.utc)
        rt.hass.services = ResetMeter(states)
        outcome = await rt.executor.execute("evse", "start")
        self.assertEqual(outcome["status"], "execution_unknown", outcome)
        self.assertIn("SESSION_ENERGY_METER_RESET_AT_START", outcome["reason"])
        self.assertEqual(states["switch.evse_control"].state, "off")
        self.assertFalse(rt.executor.session_snapshot())
        self.assertIn("car", rt.executor._inflight)

    async def test_capacity_change_during_start_readback_triggers_protective_stop(self):
        rt, states, _ = rig()
        class CapacityChange(NativeServices):
            async def async_call(self, domain, service, data, *, blocking, context):
                await super().async_call(domain, service, data, blocking=blocking, context=context)
                if service == "turn_on":
                    rt.configuration["controller"]["max_power_kw"] = 1
        rt.hass.services = CapacityChange(states)
        outcome = await rt.executor.execute("evse", "start")
        self.assertEqual(outcome["status"], "execution_unknown", outcome)
        self.assertIn("CONFIGURATION_CHANGED_DURING_START", outcome["reason"])
        self.assertEqual(states["switch.evse_control"].state, "off")

    async def test_measured_energy_target_stops_only_from_real_meter_delta(self):
        rt, sources, services = rig()
        started = await rt.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        self.assertEqual(rt.executor.session_snapshot()["evse"]["starting_energy_kwh"], 5)
        sources["sensor.meter"].state = "5.4"
        sources["sensor.meter"].last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertEqual(len(services.calls), 1)
        self.assertEqual(rt.executor.session_snapshot()["evse"]["actual_energy_kwh"], 0.4)
        sources["sensor.meter"].state = "6.02"
        sources["sensor.meter"].last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertEqual([c[1] for c in services.calls], ["turn_on", "turn_off"])
        self.assertEqual(rt.executor.session_snapshot(), {})

    async def test_session_energy_meter_lost_causes_real_stop(self):
        rt, sources, services = rig()
        await rt.executor.execute("evse", "start")
        sources["sensor.meter"].state = "unavailable"
        await rt.executor.supervise()
        self.assertEqual([c[1] for c in services.calls], ["turn_on", "turn_off"])

    async def test_missing_energy_meter_rejects_real_start(self):
        rt, _, services = rig()
        rt.configuration["chargers"][0].pop("energy_entity")
        outcome = await rt.executor.execute("evse", "start")
        self.assertEqual(outcome["status"], "rejected")
        self.assertEqual(outcome["reason"], "MEASURED_ENERGY_METER_REQUIRED")
        self.assertEqual(services.calls, [])

    async def test_manual_duration_hard_stop_closes_real_session(self):
        rt, sources, services = rig()
        rt.configuration["assets"][0].pop("requested_kwh")
        rt.configuration["assets"][0]["requested_duration_minutes"] = 1
        first = await rt.executor.execute("evse", "start")
        self.assertEqual(first["status"], "confirmed")
        rt.executor._sessions["evse"]["started_at"] -= timedelta(minutes=2)
        await rt.executor.supervise()
        self.assertEqual([c[1] for c in services.calls], ["turn_on", "turn_off"])

    async def test_scheduled_soc_maintenance_uses_existing_plan_and_completion_receipt(self):
        for maintain in (True, False):
            with self.subTest(maintain=maintain):
                rt, sources, services = rig(mode="Automatic")
                asset = rt.configuration["assets"][0]
                asset.pop("requested_kwh")
                now = datetime.now(timezone.utc)
                quarter = now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0)
                due = quarter + timedelta(hours=2)
                asset.update(soc_entity="sensor.battery", target_soc=80,
                             capacity_kwh=20, charge_efficiency=0.9,
                             ready_by=due.isoformat(), maintain_soc_until_ready_by=maintain)
                sources["sensor.battery"] = state(78, "%")
                for source in sources.values():
                    source.last_updated = quarter + timedelta(seconds=1)
                rt.refresh(quarter)
                self.assertTrue(rt.assessment.plan.slots)
                await rt.executor.advance_plan(quarter)
                self.assertEqual([x[1] for x in services.calls], ["turn_on"])
                sources["sensor.battery"] = state(80, "%")
                await rt.executor.supervise()
                self.assertEqual([x[1] for x in services.calls], ["turn_on", "turn_off"])
                snapshot = rt.executor.export_state()
                self.assertEqual("car" in snapshot["completed"], not maintain)
                sources["sensor.battery"] = state(77, "%")
                restored = MultiChargeRuntime(rt.hass, rt.configuration)
                restored.executor.restore_state(snapshot)
                restored.refresh()
                self.assertTrue(restored.executor._persistence_verified)
                self.assertEqual(bool(restored.assessment.plan.slots), maintain)
                if not maintain:
                    self.assertEqual(restored.excluded["evse"], "SOC_TARGET_DROPPED_AFTER_COMPLETION")
                self.assertEqual([x[1] for x in services.calls], ["turn_on", "turn_off"])
                # No new demand after a one-off deadline, no new actuator.
                restored.refresh(due + timedelta(seconds=1))
                self.assertFalse(restored.assessment.plan.slots)

    async def test_pending_start_checkpoint_unknown_progress_reconciles_after_restart(self):
        from copy import deepcopy
        for mode in ("Force Charge", "Automatic"):
            with self.subTest(mode=mode):
                rt, sources, services = rig(mode=mode)
                snapshots = []
                class MemoryStore:
                    async def async_save(self, payload):
                        snapshots.append(deepcopy(payload))
                rt.attach_control_store(MemoryStore(), None)
                if mode == "Automatic":
                    at = datetime.now(timezone.utc)
                    quarter = at.replace(minute=(at.minute // 15) * 15, second=0, microsecond=0)
                    for source in sources.values():
                        source.last_updated = quarter + timedelta(seconds=1)
                    rt.refresh(quarter)
                    await rt.executor.advance_plan(quarter)
                else:
                    self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
                self.assertEqual([x[1] for x in services.calls], ["turn_on"])
                before_readback = next(row for row in snapshots
                                      if row["interrupted_sessions"].get("evse", {}).get("pending"))
                # Recreate the real provider's timestamps, no asserted continuity.
                for source in sources.values():
                    source.last_changed = source.last_updated = datetime.now(timezone.utc)
                restored = MultiChargeRuntime(rt.hass, rt.configuration)
                restored.attach_control_store(MemoryStore(), before_readback)
                self.assertTrue(restored.executor._persistence_verified)
                await restored.executor.supervise()
                self.assertEqual([x[1] for x in services.calls], ["turn_on", "turn_off"])
                self.assertFalse(restored.executor._inflight)
                receipt = restored.executor.completed_sessions()[-1]
                self.assertEqual(receipt["continuity_quality"], "unknown")
                self.assertIsNone(receipt["actual_energy_kwh"])
                self.assertIsNone(receipt["duration_minutes"])
                # The exact same unknown finite intent cannot restart, even
                # across a second restart of the reconciled persisted receipt.
                second = MultiChargeRuntime(rt.hass, rt.configuration)
                second.executor.restore_state(restored.executor.export_state())
                second.refresh()
                self.assertTrue(second.executor._persistence_verified)
                self.assertIsNone(second.executor.measured_intent_usage(
                    second.configuration["assets"][0], second.configuration["chargers"][0], None)["energy_kwh"])
                self.assertFalse(second.assessment.plan.slots)

    async def test_manual_soc_target_stops_from_qualified_soc_source(self):
        rt, sources, services = rig()
        asset = rt.configuration["assets"][0]
        asset.pop("requested_kwh")
        asset.update({"soc_entity": "sensor.battery", "target_soc": 75,
                      "capacity_kwh": 20, "charge_efficiency": 0.9})
        sources["sensor.battery"] = state(50, "%")
        started = await rt.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        sources["sensor.battery"].state = "76"
        sources["sensor.battery"].last_updated = datetime.now(timezone.utc)
        await rt.executor.supervise()
        self.assertEqual([c[1] for c in services.calls], ["turn_on", "turn_off"])

    async def test_switching_from_manual_to_other_mode_physically_stops(self):
        rt, _, services = rig()
        first = await rt.executor.execute("evse", "start")
        self.assertEqual(first["status"], "confirmed")
        rt.configuration["controller"]["mode"] = "Economy"
        await rt.executor.supervise()
        self.assertEqual([c[1] for c in services.calls], ["turn_on", "turn_off"])

    async def test_unload_calls_real_stop_and_requires_observed_zero(self):
        rt, _, services = rig()
        started = await rt.executor.execute("evse", "start")
        self.assertEqual(started["status"], "confirmed")
        result = await rt.executor.shutdown()
        self.assertTrue(result)
        self.assertEqual([x[1] for x in services.calls], ["turn_on", "turn_off"])
        self.assertEqual(rt.executor.snapshot()["evse"]["status"], "confirmed")

    async def test_unload_reconciles_physically_off_open_session_before_detach(self):
        rt, sources, services = rig()
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        # Provider STOP arrives before the ordinary supervision callback.
        now = datetime.now(timezone.utc)
        sources["switch.evse_control"].state = "off"
        sources["switch.evse_control"].last_updated = now
        sources["sensor.actual_power"].state = "0"
        sources["sensor.actual_power"].last_updated = now
        sources["sensor.meter"].state = "5.4"
        sources["sensor.meter"].last_updated = now
        self.assertTrue(rt.executor.session_snapshot())
        self.assertTrue(await rt.executor.shutdown())
        self.assertFalse(rt.executor.session_snapshot())
        self.assertFalse(rt.executor._interrupted_sessions)
        self.assertFalse(rt.executor._inflight)
        receipts = rt.executor.completed_sessions()
        self.assertEqual(len(receipts), 1)
        self.assertTrue(receipts[0]["physical_stop_confirmed"])
        self.assertAlmostEqual(receipts[0]["actual_energy_kwh"], .4)
        self.assertEqual([x[1] for x in services.calls], ["turn_on"])

    async def test_unload_refuses_when_stop_checkpoint_write_fails(self):
        rt, sources, services = rig()
        from unittest.mock import AsyncMock
        store = SimpleNamespace(async_save=AsyncMock())
        rt.attach_control_store(store, None)
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        store.async_save.side_effect = OSError("checkpoint unavailable")
        self.assertFalse(await rt.executor.shutdown())
        self.assertEqual(sources["switch.evse_control"].state, "off")
        self.assertFalse(rt.executor._draining)
        self.assertFalse(rt.executor._persistence_verified)
        self.assertFalse(await rt.executor.shutdown())
        store.async_save.side_effect = None
        rt._control_retry_at = 0.0
        self.assertTrue(await rt.retry_control_persistence())
        self.assertTrue(await rt.executor.shutdown())
        self.assertEqual([x[1] for x in services.calls], ["turn_on", "turn_off"])
        self.assertEqual(len(rt.executor.completed_sessions()), 1)

    async def test_unload_revokes_admission_until_refused_or_cancelled(self):
        rt, sources, services = rig()
        self.assertTrue(await rt.executor.shutdown())
        self.assertFalse(rt.executor.capabilities()["evse"]["start_allowed"])
        self.assertEqual((await rt.executor.execute("evse", "start"))["reason"],
                         "INTEGRATION_UNLOADING")
        self.assertEqual(services.calls, [])
        rt.executor.cancel_shutdown()  # failed native platform unload
        self.assertTrue(rt.executor.capabilities()["evse"]["start_allowed"])
        self.assertEqual((await rt.executor.execute("evse", "start"))["status"], "confirmed")
        # Qualify the final cumulative meter sample independently. An old
        # pre-START sample must not prove remaining finite-energy demand.
        sources["sensor.meter"].state = "5.1"
        sources["sensor.meter"].last_updated = datetime.now(timezone.utc)
        self.assertTrue(await rt.executor.shutdown())
        self.assertEqual([row[1] for row in services.calls], ["turn_on", "turn_off"])
        self.assertEqual((await rt.executor.execute("evse", "start"))["reason"],
                         "INTEGRATION_UNLOADING")
        self.assertIn("command_lock_wait", rt.performance_snapshot())
        self.assertIn("native_turn_off", rt.performance_snapshot())
        self.assertIn("command_stop_outcome", rt.performance_snapshot())
        rt.executor.cancel_shutdown()
        sources["switch.evse_control"].state = "unavailable"
        self.assertFalse(await rt.executor.shutdown())
        sources["switch.evse_control"].state = "off"
        self.assertTrue(rt.executor.capabilities()["evse"]["start_allowed"])

    async def test_unload_blocks_start_during_write_ahead_persistence(self):
        rt, sources, services = rig()
        entered, release = asyncio.Event(), asyncio.Event()

        class DelayedStore:
            async def async_save(self, data):
                if data["inflight"] and not entered.is_set():
                    entered.set()
                    await release.wait()

        rt.attach_control_store(DelayedStore(), None)
        start = asyncio.create_task(rt.executor.execute("evse", "start"))
        await asyncio.wait_for(entered.wait(), timeout=2)
        shutdown = asyncio.create_task(rt.executor.shutdown())
        await asyncio.sleep(0)
        self.assertTrue(rt.executor._draining)
        release.set()
        outcome, unloaded = await asyncio.wait_for(asyncio.gather(start, shutdown), timeout=2)
        self.assertNotEqual(outcome["status"], "confirmed")
        self.assertTrue(unloaded)
        self.assertFalse(any(row[1] == "turn_on" for row in services.calls))
        self.assertEqual(sources["switch.evse_control"].state, "off")

    async def test_unload_refuses_unknown_physical_switch_state(self):
        rt, states, services = rig()
        states["switch.evse_control"].state = "unavailable"
        result = await rt.executor.shutdown()
        self.assertFalse(result)
        self.assertEqual(services.calls, [])

    async def test_unload_does_not_touch_native_external_owner(self):
        rt, states, services = rig(owner="external", commissioned=False)
        states["switch.evse_control"].state = "on"
        result = await rt.executor.shutdown()
        self.assertTrue(result)
        self.assertEqual(services.calls, [])

    async def test_unload_never_allows_new_commands(self):
        rt, _, services = rig()
        rt.stop()
        result = await rt.executor.execute("evse", "start")
        self.assertEqual(result["reason"], "INTEGRATION_UNLOADED")
        self.assertEqual(services.calls, [])

    async def test_unknown_charger_is_rejected_not_accepted(self):
        rt, _, services = rig()
        result = await rt.executor.execute("missing", "start")
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["reason"], "UNKNOWN_CHARGER")
        self.assertEqual(services.calls, [])


if __name__ == "__main__":
    unittest.main()
