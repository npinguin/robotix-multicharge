"""Source-neutral HA planning runtime and the guarded one-writer command owner.

Planning alone never authorizes a physical command. Manual and quarter-slot
requests share the one guarded native executor with independent observations,
bounded history and explicit verified command outcomes.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from time import perf_counter, monotonic
from datetime import datetime, timedelta, timezone
from copy import deepcopy

from .const import (DOMAIN, DEFAULT_ASSET_PRIORITY, DEFAULT_CONTINUOUS_CHARGING,
                    DEFAULT_MAINTAIN_SOC_UNTIL_READY_BY,
                    DEFAULT_OPPORTUNISTIC_KIND, NOMINAL_PHASE_COUNT, NOMINAL_PHASE_VOLTAGE_V)
from .contracts import ChargeDemand, PowerEnvelope, PowerLimitSlot
from .configuration import (
    configuration_revision, PLAN_COLORS, forecast_tariff_source, charger_is_active,
    controller_from_configuration, charger_from_configuration, file_source_matches, has_finite_goal,
)
from .planner import compile_plan, minimum_planning_power, missing_current_conversion, resolve_asset_ready_by
from .source_evidence import (
    Evidence, binding, connection, intervals, number, session_status,
    live_power, live_price, soc_with_health, native_connection_origin,
    native_nordpool_selection,
)
from .execution import NativeSwitchExecutor
from .cost_archive import (
    hour_slices, merge_slices, read_archive, write_archive,
    pending_archive_snapshot, restore_pending_archive, archive_projection_matches,
)
from .history import (
    civil_cost_days, civil_period_costs, daily_costs, planned_costs, read_actual_history,
    period_cost_reconciliation,
    reconcile_power_bindings, reconcile_tariff_bindings, session_costs, read_recorder_samples,
)

_LOGGER = logging.getLogger(__name__)


def _evidence(value):
    """Public JSON-shaped observation, never an implicit successful reading."""
    if value is None:
        return {"value": None, "quality": "unknown", "reason": "NOT_OBSERVED",
                "observed_at": None}
    result = {"value": value.value, "quality": value.quality,
              "reason": value.reason,
              "observed_at": value.observed_at.isoformat() if value.observed_at else None}
    if value.last_value is not None:
        result["last_value"] = value.last_value
        result["last_value_at"] = value.last_value_at.isoformat() if value.last_value_at else None
    return result


def _soc_grid_requirement(asset, reading):
    """Independent remaining battery demand; command ownership is not a meter."""
    if (has_finite_goal(asset)
            or reading.quality != "ok" or asset.get("target_soc") is None):
        return None
    return _grid_requirement_from_soc(asset, reading.value)


def _grid_requirement_from_soc(asset, percentage):
    """Same quantity calculation for measured demand and explicitly advisory estimates."""
    if percentage >= asset["target_soc"]:
        return 0.0
    if asset.get("capacity_kwh") is None or asset.get("charge_efficiency") is None:
        return None
    return max(0.0, (asset["target_soc"] - percentage)
               * asset["capacity_kwh"] / 100 / asset["charge_efficiency"])


def _display_power(hass, entity, at, *, signed=False):
    """Retain a clearly labeled last report for UI only, not control."""
    reading = live_power(hass, entity, at, signed=signed)
    result = _evidence(reading)
    if reading.quality == "stale" and reading.observed_at:
        previous = live_power(hass, entity, reading.observed_at, signed=signed)
        if previous.quality == "ok":
            result["last_reported_value"] = previous.value
    return result


def display_only_power_sources(configuration):
    """Only unaliased meters outside the selected control role skip planning."""
    ctl = configuration["controller"]
    display_fields = ("solar_power_entity", "home_power_entity")
    solar_kind = ctl.get("solar_source_kind")
    # Keep legacy/implicit selection conservative. For explicit Solar
    # selection the unused native meter is strictly a display source.
    if solar_kind in ("none", "intervals", "direct_surplus"):
        display_fields += ("grid_power_entity",)
    if solar_kind in ("none", "intervals", "grid_export"):
        display_fields += ("solar_surplus_entity",)
    display = {ctl.get(field) for field in display_fields}
    other = {value for row in (ctl, *configuration["assets"], *configuration["chargers"])
             for key, value in row.items()
             if key.endswith("_entity") and isinstance(value, str)
             and not (row is ctl and key in display_fields)}
    return frozenset(value for value in display if value and value not in other)


class MultiChargeRuntime:
    def __init__(self, hass, configuration):
        self.hass = hass
        self.configuration = configuration
        self.assessment = None
        self._plan_binding = None
        self.forecast_assessment = None
        self.forecast_assumptions = {}
        self.forecast_excluded = {}
        self.goal_assessments = {}
        self.observations = {"chargers": {}, "assets": {}, "sources": {}}
        self.excluded = {}
        self.price_slots = ()
        self.planned_costs = {}
        self.session_costs = {}
        self.period_costs = {}
        self._daily_costs = {}
        self._cost_time_zone = None
        self._archive_checked_days = set()
        self._archive_partial = {}
        self._archive_pending = {}
        self._archive_unreadable = None
        self._closed_cost_days = set()
        self.statistics_namespace = None
        self.config_entry_created_at = None
        self._session_cost_identity = None
        self._cost_snapshot_at = None
        self.nordpool_prices = None
        self.executor = NativeSwitchExecutor(self)
        self._control_store = None
        self._control_read_failed = False
        self._control_restore_failed = False
        self._control_write_failed = False
        self._control_retry_at = 0.0
        self.power_bindings = reconcile_power_bindings(None, configuration, datetime.now(timezone.utc))
        self.energy_bindings = reconcile_power_bindings({}, configuration, datetime.now(timezone.utc), field="energy_entity")
        self.tariff_bindings = reconcile_tariff_bindings(None, configuration, datetime.now(timezone.utc))
        self._save_lock = asyncio.Lock()
        self._settings_action = None
        self._file_adoption = None  # Transient Config Entry handover rollback receipt.
        self.file_source_verified = True
        self._listeners = set()
        self._unsubscribers = []
        # Bounded, nonpersistent timings; diagnostic export only.
        self._performance = {}
        self._performance_started_at = datetime.now(timezone.utc)
        self._recorder_workload = {"queries": 0, "rows": 0, "max_rows": 0}
        self._recorder_inflight = {}
        self._recorder_completed = {}
        self._recorder_cache_identity = None
        self.active = True

    def reconcile_file_source(self, entry):
        """One volatile admission gate; existing runtime keeps recovery ownership."""
        self.file_source_verified = file_source_matches(
            self.configuration, entry.data.get("source"),
            self.hass.data.get(f"{DOMAIN}_file_source"),
            site_time_zone=self.hass.config.time_zone,
        )
        if not self.file_source_verified:
            self.executor._grants.clear()
        return self.file_source_verified

    def platform_setup_started(self, name):
        """Distinguish native platform dispatch/import wait from local build."""
        started = perf_counter()
        forwarded = getattr(self, "_platform_forward_started", None)
        if forwarded is not None:
            self._record_performance("setup_" + name + "_dispatch", forwarded)
        return started

    def _record_performance(self, operation, started):
        self._record_duration(operation, perf_counter() - started)

    def _record_duration(self, operation, elapsed_seconds):
        elapsed_ms = elapsed_seconds * 1000
        count, samples = self._performance.get(operation, (0, None))
        if samples is None:
            samples = deque(maxlen=256)
        samples.append(elapsed_ms)
        self._performance[operation] = (count + 1, samples)

    def performance_snapshot(self):
        result = {}
        for operation, (count, samples) in self._performance.items():
            ranked = sorted(samples)
            result[operation] = {
                "count": count, "sample_count": len(samples),
                "last_ms": round(samples[-1], 3),
                "p95_ms": round(ranked[(len(ranked) * 95 + 99) // 100 - 1], 3),
                "max_sample_ms": round(ranked[-1], 3),
            }
        return result

    async def _read_recorder_samples(self, first, end, entities):
        """Share exact Recorder reads; briefly reuse bounded completed history only.

        Current/recent evidence always uses Recorder. Cached rows are raw,
        read-only history, not charging authority or a financial ledger.
        """
        key = (first, end, tuple(sorted(set(entities))))
        historical = end <= datetime.now(timezone.utc) - timedelta(minutes=2)
        identity = self._current_session_cost_identity()
        if self._recorder_cache_identity != identity:
            self._recorder_completed.clear()
            self._recorder_cache_identity = identity
        now = monotonic()
        for cached_key, (expires, _) in list(self._recorder_completed.items()):
            if expires <= now:
                self._recorder_completed.pop(cached_key, None)
        if historical and key in self._recorder_completed:
            started = perf_counter()
            rows = self._recorder_completed[key][1]
            self._record_performance("recorder_completed_cache_hit", started)
            return rows
        # Do not reuse an older in-flight read for a different identity.
        flight_key = (identity, key)
        task = self._recorder_inflight.get(flight_key)
        if task is not None and not task.done():
            self._record_performance("recorder_inflight_cache_hit", perf_counter())
        if task is None or task.done():
            async def query():
                started = perf_counter()
                try:
                    rows = await read_recorder_samples(self.hass, *key)
                    if isinstance(rows, dict):
                        count = sum(len(value) for value in rows.values())
                        self._recorder_workload["queries"] += 1
                        self._recorder_workload["rows"] += count
                        self._recorder_workload["max_rows"] = max(self._recorder_workload["max_rows"], count)
                    if (historical and self.active and isinstance(rows, dict)
                            and identity == self._recorder_cache_identity
                            and identity == self._current_session_cost_identity()
                            and count <= 20000):
                        while len(self._recorder_completed) >= 4:
                            self._recorder_completed.pop(next(iter(self._recorder_completed)))
                        self._recorder_completed[key] = (monotonic()+60, rows)
                    return rows
                finally:
                    self._record_performance("recorder_query", started)

            task = self.hass.async_create_task(query())
            self._recorder_inflight[flight_key] = task

            def remove(finished):
                if self._recorder_inflight.get(flight_key) is finished:
                    self._recorder_inflight.pop(flight_key, None)
                if not finished.cancelled():
                    finished.exception()  # consume if all waiting readers cancelled

            task.add_done_callback(remove)
        # A browser leaving the page cannot cancel a shared finance read.
        return await asyncio.shield(task)

    async def read_history(self, configuration, start, end, **kwargs):
        """One instrumented native history projection; never a new ledger."""
        started = perf_counter()
        try:
            return await read_actual_history(self.hass, configuration, start, end,
                                             read_samples=self._read_recorder_samples,
                                             record_performance=self._record_performance,
                                             record_duration=self._record_duration, **kwargs)
        finally:
            self._record_performance("history_projection", started)

    def _current_session_cost_identity(self):
        """Identify coherent history and finance evidence across awaited reads."""
        return (
            self.projected_configuration_revision(),
            getattr(getattr(self.hass, "config", None), "time_zone", "UTC"),
            self.executor.active_session_history_identity(),
            self.executor.session_history_revision,
        )

    def _incomplete_finance_days(self, days):
        """Native partial archive slices are not complete civil-day evidence.

        Pending original writes can contain complete local evidence and are
        not automatically physical gaps. Only known missing slice sets or
        unresolved conflicts make the day's archive coverage incomplete.
        """
        return {day for day, pieces in self._archive_partial.items()
                if day in days and len(pieces) < len(hour_slices(*days[day]))}

    def _pending_day_matches(self, day, bounds):
        pending = self._archive_pending.get(day)
        return pending is not None and (pending["start"], pending["end"]) == bounds

    def _pending_archive_keys(self, days):
        return tuple(key for day, bounds in days.items()
                     if self._pending_day_matches(day, bounds)
                     for key in self._archive_pending[day]["projections"])

    def _archive_day_evidence(self, day, bounds, restored):
        """Reconcile original pending evidence before exposing native slices."""
        slices = hour_slices(*bounds)
        known = {key: row for key, row in restored.items() if key in slices}
        if self._pending_day_matches(day, bounds):
            for key, original in self._archive_pending[day]["projections"].items():
                if key not in slices:
                    continue
                if key in known and not archive_projection_matches(original, known[key]):
                    # Neither competing amount is qualified until reconciled.
                    known.pop(key)
                else:
                    known[key] = original
        return known

    def _retained_finance_day(self, day, bounds, today):
        """One lifecycle rule for background and on-demand civil-day evidence."""
        return (day == today or day in self._closed_cost_days
                or day in self._archive_partial or self._pending_day_matches(day, bounds))

    async def read_finance_period(self, first_day, last_day):
        """One bounded read projection using existing daily/native-statistic evidence.

        Do not run the physical planner or query full-range raw Recorder states.
        Missing archive slices stay missing, never written or revalued here.
        A single-day chart uses bounded exact hourly evidence, not prorated totals.
        """
        at = datetime.now(timezone.utc)
        zone = getattr(getattr(self.hass, "config", None), "time_zone", "UTC")
        days = civil_cost_days(at, zone, first_day, last_day)
        identity = self._current_session_cost_identity()
        cfg = deepcopy(self.configuration)
        bindings = deepcopy(self.power_bindings)
        receipts = self.executor.completed_sessions()
        today = next(reversed(civil_cost_days(at, zone)))
        same_zone = self._cost_time_zone == zone
        # The previous live snapshot can still be in memory just after
        # midnight. Only the closed/backfill lifecycle qualifies an old day.
        available = ({day: deepcopy(row) for day, row in self._daily_costs.items()
                      if day in days and self._retained_finance_day(day, days[day], today)}
                     if same_zone else {})
        # The daily projection is a snapshot, not a live meter. Never stretch
        # its observation boundary to the later browser request time or reuse
        # an earlier session/configuration identity as a current total.
        if today in available:
            cutoff = self._cost_snapshot_at
            if (self._session_cost_identity != identity or cutoff is None
                    or not days[today][0] <= cutoff <= days[today][1]):
                available.pop(today)
            else:
                days[today] = (days[today][0], cutoff)
        incomplete_days = self._incomplete_finance_days(days) if same_zone else set()
        # Observed and pending/partial original projections take precedence.
        # A checked but wholly unobserved day is not permanent negative
        # evidence: an explicit query may discover restored native statistics.
        # Reuse the same bounded calendar windows, without mutating the cache.
        missing = [
            day for day in days if day != today and (
                day not in available or (
                    not self._pending_day_matches(day, days[day])
                    and not (same_zone and day in self._archive_partial)
                    and available[day]["controller"]["site"]["observed_seconds"] <= 0
                )
            )
        ]
        single_archive = None
        single_archive_read = False
        while missing:
            # Consecutive date windows bound the native statistic time range
            # even when the missing dates are sparse.
            limit = datetime.fromisoformat(missing[0]).date() + timedelta(days=30)
            window = {day: days[day] for day in missing[:31]
                      if datetime.fromisoformat(day).date() <= limit}
            missing = [day for day in missing if day not in window]
            archived = await read_archive(self.hass, self.statistics_namespace, window,
                                          cfg, bindings, receipts,
                                          exact_keys=self._pending_archive_keys(window))
            if not self.active or identity != self._current_session_cost_identity():
                raise ValueError("financial snapshot changed; retry")
            if len(days) == 1:
                single_archive = archived
                single_archive_read = True
            if archived is None:
                continue
            for day, (a, b) in window.items():
                slices = hour_slices(a, b)
                pieces = self._archive_day_evidence(day, (a, b), archived)
                if pieces or self._pending_day_matches(day, (a, b)):
                    available[day] = merge_slices(pieces) if pieces else daily_costs(
                        {}, bindings, cfg, a, b, (), energy_bindings=self.energy_bindings)
                    if len(pieces) != len(slices):
                        incomplete_days.add(day)
                    else:
                        incomplete_days.discard(day)
        if not self.active or identity != self._current_session_cost_identity():
            raise ValueError("financial snapshot changed; retry")
        keys = list(days)
        periods = {"selected": keys}
        for day in keys:
            # Keep a bounded, readable daily/monthly breakdown using the
            # exact same per-owner aggregation as the selected total.
            label = day if len(keys) <= 45 else day[:7]
            periods.setdefault(label, []).append(day)
        totals = civil_period_costs(days, available, periods, incomplete_days=incomplete_days,
                                    entry_created_at=self.config_entry_created_at)
        hourly = None
        if len(keys) == 1:
            day = keys[0]
            first, last = days[day]
            hours = hour_slices(first, last)
            raw = {}
            recorder_loaded = "recorder" in getattr(self.hass.config, "components", ())
            if hours and day == today and day in available and recorder_loaded:
                # One explicit bounded raw-day query, sharing native indexes
                # across all hour bins. No extra minute/background work.
                _, quality, evidence = await self.read_history(
                    cfg, first, last, as_of=last, include_quarters=False,
                    financial_days=hours, session_receipts=receipts,
                    price_slots=tuple(self.price_slots), power_bindings=bindings,
                    energy_bindings=deepcopy(self.energy_bindings),
                    tariff_bindings=deepcopy(self.tariff_bindings),
                    active_sessions=self.executor.session_snapshot(),
                    tariff_entity=forecast_tariff_source(cfg["controller"]),
                )
                if quality == "FINANCIAL_DAY":
                    raw = evidence
            elif hours and day != today:
                if not single_archive_read and recorder_loaded:
                    window = {day: (first, last)}
                    single_archive = await read_archive(
                        self.hass, self.statistics_namespace, window, cfg, bindings, receipts,
                        exact_keys=self._pending_archive_keys(window))
                if same_zone and day in self._archive_partial:
                    # Backfill/readback already reconciled these pieces.
                    # In particular, a known conflicting slice is absent;
                    # neither its native readback nor pending original may
                    # be reintroduced by the hourly chart.
                    raw = dict(self._archive_partial[day])
                else:
                    raw = (self._archive_day_evidence(day, (first, last), single_archive)
                           if single_archive is not None else {})
            if not self.active or identity != self._current_session_cost_identity():
                raise ValueError("financial snapshot changed; retry")
            raw = {key: value for key, value in raw.items() if key in hours}
            if hours:
                hour_periods = {"selected": list(hours),
                                **{key: [key] for key in hours}}
                hour_totals = civil_period_costs(hours, raw, hour_periods)
                # A whole cumulative-meter increment may cross an hour edge.
                # It must never be split to make a chart add up. Compare the
                # actual scoped evidence, and disclose any differing coverage.
                fields = ("observed_energy_kwh", "observed_seconds", "covered_energy_kwh",
                          "covered_cost", "currency", "basis")
                matches = bool(raw) and all(
                    all(hour_totals.get(kind, {}).get(uid, {}).get("selected", {}).get(field)
                        == row["selected"].get(field) for field in fields)
                    for kind, owners in totals.items() for uid, row in owners.items())
                hourly = {
                    "finance_slices": [{"key": key, "start": a.isoformat(), "end": b.isoformat()}
                                       for key, (a, b) in hours.items()],
                    "period_costs": hour_totals,
                    "period_reconciliation": period_cost_reconciliation(hour_totals),
                    "matches_period": matches,
                }
        return {
            "finance_hourly": hourly,
            "finance_start": keys[0], "finance_end": keys[-1],
            "snapshot_at": at.isoformat(), "timezone": zone,
            "configuration_revision": identity[0],
            "period_costs": totals,
            "period_reconciliation": period_cost_reconciliation(totals),
            "finance_slices": [{"key": label, "start": dates[0], "end": dates[-1]}
                               for label, dates in periods.items() if label != "selected"],
        }

    def _reuse_idle_finance_snapshot(self, at, today, first, identity, active):
        """Keep an exact idle snapshot for at most five minutes.

        This is a read-only finance cadence, never a physical admission or
        observation cache. Fresh zero power and unchanged native source
        states are mandatory; any active/unknown/changed meter, new session,
        config revision or civil day returns to the ordinary minute read.
        """
        cutoff = self._cost_snapshot_at
        if (active or not self.configuration["chargers"] or cutoff is None
                or today not in self._daily_costs or identity != self._session_cost_identity
                or self._daily_costs[today]["controller"]["site"]["observed_seconds"] <= 0
                or not first <= cutoff <= at or at-cutoff >= timedelta(minutes=5)):
            return False
        for charger in self.configuration["chargers"]:
            for field, kind in (("power_entity", "power"), ("energy_entity", "energy")):
                entity = charger.get(field)
                if kind == "energy" and not entity:
                    continue
                reading = number(self.hass, entity, kind, at)
                state = self.hass.states.get(entity) if entity else None
                changed = getattr(state, "last_updated", None)
                if (reading.quality != "ok" or not isinstance(changed, datetime)
                        or changed.utcoffset() is None or changed > cutoff
                        or (kind == "power" and reading.value != 0)):
                    return False
        return True

    async def refresh_session_costs(self):
        """Shared session and civil-period projections, bounded Recorder work.

        Reuse the recent history read for current day evidence; backfill one
        older day in the same coalesced minute task, never a full-year query
        in the command or browser path. Missing purged data remains partial.
        """
        at = datetime.now(timezone.utc)
        cfg = self.configuration
        identity = self._current_session_cost_identity()
        receipts = self.executor.completed_sessions()
        active = self.executor.session_snapshot()
        zone = getattr(getattr(self.hass, "config", None), "time_zone", "UTC")
        if zone != self._cost_time_zone:
            # A civil date is not an interval identity. Recover projections
            # for the new local boundaries, preserving pending original UTC
            # writes and all native Recorder statistics.
            self._daily_costs.clear()
            self._archive_checked_days.clear()
            self._closed_cost_days.clear()
            self._archive_partial.clear()
            self._cost_time_zone = zone
        days = civil_cost_days(at, zone)
        today = next(reversed(days))
        self._daily_costs = {day: row for day, row in self._daily_costs.items()
                             if day in days and self._retained_finance_day(day, days[day], today)}
        self._archive_checked_days.intersection_update(days)
        self._closed_cost_days.intersection_update(days)
        self._archive_partial = {day: row for day, row in self._archive_partial.items() if day in days}
        # Pending writes retain their original UTC boundaries and survive
        # calendar-year rollover. Only native readback may retire them.
        common = dict(
            session_receipts=receipts, price_slots=self.price_slots,
            power_bindings=self.power_bindings, energy_bindings=self.energy_bindings,
            tariff_bindings=self.tariff_bindings, active_sessions=active,
            tariff_entity=forecast_tariff_source(cfg["controller"]),
        )
        if self._reuse_idle_finance_snapshot(at, today, days[today][0], identity, active):
            # Preserve the actual covered interval, including the end in
            # native/UI aggregates. Still advance older-day backfill below.
            days[today] = (days[today][0], self._cost_snapshot_at)
            self._record_performance("idle_finance_snapshot_reused", perf_counter())
        else:
            _, _, estimates, observed, metrics, daily = await self.read_history(
                cfg, at-timedelta(hours=48), at+timedelta(minutes=1),
                include_valuations=True, include_observed_sessions=True, include_quarters=False,
                financial_days={today: days[today]}, **common,
            )
            if not self.active or identity != self._current_session_cost_identity():
                return
            self._daily_costs.pop(today, None)
            self._daily_costs.update(daily)
            self._cost_snapshot_at = at if today in daily else None
            self.period_costs = civil_period_costs(days, self._daily_costs,
                incomplete_days=self._incomplete_finance_days(days),
                entry_created_at=self.config_entry_created_at)
            self.session_costs = session_costs(receipts, active, observed, estimates, metrics)
            self._session_cost_identity = identity
            self.notify()

        await self._recover_cost_archive(days, today, cfg, receipts, identity)
        if not self.active or identity != self._current_session_cost_identity():
            return
        await self._retry_cost_archive(days, cfg, receipts, identity)
        if not self.active or identity != self._current_session_cost_identity():
            return
        await self._backfill_cost_day(days, today, cfg, common, identity)
        # Archive write-ahead persistence can yield to a settings/session
        # change. Never republish an older identity after that boundary.
        if not self.active or identity != self._current_session_cost_identity():
            return
        self.period_costs = civil_period_costs(days, self._daily_costs,
            incomplete_days=self._incomplete_finance_days(days),
            entry_created_at=self.config_entry_created_at)
        self.notify()

    async def _recover_cost_archive(self, days, today, cfg, receipts, identity):
        """Recover one bounded window of existing native statistics."""
        # Recover native statistics in bounded month-sized windows; reconstruct
        # one absent raw civil day per cycle, never query a year of raw states.
        unchecked = [day for day in reversed(days)
                     if day != today and day not in self._archive_checked_days]
        if unchecked:
            limit = datetime.fromisoformat(unchecked[0]).date() - timedelta(days=30)
            window = {day: days[day] for day in unchecked[:31]
                      if datetime.fromisoformat(day).date() >= limit}
            archived = await read_archive(self.hass, self.statistics_namespace, window,
                                          cfg, self.power_bindings, receipts,
                                          exact_keys=self._pending_archive_keys(window))
            if not self.active or identity != self._current_session_cost_identity():
                return
            if archived is not None:
                self._archive_checked_days.update(window)
                for day, (a, b) in window.items():
                    keys = hour_slices(a, b)
                    pieces = self._archive_day_evidence(day, (a, b), archived)
                    if len(pieces) == len(keys):
                        self._archive_partial.pop(day, None)
                        self._daily_costs[day] = merge_slices(pieces)
                        if all(key in archived for key in keys):
                            self._closed_cost_days.add(day)
                        else:
                            self._closed_cost_days.discard(day)
                    elif pieces or self._pending_day_matches(day, (a, b)):
                        self._archive_partial[day] = pieces
                        self._closed_cost_days.discard(day)
                        # Keep missing/conflicting slices explicit, even when
                        # every pending amount currently conflicts.
                        self._daily_costs[day] = merge_slices(pieces) if pieces else daily_costs(
                            {}, self.power_bindings, cfg, a, b, (),
                            energy_bindings=self.energy_bindings)

    async def _backfill_cost_day(self, days, today, cfg, common, identity):
        """Reconstruct at most one older day from exact missing Recorder slices."""
        missing = next((day for day in reversed(days) if day != today
                        and day not in self._closed_cost_days
                        and day not in self._archive_pending
                        and day in self._archive_checked_days), None)
        if self._archive_unreadable is not None:
            missing = None  # retain malformed original evidence for repair, never overwrite it
        if missing:
            a, b = days[missing]
            slices = hour_slices(a, b)
            previous = self._archive_partial.get(missing, {})
            pending = {key: pair for key, pair in slices.items() if key not in previous}
            _, quality, older = await self.read_history(
                cfg, a, b, financial_days=pending, **common,
            )
            if not self.active or identity != self._current_session_cost_identity():
                return
            if quality not in ("RECORDER_UNAVAILABLE", "RECORDER_NOT_LOADED"):
                combined = {**older, **previous}
                self._daily_costs[missing] = merge_slices(combined)
                if len(combined) == len(slices):
                    self._archive_partial.pop(missing, None)
                else:
                    self._archive_partial[missing] = combined
                if quality == "FINANCIAL_DAY" and any(
                        row["controller"]["site"]["observed_seconds"] > 0 for row in older.values()):
                    # Write ahead only the unacknowledged slices in the existing
                    # HA Store. Recorder remains the durable history authority.
                    self._archive_pending[missing] = {
                        "start": a, "end": b, "projections": older,
                    }
                    if self.executor._persistence_verified and await self.persist_control_state():
                        try:
                            write_archive(self.hass, self.statistics_namespace, pending, older)
                        except (ImportError, RuntimeError, ValueError, OSError):
                            _LOGGER.exception("Native charging cost retention unavailable")
                else:
                    self._closed_cost_days.add(missing)

    async def _retry_cost_archive(self, days, cfg, receipts, identity):
        """One bounded readback/retry using the original, not revalued, evidence."""
        retry_day = next(iter(self._archive_pending), None)
        if retry_day is None:
            return
        # Rotate the existing queue before waiting; a persistent conflict or
        # failed read must not starve other original durable receipts.
        queued = self._archive_pending.pop(retry_day)
        self._archive_pending[retry_day] = queued
        bounds = (queued["start"], queued["end"])
        projections = queued["projections"]
        restored = await read_archive(
            self.hass, self.statistics_namespace, {retry_day: bounds},
            cfg, self.power_bindings, receipts, exact_keys=tuple(projections),
        )
        if not self.active or identity != self._current_session_cost_identity():
            return
        if restored is None:
            return
        missing = {key: row for key, row in projections.items() if key not in restored}
        conflicts = {key for key, row in projections.items() if key in restored
                     and not archive_projection_matches(row, restored[key])}
        remaining = {**missing, **{key: projections[key] for key in conflicts}}
        slices = hour_slices(*bounds)
        # A timezone edit may change civil-day geometry; original evidence
        # is still archived at its exact UTC slice boundaries. Conflicting
        # readback is neither acknowledgement nor a qualified cost total.
        if days.get(retry_day) == bounds:
            qualified = self._archive_day_evidence(retry_day, bounds, restored)
            known = dict(qualified)
            for key, (first, last) in slices.items():
                if key not in known:
                    known[key] = daily_costs({}, self.power_bindings, cfg, first, last, (),
                                             energy_bindings=self.energy_bindings)
            self._daily_costs[retry_day] = merge_slices(known)
            if len(qualified) == len(slices):
                self._archive_partial.pop(retry_day, None)
            else:
                self._archive_partial[retry_day] = qualified
            if len(restored) == len(slices) and not conflicts:
                self._closed_cost_days.add(retry_day)
            else:
                self._closed_cost_days.discard(retry_day)
        if not self.executor._persistence_verified:
            return
        if not missing and len(conflicts) == len(projections):
            # Rotation and diagnostics are in-memory only; a conflict-only
            # retry has no original data to retire and no Recorder write.
            return
        # A failed write or process restart must never trigger revaluation
        # from raw data that may already have been purged. A conflicting
        # valid native interval must not be overwritten automatically.
        self._archive_pending.pop(retry_day)
        if remaining:
            self._archive_pending[retry_day] = {**queued, "projections": remaining}
        if not await self.persist_control_state():
            # Do not retire any original receipt before Store acknowledges.
            self._archive_pending[retry_day] = queued
            return
        if missing:
            try:
                write_archive(self.hass, self.statistics_namespace, slices, missing)
            except (ImportError, RuntimeError, ValueError, OSError):
                _LOGGER.exception("Native charging cost retention retry failed")


    def native_surplus_power(self, at):
        """Compute strictly current, not forecast solar/export capacity.

        No PV generation reading alone establishes chargeable surplus. Live
        grid import/export can be interpreted only with a configured sign,
        while retained owned sessions are added back once, from real power
        readback and a confirmed internal physical session.
        """
        ctl = self.configuration["controller"]
        source_kind = ctl.get("solar_source_kind", "none")
        if source_kind not in ("grid_export", "direct_surplus"):
            return None, "NATIVE_SOLAR_NOT_SELECTED"
        if source_kind == "direct_surplus":
            source = live_power(
                self.hass, ctl.get("solar_surplus_entity"), at,
            )
            return (source.value, "OK") if source.quality == "ok" else (
                None, source.reason,
            )
        source = live_power(
            self.hass, ctl.get("grid_power_entity"), at, signed=True,
        )
        if source.quality != "ok":
            return None, source.reason
        exported = (
            -source.value if ctl.get("grid_power_direction") == "import_positive"
            else source.value
        )
        # Reconstruct the signed grid balance before owned charging. Clamp
        # only after adding back actual owned draw: existing grid import
        # reduces surplus, rather than disappearing from the budget.
        available = exported
        for charger in self.configuration["chargers"]:
            if (not charger_is_active(charger)):
                continue
            state = self.executor._switch(
                self.hass, charger.get("control_entity"),
            )
            if state is None:
                return None, "OWNED_CHARGER_SWITCH_UNKNOWN"
            if state.state != "on":
                continue
            session = self.executor.owned_session(charger["id"])
            if session is None:
                return None, "OWNED_CHARGER_SESSION_UNKNOWN"
            measured = live_power(
                self.hass, charger.get("power_entity"), at,
            )
            if measured.quality != "ok":
                return None, "OWNED_CHARGER_POWER_UNKNOWN"
            available += measured.value
        return round(max(0.0, available), 6), "OK"

    def defer_control_store_read(self, store):
        """Keep the original Store untouched until a transient read succeeds."""
        self._control_store = store
        self._control_read_failed = True
        self._control_retry_at = monotonic() + 60
        self.executor._persistence_verified = False

    def attach_control_store(self, store, snapshot):
        self._control_store = store
        self._control_read_failed = False
        self._control_restore_failed = False
        self._control_write_failed = False
        self._control_retry_at = 0.0
        # Stage all binding histories before adopting any recovered control evidence.
        # A malformed later section cannot leave a partially restored runtime.
        now = datetime.now(timezone.utc)
        saved = snapshot if isinstance(snapshot, dict) else {}
        try:
            power = reconcile_power_bindings(saved.get("power_bindings"), self.configuration, now)
            energy = reconcile_power_bindings(saved.get("energy_bindings", {}), self.configuration,
                                              now, field="energy_entity")
            tariffs = reconcile_tariff_bindings(saved.get("tariff_bindings"), self.configuration, now)
        except (ValueError, TypeError, KeyError, OverflowError):
            self._control_restore_failed = True
            _LOGGER.warning("Invalid stored binding history; no recovered bindings adopted")
        if not self._control_restore_failed:
            self.executor.restore_state(snapshot)
            self._control_restore_failed = not self.executor._persistence_verified
        if self._control_restore_failed:
            self.executor._persistence_verified = False
            self.power_bindings = reconcile_power_bindings({}, self.configuration, now)
            self.energy_bindings = reconcile_power_bindings({}, self.configuration, now, field="energy_entity")
            self.tariff_bindings = reconcile_tariff_bindings({}, self.configuration, now)
            _LOGGER.error("Original control Store retained; restore valid evidence and reload")
        else:
            self.power_bindings, self.energy_bindings, self.tariff_bindings = power, energy, tariffs
        if isinstance(snapshot, dict):
            pending = snapshot.get("pending_cost_archive", {})
            try:
                self._archive_pending = restore_pending_archive(pending)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                self._archive_unreadable = pending if pending is not None else []
                _LOGGER.error("Invalid pending native cost archive; original retry evidence retained")
        recorded = snapshot.get("settings_action") if isinstance(snapshot, dict) else None
        if (isinstance(recorded, dict)
                and isinstance(recorded.get("expected_revision"), str)
                and recorded.get("scope") in ("controller", "asset", "charger")
                and recorded.get("action") in ("save", "create", "delete", "yaml_save")
                and isinstance(recorded.get("requested_at"), str)):
            self._settings_action = dict(recorded)

    def settings_action_snapshot(self):
        if self._settings_action is None:
            return None
        recorded = dict(self._settings_action)
        observed_revision = configuration_revision(self.configuration)
        recorded["observed_revision"] = observed_revision
        if recorded.get("status") != "rejected":
            recorded["status"] = (
                "confirmed" if recorded["expected_revision"] == observed_revision
                else "accepted_unconfirmed"
            )
        return recorded

    def record_settings_action(self, scope, target_id, action, changes,
                               expected_revision, *, status="accepted_unconfirmed",
                               reason=None, publish=True):
        recorded = {
            "scope": scope, "target_id": target_id, "action": action,
            "fields": sorted(str(field) for field in changes),
            "expected_revision": expected_revision,
            "requested_at": datetime.now(timezone.utc).isoformat(),
            "status": status,
            "reason": reason,
        }
        if publish:
            self._settings_action = recorded
            self.notify()
        return recorded

    async def persist_control_state(self, *, settings_action=None):
        if self._control_store is None:
            return True  # isolated developer tests, never a production HA fallback
        started = perf_counter()
        try:
            async with self._save_lock:
                self._record_performance("control_store_lock_wait", started)
                # A STOP is still physically available after failed restore.
                # Neither that STOP nor an unrelated settings audit may
                # replace the only recoverable original control evidence.
                if self._control_restore_failed or self._control_read_failed:
                    return False
                write_started = perf_counter()
                await self._control_store.async_save({
                    **self.executor.export_state(),
                    "settings_action": (settings_action if settings_action is not None
                                        else self._settings_action),
                    "power_bindings": self.power_bindings,
                    "energy_bindings": self.energy_bindings,
                    "tariff_bindings": self.tariff_bindings,
                    "pending_cost_archive": (
                        self._archive_unreadable if self._archive_unreadable is not None
                        else pending_archive_snapshot(self._archive_pending)
                    ),
                })
                self._record_performance("control_store_write", write_started)
            return True
        except (OSError, ValueError, RuntimeError):
            self._control_write_failed = True
            self._control_retry_at = monotonic() + 60
            _LOGGER.exception("Failed to persist charging control evidence")
            return False
        finally:
            self._record_performance("control_store_persist", started)

    async def retry_control_persistence(self):
        """Retry a transient write, never replace an unreadable original Store."""
        executor = self.executor
        if (self._control_restore_failed or not (self._control_write_failed or self._control_read_failed)
                or executor._persistence_verified or executor._evidence_invalid
                or executor._draining or not self.active
                or monotonic() < self._control_retry_at):
            return False
        # Same physical-writer lock: no pending START/current or configuration
        # command may change evidence while this checkpoint is acknowledged.
        if executor._lock.locked():
            return False
        async with executor._lock:
            if (executor._draining or executor._sessions or executor._start_pending
                    or executor._current_pending or not self.active):
                return False
            if self._control_read_failed:
                try:
                    saved = await self._control_store.async_load()
                except (OSError, RuntimeError):
                    self._control_retry_at = monotonic() + 60
                    return False
                except ValueError:
                    saved = {"schema_major": -1}
                if not self.active or executor._draining:
                    return False
                # The deferred read was not corrupt evidence. Validation and
                # adoption remain synchronous and transactional.
                executor._persistence_verified = True
                self.attach_control_store(self._control_store, saved)
                if not executor._persistence_verified:
                    self.refresh()
                    return False
                # Recovered checkpoints must be reconciled through STOP, not
                # treated as live sessions. Do not admit until saved.
                executor._persistence_verified = False
            if not await self.persist_control_state():
                return False
            self._control_write_failed = False
            executor._persistence_verified = True
            self.refresh()
            _LOGGER.info("Charging control Store recovered; normal admission restored")
            return True

    def set_unsubscribe(self, unsubscribe):
        self._unsubscribers.append(unsubscribe)

    def subscribe(self, callback, *, configuration_only=False):
        """Use one notification owner; static preferences need only config changes."""
        listener = callback
        if configuration_only:
            previous = None

            def listener():
                nonlocal previous
                identity = self._notification_configuration_identity
                if identity != previous:
                    callback()
                    previous = identity

        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    def _invalidate_current_finance(self):
        """Discard current-session/day valuations, not proven closed-day evidence."""
        self.session_costs = {}
        self.period_costs = {}
        self._session_cost_identity = None
        self._cost_snapshot_at = None
        zone = getattr(getattr(self.hass, "config", None), "time_zone", "UTC")
        if self._cost_time_zone != zone:
            return
        days = civil_cost_days(datetime.now(timezone.utc), zone)
        today = next(reversed(days))
        closed = {day: row for day, row in self._daily_costs.items()
                  if day != today and day in days and day in self._closed_cost_days}
        if closed:
            # Missing today keeps month/year incomplete. Retain the priced
            # subtotal and actual historical coverage without repricing it.
            self.period_costs = civil_period_costs(
                days, closed, incomplete_days=self._incomplete_finance_days(days),
                entry_created_at=self.config_entry_created_at,
            )

    def notify(self):
        zone = getattr(getattr(self.hass, "config", None), "time_zone", "UTC")
        if ((self._session_cost_identity is not None
                and self._session_cost_identity != self._current_session_cost_identity())
                or (self.period_costs and self._cost_time_zone != zone)):
            self._invalidate_current_finance()
        # Native entity listeners share one projection during this synchronous dispatch.
        try:
            self._notification_capabilities = self.executor.capabilities() if self._listeners else None
            self._notification_live = self.live_state() if self._listeners else None
            self._notification_configuration_identity = (
                (self._notification_live["configuration_revision"], zone)
                if self._notification_live is not None else None
            )
            self._notification_sessions = None
            self._notification_charger_states = self.charger_states(self._notification_capabilities) if self._listeners else None
            for listener in tuple(self._listeners):
                listener()
        finally:
            self._notification_capabilities = None
            self._notification_live = None
            self._notification_charger_states = None
            self._notification_configuration_identity = None
            self._notification_sessions = None

    def projected_configuration_revision(self):
        """Reuse only the current synchronous native notification revision."""
        live = getattr(self, "_notification_live", None)
        return (live["configuration_revision"] if live is not None
                else configuration_revision(self.configuration))

    def projected_sessions(self, *, charger_id=None):
        """Share native read-only session projections only during notification."""
        if getattr(self, "_notification_live", None) is None:
            return self.executor.session_snapshot(charger_id=charger_id)
        if self._notification_sessions is None:
            self._notification_sessions = self.executor.session_snapshot()
        sessions = self._notification_sessions
        if charger_id is None:
            return sessions
        return {charger_id: sessions[charger_id]} if charger_id in sessions else {}

    def projected_capabilities(self):
        cached = getattr(self, "_notification_capabilities", None)
        if cached is not None:
            return cached
        started = perf_counter()
        try:
            return self.executor.capabilities()
        finally:
            self._record_performance("uncached_capability_projection", started)

    def stop(self):
        self.active = False
        for task in self._recorder_inflight.values():
            task.cancel()
        self._recorder_inflight.clear()
        self._recorder_completed.clear()
        self.executor.detach()
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self._unsubscribers.clear()
        self._listeners.clear()

    def qualified_tariff(self, at):
        """One native price reader for proposals and fresh physical admission."""
        setting = self.configuration["controller"]
        tariff_source = forecast_tariff_source(setting)
        tariff_coverage = {}
        tariff, tariff_quality = intervals(
            self.hass, tariff_source, "price", at, coverage_details=tariff_coverage,
        )
        # A scalar native current-price sensor may have no interval attributes.
        # Its separately fetched native schedule is not a fallback for explicit
        # invalid, unavailable or stale interval evidence.
        if tariff_quality == "INTERVAL_SEMANTICS_UNVERIFIED" and self.nordpool_prices:
            source, selected, cached, quality, fetched_at = self.nordpool_prices
            if source == tariff_source:
                current, selection_quality = native_nordpool_selection(self.hass, source)
                if current is None or current != selected:
                    tariff_quality = selection_quality if current is None and selection_quality else "NORDPOOL_SELECTION_CHANGED"
                elif not self.hass.services.has_service("nordpool", "get_prices_for_date"):
                    tariff_quality = "NORDPOOL_ACTION_UNAVAILABLE"
                elif not timedelta(0) <= datetime.now(timezone.utc) - fetched_at <= timedelta(minutes=45):
                    tariff_quality = "NORDPOOL_FORECAST_EXPIRED"
                elif quality != "OK":
                    tariff_quality = quality
                elif any(row.end > at for row in cached):
                    tariff, tariff_quality = cached, quality
                else:
                    tariff_quality = "NORDPOOL_FORECAST_EXPIRED"
        return tuple(tariff), tariff_quality, tariff_coverage

    def _display_power_observations(self, at):
        setting = self.configuration["controller"]
        return {
            "solar_power": _display_power(self.hass, setting.get("solar_power_entity"), at),
            "home_power": _display_power(self.hass, setting.get("home_power_entity"), at),
            "grid_power": _display_power(self.hass, setting.get("grid_power_entity"), at, signed=True),
            "surplus_power": _evidence(live_power(
                self.hass, setting.get("solar_surplus_entity"), at,
            )),
        }

    def refresh_display_power(self, at=None):
        """Refresh only independent display meters; no new plan or grant."""
        at = (at or datetime.now(timezone.utc)).astimezone(timezone.utc)
        started = perf_counter()
        self.observations["sources"].update(self._display_power_observations(at))
        # The independent display meters are read by get_plan and watched
        # directly by the frontend. No native owned entity projects them.
        # Full reconciliation still handles every aliased/control source.
        self._record_performance("display_refresh", started)

    def _observe_assets(self, assets, at, zone):
        """Read one qualified SoC and deadline occurrence per logical Asset."""
        # Observe every logical asset, including unassigned assets and explicit
        # kWh/duration intents. Do not reconstruct a second OEM/vehicle truth.
        deadlines = {}
        for asset in assets:
            try:
                due, reason = resolve_asset_ready_by(asset, at, zone)
            except (ValueError, TypeError, KeyError):
                due, reason = None, "DEADLINE_INVALID"
            # One occurrence per asset per refresh: the observation, demand
            # and completion accounting must agree, including DST failures.
            deadlines[asset["id"]] = (due, reason)
            self.observations["assets"][asset["id"]] = {
                "soc": soc_with_health(
                    self.hass, asset.get("soc_entity"),
                    asset.get("soc_stale_entity"), at,
                ),
                "next_ready_by": due.isoformat() if due is not None else None,
                "deadline_quality": reason,
            }
        return deadlines

    def _project_asset_power(self, cfg):
        """Project one qualified Charger observation onto its confirmed Asset."""
        # Asset power reuses the Charger observation. A selected Vehicle alone
        # never proves the identity of an actively charging battery.
        sessions = self.executor.session_snapshot()
        assigned_by_asset = {}
        for charger in cfg["chargers"]:
            assigned_by_asset.setdefault(charger.get("asset"), charger)
        for asset in cfg["assets"]:
            uid = asset["id"]
            assigned = assigned_by_asset.get(uid)
            readings = self.observations["assets"][uid]
            readings["power_charger_id"] = assigned["id"] if assigned else None
            power = Evidence(None, "unknown", None, "CHARGER_NOT_ASSIGNED")
            if assigned is not None:
                observed = self.observations["chargers"].get(assigned["id"], {})
                cable, source_power = observed.get("connected"), observed.get("power_kw")
                session = sessions.get(assigned["id"])
                if cable is None or cable.quality != "ok" or cable.value is not True:
                    power = Evidence(None, "unknown",
                                     cable.observed_at if cable else None,
                                     "CONNECTION_UNCONFIRMED")
                elif not session or session.get("asset_id") != uid:
                    power = Evidence(None, "unknown", None,
                                     "CHARGING_SESSION_UNCONFIRMED")
                elif source_power is None or source_power.quality != "ok":
                    power = Evidence(None, source_power.quality if source_power else "unknown",
                                     source_power.observed_at if source_power else None,
                                     source_power.reason if source_power else
                                     "POWER_SOURCE_UNAVAILABLE")
                else:
                    power = source_power
            readings["effective_power_kw"] = power

    def _observe_controller_sources(self, setting, at):
        """Observe the selected tariff, solar and site sources for this refresh."""
        tariff_source = forecast_tariff_source(setting)
        tariff, tariff_quality, tariff_coverage = self.qualified_tariff(at)
        solar_kind = setting.get(
            "solar_source_kind", "intervals" if setting.get("solar_entity") else "none",
        )
        solar, solar_quality = (), "SOLAR_NOT_SELECTED"
        if solar_kind == "intervals":
            solar, solar_quality = intervals(
                self.hass, setting.get("solar_entity"), "solar", at
            )
        elif solar_kind in ("grid_export", "direct_surplus"):
            instant, solar_quality = self.native_surplus_power(at)
            if instant is not None:
                # A live W/kW reading cannot be tomorrow's solar forecast.
                # Only permit the immediately starting quarter; a new
                # quarter requires another fresh independent measurement.
                begin = datetime.fromtimestamp(
                    ((int(at.timestamp()) + 899) // 900) * 900,
                    timezone.utc,
                )
                if begin - at <= timedelta(minutes=2):
                    solar = (PowerLimitSlot(
                        begin, begin + timedelta(minutes=15), instant,
                    ),)
                else:
                    solar_quality = "LIVE_MEASUREMENT_NO_FUTURE_FORECAST"
        self.price_slots = tuple(tariff)
        current = [row for row in tariff if row.start <= at < row.end]
        current_price = (
            {"quality": "ok", "value": current[0].effective_price_per_kwh,
             "currency": current[0].currency, "basis": current[0].basis}
            if tariff_quality == "OK" and len(current) == 1 else
            {"quality": "unknown", "value": None, "currency": None}
        )
        external_binding = None
        binding_quality = "NOT_CONFIGURED"
        # Never ignore the pre-existing site_power_entity configuration:
        # it must meet the same versioned binding envelope semantics.
        capacity_source = setting.get("binding_entity") or setting.get(
            "site_power_entity"
        )
        applied_envelope = None
        if capacity_source:
            external_binding, binding_quality = binding(
                self.hass, capacity_source, at,
                controller_id=setting["id"],
                configuration_revision=configuration_revision(self.configuration),
            )
            applied_envelope = external_binding
            if external_binding is None:
                # A selected but missing/invalid capacity supervisor is
                # restrictive, NEVER equivalent to no optional supervisor.
                external_binding = PowerEnvelope(
                    "unavailable", "no-grant", at, at + timedelta(hours=48),
                    "binding", (),
                )
                self.excluded["controller"] = "BINDING_CAPACITY_UNAVAILABLE"
        native_price, native_currency = live_price(
            self.hass, setting.get("current_price_entity"), at,
        )
        native_export_price, export_currency = live_price(
            self.hass, setting.get("export_price_entity"), at,
        )
        export_tariffs, export_tariff_quality = (), "NOT_SELECTED"
        if setting.get("export_price_entity") and setting["mode"] in ("Automatic", "Solar"):
            export_tariffs, export_tariff_quality = intervals(
                self.hass, setting["export_price_entity"], "price", at,
            )
            if export_tariff_quality != "OK":
                export_tariffs = ()
        # A separately selected import-price entity owns the current reading.
        # Forecast data must not impersonate it, including when it is unavailable.
        live_source = setting.get("current_price_entity")
        separate_live_source = live_source and live_source != tariff_source
        if separate_live_source or (
                current_price["quality"] != "ok" and native_price.quality == "ok"):
            current_price = {
                "quality": native_price.quality, "value": native_price.value,
                "currency": native_currency, "basis": "current_only",
            }
            if native_price.quality != "ok":
                current_price["reason"] = native_price.reason
        self.observations["sources"] = {
            "tariff_quality": tariff_quality, "solar_quality": solar_quality,
            "tariff_source": tariff_source,
            "tariff_basis": tariff[0].basis if tariff else None,
            "tariff_coverage_until": tariff[-1].end.isoformat() if tariff else None,
            "tariff_slot_count": len(tariff),
            "tariff_tomorrow_quality": tariff_coverage.get("tomorrow_quality"),
            "export_tariff_quality": export_tariff_quality,
            "export_tariff_slot_count": len(export_tariffs),
            "binding_quality": binding_quality,
            "current_price": current_price,
            **self._display_power_observations(at),
            "available_solar_kw": (
                {"quality": solar_quality, "value": instant
                 if solar_kind in ("grid_export", "direct_surplus") else None}
                if solar_kind in ("grid_export", "direct_surplus")
                else {"quality": solar_quality, "value": None}
            ),
            "current_export_price": {
                **_evidence(native_export_price), "currency": export_currency,
                "basis": "current_only",
            },
        }
        return tariff, solar, export_tariffs, external_binding, applied_envelope

    def _project_goal_assessments(self, cfg, assets, chargers, demands, indicative_demands, at, setting):
        """Publish goal outcomes from the same real/indicative planner results."""
        # Project the SAME planner result, before any chart-range filtering.
        # The forecast visibility preference is presentation, not goal truth.
        self.goal_assessments = {}
        requests = {d.charger_uid: d for d in (*demands, *indicative_demands)}
        # Index only this refresh's future slots. Keep conditional and actual
        # proposals separate, including their gaps and original charger IDs.
        future_by_kind = {}
        for conditional, assessment in ((False, self.assessment), (True, self.forecast_assessment)):
            by_charger = {}
            if assessment is not None:
                for slot in assessment.plan.slots:
                    if slot.end > at:
                        by_charger.setdefault(slot.charger_uid, []).append(slot)
            future_by_kind[conditional] = by_charger
        for row in cfg["chargers"]:
            uid = row["id"]
            asset = assets.get(row.get("asset"))
            if asset is None:
                continue
            request = requests.get(uid)
            conditional = uid in self.forecast_assumptions
            assessment = self.forecast_assessment if conditional else self.assessment
            reason = (
                assessment.reasons.get(uid) if assessment else None
            ) or self.forecast_excluded.get(uid) or self.excluded.get(uid) or "INVALID_PLANNING_INPUT"
            due = request.ready_by if request else None
            proposed = assessment.proposed_kwh.get(uid) if assessment else None
            shortfall = assessment.shortfall_kwh.get(uid) if assessment else None
            coverage = assessment.coverage.get(uid) if assessment else None
            status = "cannot_assess"
            recovery = bool(assessment and
                "deadline_recovery" in assessment.strategy.get(uid, "").split(","))
            soc = self.observations["assets"][asset["id"]]["soc"]
            measured_target_met = (
                not has_finite_goal(asset) and asset.get("target_soc") is not None
                and soc.quality == "ok" and soc.value >= asset["target_soc"]
            )
            if measured_target_met:
                status, reason = "target_met", "TARGET_MET"
                proposed, shortfall = 0.0, 0.0
            elif reason == "TARGET_MET":
                status = "target_met"
            elif conditional and not self.forecast_assumptions[uid]["power_capability_verified"]:
                # A conservative minimum-power preview is useful for orientation,
                # but assumed electrical conversion cannot qualify the deadline.
                status, reason = "cannot_assess", self.excluded.get(uid, "VARIABLE_CURRENT_CAPABILITY_UNVERIFIED")
                if reason not in ("ELECTRICAL_WIRING_UNVERIFIED", "VARIABLE_CURRENT_CAPABILITY_UNVERIFIED",
                                  "CURRENT_CONTROL_UNAVAILABLE", "NATIVE_CURRENT_UNIT_UNSUPPORTED",
                                  "NATIVE_CURRENT_CAPABILITY_UNVERIFIED", "CURRENT_RANGE_UNVERIFIED"):
                    reason = "VARIABLE_CURRENT_CAPABILITY_UNVERIFIED"
                shortfall = None
            elif reason == "PROPOSED" and coverage == "COMPLETE":
                status = "achievable" if due is not None and setting["mode"] != "Force Charge" and not recovery else "planned"
            elif (due is not None and due <= at + timedelta(hours=48)
                    and setting["mode"] != "Force Charge"
                    and reason in ("DEADLINE_PASSED", "INSUFFICIENT_CAPACITY_OR_TIME",
                                   "PRICE_LIMIT_BLOCKED", "CHARGING_WINDOW_LIMITED")):
                status = "shortfall"
            future = future_by_kind[conditional].get(uid, ()) if not measured_target_met else ()
            minimum_power = minimum_planning_power(chargers[uid])
            conversion_missing = missing_current_conversion(chargers[uid])
            # Adjacent quarters form one display window; retain all gaps.
            # The same planner slots remain authoritative for actual power.
            windows = []
            for slot in sorted(future, key=lambda item: item.start):
                if windows and windows[-1]["end"] == slot.start.isoformat():
                    windows[-1]["end"] = slot.end.isoformat()
                else:
                    windows.append({"start": slot.start.isoformat(), "end": slot.end.isoformat()})
            self.goal_assessments[uid] = {
                "timeline_start": at.isoformat(),
                "timeline_end": (at + timedelta(hours=48)).isoformat(),
                "timeline_windows": windows,
                "next_charge_at": min(slot.start for slot in future).isoformat() if future else None,
                "planned_finish_at": max(slot.end for slot in future).isoformat() if future else None,
                "asset_id": asset["id"], "status": status, "reason": reason,
                "conditional": conditional, "deadline": (
                    due.isoformat() if due else self.observations["assets"][asset["id"]]["next_ready_by"]
                ),
                "required_grid_kwh": (0.0 if measured_target_met else
                    request.remaining_grid_kwh if request else
                    _soc_grid_requirement(asset, soc)),
                "planned_grid_kwh": proposed, "shortfall_grid_kwh": shortfall,
                "coverage": coverage,
                "planning_mode": setting["mode"],
                "planning_strategy": assessment.strategy.get(uid) if assessment else None,
                "configured_price_cap": asset.get("maximum_price_per_kwh"),
                "effective_price_cap": assessment.effective_price_caps.get(uid) if assessment else None,
                "price_currency": request.price_currency if request else asset.get("price_currency"),
                "assumption": self.forecast_assumptions.get(uid, {}).get("assumption"),
                "power_capability_verified": self.forecast_assumptions.get(uid, {}).get(
                    "power_capability_verified", not conversion_missing),
                "minimum_planning_power_kw": minimum_power,
                "minimum_planning_power_assumed": conversion_missing,
                "deadline_recovery": recovery,
                "maximum_reserved_power_kw": max((slot.power_kw for slot in future), default=None),
                "headroom_boost": any(
                    slot.planning_power_kw is not None
                    and slot.power_kw > minimum_power+1e-6
                    and slot.strategy != "deadline_recovery" for slot in future),
                "session_draw_estimate": self.observations["chargers"][uid].get("session_draw_estimate"),
            }

    def _project_charging_demands(self, cfg, controller, assets, at, deadlines):
        """Observe each Charger and project qualified or conditional demands.

        The caller owns the refresh lifecycle; only the existing executor
        observes physical sessions and the existing planner receives demands.
        """
        chargers = {}
        demands = []
        indicative_demands = []
        for configured in cfg["chargers"]:
            raw = self.executor.effective_charger(configured)
            uid = raw["id"]
            chargers[uid] = charger_from_configuration(raw, controller.uid)
            cable = connection(
                self.hass, raw.get("connected_entity"), at,
                connected_states=raw.get("connected_states"),
                disconnected_states=raw.get("disconnected_states"),
            )
            # Observe disconnect/unknown even when this Charger is excluded
            # from planning; a later fresh connected state needs a new identity.
            self.executor.observe_connection(raw, cable)
            power = number(self.hass, raw.get("power_entity"), "power", at)
            session = session_status(self.hass, raw.get("session_entity"), at)
            self.observations["chargers"][uid] = {
                "connected": cable, "power_kw": power, "session": session,
            }
            self.executor.observe_finance_window(raw, at, power, cable)
            asset = assets.get(raw.get("asset"))
            if asset is not None:
                observed_asset = self.observations["assets"][asset["id"]]
                observed_asset["session_soc_estimate"] = self.executor.observe_session_soc(
                    raw, asset, at, observed_asset["soc"])
            duration_without_connection = (raw["kind"] == "on_off"
                and asset is not None and asset.get("requested_duration_minutes") is not None
                and self.executor.duration_connection_allowed(cable))
            blocker = self.executor.automatic_demand_blocker(uid)
            if blocker:
                self.excluded[uid] = self.forecast_excluded[uid] = blocker
                continue
            if not duration_without_connection and (
                    cable.value not in (True, False) or cable.quality != "ok"):
                self.excluded[uid] = "CONNECTION_UNCONFIRMED"
                self.forecast_excluded[uid] = "CONNECTION_UNCONFIRMED"
                continue
            disconnected = cable.quality == "ok" and cable.value is False
            if asset is None:
                self.excluded[uid] = (
                    "DISCONNECTED" if disconnected else "NO_CHARGEABLE_ASSET"
                )
                self.forecast_excluded[uid] = "NO_ASSIGNED_ASSET"
                continue
            blocker = self.executor.automatic_demand_blocker(uid, asset["id"])
            if blocker:
                self.excluded[uid] = self.forecast_excluded[uid] = blocker
                continue
            if (asset.get("temporary")
                    and datetime.fromisoformat(asset["expires_at"]) <= at):
                self.excluded[uid] = "TEMPORARY_ASSET_EXPIRED"
                continue
            amount = asset.get("requested_kwh")
            minutes = asset.get("requested_duration_minutes")
            budget = asset.get("requested_budget_amount")
            soc_based = not has_finite_goal(asset)
            reading = self.observations["assets"][asset["id"]]["soc"]
            minimum_priority = 0.0
            low_soc_priority = 0.0
            budget_minutes = 24 * 60 if budget is not None else None
            estimated_only = False
            stale_preview = False
            if soc_based:
                amount = _soc_grid_requirement(asset, reading)
                estimate = self.observations["assets"][asset["id"]].get("session_soc_estimate")
                if amount is None and estimate and asset.get("target_soc") is not None:
                    advisory_amount = _grid_requirement_from_soc(asset, estimate["estimated_soc_pct"])
                    # An estimated zero must never imply target reached.
                    if advisory_amount is not None and advisory_amount > 0:
                        amount = advisory_amount
                        estimated_only = True
                elif (amount is None and asset.get("target_soc") is not None
                      and reading.quality == "stale" and reading.last_value is not None):
                    advisory_amount = _grid_requirement_from_soc(asset, reading.last_value)
                    # Last reported data can orient the resident, never reserve
                    # capacity, execute, enable priority or establish completion.
                    if advisory_amount is not None and advisory_amount > 0:
                        amount = advisory_amount
                        estimated_only = stale_preview = True
            if soc_based:
                if (
                    reading.quality == "ok"
                    and "target_soc" in asset
                    and "capacity_kwh" in asset
                    and "charge_efficiency" in asset
                ):
                    if asset.get("minimum_soc_pct") is not None:
                        minimum_priority = min(
                            amount,
                            max(0.0, (asset["minimum_soc_pct"] - reading.value)
                                * asset["capacity_kwh"] / 100
                                / asset["charge_efficiency"]),
                        )
                    if asset.get("low_soc_trigger_pct") is not None:
                        low_soc_priority = min(
                            amount,
                            max(0.0, (asset["low_soc_trigger_pct"] - reading.value)
                                * asset["capacity_kwh"] / 100
                                / asset["charge_efficiency"]),
                        )
            if soc_based and amount is None:
                reason = ("NO_CHARGING_GOAL" if asset.get("target_soc") is None
                          else "SOC_SOURCE_UNAVAILABLE" if reading.quality != "ok"
                          else "BATTERY_CAPACITY_NOT_CONFIGURED" if "capacity_kwh" not in asset
                          else "CHARGE_EFFICIENCY_NOT_CONFIGURED")
                self.excluded[uid] = reason
                self.forecast_excluded[uid] = reason
                continue
            deadline, reason = deadlines[asset["id"]]
            if deadline is None and reason != "ONE_OFF":
                self.excluded[uid] = self.forecast_excluded[uid] = reason
                continue
            if not soc_based:
                remaining, issue = self.executor._remaining_finite_goal(
                    asset, raw, deadline, at, for_plan=True,
                )
                if issue:
                    self.excluded[uid] = issue
                    continue
                amount, minutes, budget, remaining_minutes = remaining
                budget_minutes = remaining_minutes if budget is not None else None
            if self.executor.intent_completed(asset, raw, deadline):
                if soc_based and amount > 0:
                    # An explicitly closed scheduled occurrence must not
                    # replay; actual SoC remains visible and is not target-met.
                    self.excluded[uid] = "SOC_TARGET_DROPPED_AFTER_COMPLETION"
                    self.forecast_excluded[uid] = "SOC_TARGET_DROPPED_AFTER_COMPLETION"
                    continue
                if budget is not None:
                    budget = 0.0
                else:
                    amount, minutes = 0.0, None
            # Target SoC can itself have changed since the last meter
            # receipt. A priority guarantee must NEVER exceed the actually
            # remaining verified battery demand of this controller cycle.
            if amount is not None:
                minimum_priority = min(minimum_priority, amount)
                low_soc_priority = min(low_soc_priority, amount)
            assumed_arrival = (
                datetime.fromisoformat(asset["expected_connection_at"])
                if disconnected and asset.get("expected_connection_at") else None
            )
            earliest = (
                datetime.fromisoformat(asset["earliest_start_at"])
                if asset.get("earliest_start_at") else None
            )
            eligible_after = max(
                (instant for instant in (earliest, assumed_arrival)
                 if instant is not None), default=None,
            )
            draw_at = at
            wall = datetime.now(timezone.utc)
            # The native quarter callback anchors planning to the quarter,
            # but actual provider readbacks may arrive a few seconds later.
            if at <= wall < at+timedelta(seconds=10):
                draw_at = wall
            draw = (self.executor.qualified_session_draw(raw, asset, draw_at, power, reading)
                    if amount is not None and not disconnected else None)
            if draw is None and amount is not None:
                draw = self.executor.prior_session_draw(raw, asset, draw_at, reading)
            if draw is not None:
                self.observations["chargers"][uid]["session_draw_estimate"] = draw
            request = ChargeDemand(
                asset_uid=asset["id"], charger_uid=uid,
                observed_session_draw_kw=draw["power_kw"] if draw else None,
                observed_draw_setpoint_kw=draw["setpoint_kw"] if draw else None,
                remaining_grid_kwh=amount, ready_by=deadline,
                priority=asset.get("priority", DEFAULT_ASSET_PRIORITY),
                continuous_charging=asset.get("continuous_charging", DEFAULT_CONTINUOUS_CHARGING),
                minimum_priority_kwh=minimum_priority,
                low_soc_priority_kwh=low_soc_priority,
                maximum_price_per_kwh=asset.get("maximum_price_per_kwh"),
                low_price_trigger_per_kwh=asset.get("low_price_trigger_per_kwh"),
                price_currency=asset.get("price_currency"),
                opportunistic_kind=asset.get("opportunistic_kind", DEFAULT_OPPORTUNISTIC_KIND),
                opportunistic_level_pct=asset.get("opportunistic_level_pct"),
                remaining_duration_minutes=minutes,
                remaining_budget_amount=budget,
                budget_remaining_minutes=budget_minutes,
                budget_currency=(asset.get("requested_budget_currency")
                                 if budget is not None else None),
                max_power_kw=asset.get("max_charge_kw"),
                not_before=eligible_after,
            )
            inactive = not charger_is_active(raw)
            identity_unconfirmed = (
                not disconnected and not inactive and not duration_without_connection
                and self.executor.connection_confirmation(raw, at) is None
            )
            # An Active, confirmed charger without electrical conversion
            # can still show a rated-kW preview, never a guessed current.
            capability_unverified = missing_current_conversion(chargers[uid])
            capability_reason = (
                "ELECTRICAL_WIRING_UNVERIFIED"
                if raw.get("kind") == "variable_current"
                and (raw.get("phase_count") is None or raw.get("voltage_v") is None)
                and not raw.get("_current_capability_reason")
                else raw.get("_current_capability_reason") or "VARIABLE_CURRENT_CAPABILITY_UNVERIFIED"
            )
            if estimated_only or disconnected or inactive or identity_unconfirmed or capability_unverified:
                if disconnected:
                    self.executor.connection_confirmation(raw, at)
                self.excluded[uid] = (
                    "SOC_SOURCE_UNAVAILABLE" if estimated_only else
                    "DISCONNECTED" if disconnected else "CHARGER_INACTIVE" if inactive
                    else "CURRENT_PLUG_ASSET_UNCONFIRMED" if identity_unconfirmed
                    else capability_reason
                )
                indicative_demands.append(request)
                self.forecast_assumptions[uid] = {
                    "asset_id": asset["id"], "charger_id": uid,
                    "assumption": (
                        "IF_LAST_SOC_CONFIRMED" if stale_preview else
                        "IF_SESSION_SOC_ESTIMATE_CONFIRMED" if estimated_only else
                        "USER_EXPECTED_CONNECTION_TIME" if assumed_arrival
                        else "IF_CONNECTED_NOW" if disconnected else "IF_ACTIVATED" if inactive
                        else "IF_SELECTED_VEHICLE_CONFIRMED" if identity_unconfirmed
                        else "IF_CAPABILITY_VERIFIED"
                    ),
                    "assumed_connection_at": (
                        max(at, assumed_arrival).isoformat()
                        if assumed_arrival else at.isoformat()
                    ),
                    "physically_connected": cable.value if cable.quality == "ok" else None,
                    "power_capability_verified": not capability_unverified,
                    "may_execute": False,
                    "reserves_capacity": False,
                }
                if estimated_only and not stale_preview:
                    self.forecast_assumptions[uid]["soc_estimate_valid_until"] = estimate["valid_until"]
            else:
                demands.append(request)
        return chargers, demands, indicative_demands

    def refresh(self, at=None):
        started = perf_counter()
        at = (at or datetime.now(timezone.utc)).astimezone(timezone.utc)
        cfg = self.configuration
        setting = cfg["controller"]
        controller = controller_from_configuration(setting)
        assets = {a["id"]: a for a in cfg["assets"]}
        self.forecast_assessment = None
        self.forecast_assumptions = {}
        self.forecast_excluded = {}
        self.observations = {"chargers": {}, "assets": {}, "sources": {}}
        self.excluded = {}
        zone = getattr(getattr(self.hass, "config", None), "time_zone", "UTC")
        deadlines = self._observe_assets(cfg["assets"], at, zone)
        chargers, demands, indicative_demands = self._project_charging_demands(
            cfg, controller, assets, at, deadlines,
        )
        self._project_asset_power(cfg)
        tariff, solar, export_tariffs, external_binding, applied_envelope = self._observe_controller_sources(setting, at)
        # Asset-local calendar preferences restrict the ONE Controller planner.
        # No HA time automation or second executable charging calendar exists.
        active_windows = {
            charger["id"]: assets[charger["asset"]]["charging_windows"]
            for charger in cfg["chargers"]
            if charger.get("asset") in assets
            and assets[charger["asset"]].get("charging_windows")
        }
        site_zone = getattr(getattr(self.hass, "config", None),
                            "time_zone", "UTC")
        # A verified manual session occupies the same shared physical capacity.
        # Reserve its authorized ceiling until its bounded deadline (not a
        # forecast of actual draw); do not publish the reserve as a plan slot.
        manual_reservations = self.executor.manual_capacity_reservations(chargers, at)
        try:
            self.assessment = compile_plan(
                controller, chargers, demands, at, mode=setting["mode"],
                tariffs={uid: tariff for uid in chargers}, solar=solar,
                export_tariffs=export_tariffs,
                binding=external_binding,
                reserved_slots=manual_reservations,
                charging_windows=active_windows, site_time_zone=site_zone,
                continuing_assets=self.executor.planning_continuity(at),
                previous_slots=self.assessment.plan.slots if self.assessment else (),
            )
        except (ValueError, TypeError, OverflowError) as exc:
            _LOGGER.warning("MultiCharge proposal unavailable: %s", exc)
            self.assessment = None
            self.excluded["controller"] = "INVALID_PLANNING_INPUT"
        self._plan_binding = (
            setting["id"], configuration_revision(cfg),
            setting.get("binding_entity") or setting.get("site_power_entity"),
            applied_envelope, self.observations["sources"]["binding_quality"],
            self.assessment.plan if self.assessment else None,
            {
                "max_group_power_kw": controller.max_group_power_kw,
                "max_parallel": controller.max_parallel,
                "phase_limits_a": dict(controller.phase_limits_a or {}),
                "chargers": {
                    uid: {"phase_ids": list(charger.phase_ids),
                          "circuit_id": charger.circuit_id,
                          "circuit_limit_a": charger.circuit_limit_a}
                    for uid, charger in chargers.items()
                },
            },
        )
        if indicative_demands and self.assessment is not None:
            try:
                # A failed optional preview cannot erase the real plan.
                self.forecast_assessment = compile_plan(
                    controller, chargers, indicative_demands, at,
                    mode=setting["mode"],
                    tariffs={uid: tariff for uid in chargers}, solar=solar,
                    export_tariffs=export_tariffs,
                    binding=external_binding,
                    reserved_slots=(*manual_reservations, *self.assessment.plan.slots),
                    charging_windows=active_windows, site_time_zone=site_zone,
                    indicative_only=True,
                )
            except (ValueError, TypeError, OverflowError) as exc:
                _LOGGER.warning("MultiCharge indicative proposal unavailable: %s", exc)
                self.forecast_excluded["controller"] = "INVALID_PLANNING_INPUT"
        self._project_goal_assessments(cfg, assets, chargers, demands, indicative_demands, at, setting)
        # Revalue the current proposal once per planner refresh, not per entity notification.
        self.planned_costs = planned_costs(
            self.assessment.plan.slots if self.assessment else (),
            self.price_slots, at,
        )
        self.notify()
        self._record_performance("full_refresh", started)

    def charger_states(self, capabilities=None):
        """Four read-only projections of the existing source and control truth."""
        cached = getattr(self, "_notification_charger_states", None)
        if cached is not None:
            return cached
        if capabilities is None:
            capabilities = self.projected_capabilities()
        states = {}
        for charger in self.configuration["chargers"]:
            uid = charger["id"]
            obs = self.observations.get("chargers", {}).get(uid, {})
            cable, power, session = (obs.get(k) for k in ("connected", "power_kw", "session"))
            connected = cable.value if cable is not None and cable.quality == "ok" else None
            measured = power.value if power is not None and power.quality == "ok" else None
            reported = session.value if session is not None and session.quality == "ok" else None
            activation = "active" if charger_is_active(charger) else "inactive"
            switch = self.executor._switch(self.hass, charger.get("control_entity"))
            owned = self.executor.owned_session(uid)
            waiting = (owned is not None and owned.get("soc_target") is not None
                       and switch is not None and switch.state == "on"
                       and connected is True and measured is not None and measured <= 0.05
                       and reported not in ("charging", "fault", "unavailable"))
            # Preserve conflicts as unknown rather than choose a convenient source.
            if ((connected is False and (reported in ("charging", "paused") or
                                         measured is not None and measured > 0.05))
                    or (reported in ("paused", "stopped", "completed", "idle", "inactive")
                        and measured is not None and measured > 0.05)):
                activity = "unknown"
            elif reported == "charging" or (measured is not None and measured > 0.05):
                activity = "charging"
            elif reported == "paused":
                activity = "paused"
            elif (reported in ("stopped", "completed", "idle", "inactive")
                  or connected is False or (measured is not None and measured <= 0.05)):
                activity = "stopped"
            else:
                activity = "unknown"
            capability = capabilities.get(uid, {})
            # A temporary manual fallback must not redefine the permanent
            # asset goal or equipment readiness projection.
            duration_default = (capability.get("resident_default_kind") == "duration"
                                and capability.get("resident_goal_reasons", {}).get("goal") != "TARGET_ALREADY_MET")
            goal_reason = (capability.get("resident_default_reason") if duration_default
                           else capability.get("reason"))
            if goal_reason == "MANUAL_START_REQUIRES_FORCE_CHARGE" and charger.get("asset") is not None:
                # A disabled manual action is not the readiness of an
                # automatic charging plan. Use the same planner evidence.
                goal_reason = self.excluded.get(uid)
                if goal_reason is None and self.assessment is not None:
                    goal_reason = self.assessment.reasons.get(uid)
                if goal_reason == "PROPOSED":
                    goal_reason = "READY"
                elif goal_reason is None:
                    goal_reason = "INVALID_PLANNING_INPUT"
            # One resident status projection, independent of presentation and
            # distinct from command eligibility and the four technical states.
            blocking_reasons = (
                "CURRENT_PLUG_ASSET_UNCONFIRMED", "CONTROL_STATE_UNVERIFIED",
                "PREVIOUS_COMMAND_UNCONFIRMED", "UNRESOLVED_PREVIOUS_CHARGE_INTENT",
                "CHARGER_CAPABILITY_UNQUALIFIED",
                "VARIABLE_CURRENT_CAPABILITY_UNVERIFIED", "CURRENT_RANGE_UNVERIFIED",
                "PHASE_WIRING_UNVERIFIED", "PHYSICAL_PHASES_UNVERIFIED",
                "ELECTRICAL_WIRING_UNVERIFIED", "NATIVE_CURRENT_CAPABILITY_MISMATCH",
                "NATIVE_CURRENT_CAPABILITY_UNVERIFIED", "NATIVE_CURRENT_UNIT_UNSUPPORTED",
                "CURRENT_CONTROL_UNAVAILABLE", "NATIVE_SWITCH_UNAVAILABLE",
                "INDEPENDENT_POWER_UNAVAILABLE", "POWER_SOURCE_UNAVAILABLE",
                "OTHER_CHARGER_POWER_WITH_SWITCH_OFF",
                "POWER_ALREADY_PRESENT_WITHOUT_CONFIRMED_OWNER", "INVALID_PLANNING_INPUT",
                "ASSET_MEASURED_PROGRESS_UNAVAILABLE", "ASSET_DURATION_PROGRESS_UNAVAILABLE",
                "BUDGET_MEASURED_PROGRESS_UNAVAILABLE",
            )
            reasons = {goal_reason, self.excluded.get(uid)}
            if self.assessment is not None:
                reasons.add(self.assessment.reasons.get(uid))
            blocking = next((code for code in blocking_reasons if code in reasons), None)
            if reported == "fault":
                readiness, reason = "error", "CHARGER_REPORTED_FAULT"
            elif reported == "unavailable" or (charger.get("control_entity") and switch is None and activation == "active"):
                readiness, reason = "unavailable", "CHARGER_SOURCE_UNAVAILABLE"
            elif activation == "inactive":
                readiness, reason = "waiting", "CHARGER_INACTIVE"
            elif activation == "active" and capability.get("paused"):
                readiness, reason = "waiting", "USER_PAUSED"
            elif activation == "active" and connected is not False and blocking:
                readiness, reason = "unknown", blocking
            elif waiting:
                readiness, reason = "waiting", "ENABLED_WAITING_FOR_VEHICLE"
            elif reported == "paused":
                readiness, reason = "waiting", session.reason if session.reason != "OK" else "PROVIDER_SUSPENDED"
            elif (switch is not None or reported in ("charging", "stopped", "idle", "completed")
                  or (measured is not None and measured > 0.05)):
                if goal_reason not in (None, "READY", "MANUAL_START_REQUIRES_FORCE_CHARGE", "SWITCH_ALREADY_ON"):
                    readiness, reason = "waiting", goal_reason
                else:
                    readiness, reason = "ready", "EQUIPMENT_OBSERVED"
            else:
                readiness, reason = "unknown", "NOT_OBSERVED"
            physical_draw = measured is not None and measured > 0.05
            actual_fault = (readiness in ("error", "unavailable")
                            or reported == "fault" or (activity == "unknown" and physical_draw))
            asset_id = charger.get("asset")
            identity = (self.executor.connection_confirmation(charger, datetime.now(timezone.utc))
                        if asset_id and connected is True and activation == "active" else None)
            problem = actual_fault or (
                activation == "active" and connected is not False and (
                    blocking is not None or connected is None
                    or (connected is True and measured is None)
                    or (connected is True and asset_id and identity is None)
                )
            )
            # A reachable switch is positive equipment evidence, not the cause
            # of an unqualified connection or meter observation.
            if connected is None:
                problem_reason = cable.reason if cable is not None else "CONNECTION_UNCONFIRMED"
            elif connected is True and measured is None:
                problem_reason = power.reason if power is not None else "INDEPENDENT_POWER_UNAVAILABLE"
            elif connected is True and asset_id and identity is None:
                problem_reason = "CURRENT_PLUG_ASSET_UNCONFIRMED"
            else:
                problem_reason = blocking or reason or goal_reason or "CONNECTION_UNCONFIRMED"
            if (charger.get("kind") == "on_off" and duration_default and switch is not None
                    and switch.state == "off" and capability.get("resident_default_reason") == "READY"
                    and not actual_fault):
                # A legitimate switch-only default does not require planner
                # demand or independent-power evidence. Keep source quality
                # visible without calling the equipment faulty.
                problem = False
            if actual_fault:
                problem_reason = reason if readiness in ("error", "unavailable") else "CONFLICTING_PHYSICAL_STATE"

            def resident_status(draw, reached=False):
                if actual_fault:
                    return {"status": "problem", "reason": problem_reason}
                if draw and activity == "charging":
                    return {"status": "charging", "reason": None}
                if (reached and not problem and connected is True
                        and measured is not None and not physical_draw):
                    return {"status": "ready", "reason": "TARGET_MET"}
                if problem:
                    return {"status": "problem", "reason": problem_reason}
                if waiting:
                    return {"status": "idle", "reason": "ENABLED_WAITING_FOR_VEHICLE"}
                return {"status": "idle", "reason": None}

            goal = self.goal_assessments.get(uid, {})
            asset_power = self.observations.get("assets", {}).get(asset_id, {}).get("effective_power_kw")
            asset_draw = (asset_power is not None and asset_power.quality == "ok"
                          and asset_power.value is not None and asset_power.value > 0.05)
            states[uid] = {
                "operational_status": resident_status(physical_draw),
                "asset_operational_status": resident_status(
                    asset_draw, goal.get("asset_id") == asset_id and goal.get("status") == "target_met"),
                "activation": activation,
                "connection_state": ("asset_connected" if connected is True else
                                     "no_asset_connected" if connected is False else "unknown"),
                "connection_basis": ("user_confirmed" if cable is not None
                                     and cable.reason == "USER_CONFIRMED_CONNECTION"
                                     else "source_observed" if connected is not None else "unknown"),
                "charging_session": activity,
                "charging_state": readiness,
                "reason": reason,
                "goal_reason": goal_reason,
                "switch_state": switch.state if switch is not None else None,
                "control_source_reason": capability.get("control_source_reason"),
                "recovery_required": capability.get("recovery_required", False),
            }
        return states

    def live_state(self):
        """Near-real-time controller projection from native source and command evidence.

        Complete-site counts are unknown if any required source is unavailable.
        Separate observed subtotals retain the qualified subset and its coverage.
        Never count an unknown or unplugged charger as zero measured power.
        """
        cached = getattr(self, "_notification_live", None)
        if cached is not None:
            return cached
        chargers = self.configuration["chargers"]
        observations = self.observations.get("chargers", {})
        cables = [observations.get(c["id"], {}).get("connected") for c in chargers]
        powers = [observations.get(c["id"], {}).get("power_kw") for c in chargers]
        known_cables = [item for item in cables if item is not None and item.quality == "ok"]
        known_powers = [item for item in powers if item is not None and item.quality == "ok"]
        cable_ok = len(known_cables) == len(chargers)
        power_ok = len(known_powers) == len(chargers)
        connected = sum(item.value is True for item in known_cables)
        charging = sum(item.value > 0.05 for item in known_powers)
        power = round(sum(item.value for item in known_powers), 6)
        outcomes = self.executor.snapshot()
        actions = sorted(
            outcomes.values(),
            key=lambda row: (row.get("requested_at") or "", row.get("request_id") or ""),
        )
        pending = any(
            r.get("status") in ("requested", "accepted_unconfirmed")
            for r in actions
        )
        unresolved_restart = (not self.executor._persistence_verified
                              or bool(self.executor.unresolved_intent_keys()))
        command_status = (
            "hold" if unresolved_restart
            else "unconfirmed" if any(r.get("status") == "execution_unknown" for r in actions)
            else "pending" if pending
            else "rejected" if any(r.get("status") == "rejected" for r in actions)
            else "confirmed" if actions else "idle"
        )
        return {
            "configured_chargers": len(chargers),
            "active_chargers": sum(charger_is_active(c) for c in chargers),
            "connected_chargers": connected if cable_ok else None,
            "charging_chargers": charging if power_ok else None,
            "actual_power_kw": power if power_ok else None,
            "observed_connected_chargers": connected if known_cables else None,
            "observed_connection_chargers": len(known_cables),
            "observed_charging_chargers": charging if known_powers else None,
            "observed_power_subtotal_kw": power if known_powers else None,
            "observed_power_chargers": len(known_powers),
            "connection_quality": "ok" if cable_ok else "unknown",
            "power_quality": "ok" if power_ok else "unknown",
            "mode": self.configuration["controller"]["mode"],
            "configuration_revision": configuration_revision(self.configuration),
            "last_action": dict(actions[-1]) if actions else None,
            "action_health": command_status,
            "command_outcomes": outcomes,
            "settings_action": self.settings_action_snapshot(),
        }

    def summary(self, *, include_details=True):
        """Plan status; complete by default, without unused history for its native sensor."""
        assessment = self.assessment
        if assessment is None:
            return {"status": "unavailable", "reason": "INVALID_PLANNING_INPUT"}
        result = {
            "status": assessment.plan.status,
            "forecast_status": (
                self.forecast_assessment.plan.status
                if self.forecast_assessment else "not_available"
            ),
            "forecast_assumptions": dict(self.forecast_assumptions),
            "forecast_kwh_by_charger": (
                dict(self.forecast_assessment.proposed_kwh)
                if self.forecast_assessment else {}
            ),
            "forecast_reasons": {
                **self.forecast_excluded,
                **(self.forecast_assessment.reasons
                   if self.forecast_assessment else {}),
            },
            "revision": assessment.plan.revision,
            "generated_at": assessment.plan.generated_at.isoformat(),
            "reason_by_charger": {**self.excluded, **assessment.reasons},
            "planned_kwh_by_charger": dict(assessment.proposed_kwh),
            "shortfall_kwh_by_charger": dict(assessment.shortfall_kwh),
            "coverage_by_charger": dict(assessment.coverage),
            "strategy_by_charger": dict(assessment.strategy),
            "economics": assessment.economics,
            "read_only": True,
            "physical_actuation_authorized": any(
                x["start_allowed"] or x["stop_allowed"]
                for x in self.projected_capabilities().values()
            ),
        }
        live = self.live_state() if include_details else getattr(self, "_notification_live", None)
        result["command_outcomes"] = (
            {uid: dict(row) for uid, row in live["command_outcomes"].items()}
            if live is not None else self.executor.snapshot()
        )
        if include_details:
            result.update({
                "live": live,
                "active_sessions": self.executor.session_snapshot(),
                "completed_sessions": self.executor.completed_sessions(limit=200),
                "accepted_slots": [{
                    **row, "start": row["start"].isoformat(),
                    "end": row["end"].isoformat(),
                } for row in self.executor.accepted_slots().values()],
            })
        return result

    def binding_receipt(self, at=None, *, snapshot=None):
        """Project the captured planner input; a live read can only invalidate it."""
        at = at or datetime.now(timezone.utc)
        setting = self.configuration["controller"]
        revision = self.projected_configuration_revision()
        selected = setting.get("binding_entity") or setting.get("site_power_entity")
        plan = self.assessment.plan if self.assessment else None
        captured = snapshot if snapshot is not None else self._plan_binding
        envelope = captured[3] if captured else None
        result = {
            "status": "stale_plan", "reason": "PLAN_BINDING_NOT_CURRENT",
            "controller_id": captured[0] if captured else setting["id"],
            "configuration_revision": captured[1] if captured else revision,
            "plan_revision": captured[5].revision if captured and captured[5] else None,
            "source_entity_id": captured[2] if captured else selected,
            "provider_id": envelope.provider_id if envelope else None,
            "provider_revision": envelope.revision if envelope else None,
            "issued_at": envelope.issued_at.isoformat() if envelope else None,
            "valid_until": envelope.valid_until.isoformat() if envelope else None,
            "intervals": [
                {"start": slot.start.isoformat(), "end": slot.end.isoformat(),
                 "max_charging_kw": slot.max_charging_kw}
                for slot in envelope.slots
            ] if envelope else [],
            "scope": {
                "controller_id": envelope.controller_id if envelope else None,
                "configuration_revision": envelope.configuration_revision if envelope else None,
                "attested": bool(envelope and envelope.controller_id is not None
                                 and envelope.configuration_revision is not None),
            },
            "electrical_authority": "native_charger_constraints_only",
            "native_plan_constraints": deepcopy(captured[6]) if captured and captured[5] else None,
        }
        def status(value, reason):
            result.update(status=value, reason=reason)
            return result
        if captured is None or captured[:3] != (setting["id"], revision, selected):
            return status("changed", "BINDING_SELECTION_OR_SCOPE_CHANGED")
        if not selected:
            return status("not_required", "NOT_CONFIGURED")
        if envelope and not envelope.current(at):
            return status("expired", "ENVELOPE_EXPIRED_OR_FUTURE")
        fresh, reason = binding(
            self.hass, selected, at, controller_id=setting["id"],
            configuration_revision=revision,
        )
        if fresh is None:
            if reason in ("SOURCE_NOT_SELECTED", "SOURCE_MISSING", "SOURCE_UNAVAILABLE"):
                return status("missing", reason)
            if reason in ("SOURCE_STALE", "SOURCE_RESTORED", "ENVELOPE_EXPIRED_OR_FUTURE"):
                return status("expired", reason)
            return status("invalid", reason)
        if fresh != envelope:
            return status("changed", "ENVELOPE_CHANGED_REPLAN_REQUIRED")
        original_plan = captured[5]
        if (not self.file_source_verified or plan is None or original_plan is None
                or original_plan.revision != plan.revision
                or not original_plan.generated_at <= at < original_plan.generated_at + timedelta(minutes=2)):
            return result
        return status("applied", "OK")

    @staticmethod
    def _proposed_energy_kwh(slot):
        return round(slot.expected_power_kw * (slot.end-slot.start).total_seconds() / 3600, 6)

    def current_forecast_intervals(self, charger_id, asset_id, at):
        """Read the primary native plan only, without admitted or historical lanes."""
        evidence = self.current_goal_evidence(charger_id, asset_id, at)
        if evidence is None:
            return None
        charger = next((row for row in self.configuration["chargers"] if row["id"] == charger_id), None)
        if not charger or not charger_is_active(charger) or charger.get("asset") != asset_id:
            return None
        if self.binding_receipt(at)["status"] not in ("applied", "not_required"):
            return None
        intervals = [{"start_at": slot.start.isoformat(), "end_at": slot.end.isoformat(),
                      "quantity": self._proposed_energy_kwh(slot)}
                     for slot in self.assessment.plan.slots
                     if slot.charger_uid == charger_id and slot.asset_uid == asset_id
                     and at <= slot.start < slot.end <= at + timedelta(hours=49)]
        return {**evidence, "intervals": intervals}

    def current_goal_evidence(self, charger_id, asset_id, at):
        """Bounded provenance of the existing compact native goal assessment."""
        goal = self.goal_assessments.get(charger_id)
        plan = self.assessment.plan if self.assessment else None
        revision = self.projected_configuration_revision()
        captured = self._plan_binding
        if (not goal or goal.get("asset_id") != asset_id or plan is None
                or not captured or captured[1] != revision or captured[5] is not plan):
            return None
        generated = plan.generated_at
        expires = generated + timedelta(minutes=2)
        meta = self.forecast_assumptions.get(charger_id, {})
        if "soc_estimate_valid_until" in meta:
            evidence = self.session_soc_evidence(charger_id, asset_id, at)
            if not evidence or evidence["valid_until"] != meta["soc_estimate_valid_until"]:
                return None
            expires = min(expires, datetime.fromisoformat(evidence["valid_until"]))
        if not generated <= at < expires:
            return None
        return {"controller_id": self.configuration["controller"]["id"],
                "charger_id": charger_id, "asset_id": asset_id,
                "configuration_revision": revision, "revision": plan.revision,
                "generated_at": generated.isoformat(), "valid_until": expires.isoformat()}

    def session_soc_evidence(self, charger_id, asset_id, at):
        """Read the current owner observation only; never refresh or issue a command."""
        if not charger_id or not asset_id:
            return None
        observed = self.observations.get("assets", {}).get(asset_id, {})
        estimate = observed.get("session_soc_estimate")
        if not estimate or estimate.get("charger_id") != charger_id:
            return None
        if not datetime.fromisoformat(estimate["observed_at"]) <= at < datetime.fromisoformat(estimate["valid_until"]):
            return None
        if estimate["configuration_revision"] != configuration_revision(self.configuration):
            return None
        session = self.executor.owned_session(charger_id)
        if (not session or session.get("asset_id") != asset_id
                or session["started_at"].isoformat() != estimate["session_started_at"]):
            return None
        charger = next((row for row in self.configuration["chargers"] if row["id"] == charger_id), None)
        asset = next((row for row in self.configuration["assets"] if row["id"] == asset_id), None)
        anchor = session.get("_planning_soc_anchor")
        if not charger or not asset or not anchor or charger.get("asset") != asset_id:
            return None
        # A response-only query must not revive evidence superseded before the
        # next native refresh (including OEM recovery or a meter reset).
        actual = soc_with_health(self.hass, asset.get("soc_entity"), asset.get("soc_stale_entity"), at)
        meter = number(self.hass, charger.get("energy_entity"), "energy", at)
        cable = connection(self.hass, charger.get("connected_entity"), at,
                           connected_states=charger.get("connected_states"),
                           disconnected_states=charger.get("disconnected_states"))
        switch = self.executor._switch(self.hass, charger.get("control_entity"))
        if (actual.quality not in ("unknown", "unavailable", "stale")
                or meter.quality != "ok" or meter.observed_at != anchor["last_at"]
                or meter.value != anchor["last_meter"]
                or cable.quality != "ok" or cable.value is not True
                or switch is None or switch.state != "on"):
            return None
        return dict(estimate)

    def _project_plan_slots(self, assessment, first, last, charger_id, asset_id):
        """Join proposals and accepted receipts by exact original scope."""
        slots = []
        exact_rows = {}

        def append(row):
            slots.append(row)
            # Preserve the first exact match, including prior accepted slices.
            # Different Asset identities or partial intervals never merge.
            exact_rows.setdefault(
                (row["charger_id"], row["asset_id"], row["start"], row["end"]), row
            )

        if assessment is not None:
            for slot in assessment.plan.slots:
                if slot.start >= last or slot.end <= first:
                    continue
                if charger_id is not None and slot.charger_uid != charger_id:
                    continue
                if asset_id is not None and slot.asset_uid != asset_id:
                    continue
                append({
                    "charger_id": slot.charger_uid,
                    "asset_id": slot.asset_uid,
                    "start": slot.start.isoformat(),
                    "end": slot.end.isoformat(),
                    "proposed_power_kw": slot.expected_power_kw,
                    "reserved_power_kw": slot.power_kw,
                    "proposed_current_a": slot.current_a,
                    "proposed_energy_kwh": self._proposed_energy_kwh(slot),
                    "accepted_power_kw": None,
                    "actual_power_kw": None,
                    "actual_energy_kwh": None,
                })
        # Accepted slots are admitted physical history, not an inferred plan.
        for accepted in self.executor.accepted_slots().values():
            if accepted["start"] >= last or accepted["end"] <= first:
                continue
            if charger_id is not None and accepted["charger_id"] != charger_id:
                continue
            if asset_id is not None and accepted["asset_id"] != asset_id:
                continue
            if accepted.get("confirmed_from") or accepted.get("changes") or accepted.get("closed_at"):
                # Proposal remains a quarter; actual confirmed admission
                # cannot be backdated to its planned beginning.
                close = (datetime.fromisoformat(accepted["closed_at"])
                         if accepted.get("closed_at") else accepted["end"])
                cursor = (datetime.fromisoformat(accepted["confirmed_from"])
                          if accepted.get("confirmed_from") else accepted["start"])
                power, current = accepted["power_kw"], accepted["current_a"]
                changes = [*accepted.get("changes", []),
                           {"at": close.isoformat(), "power_kw": None, "current_a": None}]
                for change in changes:
                    stamp = datetime.fromisoformat(change["at"])
                    if cursor < stamp and stamp > first and cursor < last:
                        append({
                            "charger_id": accepted["charger_id"],
                            "asset_id": accepted["asset_id"],
                            "start": cursor.isoformat(), "end": stamp.isoformat(),
                            "proposed_power_kw": None, "proposed_energy_kwh": None,
                            "proposed_current_a": None,
                            "accepted_power_kw": power, "accepted_current_a": current,
                            "accepted_timing_quality": ("confirmed_interval"
                                if accepted.get("confirmed_from") else "legacy_quarter_receipt"),
                            "actual_power_kw": None, "actual_energy_kwh": None,
                        })
                    cursor, power, current = stamp, change["power_kw"], change["current_a"]
                continue
            match = exact_rows.get((
                accepted["charger_id"], accepted["asset_id"],
                accepted["start"].isoformat(), accepted["end"].isoformat(),
            ))
            if match is None:
                match = {
                    "charger_id": accepted["charger_id"],
                    "asset_id": accepted["asset_id"],
                    "start": accepted["start"].isoformat(),
                    "end": accepted["end"].isoformat(),
                    "proposed_power_kw": None,
                    "proposed_energy_kwh": None,
                    "proposed_current_a": None,
                    "actual_power_kw": None,
                    "actual_energy_kwh": None,
                }
                append(match)
            match["accepted_power_kw"] = accepted["power_kw"]
            match["accepted_current_a"] = accepted["current_a"]
            match["accepted_timing_quality"] = "legacy_quarter_receipt"
        slots.sort(key=lambda row: (row["start"], row["charger_id"]))
        return slots

    def read_plan(self, start: datetime, end: datetime, *,
                  charger_id: str | None = None, asset_id: str | None = None,
                  technical=False):
        """Bounded, read-only, versioned plan for native HA consumers.

        No future observed power/energy, copied currency valuation or
        implicit execution authority is advertised.
        """
        if (start.tzinfo is None or start.utcoffset() is None
                or end.tzinfo is None or end.utcoffset() is None):
            raise ValueError("aware interval required")
        first, last = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
        if not first < last or last - first > timedelta(hours=49):
            raise ValueError("plan query must be a positive interval <=49h (two real civil days)")
        if charger_id is not None and not any(
            c["id"] == charger_id for c in self.configuration["chargers"]
        ) and charger_id not in self.power_bindings:
            raise ValueError("unknown charger")
        if asset_id is not None and not any(
            a["id"] == asset_id for a in self.configuration["assets"]
        ) and not self.executor.completed_sessions(asset_id=asset_id, limit=1):
            raise ValueError("unknown asset")
        assessment = self.assessment
        slots = self._project_plan_slots(assessment, first, last, charger_id, asset_id)
        # Estimate-backed previews expire independently of the primary plan.
        read_at = datetime.now(timezone.utc)
        preview_evidence = {
            uid: self.session_soc_evidence(uid, meta["asset_id"], read_at)
            for uid, meta in self.forecast_assumptions.items()
            if "soc_estimate_valid_until" in meta
            and (charger_id is None or uid == charger_id)
            and (asset_id is None or meta["asset_id"] == asset_id)
        }
        invalid_previews = {uid for uid, evidence in preview_evidence.items()
                            if evidence is None or evidence["valid_until"] !=
                            self.forecast_assumptions[uid]["soc_estimate_valid_until"]}
        forecast_slots = []
        if (self.forecast_assessment is not None
                and (technical or self.configuration["controller"].get("show_indicative_forecast", True))):
            for forecast in self.forecast_assessment.plan.slots:
                if forecast.charger_uid in invalid_previews:
                    continue
                if forecast.start >= last or forecast.end <= first:
                    continue
                if charger_id is not None and charger_id != forecast.charger_uid:
                    continue
                if asset_id is not None and asset_id != forecast.asset_uid:
                    continue
                forecast_slots.append({
                    "charger_id": forecast.charger_uid,
                    "asset_id": forecast.asset_uid,
                    "start": forecast.start.isoformat(),
                    "end": forecast.end.isoformat(),
                    "indicative_power_kw": forecast.expected_power_kw,
                    "indicative_current_a": forecast.current_a,
                    "indicative_energy_kwh": round(
                        forecast.expected_power_kw * (
                            forecast.end - forecast.start
                        ).total_seconds() / 3600, 6
                    ),
                    "status": "indicative_only",
                    "may_execute": False,
                    "reserves_capacity": False,
                    "assumption": self.forecast_assumptions[forecast.charger_uid]["assumption"],
                })
        history = self.executor.completed_sessions(
            start=first, end=last, charger_id=charger_id, asset_id=asset_id,
        )
        result = {
            "schema_major": 1,
            "history_revision": self.executor.session_history_revision,
            "configuration_revision": configuration_revision(self.configuration),
            "controller_id": self.configuration["controller"]["id"],
            "revision": assessment.plan.revision if assessment else None,
            "generated_at": (
                assessment.plan.generated_at.isoformat() if assessment else None
            ),
            "valid_until": (
                min([assessment.plan.generated_at + timedelta(minutes=2)] +
                    [datetime.fromisoformat(evidence["valid_until"])
                     for uid, evidence in preview_evidence.items()
                     if uid not in invalid_previews]).isoformat()
                if assessment else None
            ),
            "timezone": getattr(
                getattr(self.hass, "config", None), "time_zone", "UTC"
            ),
            "quality": dict(self.observations.get("sources", {})),
            "binding_receipt": self.binding_receipt(),
            "shortfall_kwh": (
                dict(assessment.shortfall_kwh) if assessment else {}
            ),
            "start": first.isoformat(),
            "end": last.isoformat(),
            "status": assessment.plan.status if assessment else "unavailable",
            "coverage": dict(assessment.coverage) if assessment else {},
            "strategy_by_charger": dict(assessment.strategy) if assessment else {},
            "economics": assessment.economics if assessment else None,
            "reasons": {**self.excluded, **assessment.reasons} if assessment else dict(self.excluded),
            "slots": slots,
            "forecast_slots": forecast_slots,
            "goal_assessments": {
                uid: (dict(result, status="cannot_assess", reason="SESSION_SOC_ESTIMATE_UNAVAILABLE",
                           conditional=False, required_grid_kwh=None, planned_grid_kwh=None,
                           shortfall_grid_kwh=None, coverage=None, next_charge_at=None,
                           planned_finish_at=None, timeline_windows=[], assumption=None,
                           maximum_reserved_power_kw=None, headroom_boost=False)
                      if uid in invalid_previews else dict(result))
                for uid, result in self.goal_assessments.items()
                if (charger_id is None or uid == charger_id)
                and (asset_id is None or result["asset_id"] == asset_id)
            },
            "forecast_status": (
                self.forecast_assessment.plan.status
                if self.forecast_assessment else "not_available"
            ),
            "forecast_assumptions": {
                uid: dict(meta) for uid, meta in self.forecast_assumptions.items()
                if uid not in invalid_previews
                and (charger_id is None or uid == charger_id)
                and (asset_id is None or meta["asset_id"] == asset_id)
            },
            "forecast_reasons": {
                **self.forecast_excluded,
                **(self.forecast_assessment.reasons
                   if self.forecast_assessment else {}),
            },
            "active_sessions": self.executor.session_snapshot(),
            "completed_sessions": history,
            "configuration": self.configuration,
        }
        if technical:
            # The native action consumes this same plan/receipt projection.
            # Configuration is internal scope context, not exposed by the action.
            return result
        capabilities = self.executor.capabilities()
        at = datetime.now(timezone.utc)
        live = self.live_state()
        def view_costs(assessment):
            return planned_costs(
                [slot for slot in assessment.plan.slots
                 if (charger_id is None or slot.charger_uid == charger_id)
                 and (asset_id is None or slot.asset_uid == asset_id)] if assessment else (),
                self.price_slots, max(at, first), until=last, controller_only=True,
            )["controller"]["site"]
        result.update({
            "plan_palette": dict(PLAN_COLORS),
            "display_only_sources": sorted(display_only_power_sources(self.configuration) - {
                native_connection_origin(c["connected_entity"], self.hass.states.get(c["connected_entity"]))
                for c in self.configuration["chargers"] if c.get("connected_entity")
            }),
            "nominal_setup_defaults": {"phase_count": NOMINAL_PHASE_COUNT,
                                       "voltage_v": NOMINAL_PHASE_VOLTAGE_V},
            "asset_policy_defaults": {"priority": DEFAULT_ASSET_PRIORITY,
                                      "continuous_charging": DEFAULT_CONTINUOUS_CHARGING,
                                      "maintain_soc_until_ready_by": DEFAULT_MAINTAIN_SOC_UNTIL_READY_BY,
                                      "opportunistic_kind": DEFAULT_OPPORTUNISTIC_KIND},
            "planned_costs": self.planned_costs,
            "view_planned_cost": view_costs(assessment),
            "view_indicative_cost": view_costs(self.forecast_assessment)
                if self.configuration["controller"].get("show_indicative_forecast", True) else None,
            "session_costs": self.session_costs,
            "period_costs": self.period_costs,
            "period_reconciliation": period_cost_reconciliation(self.period_costs),
            "live": live,
            "command_outcomes": {uid: dict(row) for uid, row in live["command_outcomes"].items()},
            "command_capabilities": capabilities,
            "command_request_epoch": self.executor.request_epoch,
            "charger_states": self.charger_states(capabilities),
            "connection_identity": {
                c["id"]: self.executor.connection_confirmation(c, datetime.now(timezone.utc))
                for c in self.configuration["chargers"]
            },
            "price_slots": [
                {"start": row.start.isoformat(), "end": row.end.isoformat(),
                 "price_per_kwh": row.effective_price_per_kwh,
                 "currency": row.currency, "basis": row.basis}
                for row in self.price_slots
                if row.start < last and row.end > first
            ],
            "observations": {
                "assets": {
                    uid: {
                        "soc": _evidence(readings.get("soc")),
                        "next_ready_by": readings.get("next_ready_by"),
                        "deadline_quality": readings.get("deadline_quality"),
                        "effective_power_kw": _evidence(readings.get("effective_power_kw")),
                        "power_charger_id": readings.get("power_charger_id"),
                    }
                    for uid, readings in self.observations.get("assets", {}).items()
                },
                "chargers": {
                    uid: {
                        "connected": _evidence(readings.get("connected")),
                        "power_kw": _evidence(readings.get("power_kw")),
                        "session": _evidence(readings.get("session")),
                    }
                    for uid, readings in self.observations.get("chargers", {}).items()
                },
                "sources": dict(self.observations.get("sources", {})),
            },
            "read_only": True,
            # Same qualified capability snapshot as command_capabilities;
            # a read-only summary must not perform a second admission pass.
            "physical_actuation_authorized": any(
                x["start_allowed"] or x["stop_allowed"]
                for x in capabilities.values()
            ),
        })
        return result
