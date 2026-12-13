"""Home Assistant native diagnostics for a closing iteration on real charging hardware.

Download through Settings > Devices & services > Robotix MultiCharge > Diagnostics.
No new recorder, event bus or log store; source evidence and existing session
receipts remain authoritative. Export deliberately pseudonymizes local names,
HA entity IDs and logical asset identifiers; only explicit user export leaves HA.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from re import fullmatch

from .configuration import (charger_is_active, charger_operating_grid,
                            configuration_revision, saved_configuration)
from .source_evidence import number
from .const import DOMAIN, DEFAULT_POWER_ADJUSTMENT_INTERVAL_MINUTES, NOMINAL_PHASE_COUNT, NOMINAL_PHASE_VOLTAGE_V


def _alias(value):
    if value is None:
        return None
    return "ref-" + sha256(str(value).encode("utf-8")).hexdigest()[:12]


def _evidence(item, when):
    if item is None:
        return {"value": None, "quality": "unknown", "reason": "NOT_OBSERVED",
                "observed_at": None, "age_seconds": None}
    at = item.observed_at
    return {"value": item.value, "quality": item.quality, "reason": item.reason,
            "observed_at": at.isoformat() if at is not None else None,
            "age_seconds": round((when-at).total_seconds(), 3) if at is not None else None}


def _by_id(rows):
    return {_alias(key): value for key, value in rows.items()}


def _action(row):
    return {
        key: (_alias(value) if key in ("charger_id", "asset_id", "request_id",
                                      "meter_entity", "target_id") else value)
        for key, value in row.items()
        if key not in ("name", "title")
    }


def _finance_evidence(runtime):
    """Bounded projection of the exact existing owner totals; no Recorder read."""
    fields = ("start", "end", "quality", "coverage_reasons", "monitoring_lifecycle",
              "confirmed_session_coverage", "days_available",
              "days_expected", "days_partial", "days_with_observations",
              "days_with_full_observations", "expected_seconds", "observed_seconds",
              "observed_energy_kwh", "covered_energy_kwh", "unpriced_energy_kwh",
              "unattributed_energy_kwh", "cost", "covered_cost", "basis", "currency")
    return {kind: {_alias(uid): {period: {field: row[field] for field in fields if field in row}
                               for period, row in periods.items()
                               if period in ("today", "month", "year")}
                   for uid, periods in owners.items()}
            for kind, owners in runtime.period_costs.items()}


def _meter_metadata(hass, entity):
    state = hass.states.get(entity) if entity else None
    attrs = getattr(state, "attributes", {})
    # Whitelist only standard metadata values, never arbitrary attributes.
    allowed = {"unit_of_measurement": ("Wh", "kWh", "MWh"),
               "device_class": ("energy",),
               "state_class": ("total", "total_increasing", "measurement")}
    return {key: attrs[key] if attrs.get(key) in values else None
            for key, values in allowed.items()}


def _native_source_reports(hass, configuration):
    """Report actual HA timestamps, never renew evidence or expose raw names."""
    selected = {
        value for owner in (configuration["controller"], *configuration["chargers"],
                            *configuration["assets"])
        for field, value in owner.items()
        if field.endswith("_entity") and isinstance(value, str) and value
    }

    def stamp(state, field):
        value = getattr(state, field, None)
        return (value.astimezone(timezone.utc).isoformat()
                if isinstance(value, datetime) and value.utcoffset() is not None
                else None)

    reports = {}

    def record(entity):
        state = hass.states.get(entity)
        raw = getattr(state, "state", None)
        attrs = getattr(state, "attributes", {}) or {}
        origin = attrs.get("source_entity_id")
        # A template-declared origin is only a diagnostic hint, not proof.
        if (not isinstance(origin, str) or origin == entity
                or not origin.startswith(("sensor.", "binary_sensor.", "input_boolean.",
                                          "switch.", "number."))):
            origin = None
        reports[_alias(entity)] = {
            "state_status": ("missing" if state is None else "unavailable"
                             if raw == "unavailable" else "unknown"
                             if raw in (None, "", "unknown") else "reported"),
            "last_changed": stamp(state, "last_changed"),
            "last_updated": stamp(state, "last_updated"),
            "last_reported": stamp(state, "last_reported"),
            "declared_origin": _alias(origin),
        }
        return origin

    origins = {origin for entity in sorted(selected) if (origin := record(entity))}
    for entity in sorted(origins - selected):
        record(entity)
    return reports


def build_diagnostics(runtime, entry, captured_at=None):
    """Structured, bounded facts for user-initiated incident export.

    Preserve negative/error evidence and unknown vs measured zero. No raw site,
    vehicle names or entity IDs; no copied HA state attributes or credentials.
    """
    when = captured_at or datetime.now(timezone.utc)
    cfg = runtime.configuration
    planning = runtime.assessment
    forecast = runtime.forecast_assessment
    obs = runtime.observations
    effective = {row["id"]: runtime.executor.effective_charger(row) for row in cfg["chargers"]}
    grids = {uid: charger_operating_grid(row) for uid, row in effective.items()}
    executor = runtime.executor
    timings = runtime.performance_snapshot()
    live = runtime.live_state()
    settings_action = runtime.settings_action_snapshot()
    pending = getattr(entry, "options", {}).get("pending_configuration") is not None
    saved_revision = (configuration_revision(saved_configuration(entry))
                      if pending else live["configuration_revision"])
    sessions = executor.session_snapshot()
    checkpoint_holds = {
        session.get("asset_id") or f"charger:{uid}"
        for uid, session in sessions.items()
    } | {
        row["session"].get("asset_id") or f"charger:{uid}"
        for uid, row in executor._interrupted_sessions.items()
    }
    return {
        "schema_major": 1,
        "captured_at": when.astimezone(timezone.utc).isoformat(),
        "integration": {
            "domain": DOMAIN,
            "entry_source": getattr(entry, "source", None),
            "config_entry_schema_version": getattr(entry, "version", None),
            "active": runtime.active,
            "configuration_revision": live["configuration_revision"],
            "saved_configuration_revision": saved_revision,
            "config_entry_created_at": (entry.created_at.isoformat()
                                        if isinstance(getattr(entry, "created_at", None), datetime)
                                        else None),
            "configuration_pending": pending,
            "file_source_verified": runtime.file_source_verified,
        },
        "controller": {
            "id": _alias(cfg["controller"]["id"]),
            "mode": cfg["controller"]["mode"],
            "max_parallel": cfg["controller"]["max_parallel"],
            "power_adjustment_interval_minutes": cfg["controller"].get("power_adjustment_interval_minutes", DEFAULT_POWER_ADJUSTMENT_INTERVAL_MINUTES),
            "pending_cost_archive_days": len(runtime._archive_pending),
            "pending_cost_archive_unreadable": runtime._archive_unreadable is not None,
            "max_power_kw": cfg["controller"].get("max_power_kw"),
            "phase_limits_a": cfg["controller"].get("phase_limits_a"),
            "bindings": {
                field: _alias(value) for field, value in cfg["controller"].items()
                if field.endswith("_entity")
            },
        },
        "chargers": [{
            "id": _alias(item["id"]),
            "kind": item["kind"],
            "rated_power_kw": item["rated_power_kw"],
            "voltage_v": item.get("voltage_v"),
            "effective_electrical": {
                key: effective[item["id"]].get(key)
                for key in ("phase_count", "voltage_v")
            },
            "nominal_setup_proposal": ({key: value for key, value in (
                ("phase_count", NOMINAL_PHASE_COUNT), ("voltage_v", NOMINAL_PHASE_VOLTAGE_V),
            ) if effective[item["id"]].get(key) is None} if item["kind"] == "variable_current" else {}),
            "current_capability_reason": effective[item["id"]].get("_current_capability_reason"),
            "electrical_basis": {
                key: ("configured" if item.get(key) is not None
                      else "phase_ids" if key == "phase_count" and item.get("phase_ids")
                      else "unknown")
                for key in ("phase_count", "voltage_v")
            },
            "configured_current": {key: item.get(key) for key in ("min_current_a", "max_current_a", "current_step_a")},
            "effective_current": {key: effective[item["id"]].get(key) for key in ("min_current_a", "max_current_a", "current_step_a")},
            "native_current": effective[item["id"]].get("_native_current"),
            "operating_power_kw": ({"min": round(grids[item["id"]][0] * grids[item["id"]][3], 6),
                                    "max": round(grids[item["id"]][1] * grids[item["id"]][3], 6),
                                    "step": round(grids[item["id"]][2] * grids[item["id"]][3], 6)}
                                   if grids[item["id"]] else None),
            "min_charging_power_kw": item.get("min_charging_power_kw"),
            "max_charging_power_kw": item.get("max_charging_power_kw"),
            "phase_count": item.get("phase_count"),
            "phase_ids": item.get("phase_ids"),
            "circuit_limit_a": item.get("circuit_limit_a"),
            "control_owner": item.get("control_owner", "external"),
            "physical_commissioned": charger_is_active(item),
            "assigned_asset": _alias(item.get("asset")),
            "dedicated_asset": _alias(item.get("dedicated_asset_id")),
            "bindings": {
                field: _alias(value) for field, value in item.items()
                if field.endswith("_entity")
            },
        } for item in cfg["chargers"]],
        "assets": [{
            "id": _alias(item["id"]),
            "kind": item.get("kind"),
            "temporary": bool(item.get("temporary")),
            "has_soc_binding": bool(item.get("soc_entity")),
            "has_soc_target": item.get("target_soc") is not None,
            "has_budget_request": item.get("requested_budget_amount") is not None,
            "has_energy_request": item.get("requested_kwh") is not None,
            "has_duration_request": item.get("requested_duration_minutes") is not None,
            "has_deadline": bool(item.get("ready_by") or item.get("ready_by_weekdays")),
            "has_capacity": item.get("capacity_kwh") is not None,
            "has_efficiency": item.get("charge_efficiency") is not None,
            "deadline_repeat": item.get("ready_by_repeat", "none"),
        } for item in cfg["assets"]],
        "observations": {
            "native_source_reports": _native_source_reports(runtime.hass, cfg),
            "sources": {
                key: _alias(value) if key == "tariff_source" else value
                for key, value in obs.get("sources", {}).items()
            },
            "chargers": {
                _alias(uid): {
                    **{key: _evidence(readings.get(key), when)
                       for key in ("connected", "power_kw", "session")},
                    "energy_meter": _evidence(number(
                        runtime.hass, effective[uid].get("energy_entity"), "energy", when), when),
                    "energy_meter_metadata": _meter_metadata(
                        runtime.hass, effective[uid].get("energy_entity")),
                }
                for uid, readings in obs.get("chargers", {}).items() if uid in effective
            },
            "assets": {
                _alias(uid): {
                    "soc": _evidence(readings.get("soc"), when),
                    "effective_power_kw": _evidence(readings.get("effective_power_kw"), when),
                    "power_charger": _alias(readings.get("power_charger_id")),
                } for uid, readings in obs.get("assets", {}).items()
            },
        },
        "planning": {
            "status": planning.plan.status if planning else "unavailable",
            "revision": planning.plan.revision if planning else None,
            "generated_at": (
                planning.plan.generated_at.isoformat() if planning else None
            ),
            "forecast_status": forecast.plan.status if forecast else "not_available",
            "excluded": _by_id(runtime.excluded),
            "forecast_excluded": _by_id(runtime.forecast_excluded),
            "forecast_reasons": _by_id(forecast.reasons) if forecast else {},
            "forecast_coverage": _by_id(forecast.coverage) if forecast else {},
            "forecast_shortfall_kwh": _by_id(forecast.shortfall_kwh) if forecast else {},
            "goal_assessments": {
                _alias(uid): {**goal, "asset_id": _alias(goal["asset_id"])}
                for uid, goal in runtime.goal_assessments.items()
            },
            "reasons": _by_id(planning.reasons) if planning else {},
            "coverage": _by_id(planning.coverage) if planning else {},
            "shortfall_kwh": _by_id(planning.shortfall_kwh) if planning else {},
            "proposed_kwh": _by_id(planning.proposed_kwh) if planning else {},
            "economics": planning.economics if planning else None,
            "forecast_economics": forecast.economics if forecast else None,
        },
        "connection_identity": {
            _alias(c["id"]): {
                "status": "confirmed" if receipt else "unconfirmed",
                "asset_id": _alias(receipt["asset_id"]) if receipt else None,
                "connection_started_at": receipt["connected_at"] if receipt else None,
                "confirmed_at": receipt["confirmed_at"] if receipt else None,
                "basis": receipt.get("basis") if receipt else None,
            }
            for c in cfg["chargers"]
            for receipt in [runtime.executor.connection_confirmation(c, when)]
        },
        "execution": {
            "action_health": live["action_health"],
            "inflight_intent_count": len(executor._inflight),
            "unresolved_intent_holds": [_alias(uid) for uid in sorted(executor.unresolved_intent_keys())],
            "command_receipt_count": len(executor._requests),
            "legacy_request_receipts": len(executor._requests),
            "scoped_request_receipts": len(executor._epoch_requests),
            "command_outcome_samples_count": sum(row["count"] for key, row in timings.items()
                                                 if key.startswith("command_") and key.endswith("_outcome")),
            "session_receipt_count": len(executor._session_history),
            "accepted_slot_count": len(executor._accepted_history),
            "pending_protective_tasks": sum(not task.done() for task in executor._source_stop_tasks.values()),
            "unloading": executor._draining,
            "intent_holds_without_checkpoint": [
                _alias(uid) for uid in sorted(executor._inflight.keys() - checkpoint_holds)
            ],
            "pending_starts": [_alias(uid) for uid in sorted(executor._start_pending)],
            "pending_current_changes": [_alias(uid) for uid in sorted(executor._current_pending)],
            "pending_stops": [_alias(uid) for uid in sorted(executor._stop_pending)],
            "granted_chargers": [_alias(uid) for uid in sorted(executor._grants)],
            "persistence_verified": runtime.executor._persistence_verified,
            "original_store_retained": runtime._control_restore_failed or runtime._control_read_failed,
            "transient_store_read_failed": runtime._control_read_failed,
            "transient_store_write_failed": runtime._control_write_failed,
            "control_evidence_invalid": executor._evidence_invalid,
            "interrupted_chargers": [_alias(uid) for uid in sorted(runtime.executor._interrupted_sessions)],
            "quarantined_chargers": sorted(
                _alias(uid) for uid in runtime.executor._quarantine
            ),
            "capabilities": _by_id(runtime.executor.capabilities()),
            "last_stop_context": {
                _alias(uid): {**row, "peers": _by_id(row["peers"])}
                for uid, row in executor._stop_diagnostics.items()
            },
            "outcomes": {
                _alias(uid): _action(result)
                for uid, result in runtime.executor.snapshot().items()
            },
            "active_sessions": {
                _alias(uid): _action(result)
                for uid, result in sessions.items()
            },
            "completed_sessions": [
                _action(row) for row in runtime.executor.completed_sessions(limit=200)
            ],
        },
        "finance_coverage": {
            "snapshot_at": (runtime._cost_snapshot_at.isoformat()
                            if runtime._cost_snapshot_at else None),
            "snapshot_current": runtime._session_cost_identity == runtime._current_session_cost_identity(),
            "periods": _finance_evidence(runtime),
            "sessions": {kind: {_alias(uid): {phase: {
                key: row[key] for key in ("quality", "started_at", "ended_at",
                    "cost", "covered_cost", "energy_kwh", "currency", "basis",
                    "session_energy_kwh", "session_energy_quality", "priced_energy_kwh",
                    "energy_comparison", "priced_minus_session_energy_kwh",
                    "power_coverage", "elapsed_minutes", "observed_draw_minutes",
                    "draw_duration_quality", "observed_portion") if key in row}
                for phase, row in phases.items()} for uid, phases in owners.items()}
                for kind, owners in runtime.session_costs.items()},
        },
        "historical_source_epochs": {
            kind: {_alias(uid): [{"start": row["start"], "entity": _alias(row["entity"])}
                                  for row in epochs[-20:]]
                   for uid, epochs in bindings.items()}
            for kind, bindings in (("power", runtime.power_bindings),
                                   ("energy", runtime.energy_bindings),
                                   ("tariff", runtime.tariff_bindings))
        },
        "finance_retention": {
            "pending_days": len(runtime._archive_pending),
            "projected_days": len(runtime._daily_costs),
            "pending_slices": sum(len(rows) for rows in runtime._archive_pending.values()),
        },
        "performance": timings,
        "performance_context": {
            "started_at": runtime._performance_started_at.isoformat(),
            "recorder_workload": dict(runtime._recorder_workload),
        },
        "settings_action": _action(settings_action) if settings_action else None,
    }


def _native_entity_inventory(hass, configuration, entries):
    """Classify real registry rows, without copying private state or identifiers."""
    owners = {
        ("controller", configuration["controller"]["id"]): configuration["controller"],
        **{("asset", row["id"]): row for row in configuration["assets"]},
        **{("charger", row["id"]): row for row in configuration["chargers"]},
    }

    def code(value, pattern):
        return value if isinstance(value, str) and fullmatch(pattern, value) else None

    result = []
    counts = {}
    for entry in entries:
        if entry.platform != DOMAIN:
            continue
        parts = entry.unique_id.split(":", 2)
        owner = None
        kind = None
        metric = None
        uid = None
        if len(parts) == 3 and parts[0] == DOMAIN and parts[1] in ("controller", "charger", "asset"):
            uid, separator, suffix = parts[2].rpartition(":")
            if separator:
                kind = parts[1]
                metric = code(suffix, r"[a-z][a-z0-9_]{0,80}")
                owner = owners.get((kind, uid))
        state = hass.states.get(entry.entity_id)
        attrs = state.attributes if state is not None else {}
        raw = state.state if state is not None else None
        disabled = entry.disabled_by
        if disabled is not None:
            status = "disabled"
        elif state is None:
            status = "missing"
        elif attrs.get("restored") is True:
            status = "registry_only"
        elif raw in (None, "unknown"):
            status = "unknown"
        elif raw == "unavailable":
            status = "unavailable"
        elif raw == "":
            status = "empty"
        else:
            status = "reported"
        counts[status] = counts.get(status, 0) + 1
        domain = entry.entity_id.partition(".")[0]
        result.append({
            "entity": _alias(entry.entity_id),
            "unique_id": _alias(entry.unique_id),
            "owner_kind": kind,
            "owner": _alias(uid),
            "owner_status": ("configured" if owner is not None else
                             "removed_or_unknown" if kind is not None else "unrecognized"),
            "metric": metric,
            "platform": domain,
            "category": str(entry.entity_category) if entry.entity_category else None,
            "disabled_by": str(disabled) if disabled is not None else None,
            "state_status": status,
            "quality": code(attrs.get("quality"), r"[A-Za-z][A-Za-z0-9_]{0,80}"),
            "reason": code(attrs.get("reason"), r"[A-Z][A-Z0-9_]{0,100}"),
            "state_class": code(attrs.get("state_class"), r"[a-z][a-z0-9_]{0,80}"),
            # Derived weekday/window selects and the live power command
            # are not direct Config Entry fields. Absence of a direct key
            # is not evidence that the registered native input is obsolete.
            "direct_configuration_key_present": (
                metric in owner if owner is not None and metric is not None
                and domain in ("number", "text", "datetime", "select")
                and not metric.startswith(("ready_day_", "charging_window_"))
                and metric != "set_charging_power_kw" else None
            ),
        })
    # The source of truth is HA's actual registry, not a second static list.
    # Deterministic ordering makes successive privacy-safe exports comparable.
    result.sort(key=lambda row: row["entity"])
    return {"registered": len(result), "counts": counts, "entities": result}


async def async_get_config_entry_diagnostics(hass, entry):
    """Standard HA diagnostics download; no extra service or public endpoint."""
    from homeassistant.components.diagnostics import async_redact_data
    from homeassistant.helpers import entity_registry as er

    runtime = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if runtime is None:
        return {"schema_major": 1, "domain": DOMAIN, "runtime": "not_loaded"}
    # Defensive final redaction also catches future secret fields added to
    # narrow diagnostic records. IDs and entity names are already aliased.
    data = build_diagnostics(runtime, entry)
    data["native_entities"] = _native_entity_inventory(
        hass, runtime.configuration,
        er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id),
    )
    return async_redact_data(
        data,
        {"token", "password", "secret", "api_key", "access_token",
         "refresh_token", "client_secret", "authorization"},
    )
