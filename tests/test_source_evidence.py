"""Pure source-quality regression without a Home Assistant installation."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "robotix_multicharge"
ROOT = "multicharge_source_test"
package = type(sys)(ROOT)
package.__path__ = [str(PKG)]
sys.modules[ROOT] = package
for name in ("contracts", "source_evidence"):
    spec = importlib.util.spec_from_file_location(f"{ROOT}.{name}", PKG / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

from multicharge_source_test.source_evidence import (  # noqa: E402 - isolated bootstrap
    binding, connection, intervals, number, session_status, live_power, live_price,
    soc_with_health, native_connection_gap,
)

NOW = datetime(2026, 11, 22, 12, tzinfo=timezone.utc)


def state(value, unit=None, observed=NOW, **attributes):
    attrs = dict(attributes)
    if unit is not None:
        attrs["unit_of_measurement"] = unit
    return SimpleNamespace(state=value, attributes=attrs, last_updated=observed)


def hass(data):
    return SimpleNamespace(states=SimpleNamespace(get=data.get),
                           config=SimpleNamespace(time_zone="Europe/Brussels"))


class EvidenceTests(unittest.TestCase):
    def test_native_origin_gap_does_not_confuse_normal_bridge_update(self):
        old = state("Available", observed=NOW)
        new = state("Preparing", observed=NOW+timedelta(seconds=1))
        retained = state("connected", observed=NOW-timedelta(seconds=1),
                         raw_status=" Preparing ")
        updated = state("connected", observed=new.last_updated,
                        raw_status="Preparing")
        self.assertTrue(native_connection_gap(retained, old, new))
        self.assertFalse(native_connection_gap(updated, old, new))
        self.assertFalse(native_connection_gap(retained, new, new))
        self.assertFalse(native_connection_gap(retained, new, old))
        self.assertTrue(native_connection_gap(retained, None, new))
        self.assertTrue(native_connection_gap(retained, state("unavailable"), new))

    def test_split_timestamp_prices_from_existing_numeric_sensor(self):
        zone = ZoneInfo("Europe/Brussels")
        midnight = NOW.astimezone(zone).replace(hour=0, minute=0, second=0).astimezone(timezone.utc)
        today = [{"time": (midnight+timedelta(minutes=15*i)).isoformat(), "price": 0.43} for i in range(96)]
        tomorrow = [{"time": (midnight+timedelta(days=1,hours=i)).isoformat(), "price": -0.02} for i in range(24)]
        provider = state("0.43", "EUR/kWh", prices_today=today, prices_tomorrow=tomorrow)
        h = hass({"sensor.price": provider})
        slots, quality = intervals(h, "sensor.price", "price", NOW)
        self.assertEqual(quality, "OK")
        self.assertEqual(len(slots), 120)
        self.assertEqual(slots[-1].effective_price_per_kwh, -0.02)
        self.assertEqual(slots[-1].basis, "variable_reference")
        # A rejected tomorrow cannot remove the independently valid today.
        for invalid, reason in (
            ([], "SOURCE_UNAVAILABLE"),
            (tomorrow[:-1], "INTERVAL_COVERAGE_INCOMPLETE"),
            ({}, "INTERVAL_PAYLOAD_INVALID"),
            ([*tomorrow[:-1], {"time": "bad", "price": 0.2}], "INTERVAL_PAYLOAD_INVALID"),
            ([*tomorrow[:-1], {**tomorrow[-1], "price": "nan"}], "INTERVAL_PAYLOAD_INVALID"),
            ([*tomorrow[:-1], {**tomorrow[-1], "price": False}], "INTERVAL_PAYLOAD_INVALID"),
        ):
            with self.subTest(reason=reason, tomorrow=invalid):
                provider.attributes["prices_tomorrow"] = invalid
                coverage = {}
                valid, quality = intervals(h, "sensor.price", "price", NOW,
                                           coverage_details=coverage)
                self.assertEqual(quality, "OK")
                self.assertEqual(valid, slots[:96])
                self.assertEqual(coverage["tomorrow_quality"], reason)
        provider.attributes["prices_today"] = today[:-1]
        self.assertEqual(intervals(h, "sensor.price", "price", NOW)[1], "INTERVAL_COVERAGE_INCOMPLETE")

    def test_native_live_power_and_price_are_unit_and_freshness_qualified(self):
        source = hass({
            "sensor.pv": state("2200", "W"),
            "sensor.home": state("1.2", "kW"),
            "sensor.grid": state("-1200", "W"),
            "sensor.surplus": state("0", "W"),
            "sensor.negative_pv": state("-100", "W"),
            "sensor.fixture_not_power": state("3.2", "kWh"),
            "sensor.stale": state("1", "kW", observed=NOW-timedelta(minutes=5)),
            "sensor.price": state("-0.11", "€/kWh"),
            "sensor.price_mwh": state("100", "EUR/MWh"),
            "sensor.price_unknown": state("0.05", "USD"),
        })
        self.assertEqual(live_power(source, "sensor.pv", NOW).value, 2.2)
        self.assertEqual(live_power(source, "sensor.home", NOW).value, 1.2)
        self.assertEqual(live_power(source, "sensor.grid", NOW, signed=True).value, -1.2)
        self.assertEqual(live_power(source, "sensor.surplus", NOW).value, 0)
        self.assertEqual(live_power(source, "sensor.grid", NOW).quality, "invalid")
        self.assertEqual(live_power(source, "sensor.negative_pv", NOW).quality, "invalid")
        self.assertEqual(live_power(source, "sensor.fixture_not_power", NOW).reason,
                         "POWER_UNIT_UNVERIFIED")
        self.assertEqual(live_power(source, "sensor.stale", NOW).quality, "stale")
        price, currency = live_price(source, "sensor.price", NOW)
        self.assertEqual((price.value, currency), (-0.11, "EUR"))
        eur_mwh, currency = live_price(source, "sensor.price_mwh", NOW)
        self.assertEqual((eur_mwh.value, currency), (0.1, "EUR"))
        invalid, currency = live_price(source, "sensor.price_unknown", NOW)
        self.assertEqual(invalid.quality, "invalid")
        self.assertIsNone(currency)

    def test_invalid_native_numeric_evidence_is_never_zero_or_one(self):
        for value in (True, False, None, [], {}, "nan", "inf", "unknown"):
            with self.subTest(value=value):
                h = hass({"sensor.power": state(value, "kW"),
                          "sensor.energy": state(value, "kWh"),
                          "sensor.soc": state(value, "%"),
                          "sensor.price": state(value, "EUR/kWh")})
                for entity, kind in (("power", "power"), ("energy", "energy"), ("soc", "soc")):
                    evidence = number(h, "sensor."+entity, kind, NOW)
                    self.assertIsNone(evidence.value)
                    self.assertNotEqual(evidence.quality, "ok")
                self.assertIsNone(live_power(h, "sensor.power", NOW).value)
                self.assertIsNone(live_price(h, "sensor.price", NOW)[0].value)
        for unit in ([], {}, 42):
            h = hass({"sensor.bad": state("2", unit)})
            self.assertEqual(number(h, "sensor.bad", "power", NOW).reason,
                             "UNIT_UNSUPPORTED")
            self.assertEqual(live_power(h, "sensor.bad", NOW).reason,
                             "POWER_UNIT_UNVERIFIED")
        h = hass({"sensor.zero": state("0", "kW"),
                  "sensor.negative": state("-0.12", "EUR/kWh")})
        self.assertEqual(number(h, "sensor.zero", "power", NOW).value, 0)
        self.assertEqual(live_price(h, "sensor.negative", NOW)[0].value, -0.12)

    def test_malformed_interval_values_rejected_across_existing_native_formats(self):
        from multicharge_source_test.contracts import PriceSlot
        with self.assertRaises(ValueError):
            PriceSlot(NOW, NOW+timedelta(minutes=15), False, "EUR")
        start, end = NOW.isoformat(), (NOW+timedelta(minutes=15)).isoformat()
        validity = (NOW+timedelta(hours=1)).isoformat()
        for bad in (True, False, None, [], {}, "nan", "inf"):
            row = {"start": start, "end": end, "value": bad}
            fixtures = (
                ("price", state("ready", kind="effective_price_kwh",
                                valid_until=validity, currency="EUR", intervals=[row])),
                ("solar", state("ready", kind="solar_limit_kw",
                                valid_until=validity, intervals=[row])),
                ("price", state("0.1", "EUR/kWh", raw_today=[row])),
                ("price", state("0.1", "EUR/kWh", data=[row])),
                ("price", state("0.1", "EUR/kWh",
                                prices=[{"time": start, "price": bad}])),
            )
            for kind, source in fixtures:
                with self.subTest(kind=kind, source=source.attributes, value=bad):
                    self.assertEqual(intervals(hass({"sensor.source": source}),
                                               "sensor.source", kind, NOW),
                                     ((), "INTERVAL_PAYLOAD_INVALID"))
        for value, expected in (("0", 0), ("-0.1", -0.1)):
            source = state("ready", kind="effective_price_kwh",
                           valid_until=validity, currency="EUR",
                           intervals=[{"start": start, "end": end, "value": value}])
            slots, quality = intervals(hass({"sensor.source": source}),
                                       "sensor.source", "price", NOW)
            self.assertEqual(quality, "OK")
            self.assertEqual(slots[0].effective_price_per_kwh, expected)

    def test_recent_restored_native_observations_are_not_fresh_evidence(self):
        soc = state("65", "%", restored=True)
        health = state("off")
        power = state("0", "W", restored=True)
        obj = hass({"sensor.soc": soc, "binary_sensor.health": health, "sensor.power": power})
        soc.last_reported = NOW
        for stale_entity in (None, "binary_sensor.health"):
            reading = soc_with_health(obj, "sensor.soc", stale_entity, NOW)
            self.assertEqual((reading.value, reading.quality, reading.reason),
                             (None, "stale", "SOURCE_RESTORED"))
        self.assertIsNone(number(obj, "sensor.power", "power", NOW).value)
        soc.attributes["restored"] = False
        self.assertEqual(soc_with_health(obj, "sensor.soc", "binary_sensor.health", NOW).value, 65)
        health.attributes["restored"] = True
        self.assertEqual(soc_with_health(obj, "sensor.soc", "binary_sensor.health", NOW).reason,
                         "SOC_HEALTH_SOURCE_RESTORED")
        power.attributes.pop("restored")
        self.assertEqual(number(obj, "sensor.power", "power", NOW).value, 0)
        soc.state = "unavailable"
        soc.attributes["restored"] = True
        self.assertEqual(number(obj, "sensor.soc", "soc", NOW).reason, "SOURCE_UNAVAILABLE")

    def test_native_oem_soc_rejects_stale_or_unknown_health_without_bridge(self):
        fresh = hass({
            "sensor.vehicle": state("80", "%"),
            "binary_sensor.oem_stale": state("off"),
        })
        ok = soc_with_health(
            fresh, "sensor.vehicle", "binary_sensor.oem_stale", NOW,
        )
        self.assertEqual((ok.value, ok.quality), (80, "ok"))
        fresh.states.get("binary_sensor.oem_stale").state = "on"
        denied = soc_with_health(
            fresh, "sensor.vehicle", "binary_sensor.oem_stale", NOW,
        )
        self.assertIsNone(denied.value)
        self.assertEqual((denied.quality, denied.reason),
                         ("stale", "SOC_OEM_DATA_STALE"))
        self.assertIsNone(denied.value)
        self.assertEqual(denied.last_value, 80)
        self.assertEqual(denied.last_value_at, NOW)
        for flag in ("unknown", "unavailable"):
            fresh.states.get("binary_sensor.oem_stale").state = flag
            bad = soc_with_health(
                fresh, "sensor.vehicle", "binary_sensor.oem_stale", NOW,
            )
            self.assertIsNone(bad.value)
        wrong = soc_with_health(fresh, "sensor.vehicle", "sensor.stale", NOW)
        self.assertEqual(wrong.reason, "SOC_HEALTH_DOMAIN_INVALID")
        fresh.states.get("binary_sensor.oem_stale").state = "off"
        fresh.states.get("binary_sensor.oem_stale").last_updated = (
            NOW - timedelta(hours=3)
        )
        aged = soc_with_health(
            fresh, "sensor.vehicle", "binary_sensor.oem_stale", NOW,
        )
        self.assertIsNone(aged.value)
        self.assertEqual(aged.quality, "stale")
        # An unbound quality flag preserves legacy HA SoC behavior.
        self.assertEqual(
            soc_with_health(fresh, "sensor.vehicle", None, NOW).value, 80,
        )

    def test_measured_zero_and_units_are_not_guessed(self):
        obj = hass({
            "sensor.power": state("0", "W"),
            "sensor.soc": state("0", "%"),
            "sensor.wrong": state("123", "MW"),
        })
        self.assertEqual(number(obj, "sensor.power", "power", NOW).value, 0)
        self.assertEqual(number(obj, "sensor.soc", "soc", NOW).value, 0)
        self.assertEqual(number(obj, "sensor.wrong", "power", NOW).quality, "invalid")

    def test_stale_missing_unknown_not_zero(self):
        obj = hass({
            "sensor.old": state("30", "%", observed=NOW - timedelta(hours=3)),
            "sensor.unknown": state("unknown", "%"),
        })
        old_soc = number(obj, "sensor.old", "soc", NOW)
        self.assertEqual(old_soc.quality, "stale")
        self.assertIsNone(old_soc.value)
        self.assertEqual(old_soc.last_value, 30)
        self.assertEqual(old_soc.last_value_at, NOW - timedelta(hours=3))
        self.assertIsNone(number(obj, "sensor.missing", "soc", NOW).value)
        self.assertIsNone(number(obj, "sensor.unknown", "soc", NOW).value)

    def test_old_explicit_unavailable_is_not_a_stale_usable_report(self):
        old = NOW - timedelta(hours=5)
        for value in ("unknown", "unavailable"):
            with self.subTest(value=value):
                source = hass({
                    "sensor.power": state(value, "W", observed=old),
                    "sensor.cable": state(
                        value, observed=old, source_type="native_charger_status",
                        source_entity_id="sensor.native_connector",
                        raw_status="Available",
                    ),
                    "sensor.native_connector": state("Available"),
                })
                for result in (
                    number(source, "sensor.power", "power", NOW),
                    live_power(source, "sensor.power", NOW),
                    connection(source, "sensor.cable", NOW),
                ):
                    self.assertEqual(result.quality, "unavailable")
                    self.assertEqual(result.reason, "SOURCE_UNAVAILABLE")
                    self.assertEqual(result.observed_at, old)
                    self.assertIsNone(result.value)
        # An actually fresh zero, not merely a reachable entity, restores evidence.
        source.states.get("sensor.power").state = "0"
        self.assertEqual(number(source, "sensor.power", "power", NOW).quality, "stale")
        source.states.get("sensor.power").last_reported = NOW
        self.assertEqual(number(source, "sensor.power", "power", NOW).value, 0)

    def test_repeated_unchanged_native_reports_preserve_freshness(self):
        cable = state("on", observed=NOW - timedelta(hours=4))
        meter = state("150", "W", observed=NOW - timedelta(hours=4))
        cable.last_reported = NOW
        meter.last_reported = NOW
        source = hass({
            "binary_sensor.cable": cable,
            "sensor.actual": meter,
        })
        self.assertEqual(connection(source, "binary_sensor.cable", NOW).quality, "ok")
        self.assertEqual(number(source, "sensor.actual", "power", NOW).value, 0.15)
        # If the provider stops reporting altogether, a stale source is not
        # silently recast as healthy merely because its HA state is unchanged.
        cable.last_reported = NOW - timedelta(hours=1)
        self.assertEqual(connection(source, "binary_sensor.cable", NOW).quality, "stale")

    def test_fresh_native_source_can_confirm_unchanged_semantic_cable(self):
        stale = NOW - timedelta(hours=2)
        native = state("Available", observed=stale)
        native.last_reported = NOW
        semantic = state(
            "disconnected", observed=stale,
            source_type="native_charger_status",
            source_entity_id="sensor.native_connector",
            raw_status="Available",
        )
        src = hass({
            "sensor.native_connector": native,
            "sensor.semantic_cable": semantic,
        })
        observed = connection(src, "sensor.semantic_cable", NOW)
        self.assertEqual(observed.quality, "ok")
        self.assertIs(observed.value, False)
        self.assertEqual(observed.observed_at, NOW)
        # The semantic data must still match the real native report.
        native.state = "Charging"
        mismatch = connection(src, "sensor.semantic_cable", NOW)
        self.assertEqual(mismatch.reason, "BRIDGE_SOURCE_STATUS_DIVERGED")
        self.assertIsNone(mismatch.value)
        # A stopped native heartbeat never makes the cable fresh by proxy.
        native.state = "Available"
        native.last_reported = NOW - timedelta(hours=1)
        self.assertEqual(connection(src, "sensor.semantic_cable", NOW).quality,
                         "stale")
        # No manual utility presence/helper may masquerade as native evidence.
        semantic.attributes["source_type"] = "manual_confirmation"
        native.last_reported = NOW
        self.assertEqual(connection(src, "sensor.semantic_cable", NOW).quality,
                         "stale")

    def test_fresh_bridge_never_masks_native_origin_loss_or_divergence(self):
        bridge = state("connected", source_type="native_charger_status",
                       source_entity_id="sensor.native", raw_status="Preparing")
        native = state("Preparing")
        data = {"sensor.bridge": bridge, "sensor.native": native}
        src = hass(data)
        self.assertIs(connection(src, "sensor.bridge", NOW).value, True)
        for value in ("unknown", "unavailable"):
            native.state = value
            denied = connection(src, "sensor.bridge", NOW)
            self.assertEqual(denied.reason, "SOURCE_UNAVAILABLE")
            self.assertIsNone(denied.value)
        native.state = "Available"
        self.assertEqual(connection(src, "sensor.bridge", NOW).reason,
                         "BRIDGE_SOURCE_STATUS_DIVERGED")
        native.state = "Preparing"
        native.last_updated = NOW - timedelta(hours=1)
        self.assertEqual(connection(src, "sensor.bridge", NOW).quality, "stale")
        data.pop("sensor.native")
        self.assertEqual(connection(src, "sensor.bridge", NOW).reason, "SOURCE_MISSING")
        data["sensor.native"] = state("Preparing")
        self.assertIs(connection(src, "sensor.bridge", NOW).value, True)
        # Native recovery never overwrites an explicitly unavailable bridge.
        bridge.state = "unavailable"
        self.assertIsNone(connection(src, "sensor.bridge", NOW).value)

    def test_switch_on_is_not_physical_connection(self):
        obj = hass({
            "switch.plug": state("on"),
            "binary_sensor.cable": state("on"),
            "sensor.cable": state("connected"),
        })
        self.assertIsNone(connection(obj, "switch.plug", NOW).value)
        self.assertTrue(connection(obj, "binary_sensor.cable", NOW).value)
        self.assertTrue(connection(obj, "sensor.cable", NOW).value)

    def test_explicit_native_enum_charger_connection_mapping_is_quality_gated(self):
        observations = hass({
            "sensor.charger": state("Charging"),
            "sensor.available": state("Available"),
            "sensor.other": state("Faulted"),
            "switch.fake_cable": state("on"),
            "sensor.stale": state("Charging", observed=NOW - timedelta(hours=1)),
        })
        selected = ["Charging", "Preparing", "SuspendedEVSE"]
        empty = ["Available"]
        self.assertIs(connection(
            observations, "sensor.charger", NOW,
            connected_states=selected, disconnected_states=empty,
        ).value, True)
        self.assertIs(connection(
            observations, "sensor.available", NOW,
            connected_states=selected, disconnected_states=empty,
        ).value, False)
        unknown = connection(
            observations, "sensor.other", NOW,
            connected_states=selected, disconnected_states=empty,
        )
        self.assertIsNone(unknown.value)
        self.assertEqual(unknown.reason, "CONNECTION_PROVIDER_BLOCKED")
        self.assertEqual(connection(
            observations, "sensor.stale", NOW,
            connected_states=selected, disconnected_states=empty,
        ).quality, "stale")
        denied = connection(
            observations, "switch.fake_cable", NOW,
            connected_states=["on"], disconnected_states=["off"],
        )
        self.assertEqual(denied.reason, "CONNECTION_MAPPING_INVALID")
        overlap = connection(
            observations, "sensor.charger", NOW,
            connected_states=["charging"], disconnected_states=["CHARGING"],
        )
        self.assertEqual(overlap.reason, "CONNECTION_MAPPING_AMBIGUOUS")

    def test_manual_connection_is_explicit_user_evidence_not_hardware_detection(self):
        manual = state("manual_confirmed")
        manual.last_changed = NOW-timedelta(minutes=10)
        obj = hass({"sensor.manual": manual, "sensor.fault": state("fault")})
        reading = connection(obj, "sensor.manual", NOW)
        self.assertIs(reading.value, True)
        self.assertEqual(reading.reason, "USER_CONFIRMED_CONNECTION")
        self.assertEqual(connection(obj, "sensor.fault", NOW).reason, "CONNECTION_PROVIDER_BLOCKED")

    def test_manual_presence_repeated_reports_do_not_extend_declaration(self):
        manual = state("manual_confirmed")
        manual.last_changed = NOW-timedelta(minutes=31)
        manual.last_reported = NOW
        obj = hass({"sensor.manual": manual})
        expired = connection(obj, "sensor.manual", NOW)
        self.assertEqual((expired.quality, expired.value), ("stale", None))
        self.assertEqual(expired.observed_at, manual.last_changed)
        # An actual new semantic transition can qualify a new declaration.
        manual.last_changed = NOW-timedelta(minutes=1)
        renewed = connection(obj, "sensor.manual", NOW)
        self.assertEqual((renewed.value, renewed.reason), (True, "USER_CONFIRMED_CONNECTION"))
        self.assertEqual(renewed.observed_at, manual.last_changed)
        manual.last_changed = NOW+timedelta(minutes=3)
        self.assertEqual(connection(obj, "sensor.manual", NOW).reason, "SOURCE_TIME_FUTURE")
        del manual.last_changed
        self.assertEqual(connection(obj, "sensor.manual", NOW).reason, "SOURCE_TIME_INVALID")

    def test_unchanged_soc_report_and_health_have_independent_freshness(self):
        soc = state("77", "%", observed=NOW-timedelta(hours=3))
        health = state("off")
        obj = hass({"sensor.vehicle": soc, "binary_sensor.health": health})
        self.assertEqual(soc_with_health(obj, "sensor.vehicle", "binary_sensor.health", NOW).quality, "stale")
        soc.last_reported = NOW
        self.assertEqual(soc_with_health(obj, "sensor.vehicle", "binary_sensor.health", NOW).value, 77)
        health.state = "on"
        self.assertEqual(soc_with_health(obj, "sensor.vehicle", "binary_sensor.health", NOW).reason,
                         "SOC_OEM_DATA_STALE")
        health.state = "off"
        health.last_reported = NOW-timedelta(hours=3)
        self.assertEqual(soc_with_health(obj, "sensor.vehicle", "binary_sensor.health", NOW).quality, "stale")

    def test_session_status_is_only_read_only_source_evidence(self):
        obj = hass({
            "sensor.session": state("Charging"),
            "sensor.suspended_ev": state("SuspendedEV"),
            "sensor.suspended_evse": state("SuspendedEVSE"),
            "binary_sensor.session": state("on"),
            "sensor.invalid": state("1"),
            "sensor.stale": state(
                "paused", observed=NOW - timedelta(hours=1)
            ),
        })
        self.assertEqual(session_status(obj, "sensor.session", NOW).value,
                         "charging")
        self.assertEqual(session_status(obj, "sensor.suspended_ev", NOW).reason, "SUSPENDED_EV")
        self.assertEqual(session_status(obj, "sensor.suspended_evse", NOW).reason, "SUSPENDED_EVSE")
        self.assertEqual(session_status(obj, "binary_sensor.session", NOW).value,
                         "active")
        self.assertIsNone(session_status(obj, "sensor.invalid", NOW).value)
        self.assertEqual(session_status(obj, "sensor.invalid", NOW).quality,
                         "invalid")
        self.assertEqual(session_status(obj, "sensor.stale", NOW).quality,
                         "stale")
        self.assertEqual(session_status(obj, None, NOW).quality, "unknown")
        # Session-active is not physical cable identity, measured energy or
        # a permission to actuate a provider-owned Charger.
        self.assertIsNone(connection(obj, "sensor.session", NOW).value)

    def test_price_requires_explicit_effective_basis(self):
        slots = [{
            "start": NOW.isoformat(),
            "end": (NOW + timedelta(minutes=15)).isoformat(),
            "value": -0.1,
        }]
        obj = hass({
            "sensor.prices": state(
                "ok", kind="effective_price_kwh", currency="EUR",
                valid_until=(NOW + timedelta(hours=1)).isoformat(),
                intervals=slots,
            ),
            "sensor.spot": state(
                "ok", kind="spot_eur_mwh",
                valid_until=(NOW + timedelta(hours=1)).isoformat(),
                intervals=slots,
            ),
        })
        accepted, status = intervals(obj, "sensor.prices", "price", NOW)
        self.assertEqual(status, "OK")
        self.assertEqual(accepted[0].effective_price_per_kwh, -0.1)
        self.assertEqual(intervals(obj, "sensor.spot", "price", NOW)[0], ())

    def test_native_spot_price_intervals_work_without_template_or_robotix_packages(self):
        """Provider-owned raw intervals qualify Economy, never all-in billing."""
        raw = [
            {"start": NOW.isoformat(),
             "end": (NOW + timedelta(minutes=15)).isoformat(),
             "value": -0.03},
            {"start": (NOW + timedelta(minutes=15)).isoformat(),
             "end": (NOW + timedelta(minutes=30)).isoformat(),
             "value": 0.08},
        ]
        obj = hass({
            "sensor.native_prices": state(
                "-0.03", unit="EUR/kWh", raw_today=raw, raw_tomorrow=[],
            ),
            "sensor.wholesale": state(
                "-30", unit="EUR/MWh", raw_today=raw, raw_tomorrow=[],
            ),
            "sensor.native_euro_symbol": state(
                "-0.03", unit="€/kWh", raw_today=raw, raw_tomorrow=[],
            ),
        })
        values, status = intervals(obj, "sensor.native_prices", "price", NOW)
        self.assertEqual(status, "OK")
        self.assertEqual(len(values), 2)
        self.assertEqual(values[0].effective_price_per_kwh, -0.03)
        self.assertEqual(values[0].basis, "spot")
        self.assertEqual(values[0].currency, "EUR")
        mwh, status = intervals(obj, "sensor.wholesale", "price", NOW)
        self.assertEqual(status, "OK")
        self.assertAlmostEqual(mwh[0].effective_price_per_kwh, -0.00003)
        self.assertEqual(mwh[0].basis, "spot")
        euro, status = intervals(obj, "sensor.native_euro_symbol", "price", NOW)
        self.assertEqual(status, "OK")
        self.assertEqual(euro[0].currency, "EUR")
        self.assertEqual(euro[0].basis, "spot")

    def test_common_price_attributes_and_cents_without_templates(self):
        start = NOW
        end = NOW + timedelta(minutes=15)
        source = hass({
            "sensor.explicit": state("-20", "EUR/MWh", data=[
                {"start": start, "end": end, "price": -20}]),
            "sensor.epex": state("0.2", "EUR/kWh", data=[
                {"start_time": start, "end_time": end, "price_ct_per_kwh": 20}]),
            "sensor.nordpool_cents": state("20", "c/kWh", price_in_cents=True,
                raw_today=[{"start": start, "end": end, "value": 20}]),
        })
        for entity, expected in (("explicit", -0.02), ("epex", 0.2),
                                 ("nordpool_cents", 0.2)):
            slots, quality = intervals(source, f"sensor.{entity}", "price", NOW)
            self.assertEqual(quality, "OK", entity)
            self.assertAlmostEqual(slots[0].effective_price_per_kwh, expected)
        self.assertEqual(live_price(source, "sensor.nordpool_cents", NOW)[0].value, 0.2)

    def test_entsoe_timestamp_prices_do_not_fill_missing_slots(self):
        local = NOW.astimezone(ZoneInfo("Europe/Brussels"))
        midnight = local.replace(hour=0, minute=0, second=0).astimezone(timezone.utc)
        rows = [{"time": midnight + timedelta(minutes=15*i), "price": 0.12}
                for i in range(96)]
        rows.append({"time": midnight + timedelta(minutes=15*97), "price": -0.05})
        obj = hass({"sensor.entsoe": state("0.12", "EUR/kWh", prices=rows)})
        slots, quality = intervals(obj, "sensor.entsoe", "price", NOW)
        self.assertEqual(quality, "OK")
        self.assertEqual(len(slots), 97)
        self.assertEqual(slots[-1].start-slots[-2].end, timedelta(minutes=15))
        self.assertEqual(slots[-1].end-slots[-1].start, timedelta(minutes=15))
        self.assertEqual(slots[-1].basis, "variable_reference")
        obj.states.get("sensor.entsoe").attributes["prices"] = rows[-1:]
        self.assertEqual(intervals(obj, "sensor.entsoe", "price", NOW)[1],
                         "INTERVAL_RESOLUTION_UNVERIFIED")

    def test_native_spot_never_infers_currency_unit_or_rewrites_bad_intervals(self):
        row = {"start": NOW.isoformat(),
               "end": (NOW + timedelta(minutes=15)).isoformat(),
               "value": 0.1}
        sources = hass({
            "sensor.missing_unit": state("0.1", raw_today=[row]),
            "sensor.wrong_unit": state("0.1", unit="EUR", raw_today=[row]),
            "sensor.mismatch": state(
                "0.1", unit="EUR/kWh", currency="USD", raw_today=[row]
            ),
            "sensor.overlap": state(
                "0.1", unit="EUR/kWh", raw_today=[row, row]
            ),
            "sensor.stale": state(
                "0.1", unit="EUR/kWh", raw_today=[row],
                observed=NOW - timedelta(hours=25),
            ),
            "sensor.no_future": state(
                "0.1", unit="EUR/kWh", raw_today=[{
                    "start": (NOW - timedelta(hours=2)).isoformat(),
                    "end": (NOW - timedelta(hours=1)).isoformat(), "value": 0.1,
                }],
            ),
        })
        for entity in ("missing_unit", "wrong_unit", "mismatch"):
            self.assertEqual(
                intervals(sources, f"sensor.{entity}", "price", NOW)[1],
                "INTERVAL_CURRENCY_OR_UNIT_UNVERIFIED",
            )
        self.assertEqual(
            intervals(sources, "sensor.overlap", "price", NOW)[1],
            "INTERVAL_OVERLAP",
        )
        self.assertEqual(
            intervals(sources, "sensor.stale", "price", NOW)[1],
            "SOURCE_STALE",
        )
        self.assertEqual(
            intervals(sources, "sensor.no_future", "price", NOW)[1],
            "INTERVAL_SOURCE_EXPIRED",
        )

    def test_native_spot_dst_25_hour_day_has_no_phantom_local_time(self):
        from zoneinfo import ZoneInfo

        brussels = ZoneInfo("Europe/Brussels")
        beginning = datetime(2026, 10, 24, 22, tzinfo=timezone.utc)
        rows = [{
            "start": (beginning + timedelta(hours=i)).astimezone(brussels),
            "end": (beginning + timedelta(hours=i + 1)).astimezone(brussels),
            "value": 0.1 if i % 2 else -0.01,
        } for i in range(25)]
        at = beginning + timedelta(hours=7)
        source = hass({"sensor.native": state(
            "0.1", unit="EUR/kWh", observed=at,
            raw_today=rows,
        )})
        slots, quality = intervals(source, "sensor.native", "price", at)
        self.assertEqual(quality, "OK")
        self.assertEqual(len(slots), 25)
        self.assertEqual(slots[0].start.utcoffset(), timedelta(0))
        self.assertEqual(slots[-1].end, beginning + timedelta(hours=25))
        self.assertEqual(slots[0].basis, "spot")

    @staticmethod
    def _native_full_day(day, zone, *, quarter=False, rate=-0.04):
        local = datetime(day.year, day.month, day.day, tzinfo=zone)
        first = local.astimezone(timezone.utc)
        next_day = day + timedelta(days=1)
        end = datetime(next_day.year, next_day.month, next_day.day,
                       tzinfo=zone).astimezone(timezone.utc)
        minutes = 15 if quarter else 60
        assert int((end-first).total_seconds()) % (minutes*60) == 0
        count = int((end-first).total_seconds()) // (minutes*60)
        return [
            {"start": (first + timedelta(minutes=i*minutes))
                      .astimezone(zone).isoformat(),
             "all_in": rate if i%2 == 0 else 0.2}
            for i in range(count)
        ]

    def test_native_full_day_all_in_reference_requires_no_energy_bridge(self):
        """UC07/17: direct selected native provider supplies explicit full-day data."""
        zone = ZoneInfo("Europe/Brussels")
        local_today = NOW.astimezone(zone).date()
        today = self._native_full_day(local_today, zone)
        tomorrow = self._native_full_day(local_today+timedelta(days=1), zone)
        obj = hass({"sensor.native_price": state(
            "-0.04", "€/kWh", today=today, tomorrow=tomorrow,
            snapshot_stale=False,
        )})
        slots, quality = intervals(obj, "sensor.native_price", "price", NOW)
        self.assertEqual(quality, "OK")
        self.assertEqual(len(slots), 48)
        self.assertEqual(slots[0].currency, "EUR")
        self.assertEqual(slots[0].basis, "variable_reference")
        self.assertAlmostEqual(slots[0].effective_price_per_kwh, -0.04)
        self.assertEqual(slots[-1].end - slots[0].start, timedelta(hours=48))
        self.assertEqual(slots[0].end, slots[1].start)

    def test_native_full_day_rejects_partial_stale_and_wrong_currency(self):
        zone = ZoneInfo("Europe/Brussels")
        local_today = NOW.astimezone(zone).date()
        original = self._native_full_day(local_today, zone)
        bad_data = hass({
            "sensor.partial": state("0.1", "EUR/kWh", today=original[:-1]),
            "sensor.stale": state(
                "0.1", "EUR/kWh", today=original, snapshot_stale=True),
            "sensor.currency": state("0.1", "USD/kWh", today=original),
            "sensor.future": state("0.1", "EUR/kWh", today=self._native_full_day(
                local_today+timedelta(days=1), zone)),
            "sensor.invalid": state("unknown", "EUR/kWh", today=original),
            "sensor.naive": state("0.1", "EUR/kWh", today=[
                {"start": row["start"][:19], "all_in": row["all_in"]}
                for row in original]),
            "sensor.gap": state("0.1", "EUR/kWh", today=[
                *original[:10],
                {**original[10], "start": original[11]["start"]},
                *original[11:]]),
        })
        expected = {
            "partial": "INTERVAL_COVERAGE_INCOMPLETE",
            "stale": "INTERVAL_SOURCE_STALE",
            "currency": "INTERVAL_SEMANTICS_UNVERIFIED",
            "future": "INTERVAL_TIME_INVALID",
            "invalid": "SOURCE_UNAVAILABLE",
            "naive": "INTERVAL_PAYLOAD_INVALID",
            "gap": "INTERVAL_COVERAGE_INCOMPLETE",
        }
        for entity, reason in expected.items():
            with self.subTest(entity=entity):
                self.assertEqual(
                    intervals(bad_data, f"sensor.{entity}", "price", NOW)[1],
                    reason,
                )
        # A plain current price with no qualified future interval cannot
        # silently invent future Economy rates.
        no_future = hass({"sensor.only_now": state("0.1", "€/kWh")})
        self.assertEqual(intervals(
            no_future, "sensor.only_now", "price", NOW,
        )[1], "INTERVAL_SEMANTICS_UNVERIFIED")

    def test_native_reference_midnight_promotes_only_complete_dated_tomorrow(self):
        zone = ZoneInfo("Europe/Brussels")
        for local_at in (datetime(2026, 11, 30, 0, 0, 5, tzinfo=zone),
                         datetime(2026, 10, 25, 0, 0, 5, tzinfo=zone)):
            at = local_at.astimezone(timezone.utc)
            yesterday = self._native_full_day(local_at.date()-timedelta(days=1), zone)
            today = self._native_full_day(local_at.date(), zone)
            provider = state("0.2", "EUR/kWh", observed=at-timedelta(seconds=10),
                             today=yesterday, tomorrow=today, snapshot_stale=False)
            h = hass({"sensor.price": provider})
            details = {}
            slots, quality = intervals(h, "sensor.price", "price", at,
                                      coverage_details=details)
            self.assertEqual(quality, "OK")
            self.assertTrue(details["day_rollover"])
            self.assertEqual(len(slots), len(today))
            self.assertEqual(slots[0].start, at-timedelta(seconds=5))
            self.assertGreater(slots[-1].end, at)
            provider.attributes["tomorrow"] = today[:-1]
            self.assertNotEqual(intervals(h, "sensor.price", "price", at)[1], "OK")
            provider.attributes["tomorrow"] = today
            provider.attributes["snapshot_stale"] = True
            self.assertEqual(intervals(h, "sensor.price", "price", at)[1],
                             "INTERVAL_SOURCE_STALE")

    def test_native_reference_today_survives_invalid_dst_tomorrow(self):
        zone = ZoneInfo("Europe/Brussels")
        for when, count in ((datetime(2026, 3, 28, 12, tzinfo=zone), 23),
                            (datetime(2026, 10, 24, 12, tzinfo=zone), 25)):
            at = when.astimezone(timezone.utc)
            today = self._native_full_day(when.date(), zone)
            tomorrow = self._native_full_day(when.date()+timedelta(days=1), zone)
            provider = state("0.2", "EUR/kWh", observed=at,
                             today=today, tomorrow=tomorrow)
            h = hass({"sensor.price": provider})
            details = {}
            both, quality = intervals(h, "sensor.price", "price", at,
                                      coverage_details=details)
            self.assertEqual(quality, "OK")
            self.assertEqual(len(both), 24+count)
            self.assertEqual(details["tomorrow_quality"], "OK")
            provider.attributes["tomorrow"] = tomorrow[:-1]
            today_only, quality = intervals(h, "sensor.price", "price", at,
                                            coverage_details=details)
            self.assertEqual(quality, "OK")
            self.assertEqual(today_only, both[:24])
            self.assertEqual(details["tomorrow_quality"], "INTERVAL_COVERAGE_INCOMPLETE")

    def test_native_23_and_25_hour_all_in_days_use_real_utc_boundaries(self):
        zone = ZoneInfo("Europe/Brussels")
        for when, count, quarter_count in (
            (datetime(2026,3,29,12,tzinfo=zone), 23, 92),
            (datetime(2026,10,25,12,tzinfo=zone), 25, 100),
        ):
            at = when.astimezone(timezone.utc)
            for quarters, n in ((False,count),(True,quarter_count)):
                native = self._native_full_day(when.date(),zone,quarter=quarters)
                obj = hass({"sensor.dynamic": state(
                    "-0.04","EUR/kWh",observed=at,today=native,
                )})
                quotes, quality = intervals(obj,"sensor.dynamic","price",at)
                self.assertEqual(quality,"OK")
                self.assertEqual(len(quotes),n)
                self.assertEqual(quotes[-1].end - quotes[0].start,
                                 timedelta(hours=count))
                self.assertEqual(quotes[0].basis,"variable_reference")
                self.assertTrue(all(
                    first.end == second.start
                    for first,second in zip(quotes,quotes[1:])
                ))

    def test_binding_requires_fresh_authoritative_intervals(self):
        attrs = {
            "kind": "binding_power_envelope", "authority": "binding",
            "provider_id": "site-energy", "revision": "r17",
            "issued_at": NOW.isoformat(),
            "valid_until": (NOW + timedelta(hours=1)).isoformat(),
            "intervals": [{
                "start": NOW.isoformat(),
                "end": (NOW + timedelta(minutes=15)).isoformat(),
                "max_charging_kw": 0,
            }],
        }
        obj = hass({"sensor.binding": state("active", **attrs)})
        envelope, status = binding(obj, "sensor.binding", NOW)
        self.assertEqual(status, "OK")
        self.assertEqual(envelope.slots[0].max_charging_kw, 0)
        scoped = hass({"sensor.binding": state("active", **{
            **attrs, "controller_id": "home", "configuration_revision": "cfg-1",
        })})
        self.assertEqual(binding(scoped, "sensor.binding", NOW, controller_id="home",
                                 configuration_revision="cfg-1")[1], "OK")
        for kwargs in ({"controller_id": "other"}, {"configuration_revision": "cfg-2"}):
            self.assertEqual(binding(scoped, "sensor.binding", NOW, **kwargs),
                             (None, "ENVELOPE_SCOPE_MISMATCH"))
        self.assertIsNone(envelope.controller_id)
        self.assertIsNone(envelope.configuration_revision)
        bad = hass({"sensor.binding": state(
            "active", **{**attrs, "authority": "advisory"}
        )})
        self.assertIsNone(binding(bad, "sensor.binding", NOW)[0])
        self.assertIsNone(binding(obj, "sensor.binding", NOW + timedelta(hours=2))[0])
        # A malformed producer must produce an explicit unavailable envelope,
        # never raise out of refresh or interpret a boolean as electrical power.
        for invalid in (
            {"provider_id": None}, {"provider_id": 12}, {"provider_id": " "},
            {"revision": []}, {"revision": False}, {"revision": ""},
            *({"intervals": [{**attrs["intervals"][0], "max_charging_kw": value}]}
              for value in (True, False, None, "unknown", float("nan"), -1)),
        ):
            with self.subTest(invalid=invalid):
                source = hass({"sensor.binding": state("active", **{**attrs, **invalid})})
                self.assertEqual(binding(source, "sensor.binding", NOW),
                                 (None, "ENVELOPE_PAYLOAD_INVALID"))

    def test_price_without_currency_is_not_qualified(self):
        row = {
            "start": NOW.isoformat(),
            "end": (NOW + timedelta(minutes=15)).isoformat(),
            "value": -0.2,
        }
        obj = hass({"sensor.price": state(
            "ready", kind="effective_price_kwh",
            valid_until=(NOW + timedelta(hours=1)).isoformat(),
            intervals=[row],
        )})
        self.assertEqual(
            intervals(obj, "sensor.price", "price", NOW),
            ((), "INTERVAL_PAYLOAD_INVALID"),
        )

    def test_price_slot_cannot_outlive_source_validity(self):
        row = {
            "start": NOW.isoformat(),
            "end": (NOW + timedelta(hours=2)).isoformat(),
            "value": 0.12,
        }
        obj = hass({"sensor.price": state(
            "ready", kind="effective_price_kwh", currency="USD",
            valid_until=(NOW + timedelta(minutes=30)).isoformat(),
            intervals=[row],
        )})
        slots, reason = intervals(obj, "sensor.price", "price", NOW)
        self.assertEqual(slots, ())
        self.assertEqual(reason, "INTERVAL_EXCEEDS_VALIDITY")

    def test_overlapping_solar_and_expiry_rejected(self):
        row = {
            "start": NOW.isoformat(),
            "end": (NOW + timedelta(minutes=15)).isoformat(),
            "value": 2,
        }
        obj = hass({
            "sensor.solar": state(
                "ok", kind="solar_limit_kw",
                valid_until=(NOW + timedelta(hours=1)).isoformat(),
                intervals=[row, row],
            ),
        })
        self.assertEqual(intervals(obj, "sensor.solar", "solar", NOW)[1], "INTERVAL_OVERLAP")
        self.assertEqual(
            intervals(obj, "sensor.solar", "solar", NOW + timedelta(hours=2))[0],
            (),
        )


if __name__ == "__main__":
    unittest.main()
