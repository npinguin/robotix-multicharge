"""Home Assistant lifecycle for one logical MultiCharge configuration.

Native source/planning lifecycle and a physically guarded single charging writer.
"""

from __future__ import annotations

import logging
from time import perf_counter
from datetime import datetime as utc_datetime, timedelta, timezone

from homeassistant.core import callback
from homeassistant.helpers.storage import Store
from homeassistant.helpers.event import (
    async_track_time_interval, async_track_state_change_event,
    async_track_time_change,
)

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .configuration import (
    effective_configuration, normalize_expert_json, apply_new_asset_defaults,
    forecast_tariff_source,
    is_plan_presentation_only_change,
    is_in_place_runtime_preference_change,
)
from .const import DOMAIN
from .runtime import MultiChargeRuntime, display_only_power_sources
from .source_evidence import (
    async_native_nordpool_prices, native_nordpool_selection,
    native_connection_origin, native_connection_gap,
)
from .plan_query import register_plan_query
from .command_query import register_command_query, register_settings_query, apply_pending_configuration
from .history import reconcile_power_bindings
from .execution import _assert_safe_expert_import, _assert_safe_yaml_ui_commit
from .frontend import (
    async_register_frontend, reconcile_frontend, register_sidebar_panel,
    unregister_sidebar_panel,
)

_LOGGER = logging.getLogger(__name__)
PLATFORMS = ["sensor", "button", "select", "number", "datetime", "text", "binary_sensor"]


def _file_update_receipt(runtime, entry):
    receipt = runtime._file_adoption
    if receipt is not None and entry.data != receipt["candidate_data"]:
        # Another authoritative update superseded this transaction.
        runtime._file_adoption = None
        return None
    return receipt


def _assert_current_configuration_update(runtime, entry, changed):
    if entry.data.get("source") in ("yaml", "json"):
        receipt = _file_update_receipt(runtime, entry)
        _assert_safe_expert_import(
            runtime, changed,
            source_changed=(receipt is not None and
                            receipt["previous_data"].get("source") != entry.data.get("source")),
        )
    else:
        _assert_safe_yaml_ui_commit(runtime, changed)


def _defer_or_restore_configuration(hass, entry, runtime, changed):
    """Keep the one applied owner; only UI-owned Saves use automatic retry."""
    if effective_configuration(entry) != changed:
        return
    original = runtime.configuration
    if entry.data.get("source") in ("yaml", "json"):
        receipt = _file_update_receipt(runtime, entry)
        # Native file import owns its input, never a UI pending-settings retry.
        # Keep unrelated display options changed while the handover was pending.
        config_keys = ("configuration", "pending_configuration")
        options = {k: v for k, v in entry.options.items() if k not in config_keys}
        if receipt is not None:
            data = receipt["previous_data"]
            options.update({k: v for k, v in receipt["previous_options"].items()
                            if k in config_keys})
        else:
            data = {**entry.data, "configuration": original}
        runtime._file_adoption = None
        hass.config_entries.async_update_entry(entry, data=data, options=options)
        runtime.reconcile_file_source(entry)
        _LOGGER.error("MultiCharge file adoption not applied; previous authority retained; reimport the file explicitly")
        runtime.notify()
    else:
        hass.config_entries.async_update_entry(entry, options={
            **entry.options, "configuration": original,
            "pending_configuration": entry.options.get("pending_configuration") or changed,
        })


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Apply validated GUI changes through HA's single Config Entry reload.

    Failures are reported; no second config store or silent change ignoring.
    """
    existing = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if existing is not None:
        try:
            changed = effective_configuration(entry)
        except (KeyError, ValueError):
            _LOGGER.error("MultiCharge updated configuration failed validation")
            return
        receipt = _file_update_receipt(existing, entry)
        if receipt is not None and receipt["applying"]:
            return  # One native reload owns this handover.
        if existing.configuration == changed and receipt is None:
            existing.reconcile_file_source(entry)
            return  # identical Save is not a physical reload
        if (existing.configuration == changed
                or is_plan_presentation_only_change(existing.configuration, changed)
                or is_in_place_runtime_preference_change(existing.configuration, changed)):
            # Existing device preferences (including qualified idle-only rebind)
            # must not reload and STOP unrelated active charging hardware.
            # Structural wiring/registration changes retain guarded reload.
            original = existing.configuration
            async with existing.executor._lock:
                if effective_configuration(entry) != changed or not existing.active:
                    return
                if existing.configuration == changed and _file_update_receipt(existing, entry) is None:
                    existing.reconcile_file_source(entry)
                    return
                try:
                    _assert_current_configuration_update(existing, entry, changed)
                except ValueError:
                    _defer_or_restore_configuration(hass, entry, existing, changed)
                    return
                # New source epochs are applied at their real boundary. The
                # old active sessions and historical meter IDs stay intact.
                prior = existing.energy_bindings
                bindings = reconcile_power_bindings(
                    prior, changed, utc_datetime.now(timezone.utc),
                    field="energy_entity",
                )
                if bindings != prior:
                    existing.energy_bindings = bindings
                    if not await existing.persist_control_state():
                        existing.energy_bindings = prior
                        _defer_or_restore_configuration(hass, entry, existing, changed)
                        return
                    superseded = effective_configuration(entry) != changed
                    unsafe = False
                    if not superseded:
                        try:
                            _assert_current_configuration_update(existing, entry, changed)
                        except ValueError:
                            unsafe = True
                    if superseded or unsafe:
                        # Native physical state may change during Store I/O.
                        # Preserve the old binding and its original session.
                        existing.energy_bindings = prior
                        if not await existing.persist_control_state():
                            existing.executor._persistence_verified = False
                        if unsafe:
                            _defer_or_restore_configuration(hass, entry, existing, changed)
                        return
                existing.configuration = changed
                existing._file_adoption = None
                existing.reconcile_file_source(entry)
                if bindings != prior:
                    existing.resubscribe_sources()
                existing.refresh()
            await existing.executor.supervise()
            from homeassistant.helpers import device_registry as dr
            registry = dr.async_get(hass)
            for kind, before_rows, after_rows in (
                ("controller", [original["controller"]], [changed["controller"]]),
                ("asset", original["assets"], changed["assets"]),
                ("charger", original["chargers"], changed["chargers"]),
            ):
                former = {row["id"]: row["name"] for row in before_rows}
                for row in after_rows:
                    if former.get(row["id"]) == row["name"]:
                        continue
                    device = registry.async_get_device_by_identifier(
                        (DOMAIN, f"{kind}/{row['id']}"), entry.entry_id
                    )
                    if device is not None:
                        registry.async_update_device(device.id, name=row["name"])
            return
    if existing is not None and entry.data.get("source") in ("yaml", "json"):
        async with existing.executor._lock:
            if effective_configuration(entry) != changed or not existing.active:
                return
            receipt = _file_update_receipt(existing, entry)
            if receipt is not None and receipt["applying"]:
                return
            try:
                _assert_current_configuration_update(existing, entry, changed)
            except ValueError:
                _defer_or_restore_configuration(hass, entry, existing, changed)
                return
            if receipt is not None:
                receipt["applying"] = True
            existing.executor.begin_shutdown()
    reloaded = False
    try:
        reloaded = await hass.config_entries.async_reload(entry.entry_id)
    finally:
        if not reloaded:
            _LOGGER.error("MultiCharge options saved but safe integration reload failed")
            # If HA refused unload, the original runtime still owns the
            # output. Restore a file handover or defer a native UI Save.
            if (existing is not None and existing.active
                    and hass.data.get(DOMAIN, {}).get(entry.entry_id) is existing):
                async with existing.executor._lock:
                    if entry.data.get("source") in ("yaml", "json"):
                        existing.executor.cancel_shutdown()
                    _defer_or_restore_configuration(hass, entry, existing, changed)

CONFIG_SCHEMA = vol.Schema({vol.Optional(DOMAIN): dict}, extra=vol.ALLOW_EXTRA)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Optional expert YAML, imported through the same native Config Entry."""
    register_plan_query(hass)
    register_command_query(hass)
    register_settings_query(hass)
    await async_register_frontend(hass)
    # An imported YAML-owned entry must never silently replay a historic
    # persisted configuration if its authoritative YAML was removed.
    hass.data[f"{DOMAIN}_file_source"] = None
    if DOMAIN not in config:
        return True
    try:
        source = config[DOMAIN]
        direct_json = any(key in source for key in ("Controller", "Charger", "ChargingAsset"))
        checked = normalize_expert_json(source)
    except ValueError as exc:
        _LOGGER.error("MultiCharge YAML configuration rejected: %s", exc)
        return False
    expert_format = "json" if direct_json else "yaml"
    hass.data[f"{DOMAIN}_file_source"] = (expert_format, checked)
    # A previously file-owned entry must first restore the original writer
    # and reconcile its physical state. Its setup schedules the one import
    # if needed. Other imports retain the existing deferred bootstrap.
    if not any(entry.data.get("source") in ("yaml", "json")
               for entry in hass.config_entries.async_entries(DOMAIN)):
        hass.async_create_task(hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_IMPORT,
                     "expert_format": expert_format},
            data=checked,
        ))
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Repair missing targets once; never implicitly authorize Active charging."""
    if entry.version != 1:
        return False
    if entry.minor_version >= 2:
        return True
    if entry.data.get("source") in ("yaml", "json"):
        hass.config_entries.async_update_entry(entry, minor_version=2)
        return True
    try:
        cfg = effective_configuration(entry)
    except (KeyError, ValueError, TypeError):
        return False
    active_assets = {c.get("asset") for c in cfg["chargers"]
                     if c.get("control_owner") == "multicharge"}
    for asset in cfg["assets"]:
        if asset.get("soc_entity") and asset["id"] not in active_assets:
            apply_new_asset_defaults(asset)
    if "configuration" in entry.options:
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, "configuration": cfg}, minor_version=2)
    else:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, "configuration": cfg}, minor_version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Expose only truthful configuration-status entities in this bootstrap."""
    setup_started = perf_counter()
    if (entry.data.get("source") in ("yaml", "json")
            and hass.data.get(f"{DOMAIN}_file_source") is None):
        _LOGGER.error("MultiCharge expert source missing; previous settings are NOT resumed")
        return False
    validation_started = perf_counter()
    try:
        cfg = effective_configuration(entry)
    except (ValueError, KeyError) as exc:
        _LOGGER.error("MultiCharge configuration rejected: %s", exc)
        return False
    validation_elapsed = perf_counter() - validation_started
    initialization_started = perf_counter()
    runtime = MultiChargeRuntime(hass, cfg)
    runtime.reconcile_file_source(entry)
    runtime._record_duration("setup_configuration_validation", validation_elapsed)
    runtime._record_performance("setup_runtime_init", initialization_started)
    runtime.statistics_namespace = entry.entry_id
    runtime.config_entry_created_at = getattr(entry, "created_at", None)
    store = Store(hass, 1, f"{DOMAIN}_{entry.entry_id}_control")
    store_started = perf_counter()
    try:
        saved = await store.async_load()
    except (OSError, RuntimeError):
        _LOGGER.exception("Temporarily cannot read MultiCharge control state; retrying in supervision")
        saved = None
        runtime.defer_control_store_read(store)
    except ValueError:
        _LOGGER.exception("Invalid stored MultiCharge control state; START disabled")
        saved = {"schema_major": -1}
        runtime.attach_control_store(store, saved)
    else:
        runtime.attach_control_store(store, saved)
    runtime._record_performance("setup_store_restore", store_started)
    # Only persist new/changed mapping metadata, never raw Recorder values.
    # Do not replace an invalid physical intent snapshot with an empty one.
    previous_bindings = saved.get("power_bindings") if isinstance(saved, dict) else None
    previous_energy = saved.get("energy_bindings") if isinstance(saved, dict) else None
    previous_tariffs = saved.get("tariff_bindings") if isinstance(saved, dict) else None
    binding_started = perf_counter()
    if runtime.executor._persistence_verified and (
            previous_bindings != runtime.power_bindings or previous_energy != runtime.energy_bindings
            or previous_tariffs != runtime.tariff_bindings):
        if not await runtime.persist_control_state():
            runtime.executor._persistence_verified = False
    runtime._record_performance("setup_binding_checkpoint", binding_started)
    refresh_started = perf_counter()
    runtime.refresh()
    runtime._record_performance("setup_initial_refresh", refresh_started)

    pending = None
    dirty = False
    planning_dirty = False
    display_only = display_only_power_sources(cfg)
    pending_quarter = None
    price_pending = None
    price_last_attempt = None
    finance_pending = None
    price_source = forecast_tariff_source(cfg["controller"])

    async def reconcile():
        nonlocal dirty, planning_dirty, pending_quarter
        while dirty and runtime.active:
            dirty = False
            await runtime.executor.reconcile_control_gaps()
            if not runtime.active:
                return
            full_refresh, planning_dirty = planning_dirty, False
            quarter, pending_quarter = pending_quarter, None
            at = utc_datetime.now(timezone.utc)
            current_quarter = at.replace(minute=(at.minute // 15) * 15,
                                         second=0, microsecond=0)
            # Apply an already saved revision before admitting a new quarter
            # when the original operation is safely reconciled. No new timer.
            if entry.options.get("pending_configuration") is not None:
                if await apply_pending_configuration(hass, entry, runtime):
                    return
            if quarter is not None and quarter == current_quarter:
                # Only a native quarter event can admit new automatic STARTs.
                runtime.refresh(quarter)
                await runtime.executor.advance_plan(quarter)
            elif full_refresh or quarter is not None:
                if runtime.executor.has_adjacent_accepted_grant(current_quarter):
                    # A source or minute event may precede the native timer.
                    # Revalidate the adjacent quarter through the same planner
                    # and executor, but only for an already-owned session.
                    # No sleep, timing grace, new START or second writer.
                    runtime.refresh(current_quarter)
                    await runtime.executor.advance_plan(
                        current_quarter, continuation_only=True,
                    )
                else:
                    runtime.refresh(at)
            else:
                runtime.refresh_display_power(at)
                continue
            await runtime.executor.supervise()
            if runtime.active:
                await runtime.executor.regulate_active_plan()

    async def fetch_price():
        selected, _ = native_nordpool_selection(hass, price_source)
        result = await async_native_nordpool_prices(hass, price_source, utc_datetime.now(timezone.utc))
        if not runtime.active:
            return
        previous = runtime.nordpool_prices
        current, _ = native_nordpool_selection(hass, price_source)
        if result is not None and selected is not None and current == selected:
            slots, quality = result
            runtime.nordpool_prices = (price_source, selected, slots, quality, utc_datetime.now(timezone.utc))
        else:
            # Do not keep a successful result for a removed/replaced source.
            runtime.nordpool_prices = None
        if result is not None or previous is not None:
            on_source_change()

    @callback
    def on_source_change(event=None):
        nonlocal pending, dirty, planning_dirty, price_pending, price_last_attempt
        if not runtime.active:
            return
        if event is not None:
            # HA calls this synchronously for each state_changed event.
            # Identity continuity must see *every* native transition before
            # multiple source updates are coalesced into a single refresh.
            # The callback only updates volatile evidence: no physical writes.
            entity = event.data.get("entity_id")
            old, new = event.data.get("old_state"), event.data.get("new_state")
            origins_changed = False
            for index in charger_positions_by_event_source.get(entity, ()):
                charger = runtime.configuration["chargers"][index]
                if entity == charger.get("control_entity"):
                    runtime.executor.observe_control_source(charger, new)
                connected = charger.get("connected_entity")
                if connected == entity:
                    previous_origin = native_connection_origin(entity, old)
                    next_origin = native_connection_origin(entity, new)
                    if previous_origin != next_origin:
                        origins_changed = True
                        if previous_origin:
                            runtime.executor.invalidate_connection_origin(charger)
                    runtime.executor.observe_connection_event(charger, old, new)
                elif entity == bridge_origins.get(charger["id"]):
                    # A native outage or unrepresented round-trip breaks
                    # continuity even when the bridge retains its old state.
                    if native_connection_gap(hass.states.get(connected), old, new):
                        runtime.executor.invalidate_connection_origin(charger)
            if origins_changed:
                resubscribe_sources()
        runtime.executor.schedule_pending_protection(
            hass.async_create_task, event.data.get("entity_id") if event is not None else None,
        )
        now = utc_datetime.now(timezone.utc)
        if (price_source and (price_pending is None or price_pending.done())
                and (price_last_attempt is None or now < price_last_attempt
                     or now-price_last_attempt >= timedelta(minutes=15))):
            price_last_attempt = now
            price_pending = hass.async_create_task(fetch_price())
        dirty = True
        # Timers, price completion and every control-relevant source still
        # traverse the full existing safety/planning path. Only unaliased
        # display-only meters can bypass it.
        planning_dirty |= event is None or event.data.get("entity_id") not in display_only
        if pending is None or pending.done():
            # HA may start tasks eagerly inside a state_changed callback.
            # Defer the ordinary reconcile to the next loop turn so a native
            # OFF and its simultaneous power update form one observation.
            # The synchronous connection-event and urgent peer protection
            # above remain immediate; genuinely contradictory draw still STOPs.
            pending = hass.async_create_task(reconcile(), eager_start=False)

    @callback
    def on_minute(_now):
        # HA interval callbacks receive datetime, not a state-change Event.
        on_source_change()
        refresh_finance()

    @callback
    def refresh_finance():
        nonlocal finance_pending
        if runtime.active and (finance_pending is None or finance_pending.done()):
            finance_pending = hass.async_create_task(runtime.refresh_session_costs())

    runtime.set_unsubscribe(
        async_track_time_interval(hass, on_minute, timedelta(minutes=1))
    )
    runtime.set_unsubscribe(lambda: pending.cancel() if pending is not None and not pending.done() else None)
    runtime.set_unsubscribe(lambda: price_pending.cancel() if price_pending is not None and not price_pending.done() else None)
    runtime.set_unsubscribe(lambda: finance_pending.cancel() if finance_pending is not None and not finance_pending.done() else None)

    @callback
    def on_quarter(now):
        nonlocal pending_quarter
        if not runtime.active:
            return
        at = now.astimezone(timezone.utc)
        pending_quarter = at.replace(minute=(at.minute // 15) * 15,
                                     second=0, microsecond=0)
        on_source_change()

    runtime.set_unsubscribe(async_track_time_change(
        hass, on_quarter, minute=[0, 15, 30, 45], second=0
    ))
    source_unsubscribe = None
    bridge_origins = {}
    charger_positions_by_event_source = {}

    def resubscribe_sources():
        nonlocal source_unsubscribe, display_only, bridge_origins, charger_positions_by_event_source
        if source_unsubscribe is not None:
            source_unsubscribe()
            source_unsubscribe = None
        current = runtime.configuration
        display_only = display_only_power_sources(current)
        monitored = {
            value for row in (current["controller"], *current["chargers"], *current["assets"])
            for key, value in row.items()
            if key.endswith("_entity") and isinstance(value, str)
        }
        bridge_origins = {
            charger["id"]: origin for charger in current["chargers"]
            if charger.get("connected_entity") and (origin := native_connection_origin(
                charger["connected_entity"], hass.states.get(charger["connected_entity"])))
        }
        # Index only sources that carry physical connection/control evidence.
        # In-place preferences preserve topology and row order but replace
        # configuration dictionaries. Keep positions, never stale charger rows.
        # Visit each affected charger once even for aliased native sources.
        charger_positions_by_event_source = {}
        for index, charger in enumerate(current["chargers"]):
            sources = dict.fromkeys((charger.get("control_entity"),
                                     charger.get("connected_entity"),
                                     bridge_origins.get(charger["id"])))
            for source in sources:
                if source:
                    charger_positions_by_event_source.setdefault(source, []).append(index)
        monitored.update(bridge_origins.values())
        display_only = display_only.difference(bridge_origins.values())
        if monitored:
            source_unsubscribe = async_track_state_change_event(
                hass, list(monitored), on_source_change)

    runtime.resubscribe_sources = resubscribe_sources
    resubscribe_sources()
    runtime.set_unsubscribe(lambda: source_unsubscribe() if source_unsubscribe else None)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = runtime
    platform_started = perf_counter()
    runtime._platform_forward_started = platform_started
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        runtime.stop()
        hass.data[DOMAIN].pop(entry.entry_id, None)
        raise
    runtime._platform_forward_started = None
    runtime._record_performance("setup_platforms", platform_started)
    frontend_started = perf_counter()
    reconcile_frontend(hass, entry)
    await register_sidebar_panel(hass, entry)
    runtime._record_performance("setup_frontend", frontend_started)
    # Provider states can arrive while HA forwards platforms and registers
    # the panel. Reconcile the current sources once more before supervision,
    # even with no tariff selected. Never start automatically from setup.
    runtime.refresh()
    supervisor_started = perf_counter()
    await runtime.executor.supervise()
    runtime._record_performance("setup_supervision", supervisor_started)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    if runtime._file_adoption is not None:
        # A startup file adoption may have committed while platform setup
        # awaited native HA. Reuse the ordinary listener once after setup.
        hass.async_create_task(_async_options_updated(hass, entry))
    elif not runtime.file_source_verified:
        # Never resume old grants while the current file differs. The
        # original runtime has restored receipts and attempted protective STOP.
        # This is one import attempt per explicit setup, not a retry loop.
        captured = hass.data.get(f"{DOMAIN}_file_source")
        if captured is not None:
            async def import_current_file():
                try:
                    await hass.config_entries.flow.async_init(
                        DOMAIN, context={"source": config_entries.SOURCE_IMPORT,
                                         "expert_format": captured[0]}, data=captured[1],
                    )
                except ValueError as exc:
                    _LOGGER.error("MultiCharge current file not applied: %s", exc)
            hass.async_create_task(import_current_file())
    if price_source or entry.options.get("pending_configuration") is not None:
        on_source_change()
    refresh_finance()
    runtime._record_performance("setup_total", setup_started)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    runtime = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if runtime is not None and not await runtime.executor.shutdown():
        _LOGGER.error("MultiCharge unload blocked by unconfirmed physical STOP")
        return False
    ok = False
    try:
        ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    finally:
        if not ok and runtime is not None:
            runtime.executor.cancel_shutdown()
            runtime.notify()
    if ok:
        unregister_sidebar_panel(hass)
        reconcile_frontend(hass)
        runtime = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        if runtime is not None:
            runtime.stop()
    return ok
