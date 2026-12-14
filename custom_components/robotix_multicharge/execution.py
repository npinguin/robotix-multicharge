"""Single native HA switch/current executor, strict admission and physical readback.

Only user-selected and activated switch entities can be controlled.
MultiCharge owns its own commands and reports capability-appropriate readback.
"""
from __future__ import annotations

import asyncio
import logging
from hashlib import sha256
from json import dumps
from math import floor, isfinite
from datetime import datetime, timedelta, timezone
from copy import deepcopy
from uuid import uuid4
from time import monotonic, perf_counter

from .source_evidence import (
    Evidence, binding, connection, intervals, native_connection_matches, native_connection_origin, number,
    soc_with_health, session_status,
)
from .configuration import (configuration_revision, plan_authority_unchanged, charger_activation_reason,
                            charger_is_active, charger_operating_grid,
                            is_plan_presentation_only_change, is_in_place_runtime_preference_change)
from .const import (DEFAULT_POWER_ADJUSTMENT_INTERVAL_MINUTES, MIN_AC_CURRENT_A,
                    DEFAULT_MAINTAIN_SOC_UNTIL_READY_BY,
                    DEFAULT_OPPORTUNISTIC_KIND)
from .history import receipt_overlaps
from .contracts import PlannedChargeSlot
from .planner import (resolve_recurring_ready_by, charging_window_allows,
                      qualified_price_policy_cap)

_LOGGER = logging.getLogger(__name__)
START_POWER_KW = 0.10
STOP_POWER_KW = 0.05
READBACK_SECONDS = 45
NATIVE_SERVICE_TIMEOUT_SECONDS = 45
DEFAULT_MANUAL_DURATION_MINUTES = 30
REQUEST_EPOCH_CAPACITY = 4096
LEGACY_REQUEST_CAPACITY = 4096
REQUEST_EPOCH_PREFIX = "mc1:"


def stop_power_limit(charger):
    """Small chargers must not mistake genuine charging for stopped."""
    rated = float(charger["rated_power_kw"])
    return max(0.002, min(STOP_POWER_KW, rated * 0.10))


def start_power_limit(charger):
    """Read back a positive fraction of qualified nominal charger power."""
    return max(stop_power_limit(charger) * 2,
               min(START_POWER_KW, float(charger["rated_power_kw"]) * 0.25))


def _assert_safe_expert_import(runtime, updated, *, source_changed=False):
    """Refuse structural import while any affected writer cannot prove idle.

    Inspect BOTH the currently installed writer and proposed owner/wiring.
    A new MultiCharge owner cannot take control of an externally active Charger.
    No import may consume unresolved stored commands as if they were idle.
    """
    current = runtime.configuration
    if not source_changed and updated == current:
        return
    if getattr(runtime, "_control_restore_failed", False):
        raise ValueError("CONTROL_STATE_UNVERIFIED: recover the original control Store and reload")
    if not source_changed and is_plan_presentation_only_change(current, updated):
        return
    before = {item["id"]: item for item in current["chargers"]}
    after = {item["id"]: item for item in updated["chargers"]}
    # The reconciliation gate protects physical writers, not harmless edits
    # to a monitoring-only site. No Charger is commissioned by editing a
    # name, price source or uncommissioned external Charger mapping.
    physical_writer = any(
        charger_is_active(row)
        for row in [*before.values(), *after.values()]
    )
    if not physical_writer:
        return
    executor = runtime.executor
    if (not executor._persistence_verified or executor._inflight
            or executor._start_pending or executor._current_pending
            or executor._stop_pending or executor._interrupted_sessions
            or executor._quarantine):
        raise ValueError("EXPERT_IMPORT_REQUIRES_RECONCILED_CONTROL_STATE")
    now = datetime.now(timezone.utc)
    for uid in before.keys() | after.keys():
        old = before.get(uid)
        proposed = after.get(uid)
        checked = [
            row for row in (old, proposed)
            if row and charger_is_active(row)
        ]
        if not checked:
            continue
        if uid in executor._sessions:
            raise ValueError(f"EXPERT_IMPORT_REQUIRES_VERIFIED_IDLE_CHARGERS: {uid} has an open MultiCharge session")
        for charger in checked:
            switch = executor._switch(
                runtime.hass, charger.get("control_entity")
            )
            power = number(
                runtime.hass, charger.get("power_entity"), "power", now
            )
            # Same already-OFF/no-owned-operation evidence as native unload.
            # Stale optional power alone cannot turn a known OFF endpoint
            # into an active session. A new owner or changed switch/power
            # mapping must not inherit that existing endpoint's evidence.
            same_endpoint = (old is not None and charger_is_active(old)
                             and old.get("control_entity") == charger.get("control_entity")
                             and old.get("power_entity") == charger.get("power_entity"))
            if (switch is None or switch.state != "off"
                    or (power.quality == "ok" and power.value > stop_power_limit(charger))
                    or (charger.get("power_entity") and power.quality != "ok"
                        and not same_endpoint)):
                raise ValueError(f"EXPERT_IMPORT_REQUIRES_VERIFIED_IDLE_CHARGERS: {charger['name']} ({uid}) must be idle for structural reload")


def _assert_safe_yaml_ui_commit(runtime, updated):
    """Recheck source and safety immediately before native Options Save."""
    before = runtime.configuration
    if before == updated:
        return
    if getattr(runtime, "_control_restore_failed", False):
        raise ValueError("CONTROL_STATE_UNVERIFIED: recover the original control Store and reload")
    # Existing preferences apply in place: no unload, no authority transfer.
    # Runtime execution/supervision enforces the updated goals and limits.
    in_place = (is_plan_presentation_only_change(before, updated)
                or is_in_place_runtime_preference_change(before, updated))
    if not in_place:
        # Structural changes still reload the HA platforms. Protect all
        # managed writers affected by that actual reload, not externally owned Chargers.
        _assert_safe_expert_import(runtime, updated)
    existing = {row["id"]: row for row in before["chargers"]}
    revised = {row["id"]: row for row in updated["chargers"]}
    old_assets = {a["id"]: a for a in before["assets"]}
    new_assets = {a["id"]: a for a in updated["assets"]}
    session_fields = ("requested_kwh", "requested_duration_minutes",
                      "requested_budget_amount", "requested_budget_currency",
                      "ready_by", "ready_by_repeat", "ready_by_weekdays",
                      "capacity_kwh", "charge_efficiency")
    for uid, old in existing.items():
        new = revised.get(uid)
        if new is not None and old.get("energy_entity") != new.get("energy_entity"):
            # The session baseline belongs to its original meter. Unrelated
            # writers need not be idle when a different meter is remapped.
            executor = runtime.executor
            if (uid in executor._sessions or uid in executor._start_pending
                    or uid in executor._current_pending or uid in executor._stop_pending
                    or uid in executor._interrupted_sessions or uid in executor._quarantine
                    or f"charger:{uid}" in executor._inflight
                    or (old.get("asset") is not None and old["asset"] in executor._inflight)):
                raise ValueError(f"charger_busy: {old['name']} ({uid}) meter belongs to an unresolved operation")
            switch = executor._switch(runtime.hass, old.get("control_entity"))
            power = number(runtime.hass, old.get("power_entity"), "power",
                           datetime.now(timezone.utc))
            if ((charger_is_active(old) and (switch is None or switch.state != "off"))
                    or (switch is not None and switch.state != "off")
                    or (power.quality == "ok" and power.value > stop_power_limit(old))):
                raise ValueError(f"charger_busy: {old['name']} ({uid}) meter change waits for idle")
        if uid in runtime.executor._interrupted_sessions:
            # Presentation-only edits do not alter the source or intent
            # used for recovery and must not force a manual reconciliation.
            def recovery_fields(row):
                return {k: v for k, v in (row or {}).items()
                        if k not in ("name", "plan_color")}
            if (recovery_fields(new) != recovery_fields(old)
                    or recovery_fields(old_assets.get(old.get("asset")))
                    != recovery_fields(new_assets.get(old.get("asset")))):
                raise ValueError(f"charger_busy: {old['name']} ({uid}) reconcile interrupted session first")
        if uid in runtime.executor._sessions or uid in runtime.executor._start_pending:
            old_asset = old_assets.get(old.get("asset"), {})
            new_asset = new_assets.get(old.get("asset"), {})
            session = runtime.executor._sessions.get(uid, {})
            target_changed = old_asset.get("target_soc") != new_asset.get("target_soc")
            direct_soc_edit = (session.get("soc_target") is not None
                               and new_asset.get("target_soc") is not None)
            if (any(old_asset.get(k) != new_asset.get(k) for k in session_fields)
                    or (target_changed and not direct_soc_edit)):
                raise ValueError(f"charger_busy: {old['name']} ({uid}) stop before replacing the active finite intent")
        if new is not None and old.get("control_owner") != new.get("control_owner"):
            executor = runtime.executor
            if (not executor._persistence_verified or uid in executor._sessions
                    or uid in executor._start_pending or uid in executor._quarantine
                    or f"charger:{uid}" in executor._inflight
                    or (old.get("asset") is not None and old["asset"] in executor._inflight)):
                raise ValueError(f"charger_busy: {old['name']} ({uid}) reconcile its own session first")
            switch = executor._switch(runtime.hass, old.get("control_entity"))
            measured = number(runtime.hass, old.get("power_entity"), "power",
                              datetime.now(timezone.utc))
            if (switch is not None and switch.state == "on") or (
                    measured.quality == "ok" and measured.value > stop_power_limit(old)):
                raise ValueError(f"charger_busy: {old['name']} ({uid}) stop before changing activation")
        # Selection/attribution is independent of names and user preferences.
        if new is None or (old.get("asset") == new.get("asset")
                           and old.get("dedicated_asset_id") == new.get("dedicated_asset_id")):
            continue
        executor = runtime.executor
        if uid in executor._sessions or uid in executor._start_pending:
            raise ValueError(f"charger_busy: {old['name']} ({uid}) has an open session")
        power = number(runtime.hass, old.get("power_entity"), "power",
                       datetime.now(timezone.utc))
        switch = executor._switch(runtime.hass, old.get("control_entity"))
        owned = (charger_is_active(old))
        # An assignment affects actual energy attribution, not hardware
        # certification. Keep the existing verified-idle rebind contract.
        if ((old.get("power_entity") and power.quality != "ok")
                or (power.quality == "ok" and power.value > stop_power_limit(old))
                or (switch is not None and switch.state != "off")
                or (owned and switch is None)
                or (switch is None and power.quality != "ok")):
            raise ValueError(f"charger_busy: {old['name']} ({uid}) assignment needs idle evidence")


class NativeSwitchExecutor:
    """Serialized physical command path for one controller, never a second planner."""

    def __init__(self, runtime):
        self.runtime = runtime
        self._lock = asyncio.Lock()
        self._outcomes = {}
        self._requests = {}  # legacy explicit IDs, never silently evicted
        self._epoch_requests = {}
        self.request_epoch = uuid4().hex
        self._quarantine = set()
        # A user Pause is a durable, charger-scoped admission hold. It is
        # neither a second planner nor an optimistic physical STOP receipt.
        self._paused = set()
        self._stopped = False
        self._draining = False
        self._supervising = False
        self._sessions = {}
        # Restored evidence is never an adopted live session or power grant.
        self._interrupted_sessions = {}
        self._start_pending = set()
        self._current_pending = set()
        self._stop_pending = set()
        self._stop_requested = set()
        self._urgent_stop_requests = set()
        self._source_stop_tasks = {}
        self._stop_diagnostics = {}
        # Volatile observation bookkeeping only; the existing checkpoint owns recovery.
        self._control_status = {}
        self._control_gaps = {}
        self._draw_samples = {}
        self._accepted = {}
        self._accepted_history = {}
        self._grants = {}
        self._grant_configuration = None
        self._grant_plan_revision = None
        self._grant_prices = ()
        self._last_advance = None
        self._last_power_adjustment_tick = None
        self._regulating = False
        self._completed = {}
        self._inflight = {}
        self._session_history = []
        self.session_history_revision = 0
        self._persistence_verified = True
        self._evidence_invalid = False
        # Current physical plug identity is volatile. Only an explicit
        # dedicated assignment may qualify a new fresh physical connection.
        self._plug_confirmations = {}
        self._plug_epochs = {}
        # Volatile, per configured Charger; an observed origin outage may
        # not reuse the older semantic bridge epoch on recovery.
        self._origin_lost_epochs = {}


    def _connection(self, charger, at):
        """Use the single canonical source reader and Charger-owned status map."""
        return connection(
            self.runtime.hass, charger.get("connected_entity"), at,
            connected_states=charger.get("connected_states"),
            disconnected_states=charger.get("disconnected_states"),
        )

    @staticmethod
    def duration_connection_allowed(observed):
        """An explicit finite switch request need not prove optional cable data."""
        if observed.quality == "ok":
            return observed.value is True
        return observed.reason in (
            "SOURCE_NOT_SELECTED", "SOURCE_MISSING", "SOURCE_UNAVAILABLE", "SOURCE_STALE",
        )

    def invalidate_connection_origin(self, charger):
        uid = charger["id"]
        previous = self._plug_epochs.pop(uid, None)
        self._plug_confirmations.pop(uid, None)
        if previous is not None:
            self._origin_lost_epochs[uid] = previous["connected_at"]

    def observe_connection_event(self, charger, old_state, new_state):
        """Track ordered native HA state transitions before refresh coalescing.

        A positive-to-positive mapped Charger substate transition can keep an
        already confirmed plug only when the prior raw state/timestamp exactly
        matches the epoch we actually witnessed. Any gap, unavailable state,
        disconnect, rebind or unexpected transition immediately drops identity.
        This handles an unplug/replug that occurs between two refresh ticks.
        The callback never issues a charger command.
        """
        uid = charger["id"]
        entity = charger.get("connected_entity")
        mapped = charger.get("connected_states")
        existing = self._plug_epochs.get(uid)
        raw_old = str(getattr(old_state, "state", "")).strip().casefold()
        raw_new = str(getattr(new_state, "state", "")).strip().casefold()
        new_at = getattr(new_state, "last_changed", None)
        old_at = getattr(old_state, "last_changed", None)
        origin = native_connection_origin(entity, new_state)
        if (not mapped and origin and origin == native_connection_origin(entity, old_state)
                and raw_old == raw_new
                and raw_new == ("on" if entity.startswith("binary_sensor.") else "connected")
                and native_connection_matches(new_state, self.runtime.hass.states.get(origin))):
            # An attribute-only native bridge update represents a substate
            # change, not a new cable. Reuse the ordered epoch guard below.
            mapped = (raw_new,)
        if (mapped and existing and existing.get("entity") == entity
                and raw_old in mapped and raw_new in mapped
                and existing.get("raw_state") == raw_old
                and isinstance(old_at, datetime) and old_at.utcoffset() is not None
                and isinstance(new_at, datetime) and new_at.utcoffset() is not None
                and existing.get("last_changed") ==
                    old_at.astimezone(timezone.utc).isoformat()
                # A real mapped positive-substate change advances time.
                # Same-raw attribute updates may preserve the same last_changed
                # timestamp, but provider re-creation must invalidate identity.
                and ((raw_old != raw_new and new_at > old_at)
                     or (raw_old == raw_new and new_at == old_at))):
            existing["raw_state"] = raw_new
            existing["last_changed"] = new_at.astimezone(timezone.utc).isoformat()
            return
        # Preserve no identity on an unobserved or non-continuous transition.
        # A subsequent fresh connected reading may start a NEW plug epoch,
        # using the current resident assignment, never a previous active session.
        self._plug_epochs.pop(uid, None)
        self._plug_confirmations.pop(uid, None)

    def observe_connection(self, charger, observed):
        """Observe continuity of a physical plug, not arbitrary Charger substates.

        A native provider may change Preparing -> Charging while the same
        connector remains occupied. Disconnect, unknown, stale, rebind and
        restart clear the transient epoch; no previous identity is persisted.
        """
        uid = charger["id"]
        entity = charger.get("connected_entity")
        source = self.runtime.hass.states.get(entity) if entity else None
        if observed.quality != "ok" or observed.value is not True:
            if observed.quality != "ok" and native_connection_origin(entity, source):
                self.invalidate_connection_origin(charger)
            else:
                self._plug_epochs.pop(uid, None)
                self._plug_confirmations.pop(uid, None)
            return None
        changed = getattr(source, "last_changed", None)
        if not isinstance(changed, datetime) or changed.utcoffset() is None:
            self._plug_epochs.pop(uid, None)
            self._plug_confirmations.pop(uid, None)
            return None
        changed_at = changed.astimezone(timezone.utc).isoformat()
        raw_state = str(source.state).strip().casefold()
        existing = self._plug_epochs.get(uid)
        if existing and existing["entity"] == entity:
            if existing["last_changed"] == changed_at and (
                    existing["raw_state"] == raw_state):
                return existing["connected_at"]
            # Even mapped positive substates must not preserve an Asset based
            # solely on the latest snapshot: an unseen disconnect/replug
            # may have occurred. Only observe_connection_event can advance
            # this epoch using the ordered native HA event old/new pair.
        connected_at = changed_at
        lost = self._origin_lost_epochs.get(uid)
        if lost is not None:
            # The recovered native observation, not wall-clock now(), is
            # the earliest defensible new identity after an observed gap.
            observed_at = observed.observed_at
            if observed_at is None or observed_at <= datetime.fromisoformat(lost):
                return None
            connected_at = max(changed, observed_at).astimezone(timezone.utc).isoformat()
            self._origin_lost_epochs.pop(uid, None)
        self._plug_epochs[uid] = {
            "entity": entity, "connected_at": connected_at,
            "last_changed": changed_at, "raw_state": raw_state,
        }
        self._plug_confirmations.pop(uid, None)
        return connected_at

    def connection_confirmation(self, charger, at):
        """Associate a fresh physical plug with the user's current assignment.

        Assignment is the resident declaration, not OEM vehicle recognition.
        Never carry a previous plug epoch into an active/inflight session.
        All existing electrical, ownership, connection and readback gates apply.
        """
        uid = charger["id"]
        observed = self._connection(charger, at)
        epoch = self.observe_connection(charger, observed)
        if epoch is None:
            return None
        receipt = self._plug_confirmations.get(uid)
        if (not receipt
                or receipt["asset_id"] != charger.get("asset")
                or receipt["connected_at"] != epoch):
            self._plug_confirmations.pop(uid, None)
            asset_id = charger.get("asset")
            asset = next((a for a in self.runtime.configuration["assets"]
                          if a["id"] == asset_id), None)
            if not asset:
                return None
            if asset.get("temporary") and datetime.fromisoformat(asset["expires_at"]) <= at:
                return None
            return {"asset_id": asset_id, "connected_at": epoch,
                    "confirmed_at": epoch, "basis": "user_assignment"}
        return {**receipt, "basis": "manual_confirmation"}

    def confirm_current_connection(self, charger_id, *, at=None):
        """Confirm the selected vehicle against one presently observed plug.

        Called by the owning HA-native Charger button under executor lock.
        This changes identity evidence only; it sends NO physical command.
        """
        now = at or datetime.now(timezone.utc)
        charger = next((c for c in self.runtime.configuration["chargers"]
                        if c["id"] == charger_id), None)
        if charger is None:
            return {"status": "rejected", "reason": "UNKNOWN_CHARGER"}
        asset = charger.get("asset")
        if not asset or not any(a["id"] == asset
                                for a in self.runtime.configuration["assets"]):
            return {"status": "rejected", "reason": "SELECT_VEHICLE_FIRST"}
        observed = self._connection(charger, now)
        if observed.quality != "ok" or observed.value is not True:
            self.observe_connection(charger, observed)
            return {"status": "rejected", "reason": "CURRENT_PHYSICAL_CONNECTION_UNKNOWN"}
        epoch = self.observe_connection(charger, observed)
        if epoch is None:
            return {"status": "rejected", "reason": "PLUG_INSTANCE_UNVERIFIED"}
        record = {
            "asset_id": asset,
            "connected_at": epoch,
            "confirmed_at": now.astimezone(timezone.utc).isoformat(),
        }
        self._plug_confirmations[charger_id] = record
        self.runtime.notify()
        return {"status": "confirmed", "reason": "CURRENT_PLUG_ASSET_CONFIRMED",
                **record}

    def _intent_key(self, asset, charger, occurrence):
        """Stable one-intent fingerprint; mutable SoC readings are never identity."""
        data = {
            "asset": asset["id"],
            "requested_kwh": asset.get("requested_kwh"),
            "duration": asset.get("requested_duration_minutes"),
            "target_soc": asset.get("target_soc"),
            "soc_source": asset.get("soc_entity"),
            "capacity": asset.get("capacity_kwh"),
            "efficiency": asset.get("charge_efficiency"),
            "ready_by": asset.get("ready_by"),
            "repeat": asset.get("ready_by_repeat", "none"),
            "occurrence": occurrence.isoformat() if isinstance(
                occurrence, datetime
            ) else occurrence,
        }
        # Preserve fingerprints for every existing non-budget legacy intent.
        # Additional fields are incorporated only when actually configured.
        for field in ("requested_budget_amount", "requested_budget_currency",
                      "ready_by_weekdays"):
            if asset.get(field) is not None:
                data[field] = asset[field]
        return sha256(dumps(data, sort_keys=True).encode()).hexdigest()

    def measured_intent_usage(self, asset, charger, occurrence, at=None):
        """Measured progress follows the Asset's intent, never its former Charger."""
        now = at or datetime.now(timezone.utc)
        key = self._intent_key(asset, charger, occurrence)
        energy, duration, budget_amount = 0.0, 0.0, 0.0
        money_requested = asset.get("requested_budget_amount") is not None
        for receipt in self._session_history:
            if (receipt.get("intent_key") != key
                    or receipt.get("asset_id") != asset["id"]):
                continue
            if receipt.get("continuity_quality") == "unknown" or receipt.get("duration_minutes") is None or (
                    receipt.get("physical_stop_confirmed") is not True and not (
                        asset.get("requested_duration_minutes") is not None
                        and receipt.get("switch_stop_confirmed") is True)):
                return {"energy_kwh": None, "duration_minutes": None,
                        "budget_amount": None}
            if money_requested:
                cost = receipt.get("budget_accrued_cost")
                if (receipt.get("budget_cost_quality") not in (
                        "qualified_effective_meter_increments",
                        "conservative_effective_upper_bound")
                        or cost is None):
                    return {"energy_kwh": None, "duration_minutes": None,
                            "budget_amount": None}
                budget_amount += cost
            duration += receipt["duration_minutes"]
            value = receipt.get("actual_energy_kwh")
            if asset.get("requested_kwh") is not None:
                if value is None:
                    return {"energy_kwh": None, "duration_minutes": None}
                energy += value
        for uid, session in self._sessions.items():
            if (session.get("asset_id") != asset["id"]
                    or session.get("intent_key") != key):
                continue
            duration += max(0, (now - session["started_at"]).total_seconds() / 60)
            if money_requested:
                if session.get("budget_quality") not in (
                        "qualified_effective_meter_increments",
                        "conservative_effective_upper_bound"):
                    return {"energy_kwh": None, "duration_minutes": None,
                            "budget_amount": None}
                budget_amount += session.get("budget_cost", 0.0)
            if asset.get("requested_kwh") is not None:
                source = next((c.get("energy_entity") for c in
                               self.runtime.configuration["chargers"]
                               if c["id"] == uid), None)
                if source is None or session.get("starting_energy_kwh") is None:
                    return {"energy_kwh": None, "duration_minutes": None}
                sample = number(self.runtime.hass, source, "energy", now)
                if sample.quality != "ok" or sample.value < session["starting_energy_kwh"] - 0.00001:
                    return {"energy_kwh": None, "duration_minutes": None}
                energy += max(0, sample.value - session["starting_energy_kwh"])
        return {"energy_kwh": round(energy, 6),
                "duration_minutes": round(duration, 4),
                "budget_amount": round(budget_amount, 6)}

    @staticmethod
    def _closes_soc_occurrence(asset, deadline):
        return (deadline is not None and asset.get("target_soc") is not None
                and not asset.get("maintain_soc_until_ready_by", DEFAULT_MAINTAIN_SOC_UNTIL_READY_BY)
                and all(asset.get(k) is None for k in (
                    "requested_kwh", "requested_duration_minutes", "requested_budget_amount")))

    def intent_completed(self, asset, charger, deadline):
        if (all(asset.get(k) is None for k in (
                "requested_kwh", "requested_duration_minutes", "requested_budget_amount"))
                and not self._closes_soc_occurrence(asset, deadline)):
            return False
        key = self._intent_key(asset, charger, deadline)
        return self._completed.get(asset["id"]) == key

    _RECOVERY_SOURCES = ("control_entity", "connected_entity", "power_entity", "energy_entity")

    def _recovery_checkpoints(self):
        """Persist only facts needed to reconcile an interrupted owned session."""
        result = deepcopy(self._interrupted_sessions)
        chargers = {row["id"]: row for row in self.runtime.configuration["chargers"]}
        for uid, session in self.session_snapshot(include_unqualified=True).items():
            charger = chargers.get(uid)
            if charger is None:
                continue
            result[uid] = {
                "session": session,
                "sources": {key: charger.get(key) for key in self._RECOVERY_SOURCES},
                "switch_on_since": None if uid in self._control_gaps else session.get("switch_on_since"),
                **({"control_lost_at": self._control_gaps[uid].isoformat()}
                   if uid in self._control_gaps else {}),
            }
        return result

    def _validated_interrupted(self, snapshot, configured, inflight):
        """Stage restart evidence before adopting any control state."""
        rows = snapshot.get("interrupted_sessions", {})
        if not isinstance(rows, dict) or len(rows) > len(configured):
            raise ValueError("invalid interrupted sessions")
        checked = {}
        for uid, row in rows.items():
            if uid not in configured or not isinstance(row, dict):
                raise ValueError("invalid interrupted charger identity")
            sources, session = row["sources"], row["session"]
            if (not isinstance(sources, dict) or set(sources) != set(self._RECOVERY_SOURCES)
                    or any(v is not None and (not isinstance(v, str) or "." not in v)
                           for v in sources.values()) or not isinstance(session, dict)):
                raise ValueError("invalid interrupted source evidence")
            asset = session["asset_id"]
            if asset is not None and not isinstance(asset, str):
                raise ValueError("invalid interrupted asset identity")
            hold = asset or f"charger:{uid}"
            if hold not in inflight or (asset is not None and session["intent_key"] != inflight[hold]):
                raise ValueError("interrupted session has no matching durable intent")
            pending = row.get("pending", False)
            if type(pending) is not bool or type(session.get("resident_override", False)) is not bool:
                raise ValueError("invalid interrupted command phase")
            if pending:
                stamp = datetime.fromisoformat(session["started_at"])
                if (stamp.utcoffset() is None or row.get("switch_on_since") is not None
                        or session.get("confirmed_at") is not None
                        or type(session.get("duration_without_connection")) is not bool):
                    raise ValueError("invalid pending START evidence")
                if session.get("requested_budget_currency") is not None and not isinstance(
                        session["requested_budget_currency"], str):
                    raise ValueError("invalid pending budget currency")
                checked[uid] = deepcopy(row)
                continue
            for field in ("started_at", "confirmed_at", "hard_stop_at"):
                stamp = datetime.fromisoformat(session[field])
                if stamp.utcoffset() is None:
                    raise ValueError("invalid interrupted session timestamp")
            begun, confirmed, end = (datetime.fromisoformat(session[field]) for field in
                                     ("started_at", "confirmed_at", "hard_stop_at"))
            if not begun <= confirmed or end < begun:
                raise ValueError("invalid interrupted session interval")
            for value in (row.get("switch_on_since"), row.get("control_lost_at"), session.get("connection_epoch"),
                          session.get("budget_last_meter_at"), session.get("last_physical_readback")):
                if value is not None and datetime.fromisoformat(value).utcoffset() is None:
                    raise ValueError("invalid interrupted observation timestamp")
            for field in ("requested_kwh", "requested_duration_minutes", "requested_budget_amount",
                          "starting_energy_kwh", "actual_energy_kwh", "budget_cost",
                          "budget_last_meter_value", "target_current_a", "soc_target"):
                value = session.get(field)
                if value is not None and (type(value) not in (int, float)
                                          or not isfinite(value) or value < 0):
                    raise ValueError("invalid interrupted session progress")
            if session.get("requested_budget_amount") is not None and (
                    not isinstance(session.get("requested_budget_currency"), str)
                    or session.get("budget_quality") not in (
                        "qualified_effective_meter_increments",
                        "conservative_effective_upper_bound", "unknown")
                    or session.get("budget_cost") is None):
                raise ValueError("invalid interrupted budget evidence")
            checked[uid] = deepcopy(row)
        return checked

    def _recovery_session_for_stop(self, charger, switch, at):
        """Recover receipt evidence only when original physical continuity is observed.

        A fresh switch or plug epoch is not the previous epoch. Unknown history
        retains the durable intent and checkpoint, never restarts a full goal.
        """
        row = self._interrupted_sessions.get(charger["id"])
        if row is None or row.get("pending") or row.get("control_lost_at") or switch.state != "on":
            return None
        if row["sources"] != {key: charger.get(key) for key in self._RECOVERY_SOURCES}:
            return None
        session = row["session"]
        if session.get("asset_id") != charger.get("asset"):
            return None
        observed_on = getattr(switch, "last_changed", None)
        if (observed_on is None or row.get("switch_on_since") is None
                or observed_on != datetime.fromisoformat(row["switch_on_since"])):
            return None
        if not session.get("duration_without_connection"):
            identity = self.connection_confirmation(charger, at)
            if identity is None or identity.get("connected_at") != session.get("connection_epoch"):
                return None
        recovered = deepcopy(session)
        for field in ("started_at", "confirmed_at", "hard_stop_at", "budget_last_meter_at",
                      "last_physical_readback"):
            if recovered.get(field) is not None:
                recovered[field] = datetime.fromisoformat(recovered[field])
        return recovered

    def restore_state(self, snapshot):
        """Restore decision evidence only; NEVER restore physical ownership."""
        if snapshot is None:
            return
        try:
            if not isinstance(snapshot, dict) or snapshot.get("schema_major") != 1:
                raise ValueError("invalid persisted control schema")
            completed = snapshot["completed"]
            inflight = snapshot["inflight"]
            rows = snapshot["accepted"]
            sessions = snapshot.get("sessions", [])
            paused = snapshot.get("paused", [])
            configured = {c["id"] for c in self.runtime.configuration["chargers"]}
            if (not isinstance(paused, list) or len(paused) != len(set(paused))
                    or any(not isinstance(uid, str) or uid not in configured
                           for uid in paused)):
                raise ValueError("invalid paused charger state")
            if not isinstance(sessions, list):
                raise ValueError("invalid session history")
            if not isinstance(completed, dict) or not isinstance(inflight, dict):
                raise ValueError("invalid persisted intents")
            if not isinstance(rows, list) or len(rows) > 2000:
                raise ValueError("invalid accepted history")
            if not all(isinstance(k, str) and isinstance(x, str)
                       for d in (completed, inflight) for k, x in d.items()):
                raise ValueError("invalid intent fingerprints")
            history = {}
            for row in rows:
                start = datetime.fromisoformat(row["start"])
                end = datetime.fromisoformat(row["end"])
                if start.tzinfo is None or end.tzinfo is None or end <= start:
                    raise ValueError("invalid accepted slot")
                if row["status"] != "accepted" or not isinstance(row["charger_id"], str):
                    raise ValueError("invalid accepted outcome")
                confirmed = datetime.fromisoformat(row["confirmed_from"]) if row.get("confirmed_from") else start
                if not start <= confirmed < end:
                    raise ValueError("invalid accepted confirmation time")
                previous = confirmed
                close = datetime.fromisoformat(row["closed_at"]) if row.get("closed_at") else end
                if not confirmed <= close <= end:
                    raise ValueError("invalid accepted closing time")
                for change in row.get("changes", []):
                    stamp = datetime.fromisoformat(change["at"])
                    if not previous < stamp < close or any(
                            type(change[k]) not in (float, int) or not isfinite(change[k])
                            or change[k] < 0 for k in ("current_a", "power_kw")):
                        raise ValueError("invalid accepted modulation")
                    previous = stamp
                record = {**row, "start": start, "end": end}
                history[(record["charger_id"], start)] = record
            receipts = []
            for row in sessions:
                if not isinstance(row, dict):
                    raise ValueError("invalid session receipt")
                begun = datetime.fromisoformat(row["started_at"])
                ended = datetime.fromisoformat(row["ended_at"])
                if (begun.utcoffset() is None or ended.utcoffset() is None
                        or ended < begun or not isinstance(row["charger_id"], str)
                        or (row["asset_id"] is not None
                            and not isinstance(row["asset_id"], str))):
                    raise ValueError("invalid session identity")
                if row.get("intent_key") is not None and not isinstance(row["intent_key"], str):
                    raise ValueError("invalid receipt intent")
                duration = row.get("duration_minutes")
                unknown = row.get("continuity_quality") == "unknown"
                if unknown:
                    if (duration is not None or row.get("actual_energy_kwh") is not None
                            or row.get("cost") is not None or row.get("budget_accrued_cost") is not None
                            or row.get("physical_stop_confirmed") is not False
                            or row.get("switch_stop_confirmed") is not False
                            or row.get("recovery_stop_confirmed") is not True):
                        raise ValueError("invalid unknown-continuity receipt")
                elif duration is not None and (
                        type(duration) not in (int, float) or not isfinite(duration) or duration < 0
                        or duration > (ended - begun).total_seconds() / 60 + 0.002):
                    raise ValueError("invalid session duration")
                for field in ("physical_stop_confirmed", "switch_stop_confirmed"):
                    if field in row and type(row[field]) is not bool:
                        raise ValueError("invalid STOP evidence")
                amount = row.get("actual_energy_kwh")
                if amount is not None and (
                    type(amount) not in (int, float)
                    or not isfinite(amount) or amount < 0
                ):
                    raise ValueError("invalid session energy")
                cost = row.get("cost")
                if cost is not None and (
                    type(cost) not in (int, float) or not isfinite(cost)
                    or amount is None or not isinstance(row.get("currency"), str)
                ):
                    raise ValueError("invalid session valuation")
                budget = row.get("budget_accrued_cost")
                if budget is not None and (
                        type(budget) not in (float, int) or not isfinite(budget)
                        or budget < 0
                        or row.get("budget_cost_quality") not in (
                            "qualified_effective_meter_increments",
                            "conservative_effective_upper_bound")
                        or not isinstance(row.get("budget_currency"), str)):
                    raise ValueError("invalid budget progress receipt")
                receipts.append(dict(row))
            interrupted = self._validated_interrupted(snapshot, configured, inflight)
            # Adopt ALL persisted decision evidence only after the *last*
            # field has passed validation. A corrupt trailing receipt cannot
            # partially alter pause, intent or attribution on this runtime.
            self._completed = dict(completed)
            self._inflight = dict(inflight)
            # Recovery checkpoints independently block admission until a
            # verified STOP reconciles them. Never turn a restart into an
            # explicit resident automation hold or replay the old session.
            self._paused = set(paused)
            self._accepted_history = history
            self._session_history = receipts
            self._interrupted_sessions = interrupted
            self.session_history_revision += 1
        except (ValueError, KeyError, TypeError, OverflowError):
            self._persistence_verified = False
            self._evidence_invalid = True
            _LOGGER.error("Invalid charging control state: physical START held")

    def export_state(self):
        """Small native HA control receipt; never a competing meter history."""
        return {
            "schema_major": 1,
            "completed": dict(self._completed),
            "paused": sorted(self._paused),
            # Financial attribution is a short-lived live handoff, not a
            # restart-replayable physical identity claim. Keep all other history.
            "sessions": [{key: value for key, value in row.items() if key != "finance_window"}
                         for row in self._session_history],
            "inflight": dict(self._inflight),
            "interrupted_sessions": self._recovery_checkpoints(),
            "accepted": [
                {**record, "start": record["start"].isoformat(),
                 "end": record["end"].isoformat()}
                for record in self.accepted_slots().values()
            ],
        }

    def detach(self):
        """Retire volatile peer protection after the verified unload path."""
        self._stopped = True
        for task in self._source_stop_tasks.values():
            if not task.done():
                task.cancel()
        self._source_stop_tasks.clear()

    def unresolved_intent_keys(self):
        """A healthy peer session cannot hide another unresolved durable hold."""
        covered = set()
        for uid, session in self._sessions.items():
            asset = session.get("asset_id")
            key = asset or f"charger:{uid}"
            if key in self._inflight and (asset is None or
                    self._inflight[key] == session.get("intent_key")):
                covered.add(key)
        for uid in self._start_pending:
            row = self._interrupted_sessions.get(uid)
            if row and row.get("pending"):
                session = row["session"]
                asset = session.get("asset_id")
                key = asset or f"charger:{uid}"
                if key in self._inflight and (asset is None or
                        self._inflight[key] == session.get("intent_key")):
                    covered.add(key)
        return self._inflight.keys() - covered

    def automatic_demand_blocker(self, charger_id, asset_id=None):
        """Explain executor-owned holds without exposing its command registries."""
        if not getattr(self.runtime, "file_source_verified", True):
            return "FILE_SOURCE_NOT_APPLIED"
        if charger_id in self._paused:
            return "USER_PAUSED"
        if charger_id in self._control_gaps or (charger_id in self._interrupted_sessions
                and charger_id not in self._start_pending):
            return "UNRESOLVED_PREVIOUS_CHARGE_INTENT"
        if self._sessions.get(charger_id, {}).get("manual_mode") is not None:
            return "MANUAL_CHARGING_ACTIVE"
        if (asset_id in self._inflight and charger_id not in self._sessions
                and charger_id not in self._start_pending and charger_id not in self._grants):
            return "UNRESOLVED_PREVIOUS_CHARGE_INTENT"
        return None

    def snapshot(self):
        return {uid: dict(record) for uid, record in self._outcomes.items()}

    def has_adjacent_accepted_grant(self, quarter_start):
        """Whether the existing lifecycle needs to requalify a prior grant."""
        return any(row["end"] == quarter_start for row in self._accepted.values())

    def planning_continuity(self, at):
        """Qualified owner identity for equal-cost planning hints, not grants."""
        quarter = at.replace(minute=(at.minute // 15) * 15, second=0, microsecond=0)
        if quarter < at:
            quarter += timedelta(minutes=15)
        result = {}
        if self._stopped or self._admission_block_reason or not self._persistence_verified:
            return result
        for uid, record in self._accepted.items():
            session = self._sessions.get(uid)
            original = record.get("_configuration")
            if (not session or session.get("manual_mode") is not None
                    or not session.get("asset_id") or session["asset_id"] != record.get("asset_id")
                    or not record["start"] <= at <= record["end"]
                    or quarter > record["end"] or original is None
                    or uid in (self._paused | self._quarantine | self._stop_requested)
                    or not plan_authority_unchanged(original, self.runtime.configuration,
                        allow_adjustment_cadence=True, continuing_charger_id=uid)):
                continue
            result[uid] = session["asset_id"]
        return result

    def owned_session(self, charger_id):
        """Read-only copy of the executor-owned session, preserving native times."""
        session = self._sessions.get(charger_id)
        return deepcopy(session) if session is not None and charger_id not in self._control_gaps else None

    def manual_capacity_reservations(self, chargers, at):
        """Reserve the authorized ceiling, never forecast measured draw."""
        reservations = []
        quarter = at.replace(minute=(at.minute // 15) * 15, second=0, microsecond=0)
        if quarter < at:
            quarter += timedelta(minutes=15)
        for uid, session in self._sessions.items():
            owner = chargers.get(uid)
            if owner is None or session.get("manual_mode") is None:
                continue
            end = min(session["hard_stop_at"], at + timedelta(hours=48))
            variable = owner.control_kind == "variable_current"
            amps = session.get("target_current_a") if variable else owner.fixed_current_a
            kw = (amps * owner.voltage_v * owner.phase_count / 1000
                  if variable and amps is not None and owner.voltage_v and owner.phase_count
                  else owner.rated_power_kw)
            cursor = quarter
            while cursor < end:
                reservations.append(PlannedChargeSlot(
                    uid, session.get("asset_id"), cursor, cursor + timedelta(minutes=15),
                    kw, amps if variable else None))
                cursor += timedelta(minutes=15)
        return reservations

    def session_snapshot(self, *, include_unqualified=False):
        """Publish observed sessions; only the durable checkpoint retains a gap."""
        return {
            uid: {
                key: value.isoformat() if isinstance(value, datetime) else value
                for key, value in record.items() if key not in ("_planning_soc_anchor", "_finance_window")
            }
            for uid, record in self._sessions.items()
            if include_unqualified or uid not in self._control_gaps
        }

    def completed_sessions(self, *, limit=None, charger_id=None, asset_id=None,
                           start=None, end=None):
        """Filter before copying; only presentation callers limit the view."""
        if limit is not None and limit <= 0:
            return []
        rows = []
        history = self._session_history if limit is None else reversed(self._session_history)
        for row in history:
            if (charger_id is not None and row["charger_id"] != charger_id
                    or asset_id is not None and row["asset_id"] != asset_id
                    or start is not None and end is not None
                    and not receipt_overlaps(row, start, end)):
                continue
            rows.append(dict(row))
            if limit is not None and len(rows) == limit:
                break
        if limit is not None:
            rows.reverse()
        return rows

    def _archive_session(self, charger_id, finished_at, reason, *, recovered_session=None, decision=None):
        """Only a physically confirmed STOP may produce a completed receipt."""
        session = recovered_session if recovered_session is not None else self._sessions.get(charger_id)
        if session is None:
            return
        charger = next((c for c in self.runtime.configuration["chargers"]
                        if c["id"] == charger_id), None)
        begun = session["started_at"]
        end = max(finished_at or datetime.now(timezone.utc), begun)
        source = charger.get("energy_entity") if charger else None
        # Final physical STOP must reconcile the last meter increment, even
        # if a user pressed STOP before the 60-second budget supervisor poll.
        # This reuses the SAME source-qualified budget accounting path.
        if charger and session.get("budget_quality") in (
                "qualified_effective_meter_increments", "conservative_effective_upper_bound"):
            self._update_budget_progress(charger, session, end)
        delivered, meter_at, sample = None, None, None
        meter_reason = session.get("energy_evidence_reason", "BASELINE_UNAVAILABLE")
        if session["starting_energy_kwh"] is not None and source:
            sample = number(self.runtime.hass, source, "energy", datetime.now(timezone.utc))
            if (sample.quality == "ok" and sample.observed_at is not None
                    and sample.observed_at >= begun):
                delta = sample.value - session["starting_energy_kwh"]
                if delta >= -0.00001:
                    delivered = round(max(delta, 0), 6)
                    meter_at = sample.observed_at.isoformat()
                    meter_reason = "OK"
                else:
                    meter_reason = "SESSION_ENERGY_METER_RESET"
            else:
                meter_reason = (sample.reason if sample.quality != "ok"
                                else "METER_SAMPLE_BEFORE_SESSION")
        if session.get("budget_cost") is not None:
            last_meter = session.get("budget_last_meter_value")
            # Never persist a "qualified" zero-cost receipt if independently
            # measured energy exists after the last proven tariff increment.
            if (delivered is None or sample is None or last_meter is None
                    or sample.value > last_meter + 0.000001
                    or sample.value < last_meter - 0.000001):
                session["budget_quality"] = "unknown"
        cost, currency = None, None
        if (delivered is not None and self.runtime.observations.get(
                "sources", {}).get("tariff_quality") == "OK"):
            matching = [p for p in self.runtime.price_slots
                        if p.start <= begun and p.end >= end]
            if len(matching) == 1 and matching[0].basis == "effective":
                cost = round(delivered * matching[0].effective_price_per_kwh, 6)
                currency = matching[0].currency
        finance_window = self.finance_window(charger_id, end) if recovered_session is None and reason != "NATIVE_SWITCH_STATE" else None
        self._session_history.append({
            **({"finance_window": dict(finance_window, phase="completed")} if finance_window else {}),
            "charger_id": charger_id, "asset_id": session["asset_id"],
            "intent_key": session.get("intent_key"),
            "started_at": begun.isoformat(), "ended_at": end.isoformat(),
            "duration_minutes": (None if session.get("enabled_before_draw")
                                 else round((end - begun).total_seconds() / 60, 3)),
            "actual_energy_kwh": delivered,
            "energy_quality": "measured" if delivered is not None else "unknown",
            "energy_evidence_reason": meter_reason,
            "meter_entity": source, "meter_observed_at": meter_at,
            "cost": cost, "currency": currency,
            "cost_quality": "qualified_effective_tariff" if cost is not None else "unknown",
            "stop_reason": reason, "physical_stop_decision": decision,
            "physical_stop_confirmed": reason != "NATIVE_SWITCH_STATE",
            "switch_stop_confirmed": True,
            "budget_accrued_cost": (
                session.get("budget_cost")
                if session.get("budget_quality") in (
                    "qualified_effective_meter_increments",
                    "conservative_effective_upper_bound")
                else None
            ),
            "budget_cost_quality": session.get("budget_quality", "not_applicable"),
            "budget_currency": session.get("requested_budget_currency"),
            **({"draw_evidence": session["draw_evidence"]}
               if session.get("draw_evidence") and reason != "NATIVE_SWITCH_STATE" else {}),
        })
        self.session_history_revision += 1

    def _close_unknown_interruption(self, uid, observed_at, reason, *, decision=None):
        """Retain the original intent with UNKNOWN progress after verified STOP.

        This receipt is not an attributable physical session interval. Its
        timestamps bound the incident, not measured charging duration.
        """
        row = self._interrupted_sessions.get(uid)
        charger = next((c for c in self.runtime.configuration["chargers"]
                        if c["id"] == uid), None)
        if (row is None or charger is None or observed_at is None
                or row["sources"]["control_entity"] != charger.get("control_entity")
                or (reason != "NATIVE_SWITCH_STATE"
                    and row["sources"]["power_entity"] != charger.get("power_entity"))):
            return False
        session = row["session"]
        begun = datetime.fromisoformat(session["started_at"])
        if observed_at < begun or (row.get("control_lost_at") and
                observed_at < datetime.fromisoformat(row["control_lost_at"])):
            return False
        self._session_history.append({
            "charger_id": uid, "asset_id": session["asset_id"],
            "intent_key": session.get("intent_key"),
            "started_at": session["started_at"], "ended_at": observed_at.isoformat(),
            "duration_minutes": None, "actual_energy_kwh": None,
            "energy_quality": "unknown", "meter_entity": row["sources"]["energy_entity"],
            "meter_observed_at": None, "cost": None, "currency": None,
            "cost_quality": "unknown", "stop_reason": reason, "physical_stop_decision": decision,
            "physical_stop_confirmed": False, "switch_stop_confirmed": False,
            "continuity_quality": "unknown", "recovery_stop_confirmed": True,
            "budget_accrued_cost": None, "budget_cost_quality": "unknown",
            "budget_currency": session.get("requested_budget_currency"),
        })
        self.session_history_revision += 1
        self._inflight.pop(session["asset_id"] or f"charger:{uid}", None)
        self._interrupted_sessions.pop(uid, None)
        return True

    def accepted_slots(self):
        """Actual admitted slots only, never future proposals masquerading as execution."""
        threshold = datetime.now(timezone.utc) - timedelta(hours=48)
        return {
            key: deepcopy(value) for key, value in self._accepted_history.items()
            if value["end"] >= threshold
        }

    def capabilities(self):
        """Expose exact current action eligibility; no optimistic UI guessing."""
        result = {}
        at = datetime.now(timezone.utc)
        for configured in self.runtime.configuration["chargers"]:
            charger = self.effective_charger(configured)
            uid = charger["id"]
            grid = charger_operating_grid(charger)
            minimum_current = grid[0] if grid else charger.get("min_current_a")
            if self._stopped:
                reason = "INTEGRATION_UNLOADED"
            elif self._admission_block_reason:
                reason = self._admission_block_reason
            elif not self._persistence_verified:
                reason = "CONTROL_STATE_UNVERIFIED"
            elif charger.get("kind") not in ("on_off", "variable_current"):
                reason = "CHARGER_CONTROL_UNSUPPORTED"
            elif not str(charger.get("control_entity", "")).startswith("switch."):
                reason = "NATIVE_SWITCH_REQUIRED"
            elif charger_activation_reason(charger):
                reason = charger_activation_reason(charger)
            elif self._switch(self.runtime.hass, charger["control_entity"]) is None:
                reason = "NATIVE_SWITCH_UNAVAILABLE"
            elif uid in self._paused:
                reason = "USER_PAUSED"
            elif self._switch(self.runtime.hass, charger["control_entity"]).state == "on":
                reason = "SWITCH_ALREADY_ON"
            else:
                reason = self._admit_start(charger, at, target_current=minimum_current if charger.get("kind") == "variable_current" else None)
            stop_allowed = (
                not self._stopped
                and charger.get("kind") in ("on_off", "variable_current")
                and charger_is_active(charger)
                and self._switch(self.runtime.hass, charger.get("control_entity")) is not None
            )
            # Keep a real, actionable readiness reason even on an
            # uncommissioned/empty site. Finite manual intent is a legitimate
            # UI preparation; physical START remains guarded by the executor.
            if charger.get("asset") is not None:
                manual_reason = "MANUAL_ONE_OFF_REQUIRES_UNASSIGNED_CHARGER"
            elif self._stopped:
                manual_reason = "INTEGRATION_UNLOADED"
            elif self._admission_block_reason:
                manual_reason = self._admission_block_reason
            elif not self._persistence_verified:
                manual_reason = "CONTROL_STATE_UNVERIFIED"
            elif charger_activation_reason(charger):
                manual_reason = charger_activation_reason(charger)
            elif not str(charger.get("control_entity", "")).startswith("switch."):
                manual_reason = "NATIVE_SWITCH_REQUIRED"
            elif self._switch(self.runtime.hass, charger["control_entity"]) is None:
                manual_reason = "NATIVE_SWITCH_UNAVAILABLE"
            elif self._switch(self.runtime.hass, charger["control_entity"]).state != "off":
                manual_reason = "SWITCH_ALREADY_ON"
            else:
                manual_reason = self._admit_start(
                    charger, at,
                    target_current=minimum_current if charger.get("kind") == "variable_current" else None,
                    manual_request={"duration_minutes": DEFAULT_MANUAL_DURATION_MINUTES},
                )
            if manual_reason is None and uid in self._quarantine:
                manual_reason = "PREVIOUS_COMMAND_UNCONFIRMED"
            # Shared actual admission checks, evaluated for each finite goal.
            # A duration-only guest must not borrow the readiness of a meter goal.
            goals = {"duration": manual_reason or "READY"}
            for goal, request in (
                ("energy", {"energy_kwh": 1}),
                ("budget", {"cost_amount": 1, "currency": "EUR"}),
            ):
                if manual_reason not in (None, "PHYSICAL_CONNECTION_UNVERIFIED",
                                         "INDEPENDENT_POWER_UNAVAILABLE"):
                    goal_reason = manual_reason
                else:
                    goal_reason = self._admit_start(
                        charger, at, target_current=minimum_current if charger.get("kind") == "variable_current" else None, manual_request=request,
                    )
                if goal_reason is None and uid in self._quarantine:
                    goal_reason = "PREVIOUS_COMMAND_UNCONFIRMED"
                goals[goal] = goal_reason or "READY"
            resident_goals = {}
            for goal, request in (("goal", {}), ("duration", {"duration_minutes": DEFAULT_MANUAL_DURATION_MINUTES}),
                                  ("energy", {"energy_kwh": 1}), ("budget", {"cost_amount": 1, "currency": "EUR"})):
                reason_local = self._resident_start_reason(charger, at, request)
                resident_goals[goal] = reason_local or "READY"
            default_kind = self._resident_default_kind(charger, resident_goals["goal"])
            native_switch, control_reason = self._switch_evidence(self.runtime.hass, charger.get("control_entity"))
            recovery_required = uid in self._control_gaps or uid in self._quarantine or uid in self._interrupted_sessions
            control = ("Unknown" if not self._persistence_verified or recovery_required
                       or (charger_is_active(charger) and native_switch is None) else
                       "Manual" if self._sessions.get(uid, {}).get("manual_mode") is not None else
                       "Stopped" if uid in self._paused else "Automatic")
            result[uid] = {
                "control_mode": control,
                "control_source_reason": control_reason,
                "recovery_required": recovery_required,
                "stop_request_allowed": (not self._stopped and charger_is_active(charger)
                                         and charger.get("kind") in ("on_off", "variable_current")
                                         and str(charger.get("control_entity", "")).startswith("switch.")),
                "automation_enabled": (False if uid in self._paused else True if control != "Unknown" else None),
                "resident_manual_active": bool(self._sessions.get(uid, {}).get("resident_override")),
                "resident_goal_reasons": resident_goals,
                "resident_default_kind": default_kind,
                "resident_default_reason": resident_goals[default_kind],
                "resident_duration_default_minutes": DEFAULT_MANUAL_DURATION_MINUTES,
                "resident_start_allowed": "READY" in resident_goals.values(),
                "resident_adjust_allowed": bool(stop_allowed and control == "Manual" and
                    self._sessions.get(uid, {}).get("resident_override") and not self._admission_block_reason),
                "resident_adjust_goal_reasons": self._resident_adjust_goal_reasons(charger, at),
                "resident_remaining": self._resident_remaining(uid, at),
                "auto_allowed": stop_allowed and not self._admission_block_reason and self._persistence_verified and uid not in self._quarantine and uid not in self._interrupted_sessions,
                "manual_goal_reasons": goals,
                "paused": uid in self._paused,
                "pause_allowed": stop_allowed and uid not in self._paused
                    and self._persistence_verified,
                "resume_allowed": stop_allowed and uid in self._paused
                    and not self._admission_block_reason and uid not in self._quarantine and self._persistence_verified,
                "manual_one_off_allowed": manual_reason is None,
                "manual_one_off_reason": manual_reason or "READY",
                "start_allowed": reason is None and uid not in self._quarantine,
                "stop_allowed": stop_allowed,
                "reason": "PREVIOUS_COMMAND_UNCONFIRMED"
                          if reason is None and uid in self._quarantine
                          else reason or "READY",
            }
        return result

    def _orphaned_soc_asset(self, charger, at):
        """Identify a recoverable legacy hold, never a finite-progress intent."""
        uid, asset_id = charger["id"], charger.get("asset")
        if (not self._persistence_verified or asset_id not in self._inflight
                or uid in self._sessions or uid in self._interrupted_sessions
                or uid in self._start_pending or uid in self._current_pending
                or uid in self._grants):
            return None
        if any(row.get("asset_id") == asset_id for row in self._sessions.values()) or any(
                row["session"].get("asset_id") == asset_id
                for row in self._interrupted_sessions.values()):
            return None
        cfg = self.runtime.configuration
        if sum(c.get("asset") == asset_id for c in cfg["chargers"]) != 1:
            return None
        asset = next((a for a in cfg["assets"] if a["id"] == asset_id), None)
        if (asset is None or asset.get("target_soc") is None
                or any(asset.get(k) is not None for k in (
                    "requested_kwh", "requested_duration_minutes", "requested_budget_amount"))):
            return None
        soc = soc_with_health(self.runtime.hass, asset.get("soc_entity"),
                              asset.get("soc_stale_entity"), at)
        if soc.quality != "ok":
            return None
        anchor = datetime.fromisoformat(asset["ready_by"]) if asset.get("ready_by") else None
        repeat = asset.get("ready_by_repeat", "none")
        due = anchor
        fingerprint = self._inflight[asset_id]
        if repeat != "none" and (anchor is not None or repeat == "specific_days"):
            zone = self.runtime.hass.config.time_zone
            weekdays = asset.get("ready_by_weekdays")
            due, _ = resolve_recurring_ready_by(anchor, at, repeat, zone, weekdays)
            if due is None:
                return None
            # The previous occurrence may have expired during an outage.
            # Use the same recurrence resolver and exact fingerprint; no
            # inference from a mismatching hash or replay of a finite goal.
            # Every supported recurrence occurs at least weekly.
            cursor = at - timedelta(days=8)
            previous = None
            while cursor < at:
                occurrence, _ = resolve_recurring_ready_by(anchor, cursor, repeat, zone, weekdays)
                if occurrence is None or occurrence > at or occurrence <= cursor:
                    break
                previous = occurrence
                cursor = occurrence.astimezone(timezone.utc)
            if previous is not None and fingerprint == self._intent_key(asset, charger, previous):
                return asset_id
        return asset_id if fingerprint == self._intent_key(asset, charger, due) else None

    def _publish(self, uid, request_id, action, status, reason, requested_at,
                 *, observed_at=None, measured_kw=None, service_sent=False,
                 recovered_session=None, completion=None, stop_decision=None,
                 ha_context_id=None):
        result = {
            "charger_id": uid,
            "controller_id": self.runtime.configuration["controller"]["id"],
            "configuration_revision": configuration_revision(self.runtime.configuration),
            "outcome_at": datetime.now(timezone.utc).isoformat(),
            "request_id": request_id,
            "action": action,
            "status": status,
            "reason": reason,
            "requested_at": requested_at.isoformat(),
            "readback_at": observed_at.isoformat() if observed_at else None,
            "measured_power_kw": measured_kw,
            "service_sent": service_sent,
            **({"physical_stop_decision": stop_decision} if stop_decision else {}),
            **({"ha_context_id": ha_context_id} if isinstance(ha_context_id, str)
               and ha_context_id else {}),
        }
        self._outcomes[uid] = result
        if status == "execution_unknown":
            self._quarantine.add(uid)
        if status == "confirmed" and action in ("stop", "pause"):
            # A verified STOP closes the physical lock. Unknown progress
            # remains associated with the original finite intent in history.
            session = recovered_session if recovered_session is not None else self._sessions.get(uid)
            self._archive_session(uid, observed_at, reason, recovered_session=recovered_session,
                                  decision=stop_decision)
            if session is not None:
                receipt = self._session_history[-1] if self._session_history else None
                hold_key = session.get("asset_id") or f"charger:{uid}"
                expected = session.get("intent_key") if session.get("asset_id") else None
                if (receipt is not None and receipt["charger_id"] == uid
                        and receipt.get("asset_id") == session.get("asset_id")
                        and receipt.get("intent_key") == expected
                        and (receipt.get("physical_stop_confirmed") is True
                             or (session.get("duration_without_connection") and receipt.get("switch_stop_confirmed")))):
                    # Unknown energy/cost now lives in the attributable
                    # receipt and blocks the SAME finite intent through
                    # measured_intent_usage, not a permanent charger lock.
                    self._inflight.pop(hold_key, None)
                    self._interrupted_sessions.pop(uid, None)
                    if completion is not None:
                        asset_id, intent, goal_reason = completion
                        # Completion and its qualifying STOP receipt are
                        # persisted together. Unknown progress never becomes
                        # a completed finite goal.
                        evidence = (
                            goal_reason == "SOC_TARGET_REACHED"
                            or (goal_reason == "REQUESTED_ENERGY_COMPLETE"
                                and receipt.get("actual_energy_kwh") is not None)
                            or (goal_reason == "REQUESTED_DURATION_COMPLETE"
                                and receipt.get("duration_minutes") is not None)
                            or (goal_reason == "REQUESTED_BUDGET_COMPLETE"
                                and receipt.get("budget_accrued_cost") is not None))
                        if asset_id == session.get("asset_id") and evidence:
                            self._completed[asset_id] = intent
            elif uid in self._interrupted_sessions:
                self._close_unknown_interruption(uid, observed_at, reason, decision=stop_decision)
            elif (reason in ("ALREADY_PHYSICALLY_STOPPED", "INDEPENDENT_POWER_READBACK")
                    and observed_at is not None and measured_kw is not None):
                charger = next((c for c in self.runtime.configuration["chargers"]
                                if c["id"] == uid), None)
                if charger is not None and measured_kw <= stop_power_limit(charger):
                    switch = self._switch(self.runtime.hass, charger.get("control_entity"))
                    if switch is not None and switch.state == "off":
                        asset_id = self._orphaned_soc_asset(charger, datetime.now(timezone.utc))
                        if asset_id is not None:
                            # Live SoC is the remaining-demand authority. No
                            # historical session or finite progress is invented.
                            self._inflight.pop(asset_id)
                            _LOGGER.info("Reconciled orphaned SoC hold after verified STOP: %s", uid)
            if reason == "NATIVE_SWITCH_STATE" and uid not in self._interrupted_sessions:
                self._inflight.pop(f"charger:{uid}", None)
            self._quarantine.discard(uid)
            self._sessions.pop(uid, None)
            self._draw_samples.pop(uid, None)
            self._close_accepted_history(uid, observed_at)
            self._accepted.pop(uid, None)
        if status == "confirmed":
            # A command receipt legitimately changes the remaining-demand
            # proposal. Do not revoke a different charger's immutable grant
            # merely because our own confirmed command refreshed the view.
            # An unrelated revision change still invalidates this batch.
            prior = self.runtime.assessment
            own_refresh = (self._grant_configuration is not None and prior is not None
                           and prior.plan.revision == self._grant_plan_revision)
            self.runtime.refresh()
            if own_refresh:
                refreshed = self.runtime.assessment
                self._grant_plan_revision = refreshed.plan.revision if refreshed else None
        else:
            self.runtime.notify()
        return result

    @staticmethod
    def _switch_evidence(hass, entity):
        """Classify native control availability without managing its provider."""
        if not isinstance(entity, str) or not entity.startswith("switch."):
            return None, "CONTROL_SOURCE_INVALID"
        state = hass.states.get(entity)
        if state is None:
            return None, "CONTROL_SOURCE_MISSING"
        if state.state == "unavailable":
            return None, "CONTROL_SOURCE_UNAVAILABLE"
        if state.state in ("unknown", None, ""):
            return None, "CONTROL_SOURCE_UNKNOWN"
        if state.state not in ("on", "off"):
            return None, "CONTROL_SOURCE_INVALID"
        return state, "OK"

    @staticmethod
    def _switch(hass, entity):
        return NativeSwitchExecutor._switch_evidence(hass, entity)[0]

    def observe_control_source(self, charger, state, *, at=None):
        """Remember an ordered control gap before native events are coalesced."""
        if not charger_is_active(charger) or charger.get("kind") not in ("on_off", "variable_current"):
            return
        if state is not None and state.state in ("on", "off"):
            return
        uid = charger["id"]
        if uid in self._sessions or uid in (self._start_pending | self._current_pending | self._stop_pending):
            lost = self._control_gaps.setdefault(uid, at or datetime.now(timezone.utc))
            self._close_accepted_history(uid, lost)
            self._accepted.pop(uid, None)
            self._grants.pop(uid, None)
            if uid in (self._start_pending | self._current_pending):
                self._stop_requested.add(uid)

    def _interrupt_control_gap(self, uid, at):
        """Under the existing writer lock, retire live authority, not its receipt."""
        session = self._sessions.get(uid)
        if session is None:
            row = self._interrupted_sessions.get(uid)
            if row is not None and not row.get("pending") and not row.get("control_lost_at"):
                row["switch_on_since"] = None
                row["control_lost_at"] = at.isoformat()
                return True
            return False
        checkpoint = self._recovery_checkpoints()[uid]
        # An observed gap can never requalify the original ON epoch.
        checkpoint["switch_on_since"] = None
        checkpoint["control_lost_at"] = at.isoformat()
        self._interrupted_sessions[uid] = checkpoint
        self._sessions.pop(uid, None)
        self._draw_samples.pop(uid, None)
        self._close_accepted_history(uid, at)
        self._accepted.pop(uid, None)
        self._grants.pop(uid, None)
        _LOGGER.warning("Owned charger operation interrupted by native control loss: %s", uid)
        return True

    async def reconcile_control_gaps(self):
        """Reuse the existing checkpoint writer before ordinary reconciliation."""
        if not self._control_gaps:
            return
        async with self._lock:
            changed = False
            for uid, at in tuple(self._control_gaps.items()):
                changed |= self._interrupt_control_gap(uid, at)
                self._control_gaps.pop(uid, None)
            if changed and not await self.runtime.persist_control_state():
                self._persistence_verified = False

    def _report_control_source(self, charger, reason, at):
        uid = charger["id"]
        previous = self._control_status.get(uid)
        if reason == "OK":
            current = (reason, False)
            if previous is not None and previous[0] != "OK":
                _LOGGER.info("Native charger control recovered: %s (%s)", uid, previous[0])
        else:
            unresolved = (uid in self._sessions or uid in self._interrupted_sessions
                          or uid in self._quarantine or uid in self._control_gaps)
            power = number(self.runtime.hass, charger.get("power_entity"), "power", at)
            critical = unresolved or (power.quality == "ok" and power.value > stop_power_limit(charger))
            current = (reason, critical)
            if previous != current:
                severity = _LOGGER.error if critical else _LOGGER.warning
                severity("Native charger control unavailable: %s (%s)", uid, reason)
        self._control_status[uid] = current

    def _qualified_budget_price(self, at, currency):
        """One covered, actual effective native tariff, never spot/reference."""
        prices, quality, _ = self.runtime.qualified_tariff(at)
        if quality != "OK":
            return None
        quotes = [
            item for item in prices
            if item.basis == "effective" and item.currency == currency
            and item.start <= at < item.end
        ]
        return quotes[0] if len(quotes) == 1 else None

    def _asset_price_policy_issue(self, asset, at, *, finite_goal=False):
        """One tariff/SoC policy for START and ongoing physical supervision.

        The owner never infers a currency, settled price or BMS SoC. A
        price policy can restrict an already energised Charger as well as
        prevent a new start, avoiding a second policy evaluator in HA.
        """
        if not any(asset.get(field) is not None for field in (
                "maximum_price_per_kwh", "low_price_trigger_per_kwh")):
            return None
        currency = asset.get("price_currency")
        prices, quality, _ = self.runtime.qualified_tariff(at)
        if quality != "OK":
            return "PRICE_SOURCE_UNAVAILABLE"
        current_quotes = [
            row for row in prices
            if row.start <= at < row.end and row.currency == currency
        ]
        if len(current_quotes) != 1:
            return "PRICE_POLICY_CURRENCY_MISMATCH"
        future_deadline = at + timedelta(hours=48)
        if (asset.get("ready_by")
                or asset.get("ready_by_repeat") == "specific_days"):
            try:
                raw = asset.get("ready_by")
                anchor = datetime.fromisoformat(raw) if raw else None
                repeat = asset.get("ready_by_repeat", "none")
                if repeat != "none":
                    due, issue = resolve_recurring_ready_by(
                        anchor, at, repeat,
                        self.runtime.hass.config.time_zone,
                        asset.get("ready_by_weekdays"),
                    )
                    if due is None:
                        return issue
                else:
                    due = anchor
                if due is not None:
                    future_deadline = min(future_deadline, due)
            except (ValueError, TypeError):
                return "READY_BY_INVALID"
        price_cap, issue = qualified_price_policy_cap(
            asset.get("maximum_price_per_kwh"),
            asset.get("opportunistic_kind", DEFAULT_OPPORTUNISTIC_KIND),
            asset.get("opportunistic_level_pct"),
            currency, prices, at, future_deadline,
        )
        if issue:
            return issue
        actual_rate = current_quotes[0].effective_price_per_kwh
        low_price = asset.get("low_price_trigger_per_kwh")
        low_price_eligible = (
            low_price is not None and actual_rate <= low_price + 1e-9
        )
        priority_eligible = False
        if not finite_goal and (
                asset.get("minimum_soc_pct") is not None
                or asset.get("low_soc_trigger_pct") is not None):
            soc = soc_with_health(
                self.runtime.hass, asset.get("soc_entity"),
                asset.get("soc_stale_entity"), at,
            )
            if soc.quality != "ok":
                return "SOC_PRIORITY_SOURCE_UNAVAILABLE"
            priority_eligible = any(
                soc.value < asset[field]
                for field in ("minimum_soc_pct", "low_soc_trigger_pct")
                if asset.get(field) is not None
            )
        if (price_cap is not None and actual_rate > price_cap + 1e-9
                and not priority_eligible and not low_price_eligible):
            return "PRICE_LIMIT_BLOCKED"
        return None


    def _resident_start_reason(self, charger, at, request):
        """Same resident admission preflight for projection and locked default."""
        if self._admission_block_reason:
            return self._admission_block_reason
        if self._stopped or not self._persistence_verified:
            return "CONTROL_STATE_UNVERIFIED"
        activation = charger_activation_reason(charger)
        if activation:
            return activation
        switch = self._switch(self.runtime.hass, charger.get("control_entity"))
        if switch is None:
            return "NATIVE_SWITCH_UNAVAILABLE"
        if switch.state != "off":
            return "SWITCH_ALREADY_ON"
        if charger["id"] in self._quarantine:
            return "PREVIOUS_COMMAND_UNCONFIRMED"
        grid = charger_operating_grid(charger)
        minimum = grid[0] if grid else charger.get("min_current_a")
        return self._admit_start(
            charger, at,
            target_current=minimum if charger.get("kind") == "variable_current" else None,
            manual_request={**request, "_resident": True},
        )

    def _resident_default_kind(self, charger, goal_reason=None):
        """Only verified completion permits the explicit manual default override.

        Without an admission reason this also describes the configured goal
        for session adjustment, not its current eligibility.
        """
        if goal_reason == "TARGET_ALREADY_MET":
            return "duration"
        asset = next((a for a in self.runtime.configuration["assets"]
                      if a["id"] == charger.get("asset")), None)
        return "goal" if asset is not None and any(
            asset.get(key) is not None for key in ("target_soc", "requested_kwh",
                "requested_duration_minutes", "requested_budget_amount")
        ) else "duration"

    @staticmethod
    def _manual_goal(request):
        """Separate the resident override marker from the existing finite goal."""
        if not isinstance(request, dict) or request.get("_resident") is not True:
            return False, request
        goal = {k: v for k, v in request.items() if k != "_resident"}
        return True, goal or None

    @staticmethod
    def _finite_manual_limit_issue(manual_request):
        """Shared explicit goal contract for START and active adjustment."""
        if not isinstance(manual_request, dict):
            return "ONE_FINITE_MANUAL_LIMIT_REQUIRED"
        amount = manual_request.get("energy_kwh")
        duration = manual_request.get("duration_minutes")
        money = manual_request.get("cost_amount")
        currency = manual_request.get("currency")
        if money is not None:
            if (set(manual_request) != {"cost_amount", "currency"}
                    or type(money) not in (int, float)
                    or not isfinite(money) or not 0 < money <= 10000
                    or not isinstance(currency, str)
                    or len(currency) != 3 or not currency.isascii()
                    or not currency.isalpha() or not currency.isupper()):
                return "MANUAL_BUDGET_INVALID"
        elif len(manual_request) != 1:
            return "ONE_FINITE_MANUAL_LIMIT_REQUIRED"
        if amount is not None:
            if type(amount) not in (float, int) or not isfinite(amount) or not 0 < amount <= 1000:
                return "MANUAL_ENERGY_LIMIT_INVALID"
        elif money is None and (type(duration) is not int or not 1 <= duration <= 1440):
            return "MANUAL_DURATION_LIMIT_INVALID"
        return None

    def _remaining_finite_goal(self, asset, charger, due, at, *, for_plan=False):
        """One measured finite-intent balance for planning and execution.

        The fourth value is the remaining cumulative budget safety duration.
        A plan projects completed finite goals as zero demand; physical START
        and adoption reject completed goals. Explicit resident overrides do
        not consume the saved Asset intent.
        """
        energy = asset.get("requested_kwh")
        duration = asset.get("requested_duration_minutes")
        budget = asset.get("requested_budget_amount")
        budget_minutes = 24 * 60
        progress = self.measured_intent_usage(asset, charger, due, at)
        if budget is not None:
            if progress.get("budget_amount") is None or progress.get("duration_minutes") is None:
                return None, "BUDGET_MEASURED_PROGRESS_UNAVAILABLE"
            budget = max(0.0, budget - progress["budget_amount"])
            budget_minutes = max(0.0, budget_minutes - progress["duration_minutes"])
            if for_plan:
                if budget_minutes <= 0:
                    budget = 0.0
            elif (budget <= 0.000001 or budget_minutes <= 0
                    or self.intent_completed(asset, charger, due)):
                return None, "TARGET_ALREADY_MET"
        if energy is not None:
            if progress["energy_kwh"] is None:
                return None, "ASSET_MEASURED_PROGRESS_UNAVAILABLE"
            energy = max(0, energy - progress["energy_kwh"])
        if duration is not None:
            if progress["duration_minutes"] is None:
                return None, "ASSET_DURATION_PROGRESS_UNAVAILABLE"
            duration = max(0, duration - progress["duration_minutes"])
            if duration <= 0:
                if for_plan:
                    # ChargeDemand only permits a positive duration.
                    energy, duration = 0.0, None
                else:
                    return None, "TARGET_ALREADY_MET"
        return (energy, duration, budget, budget_minutes), None

    def _admit_start(self, charger, at, *, planned=False, target_current=None,
                     manual_request=None, plan_slot=None, own_intent=False,
                     energized=False):
        resident, manual_request = self._manual_goal(manual_request)
        cfg = self.runtime.configuration
        ctl = cfg["controller"]
        if self._admission_block_reason:
            return self._admission_block_reason
        if not self._persistence_verified:
            return "CONTROL_STATE_UNVERIFIED"
        interrupted = self._interrupted_sessions.get(charger["id"])
        if charger["id"] in self._control_gaps or (interrupted is not None and not (
                own_intent and charger["id"] in self._start_pending and interrupted.get("pending"))):
            return "UNRESOLVED_PREVIOUS_CHARGE_INTENT"
        if charger["id"] in self._paused and not resident:
            return "USER_PAUSED"
        if resident and (planned or ctl.get("mode") == "Off"):
            return "AUTOMATIC_MODE_NOT_ENABLED"
        if not resident and not planned and ctl.get("mode") != "Force Charge" and not (
                manual_request is not None and ctl.get("mode") == "Automatic"):
            return "MANUAL_START_REQUIRES_FORCE_CHARGE"
        if planned and ctl.get("mode") not in (
            "Automatic", "Solar", "Economy", "Ready By"
        ):
            return "AUTOMATIC_MODE_NOT_ENABLED"
        asset = next(
            (a for a in cfg["assets"] if a["id"] == charger.get("asset")), None
        )
        if manual_request is not None:
            if planned or (charger.get("asset") is not None and not resident):
                return "MANUAL_ONE_OFF_REQUIRES_UNASSIGNED_CHARGER"
            invalid = self._finite_manual_limit_issue(manual_request)
            if invalid:
                return invalid
            amount = manual_request.get("energy_kwh")
            duration = manual_request.get("duration_minutes")
            money = manual_request.get("cost_amount")
            currency = manual_request.get("currency")
        else:
            if asset is None:
                return "ASSET_NOT_ASSIGNED"
            if (asset.get("temporary")
                    and datetime.fromisoformat(asset["expires_at"]) <= at):
                return "TEMPORARY_ASSET_EXPIRED"
            amount = asset.get("requested_kwh")
            duration = asset.get("requested_duration_minutes")
            money = asset.get("requested_budget_amount")
            currency = asset.get("requested_budget_currency")
        # Check the actual source before accounting or intent reconciliation:
        # a confirmed disconnect must report the physical blocker, not an
        # unrelated missing energy-meter progress from a completed session.
        if asset is not None and asset.get("temporary") and datetime.fromisoformat(asset["expires_at"]) <= at:
            return "TEMPORARY_ASSET_EXPIRED"
        cable = self._connection(charger, at)
        bounded_switch = charger["kind"] == "on_off" and duration is not None
        if (not (bounded_switch and self.duration_connection_allowed(cable))
                and (cable.quality != "ok" or cable.value is not True)):
            return "PHYSICAL_CONNECTION_UNVERIFIED"
        if not resident and asset is not None and asset.get("charging_windows"):
            if not charging_window_allows(
                asset["charging_windows"], at, timedelta(seconds=1),
                self.runtime.hass.config.time_zone,
            ):
                return "CHARGING_WINDOW_CLOSED"
        if not resident and asset is not None and asset.get("earliest_start_at"):
            earliest = datetime.fromisoformat(asset["earliest_start_at"])
            if at < earliest:
                return "EARLIEST_START_NOT_REACHED"
        if not resident and asset is not None:
            policy_issue = self._asset_price_policy_issue(
                asset, at,
                finite_goal=(amount is not None or duration is not None
                             or money is not None),
            )
            if policy_issue:
                return policy_issue
        if manual_request is None and (amount is not None or duration is not None or money is not None):
            raw_due = asset.get("ready_by")
            due = datetime.fromisoformat(raw_due) if raw_due else None
            if asset.get("ready_by_repeat", "none") != "none" and (due is not None or asset.get("ready_by_repeat") == "specific_days"):
                due, error = resolve_recurring_ready_by(
                    due, at, asset["ready_by_repeat"],
                    self.runtime.hass.config.time_zone,
                    asset.get("ready_by_weekdays"),
                )
                if due is None:
                    return error
            remaining, issue = self._remaining_finite_goal(asset, charger, due, at)
            if issue:
                return issue
            amount, duration, money, _ = remaining
        if (charger["kind"] == "variable_current" or ctl.get("phase_limits_a")
                or charger.get("circuit_id")) and charger.get("phase_count") not in (1, 2, 3):
            return "PHYSICAL_PHASES_UNVERIFIED"
        requested_kw = charger["rated_power_kw"]
        if charger["kind"] == "variable_current":
            problem, requested_kw = self._requested_current(
                charger, target_current, at
            )
            if problem:
                return problem
        if (asset is not None and asset.get("max_charge_kw") is not None
                and requested_kw > asset["max_charge_kw"] + 1e-9):
            return "ASSET_POWER_CAP_REQUIRES_MODULATION"
        if amount is not None and amount > 0:
            if not charger.get("energy_entity"):
                return "MEASURED_ENERGY_METER_REQUIRED"
            meter = number(self.runtime.hass, charger["energy_entity"], "energy", at)
            if meter.quality != "ok":
                return "MEASURED_ENERGY_UNAVAILABLE"
        if amount is not None and amount <= 0:
            return "TARGET_ALREADY_MET"
        if money is not None:
            if not charger.get("energy_entity"):
                return "BUDGET_ENERGY_METER_REQUIRED"
            observed_meter = number(
                self.runtime.hass, charger["energy_entity"], "energy", at
            )
            if observed_meter.quality != "ok":
                return "BUDGET_ENERGY_METER_UNAVAILABLE"
            if self._qualified_budget_price(at, currency) is None:
                return "BUDGET_EFFECTIVE_TARIFF_UNAVAILABLE"
        if manual_request is None and duration is None and amount is None and money is None:
            if not all(k in asset for k in ("soc_entity", "target_soc")):
                return "ASSET_DEMAND_UNVERIFIED"
            if planned and not all(k in asset for k in ("capacity_kwh", "charge_efficiency")):
                return "ASSET_DEMAND_UNVERIFIED"
            soc = soc_with_health(
                    self.runtime.hass, asset["soc_entity"],
                    asset.get("soc_stale_entity"), at,
                )
            if soc.quality != "ok":
                return "ASSET_SOC_UNAVAILABLE"
            if soc.value >= asset["target_soc"]:
                return "TARGET_ALREADY_MET"
        if (not resident or manual_request is None) and asset is not None and (
                asset.get("ready_by")
                or asset.get("ready_by_repeat") == "specific_days"):
            try:
                due = (datetime.fromisoformat(
                    asset["ready_by"].replace("Z", "+00:00")
                ) if asset.get("ready_by") else None)
                repeat = asset.get("ready_by_repeat", "none")
                if repeat != "none":
                    due, reason = resolve_recurring_ready_by(
                        due, at, repeat, self.runtime.hass.config.time_zone,
                        asset.get("ready_by_weekdays"),
                    )
                    if due is None:
                        return reason
                if due is None or due.tzinfo is None or due.utcoffset() is None or at >= due:
                    return "READY_BY_EXPIRED"
                if self._closes_soc_occurrence(asset, due) and self.intent_completed(asset, charger, due):
                    return "SOC_TARGET_DROPPED_AFTER_COMPLETION"
            except ValueError:
                return "READY_BY_INVALID"
        if ((manual_request is None or (resident and asset is not None)) and not bounded_switch
                and self.connection_confirmation(charger, at) is None):
            return "CURRENT_PLUG_ASSET_UNCONFIRMED"
        this_power = number(self.runtime.hass, charger.get("power_entity"), "power", at)
        if this_power.quality != "ok" and not bounded_switch:
            return "INDEPENDENT_POWER_UNAVAILABLE"
        if this_power.quality == "ok":
            if not energized and this_power.value > start_power_limit(charger):
                return "POWER_ALREADY_PRESENT_WITHOUT_CONFIRMED_OWNER"
            if energized and this_power.value > requested_kw * 1.10 + 0.01:
                return "PHYSICAL_POWER_EXCEEDS_AUTHORIZED_LIMIT"
        # The final admission gate prevents a previous manual Force start
        # from replaying after a crash. Earlier source/guest checks keep their
        # more specific, equally fail-closed reasons.
        if not planned and not own_intent and (
            (asset is not None and asset["id"] in self._inflight)
            or (manual_request is not None
                and f"charger:{charger['id']}" in self._inflight)
        ):
            return "UNRESOLVED_PREVIOUS_CHARGE_INTENT"
        return self._physical_budget(
            charger, at, requested_kw,
            target_current if charger["kind"] == "variable_current"
            else charger.get("fixed_current_a"), plan_slot=plan_slot, resident=resident,
        )


    def effective_charger(self, charger):
        """Intersect native setpoint grid and positive operating constraints."""
        if charger.get("phase_ids") and charger.get("phase_count") is None:
            charger = {**charger, "phase_count": len(charger["phase_ids"])}
        if charger["kind"] != "variable_current":
            return charger
        native = None
        def unqualified(reason):
            return {**charger, "min_current_a": None, "max_current_a": None,
                    "current_step_a": None, "_native_current": native,
                    "_current_capability_reason": reason}

        if not str(charger.get("current_control_entity", "")).startswith("number."):
            return unqualified("VARIABLE_CURRENT_CAPABILITY_UNVERIFIED")
        device = self.runtime.hass.states.get(charger["current_control_entity"])
        if device is None or device.state in ("unknown", "unavailable"):
            return unqualified("CURRENT_CONTROL_UNAVAILABLE")
        try:
            attrs = device.attributes
            lo, hi, step = (float(attrs[key]) for key in ("min", "max", "step"))
            if attrs.get("unit_of_measurement") != "A":
                return unqualified("NATIVE_CURRENT_UNIT_UNSUPPORTED")
            if (not all(isfinite(x) for x in (lo, hi, step))
                    or lo < 0 or hi <= 0 or hi < lo or step <= 0 or (hi-lo)/step > 1000):
                return unqualified("NATIVE_CURRENT_CAPABILITY_UNVERIFIED")
        except (KeyError, TypeError, ValueError, OverflowError):
            return unqualified("NATIVE_CURRENT_CAPABILITY_UNVERIFIED")
        # A nominal 1-phase/230 V forecast cannot prove installed topology.
        # Keep unknown wiring out of physical conversion and let the existing
        # installer setup supply the missing installation facts once.
        # Both the configured ceiling and the actual native setpoint grid
        # constrain planning. Never propose a current the executor will reject.
        # Zero is a valid native setpoint, not a charging allocation. For
        # AC Chargers without a declared positive minimum, start at the 6 A
        # operating floor (IEC 61851), rounded onto the actual native grid.
        declared_min = max(MIN_AC_CURRENT_A, lo, charger.get("min_current_a") or MIN_AC_CURRENT_A)
        native = {"min_current_a": lo, "max_current_a": hi, "current_step_a": step}
        declared_max = charger.get("max_current_a") or hi
        declared_step = charger.get("current_step_a")
        origin = charger.get("min_current_a")
        if origin is None:
            origin = lo
        feasible = []
        for index in range(floor((hi-lo)/step+1e-7)+1):
            current = lo+index*step
            if current <= 0 or current < declared_min-1e-7 or current > declared_max+1e-7:
                continue
            if declared_step is not None:
                offset = (current-origin)/declared_step
                if abs(offset-round(offset)) > 1e-6:
                    continue
            feasible.append(round(current, 9))
        if not feasible:
            # Preserve the nominal rating for a labelled preview only.
            return unqualified("CURRENT_RANGE_UNVERIFIED")
        spacing = feasible[1]-feasible[0] if len(feasible)>1 else step
        if any(abs(b-a-spacing)>1e-6 for a, b in zip(feasible, feasible[1:])):
            return unqualified("CURRENT_RANGE_UNVERIFIED")
        return {**charger, "min_current_a": feasible[0],
                "max_current_a": feasible[-1], "current_step_a": round(spacing, 9),
                "_native_current": native, "_current_capability_reason": None}

    def _requested_current(self, charger, current, at):
        """Reject a claimed adjustable capability until native source metadata agrees."""
        if charger.get("kind") != "variable_current":
            return "CHARGER_NOT_ADJUSTABLE", None
        if charger.get("_current_capability_reason"):
            return charger["_current_capability_reason"], None
        if (not isinstance(current, (float, int)) or isinstance(current, bool)
                or not isfinite(current)):
            return "CURRENT_SETPOINT_REQUIRED", None
        lo, hi, step = (charger.get("min_current_a"), charger.get("max_current_a"),
                        charger.get("current_step_a"))
        if not all(isinstance(v, (float, int)) and v > 0 for v in (lo, hi, step)):
            return "CURRENT_RANGE_UNVERIFIED", None
        if current < lo - 1e-7 or current > hi + 1e-7:
            return "CURRENT_OUTSIDE_VERIFIED_RANGE", None
        steps = round((current - lo) / step)
        if abs(lo + steps * step - current) > 1e-6:
            return "CURRENT_STEP_UNSUPPORTED", None
        entity = charger.get("current_control_entity")
        reading = charger.get("current_readback_entity")
        if not str(entity).startswith("number.") or (reading and not str(reading).startswith("sensor.")):
            return "CURRENT_WRITE_OR_INDEPENDENT_READBACK_MISSING", None
        if not reading and not charger.get("power_entity"):
            return "CURRENT_OR_POWER_READBACK_REQUIRED", None
        device = self.runtime.hass.states.get(entity)
        if device is None or device.state in ("unavailable", "unknown"):
            return "CURRENT_CONTROL_UNAVAILABLE", None
        if device.attributes.get("unit_of_measurement") != "A":
            return "NATIVE_CURRENT_UNIT_UNSUPPORTED", None
        try:
            attrs = device.attributes
            hmin, hmax, hstep = (float(attrs["min"]), float(attrs["max"]),
                                 float(attrs["step"]))
            if (not all(isfinite(x) for x in (hmin,hmax,hstep)) or hstep <= 0
                    or current < hmin or current > hmax):
                return "NATIVE_CURRENT_CAPABILITY_MISMATCH", None
            if abs((current - hmin) / hstep - round((current - hmin) / hstep)) > 1e-5:
                return "NATIVE_CURRENT_STEP_MISMATCH", None
        except (KeyError, ValueError, TypeError, OverflowError, ZeroDivisionError):
            return "NATIVE_CURRENT_CAPABILITY_UNVERIFIED", None
        phases = charger.get("phase_ids") or []
        voltage = charger.get("voltage_v")
        count = charger.get("phase_count")
        if (count not in (1, 2, 3) or (phases and (
                count != len(phases) or len(phases) != len(set(phases))))
                or not isinstance(voltage, (float, int)) or not 200 <= voltage <= 260):
            return "ELECTRICAL_WIRING_UNVERIFIED", None
        kw = float(current) * voltage * count / 1000
        if (charger.get("min_charging_power_kw") is not None
                and kw + 1e-9 < charger["min_charging_power_kw"]):
            return "BELOW_USER_CHARGING_POWER_MINIMUM", None
        if (charger.get("max_charging_power_kw") is not None
                and kw > charger["max_charging_power_kw"] + 1e-9):
            return "ABOVE_USER_CHARGING_POWER_MAXIMUM", None
        if kw > charger["rated_power_kw"] + 1e-9:
            return "RATED_CHARGER_POWER_EXCEEDED", None
        asset = next((a for a in self.runtime.configuration["assets"] if a["id"] == charger.get("asset")), None)
        if asset and asset.get("max_charge_kw") is not None and kw > asset["max_charge_kw"] + 1e-9:
            return "ASSET_POWER_CAP_REQUIRES_MODULATION", None
        return None, round(kw, 6)


    def _highest_safe_current(self, charger, at, *, ceiling=None, plan_slot=None,
                              reserve_minima=False, resident=False):
        """Highest currently qualified safe setpoint, bounded by any slot grant."""
        grid = charger_operating_grid(charger)
        if grid is None:
            return None
        minimum, maximum, step, _ = grid
        if ceiling is not None:
            maximum = min(maximum, ceiling)
        count = floor((maximum - minimum) / step + 1e-9)
        if count > 1000 or count < 0:
            return None
        for index in range(count, -1, -1):
            candidate = round(minimum + index * step, 6)
            reason, kw = self._requested_current(charger, candidate, at)
            if reason is None and self._physical_budget(
                charger, at, kw, candidate, plan_slot=plan_slot,
                reserve_minima=reserve_minima, resident=resident
            ) is None:
                return candidate
        return None

    def _site_binding_cap(self, ctl, at):
        """Intersect the configured site cap with a fully covered guard window."""
        cap = ctl.get("max_power_kw")
        selected = ctl.get("binding_entity") or ctl.get("site_power_entity")
        if selected:
            envelope, quality = binding(
                self.runtime.hass, selected, at, controller_id=ctl["id"],
                configuration_revision=configuration_revision(self.runtime.configuration),
            )
            if envelope is None or quality != "OK":
                return None, "BINDING_CAPACITY_UNAVAILABLE"
            until = at + timedelta(seconds=30)
            # The validated envelope is ordered and non-overlapping. Cover
            # the whole guard window, including adjacent quarter boundaries.
            cursor = at
            for slot in envelope.slots:
                if slot.end <= cursor:
                    continue
                if slot.start > cursor:
                    break
                cap = slot.max_charging_kw if cap is None else min(cap, slot.max_charging_kw)
                cursor = slot.end
                if cursor >= until:
                    break
            if cursor < until or envelope.valid_until < until:
                return None, "BINDING_CAPACITY_SLOT_MISSING"
        return cap, None

    def _active_peer_reservation(self, other, at, power, needs_amps, reserve_minima):
        """Conservative active-peer reservation, not an actual power measurement."""
        amps = other.get("fixed_current_a")
        reserved_kw = max(power.value, other["rated_power_kw"])
        if other["kind"] == "variable_current":
            session = self._sessions.get(other["id"])
            target = session.get("target_current_a") if session else None
            if needs_amps or target is not None:
                sensed = number(self.runtime.hass,
                                other.get("current_readback_entity"), "current", at)
                if sensed.quality != "ok":
                    if target is not None and not other.get("current_readback_entity"):
                        setting = number(self.runtime.hass, other.get("current_control_entity"),
                                         "current", at)
                        if setting.quality == "ok" and abs(setting.value-target) <= max(
                                0.25, (other.get("current_step_a") or 1) / 2):
                            amps = target
                            if other.get("voltage_v") and other.get("phase_count"):
                                reserved_kw = max(power.value, target * other["voltage_v"]
                                                  * other["phase_count"] / 1000)
                        elif needs_amps:
                            return None, "OTHER_CHARGER_CURRENT_UNAVAILABLE"
                    elif needs_amps:
                        return None, "OTHER_CHARGER_CURRENT_UNAVAILABLE"
                elif target is not None:
                    amps = max(sensed.value, target)
                    if other.get("voltage_v") and other.get("phase_count"):
                        reserved_kw = max(power.value, amps * other["voltage_v"]
                                          * other["phase_count"] / 1000)
                else:
                    # External adjustable load can increase within
                    # its declared envelope; reserve that envelope
                    # where a configured ampere constraint depends on it.
                    limit = other.get("max_current_a")
                    if limit is None:
                        return None, "OTHER_CHARGER_CURRENT_RANGE_UNAVAILABLE"
                    amps = max(sensed.value, limit)
        if reserve_minima:
            # A temporarily reduced active charger keeps its admitted
            # conservative allocation. Only genuinely unreserved
            # headroom can be spent by the normal regulation cycle.
            grant = self._accepted.get(other["id"], {}).get("_slot")
            session = self._sessions.get(other["id"])
            if (grant is not None and session is not None
                    and grant.asset_uid == session.get("asset_id")
                    and grant.start <= at < grant.end):
                reserved_kw = max(reserved_kw, grant.expected_power_kw)
                if needs_amps and other["kind"] == "variable_current":
                    voltage = other.get("voltage_v")
                    count = other.get("phase_count")
                    if amps is None or not voltage or not count:
                        return None, "OTHER_CHARGER_CURRENT_UNAVAILABLE"
                    amps = max(amps, grant.expected_power_kw * 1000 / (voltage * count))
        return (amps, reserved_kw), None

    def _peer_capacity_reservations(self, charger, at, kw, ctl, reserve_minima):
        """Read all other physical owners once for this admission attempt."""
        cfg = self.runtime.configuration
        occupied, reserved = 0, kw
        phase_totals = {}
        circuits = {}
        for other in cfg["chargers"]:
            if other["id"] == charger["id"]:
                continue
            other = self.effective_charger(other)
            power = number(self.runtime.hass, other.get("power_entity"), "power", at)
            state = self._switch(self.runtime.hass, other.get("control_entity"))
            # A switch-only OFF may release a known idle charger, not an
            # owned operation whose STOP/readback is still unresolved.
            uid = other["id"]
            unresolved = (uid in self._sessions or uid in self._interrupted_sessions
                          or uid in self._quarantine or uid in self._stop_pending
                          or uid in self._stop_requested or uid in self._start_pending
                          or uid in self._current_pending)
            if (unresolved and state is not None and state.state == "off"
                    and power.quality != "ok" and not (
                        other["kind"] == "on_off" and not other.get("power_entity"))):
                return "OTHER_CHARGER_STOP_UNCONFIRMED", None
            # An unreadable managed peer is never inferred idle. When its
            # independent draw is qualified and no operation is unresolved,
            # the full configured rating and a parallel slot conservatively
            # reserve it, subject to all the same circuit/phase limits.
            unknown_managed_state = (
                state is None and charger_is_active(other)
                and not unresolved and power.quality == "ok"
            )
            # Use the declared rating as a reservation, not a fabricated measurement.
            if power.quality != "ok":
                power = Evidence(other["rated_power_kw"] if state is None or state.state == "on" else 0.0,
                                 "estimated", None, "DECLARED_CAPACITY_RESERVATION")
            # An inactive configured Charger need not expose a control switch.
            # Both a fresh physical disconnect AND zero measured power prove
            # this *present* plug cannot energize; do not reserve a phantom
            # parallel slot. Connected, stale or unknown physical state still
            # reserves declared capacity where required by configured shared limits.
            unknown_external_state = (
                state is None
                and other.get("control_owner") != "multicharge"
            )
            if other.get("control_owner") != "multicharge" and power.quality == "ok" and power.value <= stop_power_limit(other) and (state is None or state.state == "off"):
                continue
            if state is None and not (unknown_external_state or unknown_managed_state):
                return "OTHER_CHARGER_OWNER_OR_STATE_UNKNOWN", None
            # Another independently controlled charger may start at any time
            # without exposing its switch. Reserve its full rated capacity
            # even when measured power is currently zero. Known measured
            # higher draw always wins over nominal.
            externally_powered = (
                other.get("control_owner") != "multicharge"
                and power.value > stop_power_limit(other)
            )
            is_active = (
                (state is not None and state.state == "on")
                or externally_powered or unknown_external_state or unknown_managed_state
            )
            if is_active:
                occupied += 1
                shared_circuit = (charger.get("circuit_id")
                                  and other.get("circuit_id") == charger.get("circuit_id"))
                phase_limits = bool(ctl.get("phase_limits_a"))
                needs_amps = phase_limits or shared_circuit
                reservation, issue = self._active_peer_reservation(
                    other, at, power, needs_amps, reserve_minima,
                )
                if issue:
                    return issue, None
                amps, reserved_kw = reservation
                reserved += reserved_kw
                if needs_amps and amps is None:
                    return "OTHER_CHARGER_CURRENT_UNAVAILABLE", None
                if phase_limits:
                    if not other.get("phase_ids"):
                        return "OTHER_CHARGER_PHASES_UNVERIFIED", None
                    for phase in other["phase_ids"]:
                        phase_totals[phase] = phase_totals.get(phase, 0) + amps
                if shared_circuit:
                    key = other["circuit_id"]
                    circuits[key] = circuits.get(key, 0) + amps
            elif power.value > stop_power_limit(other):
                return "OTHER_CHARGER_POWER_WITH_SWITCH_OFF", None
        return None, (occupied, reserved, phase_totals, circuits)

    def _physical_budget(self, charger, at, kw, current, *, plan_slot=None,
                         reserve_minima=False, resident=False):
        """Conservative site, phase and circuit budget across all configured sources."""
        cfg = self.runtime.configuration
        ctl = cfg["controller"]
        cap, issue = self._site_binding_cap(ctl, at)
        if issue:
            return issue
        issue, reservations = self._peer_capacity_reservations(
            charger, at, kw, ctl, reserve_minima,
        )
        if issue:
            return issue
        occupied, reserved, phase_totals, circuits = reservations
        if occupied >= ctl["max_parallel"]:
            return "MAX_PARALLEL_REACHED"
        if cap is not None and reserved > cap + 1e-9:
            return "SITE_CAPACITY_EXCEEDED"
        resident = resident or self._sessions.get(charger["id"], {}).get("resident_override", False)
        solar_required = not resident and (ctl.get("mode") == "Solar"
                          or getattr(plan_slot, "strategy", None) == "solar")
        if solar_required and ctl.get("solar_source_kind") in ("grid_export", "direct_surplus"):
            available_solar, quality = self.runtime.native_surplus_power(at)
            if quality != "OK" or available_solar is None:
                return "NATIVE_SOLAR_SOURCE_UNQUALIFIED"
            if reserved > available_solar + 1e-9:
                return "NATIVE_SOLAR_SURPLUS_INSUFFICIENT"
        elif solar_required and plan_slot is not None:
            # A selected solar interval is a ceiling, not an entitlement
            # to import more power on a later regulation tick.
            solar, quality = intervals(self.runtime.hass, ctl.get("solar_entity"), "solar", at)
            covering = [row for row in solar if row.start <= at < row.end]
            if quality != "OK" or len(covering) != 1:
                return "SOLAR_SOURCE_UNAVAILABLE"
            if reserved > covering[0].max_charging_kw + 1e-9:
                return "SOLAR_SURPLUS_INSUFFICIENT"
        phases = charger.get("phase_ids") or []
        if ctl.get("phase_limits_a"):
            limits = ctl["phase_limits_a"]
            if current is None or not phases or any(p not in limits for p in phases):
                return "PHYSICAL_PHASES_UNVERIFIED"
            if any(phase_totals.get(p, 0) + current > limits[p] + 1e-9 for p in phases):
                return "SITE_PHASE_CURRENT_EXCEEDED"
        if charger.get("circuit_id"):
            if current is None or charger.get("circuit_limit_a") is None:
                return "CIRCUIT_CURRENT_UNVERIFIED"
            if (circuits.get(charger["circuit_id"], 0) + current >
                    charger["circuit_limit_a"] + 1e-9):
                return "CIRCUIT_CURRENT_EXCEEDED"
        return None

    async def _native_service(self, domain, service, data, context):
        """Bound the native service wait independently of physical readback."""
        started = perf_counter()
        try:
            await asyncio.wait_for(
                self.runtime.hass.services.async_call(
                    domain, service, data, blocking=True, context=context,
                ), timeout=NATIVE_SERVICE_TIMEOUT_SECONDS,
            )
        finally:
            self.runtime._record_performance("native_" + service, started)

    async def _set_native_current(self, charger, current, context):
        """Native HA write only, not confirmation of physical charging current."""
        await self._native_service(
            "number", "set_value",
            {"entity_id": charger["current_control_entity"], "value": float(current)},
            context,
        )

    def _current_confirmed(self, charger, current, requested_at):
        reading = number(self.runtime.hass, charger.get("current_readback_entity"),
                         "current", datetime.now(timezone.utc))
        watts = number(self.runtime.hass, charger.get("power_entity"), "power",
                       datetime.now(timezone.utc))
        target_kw = current * charger["voltage_v"] * charger["phase_count"] / 1000
        tolerance = max(0.25, (charger.get("current_step_a") or 1) / 2)
        # A native Charger current setting is a ceiling, not a promise that
        # the vehicle will consume exactly that current. Confirm the setpoint
        # separately from actual draw; tapering or lower vehicle acceptance is valid.
        setting = number(self.runtime.hass, charger.get("current_control_entity"),
                         "current", datetime.now(timezone.utc))
        if not (setting.quality == "ok" and setting.observed_at is not None
                and setting.observed_at >= requested_at
                and abs(setting.value-current) <= tolerance
                and watts.quality == "ok" and watts.observed_at is not None
                and watts.observed_at >= requested_at
                and 0 <= watts.value <= target_kw * 1.10 + 0.01):
            return False
        if not charger.get("current_readback_entity"):
            return True
        return (reading.quality == "ok" and reading.observed_at is not None
                and reading.observed_at >= requested_at
                and 0 <= reading.value <= current + tolerance)

    async def _protective_stop(self, charger, context):
        """Best-effort real STOP on an unconfirmed START, never claim it succeeded."""
        try:
            await self._native_service(
                "switch", "turn_off", {"entity_id": charger["control_entity"]}, context,
            )
            return True
        except Exception:
            _LOGGER.exception("Protective STOP could not be delivered for %s",
                              charger["id"])
            return False

    def _update_budget_progress(self, charger, session, now):
        """One measured-increment calculation for live and final receipts."""
        # Physical metering is the source of progress. Price intervals
        # must cover each actually observed meter increment completely.
        if session.get("budget_quality") == "unknown":
            # An earlier broken interval/meter epoch cannot be made qualified
            # by an unrelated later sample. Preserve its unknown progress.
            return "BUDGET_MEASURED_PROGRESS_UNAVAILABLE"
        currency = session["requested_budget_currency"]
        sample = number(
            self.runtime.hass, charger.get("energy_entity"), "energy", now
        )
        if sample.quality != "ok" or sample.observed_at is None:
            session["budget_quality"] = "unknown"
            return "BUDGET_ENERGY_METER_UNAVAILABLE"
        before = session.get("budget_last_meter_value")
        since = session.get("budget_last_meter_at")
        if before is None or since is None:
            session["budget_quality"] = "unknown"
            return "BUDGET_METER_BASELINE_MISSING"
        delta = sample.value - before
        if delta < -0.00001:
            session["budget_quality"] = "unknown"
            return "BUDGET_ENERGY_METER_RESET"
        if delta > 0.000001:
            if sample.observed_at <= since:
                session["budget_quality"] = "unknown"
                return "BUDGET_METER_TIMESTAMP_UNVERIFIED"
            # Meter delta may span several effective-price windows.
            # Without meter readings at the boundary, exact kWh split
            # is unknowable: consume the conservative MAX rate across
            # each actually covered interval, never an average invoice.
            covered_until = since
            max_rate = 0.0
            covered_periods = 0
            while covered_until < sample.observed_at:
                matches = [
                    p for p in self.runtime.price_slots
                    if p.basis == "effective" and p.currency == currency
                    and p.start <= covered_until < p.end
                ]
                if len(matches) != 1:
                    session["budget_quality"] = "unknown"
                    return "BUDGET_TARIFF_BOUNDARY_UNVERIFIED"
                price = matches[0]
                max_rate = max(max_rate, price.effective_price_per_kwh)
                next_boundary = min(price.end, sample.observed_at)
                if next_boundary <= covered_until:
                    session["budget_quality"] = "unknown"
                    return "BUDGET_TARIFF_BOUNDARY_UNVERIFIED"
                covered_until = next_boundary
                covered_periods += 1
            session["budget_cost"] += delta * max(0.0, max_rate)
            if covered_periods > 1:
                session["budget_quality"] = "conservative_effective_upper_bound"
            session["budget_last_meter_value"] = sample.value
            session["budget_last_meter_at"] = sample.observed_at
        return None

    def _switch_epoch_changed(self, charger, session, switch=None):
        """A newer ON epoch is not proof of continuous owned charging."""
        if session is None:
            return False
        switch = switch or self._switch(self.runtime.hass, charger.get("control_entity"))
        if switch is None or switch.state != "on":
            return False
        old = session.get("switch_on_since")
        observed = getattr(switch, "last_changed", None)
        if old is None or observed is None or observed.utcoffset() is None:
            return False
        return observed != datetime.fromisoformat(old)

    def _session_stop_reason(self, charger, now, *, candidate=None):
        """Demand closure is based on observed energy, time or SoC, never a guess."""
        session = candidate if candidate is not None else self._sessions.get(charger["id"])
        if session is None:
            if charger["id"] in self._start_pending:
                return None
            return "ACTIVE_CHARGING_UNOWNED_AFTER_RESTART"
        if self._switch_epoch_changed(charger, session):
            return "ACTIVE_SWITCH_EPOCH_CHANGED"
        asset = next(
            (a for a in self.runtime.configuration["assets"]
             if a["id"] == session["asset_id"]), None
        )
        if session["asset_id"] is None:
            if charger.get("asset") is not None:
                return "ACTIVE_SESSION_ASSIGNMENT_CHANGED"
        else:
            if asset is None or charger.get("asset") != session["asset_id"]:
                return "ACTIVE_SESSION_ASSIGNMENT_CHANGED"
            if not session.get("duration_without_connection"):
                identity = self.connection_confirmation(charger, now)
                if (identity is None or (session.get("connection_epoch") is not None
                        and identity["connected_at"] != session["connection_epoch"])):
                    return "CURRENT_PLUG_ASSET_UNCONFIRMED"
            if (asset.get("temporary")
                    and datetime.fromisoformat(asset["expires_at"]) <= now):
                return "TEMPORARY_ASSET_EXPIRED"
            if not session.get("resident_override") and asset.get("charging_windows") and not charging_window_allows(
                asset["charging_windows"], now, timedelta(seconds=1),
                self.runtime.hass.config.time_zone,
            ):
                return "CHARGING_WINDOW_CLOSED"
            policy_issue = None if session.get("resident_override") else self._asset_price_policy_issue(
                asset, now, finite_goal=(
                    session["requested_kwh"] is not None
                    or session["requested_duration_minutes"] is not None
                    or session.get("requested_budget_amount") is not None),
            )
            if policy_issue:
                return policy_issue
        if now >= session["hard_stop_at"]:
            return "SESSION_SAFETY_DEADLINE_REACHED"
        if session["requested_duration_minutes"] is not None:
            if (now - session["started_at"]).total_seconds() >= (
                60 * session["requested_duration_minutes"]
            ):
                return "REQUESTED_DURATION_COMPLETE"
        if session["starting_energy_kwh"] is not None:
            obs = number(self.runtime.hass, charger.get("energy_entity"), "energy", now)
            required = (session["requested_kwh"] is not None
                        or session.get("requested_budget_amount") is not None)
            delivered = (obs.value - session["starting_energy_kwh"]
                         if obs.quality == "ok" else None)
            if delivered is None or delivered < -0.00001:
                session["energy_evidence_reason"] = (obs.reason if delivered is None
                                                     else "SESSION_ENERGY_METER_RESET")
                if required:
                    return ("SESSION_ENERGY_METER_UNAVAILABLE" if delivered is None
                            else "SESSION_ENERGY_METER_RESET")
                # A missing optional meter affects accounting, not a finite
                # duration or SoC target. Do not reconstruct the lost baseline.
                session["starting_energy_kwh"] = None
                session["actual_energy_kwh"] = None
            else:
                session["actual_energy_kwh"] = round(max(0, delivered), 6)
                if (session["requested_kwh"] is not None
                        and delivered >= session["requested_kwh"]):
                    return "REQUESTED_ENERGY_COMPLETE"
        if session.get("requested_budget_amount") is not None or session.get("budget_quality") in (
                "qualified_effective_meter_increments", "conservative_effective_upper_bound"):
            issue = self._update_budget_progress(charger, session, now)
            if issue and session.get("requested_budget_amount") is not None:
                return issue
        if session.get("requested_budget_amount") is not None:
            currency = session["requested_budget_currency"]
            current = self._qualified_budget_price(now, currency)
            if current is None:
                session["budget_quality"] = "unknown"
                return "BUDGET_EFFECTIVE_TARIFF_UNAVAILABLE"
            remaining = (
                session["requested_budget_amount"] - session["budget_cost"]
            )
            if remaining <= 0.000001:
                return "REQUESTED_BUDGET_COMPLETE"
            # Leave conservative headroom for meter/provider cadence and STOP
            # latency; money shown to residents remains an estimate, not a bill.
            conservative_headroom = (
                max(0.0, current.effective_price_per_kwh)
                * charger["rated_power_kw"] * (120 / 3600) + 0.02
            )
            if remaining <= conservative_headroom:
                return "REQUESTED_BUDGET_COMPLETE"
        if session["soc_target"] is not None:
            # A same-type target edit is a current SoC objective, not a new meter intent.
            if not session.get("resident_override"):
                session["soc_target"] = asset.get("target_soc", session["soc_target"])
            soc = soc_with_health(
                    self.runtime.hass, asset.get("soc_entity"),
                    asset.get("soc_stale_entity"), now,
                )
            if soc.quality != "ok":
                return "SESSION_SOC_UNAVAILABLE"
            if soc.value >= session["soc_target"]:
                return "SOC_TARGET_REACHED"
        return None

    def _resident_adjust_goal_reasons(self, charger, at):
        """Read-only availability hints; execute always rechecks fresh evidence."""
        session = self._sessions.get(charger["id"], {})
        if not session.get("resident_override"):
            return {}
        meter = number(self.runtime.hass, charger.get("energy_entity"), "energy", at)
        energy = (session.get("starting_energy_kwh") is not None and
                  meter.quality == "ok" and meter.value >= session["starting_energy_kwh"] - 0.00001)
        budget = (energy and session.get("budget_cost") is not None
                  and session.get("budget_quality") in (
                      "qualified_effective_meter_increments", "conservative_effective_upper_bound")
                  and session.get("requested_budget_currency") == "EUR"
                  and self._qualified_budget_price(at, "EUR") is not None)
        return {"keep": "READY", "duration": "READY",
                "goal": "READY" if self._resident_default_kind(charger) == "goal" else "ASSET_DEMAND_UNVERIFIED",
                "energy": "READY" if energy else "ASSET_MEASURED_PROGRESS_UNAVAILABLE",
                "budget": "READY" if budget else "BUDGET_MEASURED_PROGRESS_UNAVAILABLE"}

    def _resident_remaining(self, uid, at):
        row = self._sessions.get(uid)
        if not row or not row.get("resident_override"):
            return None
        energy, budget = row.get("actual_energy_kwh"), row.get("budget_cost")
        return {
            "minutes": round(max(0, (row["hard_stop_at"] - at).total_seconds()/60), 1),
            "energy_kwh": round(max(0, row["requested_kwh"] - energy), 3)
                if row.get("requested_kwh") is not None and energy is not None else None,
            "budget": round(max(0, row["requested_budget_amount"] - budget), 2)
                if row.get("requested_budget_amount") is not None and budget is not None
                and row.get("budget_quality") in ("qualified_effective_meter_increments",
                    "conservative_effective_upper_bound") else None,
        }

    def _stage_resident_adjustment(self, charger, at, request):
        """Build an amended intent without changing the owned session or baseline."""
        uid = charger["id"]
        session = self._sessions.get(uid)
        if not session or not session.get("resident_override"):
            return None, "CURRENT_CHANGE_REQUIRES_OWNED_SESSION", None
        request = dict(request or {})
        expected = request.pop("session_started_at", None)
        if expected != session["started_at"].isoformat():
            return None, "SESSION_CHANGED_REOPEN_CHARGING", None
        use_asset_goal = request.pop("use_asset_goal", False)
        if type(use_asset_goal) is not bool or (use_asset_goal and request):
            return None, "ONE_FINITE_MANUAL_LIMIT_REQUIRED", None
        unsafe, limit, issue = self._active_safety(charger, at)
        if unsafe or limit:
            return None, issue or limit or "ACTIVE_SESSION_NOT_SAFE_FOR_MODULATION", None
        candidate = deepcopy(session)
        if not request and not use_asset_goal:
            return candidate, None, None
        asset = next((a for a in self.runtime.configuration["assets"]
                      if a["id"] == session["asset_id"]), None)
        energy = duration = budget = currency = soc_target = None
        end = session["started_at"] + timedelta(hours=24)
        if use_asset_goal:
            if asset is None or self._resident_default_kind(charger) != "goal":
                return None, "ASSET_DEMAND_UNVERIFIED", None
            energy, duration, budget, currency = (asset.get(k) for k in
                ("requested_kwh", "requested_duration_minutes", "requested_budget_amount", "requested_budget_currency"))
            soc_target = asset.get("target_soc") if all(v is None for v in (energy, duration, budget)) else None
            due = datetime.fromisoformat(asset["ready_by"]) if asset.get("ready_by") else None
            if asset.get("ready_by_repeat", "none") != "none" and (
                    due is not None or asset.get("ready_by_repeat") == "specific_days"):
                due, issue = resolve_recurring_ready_by(due, at, asset["ready_by_repeat"],
                    self.runtime.hass.config.time_zone, asset.get("ready_by_weekdays"))
                if due is None:
                    return None, issue, None
            if due is not None:
                end = min(end, due)
            if any(v is not None for v in (energy, duration, budget)):
                progress = self.measured_intent_usage(asset, charger, due, at)
                same_intent = session.get("intent_key") == self._intent_key(asset, charger, due)
                for field, value, accrued in (
                    ("energy_kwh", energy, session.get("actual_energy_kwh")),
                    ("duration_minutes", duration, (at-session["started_at"]).total_seconds()/60),
                    ("budget_amount", budget, session.get("budget_cost")),
                ):
                    if value is not None and (progress.get(field) is None or (same_intent and accrued is None)):
                        return None, "ASSET_MEASURED_PROGRESS_UNAVAILABLE", None
                if energy is not None:
                    energy = max(0, energy-progress["energy_kwh"]+(session["actual_energy_kwh"] if same_intent else 0))
                if duration is not None:
                    duration = max(0, duration-progress["duration_minutes"]+((at-session["started_at"]).total_seconds()/60 if same_intent else 0))
                if budget is not None:
                    budget = max(0, budget-progress["budget_amount"]+(session["budget_cost"] if same_intent else 0))
        else:
            issue = self._finite_manual_limit_issue(request)
            if issue:
                return None, issue, None
            energy, duration, budget, currency = (request.get(k) for k in
                ("energy_kwh", "duration_minutes", "cost_amount", "currency"))
        bounded = charger["kind"] == "on_off" and duration is not None
        cable = self._connection(charger, at)
        if not (bounded and self.duration_connection_allowed(cable)):
            if cable.quality != "ok" or cable.value is not True:
                return None, "PHYSICAL_CONNECTION_UNVERIFIED", None
            if number(self.runtime.hass, charger.get("power_entity"), "power", at).quality != "ok":
                return None, "INDEPENDENT_POWER_UNAVAILABLE", None
            if asset is not None:
                identity = self.connection_confirmation(charger, at)
                if identity is None or identity["connected_at"] != session.get("connection_epoch"):
                    return None, "CURRENT_PLUG_ASSET_UNCONFIRMED", None
        if energy is not None or budget is not None:
            if candidate.get("starting_energy_kwh") is None or candidate.get("actual_energy_kwh") is None:
                return None, "ASSET_MEASURED_PROGRESS_UNAVAILABLE", None
        if budget is not None:
            if (candidate.get("budget_cost") is None
                    or candidate.get("budget_quality") not in (
                        "qualified_effective_meter_increments", "conservative_effective_upper_bound")
                    or candidate.get("requested_budget_currency") != currency):
                return None, "BUDGET_MEASURED_PROGRESS_UNAVAILABLE", None
            if self._qualified_budget_price(at, currency) is None:
                return None, "BUDGET_EFFECTIVE_TARIFF_UNAVAILABLE", None
        if duration is not None:
            end = min(end, session["started_at"] + timedelta(minutes=duration))
        candidate.update(requested_kwh=energy, requested_duration_minutes=duration,
                         requested_budget_amount=budget, soc_target=soc_target,
                         manual_duration=not use_asset_goal and duration is not None,
                         duration_without_connection=bounded, hard_stop_at=max(session["started_at"], end))
        issue = self._session_stop_reason(charger, at, candidate=candidate)
        complete = ("SESSION_SAFETY_DEADLINE_REACHED", "REQUESTED_DURATION_COMPLETE",
                    "REQUESTED_ENERGY_COMPLETE", "REQUESTED_BUDGET_COMPLETE", "SOC_TARGET_REACHED")
        if issue and issue not in complete:
            return None, issue, None
        return candidate, None, issue

    def _start_session(self, charger, observed, manual_request=None, *,
                       command_at, baseline, plug_epoch):
        """Adopt a confirmed physical start, with a bounded attributable intent."""
        resident, manual_request = self._manual_goal(manual_request)
        asset = next(
            (a for a in self.runtime.configuration["assets"]
             if a["id"] == charger.get("asset")), None
        )
        if manual_request is None and asset is None:
            return "ASSET_NOT_ASSIGNED"
        now = datetime.now(timezone.utc)
        explicit_energy = (
            manual_request.get("energy_kwh") if manual_request is not None
            else asset.get("requested_kwh")
        )
        duration = (
            manual_request.get("duration_minutes") if manual_request is not None
            else asset.get("requested_duration_minutes")
        )
        budget = (
            manual_request.get("cost_amount") if manual_request is not None
            else asset.get("requested_budget_amount")
        )
        budget_currency = (
            manual_request.get("currency") if manual_request is not None
            else asset.get("requested_budget_currency")
        )
        intent_key = None
        budget_minutes = 24 * 60
        if asset is not None:
            raw_due = asset.get("ready_by")
            due = datetime.fromisoformat(raw_due) if raw_due else None
            if asset.get("ready_by_repeat", "none") != "none" and (due is not None or asset.get("ready_by_repeat") == "specific_days"):
                due, error = resolve_recurring_ready_by(
                    due, now, asset["ready_by_repeat"],
                    self.runtime.hass.config.time_zone,
                    asset.get("ready_by_weekdays"),
                )
                if due is None:
                    return error
            intent_key = self._intent_key(asset, charger, due)
            if resident and manual_request is not None:
                intent_key = self._inflight[asset["id"]]
            if manual_request is None and (explicit_energy is not None or duration is not None or budget is not None):
                remaining, issue = self._remaining_finite_goal(asset, charger, due, now)
                if issue:
                    return issue
                explicit_energy, duration, budget, budget_minutes = remaining
                if explicit_energy is not None and explicit_energy <= 0:
                    return "TARGET_ALREADY_MET"
        soc_target = (
            asset.get("target_soc")
            if (asset is not None and explicit_energy is None
                    and duration is None and budget is None)
            else None
        )
        starting_energy = None
        meter_reason = "SOURCE_NOT_SELECTED"
        if charger.get("energy_entity"):
            sample = number(self.runtime.hass, charger["energy_entity"], "energy", now)
            if (baseline.quality == "ok" and sample.quality == "ok"
                    and sample.value >= baseline.value - 0.00001):
                starting_energy = baseline.value
                meter_reason = "OK"
            else:
                meter_reason = ("SESSION_ENERGY_METER_RESET_AT_START"
                                if baseline.quality == sample.quality == "ok"
                                else baseline.reason if baseline.quality != "ok"
                                else sample.reason)
            if starting_energy is None and (explicit_energy is not None or budget is not None):
                return ("SESSION_ENERGY_METER_RESET_AT_START"
                        if baseline.quality == sample.quality == "ok"
                        else "SESSION_ENERGY_METER_UNAVAILABLE")
        elif explicit_energy is not None or budget is not None:
            return "MEASURED_ENERGY_METER_REQUIRED"
        if budget is not None and self._qualified_budget_price(
                now, budget_currency) is None:
            return "BUDGET_EFFECTIVE_TARIFF_UNAVAILABLE"
        # Session cannot run longer than 24h on one manual authorization.
        end = command_at + timedelta(minutes=budget_minutes if budget is not None else 24 * 60)
        if duration is not None:
            end = min(end, command_at + timedelta(minutes=duration))
        if (not resident or manual_request is None) and asset is not None and (
                asset.get("ready_by")
                or asset.get("ready_by_repeat") == "specific_days"):
            due = (datetime.fromisoformat(
                asset["ready_by"].replace("Z", "+00:00")
            ).astimezone(timezone.utc) if asset.get("ready_by") else None)
            if asset.get("ready_by_repeat", "none") != "none":
                due, _ = resolve_recurring_ready_by(
                    due, now, asset["ready_by_repeat"],
                    self.runtime.hass.config.time_zone,
                    asset.get("ready_by_weekdays"),
                )
            if due is None:
                return "READY_BY_UNAVAILABLE"
            end = min(end, due)
        identity = self.connection_confirmation(charger, now) if asset is not None else None
        if plug_epoch is not None and (identity is None or identity["connected_at"] != plug_epoch):
            return "CURRENT_PLUG_CHANGED_DURING_START"
        track_budget = budget is not None or (resident and starting_energy is not None
            and self._qualified_budget_price(command_at, "EUR") is not None)
        if track_budget and budget_currency is None:
            budget_currency = "EUR"
        self._sessions[charger["id"]] = {
            "asset_id": asset["id"] if asset is not None else None,
            "connection_epoch": identity["connected_at"] if identity else None,
            "identity_basis": identity["basis"] if identity else None,
            "intent_key": intent_key,
            "manual_duration": manual_request is not None and duration is not None,
            "duration_without_connection": charger["kind"] == "on_off" and duration is not None,
            "resident_override": resident,
            "manual_mode": (self.runtime.configuration["controller"]["mode"]
                            if resident or manual_request is not None else None),
            "switch_only": observed.reason == "NATIVE_SWITCH_STATE",
            "enabled_before_draw": observed.reason == "ENABLED_WAITING_FOR_VEHICLE",
            # Conservative control/accounting boundary; physical confirmation
            # is separately recorded, not backdated to the command.
            "started_at": command_at,
            "confirmed_at": observed.observed_at,
            "hard_stop_at": end,
            "requested_kwh": explicit_energy,
            "requested_duration_minutes": duration,
            "requested_budget_amount": budget,
            "requested_budget_currency": budget_currency,
            "budget_cost": 0.0 if track_budget else None,
            "budget_quality": (
                "qualified_effective_meter_increments"
                if track_budget else "not_applicable"
            ),
            "budget_last_meter_value": starting_energy,
            "budget_last_meter_at": command_at if track_budget else None,
            "soc_target": soc_target,
            "starting_energy_kwh": starting_energy,
            "energy_evidence_reason": meter_reason,
            "actual_energy_kwh": (round(max(0, sample.value-starting_energy), 6)
                                  if starting_energy is not None else None),
            "last_physical_readback": observed.observed_at,
            "target_current_a": None,
        }
        return None

    def _pending_start_issue(self, charger, at, plan_slot, current_a, manual_request,
                             configuration, *, energized=False):
        """Reuse admission after async boundaries, allowing only this intent."""
        current = self.runtime.configuration
        if plan_slot is not None and not self._grant_is_current(plan_slot, at):
            return "PLAN_SLOT_NOT_AUTHORIZED"
        if not plan_authority_unchanged(configuration, current):
            return "CONFIGURATION_CHANGED_DURING_START"
        # Re-read the native range and every applicable site/phase/circuit
        # constraint, not the old effective charger snapshot.
        raw = next((c for c in current["chargers"] if c["id"] == charger["id"]), None)
        if raw is None:
            return "UNKNOWN_CHARGER"
        fresh = self.effective_charger(raw)
        state = self._switch(self.runtime.hass, fresh.get("control_entity"))
        if state is None or (not energized and state.state != "off"):
            return "NATIVE_SWITCH_STATE_CHANGED_DURING_START"
        return self._admit_start(
            fresh, at, planned=plan_slot is not None, target_current=current_a,
            manual_request=manual_request, plan_slot=plan_slot, own_intent=True,
            energized=energized,
        )

    def _draw_binding(self, charger, asset):
        """Fingerprint only the existing identity and electrical source context."""
        fields = ("id", "asset", "kind", "control_entity", "connected_entity",
                  "connected_states", "disconnected_states", "power_entity",
                  "current_control_entity", "current_readback_entity", "phase_count",
                  "voltage_v", "phase_ids", "min_current_a", "max_current_a",
                  "current_step_a", "rated_power_kw", "min_charging_power_kw",
                  "max_charging_power_kw", "circuit_id", "circuit_limit_a")
        asset_fields = ("id", "kind", "soc_entity", "soc_stale_entity", "max_charge_kw",
                        "capacity_kwh", "charge_efficiency", "temporary")
        epochs = self.runtime.power_bindings.get(charger["id"], [])
        return sha256(dumps([
            {field: charger.get(field) for field in fields},
            {field: asset.get(field) for field in asset_fields},
            epochs[-1] if epochs else None,
        ], sort_keys=True).encode()).hexdigest()

    def _finance_meter_identity(self, entity_id):
        """Exact live native meter registry identity, not a mutable HA address."""
        if not entity_id:
            return None
        try:
            from homeassistant.helpers import entity_registry as er
            row = er.async_get(self.runtime.hass).async_get(entity_id)
        except (ImportError, AttributeError):
            return None
        return row.id if row and row.domain == "sensor" and row.disabled_by is None else None

    def observe_finance_window(self, charger, at, power, cable):
        """Extend only a consecutive observed identity window on the owned session."""
        uid = charger["id"]
        session = self._sessions.get(uid)
        if session is None:
            return
        def discard():
            session.pop("_finance_window", None)
        source = charger.get("energy_entity")
        registry_id = self._finance_meter_identity(source)
        meter = number(self.runtime.hass, source, "energy", at)
        switch = self._switch(self.runtime.hass, charger.get("control_entity"))
        if (not charger_is_active(charger) or not registry_id or not session.get("asset_id")
                or session["asset_id"] != charger.get("asset")
                or not session.get("connection_epoch") or session.get("switch_only")
                or session.get("starting_energy_kwh") is None
                or uid in self._quarantine or uid in self._start_pending or uid in self._stop_pending
                or uid in self._control_gaps
                or not session["confirmed_at"] <= at < session["hard_stop_at"]
                or cable.quality != "ok" or cable.value is not True
                or switch is None or switch.state != "on"
                or self._switch_epoch_changed(charger, session, switch)
                or power.quality != "ok" or power.value < start_power_limit(charger)
                or meter.quality != "ok" or meter.value < session["starting_energy_kwh"] - 0.00001
                or any(read.observed_at is None or not timedelta(0) <= at-read.observed_at <= timedelta(minutes=2)
                       for read in (meter, power, cable))):
            return discard()
        # Never turn a restored source state into new observed identity evidence.
        for source_id in (source, charger.get("power_entity"), charger.get("connected_entity")):
            native = self.runtime.hass.states.get(source_id)
            if native is None or native.attributes.get("restored"):
                return discard()
        identity = self.connection_confirmation(charger, at)
        if not identity or identity["connected_at"] != session["connection_epoch"]:
            return discard()
        rev = configuration_revision(self.runtime.configuration)
        epochs = self.runtime.energy_bindings.get(uid, [])
        if not epochs:
            return discard()
        binding = sha256(dumps([registry_id, epochs[-1], rev], sort_keys=True).encode()).hexdigest()
        previous = session.get("_finance_window")
        if previous is not None and (previous["binding"] != binding or
                meter.value < previous["last_meter"] - 0.00001 or
                meter.observed_at < previous["last_meter_at"] or
                not timedelta(0) <= at-previous["end"] <= timedelta(minutes=2)):
            return discard()
        start = previous["start"] if previous else at
        session["_finance_window"] = {
            "binding": binding, "start": start, "end": at,
            "last_meter": meter.value, "last_meter_at": meter.observed_at,
            "meter_registry_id": registry_id, "meter_entity": source,
            "configuration_revision": rev,
        }

    def finance_window(self, charger_id, at):
        """No current observation is synthesized when a consumer reads."""
        session = self._sessions.get(charger_id)
        window = session.get("_finance_window") if session else None
        if charger_id in self._control_gaps or not window or not window["start"] < window["end"] <= at:
            return None
        expires = min(window["end"] + timedelta(minutes=2), session["hard_stop_at"])
        if at >= expires or window["configuration_revision"] != configuration_revision(self.runtime.configuration):
            return None
        charger = next((row for row in self.runtime.configuration["chargers"] if row["id"] == charger_id), None)
        if (not charger or not charger_is_active(charger)
                or charger.get("asset") != session["asset_id"]
                or charger.get("energy_entity") != window["meter_entity"]
                or self._finance_meter_identity(window["meter_entity"]) != window["meter_registry_id"]):
            return None
        switch = self._switch(self.runtime.hass, charger.get("control_entity"))
        if switch is None or switch.state != "on" or self._switch_epoch_changed(charger, session, switch):
            return None
        controller_id = self.runtime.configuration["controller"]["id"]
        activity_id = sha256(dumps([controller_id, charger_id, session["asset_id"],
                                    session["started_at"].isoformat()]).encode()).hexdigest()
        return {
            "controller_id": controller_id, "charger_id": charger_id,
            "asset_id": session["asset_id"], "configuration_revision": window["configuration_revision"],
            "meter_entity": window["meter_entity"], "meter_registry_id": window["meter_registry_id"],
            "activity_id": activity_id, "phase": "active",
            "start_at": window["start"].isoformat(), "end_at": window["end"].isoformat(),
            "valid_until": expires.isoformat(),
        }

    def observe_session_soc(self, charger, asset, at, soc):
        """One volatile advisory anchor on the existing physically owned session."""
        uid = charger["id"]
        session = self._sessions.get(uid)
        if session is None:
            return None

        def clear():
            session.pop("_planning_soc_anchor", None)
            return None

        capacity, efficiency = asset.get("capacity_kwh"), asset.get("charge_efficiency")
        if (session.get("asset_id") != asset["id"] or charger.get("asset") != asset["id"]
                or not charger_is_active(charger) or uid in self._quarantine
                or uid in self._start_pending or uid in self._stop_pending or uid in self._control_gaps
                or not session.get("connection_epoch") or session.get("starting_energy_kwh") is None
                or not session["confirmed_at"] <= at < session["hard_stop_at"]
                or type(capacity) not in (int, float) or not isfinite(capacity) or capacity <= 0
                or type(efficiency) not in (int, float) or not isfinite(efficiency) or not 0 < efficiency <= 1
                or not asset.get("soc_entity") or not charger.get("energy_entity")):
            return clear()
        identity = self.connection_confirmation(charger, at)
        switch = self._switch(self.runtime.hass, charger.get("control_entity"))
        if (not identity or identity["connected_at"] != session["connection_epoch"]
                or switch is None or switch.state != "on"):
            return clear()
        meter = number(self.runtime.hass, charger["energy_entity"], "energy", at)
        if (meter.quality != "ok" or meter.observed_at is None
                or not session["started_at"] <= meter.observed_at <= at
                or at-meter.observed_at > timedelta(minutes=2)
                or meter.value < session["starting_energy_kwh"] - 0.00001):
            return clear()
        epochs = self.runtime.energy_bindings.get(uid, [])
        if not epochs:
            return clear()
        binding = sha256(dumps([self._draw_binding(charger, asset), charger["energy_entity"],
                               epochs[-1]], sort_keys=True).encode()).hexdigest()
        anchor = session.get("_planning_soc_anchor")
        if anchor and (anchor["binding"] != binding or meter.value < anchor["last_meter"] - 0.00001
                       or meter.observed_at < anchor["last_at"]
                       or meter.observed_at-anchor["last_at"] > timedelta(minutes=2)):
            clear()
            anchor = None
        if anchor:
            anchor["last_meter"] = meter.value
            anchor["last_at"] = meter.observed_at
        if soc.quality == "ok":
            # Never refresh an old SoC anchor from a newly reported meter.
            # Both reports must belong to this session and be contemporaneous.
            source = self.runtime.hass.states.get(asset["soc_entity"])
            attrs = getattr(source, "attributes", {})
            if (soc.observed_at is not None and session["started_at"] <= soc.observed_at <= at
                    and at-soc.observed_at <= timedelta(minutes=2)
                    and abs(soc.observed_at-meter.observed_at) <= timedelta(seconds=60)
                    and not attrs.get("restored") and not attrs.get("estimated")
                    and (not anchor or soc.observed_at > anchor["soc_at"])):
                session["_planning_soc_anchor"] = {
                    "binding": binding, "soc": soc.value, "soc_at": soc.observed_at,
                    "meter": meter.value, "last_meter": meter.value, "last_at": meter.observed_at,
                }
            return None
        if soc.quality not in ("unknown", "unavailable", "stale") or anchor is None:
            return clear()
        delivered = max(0.0, meter.value-anchor["meter"])
        estimate = anchor["soc"] + delivered*efficiency/capacity*100
        if not 0 <= estimate <= 100:
            return clear()
        valid_until = min(session["hard_stop_at"], meter.observed_at + timedelta(minutes=2))
        if valid_until <= at:
            return clear()
        return {
            "asset_id": asset["id"], "charger_id": uid,
            "configuration_revision": configuration_revision(self.runtime.configuration),
            "session_started_at": session["started_at"].isoformat(),
            "anchor_soc_pct": anchor["soc"], "anchor_at": anchor["soc_at"].isoformat(),
            "estimated_soc_pct": round(estimate, 3), "delivered_grid_kwh": round(delivered, 6),
            "observed_at": meter.observed_at.isoformat(), "valid_until": valid_until.isoformat(),
            "basis": "same_session_meter_estimate", "execution_authorized": False,
        }

    def prior_session_draw(self, charger, asset, at, soc):
        """Reuse a bounded observation, not a learned vehicle maximum.

        The newest same-owner receipt must itself contain qualified evidence.
        Old or changed source/wiring/SoC context returns to ordinary planning.
        The estimate never authorizes a command or changes reserved current.
        """
        if (charger["kind"] != "variable_current" or asset.get("temporary")
                or not asset.get("soc_entity") or soc.quality != "ok"
                or charger["id"] in self._sessions):
            return None
        for receipt in reversed(self._session_history):
            if (receipt["charger_id"] != charger["id"]
                    or receipt["asset_id"] != asset["id"]):
                continue
            draw = receipt.get("draw_evidence")
            if receipt.get("physical_stop_confirmed") is not True or not isinstance(draw, dict):
                return None
            try:
                stamp = datetime.fromisoformat(draw["observed_at"])
                begun = datetime.fromisoformat(receipt["started_at"])
                ended = datetime.fromisoformat(receipt["ended_at"])
                if (not begun <= stamp <= ended <= at
                        or at-stamp > timedelta(days=30)
                        or draw["binding"] != self._draw_binding(charger, asset)
                        or type(draw["sample_count"]) is not int or draw["sample_count"] < 3):
                    return None
                values = [draw[key] for key in ("power_kw", "setpoint_kw", "current_a",
                                                "soc_min", "soc_max")]
                if any(type(v) not in (int, float) or not isfinite(v) for v in values):
                    return None
                power_kw, setpoint_kw, current, soc_min, soc_max = values
                issue, qualified_kw = self._requested_current(charger, current, at)
                if (issue is not None or abs(qualified_kw-setpoint_kw) > 1e-6
                        or not 0 < power_kw <= setpoint_kw*1.10
                        or not 0 <= soc_min <= soc_max <= 100
                        or soc_max-soc_min > 5
                        or not soc_min-5 <= soc.value <= soc_max+5):
                    return None
            except (KeyError, TypeError, ValueError, OverflowError):
                return None
            return {"power_kw": power_kw, "setpoint_kw": setpoint_kw,
                    "observed_at": draw["observed_at"], "sample_count": draw["sample_count"],
                    "basis": "qualified_prior_session"}
        return None

    def qualified_session_draw(self, charger, asset, at, power, soc):
        """Short-lived same-session evidence, never a learned EV maximum.

        Require distinct fresh native reports under one verified setpoint,
        wiring, plug and narrow SoC band. A transient or changed setpoint
        cannot be treated as a sustained forecast. No persisted raw telemetry.
        """
        uid = charger["id"]
        session = self._sessions.get(uid)
        def clear():
            self._draw_samples.pop(uid, None)
            return None
        if (not session or charger["kind"] != "variable_current"
                or session.get("asset_id") != asset["id"]
                or uid in self._quarantine or uid in self._current_pending
                or uid in self._start_pending or uid in self._paused
                or power.quality != "ok" or power.observed_at is None
                or not timedelta(0) <= at-power.observed_at <= timedelta(minutes=2)
                or power.value <= start_power_limit(charger)):
            return clear()
        target = session.get("target_current_a")
        issue, setpoint_kw = self._requested_current(charger, target, at)
        if issue is not None:
            return clear()
        identity = self.connection_confirmation(charger, at)
        if (not identity or identity["connected_at"] != session.get("connection_epoch")
                or self._switch(self.runtime.hass, charger.get("control_entity")) is None
                or self._switch(self.runtime.hass, charger.get("control_entity")).state != "on"):
            return clear()
        setting = number(self.runtime.hass, charger.get("current_control_entity"), "current", at)
        if (setting.quality != "ok" or abs(setting.value-target) > 1e-6
                or power.value > target*charger["voltage_v"]*charger["phase_count"]/1000*1.10):
            return clear()
        if charger.get("current_readback_entity"):
            amps = number(self.runtime.hass, charger["current_readback_entity"], "current", at)
            if (amps.quality != "ok" or amps.observed_at is None
                    or not timedelta(0) <= at-amps.observed_at <= timedelta(minutes=2)
                    or amps.value > target+max(0.25, charger["current_step_a"]/2)):
                return clear()
            amp_kw = amps.value*charger["voltage_v"]*charger["phase_count"]/1000
            if abs(power.value-amp_kw) > max(0.15, power.value*0.20):
                return clear()
        soc_value = soc.value if soc.quality == "ok" else None
        key = (asset["id"], session["started_at"], identity["connected_at"], target,
               charger.get("power_entity"), charger.get("current_control_entity"),
               charger.get("current_readback_entity"), charger["phase_count"],
               charger["voltage_v"], tuple(charger.get("phase_ids", ())))
        prior = self._draw_samples.get(uid)
        rows = prior[1] if prior and prior[0] == key else []
        rows = [row for row in rows if timedelta(0) <= at-row[0] <= timedelta(minutes=10)]
        stamp = power.observed_at
        if stamp < session.get("confirmed_at", session["started_at"]):
            return clear()
        if rows and stamp < rows[-1][0]:
            return clear()
        if rows and stamp > rows[-1][0] and (
                stamp-rows[-1][0] > timedelta(minutes=3)
                or abs(power.value-rows[-1][1]) > max(0.1, rows[-1][1]*0.15)):
            rows = []
        if rows and ((soc_value is None) != (rows[0][2] is None)
                     or (soc_value is not None and abs(soc_value-rows[0][2]) > 5)):
            rows = []
        # Native providers can report every second. Keep enough temporal
        # span rather than evicting five minutes of evidence on every burst.
        if not rows or stamp-rows[-1][0] >= timedelta(seconds=30):
            rows.append((stamp, power.value, soc_value))
        rows = rows[-20:]
        self._draw_samples[uid] = (key, rows)
        if (len(rows) < 3 or rows[-1][0]-rows[0][0] < timedelta(minutes=5)
                or max(row[1] for row in rows)-min(row[1] for row in rows)
                   > max(0.1, min(row[1] for row in rows)*0.15)):
            return None
        draw = {"power_kw": round(min(row[1] for row in rows), 6),
                "setpoint_kw": setpoint_kw, "observed_at": rows[-1][0].isoformat(),
                "sample_count": len(rows), "basis": "sustained_current_session"}
        # Keep a single qualified summary in the original session receipt;
        # no historical raw samples, separate model, or persistence owner.
        if soc_value is not None and asset.get("soc_entity") and not asset.get("temporary"):
            session["draw_evidence"] = {
                **draw, "binding": self._draw_binding(charger, asset), "current_a": target,
                "soc_min": min(row[2] for row in rows),
                "soc_max": max(row[2] for row in rows),
            }
        return draw

    def _accept_slot(self, charger, slot, revision):
        """Accept only a physically confirmed current slot; keep bounded evidence."""
        # The native writer may have admitted a smaller setpoint than the
        # proposal. Never publish the proposed ceiling as physical acceptance.
        uid = charger["id"]
        confirmed = datetime.now(timezone.utc)
        # A native command or checkpoint may have yielded since the caller's
        # admission. Publish evidence only from the current physical authority.
        raw = next((c for c in self.runtime.configuration["chargers"]
                    if c["id"] == uid), None)
        session = self._sessions.get(uid)
        if (raw is None or not charger_is_active(raw) or not session
                or session.get("asset_id") != slot.asset_uid
                or session.get("manual_mode") is not None
                or uid in (self._paused | self._quarantine | self._stop_pending | self._stop_requested)
                or not self._grant_is_current(slot, confirmed)):
            return False
        charger = self.effective_charger(raw)
        switch = self._switch(self.runtime.hass, charger.get("control_entity"))
        if switch is None or switch.state != "on":
            return False
        current = slot.current_a
        power = slot.power_kw
        if charger["kind"] == "variable_current":
            current = session.get("target_current_a")
            if current is None or slot.current_a is None or current > slot.current_a+1e-6:
                return False
        unsafe, limit, _ = self._active_safety(charger, confirmed, candidate_slot=slot)
        if unsafe or limit is not None:
            return False
        if charger["kind"] == "variable_current":
            power = round(current * charger["voltage_v"] * charger["phase_count"] / 1000, 6)
        record = {
            "charger_id": charger["id"], "asset_id": slot.asset_uid,
            "start": slot.start, "end": slot.end,
            "confirmed_from": confirmed.isoformat(),
            "power_kw": power, "current_a": current,
            "revision": revision, "status": "accepted",
        }
        # Live authority never survives restart. The separately retained
        # quarter receipt is historical evidence only, not a replay grant.
        previous = self._accepted.get(uid)
        same_quarter = (previous is not None and previous["start"] == slot.start
                        and previous["end"] == slot.end
                        and previous["asset_id"] == slot.asset_uid)
        if same_quarter:
            # A delayed native timer may revalidate a source-first admission.
            # Its fresh grant is live authority, not a second historical receipt.
            if (uid, slot.start) not in self._accepted_history:
                return False
            record["confirmed_from"] = previous["confirmed_from"]
        self._accepted[uid] = {
            **record, "_slot": slot, "_configuration": self._grant_configuration,
            "_prices": self._grant_prices,
        }
        if not same_quarter:
            self._accepted_history[(uid, slot.start)] = record
        threshold = datetime.now(timezone.utc) - timedelta(hours=48)
        for key, old in list(self._accepted_history.items()):
            if old["end"] < threshold:
                del self._accepted_history[key]
        return True

    def _record_accepted_current(self, charger, current, at):
        accepted = self._accepted.get(charger["id"])
        if not accepted or not accepted["start"] <= at < accepted["end"]:
            return True
        if accepted["current_a"] is None or abs(accepted["current_a"] - current) <= 1e-6:
            return True
        power = round(current * charger["voltage_v"] * charger["phase_count"] / 1000, 6)
        receipt = self._accepted_history[(charger["id"], accepted["start"])]
        changes = receipt.setdefault("changes", [])
        if datetime.fromisoformat(changes[-1]["at"] if changes else
                                 receipt.get("confirmed_from", receipt["start"].isoformat())) >= at:
            # Do not fabricate chronology after a clock correction.
            self._evidence_invalid = True
            self._persistence_verified = False
            return False
        accepted.update(current_a=current, power_kw=power)
        changes.append({"at": at.isoformat(), "current_a": current, "power_kw": power})
        return True

    def _close_accepted_history(self, uid, at):
        accepted = self._accepted.get(uid)
        if accepted and at is not None and at < accepted["end"]:
            confirmed = datetime.fromisoformat(accepted.get("confirmed_from", accepted["start"].isoformat()))
            receipt = self._accepted_history[(uid, accepted["start"])]
            # A stale STOP observation cannot extend the confirmed segment.
            close = max(confirmed, at)
            receipt["changes"] = [row for row in receipt.get("changes", [])
                                  if datetime.fromisoformat(row["at"]) < close]
            receipt["closed_at"] = close.isoformat()

    def _grant_is_current(self, slot, at):
        """Recheck grant after waiting for the native writer lock."""
        if (self._admission_block_reason or slot is None or self._grant_configuration is None
                or self._grants.get(slot.charger_uid) != slot
                or not slot.start <= at < slot.end):
            return False
        current = self.runtime.configuration
        assessment = self.runtime.assessment
        if not (assessment and assessment.plan.revision == self._grant_plan_revision
                and plan_authority_unchanged(self._grant_configuration, current)):
            return False
        selected = current["controller"].get("binding_entity") or current["controller"].get("site_power_entity")
        if selected:
            captured = self.runtime._plan_binding
            if (captured is None or captured[2] != selected or captured[3] is None
                    or captured[5] is not assessment.plan):
                return False
            envelope, _ = binding(
                self.runtime.hass, selected, at, controller_id=current["controller"]["id"],
                configuration_revision=configuration_revision(current),
            )
            if envelope != captured[3]:
                return False
        return self._slot_tariff_is_current(slot, at, self._grant_prices)

    def _slot_tariff_is_current(self, slot, at, prices):
        """A changed or lost selected tariff cannot inherit an earlier decision."""
        current = self.runtime.configuration
        asset = next((a for a in current["assets"] if a["id"] == slot.asset_uid), None)
        if asset is None:
            return False
        needs_price = (current["controller"]["mode"] == "Economy"
                       or slot.strategy in ("economy", "negative_tariff")
                       or any(asset.get(k) is not None for k in (
                           "maximum_price_per_kwh", "low_price_trigger_per_kwh",
                           "requested_budget_amount")))
        if needs_price:
            fresh, quality, _ = self.runtime.qualified_tariff(at)
            expected = [q for q in prices if q.start <= slot.start and q.end >= slot.end]
            available = [q for q in fresh if q.start <= at and q.end >= slot.end]
            if quality != "OK" or len(expected) != 1 or len(available) != 1:
                return False
            # Providers can republish an equivalent quote with different
            # edges (for example a rolling interval after midnight). Only
            # its unique remaining-quarter coverage and rate authority
            # matter; never accept a changed price, currency or basis.
            original, actual = expected[0], available[0]
            if (original.effective_price_per_kwh, original.currency, original.basis) != (
                    actual.effective_price_per_kwh, actual.currency, actual.basis):
                return False
            # Opportunistic price thresholds depend on the future series.
            # A new horizon may change the selected strategy.
            if asset.get("opportunistic_kind", DEFAULT_OPPORTUNISTIC_KIND) != "off":
                def remaining_curve(rows):
                    return tuple((max(q.start, at), q.end, q.effective_price_per_kwh,
                                  q.currency, q.basis) for q in rows if q.end > at)
                if remaining_curve(fresh) != remaining_curve(prices):
                    return False
        return True

    def _power_adjustment_due(self):
        interval = self.runtime.configuration["controller"].get(
            "power_adjustment_interval_minutes", DEFAULT_POWER_ADJUSTMENT_INTERVAL_MINUTES,
        )
        # Wall time governs the quarter and physical receipts; elapsed
        # regulation time must not jump on NTP/timezone corrections.
        tick = monotonic()
        last = self._last_power_adjustment_tick
        if last is not None and tick-last < interval*60:
            return False
        self._last_power_adjustment_tick = tick
        return True

    def _active_grant_is_current(self, slot, at):
        """Revalidate an already admitted quarter; never authorize a new START."""
        if slot is None or not slot.start <= at < slot.end:
            return False
        uid = slot.charger_uid
        accepted = self._accepted.get(uid)
        session = self._sessions.get(uid)
        if (not accepted or accepted.get("_slot") != slot
                or not session or session.get("asset_id") != slot.asset_uid
                or session.get("manual_mode") is not None
                or uid in self._paused or uid in self._quarantine
                or not self._persistence_verified or self._stopped or self._admission_block_reason):
            return False
        if self.runtime.configuration["controller"].get("mode") not in (
            "Automatic", "Economy", "Solar", "Ready By",
        ):
            return False
        original = accepted.get("_configuration")
        if original is None:
            return False
        # A cadence edit is a runtime preference, not a new power grant.
        if not plan_authority_unchanged(original, self.runtime.configuration,
                                        allow_adjustment_cadence=True,
                                        continuing_charger_id=uid):
            return False
        return self._slot_tariff_is_current(slot, at, accepted.get("_prices", ()))

    async def regulate_active_plan(self):
        """Spend fresh verified residual capacity in already admitted quarters.

        The same native writer and physical budget requalify each adjustment.
        The original forecast and minimum reservations are never rewritten.
        No unplanned START, separate scheduler, or delayed safety intervention.
        """
        if (self._stopped or self._admission_block_reason or self._supervising or self._regulating
                or not self._accepted or not self._power_adjustment_due()):
            return
        slots = {
            uid: record["_slot"] for uid, record in self._accepted.items()
            if record.get("_slot") is not None
        }
        self._regulating = True
        try:
            # Release first, then recompute upward candidates using actual
            # current readback and every other active minimum reservation.
            for increasing in (False, True):
                for configured in self.runtime.configuration["chargers"]:
                    uid = configured["id"]
                    slot = slots.get(uid)
                    now = datetime.now(timezone.utc)
                    if (configured.get("kind") != "variable_current"
                            or slot is None or slot.current_a is None
                            or not self._active_grant_is_current(slot, now)):
                        continue
                    charger = self.effective_charger(configured)
                    previous = self._sessions[uid].get("target_current_a")
                    if previous is None or self._session_stop_reason(charger, now):
                        continue
                    session = self._sessions[uid]
                    finite = (session.get("requested_duration_minutes") is not None
                              or session.get("requested_budget_amount") is not None)
                    # Finite time/money goals can restore their planned
                    # setpoint, never spend capacity beyond their original
                    # quarter reservation or change the budget projection.
                    target = self._highest_safe_current(
                        charger, now, plan_slot=slot, reserve_minima=True,
                        ceiling=slot.current_a if finite else None,
                    )
                    if target is None or abs(target - previous) <= 1e-6:
                        continue
                    # Normal redistribution may release boost, not another
                    # goal's minimum. Protective supervision separately
                    # enforces actual safety even when minima cannot fit.
                    factor = charger["voltage_v"] * charger["phase_count"] / 1000
                    if target * factor + 1e-6 < min(previous * factor, slot.expected_power_kw):
                        continue
                    if (target > previous) != increasing:
                        continue
                    await self.execute(uid, "set_current", current_a=target,
                                       plan_slot=slot, active_regulation=True)
        finally:
            self._regulating = False

    def _quarter_order(self, chargers, slots):
        """Release previous reservations before increasing or starting another load."""
        def order(charger):
            uid = charger["id"]
            switch = self._switch(self.runtime.hass, charger.get("control_entity"))
            if switch is None or switch.state != "on":
                return 3
            session = self._sessions.get(uid)
            slot = slots.get(uid)
            if not session or uid not in self._accepted or slot is None or slot.asset_uid != session["asset_id"]:
                return 0
            current = session.get("target_current_a")
            if current is not None and slot.current_a is not None and slot.current_a < current - 1e-6:
                return 1
            return 2
        return sorted(chargers, key=order)

    async def advance_plan(self, quarter_start, *, continuation_only=False):
        """Apply one qualified quarter plan through the only existing executor.

        Native HA quarter callbacks can admit new STARTs. A source/minute
        reconciliation can only renew a still-owned adjacent active grant
        with fresh evidence, never start or adopt a session. Neither path
        replays an accepted command after boot.
        """
        mode = self.runtime.configuration["controller"]["mode"]
        if (self._stopped or self._admission_block_reason or not self._persistence_verified
                or mode not in ("Automatic", "Economy", "Solar", "Ready By")):
            return
        if self._last_advance == quarter_start:
            return
        if not continuation_only:
            self._last_advance = quarter_start
        assessment = self.runtime.assessment
        if assessment is None or assessment.plan.status != "proposed":
            return
        slots = {
            slot.charger_uid: slot for slot in assessment.plan.slots
            if slot.start == quarter_start and slot.end == quarter_start + timedelta(minutes=15)
        }
        self._grants = dict(slots)
        self._grant_configuration = deepcopy(self.runtime.configuration)
        self._grant_plan_revision = assessment.plan.revision
        self._grant_prices = tuple(self.runtime.price_slots)
        try:
            # Qualify already-running peers that need no reduction BEFORE any
            # native write can await a provider and trigger urgent peer protection.
            # Never pre-admit a new start, an over-ceiling peer or an invalid grant.
            continued = set()
            for configured in self.runtime.configuration["chargers"]:
                charger = self.effective_charger(configured)
                uid = charger["id"]
                slot = slots.get(uid)
                session = self._sessions.get(uid)
                prior = self._accepted.get(uid)
                switch = self._switch(self.runtime.hass, charger.get("control_entity"))
                now = datetime.now(timezone.utc)
                if (not charger_is_active(charger) or uid in self._paused or uid in self._quarantine
                        or uid in (self._start_pending | self._current_pending | self._stop_pending)
                        or not session or session.get("manual_mode") is not None or not prior
                        or (prior["end"] != quarter_start and
                            (continuation_only or prior["start"] != quarter_start))
                        or switch is None or switch.state != "on"
                        or slot is None or slot.asset_uid != session["asset_id"]
                        or not self._grant_is_current(slot, now)):
                    continue
                if continuation_only and (
                        prior.get("_configuration") is None
                        or not plan_authority_unchanged(
                            prior["_configuration"], self.runtime.configuration,
                            allow_adjustment_cadence=True, continuing_charger_id=uid,
                        )):
                    continue
                if charger["kind"] == "variable_current" and (slot.current_a is None
                        or session.get("target_current_a") is None
                        or session["target_current_a"] > slot.current_a+1e-6):
                    continue
                if self._accept_slot(charger, slot, assessment.plan.revision):
                    continued.add(uid)
            if continued and not await self.runtime.persist_control_state():
                self._persistence_verified = False
                for uid in continued:
                    await self.execute(uid, "stop", stop_decision="QUARTER_CHECKPOINT_NOT_PERSISTED")
                return
            # The same native quarter path can reduce a continuing session
            # to a newly qualified lower ceiling. Source-first reconciliation
            # must never reach new START or adoption of an unowned output.
            for configured in self._quarter_order(self.runtime.configuration["chargers"], slots):
                charger = self.effective_charger(configured)
                uid = charger["id"]
                if (not charger_is_active(charger)
                        or uid in self._paused):
                    continue
                if uid in continued:
                    continue
                slot = slots.get(uid)
                switch = self._switch(self.runtime.hass, charger.get("control_entity"))
                if switch is None:
                    continue
                if continuation_only:
                    prior = self._accepted.get(uid)
                    if (switch.state != "on" or not prior or prior["end"] != quarter_start
                            or uid not in self._sessions
                            or uid in (self._start_pending | self._current_pending | self._stop_pending)
                            or prior.get("_configuration") is None
                            or not plan_authority_unchanged(
                                prior["_configuration"], self.runtime.configuration,
                                allow_adjustment_cadence=True, continuing_charger_id=uid,
                            )):
                        continue
                if switch.state == "on":
                    if self._sessions.get(uid, {}).get("manual_mode") == mode:
                        continue  # finite manual timer owns this session, not a quarter plan
                    # Never adopt an unconfirmed session after restart.
                    session = self._sessions.get(uid)
                    if session is None or uid not in self._accepted:
                        await self.execute(uid, "stop", stop_decision="QUARTER_SESSION_UNOWNED")
                        continue
                    now = datetime.now(timezone.utc)
                    prior = self._accepted[uid]
                    decision = ("QUARTER_GRANT_NOT_ADJACENT" if
                                prior["end"] != quarter_start and prior["start"] != quarter_start else
                                "QUARTER_NO_RESERVATION" if slot is None else
                                "QUARTER_ASSET_CHANGED" if slot.asset_uid != session["asset_id"] else
                                "QUARTER_GRANT_INVALID" if not self._grant_is_current(slot, now) else
                                self._session_stop_reason(charger, now))
                    if decision:
                        await self.execute(uid, "stop", stop_decision=decision)
                        continue
                    if charger["kind"] == "variable_current":
                        target = slot.current_a
                        if target is None:
                            await self.execute(uid, "stop", stop_decision="QUARTER_CURRENT_NOT_QUALIFIED")
                            continue
                        previous = session.get("target_current_a", 0)
                        # A lower new-quarter grant is binding and cannot wait.
                        # Normal energy/SoC increases belong to the one
                        # regulation cycle AFTER all quarter admissions.
                        if target < previous - 1e-6:
                            outcome = await self.execute(
                                uid, "set_current", current_a=target, plan_slot=slot
                            )
                            if outcome["status"] != "confirmed":
                                continue
                    # Still-owned physical session and verified slot continuity.
                    if not self._accept_slot(charger, slot, assessment.plan.revision):
                        await self.execute(uid, "stop", stop_decision="QUARTER_ADMISSION_FAILED")
                        continue
                    if not await self.runtime.persist_control_state():
                        self._persistence_verified = False
                        await self.execute(uid, "stop", stop_decision="QUARTER_CHECKPOINT_NOT_PERSISTED")
                    continue
                if continuation_only or slot is None:
                    continue
                asset = next((a for a in self.runtime.configuration["assets"]
                              if a["id"] == slot.asset_uid), None)
                if asset is None:
                    continue
                deadline = datetime.fromisoformat(asset["ready_by"]) if (
                    asset.get("ready_by")
                ) else None
                if asset.get("ready_by_repeat", "none") != "none" and (deadline is not None or asset.get("ready_by_repeat") == "specific_days"):
                    deadline, reason = resolve_recurring_ready_by(
                        deadline, quarter_start, asset["ready_by_repeat"],
                        self.runtime.hass.config.time_zone,
                        asset.get("ready_by_weekdays"),
                    )
                    if deadline is None:
                        continue
                if self.intent_completed(asset, charger, deadline):
                    continue
                # A crash, unknown physical outcome or earlier unsafe STOP
                # leaves an unresolved intent. Never replay the requested kWh
                # or duration without explicit reconciliation.
                if asset["id"] in self._inflight:
                    continue
                result = await self.execute(
                    uid, "start", current_a=slot.current_a, plan_slot=slot,
                )
                if result["status"] == "confirmed":
                    if not self._accept_slot(charger, slot, assessment.plan.revision):
                        await self.execute(uid, "stop", stop_decision="QUARTER_ADMISSION_FAILED")
                        continue
                    if self._last_power_adjustment_tick is None:
                        self._last_power_adjustment_tick = monotonic()
                if not await self.runtime.persist_control_state():
                    self._persistence_verified = False
                    if result["status"] == "confirmed":
                        await self.execute(uid, "stop", stop_decision="QUARTER_CHECKPOINT_NOT_PERSISTED")
        finally:
            self._grants.clear()
            self._grant_configuration = None
            self._grant_plan_revision = None
            self._grant_prices = ()

    async def _reduce_current(self, charger, at):
        """Only confirmed smaller supported setpoints may avert a safety STOP."""
        session = self._sessions.get(charger["id"])
        if charger["kind"] != "variable_current" or not session:
            return False
        existing = session.get("target_current_a")
        if existing is None or not charger.get("current_step_a") or not charger.get("min_current_a"):
            return False
        grid = charger_operating_grid(charger)
        if grid is None:
            return False
        minimum, maximum, step, _ = grid
        # If the native origin changed, choose a lower point on the NEW grid.
        candidate = round(minimum + min(floor((maximum - minimum) / step + 1e-9),
                                       floor((existing - minimum - 1e-6) / step)) * step, 6)
        while candidate + 1e-9 >= minimum:
            problem, power = self._requested_current(charger, candidate, at)
            slot = self._accepted.get(charger["id"], {}).get("_slot")
            if problem is None and self._physical_budget(
                charger, at, power, candidate, plan_slot=slot
            ) is None:
                outcome = await self.execute(
                    charger["id"], "set_current", current_a=candidate
                )
                if outcome["status"] == "confirmed":
                    return True
                return False
            candidate = round(candidate - step, 6)
        return False

    def _active_safety(self, charger, at, *, candidate_slot=None):
        """One safety decision, shared by normal supervision and pending-command events."""
        if not getattr(self.runtime, "file_source_verified", True):
            return True, None, "FILE_SOURCE_NOT_APPLIED"
        cfg = self.runtime.configuration
        mode = cfg["controller"]["mode"]
        uid = charger["id"]
        limit_reason = None
        cable = self._connection(charger, at)
        power = number(self.runtime.hass, charger.get("power_entity"), "power", at)
        session_reason = self._session_stop_reason(charger, at)
        accepted = self._accepted.get(uid)
        # Only an already-qualified current native quarter may replace the
        # prior grant for this read-only continuity safety assessment.
        if candidate_slot is not None and self._grant_is_current(candidate_slot, at):
            accepted = {"end": candidate_slot.end, "_slot": candidate_slot,
                        "_prices": self._grant_prices}
        is_auto = mode in ("Automatic", "Solar", "Economy", "Ready By")
        # Reconciliation must admit a qualified current quarter before
        # supervising it. A missing/invalid grant still grants no grace.
        no_plan = is_auto and (
            accepted is None or accepted["end"] <= at
        )
        slot = accepted.get("_slot") if accepted else None
        if (is_auto and slot is not None and slot.start <= at < slot.end
                and not self._slot_tariff_is_current(slot, at, accepted.get("_prices", ()))):
            no_plan = True
        unowned = is_auto and accepted is None
        duration_without_connection = self._sessions.get(uid, {}).get("duration_without_connection", False)
        switch_only = self._sessions.get(uid, {}).get("switch_only", False)
        manual_mode = self._sessions.get(uid, {}).get("manual_mode")
        wrong_mode = mode == "Off" or (is_auto and (no_plan or unowned)
            and not (manual_mode == mode and (mode == "Automatic" or self._sessions.get(uid, {}).get("resident_override"))))
        if manual_mode is not None and manual_mode != mode:
            wrong_mode = True
        if mode == "Force Charge" and accepted is not None:
            wrong_mode = True
        # An existing explicit automation hold does not prohibit a separately
        # admitted resident session. A new STOP/Pause still uses the physical
        # preemption path; never bypass uncertainty or electrical protection.
        automation_hold = uid in self._paused and not self._sessions.get(uid, {}).get("resident_override")
        unsafe = (
            not self._persistence_verified or automation_hold or wrong_mode
            or ((not duration_without_connection or not self.duration_connection_allowed(cable))
                and (cable.quality != "ok" or cable.value is not True))
            or ((not switch_only and not duration_without_connection) and power.quality != "ok")
            or (power.quality == "ok" and power.value > charger["rated_power_kw"] * 1.10)
            or session_reason is not None
        )
        if unsafe and session_reason is None:
            session_reason = ("PERSISTENCE_UNVERIFIED" if not self._persistence_verified else
                              "USER_STOP_HOLD" if automation_hold else
                              "CURRENT_QUARTER_GRANT_MISSING_OR_INVALID" if no_plan and wrong_mode else
                              "CONTROL_MODE_CHANGED" if wrong_mode else
                              "CONNECTION_EVIDENCE_UNQUALIFIED" if cable.quality != "ok" or cable.value is not True else
                              "POWER_EVIDENCE_UNQUALIFIED" if power.quality != "ok" else
                              "RATED_POWER_EXCEEDED")
        if charger["kind"] == "variable_current":
            amps = number(self.runtime.hass,
                charger.get("current_readback_entity"), "current", at)
            session = self._sessions.get(uid)
            current = session.get("target_current_a") if session else None
            if current is None or charger.get("_current_capability_reason") or any(
                    charger.get(field) is None for field in ("phase_count", "voltage_v", "current_step_a")):
                unsafe = True
            else:
                # The provider's writable ceiling and the vehicle's actual
                # acceptance are independent. A second client may change the
                # ceiling while the vehicle still draws less (or zero).
                setting = number(self.runtime.hass,
                    charger.get("current_control_entity"), "current", at)
                target_kw = current * charger["voltage_v"] * charger["phase_count"] / 1000
                tolerance = max(0.25, charger.get("current_step_a", 1) / 2)
                if (setting.quality != "ok" or abs(setting.value-current) > tolerance
                        or power.quality != "ok" or power.value > target_kw * 1.10 + 0.01
                        or (charger.get("current_readback_entity")
                            and (amps.quality != "ok" or amps.value > current + tolerance))):
                    unsafe = True
            if unsafe and session_reason is None:
                session_reason = "ADJUSTABLE_CURRENT_EVIDENCE_UNQUALIFIED"
        if not unsafe:
            session = self._sessions.get(uid)
            kw = (charger["rated_power_kw"]
                  if charger["kind"] == "on_off" else
                  session["target_current_a"] * charger["voltage_v"]
                  * charger["phase_count"] / 1000)
            current = (charger.get("fixed_current_a")
                       if charger["kind"] == "on_off"
                       else session["target_current_a"])
            limit_reason = self._physical_budget(
                charger, at, kw, current,
                plan_slot=accepted.get("_slot") if accepted else None,
            )
            assigned = next((a for a in cfg["assets"] if a["id"] == charger.get("asset")), None)
            if assigned and assigned.get("max_charge_kw") is not None and kw > assigned["max_charge_kw"] + 1e-9:
                limit_reason = "ASSET_POWER_CAP_REQUIRES_MODULATION"
            if charger["kind"] == "variable_current":
                limit_reason = self._requested_current(charger, current, at)[0] or limit_reason
        return unsafe, limit_reason, session_reason

    def _capture_stop_context(self, uid, at, decision):
        """Last bounded diagnostic context, not an admission or persisted grant."""
        cfg = self.runtime.configuration
        peers = {}
        for raw in cfg["chargers"]:
            charger = self.effective_charger(raw)
            other = charger["id"]
            switch = self._switch(self.runtime.hass, charger.get("control_entity"))
            power = number(self.runtime.hass, charger.get("power_entity"), "power", at)
            accepted = self._accepted.get(other)
            peers[other] = {
                "switch": switch.state if switch else None,
                "power_kw": power.value, "power_quality": power.quality,
                "power_reason": power.reason,
                "power_observed_at": power.observed_at.isoformat() if power.observed_at else None,
                "target_current_a": self._sessions.get(other, {}).get("target_current_a"),
                "accepted_start": accepted["start"].isoformat() if accepted else None,
                "accepted_end": accepted["end"].isoformat() if accepted else None,
                "accepted_revision": accepted.get("revision") if accepted else None,
                "accepted_power_kw": accepted.get("power_kw") if accepted else None,
                "start_pending": other in self._start_pending,
                "current_pending": other in self._current_pending,
                "stop_pending": other in self._stop_pending,
            }
        self._stop_diagnostics[uid] = {
            "captured_at": at.isoformat(), "decision": decision,
            "max_group_power_kw": cfg["controller"].get("max_power_kw"), "peers": peers,
        }
        while len(self._stop_diagnostics) > 32:
            self._stop_diagnostics.pop(next(iter(self._stop_diagnostics)))

    async def _stop_active(self, charger, at, session_reason):
        cfg = self.runtime.configuration
        uid = charger["id"]
        is_auto = cfg["controller"]["mode"] in ("Automatic", "Solar", "Economy", "Ready By")
        completed_asset = None
        completed_intent = None
        if session_reason in (
            "REQUESTED_ENERGY_COMPLETE", "REQUESTED_DURATION_COMPLETE",
            "REQUESTED_BUDGET_COMPLETE", "SOC_TARGET_REACHED"
        ) and is_auto and not self._sessions.get(uid, {}).get("resident_override"):
            asset = next((a for a in cfg["assets"]
                          if a["id"] == charger.get("asset")), None)
            if asset is not None:
                completed_asset = asset["id"]
                occurrence = datetime.fromisoformat(
                    asset["ready_by"]
                ) if asset.get("ready_by") else None
                if asset.get("ready_by_repeat", "none") != "none" and (occurrence is not None or asset.get("ready_by_repeat") == "specific_days"):
                    occurrence, _ = resolve_recurring_ready_by(
                        occurrence, at, asset["ready_by_repeat"],
                        self.runtime.hass.config.time_zone,
                        asset.get("ready_by_weekdays"),
                    )
                if (asset.get("requested_kwh") is not None
                        or asset.get("requested_duration_minutes") is not None
                        or asset.get("requested_budget_amount") is not None
                        or (session_reason == "SOC_TARGET_REACHED"
                            and self._closes_soc_occurrence(asset, occurrence))):
                    completed_intent = self._intent_key(
                        asset, charger, occurrence
                    )
        completion = ((completed_asset, completed_intent, session_reason)
                      if completed_asset is not None and completed_intent is not None else None)
        normal_completion = session_reason in (
            "REQUESTED_ENERGY_COMPLETE", "REQUESTED_DURATION_COMPLETE",
            "REQUESTED_BUDGET_COMPLETE", "SOC_TARGET_REACHED",
            "SESSION_SAFETY_DEADLINE_REACHED",
        )
        resident = self._sessions.get(uid, {}).get("resident_override")
        outcome = await self.execute(uid, "manual_stop" if resident and not normal_completion else "stop", completion=completion,
                                     stop_decision=session_reason or "PROTECTIVE_LIMIT_OR_EVIDENCE")
        if outcome["status"] != "confirmed":
            _LOGGER.error("Protective charger STOP not physically confirmed: %s %s",
                          uid, outcome["reason"])

    def _pending_continuation_candidate(self, charger, at):
        """Only an adjacent already-owned grant may survive peer readback.

        Do not grant new authority here. The ordinary quarter admission
        still confirms and persists the candidate after the peer command.
        """
        uid = charger["id"]
        slot = self._grants.get(uid)
        prior = self._accepted.get(uid)
        session = self._sessions.get(uid)
        if (slot is None or not prior or not session
                or prior["end"] != slot.start or prior.get("_configuration") is None
                or slot.asset_uid != session.get("asset_id")
                or session.get("manual_mode") is not None
                or uid in (self._paused | self._quarantine | self._stop_requested)
                or not plan_authority_unchanged(
                    prior["_configuration"], self.runtime.configuration,
                    allow_adjustment_cadence=True, continuing_charger_id=uid,
                ) or not self._grant_is_current(slot, at)):
            return None
        if charger["kind"] == "variable_current" and (
                slot.current_a is None or session.get("target_current_a") is None
                or session["target_current_a"] > slot.current_a+1e-6):
            return None  # a required reduction must actually be confirmed
        return slot

    def schedule_pending_protection(self, create_task, source_entity=None):
        """Use existing source events to dispatch STOP while reconcile awaits a command.

        No extra periodic job or writer. Do not race a same-Charger native write.
        A peer safety violation cannot wait for a different Charger's readback.
        Normal supervision still owns modulations and confirmation.
        """
        pending = self._start_pending | self._current_pending | self._stop_pending
        if not pending or self._stopped or not self._lock.locked():
            return
        at = datetime.now(timezone.utc)
        cfg = self.runtime.configuration
        for configured in cfg["chargers"]:
            uid = configured["id"]
            if (uid in pending or not charger_is_active(configured)
                    or configured.get("kind") not in ("on_off", "variable_current")):
                continue
            # Ordinary readback from a different pending command is not a
            # reason to revoke a continuing quarter before its own admission.
            if source_entity is not None:
                asset = next((a for a in cfg["assets"] if a["id"] == configured.get("asset")), {})
                sources = {v for row in (cfg["controller"], configured, asset)
                           for k, v in row.items()
                           if k.endswith("_entity") and isinstance(v, str)}
                connected = configured.get("connected_entity")
                if connected:
                    origin = native_connection_origin(connected, self.runtime.hass.states.get(connected))
                    if origin:
                        sources.add(origin)
                if source_entity not in sources:
                    continue
            switch = self._switch(self.runtime.hass, configured.get("control_entity"))
            if switch is None:
                continue
            power = number(self.runtime.hass, configured.get("power_entity"), "power", at)
            contradictory = switch.state == "off" and power.quality == "ok" and power.value > stop_power_limit(configured)
            if switch.state != "on" and not contradictory:
                continue
            task = self._source_stop_tasks.get(uid)
            if task is not None and not task.done():
                continue
            charger = self.effective_charger(configured)
            candidate = self._pending_continuation_candidate(charger, at)
            unsafe, limit_reason, reason = self._active_safety(charger, at, candidate_slot=candidate)
            if contradictory or unsafe or limit_reason is not None:
                # Modulation cannot safely acquire the lock while another
                # command awaits readback. Fall back to the same guarded STOP.
                self._source_stop_tasks[uid] = create_task(self._stop_active(charger, at,
                    "SWITCH_OFF_WITH_MEASURED_DRAW" if contradictory else reason or limit_reason))

    async def supervise(self):
        """Reconcile physical truth; never treat stale/unknown as safe capacity.

        Automatic START is exclusively advance_plan at a real quarter boundary.
        This guard may reduce verified adjustable current or physically STOP;
        it never independently starts a charger.
        """
        if self._stopped or self._supervising:
            return
        self._supervising = True
        try:
            cfg = self.runtime.configuration
            at = datetime.now(timezone.utc)
            active = []
            for c in cfg["chargers"]:
                if (c.get("kind") not in ("on_off", "variable_current")
                        or not charger_is_active(c)):
                    continue
                state, reason = self._switch_evidence(self.runtime.hass, c.get("control_entity"))
                self._report_control_source(c, reason, at)
                self.observe_control_source(c, state, at=at)
                if c["id"] in self._control_gaps:
                    await self.reconcile_control_gaps()
                    self.runtime.refresh()
                    state = self._switch(self.runtime.hass, c.get("control_entity"))
                if state is None:
                    continue
                if state.state == "on":
                    active.append(c)
                elif c["id"] not in (self._start_pending | self._current_pending):
                    uid = c["id"]
                    row = self._interrupted_sessions.get(uid)
                    power = number(self.runtime.hass, c.get("power_entity"), "power", at)
                    contradictory = power.quality == "ok" and power.value > stop_power_limit(c)
                    # Native apps may stop an uncertain command, or report OFF
                    # while the physical output still draws. Reconcile even
                    # without a previous MultiCharge-owned session.
                    if not (contradictory or uid in self._quarantine
                            or row or uid in self._sessions
                            or self._orphaned_soc_asset(c, at) is not None):
                        continue
                    session = row["session"] if row else self._sessions.get(uid, {})
                    if (power.quality == "ok" or (c["kind"] == "on_off"
                            and (not c.get("power_entity")
                                 or session.get("duration_without_connection")))):
                        await self.execute(uid, "stop", stop_decision=(
                            "SWITCH_OFF_WITH_MEASURED_DRAW" if contradictory else "NATIVE_EXTERNAL_STOP_RECONCILIATION"))
            for configured in active:
                charger = self.effective_charger(configured)
                uid = charger["id"]
                # Native HA publishes the switch event before execute() has
                # adopted the command receipt. The same executor already
                # bounds that pending START and handles its readback timeout.
                # Do not queue a spurious STOP against a not-yet-adopted session.
                if uid in self._start_pending:
                    continue
                session = self._sessions.get(uid)
                # A resident adjustment is already checking fresh switch,
                # connection, source, configuration, limits and readback.
                # Do not compare its intermediate native ceiling to the old goal.
                if uid in self._current_pending and session and session.get("resident_override"):
                    continue
                progress_fields = ("budget_cost", "budget_quality", "budget_last_meter_value",
                                   "budget_last_meter_at")
                previous_progress = tuple(session.get(k) for k in progress_fields) if session else None
                unsafe, limit_reason, session_reason = self._active_safety(charger, at)
                if not unsafe and limit_reason is not None:
                    unsafe = not await self._reduce_current(charger, at)
                # Keep qualified budget increments durable across tariff-window
                # changes and abrupt restart. Do not write on unchanged samples.
                if (not unsafe and session is not None and self._sessions.get(uid) is session
                        and session.get("budget_cost") is not None
                        and previous_progress != tuple(session.get(k) for k in progress_fields)):
                    if not await self.runtime.persist_control_state():
                        self._persistence_verified = False
                        unsafe = True
                        session_reason = "SESSION_CHECKPOINT_NOT_PERSISTED"
                if unsafe:
                    await self._stop_active(charger, at, session_reason or limit_reason)
            # Transient Store failures are retried without restoring stale
            # commands or changing resident preferences. Existing minute/source
            # supervision provides the retry opportunity, not a new task.
            await self.runtime.retry_control_persistence()
        finally:
            self._supervising = False

    @property
    def _admission_block_reason(self):
        if not getattr(self.runtime, "file_source_verified", True):
            return "FILE_SOURCE_NOT_APPLIED"
        return "INTEGRATION_UNLOADING" if self._draining else None

    def begin_shutdown(self):
        """Revoke admission at the existing physical lifecycle boundary."""
        self._draining = True
        self._grants.clear()

    async def shutdown(self):
        """Revoke admission before verifying every owned output for unload."""
        self.begin_shutdown()
        stopped = False
        try:
            stopped = await self._stop_owned_for_shutdown()
            return stopped
        finally:
            if not stopped:
                self.cancel_shutdown()

    def cancel_shutdown(self):
        """A refused unload returns authority to the normal planner, never old grants."""
        self._draining = False

    async def _stop_owned_for_shutdown(self):
        for charger in self.runtime.configuration["chargers"]:
            if (charger.get("kind") not in ("on_off", "variable_current")
                    or not charger_is_active(charger)):
                continue
            state = self._switch(self.runtime.hass, charger.get("control_entity"))
            if state is None:
                _LOGGER.error("Cannot unload: charger state unknown for %s",
                              charger["id"])
                return False
            power = number(self.runtime.hass, charger.get("power_entity"),
                           "power", datetime.now(timezone.utc))
            uid = charger["id"]
            pending = (uid in self._sessions or uid in self._interrupted_sessions
                       or uid in self._accepted or uid in self._quarantine
                       or uid in (self._start_pending | self._current_pending | self._stop_pending)
                       or f"charger:{uid}" in self._inflight
                       or (charger.get("asset") is not None and charger["asset"] in self._inflight))
            if not pending and state.state == "off" and (
                    power.quality != "ok" or power.value <= stop_power_limit(charger)):
                # An idle output with no owned operation to reconcile need
                # not prove an unrelated meter to permit unload.
                continue
            outcome = await self.execute(charger["id"], "stop", stop_decision="INTEGRATION_UNLOAD")
            if outcome["status"] != "confirmed":
                _LOGGER.error("Unconfirmed STOP blocks unload for %s: %s",
                              charger["id"], outcome["reason"])
                return False
        if self.runtime._control_write_failed and not self._persistence_verified:
            # Physical STOP alone does not make an unacknowledged closure
            # durable. Retain the runtime for the existing Store recovery.
            _LOGGER.error("Cannot unload: charging control checkpoint not persisted")
            return False
        return True

    def _readback(self, charger, action, requested_at, *, bounded_switch=False,
                  allow_waiting=False):
        switch = self._switch(self.runtime.hass, charger["control_entity"])
        if switch is None or switch.state != ("on" if action == "start" else "off"):
            return None
        if action in ("stop", "pause"):
            checkpoint = self._interrupted_sessions.get(charger["id"], {})
            loss = self._control_gaps.get(charger["id"])
            if checkpoint.get("control_lost_at"):
                previous = datetime.fromisoformat(checkpoint["control_lost_at"])
                loss = max(loss, previous) if loss is not None else previous
            if loss is not None:
                # A pre-gap OFF or meter sample cannot confirm post-gap STOP.
                stamp = getattr(switch, "last_updated", None)
                if stamp is None or stamp < loss:
                    return None
                requested_at = max(requested_at, loss)
        power = number(self.runtime.hass, charger.get("power_entity"), "power",
                       datetime.now(timezone.utc))
        if charger["kind"] == "on_off" and (not charger.get("power_entity") or (
                bounded_switch and (power.quality != "ok" or (
                    action == "start" and power.value <= start_power_limit(charger))))):
            observed_at = getattr(switch, "last_updated", None)
            if observed_at is None or observed_at < requested_at:
                return None
            return Evidence(None, "ok", observed_at, "NATIVE_SWITCH_STATE")
        if power.quality != "ok" or power.observed_at is None:
            return None
        if power.observed_at < requested_at:
            return None
        if action == "start":
            if power.value > charger["rated_power_kw"] * 1.10:
                return None
            if power.value <= start_power_limit(charger):
                # Fresh ON plus independent low draw establishes permission,
                # not delivered energy, for a bounded live SoC objective.
                stamp = getattr(switch, "last_updated", None)
                provider = session_status(self.runtime.hass, charger.get("session_entity"),
                                          datetime.now(timezone.utc))
                if (not allow_waiting or stamp is None or stamp < requested_at
                        or power.value > stop_power_limit(charger)
                        or (charger.get("session_entity") and (
                            provider.quality != "ok" or provider.value in ("fault", "unavailable", "charging")))):
                    return None
                return Evidence(power.value, "ok", power.observed_at, "ENABLED_WAITING_FOR_VEHICLE")
        if action in ("stop", "pause") and power.value > stop_power_limit(charger):
            return None
        return power

    async def execute(self, charger_id, action, *, context=None,
                      request_id=None, readback_seconds=READBACK_SECONDS,
                      current_a=None, plan_slot=None, manual_request=None,
                      active_regulation=False, completion=None, stop_decision=None,
                      expected_configuration_revision=None, authorize=None):
        """Deduplicate caller-supplied identities before any physical side effect."""
        if action not in ("start", "stop", "set_current", "pause", "resume", "manual_start", "manual_stop", "manual_adjust", "auto"):
            raise ValueError("unsupported physical action")
        if request_id is not None and (
                not isinstance(request_id, str) or not 1 <= len(request_id) <= 128):
            raise ValueError("request ID must be 1..128 characters")
        # Internal quarter/safety/native entity commands have no retry identity.
        # Their outcome and durable physical receipts remain available.
        kwargs = dict(context=context, readback_seconds=readback_seconds,
                      current_a=current_a, plan_slot=plan_slot,
                      manual_request=deepcopy(manual_request),
                      active_regulation=active_regulation, completion=completion, stop_decision=stop_decision,
                      expected_configuration_revision=expected_configuration_revision, authorize=authorize)
        if request_id is None:
            return await self._execute_once(charger_id, action, uuid4().hex, **kwargs)
        identity = (charger_id, action, current_a, kwargs["manual_request"],
                    expected_configuration_revision, getattr(context, "user_id", None))
        scoped = request_id.startswith(REQUEST_EPOCH_PREFIX)
        if scoped:
            parts = request_id.split(":")
            if len(parts) != 3 or parts[1] != self.request_epoch or not parts[2]:
                raise ValueError("REQUEST_EPOCH_EXPIRED: refresh before a new explicit command")
        registry = self._epoch_requests if scoped else self._requests
        previous = registry.get(request_id)
        if previous is not None:
            original, finished = previous
            if original != identity:
                raise ValueError("request ID used for a different command")
            outcome = await asyncio.shield(finished)
            if outcome is None:
                raise ValueError("previous request interrupted; reconcile physical state")
            return dict(outcome)
        capacity = REQUEST_EPOCH_CAPACITY if scoped else LEGACY_REQUEST_CAPACITY
        if len(registry) >= capacity:
            raise ValueError("REQUEST_RETRY_CAPACITY: use a fresh runtime epoch or an explicit non-retry command")
        finished = asyncio.get_running_loop().create_future()
        registry[request_id] = (identity, finished)
        try:
            outcome = await self._execute_once(charger_id, action, request_id, **kwargs)
            finished.set_result(dict(outcome))
            return outcome
        finally:
            # Cancellation or an unexpected error must never replay the writer.
            if not finished.done():
                finished.set_result(None)
            # Rotate as one atomic volatile identity boundary. Never evict
            # individual receipts while their epoch could still admit retries.
            # Physical intent/recovery is owned by the existing durable Store.
            if (scoped and len(registry) >= capacity
                    and all(future.done() for _, future in registry.values())):
                self.request_epoch = uuid4().hex
                registry.clear()

    async def _prepare_stop_preemption(self, charger_id, request_id, stop_decision, context):
        """Revoke grants and dispatch urgent STOP before the ordinary command lock.

        Only the existing serialized command path confirms outcomes and
        persists a resident hold. This phase never adopts a new session.
        """
        if stop_decision is not None:
            try:
                self._capture_stop_context(charger_id, datetime.now(timezone.utc), stop_decision)
            except Exception:
                # An observational diagnostic must never delay or block STOP.
                _LOGGER.debug("Could not capture STOP context", exc_info=True)
        charger = next((c for c in self.runtime.configuration["chargers"]
                        if c["id"] == charger_id), None)
        if (charger is not None and charger_is_active(charger)
                and charger.get("kind") in ("on_off", "variable_current")):
            self._grants.pop(charger_id, None)
            pending = self._start_pending | self._current_pending | self._stop_pending
            if charger_id in (self._start_pending | self._current_pending):
                self._stop_requested.add(charger_id)
            elif charger_id not in pending and pending and self._lock.locked() and request_id not in self._urgent_stop_requests:
                switch = self._switch(self.runtime.hass, charger.get("control_entity"))
                power = number(self.runtime.hass, charger.get("power_entity"),
                               "power", datetime.now(timezone.utc))
                if switch is not None and (switch.state == "on" or (
                        power.quality == "ok" and power.value > stop_power_limit(charger))):
                    self._urgent_stop_requests.add(request_id)
                    # Dispatch only; the ordinary serialized path still
                    # owns independent confirmation and Pause persistence.
                    await self._protective_stop(charger, context)

    def _admit_current_change(self, charger, state, current_a, requested_kw, at,
                              *, plan_slot, active_regulation, resident_adjust):
        """Apply the existing owned-session and accepted-grant modulation gates."""
        charger_id = charger["id"]
        cfg = self.runtime.configuration
        if state.state != "on" or charger_id not in self._sessions:
            return None, "CURRENT_CHANGE_REQUIRES_OWNED_SESSION"
        if charger_id in self._quarantine:
            return None, "PREVIOUS_COMMAND_UNCONFIRMED"
        if self._session_stop_reason(charger, at) is not None:
            return None, "ACTIVE_SESSION_NOT_SAFE_FOR_MODULATION"
        mode = cfg["controller"]["mode"]
        previous_current = self._sessions[charger_id].get("target_current_a")
        if not resident_adjust and self._sessions[charger_id].get("resident_override") and (previous_current is None or current_a > previous_current + 1e-6):
            return None, "CURRENT_INCREASE_REQUIRES_ACCEPTED_SLOT"
        if resident_adjust:
            asset = next((a for a in cfg["assets"] if a["id"] == charger.get("asset")), None)
            if asset and asset.get("max_charge_kw") is not None and requested_kw > asset["max_charge_kw"] + 1e-9:
                return None, "ASSET_POWER_CAP_REQUIRES_MODULATION"
        if mode != "Force Charge" and not resident_adjust:
            if mode not in ("Automatic", "Solar", "Economy", "Ready By"):
                return None, "MODE_REQUIRES_PHYSICAL_STOP"
            granted = plan_slot if active_regulation else self._grants.get(charger_id)
            authorized = (self._active_grant_is_current(granted, at)
                          if active_regulation else self._grant_is_current(granted, at))
            if (previous_current is None
                    or (current_a > previous_current + 1e-6
                        and (not authorized or granted.current_a is None
                             or (not active_regulation
                                 and current_a > granted.current_a + 1e-6)))):
                return None, "CURRENT_INCREASE_REQUIRES_ACCEPTED_SLOT"
        cable = self._connection(charger, at)
        if cable.quality != "ok" or cable.value is not True:
            return None, "PHYSICAL_CONNECTION_UNVERIFIED"
        effective_slot = plan_slot or self._accepted.get(charger_id, {}).get("_slot")
        reason = self._physical_budget(charger, at, requested_kw, current_a,
                                       plan_slot=effective_slot,
                                       reserve_minima=active_regulation)
        if reason:
            return None, reason
        return effective_slot, None

    async def _execute_current_change(self, charger, state, current_a, requested_kw, at,
                                      *, context, request_id, plan_slot, active_regulation,
                                      resident_adjust, adjusted_session, adjust_configuration,
                                      readback_seconds, result):
        """Run one serialized modulation transaction with independent readback.

        Called only under the existing executor lock. The originating command
        still owns outcome publication; this phase owns current pending/cleanup.
        """
        charger_id = charger["id"]
        entity = charger["control_entity"]
        action = "set_current"
        effective_slot, issue = self._admit_current_change(
            charger, state, current_a, requested_kw, at, plan_slot=plan_slot,
            active_regulation=active_regulation, resident_adjust=resident_adjust,
        )
        if issue:
            return result("rejected", issue)
        readback_started = None

        def record_readback():
            nonlocal readback_started
            if readback_started is not None:
                self.runtime._record_performance("command_set_current_readback_wait", readback_started)
                readback_started = None

        self._current_pending.add(charger_id)
        try:
            self._publish(charger_id, request_id, action, "requested", "REQUESTED", at)
            try:
                await self._set_native_current(charger, current_a, context)
            except Exception as exc:
                await self._protective_stop(charger, context)
                return result("execution_unknown",
                              "NATIVE_CURRENT_SERVICE_EXCEPTION:" + type(exc).__name__,
                              service_sent=True)
            readback_started = perf_counter()
            deadline = asyncio.get_running_loop().time() + readback_seconds
            while True:
                now = datetime.now(timezone.utc)
                current_problem, kw = self._requested_current(self.effective_charger(charger), current_a, now)
                latest_switch = self._switch(self.runtime.hass, entity)
                latest_cable = self._connection(charger, now)
                issue = ("STOP_REQUESTED_DURING_CURRENT_CHANGE"
                         if charger_id in self._stop_requested else
                         "CONTROL_STATE_UNVERIFIED" if not self._persistence_verified else
                         "NATIVE_SWITCH_STATE_CHANGED_DURING_START" if resident_adjust and (latest_switch is None or latest_switch.state != "on") else
                         "PHYSICAL_CONNECTION_UNVERIFIED" if resident_adjust and (latest_cable.quality != "ok" or latest_cable.value is not True) else
                         "CONFIGURATION_CHANGED_DURING_START" if resident_adjust and not plan_authority_unchanged(adjust_configuration, self.runtime.configuration) else
                         self._session_stop_reason(charger, now) or
                         (self._session_stop_reason(charger, now, candidate=adjusted_session) if resident_adjust else None) or current_problem
                         or self._physical_budget(self.effective_charger(charger), now, kw, current_a,
                                                  plan_slot=effective_slot,
                                                  reserve_minima=active_regulation))
                if issue:
                    record_readback()
                    protective = await self._protective_stop(charger, context)
                    return result("execution_unknown", issue
                                  + (";PROTECTIVE_STOP_SENT" if protective
                                     else ";PROTECTIVE_STOP_UNCONFIRMED"), service_sent=True)
                if self._current_confirmed(charger, current_a, at):
                    record_readback()
                    confirmed_at = datetime.now(timezone.utc)
                    if effective_slot is not None and (
                            confirmed_at >= effective_slot.end
                            or not self._slot_tariff_is_current(
                                effective_slot, confirmed_at,
                                self._grant_prices if not active_regulation and plan_slot is not None
                                else self._accepted.get(charger_id, {}).get("_prices", ()),
                            )):
                        protective = await self._protective_stop(charger, context)
                        return result("execution_unknown", "GRANT_EXPIRED_OR_CHANGED_DURING_READBACK" + (";PROTECTIVE_STOP_SENT" if protective else ";PROTECTIVE_STOP_UNCONFIRMED"),
                                      service_sent=True)
                    if resident_adjust:
                        self._sessions[charger_id] = adjusted_session
                    self._sessions[charger_id]["target_current_a"] = current_a
                    if (not self._record_accepted_current(charger, current_a, confirmed_at)
                            or not await self.runtime.persist_control_state()):
                        self._persistence_verified = False
                        protective = await self._protective_stop(charger, context)
                        return result("execution_unknown",
                                      "CURRENT_HISTORY_NOT_PERSISTED" + (";PROTECTIVE_STOP_SENT" if protective else ";PROTECTIVE_STOP_UNCONFIRMED"),
                                      service_sent=True)
                    if charger_id in self._control_gaps:
                        protective = await self._protective_stop(charger, context)
                        return result("execution_unknown", "NATIVE_SWITCH_STATE_CHANGED_DURING_START"
                                      + (";PROTECTIVE_STOP_SENT" if protective else ";PROTECTIVE_STOP_UNCONFIRMED"),
                                      service_sent=True)
                    if resident_adjust:
                        # The checkpoint write yielded after physical readback. A
                        # concurrent STOP or changed physical evidence wins.
                        checked_at = datetime.now(timezone.utc)
                        latest_switch = self._switch(self.runtime.hass, entity)
                        unsafe, limit, issue = self._active_safety(self.effective_charger(charger), checked_at)
                        if not plan_authority_unchanged(adjust_configuration, self.runtime.configuration):
                            issue = "CONFIGURATION_CHANGED_DURING_START"
                        if latest_switch is None or latest_switch.state != "on":
                            issue = "NATIVE_SWITCH_STATE_CHANGED_DURING_START"
                        if unsafe or limit or issue or charger_id in self._stop_requested:
                            protective = await self._protective_stop(charger, context)
                            return result("execution_unknown", (issue or limit or "STOP_REQUESTED_DURING_CURRENT_CHANGE")
                                          + (";PROTECTIVE_STOP_SENT" if protective else ";PROTECTIVE_STOP_UNCONFIRMED"),
                                          service_sent=True)
                    out = result("confirmed", ("INDEPENDENT_CURRENT_READBACK" if charger.get("current_readback_entity")
                        else "NATIVE_SETPOINT_AND_POWER_READBACK"),
                        observed_at=datetime.now(timezone.utc),
                        measured_kw=number(self.runtime.hass,
                            charger.get("power_entity"), "power",
                            datetime.now(timezone.utc)).value, service_sent=True)
                    return out
                if asyncio.get_running_loop().time() >= deadline:
                    record_readback()
                    protective = await self._protective_stop(charger, context)
                    return result("execution_unknown", "CURRENT_READBACK_TIMEOUT" + (";PROTECTIVE_STOP_SENT" if protective else ";PROTECTIVE_STOP_UNCONFIRMED"),
                                  service_sent=True)
                await asyncio.sleep(0.25)
        except asyncio.CancelledError:
            record_readback()
            protective = await self._protective_stop(charger, context)
            result("execution_unknown", "CURRENT_COMMAND_CANCELLED"
                   + (";PROTECTIVE_STOP_SENT" if protective
                      else ";PROTECTIVE_STOP_UNCONFIRMED"), service_sent=True)
            raise
        finally:
            self._current_pending.discard(charger_id)
            self._stop_requested.discard(charger_id)

    def _resolve_command_current(self, charger, assets, at, action, current_a,
                                 plan_slot, resident_start, active_regulation):
        """Resolve the requested current under the existing command lock.

        Admission and grant checks remain with this executor. This method
        selects a current and validates it; it does not dispatch a command.
        """
        requested_kw = None
        if charger["kind"] == "variable_current":
            if resident_start:
                assigned = next((a for a in assets if a["id"] == charger.get("asset")), None)
                grid = charger_operating_grid(charger)
                ceiling = current_a
                if ceiling is not None and (not isfinite(ceiling) or ceiling <= 0):
                    return current_a, None, "NO_SAFE_ADJUSTABLE_CURRENT"
                if grid and assigned and assigned.get("max_charge_kw") is not None:
                    asset_ceiling = assigned["max_charge_kw"] / grid[3]
                    ceiling = min(ceiling, asset_ceiling) if ceiling is not None else asset_ceiling
                current_a = self._highest_safe_current(charger, at, ceiling=ceiling, resident=True)
                if current_a is None:
                    return current_a, None, "NO_SAFE_ADJUSTABLE_CURRENT"
            if current_a is None and action == "start" and plan_slot is None:
                current_a = self._highest_safe_current(charger, at)
                if current_a is None:
                    return current_a, None, "NO_SAFE_ADJUSTABLE_CURRENT"
            if plan_slot is not None:
                if ((not active_regulation and not self._grant_is_current(plan_slot, at))
                        or plan_slot.charger_uid != charger["id"]
                        or plan_slot.asset_uid != charger.get("asset")):
                    return current_a, None, "PLAN_SLOT_NOT_AUTHORIZED"
                if active_regulation:
                    if (type(current_a) not in (int, float)
                            or not isfinite(current_a) or plan_slot.current_a is None):
                        return current_a, None, "ACTIVE_REGULATION_INVALID_CURRENT"
                else:
                    current_a = plan_slot.current_a
                    # A boost is optional. If fresh shared capacity has
                    # shrunk, preserve the usable part of this quarter.
                    if plan_slot.planning_power_kw is not None:
                        current_a = self._highest_safe_current(
                            charger, at, ceiling=current_a, plan_slot=plan_slot,
                        )
                        if current_a is None:
                            return current_a, None, "NO_SAFE_ADJUSTABLE_CURRENT"
            problem, requested_kw = self._requested_current(charger, current_a, at)
            if problem:
                return current_a, None, problem
        elif action == "set_current" or (resident_start and current_a is not None):
            return current_a, None, "ON_OFF_CANNOT_MODULATE"
        return current_a, requested_kw, None

    async def _release_pause(self, charger, state, at, return_auto, result):
        """Release only the durable admission hold after verified idle."""
        charger_id = charger["id"]
        if charger_id not in self._paused:
            return result("rejected", "CHARGER_NOT_PAUSED")
        if charger_id in self._quarantine or charger_id in self._sessions:
            return result("rejected", "UNCONFIRMED_SESSION_CANNOT_RESUME")
        power = number(self.runtime.hass, charger.get("power_entity"),
                       "power", at)
        switch_only_idle = (return_auto and charger["kind"] == "on_off"
            and charger.get("asset") is None and power.quality != "ok"
            and charger_id not in self._interrupted_sessions)
        if (state.state != "off" or (charger.get("power_entity") and not switch_only_idle and (
                power.quality != "ok" or power.value > stop_power_limit(charger)))):
            return result("rejected", "PHYSICAL_STOP_NOT_VERIFIED")
        self._paused.remove(charger_id)
        if not await self.runtime.persist_control_state():
            self._paused.add(charger_id)
            self._persistence_verified = False
            return result("execution_unknown", "PAUSE_RELEASE_NOT_PERSISTED")
        # Resume only releases the admission hold; it NEVER energizes
        # hardware. A real future quarter plan or explicit manual
        # START must independently pass all physical gates.
        return result("confirmed", "PAUSE_RELEASED_NO_PHYSICAL_START",
                      observed_at=power.observed_at or getattr(state, "last_updated", None),
                      measured_kw=power.value if power.quality == "ok" else None)

    async def _checkpoint_confirmed_start(self, charger, observed, manual_request,
                                          command_at, baseline, plug_epoch, current_a):
        """Retain the original session only after independent START readback."""
        charger_id = charger["id"]
        reason = self._start_session(
            charger, observed, manual_request, command_at=command_at,
            baseline=baseline, plug_epoch=plug_epoch,
        )
        if reason is None and charger["kind"] == "variable_current":
            self._sessions[charger_id]["target_current_a"] = current_a
        if reason is None:
            native_switch = self._switch(self.runtime.hass, charger["control_entity"])
            changed = getattr(native_switch, "last_changed", None)
            self._sessions[charger_id]["switch_on_since"] = (
                changed.isoformat() if changed is not None else None)
            self._interrupted_sessions.pop(charger_id, None)
            # Preserve the independent automation hold.
            if not await self.runtime.persist_control_state():
                self._persistence_verified = False
                reason = "SESSION_CHECKPOINT_NOT_PERSISTED"
            elif charger_id in self._control_gaps or charger_id in self._stop_requested:
                reason = "NATIVE_SWITCH_STATE_CHANGED_DURING_START"
        return reason

    async def _execute_once(self, charger_id, action, request_id, *, context,
                            readback_seconds, current_a, plan_slot, manual_request,
                            active_regulation, completion, stop_decision,
                            expected_configuration_revision=None, authorize=None):
        """Perform one native action; success requires fresh independent readback."""
        started = perf_counter()
        readback_started = None

        def record_readback():
            nonlocal readback_started
            if readback_started is not None:
                self.runtime._record_performance("command_" + action + "_readback_wait", readback_started)
                readback_started = None

        resident_start = action == "manual_start"
        resident_adjust = action == "manual_adjust"
        adjusted_session = None
        resident_stop = action == "manual_stop"
        return_auto = action == "auto"
        if stop_decision is None:
            stop_decision = {"manual_stop": "RESIDENT_STOP", "pause": "PAUSE_REQUEST",
                             "auto": "RETURN_TO_AUTO", "stop": "STOP_REQUEST"}.get(action)
        if resident_start:
            action = "start"
            manual_request = {**(manual_request or {}), "_resident": True}
        elif resident_stop:
            action = "stop"
        if action in ("stop", "pause") and not self._stopped:
            if authorize is not None and await authorize() != expected_configuration_revision:
                raise ValueError("STALE_SETTINGS_REFRESH")
            await self._prepare_stop_preemption(charger_id, request_id, stop_decision, context)
        lock_started = perf_counter()
        async with self._lock:
            self.runtime._record_performance("command_lock_wait", lock_started)
            self._urgent_stop_requests.discard(request_id)
            # Time captured before awaiting the lock can be an expired
            # quarter by admission time. All evidence checks use actual now.
            at = datetime.now(timezone.utc)
            cfg = self.runtime.configuration
            charger = next((c for c in cfg["chargers"] if c["id"] == charger_id), None)
            recovered_session = None
            def result(status, reason, **extras):
                nonlocal recovered_session
                record_readback()
                if status == "confirmed" and action in ("stop", "pause") and charger_id in self._control_gaps:
                    self._interrupt_control_gap(charger_id, self._control_gaps.pop(charger_id))
                    recovered_session = None
                recorded = self._publish(charger_id, request_id, action, status,
                                         reason, at, recovered_session=recovered_session,
                                         completion=completion, stop_decision=stop_decision if action in ("stop", "pause") else None,
                                         ha_context_id=getattr(context, "id", None), **extras)
                self.runtime._record_performance("command_" + action + "_outcome", started)
                return recorded
            async def persist_confirmed_stop(outcome):
                release = return_auto and charger_id in self._paused
                if release:
                    self._paused.discard(charger_id)
                if not await self.runtime.persist_control_state():
                    self._persistence_verified = False
                    if release:
                        self._paused.add(charger_id)
                        return result("execution_unknown", "PAUSE_RELEASE_NOT_PERSISTED")
                elif release:
                    self.runtime.refresh()
                return outcome

            if authorize is not None:
                try:
                    admitted = await authorize()
                except RuntimeError:
                    return result("rejected", "NATIVE_RESIDENT_ACCESS_REVOKED")
                if admitted != expected_configuration_revision or cfg != self.runtime.configuration:
                    return result("rejected", "STALE_SETTINGS_REFRESH")
            if (expected_configuration_revision is not None
                    and expected_configuration_revision != configuration_revision(cfg)):
                return result("rejected", "STALE_SETTINGS_REFRESH")
            if active_regulation and (action != "set_current" or not self._regulating
                                      or not self._active_grant_is_current(plan_slot, at)):
                return result("rejected", "ACTIVE_REGULATION_NOT_AUTHORIZED")
            if charger is None:
                return result("rejected", "UNKNOWN_CHARGER")
            charger = self.effective_charger(charger)
            # Resolve the default only under the same lock as live admission.
            if resident_start and self._manual_goal(manual_request)[1] is None:
                default_kind = self._resident_default_kind(charger)
                if default_kind == "goal":
                    goal_reason = self._resident_start_reason(charger, at, {})
                    default_kind = self._resident_default_kind(charger, goal_reason)
                if default_kind == "duration":
                    # All ordinary duration admission and physical readback
                    # checks still run below; never grant an unsafe fallback.
                    manual_request = {"_resident": True, "duration_minutes": DEFAULT_MANUAL_DURATION_MINUTES}
            if self._stopped:
                return result("rejected", "INTEGRATION_UNLOADED")
            if self._admission_block_reason and action not in ("stop", "pause"):
                return result("rejected", self._admission_block_reason)
            if action != "stop" and not self._persistence_verified:
                return result("rejected", "CONTROL_STATE_UNVERIFIED")
            if charger.get("kind") not in ("on_off", "variable_current"):
                return result("rejected", "CHARGER_CONTROL_UNSUPPORTED")
            entity = charger.get("control_entity")
            if not entity or not entity.startswith("switch."):
                return result("rejected", "NATIVE_SWITCH_REQUIRED")
            activation_reason = charger_activation_reason(charger)
            if activation_reason:
                return result("rejected", activation_reason)
            state = self._switch(self.runtime.hass, entity)
            if state is None:
                if action in ("stop", "pause"):
                    lost = self._control_gaps.pop(charger_id, at)
                    changed = self._interrupt_control_gap(charger_id, lost)
                    if (resident_stop or action == "pause") and charger_id not in self._paused:
                        self._paused.add(charger_id)
                        changed = True
                    if changed and not await self.runtime.persist_control_state():
                        self._persistence_verified = False
                        return result("execution_unknown", "CONTROL_STATE_UNVERIFIED")
                    return result("execution_unknown", "NATIVE_SWITCH_UNAVAILABLE")
                return result("rejected", "NATIVE_SWITCH_UNAVAILABLE")
            if resident_adjust:
                if (state.state != "on" or charger_id in self._quarantine
                        or charger_id in self._interrupted_sessions):
                    return result("rejected", "CURRENT_CHANGE_REQUIRES_OWNED_SESSION")
                session_before_adjust = self._sessions.get(charger_id)
                adjusted_session, issue, completion_reason = self._stage_resident_adjustment(charger, at, manual_request)
                if issue:
                    return result("rejected", issue)
                if current_a is not None and charger["kind"] != "variable_current":
                    return result("rejected", "ON_OFF_CANNOT_MODULATE")
                if completion_reason:
                    # Normal session completion does not create an automation hold.
                    self._sessions[charger_id] = adjusted_session
                    action = "stop"
                    resident_stop = False
                    stop_decision = completion_reason
                elif current_a is not None and current_a != adjusted_session.get("target_current_a"):
                    # Reuse the native setpoint writer and its independent
                    # readback, publishing the amended intent only on success.
                    action = "set_current"
                    adjust_configuration = deepcopy(cfg)
                else:
                    adjust_configuration = deepcopy(cfg)
                    self._current_pending.add(charger_id)
                    try:
                        self._sessions[charger_id] = adjusted_session
                        if not await self.runtime.persist_control_state():
                            self._persistence_verified = False
                            self._sessions[charger_id] = session_before_adjust
                            protective = await self._protective_stop(charger, context)
                            return result("execution_unknown", "SESSION_CHECKPOINT_NOT_PERSISTED" +
                                          (";PROTECTIVE_STOP_SENT" if protective else ";PROTECTIVE_STOP_UNCONFIRMED"), service_sent=protective)
                        unsafe, limit, issue = self._active_safety(self.effective_charger(charger), datetime.now(timezone.utc))
                        latest_switch = self._switch(self.runtime.hass, entity)
                        if latest_switch is None or latest_switch.state != "on":
                            issue = "NATIVE_SWITCH_STATE_CHANGED_DURING_START"
                        if not plan_authority_unchanged(adjust_configuration, self.runtime.configuration):
                            issue = "CONFIGURATION_CHANGED_DURING_START"
                        if unsafe or limit or issue or charger_id in self._stop_requested:
                            protective = await self._protective_stop(charger, context)
                            return result("execution_unknown", (issue or limit or "STOP_REQUESTED_DURING_CURRENT_CHANGE") +
                                          (";PROTECTIVE_STOP_SENT" if protective else ";PROTECTIVE_STOP_UNCONFIRMED"), service_sent=protective)
                        return result("confirmed", "MANUAL_SESSION_ADJUSTED", observed_at=datetime.now(timezone.utc))
                    except asyncio.CancelledError:
                        protective = await self._protective_stop(charger, context)
                        result("execution_unknown", "CURRENT_COMMAND_CANCELLED", service_sent=protective)
                        raise
                    finally:
                        self._current_pending.discard(charger_id)
                        self._stop_requested.discard(charger_id)
            if return_auto:
                if charger_id in self._quarantine or charger_id in self._interrupted_sessions:
                    return result("rejected", "PREVIOUS_COMMAND_UNCONFIRMED")
                self._grants.pop(charger_id, None)
                if self._sessions.get(charger_id, {}).get("manual_mode") is not None:
                    action = "stop"
                elif charger_id in self._paused:
                    action = "resume"
                else:
                    return result("confirmed", "ALREADY_AUTOMATIC")
            if action in ("stop", "pause"):
                session = self._sessions.get(charger_id)
                if self._switch_epoch_changed(charger, session, state):
                    # A different client may have performed OFF/ON between
                    # observations. Preserve the original checkpoint but
                    # never attribute the intervening draw to that session.
                    self._interrupted_sessions[charger_id] = self._recovery_checkpoints()[charger_id]
                    self._sessions.pop(charger_id)
                    self._draw_samples.pop(charger_id, None)
                recovered_session = self._recovery_session_for_stop(charger, state, at)
            if action == "resume":
                return await self._release_pause(charger, state, at, return_auto, result)
            if (action == "pause" or resident_stop) and charger_id not in self._paused:
                self._paused.add(charger_id)
                if not await self.runtime.persist_control_state():
                    self._persistence_verified = False
                    if not resident_stop:
                        self._paused.discard(charger_id)
                        return result("rejected", "PAUSE_HOLD_NOT_PERSISTED")
                    # A persistence fault must not prevent an authorized physical STOP.
            if action in ("start", "set_current"):
                current_a, requested_kw, problem = self._resolve_command_current(
                    charger, cfg["assets"], at, action, current_a,
                    plan_slot, resident_start, active_regulation,
                )
                if problem:
                    return result("rejected", problem)
            if action == "set_current":
                return await self._execute_current_change(
                    charger, state, current_a, requested_kw, at,
                    context=context, request_id=request_id, plan_slot=plan_slot,
                    active_regulation=active_regulation, resident_adjust=resident_adjust,
                    adjusted_session=adjusted_session,
                    adjust_configuration=adjust_configuration if resident_adjust else None,
                    readback_seconds=readback_seconds, result=result,
                )
            try:
                if action == "start":
                    start_configuration = deepcopy(cfg)
                    if state.state != "off":
                        return result("rejected", "SWITCH_ALREADY_ON")
                    if charger_id in self._quarantine:
                        return result("rejected", "PREVIOUS_COMMAND_UNCONFIRMED")
                    if plan_slot is not None:
                        if (not self._grant_is_current(plan_slot, at)
                                or plan_slot.charger_uid != charger_id
                                or plan_slot.asset_uid != charger.get("asset")):
                            return result("rejected", "PLAN_SLOT_NOT_AUTHORIZED")
                    reason = self._admit_start(
                        charger, at, planned=plan_slot is not None,
                        target_current=current_a, manual_request=manual_request,
                        plan_slot=plan_slot,
                    )
                    if reason:
                        return result("rejected", reason)
                    self._stop_requested.discard(charger_id)
                    self._start_pending.add(charger_id)
                    # Both planned and manual START use the SAME durable
                    # checkpoint before touching the native provider. A crash
                    # before readback cannot be mistaken for an unused intent.
                    asset = next((row for row in cfg["assets"]
                                  if row["id"] == charger.get("asset")), None)
                    if asset is not None:
                        due = datetime.fromisoformat(asset["ready_by"]) if asset.get("ready_by") else None
                        if asset.get("ready_by_repeat", "none") != "none" and (
                                due is not None or asset.get("ready_by_repeat") == "specific_days"):
                            due, issue = resolve_recurring_ready_by(
                                due, at, asset["ready_by_repeat"], self.runtime.hass.config.time_zone,
                                asset.get("ready_by_weekdays"))
                            if due is None:
                                return result("rejected", issue)
                        hold_key = asset["id"]
                        hold_intent = self._intent_key(asset, charger, due)
                        if resident_start and self._manual_goal(manual_request)[1] is not None:
                            hold_intent = sha256(dumps({"asset": asset["id"], "charger": charger_id, "request": request_id}, sort_keys=True).encode()).hexdigest()
                    else:
                        hold_key = f"charger:{charger_id}"
                        hold_intent = sha256(dumps({
                            "charger": charger_id, "one_off": manual_request,
                        }, sort_keys=True).encode()).hexdigest()
                    if hold_key in self._inflight:
                        return result("rejected", "UNRESOLVED_PREVIOUS_CHARGE_INTENT")
                    goal_request = self._manual_goal(manual_request)[1]
                    duration = (goal_request or {}).get("duration_minutes") if goal_request is not None or asset is None else asset.get("requested_duration_minutes")
                    self._inflight[hold_key] = hold_intent
                    self._interrupted_sessions[charger_id] = {
                        "pending": True,
                        "sources": {key: charger.get(key) for key in self._RECOVERY_SOURCES},
                        "switch_on_since": None,
                        "session": {
                            "asset_id": asset["id"] if asset else None,
                            "intent_key": hold_intent if asset else None,
                            "started_at": at.isoformat(),
                            "duration_without_connection": charger["kind"] == "on_off" and duration is not None,
                            "resident_override": resident_start,
                            "requested_budget_currency": (goal_request or {}).get("currency") if goal_request is not None else (asset or {}).get("requested_budget_currency"),
                        },
                    }
                    if not await self.runtime.persist_control_state():
                        self._inflight.pop(hold_key, None)
                        self._interrupted_sessions.pop(charger_id, None)
                        self._persistence_verified = False
                        return result("rejected", "MANUAL_INTENT_NOT_PERSISTED" if plan_slot is None
                                      else "PLANNED_INTENT_NOT_PERSISTED")
                    # Store I/O yielded: recheck before even the native current
                    # service, not just before the subsequent switch START.
                    issue = self._pending_start_issue(
                        charger, datetime.now(timezone.utc), plan_slot, current_a,
                        manual_request, start_configuration,
                    )
                    if issue or charger_id in self._stop_requested:
                        self._inflight.pop(hold_key, None)
                        self._interrupted_sessions.pop(charger_id, None)
                        if not await self.runtime.persist_control_state():
                            self._persistence_verified = False
                        return result("rejected", issue or "STOP_REQUESTED_DURING_START")
                elif state.state == "off":
                    power = number(self.runtime.hass, charger.get("power_entity"),
                                   "power", at)
                    checkpoint = self._interrupted_sessions.get(charger_id)
                    since = (datetime.fromisoformat(checkpoint["session"]["started_at"])
                             if checkpoint else None)
                    if checkpoint and checkpoint.get("control_lost_at"):
                        since = max(since, datetime.fromisoformat(checkpoint["control_lost_at"]))
                    # An old idle sample cannot clear a later unknown command.
                    previous = self._outcomes.get(charger_id, {})
                    if (charger_id in self._quarantine
                            and previous.get("status") == "execution_unknown"):
                        last_request = datetime.fromisoformat(previous["requested_at"])
                        since = max(since, last_request) if since is not None else last_request
                    switch_at = getattr(state, "last_updated", None)
                    if (not charger.get("power_entity") and charger["kind"] == "on_off"
                            and (since is None or switch_at is not None and switch_at >= since)):
                        outcome = result("confirmed", "NATIVE_SWITCH_STATE",
                                         observed_at=switch_at)
                        return await persist_confirmed_stop(outcome)
                    if (power.quality == "ok" and power.value <= stop_power_limit(charger)
                            and (since is None or power.observed_at is not None and power.observed_at >= since)
                            and (not checkpoint or not checkpoint.get("control_lost_at")
                                 or switch_at is not None and switch_at >= since)):
                        outcome = result("confirmed", "ALREADY_PHYSICALLY_STOPPED",
                                         observed_at=power.observed_at,
                                         measured_kw=power.value)
                        return await persist_confirmed_stop(outcome)
                bounded_switch = charger["kind"] == "on_off" and (
                    (manual_request is not None and manual_request.get("duration_minutes") is not None)
                    or (action == "start" and any(a["id"] == charger.get("asset")
                        and a.get("requested_duration_minutes") is not None for a in cfg["assets"]))
                    or (resident_stop and charger.get("asset") is None)
                    or self._sessions.get(charger_id, {}).get("duration_without_connection", False)
                    or (action in ("stop", "pause")
                        and self._interrupted_sessions.get(charger_id, {}).get("sources", {}).get("control_entity") == entity
                        and self._interrupted_sessions.get(charger_id, {}).get("session", {}).get("duration_without_connection")))
                if action in ("stop", "pause"):
                    self._stop_pending.add(charger_id)
                self._publish(charger_id, request_id, action, "requested",
                              "REQUESTED", at)
                try:
                    if action == "start" and charger["kind"] == "variable_current":
                        await self._set_native_current(charger, current_a, context)
                    if action == "start":
                        command_at = datetime.now(timezone.utc)
                        issue = ("STOP_REQUESTED_DURING_START"
                                 if charger_id in self._stop_requested else
                                 self._pending_start_issue(
                                     charger, command_at, plan_slot, current_a, manual_request,
                                     start_configuration,
                                 ))
                        if issue:
                            self._inflight.pop(hold_key, None)
                            self._interrupted_sessions.pop(charger_id, None)
                            if not await self.runtime.persist_control_state():
                                self._persistence_verified = False
                            return result("rejected", issue)
                        baseline = number(self.runtime.hass, charger.get("energy_entity"),
                                          "energy", command_at)
                        identity = self.connection_confirmation(charger, command_at)
                        plug_epoch = identity["connected_at"] if identity else None
                    await self._native_service(
                        "switch", "turn_on" if action == "start" else "turn_off",
                        {"entity_id": entity}, context,
                    )
                except asyncio.CancelledError:
                    if action == "start":
                        await self._protective_stop(charger, context)
                    result("execution_unknown", "COMMAND_CANCELLED_DURING_SERVICE",
                           service_sent=True)
                    raise
                except Exception as exc:
                    _LOGGER.exception("Native charge %s service failed for %s",
                                      action, charger_id)
                    protective = (await self._protective_stop(charger, context)
                                  if action == "start" else False)
                    return result("execution_unknown",
                                  "NATIVE_SERVICE_EXCEPTION:" + type(exc).__name__
                                  + (";PROTECTIVE_STOP_SENT" if protective else ";PROTECTIVE_STOP_UNCONFIRMED"),
                                  service_sent=True)
                self._publish(charger_id, request_id, action,
                              "accepted_unconfirmed", "AWAITING_PHYSICAL_READBACK",
                              at, service_sent=True)
                readback_started = perf_counter()
                deadline = asyncio.get_running_loop().time() + readback_seconds
                while True:
                    if action == "start":
                        now = datetime.now(timezone.utc)
                        issue = ("STOP_REQUESTED_DURING_START"
                                 if charger_id in self._stop_requested else
                                 self._pending_start_issue(
                                     charger, now, plan_slot, current_a, manual_request,
                                     start_configuration, energized=True,
                                 ))
                        if issue is None and plug_epoch is not None:
                            identity = self.connection_confirmation(charger, now)
                            if identity is None or identity["connected_at"] != plug_epoch:
                                issue = "CURRENT_PLUG_CHANGED_DURING_START"
                        if issue is not None:
                            record_readback()
                            protective = await self._protective_stop(charger, context)
                            return result("execution_unknown", issue
                                          + (";PROTECTIVE_STOP_SENT" if protective
                                             else ";PROTECTIVE_STOP_UNCONFIRMED"), service_sent=True)
                    if self._stopped:
                        return result("execution_unknown", "INTEGRATION_UNLOADED_PENDING",
                                      service_sent=True)
                    allow_waiting = (action == "start" and self._manual_goal(manual_request)[1] is None
                        and any(a["id"] == charger.get("asset") and a.get("target_soc") is not None
                                and all(a.get(k) is None for k in ("requested_kwh",
                                    "requested_duration_minutes", "requested_budget_amount"))
                                for a in cfg["assets"]))
                    observed = self._readback(charger, action,
                                              command_at if action == "start" else at,
                                              bounded_switch=bounded_switch,
                                              allow_waiting=allow_waiting)
                    if (observed is not None and action == "start"
                            and charger["kind"] == "variable_current"
                            and not self._current_confirmed(charger, current_a, at)):
                        observed = None
                    if observed is not None:
                        record_readback()
                        if action == "start":
                            reason = await self._checkpoint_confirmed_start(
                                charger, observed, manual_request, command_at,
                                baseline, plug_epoch, current_a,
                            )
                            if reason is not None:
                                protective = await self._protective_stop(charger, context)
                                return result(
                                    "execution_unknown",
                                    reason + (";PROTECTIVE_STOP_SENT" if protective
                                              else ";PROTECTIVE_STOP_UNCONFIRMED"),
                                    service_sent=True
                                )
                        outcome = result("confirmed", (observed.reason if observed.reason in
                                          ("NATIVE_SWITCH_STATE", "ENABLED_WAITING_FOR_VEHICLE")
                                          else "INDEPENDENT_POWER_READBACK"),
                                      observed_at=observed.observed_at,
                                      measured_kw=observed.value,
                                      service_sent=True)
                        if action in ("stop", "pause"):
                            return await persist_confirmed_stop(outcome)
                        return outcome
                    remaining = deadline - asyncio.get_running_loop().time()
                    if remaining <= 0:
                        record_readback()
                        _LOGGER.error("Native charge %s not confirmed for %s",
                                      action, charger_id)
                        protective = (await self._protective_stop(charger, context)
                                      if action == "start" else False)
                        return result("execution_unknown",
                                      "PHYSICAL_READBACK_TIMEOUT"
                                      + (";PROTECTIVE_STOP_SENT" if protective else
                                         ";PROTECTIVE_STOP_UNCONFIRMED" if action == "start" else ""),
                                      service_sent=True)
                    try:
                        await asyncio.sleep(min(0.5, remaining))
                    except asyncio.CancelledError:
                        record_readback()
                        if action == "start":
                            await self._protective_stop(charger, context)
                        result("execution_unknown", "COMMAND_CANCELLED_AWAITING_READBACK",
                               service_sent=True)
                        raise
            finally:
                if action == "start":
                    self._start_pending.discard(charger_id)
                    self._stop_requested.discard(charger_id)
                elif action in ("stop", "pause"):
                    self._stop_pending.discard(charger_id)
