"""Native source-neutral logical HA entities for charging status and evidence.

All measurements originate from explicitly selected source devices. We do not
copy their identities, reparent devices or assert physical command ownership.
"""

from __future__ import annotations

from datetime import datetime, timezone
from copy import deepcopy

from .source_evidence import number
from .configuration import has_finite_goal

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfPower, PERCENTAGE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers import entity_registry as er

from .const import (DOMAIN, DEFAULT_ASSET_PRIORITY, DEFAULT_CONTINUOUS_CHARGING,
                    DEFAULT_MAINTAIN_SOC_UNTIL_READY_BY,
                    DEFAULT_OPPORTUNISTIC_KIND)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    runtime = hass.data[DOMAIN][entry.entry_id]
    started = runtime.platform_setup_started("sensor")
    cfg = runtime.configuration
    entities = [_LogicalReadinessSensor("controller", cfg["controller"], runtime)]
    entities.extend(
        _LogicalReadinessSensor("asset", row, runtime) for row in cfg["assets"]
    )
    entities.extend(
        _LogicalReadinessSensor("charger", row, runtime) for row in cfg["chargers"]
    )
    # One read-only owner configuration projection per HA logical device.
    # Native Settings and the reviewed JSON editor remain the only writers.
    entities.extend(
        _OwnerConfigurationSensor(kind, row, runtime)
        for kind, rows in (
            ("controller", [cfg["controller"]]),
            ("asset", cfg["assets"]),
            ("charger", cfg["chargers"]),
        )
        for row in rows
    )
    entities.append(_PlanStatusSensor(cfg["controller"], runtime))
    for field in ("mode", "configuration_revision", "connected_chargers",
                  "charging_chargers", "action_health", "last_action",
                  "last_settings_action"):
        entities.append(_ControllerLiveSensor(cfg["controller"], runtime, field))
    entities.append(
        _LogicalEvidenceSensor("controller", cfg["controller"], runtime, "power")
    )
    for asset in cfg["assets"]:
        entities.append(_LogicalEvidenceSensor("asset", asset, runtime, "power"))
        entities.append(_AssetIntentSensor(asset, runtime))
    for charger in cfg["chargers"]:
        entities.append(_LogicalEvidenceSensor("charger", charger, runtime, "power"))
        entities.append(_LogicalEvidenceSensor("charger", charger, runtime, "connected"))
        entities.append(_CommandStatusSensor(charger, runtime))
        entities.append(_ChargerAssignmentSensor(charger, runtime))
        if charger.get("kind") == "variable_current":
            entities.append(_ChargerCurrentSensor(charger, runtime, "setpoint"))
            entities.append(_ChargerCurrentSensor(charger, runtime, "actual"))
    # The shared import price is projected on the existing three owner devices.
    # It is a read-only rate, not a claim of actual charging cost.
    for kind, rows in (
        ("controller", [cfg["controller"]]),
        ("asset", cfg["assets"]),
        ("charger", cfg["chargers"]),
    ):
        entities.extend(_CurrentImportPriceSensor(kind, row, runtime) for row in rows)
        entities.extend(_PlannedCostSensor(kind, row, runtime) for row in rows)
        for row in rows:
            entities.append(_SessionCostSensor(kind, row, runtime, "active"))
            if kind != "controller":
                entities.append(_SessionCostSensor(kind, row, runtime, "last"))
            for period in ("today", "month", "year"):
                entities.append(_PeriodCostSensor(kind, row, runtime, period))
                entities.append(_PeriodCostSensor(kind, row, runtime, period, average=True))
    # Localized native sensor titles and states, without altering unique IDs
    # or the stable machine values consumed by existing HA automations.
    names = {
        **{f"charging_cost_{period}": f"charging_cost_{period}" for period in ("today", "month", "year")},
        **{f"average_charging_price_{period}": f"average_charging_price_{period}" for period in ("today", "month", "year")},
        "active_session_cost":"active_session_cost","last_session_cost":"last_session_cost","planned_charging_cost":"planned_charging_cost","current_import_price":"current_import_price","readiness":"readiness","plan_status":"plan_status","power":"actual_power","soc":"battery_level","connected":"connection","session_energy":"session_energy","command_status":"command_status","last_session_energy":"last_session_energy","mode":"charging_mode","configuration_revision":"settings_revision","connected_chargers":"connected_chargers","charging_chargers":"charging_chargers","action_health":"action_health","last_action":"last_physical_action","last_settings_action":"last_settings_action","selected_vehicle":"selected_vehicle","intent":"charging_intention","confirmed_current":"confirmed_current_setpoint","actual_current":"actual_current"}
    def add_entities(rows):
        for entity in rows:
            key = names.get(entity.unique_id.rsplit(":", 1)[-1])
            if key is not None:
                entity._attr_translation_key = key
                # HA Entity._name_internal prioritizes even explicit None over
                # translation_key. Use the existing native translations.
                del entity._attr_name
        if rows:
            async_add_entities(rows)

    add_entities(entities)

    # A meter binding can change without reloading HA platforms or stopping
    # another Charger. Register on first binding, keep existing IDs/history.
    registry = er.async_get(hass)
    registered = set()
    battery_registered = set()
    meter_bindings = None
    battery_bindings = None
    measured_owners = {row["charger_id"] for row in runtime.executor.completed_sessions()
                       if row.get("actual_energy_kwh") is not None}

    @callback
    def reconcile_session_energy_entities():
        nonlocal meter_bindings
        chargers = runtime.configuration["chargers"]
        bindings = tuple((row["id"], row.get("energy_entity")) for row in chargers)
        if bindings == meter_bindings:
            return
        meter_bindings = bindings
        added = []
        for charger in chargers:
            uid = charger["id"]
            if uid in registered:
                continue
            existing = any(registry.async_get_entity_id(
                "sensor", DOMAIN, f"{DOMAIN}:charger:{uid}:{metric}"
            ) for metric in ("session_energy", "last_session_energy"))
            if not (charger.get("energy_entity") or existing or uid in measured_owners):
                continue
            registered.add(uid)
            added.extend((_LogicalSessionEnergySensor(charger, runtime),
                          _LastSessionEnergySensor(charger, runtime)))
        add_entities(added)

    @callback
    def reconcile_battery_entities():
        nonlocal battery_bindings
        assets = runtime.configuration["assets"]
        bindings = tuple((row["id"], row.get("soc_entity"), row.get("target_soc"))
                         for row in assets)
        if bindings == battery_bindings:
            return
        battery_bindings = bindings
        added = []
        for asset in assets:
            uid = asset["id"]
            if uid in battery_registered:
                continue
            existing = registry.async_get_entity_id(
                "sensor", DOMAIN, f"{DOMAIN}:asset:{uid}:soc")
            if not (asset.get("soc_entity") or asset.get("target_soc") is not None or existing):
                continue
            battery_registered.add(uid)
            added.append(_LogicalEvidenceSensor("asset", asset, runtime, "soc"))
        add_entities(added)

    reconcile_session_energy_entities()
    reconcile_battery_entities()
    runtime.set_unsubscribe(runtime.subscribe(reconcile_session_energy_entities))
    runtime.set_unsubscribe(runtime.subscribe(reconcile_battery_entities))
    runtime._record_performance("setup_sensor_submit", started)


class _NativeMultiChargeSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, kind: str, data: dict, runtime) -> None:
        self.kind = kind
        self.data = data
        self.runtime = runtime
        self._unsubscribe = None
        self._attr_device_info = {
            "identifiers": {(DOMAIN, f"{kind}/{data['id']}")},
            "name": data["name"],
            "manufacturer": "Robotix",
            "model": {
                "controller": "ChargeController",
                "charger": "Charger",
                "asset": "ChargeableAsset",
            }[kind],
        }

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self._unsubscribe = self.runtime.subscribe(self._refresh)
        self._refresh()

    @callback
    def _refresh(self):
        self._update_value()
        self.async_write_ha_state()

    async def async_will_remove_from_hass(self):
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None
        await super().async_will_remove_from_hass()

    def _update_value(self):
        raise NotImplementedError


class _CurrentImportPriceSensor(_NativeMultiChargeSensor):
    """Read-only shared import rate, never a session valuation."""

    def __init__(self, kind, data, runtime):
        super().__init__(kind, data, runtime)
        self._attr_name = "Current import price"
        self._attr_unique_id = f"{DOMAIN}:{kind}:{data['id']}:current_import_price"
        if kind != "controller":
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
            self._attr_entity_registry_enabled_default = False
        self._update_value()

    def _update_value(self):
        sources = self.runtime.observations.get("sources", {})
        price = sources.get("current_price", {})
        currency = price.get("currency")
        self._attr_native_value = price.get("value") if price.get("quality") == "ok" and currency else None
        self._attr_native_unit_of_measurement = f"{currency}/kWh" if currency else None
        self._attr_extra_state_attributes = {
            "quality": price.get("quality", "unknown"),
            "basis": price.get("basis"),
            "currency": currency,
            "reason": price.get("reason"),
            "source_entity_id": (
                self.runtime.configuration["controller"].get("current_price_entity")
                if price.get("basis") == "current_only"
                else sources.get("tariff_source")
            ),
            "shared_site_import_rate": True,
        }


class _PlannedCostSensor(_NativeMultiChargeSensor):
    """Qualified proposal, never actual billed or budget-admission cost."""

    _attr_device_class = SensorDeviceClass.MONETARY

    def __init__(self, kind, data, runtime):
        super().__init__(kind, data, runtime)
        self._attr_name = "Planned charging cost"
        self._attr_unique_id = f"{DOMAIN}:{kind}:{data['id']}:planned_charging_cost"
        self._update_value()

    def _update_value(self):
        owner = "site" if self.kind == "controller" else self.data["id"]
        projection = self.runtime.planned_costs.get(self.kind, {}).get(owner, {})
        self._attr_native_value = projection.get("cost")
        self._attr_native_unit_of_measurement = projection.get("currency")
        self._attr_extra_state_attributes = {
            **projection, "quality": projection.get("quality", "no_planned_energy"),
            "valuation": "proposal_not_actual",
        }


class _SessionCostSensor(_NativeMultiChargeSensor):
    """Read-only current/last cost with basis and measured coverage."""

    _attr_device_class = SensorDeviceClass.MONETARY

    def __init__(self, kind, data, runtime, phase):
        super().__init__(kind, data, runtime)
        self.phase = phase
        self._attr_name = "Active session cost" if phase == "active" else "Last session cost"
        self._attr_unique_id = f"{DOMAIN}:{kind}:{data['id']}:{phase}_session_cost"
        self._update_value()

    def _update_value(self):
        owner = "site" if self.kind == "controller" else self.data["id"]
        projection = self.runtime.session_costs.get(self.kind, {}).get(owner, {}).get(self.phase, {})
        self._attr_native_value = projection.get("cost")
        self._attr_native_unit_of_measurement = projection.get("currency")
        self._attr_extra_state_attributes = {
            **projection, "quality": projection.get("quality", "unknown"),
        }


class _PeriodCostSensor(_NativeMultiChargeSensor):
    """Native monetary/weighted-rate projections; incomplete total is unknown."""

    def __init__(self, kind, data, runtime, period, *, average=False):
        super().__init__(kind, data, runtime)
        self.period = period
        self.average = average
        self._attr_name = ("Average charging price " if average else "Charging cost ") + period
        metric = "average_charging_price" if average else "charging_cost"
        self._attr_unique_id = f"{DOMAIN}:{kind}:{data['id']}:{metric}_{period}"
        if not average:
            self._attr_device_class = SensorDeviceClass.MONETARY
        self._update_value()

    def _update_value(self):
        owner = "site" if self.kind == "controller" else self.data["id"]
        projection = self.runtime.period_costs.get(self.kind, {}).get(owner, {}).get(self.period, {})
        currency = projection.get("currency")
        self._attr_native_value = projection.get("average_price_per_kwh" if self.average else "cost")
        self._attr_native_unit_of_measurement = f"{currency}/kWh" if self.average and currency else currency
        self._attr_extra_state_attributes = {
            **projection, "quality": projection.get("quality", "history_pending"),
            "valuation": "observed_variable_energy_reference",
        }


class _OwnerConfigurationSensor(_NativeMultiChargeSensor):
    """Show all configured fields on the correct native HA Device.

    One read-only revisioned projection, not another configuration database:
    options/import own the actual values and a charger retains its hardware
    provider and sole physical command owner.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, kind: str, data: dict, runtime) -> None:
        super().__init__(kind, data, runtime)
        self._attr_name = "Configuration revision"
        self._attr_unique_id = f"{DOMAIN}:{kind}:{data['id']}:configuration"
        self._revision = None
        self._update_value()

    def _update_value(self, revision=None):
        config = self.runtime.configuration
        rows = ([config["controller"]] if self.kind == "controller"
                else config["assets"] if self.kind == "asset"
                else config["chargers"])
        row = next((item for item in rows if item["id"] == self.data["id"]), None)
        self._revision = revision if revision is not None else self.runtime.projected_configuration_revision()
        self._attr_native_value = self._revision if row is not None else None
        self._attr_extra_state_attributes = {
            "logical_owner": self.kind,
            "read_only_projection": True,
            **(deepcopy(row) if row is not None else {}),
        }

    @callback
    def _refresh(self):
        # Telemetry changes do not re-record an unchanged configuration.
        revision = self.runtime.projected_configuration_revision()
        if self._revision != revision:
            self._update_value(revision)
            self.async_write_ha_state()


class _LogicalReadinessSensor(_NativeMultiChargeSensor):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, kind: str, data: dict, runtime) -> None:
        super().__init__(kind, data, runtime)
        self._attr_name = "Readiness"
        self._attr_unique_id = f"{DOMAIN}:{kind}:{data['id']}:readiness"
        self._update_value()

    def _update_value(self):
        # All native listeners share the existing synchronous live projection.
        outcomes = self.runtime.live_state()["command_outcomes"]
        projection = {}
        if self.kind == "controller":
            active = any(cap["start_allowed"] or cap["stop_allowed"]
                         for cap in self.runtime.projected_capabilities().values())
            status = "manual_controls_available" if active else "not_commissioned"
            operational = any(row.get("status") == "confirmed" for row in outcomes.values())
        elif self.kind == "charger":
            projection = self.runtime.charger_states().get(self.data["id"], {})
            status = projection.get("charging_state", "unknown")
            operational = status == "ready"
        else:
            obs = self.runtime.observations.get("assets", {}).get(self.data["id"], {})
            soc = obs.get("soc")
            asset = next((a for a in self.runtime.configuration["assets"] if a["id"] == self.data["id"]), {})
            status = (
                "source_observed" if soc is not None and soc.quality == "ok"
                else "demand_configured" if has_finite_goal(asset)
                else "needs_input"
            )
            operational = False
        self._attr_native_value = status
        assessment = self.runtime.assessment
        self._attr_extra_state_attributes = {
            "logical_id": self.data["id"],
            "concept": self._attr_device_info["model"],
            "operational": operational,
            "planning_status": (
                assessment.plan.status if assessment is not None else "unavailable"
            ),
            "command_outcome": (dict(outcomes[self.data["id"]])
                                if self.data["id"] in outcomes else None),
            **projection,
        }


class _PlanStatusSensor(_NativeMultiChargeSensor):
    """Ordinary Controller plan state, visible with its physical status."""

    def __init__(self, controller: dict, runtime) -> None:
        super().__init__("controller", controller, runtime)
        self._attr_name = "Plan status"
        self._attr_unique_id = f"{DOMAIN}:controller:{controller['id']}:plan_status"
        self._update_value()

    def _update_value(self):
        summary = self.runtime.summary(include_details=False)
        self._attr_native_value = summary["status"]
        self._attr_extra_state_attributes = {
            "mode": self.runtime.configuration["controller"]["mode"],
            "revision": summary.get("revision"),
            "reason_by_charger": summary.get("reason_by_charger", {}),
            "coverage_by_charger": summary.get("coverage_by_charger", {}),
            "strategy_by_charger": summary.get("strategy_by_charger", {}),
            "planned_kwh_by_charger": summary.get("planned_kwh_by_charger", {}),
            "forecast_status": summary.get("forecast_status", "not_available"),
            "indicative_kwh_by_charger": summary.get("forecast_kwh_by_charger", {}),
            "indicative_reasons": summary.get("forecast_reasons", {}),
            "forecast_is_reservation": False,
            "forecast_can_execute": False,
            "read_only": True,
            "physical_actuation_authorized": summary.get(
                "physical_actuation_authorized", False
            ),
            "command_outcomes": summary.get("command_outcomes", {}),
        }


class _LogicalEvidenceSensor(_NativeMultiChargeSensor):
    """Quality-gated live value. Missing/stale is unknown, never measured zero."""

    # Native sources own observation history. These live freshness fields
    # must not create unique Recorder attribute payloads for each sample.
    # Keep measured values, quality, source identity and attribution recorded.
    _unrecorded_attributes = frozenset({"observed_at", "session_source_observed_at"})

    def __init__(self, kind: str, data: dict, runtime, property_name: str) -> None:
        super().__init__(kind, data, runtime)
        self.property_name = property_name
        names = {"power": "Actual power", "soc": "Battery level",
                 "connected": "Connection"}
        self._attr_name = names[property_name]
        self._attr_unique_id = (
            f"{DOMAIN}:{kind}:{data['id']}:{property_name}"
        )
        if property_name == "connected":
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
            self._attr_entity_registry_enabled_default = False
        if property_name == "power":
            self._attr_device_class = SensorDeviceClass.POWER
            self._attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif property_name == "soc":
            self._attr_device_class = SensorDeviceClass.BATTERY
            self._attr_native_unit_of_measurement = PERCENTAGE
            self._attr_state_class = SensorStateClass.MEASUREMENT
        self._update_value()

    def _update_value(self):
        source_name = None
        observation = None
        if self.kind == "controller":
            # Only report a site total when every configured Charger is
            # independently measured with qualified fresh power.
            live = self.runtime.live_state()
            if live["configured_chargers"] and live["power_quality"] == "ok":
                self._attr_native_value = live["actual_power_kw"]
                self._attr_extra_state_attributes = {
                    "quality": "ok", "coverage": "all_configured_chargers"
                }
                return
            self._attr_native_value = None
            self._attr_extra_state_attributes = {
                "quality": "unknown", "coverage": "incomplete"
            }
            return
        if self.kind == "asset":
            observation = self.runtime.observations.get("assets", {}).get(
                self.data["id"], {}
            ).get("effective_power_kw" if self.property_name == "power" else "soc")
            if self.property_name == "power":
                charger = next(
                    (c for c in self.runtime.configuration["chargers"]
                     if c.get("asset") == self.data["id"]), None
                )
                source_name = charger.get("power_entity") if charger else None
            else:
                current = next((row for row in self.runtime.configuration["assets"]
                                if row["id"] == self.data["id"]), {})
                source_name = current.get("soc_entity")
        elif self.kind == "charger":
            current = next((row for row in self.runtime.configuration["chargers"]
                            if row["id"] == self.data["id"]), {})
            readings = self.runtime.observations.get("chargers", {}).get(
                self.data["id"], {}
            )
            observation = readings.get(
                "connected" if self.property_name == "connected" else "power_kw"
            )
            source_name = current.get(
                "connected_entity" if self.property_name == "connected"
                else "power_entity"
            )

        self._attr_native_value = None
        if observation is not None and observation.quality == "ok":
            if self.property_name == "connected":
                self._attr_native_value = (
                    "connected" if observation.value else "disconnected"
                )
            else:
                self._attr_native_value = observation.value
        self._attr_extra_state_attributes = {
            "quality": observation.quality if observation else "unknown",
            "reason": observation.reason if observation else "SOURCE_NOT_SELECTED",
            "observed_at": (
                observation.observed_at.isoformat()
                if observation is not None and observation.observed_at else None
            ),
            "source_entity_id": source_name,
            **({
                "measurement_point": "charger_input",
                "attribution": (
                    "confirmed_active_session" if self.kind == "asset"
                    and observation is not None and observation.quality == "ok"
                    else "unconfirmed" if self.kind == "asset"
                    else "physical_charger_source"
                ),
            } if self.property_name == "power" else {}),
        }

        if self.kind == "charger" and self.property_name == "connected":
            # Do not infer physical charging or vehicle identity from a
            # separate provider's session flag. This is diagnostic evidence.
            session = readings.get("session")
            self._attr_extra_state_attributes.update({
                "session_source_entity_id": current.get("session_entity"),
                "session_source_state": (
                    session.value if session and session.quality == "ok" else None
                ),
                "session_source_quality": (
                    session.quality if session else "unknown"
                ),
                "session_source_observed_at": (
                    session.observed_at.isoformat()
                    if session and session.observed_at else None
                ),
            })


class _LogicalSessionEnergySensor(_NativeMultiChargeSensor):
    """Recorder-backed actual kWh for a confirmed active physical charge session.

    This is NOT a lifetime meter duplicate. No active qualified session means
    unavailable, not zero. HA Recorder owns the historic observations.
    """
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = "kWh"
    # A session snapshot is not a cumulative meter or statistics series.
    _attr_state_class = None

    def __init__(self, charger: dict, runtime) -> None:
        super().__init__("charger", charger, runtime)
        self._attr_name = "Session energy"
        self._attr_unique_id = f"{DOMAIN}:charger:{charger['id']}:session_energy"
        self._update_value()

    def _update_value(self):
        session = self.runtime.executor.session_snapshot(charger_id=self.data["id"]).get(self.data["id"])
        self._attr_native_value = (
            session["actual_energy_kwh"]
            if session is not None else None
        )
        self._attr_extra_state_attributes = {
            "quality": "measured" if (
                session is not None and session["actual_energy_kwh"] is not None
            ) else "unknown",
            "reason": "NO_ACTIVE_SESSION" if session is None else ("METER_UNAVAILABLE" if session["actual_energy_kwh"] is None else "OK"),
            "asset_id": session["asset_id"] if session else None,
            "started_at": session["started_at"] if session else None,
            "finance_window": self.runtime.executor.finance_window(self.data["id"], datetime.now(timezone.utc)),
            "meter_source": next((row.get("energy_entity")
                                  for row in self.runtime.configuration["chargers"]
                                  if row["id"] == self.data["id"]), None),
        }



class _CommandStatusSensor(_NativeMultiChargeSensor):
    """Logical outcome, never an optimistic reflection of a service call."""
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, charger: dict, runtime) -> None:
        super().__init__("charger", charger, runtime)
        self._attr_name = "Command status"
        self._attr_unique_id = f"{DOMAIN}:charger:{charger['id']}:command_status"
        self._update_value()

    def _update_value(self):
        result = self.runtime.live_state()["command_outcomes"].get(self.data["id"])
        self._attr_native_value = result.get("status") if result else "not_requested"
        self._attr_extra_state_attributes = {
            "reason": result.get("reason") if result else None,
            "request_id": result.get("request_id") if result else None,
            "physical_readback_at": result.get("readback_at") if result else None,
            **{key: result.get(key) if result else None for key in (
                "controller_id", "charger_id", "configuration_revision", "action", "outcome_at",
                 "ha_context_id")},
        }


class _LastSessionEnergySensor(_NativeMultiChargeSensor):
    """Latest persistently measured session, separate from active meter reading."""
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = "kWh"
    # A session snapshot is not a cumulative meter or statistics series.
    _attr_state_class = None

    def __init__(self, charger: dict, runtime) -> None:
        super().__init__("charger", charger, runtime)
        self._attr_name = "Last session energy"
        self._attr_unique_id = f"{DOMAIN}:charger:{charger['id']}:last_session_energy"
        self._update_value()

    def _update_value(self):
        rows = self.runtime.executor.completed_sessions(limit=1, charger_id=self.data["id"])
        last = rows[-1] if rows else None
        self._attr_native_value = last["actual_energy_kwh"] if last else None
        self._attr_extra_state_attributes = {
            "quality": last["energy_quality"] if last else "not_applicable",
            "reason": "NO_PREVIOUS_SESSION" if last is None else ("METER_UNAVAILABLE" if last["actual_energy_kwh"] is None else "OK"),
            "asset_id": last["asset_id"] if last else None,
            "ended_at": last["ended_at"] if last else None,
            "finance_window": deepcopy(last.get("finance_window")) if last else None,
            "cost": last["cost"] if last else None,
            "currency": last["currency"] if last else None,
            "cost_quality": last["cost_quality"] if last else "unknown",
        }



class _ControllerLiveSensor(_NativeMultiChargeSensor):
    """Controller-level HA status, sourced from the same live native evidence."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, controller: dict, runtime, field: str) -> None:
        super().__init__("controller", controller, runtime)
        self.field = field
        if field == "mode":
            # The native Select is the ordinary owner-facing mode entity.
            self._attr_entity_registry_enabled_default = False
        if field in ("connected_chargers", "charging_chargers"):
            self._attr_entity_category = None
        self._attr_name = {
            "mode": "Charging mode",
            "configuration_revision": "Settings revision",
            "connected_chargers": "Connected chargers",
            "charging_chargers": "Charging chargers",
            "action_health": "Action health",
            "last_action": "Last physical action",
            "last_settings_action": "Last settings action",
        }[field]
        self._attr_unique_id = f"{DOMAIN}:controller:{controller['id']}:{field}"
        self._update_value()

    def _update_value(self):
        live = self.runtime.live_state()
        if self.field == "connected_chargers":
            quality = live["connection_quality"]
        elif self.field == "charging_chargers":
            quality = live["power_quality"]
        elif self.field in ("mode", "configuration_revision"):
            quality = "configured"
        elif self.field == "last_settings_action":
            quality = ("observed" if live["settings_action"] is not None
                       else "not_requested")
        elif self.field == "action_health" and live["action_health"] in (
            "hold", "unconfirmed"
        ):
            quality = "unconfirmed"
        else:
            quality = "observed" if live["last_action"] is not None else "not_requested"
        self._attr_extra_state_attributes = {"quality": quality}
        if self.field in ("connected_chargers", "charging_chargers"):
            connection = self.field == "connected_chargers"
            self._attr_extra_state_attributes.update({
                "observed_count": live["observed_connected_chargers" if connection
                                       else "observed_charging_chargers"],
                "observed_chargers": live["observed_connection_chargers" if connection
                                          else "observed_power_chargers"],
                "configured_chargers": live["configured_chargers"],
            })
        if self.field == "last_settings_action":
            setting = live["settings_action"]
            self._attr_native_value = setting["action"] if setting else "none"
            self._attr_extra_state_attributes.update({
                "scope": setting.get("scope") if setting else None,
                "target_id": setting.get("target_id") if setting else None,
                "fields": setting.get("fields") if setting else None,
                "status": setting.get("status") if setting else None,
                "requested_at": setting.get("requested_at") if setting else None,
                "expected_revision": setting.get("expected_revision") if setting else None,
                "observed_revision": setting.get("observed_revision") if setting else None,
            })
        elif self.field == "last_action":
            action = live["last_action"]
            self._attr_native_value = action["action"] if action else "none"
            self._attr_extra_state_attributes.update({
                "charger_id": action.get("charger_id") if action else None,
                "status": action.get("status") if action else None,
                "reason": action.get("reason") if action else None,
                "requested_at": action.get("requested_at") if action else None,
                "readback_at": action.get("readback_at") if action else None,
                "request_id": action.get("request_id") if action else None,
                "measured_power_kw": action.get("measured_power_kw") if action else None,
            })
        else:
            self._attr_native_value = (
                live[self.field].lower().replace(" ", "_")
                if self.field == "mode" else live[self.field]
            )
        if self.field == "configuration_revision":
            ctl = self.runtime.configuration["controller"]
            self._attr_extra_state_attributes.update({
                "mode": ctl.get("mode"),
                "max_parallel": ctl.get("max_parallel"),
                "site_max_power_kw": ctl.get("max_power_kw"),
                "phase_limits_a": ctl.get("phase_limits_a"),
                "source": "native_config_entry",
                "assignments": {
                    c["id"]: c.get("asset")
                    for c in self.runtime.configuration["chargers"]
                },
                "asset_intentions": {
                    asset["id"]: {
                        "requested_kwh": asset.get("requested_kwh"),
                        "duration_minutes": asset.get("requested_duration_minutes"),
                        "target_soc": asset.get("target_soc"),
                        "ready_by": asset.get("ready_by"),
                        "priority": asset.get("priority", DEFAULT_ASSET_PRIORITY),
                    }
                    for asset in self.runtime.configuration["assets"]
                },
            })
        if self.field == "action_health":
            self._attr_extra_state_attributes.update({
                "confirmed_count": sum(
                    r.get("status") == "confirmed"
                    for r in live["command_outcomes"].values()
                ),
                "pending_count": sum(
                    r.get("status") == "requested"
                    for r in live["command_outcomes"].values()
                ),
                "unconfirmed_count": sum(
                    r.get("status") == "execution_unknown"
                    for r in live["command_outcomes"].values()
                ),
                "last_charger_id": (
                    live["last_action"]["charger_id"]
                    if live["last_action"] is not None else None
                ),
                "by_charger": {
                    uid: {
                        "action": outcome.get("action"),
                        "status": outcome.get("status"),
                        "reason": outcome.get("reason"),
                        "requested_at": outcome.get("requested_at"),
                        "readback_at": outcome.get("readback_at"),
                    }
                    for uid, outcome in live["command_outcomes"].items()
                },
                "confirmed_current_a_by_charger": {
                    uid: session.get("target_current_a")
                    for uid, session in self.runtime.executor.session_snapshot().items()
                    if session.get("target_current_a") is not None
                },
            })


class _ChargerAssignmentSensor(_NativeMultiChargeSensor):
    """Authoritative saved assignment; NEVER implies an identified plugged car."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, charger: dict, runtime) -> None:
        super().__init__("charger", charger, runtime)
        self._attr_name = "Selected vehicle"
        self._attr_unique_id = f"{DOMAIN}:charger:{charger['id']}:selected_vehicle"
        self._update_value()

    def _update_value(self):
        current = next(
            (c for c in self.runtime.configuration["chargers"]
             if c["id"] == self.data["id"]), self.data
        )
        self._attr_native_value = current.get("asset") or "none"
        connected = self.runtime.observations.get("chargers", {}).get(
            self.data["id"], {}
        ).get("connected")
        self._attr_extra_state_attributes = {
            "association": "saved_preference_not_vehicle_proof",
            "connection": (
                "connected" if connected.value is True else "disconnected"
                if connected.value is False else "unknown"
            ) if connected is not None and connected.quality == "ok" else "unknown",
            "connection_quality": connected.quality if connected else "unknown",
        }


class _AssetIntentSensor(_NativeMultiChargeSensor):
    """Asset-owned charging needs, unchanged when a physical Charger is reselected."""

    # These validity-limited proposals are live consumer inputs, not measured
    # energy, accepted grants or historical user intent. Keep the compact goal
    # outcome and all configured intent attributes in Recorder.
    _unrecorded_attributes = frozenset({"plan_evidence", "finance_forecast"})

    def __init__(self, asset: dict, runtime) -> None:
        super().__init__("asset", asset, runtime)
        self._attr_name = "Charging intention"
        self._attr_unique_id = f"{DOMAIN}:asset:{asset['id']}:intent"
        self._update_value()

    def _update_value(self):
        current = next(
            (a for a in self.runtime.configuration["assets"]
             if a["id"] == self.data["id"]), self.data
        )
        assigned = next(
            (c["id"] for c in self.runtime.configuration["chargers"]
             if c.get("asset") == current["id"]), None
        )
        if current.get("requested_kwh") is not None:
            status = "energy"
        elif current.get("requested_duration_minutes") is not None:
            status = "duration"
        elif current.get("requested_budget_amount") is not None:
            status = "budget"
        elif current.get("target_soc") is not None:
            status = "target_soc"
        else:
            status = "unconfigured"
        self._attr_native_value = status
        at = datetime.now(timezone.utc)
        forecast = self.runtime.current_forecast_intervals(assigned, current["id"], at)
        goal_evidence = ({key: value for key, value in forecast.items() if key != "intervals"}
                         if forecast is not None else
                         self.runtime.current_goal_evidence(assigned, current["id"], at))
        self._attr_extra_state_attributes = {
            "selected_charger_id": assigned,
            "requested_kwh": current.get("requested_kwh"),
            "requested_duration_minutes": current.get("requested_duration_minutes"),
            "requested_budget_amount": current.get("requested_budget_amount"),
            "requested_budget_currency": current.get("requested_budget_currency"),
            "ready_by_repeat": current.get("ready_by_repeat", "none"),
            "ready_by_weekdays": current.get("ready_by_weekdays"),
            "charging_windows": current.get("charging_windows"),
            "continuous_charging": current.get("continuous_charging", DEFAULT_CONTINUOUS_CHARGING),
            "maintain_soc_until_ready_by": current.get("maintain_soc_until_ready_by", DEFAULT_MAINTAIN_SOC_UNTIL_READY_BY),
            "minimum_soc_pct": current.get("minimum_soc_pct"),
            "maximum_price_per_kwh": current.get("maximum_price_per_kwh"),
            "price_currency": current.get("price_currency"),
            "low_price_trigger_per_kwh": current.get("low_price_trigger_per_kwh"),
            "low_soc_trigger_pct": current.get("low_soc_trigger_pct"),
            "opportunistic_kind": current.get("opportunistic_kind", DEFAULT_OPPORTUNISTIC_KIND),
            "opportunistic_level_pct": current.get("opportunistic_level_pct"),
            "earliest_start_at": current.get("earliest_start_at"),
            "target_soc": current.get("target_soc"),
            "ready_by": current.get("ready_by"),
            "priority": current.get("priority", DEFAULT_ASSET_PRIORITY),
            "temporary": current.get("temporary", False),
            "expires_at": current.get("expires_at"),
            "connection_verified": False,  # saved assignment is not plug identity
            # Native attributes stay small; the full display timeline is
            # available through the existing read-only plan WebSocket.
            "plan_evidence": goal_evidence,
            "finance_forecast": forecast,
            "goal_assessment": {
                key: value for key, value in self.runtime.goal_assessments.get(assigned, {}).items()
                if key != "timeline_windows"
            } or None,
        }


class _ChargerCurrentSensor(_NativeMultiChargeSensor):
    """Separate native HA numeric setpoint and source-confirmed actual current."""

    _attr_native_unit_of_measurement = "A"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, charger: dict, runtime, metric: str) -> None:
        super().__init__("charger", charger, runtime)
        if metric not in ("setpoint", "actual"):
            raise ValueError("unsupported charger current metric")
        self.metric = metric
        # A confirmed control setpoint is not a measured physical observation.
        self._attr_state_class = (
            SensorStateClass.MEASUREMENT if metric == "actual" else None
        )
        self._attr_name = (
            "Confirmed current setpoint" if metric == "setpoint"
            else "Actual current"
        )
        self._attr_unique_id = (
            f"{DOMAIN}:charger:{charger['id']}:"
            f"{'confirmed_current' if metric == 'setpoint' else 'actual_current'}"
        )
        self._update_value()

    def _update_value(self):
        session = self.runtime.executor.session_snapshot(charger_id=self.data["id"]).get(self.data["id"])
        setpoint = session.get("target_current_a") if session else None
        current = next((row for row in self.runtime.configuration["chargers"]
                        if row["id"] == self.data["id"]), {})
        source_id = current.get("current_readback_entity")
        actual = number(
            self.runtime.hass, source_id, "current", datetime.now(timezone.utc)
        )
        self._attr_native_value = (
            setpoint if self.metric == "setpoint"
            else actual.value if actual.quality == "ok" else None
        )
        self._attr_extra_state_attributes = {
            "reason": ("NO_ACTIVE_SESSION" if self.metric == "setpoint" and session is None else actual.reason if self.metric == "actual" else "OK"),
            "confirmed_setpoint_a": setpoint,
            "physical_current_a": actual.value if actual.quality == "ok" else None,
            "readback_quality": actual.quality,
            "readback_at": actual.observed_at.isoformat()
            if actual.observed_at is not None else None,
            "source_entity_id": source_id,
            "session_confirmed": session is not None,
            "metric": self.metric,
        }
