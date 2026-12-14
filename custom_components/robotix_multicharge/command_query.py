"""Admin-only native Home Assistant command endpoint for real physical charging.

No commands are issued by plan reads or installation. Manual commands require
HA-admin authority; the separate qualified quarter callback may admit its own
planned execution through the same serialized and physically verified writer.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import voluptuous as vol

from .configuration import (
    apply_settings_change, apply_dashboard_structure, configuration_revision,
    assert_expert_authority_change, validate_configuration, effective_configuration,
    apply_new_import_defaults, saved_configuration, charger_is_active,
)
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .const import DOMAIN
from .execution import _assert_safe_yaml_ui_commit


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): "robotix_multicharge/command",
    vol.Required("charger_id"): str,
    vol.Required("action"): vol.In(("start", "stop", "set_current", "pause", "resume", "manual_start", "manual_stop", "manual_adjust", "auto")),
    vol.Optional("current_a"): vol.Coerce(float),
    vol.Optional("energy_kwh"): vol.Coerce(float),
    vol.Optional("duration_minutes"): vol.Coerce(int),
    vol.Optional("cost_amount"): vol.Coerce(float),
    vol.Optional("currency"): str,
    vol.Optional("request_id"): str,
    vol.Optional("session_started_at"): str,
    vol.Optional("use_asset_goal"): bool,
})
@websocket_api.async_response
async def websocket_charge_command(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """HA-admin-authorized service command, with explicit observed result."""
    runtimes = tuple(hass.data.get(DOMAIN, {}).values())
    if len(runtimes) != 1:
        connection.send_error(
            msg["id"], websocket_api.ERR_NOT_FOUND,
            "Exactly one active ChargeController is required"
        )
        return
    try:
        result = await execute_charging_request(
            runtimes[0], msg["charger_id"], msg, connection.context(msg),
        )
    except ValueError as exc:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(exc))
        return
    connection.send_result(msg["id"], result)


async def execute_charging_request(runtime, charger_id, data, context, *, authorize=None):
    """One validation/dispatch path for native structured and compatibility calls."""
    action = data["action"]
    manual_request = {
        key: data[key] for key in ("energy_kwh", "duration_minutes",
                                  "cost_amount", "currency")
        if key in data
    }
    if action == "manual_adjust":
        if "session_started_at" not in data:
            raise ValueError("Active session identity required")
        manual_request.update({key: data[key] for key in ("session_started_at", "use_asset_goal") if key in data})
    elif "session_started_at" in data or "use_asset_goal" in data:
        raise ValueError("Session adjustment fields require manual_adjust")
    if manual_request and action not in ("start", "manual_start", "manual_adjust"):
        raise ValueError("One-off energy/duration/budget is valid only for manual START")
    return await runtime.executor.execute(
        charger_id, action, request_id=data.get("request_id"), context=context,
        current_a=data.get("current_a"), manual_request=manual_request or None,
        expected_configuration_revision=data.get("expected_revision"),
        **({"authorize": authorize} if authorize is not None else {}),
    )


def exact_charger_target(value):
    """Native action accepts exactly one explicit entity, never an area or batch."""
    ids = [value] if isinstance(value, str) else value
    if (not isinstance(ids, list) or len(ids) != 1
            or not isinstance(ids[0], str) or not ids[0].startswith("button.")):
        raise vol.Invalid("Select exactly one explicit MultiCharge START entity")
    return cv.entity_id(ids[0])


STRUCTURED_CHARGE_SCHEMA = vol.Schema({
    vol.Required("entity_id"): exact_charger_target,
    vol.Required("action"): vol.In(("manual_start", "manual_adjust")),
    vol.Required("expected_revision"): str,
    vol.Optional("current_a"): vol.Coerce(float),
    vol.Optional("energy_kwh"): vol.Coerce(float),
    vol.Optional("duration_minutes"): vol.Coerce(int),
    vol.Optional("cost_amount"): vol.Coerce(float),
    vol.Optional("currency"): str,
    vol.Optional("request_id"): str,
    vol.Optional("session_started_at"): str,
    vol.Optional("use_asset_goal"): bool,
})


async def native_structured_charge(hass, call: ServiceCall):
    """Resolve the actual owning Charger START entity, not a logical ID from the caller."""
    from .plan_query import registered_owner_entity

    entity_id = call.data["entity_id"]
    registry, devices = er.async_get(hass), dr.async_get(hass)
    row = registry.async_get(entity_id)
    runtime = (hass.data.get(DOMAIN, {}).get(row.config_entry_id)
               if row is not None and row.platform == DOMAIN else None)
    if runtime is None or not runtime.active:
        raise ServiceValidationError("Select exactly one loaded MultiCharge START entity")
    charger = next((charger for charger in runtime.configuration["chargers"]
                    if registered_owner_entity(registry, devices, row.config_entry_id,
                        "button", "charger", charger["id"], "start") == entity_id), None)
    if charger is None:
        raise ServiceValidationError("Select exactly one MultiCharge START entity")
    async def authorize():
        return await require_native_actor(hass, call.context, runtime, "charger", charger["id"], "button", "start", entity_id)
    revision = await authorize()
    if revision is not None and revision != call.data["expected_revision"]:
        raise ServiceValidationError("STALE_SETTINGS_REFRESH")
    state = hass.states.get(entity_id)
    if not charger_is_active(charger) or state is None or state.state == "unavailable":
        raise ServiceValidationError("CHARGER_NOT_COMMISSIONED")
    try:
        return await execute_charging_request(
            runtime, charger["id"], call.data, call.context,
            **({"authorize": authorize} if revision is not None else {}),
        )
    except ValueError as exc:
        raise ServiceValidationError(str(exc)) from exc


def register_command_query(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, websocket_charge_command)

    async def charging_action(call: ServiceCall) -> dict:
        return await native_structured_charge(hass, call)

    # Reuse the native service registry and strict target schema. The same
    # native administrator check guards both ordinary buttons and this action.
    hass.services.async_register(
        DOMAIN, "charging_action", charging_action, schema=STRUCTURED_CHARGE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )

# Ordinary preferences only. Engineering, source identity, policy, assignment,
# global mode and physical limits are never delegated by the object opt-in.
RESIDENT_ASSET_FIELDS = {
    "target_soc", "requested_kwh", "requested_duration_minutes",
    "requested_budget_amount", "ready_by", "ready_by_repeat",
    "earliest_start_at", "expected_connection_at",
}


async def require_native_actor(hass, context, runtime, kind, uid, platform, field, entity_id):
    """Authenticate the real HA actor on an explicitly enabled native object.

    Return the exact admitted revision for the existing serialized writer.
    Admin behavior stays unchanged; system/no-user calls cannot acquire
    resident authority. Native entity ACLs remain authoritative.
    """
    actor = getattr(context, "user_id", None)
    user = await hass.auth.async_get_user(actor) if actor else None
    if user is None or not getattr(user, "is_active", True):
        raise RuntimeError("MultiCharge requires an active Home Assistant administrator or permitted resident")
    if user.is_admin:
        return None
    ordinary = (kind == "charger" and platform == "button" and
                field in {"start", "manual_stop", "auto", "pause", "resume"}) or (
                kind == "asset" and (field in RESIDENT_ASSET_FIELDS or
                    (platform == "select" and field.startswith("ready_day_")) or
                    (platform == "text" and field.startswith("charging_window_"))))
    if not ordinary or not getattr(runtime, "active", False):
        raise RuntimeError("MultiCharge action requires a Home Assistant administrator")
    from .plan_query import registered_owner_entity
    matches = [(entry_id, owner) for entry_id, owner in hass.data.get(DOMAIN, {}).items()
               if owner is runtime]
    if len(matches) != 1:
        raise RuntimeError("MultiCharge native owner unavailable")
    entry_id = matches[0][0]
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or effective_configuration(entry) != runtime.configuration:
        raise RuntimeError("MultiCharge native owner unavailable")
    collection = "chargers" if kind == "charger" else "assets"
    current = next((row for row in runtime.configuration[collection] if row["id"] == uid), None)
    desired = next((row for row in saved_configuration(entry)[collection] if row["id"] == uid), None)
    if (current is None or desired is None or current.get("resident_access") != "ha_permissions"
            or desired.get("resident_access") != "ha_permissions"):
        raise RuntimeError("MultiCharge administrator required: resident access is not enabled for this object")
    native = registered_owner_entity(er.async_get(hass), dr.async_get(hass),
                                     entry_id, platform, kind, uid, field)
    if not native or native != entity_id or not user.permissions.check_entity(native, "control"):
        raise RuntimeError("MultiCharge native entity control permission required")
    # Disallow a pending change to the object or surrounding assignment.
    # Reuse the exact applied revision at the existing physical/settings lock.
    if saved_configuration(entry) != runtime.configuration:
        raise RuntimeError("MultiCharge settings pending; refresh before retrying")
    return configuration_revision(runtime.configuration)


async def native_asset_settings_authority(hass, context, runtime, uid, changes):
    """Atomic daily goal/schedule edits need permission on every affected native field."""
    from .configuration import WEEKDAYS
    from .plan_query import registered_owner_entity
    actor = getattr(context, "user_id", None)
    user = await hass.auth.async_get_user(actor) if actor else None
    if user is None or not getattr(user, "is_active", True):
        raise RuntimeError("MultiCharge requires an active Home Assistant user")
    if user.is_admin:
        return None
    fields = {
        "target_soc": [("number", "target_soc")],
        "requested_kwh": [("number", "requested_kwh")],
        "requested_duration_minutes": [("number", "requested_duration_minutes")],
        "requested_budget_amount": [("number", "requested_budget_amount")],
        "requested_budget_currency": [("number", "requested_budget_amount")],
        "ready_by": [("datetime", "ready_by")],
        "ready_by_local": [("datetime", "ready_by")],
        "ready_by_repeat": [("select", "ready_by_repeat")],
        "ready_by_weekdays": [("select", "ready_day_" + day) for day in WEEKDAYS],
        "charging_windows": [("text", "charging_window_" + day) for day in WEEKDAYS],
        "earliest_start_at": [("datetime", "earliest_start_at")],
        "earliest_start_at_local": [("datetime", "earliest_start_at")],
        "expected_connection_at": [("datetime", "expected_connection_at")],
        "expected_connection_at_local": [("datetime", "expected_connection_at")],
    }
    if not changes or set(changes) - set(fields):
        raise RuntimeError("MultiCharge asset settings require a Home Assistant administrator")
    if "requested_budget_currency" in changes and changes["requested_budget_currency"] not in (None, "EUR"):
        raise RuntimeError("MultiCharge budget currency requires a Home Assistant administrator")
    matches = [eid for eid, owner in hass.data.get(DOMAIN, {}).items() if owner is runtime]
    if len(matches) != 1:
        raise RuntimeError("MultiCharge native owner unavailable")
    # A finite-goal edit may implicitly clear the other finite goals.
    # Require native control permission on every field that actually changes,
    # including changes made by normalization rather than the request body.
    asset = next((row for row in runtime.configuration["assets"] if row["id"] == uid), None)
    if asset is None:
        raise RuntimeError("MultiCharge native asset unavailable")
    affected = set(changes)
    if changes.get("requested_budget_amount") is not None:
        affected.update(key for key in ("requested_kwh","requested_duration_minutes") if asset.get(key) is not None)
    elif changes.get("requested_kwh") is not None or changes.get("requested_duration_minutes") is not None:
        affected.update(key for key in ("requested_budget_amount","requested_budget_currency") if asset.get(key) is not None)
    # A native weekday editor sends the retained complete map through the
    # one owner transaction. Only the changed days require additional ACLs;
    # invalid maps still go through the full native validation below.
    for key, platform, prefix in (("ready_by_weekdays","select","ready_day_"),
                                  ("charging_windows","text","charging_window_")):
        if key not in affected:
            continue
        previous, candidate = asset.get(key) or {}, changes.get(key)
        if candidate is None:
            candidate = {}
        if isinstance(previous,dict) and isinstance(candidate,dict):
            changed = [day for day in WEEKDAYS if previous.get(day) != candidate.get(day)]
            fields[key] = [(platform,prefix+day) for day in changed] or fields[key]
    checks = {ref for key in affected for ref in fields[key]}
    revisions = set()
    for platform, field in sorted(checks):
        entity = registered_owner_entity(er.async_get(hass), dr.async_get(hass),
                                         matches[0], platform, "asset", uid, field)
        revisions.add(await require_native_actor(hass, context, runtime, "asset", uid,
                                                 platform, field, entity))
    if len(revisions) != 1:
        raise RuntimeError("MultiCharge native settings changed")
    return revisions.pop()


async def native_preference_authority(entity, kind, uid, platform, field, *, changes=None):
    """Reuse the native actor check for the owning entity's sole settings writer."""
    context = entity._context
    async def authorize():
        revision = await require_native_actor(entity.hass, context, entity.runtime,
            kind, uid, platform, field, entity.entity_id)
        if revision is not None and kind == "asset" and changes is not None:
            grouped = await native_asset_settings_authority(entity.hass, context, entity.runtime, uid, changes)
            if grouped != revision:
                raise RuntimeError("MultiCharge native settings changed")
        return revision
    revision = await authorize()
    return ({"expected_revision": revision, "authorize": authorize}
            if revision is not None else {})


async def require_native_admin(hass, context):
    """Only actual HA administrators may edit domain-owned native settings.

    Entity-service contexts originate in Home Assistant, never from the
    browser's client-side role claims. Automated/system calls without an
    authenticated user must use an explicitly authorized Config Flow instead.
    """
    actor = getattr(context, "user_id", None)
    user = await hass.auth.async_get_user(actor) if actor else None
    if user is None or not getattr(user, "is_active", True) or not user.is_admin:
        raise RuntimeError("MultiCharge settings require a Home Assistant administrator")


async def commit_ui_configuration_locked(hass, entry, runtime, updated, *,
                                         expected_revision, scope, target_id,
                                         action, changes, retry=False, authorize=None):
    """Save valid preferences once; physical guards constrain application.

    One native Config Entry, one existing physical executor, no extra Store.
    Pending preferences never change physical authority until the same guard
    and durable control checkpoint permit applying the saved revision.
    """
    if (entry is None or entry.source == "import"
            or entry.data.get("source") in ("yaml", "json")):
        raise ValueError("readonly_import_configuration")
    committed = effective_configuration(entry)
    desired = saved_configuration(entry)
    if configuration_revision(desired) != expected_revision:
        raise ValueError("stale_settings")
    updated = validate_configuration(updated)
    if updated["controller"]["id"] != committed["controller"]["id"]:
        raise ValueError("CONTROLLER_ID_IMMUTABLE")
    expected = configuration_revision(updated)
    from .configuration import charger_is_active

    def defer():
        # Keep the old applied identity and physical checkpoints intact.
        # Native HA owns persistence of this valid desired configuration.
        if not retry:
            options = {**entry.options, "pending_configuration": updated}
            if options != entry.options:
                hass.config_entries.async_update_entry(entry, options=options)
            if saved_configuration(entry) != updated:
                raise ValueError("settings_not_saved")
            if runtime is not None:
                runtime.notify()
        return expected

    if updated == committed:
        # Saving the applied configuration cancels any deferred edit.
        if entry.options.get("pending_configuration") is not None:
            options = dict(entry.options)
            options.pop("pending_configuration", None)
            hass.config_entries.async_update_entry(entry, options=options)
            if runtime is not None:
                runtime.notify()
        return expected
    if runtime is None:
        if hass.data.get(DOMAIN, {}).get(entry.entry_id) is not None:
            raise ValueError("stale_settings")
        if any(charger_is_active(row) for row in (*committed["chargers"], *updated["chargers"])):
            return defer()
        options = {**entry.options, "configuration": updated}
        options.pop("pending_configuration", None)
        hass.config_entries.async_update_entry(entry, options=options)
        return expected
    if not runtime.active or committed != runtime.configuration:
        raise ValueError("stale_settings")

    # All remaining guard failures describe unresolved physical application,
    # not invalid syntax or authorization. The valid edit can still be saved.
    try:
        _assert_safe_yaml_ui_commit(runtime, updated)
    except ValueError:
        return defer()
    receipt = runtime.record_settings_action(
        scope, target_id, action, changes, expected, publish=False,
    )
    persisted = await runtime.persist_control_state(settings_action=receipt)
    # Native Config Entry updates can interleave with the Store await,
    # including a failed Store write. Never overwrite a newer saved edit.
    if (not runtime.active or effective_configuration(entry) != committed
            or saved_configuration(entry) != desired or runtime.configuration != committed):
        raise ValueError("stale_settings")
    if authorize is not None:
        admitted = await authorize()
        if admitted != expected_revision or saved_configuration(entry) != desired:
            raise ValueError("stale_settings")
    if not persisted:
        return defer()
    try:
        _assert_safe_yaml_ui_commit(runtime, updated)
    except ValueError:
        return defer()
    options = {**entry.options, "configuration": updated}
    options.pop("pending_configuration", None)
    hass.config_entries.async_update_entry(entry, options=options)
    if effective_configuration(entry) != updated:
        raise ValueError("settings_not_saved")
    runtime._settings_action = receipt
    runtime.notify()
    return expected


async def apply_pending_configuration(hass, entry, runtime):
    """Retry a saved edit from existing source/minute reconciliation."""
    if entry.options.get("pending_configuration") is None:
        return False
    async with runtime.executor._lock:
        if not runtime.active or effective_configuration(entry) != runtime.configuration:
            return False
        if entry.options.get("pending_configuration") is None:
            return False
        desired = saved_configuration(entry)
        await commit_ui_configuration_locked(
            hass, entry, runtime, desired,
            expected_revision=configuration_revision(desired),
            scope="controller", target_id=desired["controller"]["id"],
            action="save", changes={"format": "pending"}, retry=True,
        )
        return entry.options.get("pending_configuration") is None


async def apply_native_preference(hass, entry, runtime, scope, target_id, changes,
                                  *, expected_revision=None, action="save",
                                  structural=False, authorize=None):
    """Single native settings writer for HA entities and dashboard.

    Under the physical executor lock, validate the one Config Entry source and
    never reload a working Charger for a visual-only preference.
    """
    if (entry is None or entry.source == "import"
            or entry.data.get("source") in ("yaml", "json")):
        raise ValueError("readonly_import_configuration")
    async with runtime.executor._lock:
        if authorize is not None:
            admitted = await authorize()
            if admitted != expected_revision:
                raise ValueError("stale_settings")
        committed = effective_configuration(entry)
        desired = saved_configuration(entry)
        if (not runtime.active or committed != runtime.configuration
                or (expected_revision is not None and
                    expected_revision != configuration_revision(desired))):
            raise ValueError("stale_settings")
        local_fields = ("ready_by", "expires_at", "earliest_start_at", "expected_connection_at")
        if any(field + "_local" in changes for field in local_fields):
            # One transport-only wall-clock resolver; persist the existing
            # aware Config Entry values, not a second local-time model.
            if scope != "asset" or action != "save":
                raise ValueError("invalid_schedule")
            changes = dict(changes)
            zone = ZoneInfo(hass.config.time_zone)
            existing_asset = next((asset for asset in desired["assets"]
                                   if asset["id"] == target_id), {})
            repeat = changes.get("ready_by_repeat", existing_asset.get("ready_by_repeat", "none")) or "none"
            for field in local_fields:
                key = field + "_local"
                if key not in changes:
                    continue
                if field in changes:
                    raise ValueError("invalid_schedule")
                local = changes.pop(key)
                if not isinstance(local, str):
                    raise ValueError("invalid_schedule")
                wall = datetime.fromisoformat(local)
                if wall.tzinfo is not None:
                    raise ValueError("invalid_schedule")
                first, second = wall.replace(tzinfo=zone, fold=0), wall.replace(tzinfo=zone, fold=1)
                if first.utcoffset() != second.utcoffset():
                    raise ValueError("deadline_dst_unresolved")
                if (field == "ready_by" and repeat == "none"
                        and first <= datetime.now(zone)):
                    raise ValueError("deadline_must_be_future")
                changes[field] = first.isoformat()
        updated = (
            apply_dashboard_structure(
                desired, scope, target_id, changes, action,
                site_time_zone=hass.config.time_zone,
            ) if structural else apply_settings_change(
                desired, scope, target_id, changes, action,
                site_time_zone=hass.config.time_zone,
            )
        )
        return await commit_ui_configuration_locked(
            hass, entry, runtime, updated,
            expected_revision=configuration_revision(desired),
            scope=scope, target_id=target_id, action=action, changes=changes,
            **({"authorize": authorize} if authorize is not None else {}),
        )


@websocket_api.websocket_command({
    vol.Required("type"): "robotix_multicharge/update_settings",
    vol.Required("scope"): vol.In(("controller", "asset", "charger")),
    vol.Required("target_id"): str,
    vol.Required("changes"): dict,
    vol.Required("expected_revision"): str,
    vol.Optional("action"): vol.In(("save", "create", "delete")),
    vol.Optional("structural", default=False): bool,
})
@websocket_api.async_response
async def websocket_update_settings(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Validate an ordinary settings update, including explicit Charger activation.

    Config Entry reload, not this reply, is the authoritative new settings readback.
    """
    rows = tuple(hass.data.get(DOMAIN, {}).items())
    if len(rows) != 1:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND,
                              "Exactly one configured Controller required")
        return
    entry_id, runtime = rows[0]
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.data.get("source") in ("yaml", "json"):
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT,
                              "Expert-managed configuration is edited in its JSON/YAML source")
        return
    try:
        context = connection.context(msg)
        if msg["scope"] == "asset" and msg.get("action", "save") == "save" and not msg.get("structural", False):
            async def authorize():
                return await native_asset_settings_authority(hass, context, runtime, msg["target_id"], msg["changes"])
            revision = await authorize()
        else:
            await require_native_admin(hass, context)
            revision = None
        next_revision = await apply_native_preference(
            hass, entry, runtime, msg["scope"], msg["target_id"],
            msg["changes"], expected_revision=msg["expected_revision"],
            action=msg.get("action", "save"),
            structural=msg.get("structural", False),
            **({"authorize": authorize} if revision is not None else {}),
        )
    except RuntimeError:
        connection.send_error(msg["id"], websocket_api.ERR_UNAUTHORIZED, "Native asset settings permission required")
        return
    except (ValueError, TypeError, KeyError) as exc:
        # Give the admin an actionable *bounded* reason, never raw source
        # entity IDs or internal exceptions. Physical authority is unchanged.
        code = {
            "charger_busy": "CHARGER_BUSY_STOP_FIRST",
            "charger_occupied": "CHARGER_HAS_OTHER_ASSET",
            "stale_settings": "STALE_SETTINGS_REFRESH",
            "EXPERT_IMPORT_REQUIRES_VERIFIED_IDLE_CHARGERS": "STRUCTURAL_SAVE_REQUIRES_IDLE",
            "EXPERT_IMPORT_REQUIRES_RECONCILED_CONTROL_STATE": "SETTINGS_CONTROL_RECONCILIATION_REQUIRED",
            "settings_not_saved": "SETTINGS_PERSISTENCE_UNAVAILABLE",
            "charger charging power limits exceed hardware envelope": "CHARGER_POWER_ENVELOPE_INVALID",
            "charger power envelope has no supported current step": "CHARGER_POWER_STEP_INVALID",
            "charger.voltage_v": "CHARGER_VOLTAGE_INVALID",
            "charger.phase_count": "CHARGER_PHASE_COUNT_INVALID",
            "charger.phase_ids": "CHARGER_PHASE_MAPPING_INVALID",
            "dedicated assignment requires the selected permanent asset and connection source": "DEDICATED_ASSIGNMENT_INVALID",
        }.get(str(exc).split(":", 1)[0], "SETTINGS_REJECTED")
        runtime.record_settings_action(
            msg["scope"], msg["target_id"], msg.get("action", "save"),
            msg["changes"], configuration_revision(runtime.configuration),
            status="rejected", reason=code,
        )
        if not await runtime.persist_control_state():
            runtime._settings_action["reason"] = "SETTINGS_AUDIT_PERSISTENCE_UNAVAILABLE"
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT,
                              code)
        return
    connection.send_result(msg["id"], {
        "status": "accepted_unconfirmed",
        "expected_revision": next_revision,
        "reason": "Native Config Entry reload pending; refresh for verified settings",
    })



@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): "robotix_multicharge/yaml_configuration",
    # Recognize the retired Review protocol only to return explicit upgrade
    # guidance; no legacy review or save is executed.
    vol.Optional("operation"): str,
    vol.Optional("reviewed_revision"): str,
    vol.Required("expected_revision"): str,
    vol.Required("yaml_text"): str,
})
@websocket_api.async_response
async def websocket_yaml_configuration(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict,
) -> None:
    """Save a complete mapping into the existing, guarded Home Assistant Config Entry.

    JSON (YAML-compatible) is only a transient text presentation. No file,
    separate state store, physical command or HA Options Flow is created.
    """
    if "operation" in msg or "reviewed_revision" in msg:
        connection.send_error(
            msg["id"], websocket_api.ERR_INVALID_FORMAT,
            "FRONTEND_VERSION_MISMATCH: reload Home Assistant in a new tab; "
            "this editor uses the retired Review protocol. Your configuration is unchanged.",
        )
        return
    rows = tuple(hass.data.get(DOMAIN, {}).items())
    if len(rows) != 1:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND,
                              "NO_ACTIVE_CHARGE_CONTROLLER")
        return
    entry_id, runtime = rows[0]
    entry = hass.config_entries.async_get_entry(entry_id)
    if (entry is None or entry.source == "import"
            or entry.data.get("source") in ("yaml", "json")):
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT,
                              "FILE_OWNED_CONFIG_READONLY")
        return

    from .config_flow import _parse_editor_yaml

    try:
        # Parsing and schema validation are side-effect free, and bounded.
        document = _parse_editor_yaml(msg["yaml_text"])
        proposed = apply_new_import_defaults(
            saved_configuration(entry), validate_configuration(document),
            site_time_zone=hass.config.time_zone, raw_assets=document.get("assets", []),
        )
        if proposed["controller"]["id"] != runtime.configuration["controller"]["id"]:
            raise ValueError("CONTROLLER_ID_IMMUTABLE")
        assert_expert_authority_change(saved_configuration(entry), proposed)

        # No review token or second UI step: validate once, then commit
        # under the original executor lock and authoritative revision.
        async with runtime.executor._lock:
            committed = effective_configuration(entry)
            if (not runtime.active or committed != runtime.configuration
                    or configuration_revision(saved_configuration(entry)) != msg["expected_revision"]):
                raise ValueError("STALE_SETTINGS_REFRESH")
            desired_revision = await commit_ui_configuration_locked(
                hass, entry, runtime, proposed,
                expected_revision=msg["expected_revision"],
                scope="controller", target_id=proposed["controller"]["id"],
                action="yaml_save", changes={"format": "yaml"},
            )
        connection.send_result(msg["id"], {
            "status": "accepted_unconfirmed",
            "expected_revision": desired_revision,
            "reason": "Authoritative Config Entry readback required",
        })
    except (ValueError, TypeError, KeyError) as exc:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT,
                              str(exc)[:4096])



def register_settings_query(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, websocket_update_settings)
    websocket_api.async_register_command(hass, websocket_yaml_configuration)
