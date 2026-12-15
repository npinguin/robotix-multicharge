"""Authenticated resident-readable HA WebSocket 48h charge plan query."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError

from .const import DOMAIN, NOMINAL_PHASE_COUNT, NOMINAL_PHASE_VOLTAGE_V
from .history import receipt_overlaps, session_financial_evidence
from .configuration import WEEKDAYS, forecast_tariff_source, charger_operating_grid, effective_configuration, saved_configuration, configuration_revision, asset_selection_options


def registered_owner_entity(registry, devices, entry_id, platform, kind, uid, field):
    """Resolve the exact logical device's registered and enabled native entity."""
    entity_id = registry.async_get_entity_id(
        platform, DOMAIN, f"{DOMAIN}:{kind}:{uid}:{field}"
    )
    row = registry.async_get(entity_id) if entity_id else None
    device = devices.async_get_device_by_identifier(
        (DOMAIN, f"{kind}/{uid}"), entry_id,
    )
    if (row is None or row.config_entry_id != entry_id or row.disabled_by
            or device is None or row.device_id != device.id):
        return None
    return entity_id


def _bound_charger_sources(configuration):
    return {value for row in configuration["chargers"]
            for key, value in row.items() if key.endswith("_entity")}


def charger_setup_projection(hass, registry, runtime, charger, *, already_bound=None):
    """Propose same-device native roles and expose effective current bounds.

    No guessed entity names, no writes, and no automatic electrical limit changes.
    """
    from homeassistant.helpers import entity_registry as er

    anchor = registry.async_get(charger.get("control_entity") or "")
    device_id = anchor.device_id if anchor is not None else None
    candidates = {}
    if device_id is not None:
        for entry in er.async_entries_for_device(registry, device_id, include_disabled_entities=False):
            state = hass.states.get(entry.entity_id)
            if state is None:
                continue
            domain = entry.entity_id.split(".", 1)[0]
            unit = state.attributes.get("unit_of_measurement")
            device_class = state.attributes.get("device_class")
            role = None
            if domain == "sensor":
                if device_class == "power" and unit in ("W", "kW"):
                    role = "power_entity"
                elif device_class == "energy" and unit in ("Wh", "kWh"):
                    role = "energy_entity"
                elif device_class == "current" and unit == "A":
                    role = "current_readback_entity"
            elif domain == "binary_sensor" and device_class == "plug":
                role = "connected_entity"
            elif domain == "number" and unit == "A" and charger["kind"] == "variable_current":
                role = "current_control_entity"
            if role:
                candidates.setdefault(role, []).append(entry.entity_id)
    if already_bound is None:
        already_bound = _bound_charger_sources(runtime.configuration)
    proposals = {
        field: ids[0] for field, ids in candidates.items()
        if not charger.get(field) and len(ids) == 1
        and ids[0] not in already_bound
    }
    effective = runtime.executor.effective_charger(charger)
    bounds = ("min_current_a", "max_current_a", "current_step_a")
    native = effective.get("_native_current")
    if proposals.get("current_control_entity"):
        native = runtime.executor.effective_charger({
            **charger, "current_control_entity": proposals["current_control_entity"],
        }).get("_native_current")
    grid = charger_operating_grid(effective)
    # Native Amp metadata is a live observation, not an implicit user override.
    # Topology defaults are editable proposals only; explicit Save declares wiring.
    if charger["kind"] == "variable_current":
        if effective.get("phase_count") is None:
            proposals["phase_count"] = NOMINAL_PHASE_COUNT
        if effective.get("voltage_v") is None:
            proposals["voltage_v"] = NOMINAL_PHASE_VOLTAGE_V
    return {
        "device_matched": device_id is not None,
        "candidates": {field: sorted(ids) for field, ids in candidates.items()},
        "proposed_missing": proposals,
        "configured_current": {field: charger.get(field) for field in bounds},
        "effective_current": {field: effective.get(field) for field in bounds},
        "native_current": {field: (native or {}).get(field) for field in bounds},
        # The setpoint intersection is not the final legal operating grid.
        # Publish the already calculated local power/circuit-constrained grid.
        "operating_current": dict(zip(bounds, grid[:3])) if grid else None,
        "operating_power_kw": ({"min": round(grid[0] * grid[3], 6),
                                "max": round(grid[1] * grid[3], 6),
                                "step": round(grid[2] * grid[3], 6)} if grid else None),
        "current_capability_reason": effective.get("_current_capability_reason"),
        "effective_electrical": {field: effective.get(field)
                                 for field in ("phase_count", "voltage_v", "phase_ids",
                                               "circuit_id", "circuit_limit_a", "fixed_current_a")},
        "missing_electrical": [
            field for field in ("phase_count", "voltage_v")
            if charger["kind"] == "variable_current" and effective.get(field) is None
        ],
    }


@websocket_api.websocket_command({
    vol.Required("type"): "robotix_multicharge/get_plan",
    vol.Optional("controller_id"): str,
    vol.Optional("start"): str,
    vol.Optional("end"): str,
    vol.Optional("day"): vol.In(("today", "tomorrow", "both")),
    vol.Optional("history_date"): str,
    vol.Optional("finance_start"): str,
    vol.Optional("finance_end"): str,
    vol.Optional("charger_id"): str,
    vol.Optional("asset_id"): str,
    vol.Optional("include_history", default=True): bool,
    vol.Optional("discover_charger"): {vol.Required("control_entity"): str,
                                      vol.Required("kind"): vol.In(("on_off", "variable_current"))},
})
@websocket_api.async_response
async def websocket_get_plan(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Only qualified read-only plan data. Never accept a charger command."""
    configured = list(hass.data.get(DOMAIN, {}).items())
    selected = next(
        (
            (entry_id, row) for entry_id, row in configured
            if msg.get("controller_id") in (None, row.configuration["controller"]["id"])
        ), None,
    )
    if selected is None:
        # A configured but unloaded/reloading controller is not an install
        # failure. The frontend may retain its last read-only snapshot.
        reason = ("NO_CONFIG_ENTRY" if not hass.config_entries.async_entries(DOMAIN)
                  else "CONTROLLER_UNAVAILABLE")
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, reason)
        return
    try:
        if "finance_start" in msg or "finance_end" in msg:
            if any(key in msg for key in ("day", "start", "end", "history_date",
                                          "charger_id", "asset_id", "discover_charger")):
                raise ValueError("finance period and plan/history scope are mutually exclusive")
            first = datetime.strptime(msg["finance_start"], "%Y-%m-%d").date()
            last = datetime.strptime(msg["finance_end"], "%Y-%m-%d").date()
            if first.isoformat() != msg["finance_start"] or last.isoformat() != msg["finance_end"]:
                raise ValueError("finance requires ISO civil dates")
            entry_id, runtime = selected
            result = await runtime.read_finance_period(first, last)
            entry = hass.config_entries.async_get_entry(entry_id)
            if (not runtime.active or hass.data.get(DOMAIN, {}).get(entry_id) is not runtime
                    or entry is None or effective_configuration(entry) != runtime.configuration):
                raise ValueError("configuration changed while reading finance; retry")
            connection.send_result(msg["id"], result)
            return
        if "history_date" in msg:
            if any(key in msg for key in ("day", "start", "end")):
                raise ValueError("history date and plan interval are mutually exclusive")
            local_tz = ZoneInfo(hass.config.time_zone)
            chosen = datetime.strptime(msg["history_date"], "%Y-%m-%d").date()
            today = datetime.now(local_tz).date()
            if chosen.isoformat() != msg["history_date"] or chosen > today:
                raise ValueError("history date must not be in the future")
            start = datetime.combine(chosen, time.min, local_tz)
            end = datetime.combine(chosen + timedelta(days=1), time.min, local_tz)
        elif "day" in msg:
            if "start" in msg or "end" in msg:
                raise ValueError("day and explicit interval are mutually exclusive")
            local_tz = ZoneInfo(hass.config.time_zone)
            chosen = datetime.now(local_tz).date() + timedelta(
                days=1 if msg["day"] == "tomorrow" else 0
            )
            start = datetime.combine(chosen, time.min, local_tz)
            end = datetime.combine(chosen + timedelta(days=2 if msg["day"] == "both" else 1), time.min, local_tz)
        elif "start" in msg and "end" in msg:
            start = datetime.fromisoformat(msg["start"].replace("Z", "+00:00"))
            end = datetime.fromisoformat(msg["end"].replace("Z", "+00:00"))
        else:
            raise ValueError("day or start/end required")
        entry_id, runtime = selected
        history_identity = runtime._current_session_cost_identity()
        binding_snapshot = runtime._plan_binding
        result = deepcopy(runtime.read_plan(
            start, end,
            charger_id=msg.get("charger_id"), asset_id=msg.get("asset_id"),
        ))
        from homeassistant.helpers import entity_registry as er
        registry = er.async_get(hass)
        cfg = result["configuration"]
        already_bound = _bound_charger_sources(cfg)
        setup_snapshot = {
            row["id"]: charger_setup_projection(
                hass, registry, runtime, row, already_bound=already_bound,
            ) for row in cfg["chargers"]
        }
        recent = runtime.executor.completed_sessions(
            limit=200, charger_id=msg.get("charger_id"), asset_id=msg.get("asset_id"),
        )
        entry = hass.config_entries.async_get_entry(entry_id)
        result["configuration_managed_by_yaml"] = bool(
            entry is not None and entry.data.get("source") in ("yaml", "json")
        )
        result["configuration_managed_by_json"] = bool(
            entry is not None and entry.data.get("source") == "json"
        )
        # Exact native Registry entity IDs: no guessed entity_id in the card.
        from homeassistant.helpers import device_registry as dr
        devices = dr.async_get(hass)

        def native_entity(platform, kind, uid, field):
            return registered_owner_entity(
                registry, devices, entry_id, platform, kind, uid, field,
            )
        def native_select(kind, uid, field):
            return native_entity("select", kind, uid, field)
        # Use the same configuration snapshot as the response, even if an
        # asynchronous Recorder query overlapped a settings update.
        cfg = result["configuration"]
        admin = getattr(getattr(connection, "user", None), "is_admin", False)
        result["charger_setup"] = {}
        for row in cfg["chargers"]:
            projection = setup_snapshot[row["id"]]
            if not admin:
                projection.pop("candidates", None)
                projection.pop("proposed_missing", None)
            result["charger_setup"][row["id"]] = projection
        if "discover_charger" in msg:
            if not admin:
                connection.send_error(msg["id"], websocket_api.ERR_UNAUTHORIZED, "Admin required")
                return
            # Only an explicitly selected native switch may anchor discovery.
            draft = msg["discover_charger"]
            if not draft["control_entity"].startswith("switch."):
                raise ValueError("native switch required")
            result["charger_setup_draft"] = charger_setup_projection(
                hass, registry, runtime, draft, already_bound=already_bound,
            )
        result["asset_selection_options"] = asset_selection_options(cfg["assets"])
        result["preference_entities"] = {
            "controller": {
                field: native_select("controller", cfg["controller"]["id"], field)
                for field in ("plan_label_mode", "plan_color_by",
                              "show_indicative_forecast", "mode",
                              "solar_source_kind", "grid_power_direction")
            } | {
                "name": native_entity("text", "controller",
                                      cfg["controller"]["id"], "name"),
                **{
                    field: native_entity("text", "controller",
                                         cfg["controller"]["id"], field)
                    for field in ("price_entity", "solar_entity",
                                  "site_power_entity", "binding_entity",
                                  "solar_power_entity", "home_power_entity",
                                  "grid_power_entity", "solar_surplus_entity",
                                  "current_price_entity", "export_price_entity")
                },
            } | {
                field: native_entity("number", "controller",
                                     cfg["controller"]["id"], field)
                for field in ("max_parallel", "max_power_kw", "power_adjustment_interval_minutes")
            },
            "assets": {
                row["id"]: {
                    "name": native_entity("text", "asset", row["id"], "name"),
                    "soc_entity": native_entity("text", "asset", row["id"], "soc_entity"),
                    "price_currency": native_entity(
                        "text", "asset", row["id"], "price_currency"),
                    **{
                        f"charging_window_{day}": native_entity(
                            "text", "asset", row["id"], f"charging_window_{day}")
                        for day in WEEKDAYS
                    },
                    **{
                        field: native_select("asset", row["id"], field)
                        for field in ("resident_access", "plan_color", "ready_by_repeat", "continuous_charging", "maintain_soc_until_ready_by",
                                      "opportunistic_kind", "kind",
                                      *(f"ready_day_{day}" for day in WEEKDAYS))
                    },
                    **{
                        field: native_entity("number", "asset", row["id"], field)
                        for field in ("target_soc", "requested_kwh",
                                      "requested_duration_minutes", "requested_budget_amount",
                                      "minimum_soc_pct", "maximum_price_per_kwh",
                                      "low_price_trigger_per_kwh", "low_soc_trigger_pct",
                                      "opportunistic_level_pct", "priority",
                                      "max_charge_kw", "capacity_kwh",
                                      "charge_efficiency")
                    },
                    **{
                        field: native_entity("datetime", "asset", row["id"], field)
                        for field in ("ready_by", "expected_connection_at",
                                      "expires_at", "earliest_start_at")
                    },
                }
                for row in cfg["assets"]
            },
            "chargers": {
                row["id"]: {
                    "name": native_entity("text", "charger", row["id"], "name"),
                    **{
                        field: native_select("charger", row["id"], field)
                        for field in ("resident_access", "plan_color", "asset", "control_owner")
                    },
                    **{
                        field: native_entity("number", "charger", row["id"], field)
                        for field in ("min_charging_power_kw",
                                      "max_charging_power_kw",
                                      "set_charging_power_kw")
                    },
                    **{
                        field: native_entity("button", "charger", row["id"], field)
                        for field in ("confirm_connection", "start", "manual_stop",
                                      "auto", "stop", "pause", "resume")
                    },
                }
                for row in cfg["chargers"]
            },
        }

        snapshot_at = datetime.now(timezone.utc)
        result["snapshot_at"] = snapshot_at.isoformat()
        soc_previews = _soc_preview_snapshot(runtime, result)
        day_partition = None
        if msg.get("include_history", True):
            history_result = await _read_interval_history(
                runtime, result, start, end, snapshot_at,
                charger_id=msg.get("charger_id"), asset_id=msg.get("asset_id"),
                day_partition="history_date" in msg,
            )
            actual, quality, estimates, observed_sessions, session_metrics = history_result[:5]
            if "history_date" in msg:
                day_partition = history_result[5]
        else:
            actual, quality, estimates, observed_sessions, session_metrics = [], "NOT_REQUESTED", {}, [], {}
        entry = hass.config_entries.async_get_entry(entry_id)
        if (runtime.configuration != cfg or not runtime.active
                or hass.data.get(DOMAIN, {}).get(entry_id) is not runtime
                or entry is None or effective_configuration(entry) != cfg):
            connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT,
                                  "Configuration changed while reading plan; refresh")
            return
        if history_identity != runtime._current_session_cost_identity():
            connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT,
                                  "History changed while reading plan; refresh")
            return
        if (any(value is None for value in soc_previews.values())
                or soc_previews != _soc_preview_snapshot(runtime, result)):
            connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT,
                                  "Session SoC evidence changed while reading plan; refresh")
            return
        if binding_snapshot is not None:
            result["binding_receipt"] = runtime.binding_receipt(snapshot=binding_snapshot)
        controls = resident_control_projection(hass, entry, runtime, getattr(connection, "user", None))
        result["resident_controls"] = {
            group: {uid: sorted(fields) for uid, fields in rows.items()}
            for group, rows in controls.items()
        }
        if admin and entry.options.get("pending_configuration") is not None:
            desired = saved_configuration(entry)
            result["saved_configuration"] = desired
            result["saved_configuration_revision"] = configuration_revision(desired)
        # A Recorder-based *indicative* variable component belongs in the
        # read-only view only. Never mutate persisted session receipts or
        # convert a power integration into an authoritative billed cost.
        for receipt in result["completed_sessions"]:
            if receipt.get("cost") is None:
                receipt.update(estimates.get((
                    receipt["charger_id"], receipt["started_at"],
                    receipt["ended_at"],
                ), {}))
        for receipt in result["completed_sessions"]:
            receipt.update(session_metrics.get((receipt["charger_id"], receipt["started_at"], receipt["ended_at"]), {}))
        for uid, receipt in result["active_sessions"].items():
            receipt.update(session_metrics.get((uid, receipt["started_at"], None), {}))
        result["observed_sessions"] = observed_sessions
        result["recent_completed_sessions"] = [
            {**receipt, **session_metrics.get((receipt["charger_id"], receipt["started_at"], receipt["ended_at"]), {}),
             **estimates.get((receipt["charger_id"], receipt["started_at"], receipt["ended_at"]), {})}
            for receipt in recent
        ]
        if "history_date" in msg:
            portions = day_partition.pop("session_portions") if day_partition else {}
            result["day_finance"] = day_partition
            def attach_portion(receipt):
                portion = portions.get((receipt["charger_id"], receipt["started_at"], receipt.get("ended_at")))
                if portion is not None:
                    receipt["day_contribution"] = portion["physical"]
                    receipt["asset_day_contribution"] = portion["asset"]
            # Full native receipt interval and qualified pricing denominator;
            # date selects overlap, never prorates a crossing session.
            for receipt in result["completed_sessions"]:
                receipt["financial"] = session_financial_evidence(receipt, "last")
                attach_portion(receipt)
            for uid, receipt in result["active_sessions"].items():
                receipt["charger_id"] = uid
                receipt["financial"] = session_financial_evidence(receipt, "active")
                attach_portion(receipt)
            for receipt in observed_sessions:
                receipt["financial"] = session_financial_evidence(
                    receipt, "active" if receipt.get("ongoing") else "last", True,
                )
                attach_portion(receipt)
        result["actual_slots"] = actual
        result["actual_history_quality"] = quality

    except (ValueError, TypeError, OverflowError, KeyError):
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT,
                              "Invalid plan scope, filter or interval")
        return
    connection.send_result(msg["id"], result)


async def _read_interval_history(
    runtime, result, start, end, snapshot_at, *,
    charger_id=None, asset_id=None, day_partition=False, include_valuations=True,
    include_retired_chargers=False,
):
    """One bounded Recorder and receipt projection for both native consumers."""
    history_end = min(end.astimezone(timezone.utc), snapshot_at)
    history_start = min(start.astimezone(timezone.utc), history_end-timedelta(hours=48))
    receipts = runtime.executor.completed_sessions(
        start=history_start, end=history_end, charger_id=charger_id,
    )
    return await runtime.read_history(
        result["configuration"], start, end,
        charger_id=charger_id, asset_id=asset_id, session_receipts=receipts,
        price_slots=deepcopy(runtime.price_slots), include_valuations=include_valuations,
        power_bindings=deepcopy(runtime.power_bindings),
        energy_bindings=deepcopy(runtime.energy_bindings),
        tariff_bindings=deepcopy(runtime.tariff_bindings),
        include_observed_sessions=True, active_sessions=result["active_sessions"],
        tariff_entity=forecast_tariff_source(result["configuration"]["controller"]),
        as_of=snapshot_at, include_retired_chargers=day_partition or include_retired_chargers,
        include_quarters=not day_partition, include_session_partition=day_partition,
    )


TECHNICAL_PLAN_SCHEMA = vol.Schema({
    vol.Optional("controller_id"): str,
    vol.Required("start"): str,
    vol.Required("end"): str,
    vol.Optional("charger_id"): str,
    vol.Optional("asset_id"): str,
    vol.Optional("include_history", default=True): bool,
})


def _soc_preview_snapshot(runtime, result):
    """Use exact current owner evidence across an awaited history read."""
    at = datetime.now(timezone.utc)
    return {
        uid: runtime.session_soc_evidence(uid, meta["asset_id"], at)
        for uid, meta in result.get("forecast_assumptions", {}).items()
        if "soc_estimate_valid_until" in meta
    }


async def async_get_technical_plan(hass: HomeAssistant, call: ServiceCall) -> dict:
    """Response-only native HA action; never schedules or issues a command.

    Reuse the existing canonical interval/receipt query. No private consumer
    schema, UI discovery, settings authoring, second Store or timeline sensor.
    """
    data = call.data
    matches = [
        (entry_id, runtime)
        for entry_id, runtime in hass.data.get(DOMAIN, {}).items()
        if runtime.active and data.get("controller_id") in (
            None, runtime.configuration["controller"]["id"]
        )
    ]
    if len(matches) != 1:
        raise ServiceValidationError("Exactly one loaded matching controller is required")
    entry_id, runtime = matches[0]
    try:
        start = datetime.fromisoformat(data["start"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(data["end"].replace("Z", "+00:00"))
        history_identity = runtime._current_session_cost_identity()
        binding_snapshot = runtime._plan_binding
        result = deepcopy(runtime.read_plan(
            start, end, charger_id=data.get("charger_id"), asset_id=data.get("asset_id"),
            technical=True,
        ))
        snapshot_at = datetime.now(timezone.utc)
        soc_estimate = runtime.session_soc_evidence(
            data.get("charger_id"), data.get("asset_id"), snapshot_at)
        soc_previews = _soc_preview_snapshot(runtime, result)
        if not data.get("include_history", True):
            actual, quality, observed, metrics = [], "NOT_REQUESTED", [], {}
        elif start >= snapshot_at:
            # A future-only technical query has no overlapping actual interval.
            # Do not fetch unrelated past sessions merely to discard them.
            actual, quality, observed, metrics = [], "FUTURE_ONLY", [], {}
        else:
            history = await _read_interval_history(
                runtime, result, start, end, snapshot_at,
                charger_id=data.get("charger_id"), asset_id=data.get("asset_id"),
                include_valuations=False, include_retired_chargers=True,
            )
            actual, quality, _, observed, metrics = history[:5]
        entry = hass.config_entries.async_get_entry(entry_id)
        if (not runtime.active or hass.data.get(DOMAIN, {}).get(entry_id) is not runtime
                or entry is None or effective_configuration(entry) != result["configuration"]):
            raise ServiceValidationError("Configuration changed while reading plan; retry")
        if history_identity != runtime._current_session_cost_identity():
            raise ServiceValidationError("History changed while reading plan; retry")
        if (any(value is None for value in soc_previews.values())
                or soc_previews != _soc_preview_snapshot(runtime, result)):
            raise ServiceValidationError("Session SoC evidence changed while reading plan; retry")
        if binding_snapshot is not None:
            result["binding_receipt"] = runtime.binding_receipt(snapshot=binding_snapshot)
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        raise ServiceValidationError("Invalid plan scope, filter or interval") from exc

    # Preserve producer-owned times/attribution. Do not expose resident settings,
    # command admission capabilities or monetary aggregates in the technical API.
    response = {key: result[key] for key in (
        "schema_major", "controller_id", "configuration_revision", "revision",
        "history_revision", "generated_at", "valid_until", "timezone",
        "start", "end", "status", "coverage", "strategy_by_charger", "reasons",
        "slots", "forecast_slots", "forecast_status", "forecast_assumptions",
        "forecast_reasons", "goal_assessments", "shortfall_kwh", "quality", "binding_receipt",
    )}
    response.update(snapshot_at=snapshot_at.isoformat(), actual_slots=actual,
                    actual_history_quality=quality, observed_sessions=[
                        row for row in observed if receipt_overlaps(row, start, end)
                    ])
    active = {}
    for uid, receipt in result["active_sessions"].items():
        if data.get("charger_id") not in (None, uid):
            continue
        if data.get("asset_id") not in (None, receipt.get("asset_id")):
            continue
        if datetime.fromisoformat(receipt["started_at"]) >= end or snapshot_at <= start:
            continue
        active[uid] = {**receipt, **metrics.get((uid, receipt["started_at"], None), {})}
    response["active_sessions"] = active
    # Current-session advice is never historical and is vehicle-scoped.
    # An awaited history read must not return a superseded estimate.
    current_estimate = runtime.session_soc_evidence(
        data.get("charger_id"), data.get("asset_id"), datetime.now(timezone.utc))
    response["session_soc_estimate"] = (
        soc_estimate if soc_estimate == current_estimate else None)
    response["completed_sessions"] = [
        {**receipt, **metrics.get((receipt["charger_id"], receipt["started_at"],
                                  receipt["ended_at"]), {})}
        for receipt in result["completed_sessions"]
    ]
    return response


def resident_control_projection(hass, entry, runtime, user):
    """One current native ACL projection for the dashboard and domain consumers."""
    result = {"assets": {}, "chargers": {}}
    cfg = runtime.configuration
    if (user is None or not getattr(user, "is_active", False) or user.is_admin
            or not runtime.active or effective_configuration(entry) != cfg
            or saved_configuration(entry) != cfg):
        return result
    from homeassistant.helpers import entity_registry as er, device_registry as dr
    from .command_query import RESIDENT_ASSET_FIELDS
    registry, devices = er.async_get(hass), dr.async_get(hass)
    asset_fields = {field: "number" for field in ("target_soc", "requested_kwh",
                    "requested_duration_minutes", "requested_budget_amount")}
    asset_fields.update({field: "datetime" for field in
                         ("ready_by", "earliest_start_at", "expected_connection_at")})
    asset_fields["ready_by_repeat"] = "select"
    asset_fields.update({"ready_day_"+day: "select" for day in WEEKDAYS})
    asset_fields.update({"charging_window_"+day: "text" for day in WEEKDAYS})
    charger_fields = {field: "button" for field in ("start", "manual_stop", "auto", "pause", "resume")}
    for group, kind, fields in (("chargers", "charger", charger_fields),
                                ("assets", "asset", asset_fields)):
        for row in cfg[group]:
            if row.get("resident_access") != "ha_permissions":
                continue
            allowed = {}
            for field, platform in fields.items():
                if kind == "asset" and field not in RESIDENT_ASSET_FIELDS and not field.startswith(("ready_day_", "charging_window_")):
                    continue
                entity = registered_owner_entity(registry, devices, entry.entry_id, platform, kind, row["id"], field)
                if entity and user.permissions.check_entity(entity, "control"):
                    allowed[field] = entity
            if allowed:
                result[group][row["id"]] = allowed
    return result


async def async_get_resident_controls(hass, call):
    """Response-only, authenticated caller; no plan/history or membership data."""
    actor = getattr(call.context, "user_id", None)
    user = await hass.auth.async_get_user(actor) if actor else None
    if user is None or not getattr(user, "is_active", False):
        from homeassistant.exceptions import Unauthorized
        raise Unauthorized(context=call.context)
    rows = list(hass.data.get(DOMAIN, {}).items())
    if len(rows) != 1:
        raise ServiceValidationError("Exactly one configured Controller required")
    entry_id, runtime = rows[0]
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or not runtime.active or effective_configuration(entry) != runtime.configuration:
        raise ServiceValidationError("Current controller unavailable")
    return {"schema_major": 1, "controller_id": runtime.configuration["controller"]["id"],
            "configuration_revision": configuration_revision(runtime.configuration),
            "controls": resident_control_projection(hass, entry, runtime, user)}


def register_plan_query(hass: HomeAssistant) -> None:
    """Register once at integration bootstrap, independent of config entries."""
    websocket_api.async_register_command(hass, websocket_get_plan)

    async def get_plan(call: ServiceCall) -> dict:
        return await async_get_technical_plan(hass, call)

    hass.services.async_register(
        DOMAIN, "get_plan", get_plan, schema=TECHNICAL_PLAN_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )

    async def get_resident_controls(call: ServiceCall) -> dict:
        return await async_get_resident_controls(hass, call)

    hass.services.async_register(DOMAIN, "get_resident_controls", get_resident_controls,
        schema=vol.Schema({}), supports_response=SupportsResponse.ONLY)

