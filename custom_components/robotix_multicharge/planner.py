"""Deterministic, source-neutral quarter-hour charging proposals.

A proposal NEVER grants a physical write.  Unknown capacity is not unlimited,
and source price/solar/binding coverage is never filled with fabricated zeros.
The HA adapter supplies qualified source readings; the command owner is separate.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from hashlib import sha256
from itertools import permutations
from math import ceil, floor, isfinite
from typing import Mapping, Sequence

from .contracts import (
    ChargeDemand, ChargePlan, PlannedChargeSlot, PowerEnvelope, PowerLimitSlot,
    PriceSlot,
)
from .domain import ChargeController, Charger
from .const import NOMINAL_PHASE_COUNT, NOMINAL_PHASE_VOLTAGE_V, MIN_AC_CURRENT_A

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _valid_wall_utc(local_day: date, clock: str, zone: ZoneInfo) -> datetime:
    """Resolve local-minute/DST semantics for the configured charging schedule.

    A spring gap moves to the first actual minute; a repeated autumn minute
    picks the later occurrence. Never compare naive local time as UTC.
    """
    wall = datetime.combine(local_day, time.fromisoformat(clock))
    for minute in range(181):
        candidate = wall + timedelta(minutes=minute)
        possible = []
        for fold in (0, 1):
            aware = candidate.replace(tzinfo=zone, fold=fold)
            utc = aware.astimezone(timezone.utc)
            if utc.astimezone(zone).replace(tzinfo=None) == candidate:
                possible.append(utc)
        if possible:
            return max(possible)
    raise ValueError("DST local time cannot be resolved")


def _next_specific_day(now: datetime, weekdays: Mapping[str, str],
                       site_time_zone: str) -> tuple[datetime | None, str]:
    if not weekdays or set(weekdays) - set(WEEKDAYS):
        return None, "DEADLINE_UNAVAILABLE"
    zone = ZoneInfo(site_time_zone)
    today = now.astimezone(zone).date()
    for offset in range(8):
        day = today + timedelta(days=offset)
        clock = weekdays.get(WEEKDAYS[day.weekday()])
        if clock is None:
            continue
        candidate = _valid_wall_utc(day, clock, zone)
        if candidate > now.astimezone(timezone.utc):
            return candidate, "RECURRING"
    return None, "DEADLINE_UNAVAILABLE"


def charging_window_allows(windows: Mapping[str, Mapping[str, str]],
                           when: datetime, duration: timedelta,
                           site_time_zone: str) -> bool:
    """Only complete intervals inside a selected local weekday window count.

    Cross-midnight windows belong to their chosen start weekday. A missing
    window policy means no additional calendar restriction.
    """
    if not windows:
        return True
    if when.tzinfo is None or when.utcoffset() is None:
        raise ValueError("charging window requires aware instant")
    zone = ZoneInfo(site_time_zone)
    local_day = when.astimezone(zone).date()
    first = when.astimezone(timezone.utc)
    last = first + duration
    for day in (local_day - timedelta(days=1), local_day):
        window = windows.get(WEEKDAYS[day.weekday()])
        if window is None:
            continue
        start = _valid_wall_utc(day, window["start"], zone)
        end_day = day + timedelta(days=(window["end"] <= window["start"]))
        end = _valid_wall_utc(end_day, window["end"], zone)
        if start <= first and last <= end:
            return True
    return False


def qualified_price_policy_cap(
    cap: float | None, kind: str, level: float | None,
    currency: str | None, prices: Sequence[PriceSlot],
    first: datetime, deadline: datetime,
) -> tuple[float | None, str | None]:
    """Shared source-qualified upstream price policy, never a second planner.

    The original upstream Type1/Type2 strategy adjusts the *allowed rate*
    based on the last actually observed future quote, not a guessed spot.
    Returned 'error' is explicit; no caller may treat it as a zero price.
    """
    if kind == "off":
        return cap, None
    if kind not in ("type1", "type2") or cap is None:
        return None, "INVALID_PRICE_POLICY"
    future = [
        p for p in prices if p.end > first and p.start < deadline
        and p.currency == currency
    ]
    if not future:
        return None, "PRICE_SOURCE_UNAVAILABLE"
    last = max(future, key=lambda q: q.start)
    fraction = (level if level is not None else
                (50.0 if kind == "type1" else 90.0))
    if kind == "type1":
        threshold = cap * fraction / 100
        if last.effective_price_per_kwh < threshold:
            return threshold, None
        return cap, None
    last_price = last.effective_price_per_kwh
    calculated = (last_price * fraction / 100 if last_price >= 0
                  else last_price * (200 - fraction) / 100)
    return min(cap, calculated), None


def resolve_recurring_ready_by(
    anchor: datetime | None, now: datetime, repeat: str, site_time_zone: str,
    weekday_times: Mapping[str, str] | None = None,
) -> tuple[datetime | None, str]:
    """Resolve the next real wall-clock deadline without inventing DST instants.

    Recurrence is local to the HA site time zone; ambiguous or nonexistent
    upcoming wall times fail closed rather than silently shifting deadlines.
    """
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if repeat == "specific_days":
        return _next_specific_day(now, weekday_times or {}, site_time_zone)
    if anchor is None or anchor.tzinfo is None or anchor.utcoffset() is None:
        raise ValueError("Ready By anchor must be timezone-aware")
    if repeat == "none":
        return anchor, "ONE_OFF"
    if repeat not in ("daily", "weekly"):
        raise ValueError("unsupported Ready By repetition")
    zone = ZoneInfo(site_time_zone)
    local_anchor = anchor.astimezone(zone)
    local_now = now.astimezone(zone)
    day = max(local_anchor.date(), local_now.date())
    if repeat == "weekly":
        day += timedelta(days=(local_anchor.weekday() - day.weekday()) % 7)
    step = 1 if repeat == "daily" else 7
    for _ in range(370 if repeat == "daily" else 54):
        wall = datetime.combine(
            day, time(local_anchor.hour, local_anchor.minute,
                      local_anchor.second, local_anchor.microsecond)
        )
        first = wall.replace(tzinfo=zone, fold=0)
        second = wall.replace(tzinfo=zone, fold=1)
        # The two possible offsets differ on ambiguous and nonexistent times.
        # Reject the first upcoming invalid occurrence; do not shift by an
        # implicit hour or quietly skip a user's required departure.
        if first.utcoffset() != second.utcoffset():
            if first > local_now:
                return None, "DEADLINE_DST_UNRESOLVED"
        elif first > local_now and first >= local_anchor:
            return first, "RECURRING"
        day += timedelta(days=step)
    return None, "DEADLINE_UNAVAILABLE"


def resolve_asset_ready_by(asset: Mapping, now: datetime, site_time_zone: str | None):
    """Resolve saved intent through the existing calendar rule, without caching."""
    raw = asset.get("ready_by")
    anchor = datetime.fromisoformat(raw) if raw else None
    repeat = asset.get("ready_by_repeat", "none")
    if repeat == "none":
        return anchor, "ONE_OFF"
    return resolve_recurring_ready_by(
        anchor, now, repeat, site_time_zone, asset.get("ready_by_weekdays"),
    )


QUARTER = timedelta(minutes=15)
MODES = frozenset(("Automatic", "Solar", "Economy", "Ready By", "Force Charge", "Off"))


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("time must be timezone-aware")
    return value.astimezone(timezone.utc)


def _ceil_quarter(value: datetime) -> datetime:
    at = _utc(value)
    seconds = at.timestamp()
    return datetime.fromtimestamp(ceil(seconds / 900) * 900, timezone.utc)


def _quarter_coverage(slots: Sequence[PriceSlot | PowerLimitSlot],
                      quarters: Sequence[datetime]):
    """Index unique full-quarter coverage; overlaps and holes stay unknown."""
    covered = {}
    for row in slots:
        first = bisect_left(quarters, _utc(row.start))
        last = bisect_right(quarters, _utc(row.end) - QUARTER)
        for stamp in quarters[first:last]:
            covered[stamp] = row if stamp not in covered else None
    return covered


@dataclass(frozen=True)
class PlanAssessment:
    """Read-only result: a proposed schedule is not an observed charge session."""

    plan: ChargePlan
    reasons: Mapping[str, str]
    shortfall_kwh: Mapping[str, float | None]
    proposed_kwh: Mapping[str, float]
    coverage: Mapping[str, str]
    strategy: Mapping[str, str]
    economics: Mapping[str, object] | None = None
    effective_price_caps: Mapping[str, float] = field(default_factory=dict)


def missing_current_conversion(charger: Charger) -> bool:
    """Electrical conversion evidence shared by active and indicative planning."""
    return charger.control_kind == "variable_current" and any(
        value is None for value in (
            charger.phase_count, charger.voltage_v, charger.current_step_a,
            charger.min_current_a, charger.max_current_a,
        )
    )


def minimum_planning_power(charger: Charger) -> float:
    """AC energy planning floor; defaults are estimates, not wiring evidence.

    Existing configured minimum power remains the owner preference. An actual
    verified current grid may require rounding that minimum upward.
    Fixed on/off loads retain their configured fixed-power model.
    """
    if charger.control_kind == "on_off":
        return charger.rated_power_kw
    factor = (charger.voltage_v or NOMINAL_PHASE_VOLTAGE_V) * (charger.phase_count or NOMINAL_PHASE_COUNT) / 1000
    grid = charger.operating_grid()
    if grid is not None:
        return round(grid[0] * grid[3], 6)
    minimum = charger.min_current_a or MIN_AC_CURRENT_A
    target = max(MIN_AC_CURRENT_A * factor, minimum * factor,
                 charger.min_charging_power_kw or 0.0)
    if not missing_current_conversion(charger):
        steps = max(0, ceil((target / factor - minimum) / charger.current_step_a - 1e-9))
        target = (minimum + steps * charger.current_step_a) * factor
    return round(target, 6)


def _equivalent_energy(current, alternative, requests):
    """Treat a smaller rounding surplus as equal only for a complete energy goal."""
    for uid, value in current.proposed_kwh.items():
        candidate = alternative.proposed_kwh[uid]
        demand = requests[uid]
        if abs(candidate-value) < 1e-6:
            continue
        if (demand.remaining_grid_kwh is None
                or current.coverage[uid] != "COMPLETE"
                or candidate+1e-5 < demand.remaining_grid_kwh
                or candidate > value+1e-6):
            return False
    return True


def _run_count(candidate):
    """Count contiguous runs per Charger in the ordered plan."""
    last = {}
    runs = 0
    for row in candidate.plan.slots:
        if last.get(row.charger_uid) != row.start:
            runs += 1
        last[row.charger_uid] = row.end
    return runs


def _retained_continuity(candidate, requests, begin, continuing, preferred):
    """Compare already owned continuations, physical starts and prior quarters."""
    rows = {(row.charger_uid, row.asset_uid, row.start) for row in candidate.plan.slots}
    return (sum((uid, requests[uid].asset_uid, begin) in rows for uid in continuing),
            -_run_count(candidate), len(rows & preferred))


def _latest_ends(result, requests, begin):
    latest = dict.fromkeys(requests, begin)
    for row in result.plan.slots:
        latest[row.charger_uid] = max(latest[row.charger_uid], row.end)
    return latest


def _compare_alternative(current, alternative, *, ordinary_economics, requests,
                         comparable_cost, begin, continuing, preferred):
    """Select a better proposal without changing feasibility or granting authority."""
    covered = {uid for uid, value in current.coverage.items() if value == "COMPLETE"}
    alternative_covered = {uid for uid, value in alternative.coverage.items()
                           if value == "COMPLETE"}
    if (covered < alternative_covered
            and all(alternative.proposed_kwh.get(uid, 0) + 1e-6 >= value
                    for uid, value in current.proposed_kwh.items())):
        return alternative
    if not (ordinary_economics
            and all(value in ("COMPLETE", "NOT_REQUIRED") for value in current.coverage.values())
            and current.coverage == alternative.coverage
            and current.proposed_kwh.keys() == alternative.proposed_kwh.keys()
            and _equivalent_energy(current, alternative, requests)):
        return current

    original, proposed_cost = comparable_cost(current), comparable_cost(alternative)
    if original is None or proposed_cost is None or original[1] != proposed_cost[1]:
        return current
    if proposed_cost[0] < original[0]-1e-9:
        return alternative
    if not abs(proposed_cost[0]-original[0]) <= 1e-9:
        return current

    current_continuity = _retained_continuity(current, requests, begin, continuing, preferred)
    alternative_continuity = _retained_continuity(alternative, requests, begin, continuing, preferred)
    if alternative_continuity <= current_continuity:
        return current
    # Prefer an already owned run at equal cost and complete deadlines. A
    # speculative proposal must not delay completion merely to reduce starts.
    if alternative_continuity[0] > current_continuity[0]:
        return alternative
    original_ends = _latest_ends(current, requests, begin)
    if all(value <= original_ends[uid]
           for uid, value in _latest_ends(alternative, requests, begin).items()):
        return alternative
    return current


def compile_plan(
    controller: ChargeController,
    chargers: Mapping[str, Charger],
    demands: Sequence[ChargeDemand],
    now: datetime,
    *,
    mode: str = "Ready By",
    tariffs: Mapping[str, Sequence[PriceSlot]] | None = None,
    export_tariffs: Sequence[PriceSlot] | None = None,
    solar: Sequence[PowerLimitSlot] | None = None,
    binding: PowerEnvelope | None = None,
    horizon_hours: int = 48,
    reserved_slots: Sequence[PlannedChargeSlot] = (),
    charging_windows: Mapping[str, Mapping[str, Mapping[str, str]]] | None = None,
    site_time_zone: str | None = None,
    indicative_only: bool = False,
    continuing_assets: Mapping[str, str] | None = None,
    previous_slots: Sequence[PlannedChargeSlot] = (),
    _prefer_continuity: bool = False,
    _constrained_first: bool = False,
    _economic_order: tuple[str, ...] = (),
    _economic_current: bool = False,
    _recovery_ids: frozenset[str] = frozenset(),
) -> PlanAssessment:
    """Calculate one deterministic, bounded, non-actuating Controller proposal.

    Slots are UTC-aligned 15-minute intervals; the frontend converts to the
    actual HA local date (which may contain 92, 96 or 100 quarter-hours).
    Tariff slots must cover an entire interval and be unambiguous.  A binding
    source is a *hard* ceiling, including zero, expiry, holes and conflicts.
    Group capacity must be explicitly configured before any allocation.
    """
    at = _utc(now)
    if mode not in MODES:
        raise ValueError("unsupported mode")
    if not isinstance(horizon_hours, int) or not 1 <= horizon_hours <= 48:
        raise ValueError("horizon must be 1..48 hours")
    if binding is not None and binding.authority != "binding":
        raise ValueError("advisory capacity is not a physical binding ceiling")
    # Comparing nominal prices in different currencies creates a false
    # financial optimization; one Charger needs one actual currency basis.
    if tariffs is not None:
        for charger_id, prices in tariffs.items():
            if len({price.currency for price in prices}) > 1:
                raise ValueError(f"mixed tariff currencies for charger {charger_id}")

    reasons: dict[str, str] = {}
    shortfall: dict[str, float | None] = {}
    coverage: dict[str, str] = {}
    strategy: dict[str, str] = {}
    proposed: dict[str, float] = {}
    effective_price_caps: dict[str, float] = {}
    allocations: list[PlannedChargeSlot] = []
    boostable = {}
    ends = at + timedelta(hours=horizon_hours)
    begin = _ceil_quarter(at)
    intervals: list[datetime] = []
    cursor = begin
    while cursor + QUARTER <= ends:
        intervals.append(cursor)
        cursor += QUARTER

    # Normalize each shared source once for this bounded plan. Key by
    # object identity: equal local wall times may have different DST folds.
    source_indexes = {}
    def indexed(rows):
        key = id(rows)
        if key not in source_indexes:
            source_indexes[key] = (rows, _quarter_coverage(rows, intervals))
        return source_indexes[key][1]

    binding_index = indexed(binding.slots) if binding is not None else {}
    solar_index = indexed(solar or ())
    export_index = indexed(export_tariffs) if export_tariffs else {}
    binding_start = _utc(binding.issued_at) if binding is not None else None
    binding_end = _utc(binding.valid_until) if binding is not None else None
    grids = {}
    group_cap = controller.max_group_power_kw
    if group_cap is None:
        group_cap = sum(row.rated_power_kw for row in chargers.values())

    used_kw: dict[datetime, float] = {}
    used_phase_a: dict[datetime, dict[str, float]] = {}
    used_circuit_a: dict[datetime, dict[str, float]] = {}
    active: dict[datetime, set[str]] = {}
    seen: set[str] = set()
    # Forecast scenarios run AFTER the live proposal: its existing physical
    # allocations consume capacity but cannot be changed by a hypothetical EV.
    # This is still the ONE planning engine, never a second executable plan.
    for locked in reserved_slots:
        start = _utc(locked.start)
        if start not in intervals or _utc(locked.end) != start + QUARTER:
            continue
        owner = chargers.get(locked.charger_uid)
        if owner is None:
            raise ValueError("reserved charger is unknown")
        used_kw[start] = used_kw.get(start, 0.0) + locked.power_kw
        active.setdefault(start, set()).add(locked.charger_uid)
        current = locked.current_a if owner.control_kind == "variable_current" else owner.fixed_current_a
        if current is not None:
            for phase in owner.phase_ids:
                phases = used_phase_a.setdefault(start, {})
                phases[phase] = phases.get(phase, 0.0) + current
            if owner.circuit_id:
                circuits = used_circuit_a.setdefault(start, {})
                circuits[owner.circuit_id] = circuits.get(owner.circuit_id, 0.0) + current
    reserved_kw = dict(used_kw)

    def marginal_rate(stamp, power, already_reserved, quote):
        """Expected incremental kWh value; never a physical reservation."""
        if quote is None:
            return None
        source = solar_index.get(stamp) if mode == "Automatic" else None
        solar_kw = min(power, max(0.0, source.max_charging_kw-already_reserved)) if source else 0.0
        if solar_kw <= 1e-9:
            return quote.effective_price_per_kwh, 0.0
        export = export_index.get(stamp)
        if export is None or (export.currency, export.basis) != (quote.currency, quote.basis):
            return None
        blended = (solar_kw*export.effective_price_per_kwh
                   + (power-solar_kw)*quote.effective_price_per_kwh)/power
        return blended, solar_kw

    def priority_deadline(demand):
        return (-demand.priority, _utc(demand.ready_by) if demand.ready_by
                else datetime.max.replace(tzinfo=timezone.utc))

    def flexibility(demand):
        deadline = _utc(demand.ready_by) if demand.ready_by and mode != "Force Charge" else ends
        earliest = _utc(demand.not_before) if demand.not_before else begin
        window = (charging_windows or {}).get(demand.charger_uid)
        return sum(
            earliest <= stamp and stamp + QUARTER <= deadline
            and (not window or charging_window_allows(window, stamp, QUARTER, site_time_zone))
            for stamp in intervals
        )

    def constrained_order(demand):
        # Keep explicit priority/deadline ahead of resource allocation.
        # Economy can test scarce cheap capacity against a larger energy
        # reservation first, without a second scheduling algorithm.
        charger = chargers.get(demand.charger_uid)
        power = minimum_planning_power(charger) if charger and mode == "Economy" else 0
        return (*priority_deadline(demand), flexibility(demand), -power,
                demand.charger_uid or "", demand.asset_uid)

    ranked = sorted(demands, key=constrained_order if _constrained_first else lambda d: (
        *priority_deadline(d), d.charger_uid or "", d.asset_uid,
    ))
    if _economic_order:
        order_index = {uid: index for index, uid in enumerate(_economic_order)}
        ranked.sort(key=lambda d: (-d.priority, order_index[d.charger_uid]))
    continuing = {d.charger_uid for d in ranked
                  if (continuing_assets or {}).get(d.charger_uid) == d.asset_uid}
    # Previous proposals are hints, never reservations or authority.
    preferred = {(row.charger_uid, row.asset_uid, row.start)
                 for row in previous_slots if begin <= row.start < ends}
    for demand in ranked:
        uid = demand.charger_uid
        if not uid or uid not in chargers:
            raise ValueError("demand must reference an existing charger")
        if uid in seen:
            raise ValueError("duplicate charging request for one physical charger")
        seen.add(uid)
        charger = chargers[uid]
        if charger.controller_uid != controller.uid:
            raise ValueError("charger belongs to another Controller")
        proposed[uid] = 0.0
        if mode == "Off":
            reasons[uid] = "OFF"
            strategy[uid] = "Off"
            shortfall[uid] = demand.remaining_grid_kwh
            coverage[uid] = "NOT_REQUIRED"
            continue
        if (demand.remaining_grid_kwh is None
                and demand.remaining_duration_minutes is None
                and demand.remaining_budget_amount is None):
            reasons[uid] = "DEMAND_UNKNOWN"
            shortfall[uid] = None
            coverage[uid] = "UNAVAILABLE"
            continue
        if demand.remaining_grid_kwh == 0 or demand.remaining_budget_amount == 0:
            reasons[uid] = "TARGET_MET"
            shortfall[uid] = 0.0
            coverage[uid] = "NOT_REQUIRED"
            continue
        if demand.ready_by is None and mode == "Ready By":
            reasons[uid] = "DEADLINE_UNKNOWN"
            shortfall[uid] = demand.remaining_grid_kwh
            coverage[uid] = "UNAVAILABLE"
            continue
        # Economy, Solar and Automatic can plan to the bounded horizon when
        # no departure is configured. Force Charge explicitly ignores a later
        # deadline, but NEVER the electrical or evidence limits.
        deadline = (
            _utc(demand.ready_by)
            if demand.ready_by is not None and mode != "Force Charge"
            else ends
        )
        if deadline <= begin:
            reasons[uid] = "DEADLINE_PASSED"
            shortfall[uid] = demand.remaining_grid_kwh
            coverage[uid] = "UNAVAILABLE"
            continue
        if not isfinite(charger.rated_power_kw) or charger.rated_power_kw <= 0:
            reasons[uid] = "CHARGER_CAPABILITY_UNQUALIFIED"
            shortfall[uid] = demand.remaining_grid_kwh
            coverage[uid] = "UNAVAILABLE"
            continue
        if (
            charger.control_kind == "on_off"
            and demand.max_power_kw is not None
            and demand.max_power_kw + 1e-9 < charger.rated_power_kw
        ):
            # A full-power fixed-slot proposal would exceed the asset cap.
            # Variable-current control needs separately verified voltage,
            # phase, min/max and setpoint readback before it can be accepted.
            reasons[uid] = "ASSET_POWER_LIMIT_REQUIRES_VERIFIED_MODULATION"
            shortfall[uid] = demand.remaining_grid_kwh
            coverage[uid] = "UNAVAILABLE"
            continue
        # A verified adjustable charger can propose stepped current, never a
        # fictitious fractional on/off switch. Unknown wiring remains unavailable.
        adjustable = charger.control_kind == "variable_current"
        incomplete_current = missing_current_conversion(charger)
        grid = grids[uid] = charger.operating_grid()
        if adjustable and not incomplete_current and grid is None:
            reasons[uid] = "INSUFFICIENT_CAPACITY_OR_TIME"
            shortfall[uid] = demand.remaining_grid_kwh
            coverage[uid] = "INCOMPLETE"
            continue
        # Only nonbinding previews may use default AC minimum assumptions
        # without conversion, where no declared phase/circuit constraint requires A.
        minimum_kw = minimum_planning_power(charger)
        recovery = uid in _recovery_ids and adjustable and not incomplete_current
        # Only sustained observed draw at a qualified setpoint can raise
        # the conservative energy forecast for the optional economic trial.
        economic_draw = (_economic_current and adjustable and not recovery
                         and not demand.continuous_charging and not incomplete_current and not indicative_only
                         and demand.remaining_grid_kwh is not None
                         and demand.observed_session_draw_kw is not None
                         and demand.observed_draw_setpoint_kw is not None
                         and min(demand.observed_session_draw_kw,
                                 demand.observed_draw_setpoint_kw) > minimum_kw+1e-6)
        conservative = (adjustable and not recovery and not economic_draw and mode != "Force Charge"
                        and demand.remaining_grid_kwh is not None
                        and demand.remaining_budget_amount is None
                        and demand.remaining_duration_minutes is None)
        estimate_kw = bool(indicative_only and incomplete_current
                           and controller.phase_limits_a is None and not charger.circuit_id)
        if incomplete_current and not estimate_kw:
            reasons[uid] = "VARIABLE_CURRENT_CAPABILITY_UNVERIFIED"
            shortfall[uid] = demand.remaining_grid_kwh
            coverage[uid] = "UNAVAILABLE"
            continue
        if controller.phase_limits_a is not None and (
            not charger.phase_ids or charger.voltage_v is None
            or any(p not in controller.phase_limits_a for p in charger.phase_ids)
            or (not adjustable and charger.fixed_current_a is None)
        ):
            reasons[uid] = "PHASE_WIRING_UNVERIFIED"
            shortfall[uid] = demand.remaining_grid_kwh
            coverage[uid] = "UNAVAILABLE"
            continue
        if charger.circuit_id and charger.circuit_limit_a is None:
            reasons[uid] = "CIRCUIT_LIMIT_UNVERIFIED"
            shortfall[uid] = demand.remaining_grid_kwh
            coverage[uid] = "UNAVAILABLE"
            continue
        # Upstream v2.6.1 price policies are Asset-owned preferences,
        # interpreted by the ONE 15-min Controller planner. A price limit
        # never invents a currency or source interval.
        effective_cap, price_policy_error = qualified_price_policy_cap(
            demand.maximum_price_per_kwh, demand.opportunistic_kind,
            demand.opportunistic_level_pct, demand.price_currency,
            (tariffs or {}).get(uid, ()), begin, deadline,
        )
        if price_policy_error:
            reasons[uid] = price_policy_error
            shortfall[uid] = demand.remaining_grid_kwh
            coverage[uid] = "UNAVAILABLE"
            continue
        if effective_cap is not None:
            effective_price_caps[uid] = effective_cap

        def expected_power(reserved):
            # A qualified observation affects energy feasibility and cost,
            # never the electrical/phase/circuit reservation or command ceiling.
            # A curtailed setpoint does not establish draw at higher current.
            if (demand.observed_session_draw_kw is not None
                    and (demand.observed_draw_setpoint_kw is None
                         or reserved <= demand.observed_draw_setpoint_kw+1e-6)):
                return min(reserved, demand.observed_session_draw_kw)
            return reserved

        tariff_index = indexed((tariffs or {}).get(uid, ()))
        possible = []
        economic_rates = {}
        blocked_price = set()
        low_price_eligible = set()
        missing_price = False
        missing_solar = False
        missing_binding = False
        outside_window = False
        earliest = _utc(demand.not_before) if demand.not_before is not None else None
        window = (charging_windows or {}).get(uid)
        for slot in intervals:
            finish = slot + QUARTER
            if window:
                if not site_time_zone:
                    raise ValueError("charging window requires site time zone")
                if not charging_window_allows(window, slot, QUARTER, site_time_zone):
                    outside_window = True
                    continue
            if (finish > deadline or
                    earliest is not None and slot < earliest):

                continue
            # An unselected site ceiling is not an invented electrical limit.
            # Each charger rating, parallelism and selected binding still apply.
            cap = group_cap
            if binding is not None:
                if (binding_start > slot or binding_end < finish):
                    missing_binding = True
                    continue
                bound = binding_index.get(slot)
                if bound is None:
                    missing_binding = True
                    continue
                cap = min(cap, bound.max_charging_kw)
            if mode == "Solar":
                source = solar_index.get(slot)
                if source is None:
                    missing_solar = True
                    continue
                cap = min(cap, source.max_charging_kw)
            # Existing reservations can include this exact physical owner.
            # Never allocate a second charge to a reserved charger.
            if uid in active.get(slot, ()) or len(active.get(slot, ())) >= controller.max_parallel:
                continue
            remaining_kw = cap - used_kw.get(slot, 0.0)
            if demand.max_power_kw is not None:
                remaining_kw = min(remaining_kw, demand.max_power_kw)
            phases = charger.phase_ids
            if estimate_kw:
                # Unknown physical capability never justifies a rated-power
                # forecast. Use the same conservative minimum and skip slots
                # where the actual declared ceilings cannot accommodate it.
                power = minimum_kw
                current = None
                if power > min(remaining_kw, charger.rated_power_kw,
                               charger.max_charging_power_kw or charger.rated_power_kw) + 1e-9:
                    continue
            elif adjustable:
                first, last, step, factor = grid
                current_cap = min(last, remaining_kw / factor)
                if controller.phase_limits_a is not None:
                    current_cap = min(current_cap, *(
                        controller.phase_limits_a[p] - used_phase_a.get(slot, {}).get(p, 0)
                        for p in phases
                    ))
                if charger.circuit_id:
                    current_cap = min(
                        current_cap, charger.circuit_limit_a
                        - used_circuit_a.get(slot, {}).get(charger.circuit_id, 0)
                    )
                if conservative:
                    current_cap = min(current_cap, minimum_kw / factor)
                elif economic_draw:
                    current_cap = min(current_cap, min(demand.observed_session_draw_kw,
                                                      demand.observed_draw_setpoint_kw) / factor)
                if current_cap + 1e-9 < first:
                    continue
                current = round(first + floor((current_cap - first) / step + 1e-9) * step, 6)
                power = round(current * factor, 6)
            else:
                power = charger.rated_power_kw
                current = charger.fixed_current_a
                if power > remaining_kw + 1e-9:
                    continue
                if controller.phase_limits_a is not None and any(
                    used_phase_a.get(slot, {}).get(p, 0) + current >
                    controller.phase_limits_a[p] + 1e-9 for p in phases
                ):
                    continue
                if charger.circuit_id and (
                    current is None or used_circuit_a.get(slot, {}).get(
                        charger.circuit_id, 0
                    ) + current > charger.circuit_limit_a + 1e-9
                ):
                    continue
            tariff = tariff_index.get(slot)
            if mode == "Economy" and tariff is None:
                missing_price = True
                continue
            if demand.remaining_budget_amount is not None:
                if (tariff is None or tariff.basis != "effective"
                        or tariff.currency != demand.budget_currency):
                    missing_price = True
                    continue
            rate = tariff.effective_price_per_kwh if tariff is not None else None
            if (effective_cap is not None
                    or demand.low_price_trigger_per_kwh is not None):
                if tariff is None or tariff.currency != demand.price_currency:
                    missing_price = True
                    continue
                if effective_cap is not None and rate > effective_cap + 1e-9:
                    blocked_price.add(slot)
                if (demand.low_price_trigger_per_kwh is not None
                        and rate <= demand.low_price_trigger_per_kwh + 1e-9):
                    low_price_eligible.add(slot)
            if mode == "Automatic":
                available_solar = solar_index.get(slot)
                solar_covers = (
                    available_solar is not None
                    and used_kw.get(slot, 0.0) + power
                    <= available_solar.max_charging_kw + 1e-9
                )
                valuation = (marginal_rate(slot, expected_power(power),
                                           used_kw.get(slot, 0.0), tariff)
                             if export_index and demand.remaining_budget_amount is None else None)
                if valuation is not None:
                    marginal, _ = valuation
                    economic_rates[slot] = marginal
                    key = (-1 if marginal < 0 else 1, marginal)
                    chosen_strategy = ("solar" if solar_covers else
                                       "negative_tariff" if rate < 0 else "economy")
                elif rate is not None and rate < 0:
                    key, chosen_strategy = (-1, rate), "negative_tariff"
                elif solar_covers:
                    key, chosen_strategy = (0, 0.0), "solar"
                elif rate is not None:
                    key, chosen_strategy = (1, rate), "economy"
                else:
                    key, chosen_strategy = (2, 0.0), "ready_by_fallback"
            elif mode == "Economy":
                key, chosen_strategy = (0, rate), "economy"
            else:
                key, chosen_strategy = (0, 0.0), mode
            if recovery:
                # Never defer an already endangered goal merely for a cheaper
                # later quarter. Existing ceilings and user windows still bind.
                key, chosen_strategy = (0, 0.0), "deadline_recovery"
            possible.append((key, slot, chosen_strategy, power, current, rate))
        possible.sort(key=lambda item: (
            item[0],
            0 if not _prefer_continuity or (
                uid in continuing and item[1] == begin
                or (uid, demand.asset_uid, item[1]) in preferred) else 1,
            item[1]))
        urgent_kwh = max(
            demand.minimum_priority_kwh, demand.low_soc_priority_kwh,
        )
        if demand.continuous_charging:
            # Select one real feasible price/SoC-compliant consecutive run.
            # A minimum-SoC override may use expensive early quarters ONLY
            # until the separately measured minimum energy is reached.
            if demand.remaining_budget_amount is not None:
                reasons[uid] = "CONTINUOUS_BUDGET_REQUIRES_FINITE_TIME"
                shortfall[uid] = None
                coverage[uid] = "UNAVAILABLE"
                continue
            chronological = sorted(possible, key=lambda item: item[1])
            best = None
            for index in range(len(chronological)):
                segment = []
                energy, minutes, cost, priority = 0.0, 0, 0.0, 0
                for item in chronological[index:]:
                    _, stamp, _, power, _, rate = item
                    if segment and stamp != segment[-1][1] + QUARTER:
                        break
                    if (stamp in blocked_price
                            and energy + 1e-9 >= urgent_kwh
                            and not (stamp == begin
                                     and stamp in low_price_eligible)):
                        break
                    segment.append(item)
                    energy += expected_power(power) / 4
                    minutes += 15
                    cost += economic_rates.get(stamp, rate if rate is not None else 0) * expected_power(power) / 4
                    priority += item[0][0]
                    reached = (
                        minutes >= demand.remaining_duration_minutes
                        if demand.remaining_duration_minutes is not None
                        else energy + 1e-9 >= demand.remaining_grid_kwh
                    )
                    if reached:
                        candidate = (priority,
                                     0 if segment[0][1] == begin
                                     and begin in low_price_eligible else 1,
                                     round(cost, 8), segment[0][1],
                                     tuple(segment))
                        if best is None or candidate[:4] < best[:4]:
                            best = candidate
                        break
            if best is None:
                reasons[uid] = "CONTIGUOUS_WINDOW_UNAVAILABLE"
                shortfall[uid] = demand.remaining_grid_kwh
                coverage[uid] = "INCOMPLETE"
                continue
            possible = list(best[4])
        else:
            # Minimum SoC and a separate low-SoC trigger must be delivered
            # as early as possible; their energy is strictly bounded by
            # actual remaining target energy. Remaining demand respects
            # the explicit user price limit and cheapest global allocation.
            priority_rows = []
            used = set()
            critical_delivered = 0.0
            for item in sorted(possible, key=lambda x: x[1]):
                if critical_delivered + 1e-9 >= urgent_kwh:
                    break
                priority_rows.append(item)
                used.add(item[1])
                critical_delivered += expected_power(item[3]) / 4
            start_low = next((
                item for item in possible
                if item[1] == begin and item[1] in low_price_eligible
                and item[1] not in used
            ), None)
            if start_low is not None:
                priority_rows.append(start_low)
                used.add(start_low[1])
            possible = priority_rows + [
                item for item in possible
                if item[1] not in used and item[1] not in blocked_price
            ]
        chosen = []
        delivered = 0.0
        budget_consumed = 0.0
        budget_time_available = (
            24 * 60 if demand.budget_remaining_minutes is None
            else demand.budget_remaining_minutes
        )
        for _, slot, selected_mode, power, current, rate in possible:
            if demand.remaining_budget_amount is not None:
                if (len(chosen) + 1) * 15 > budget_time_available + 1e-9:
                    break
                # A complete quarter must fit the remaining positive spend.
                # Negative tariffs never give unlimited credit or permission.
                if (rate is None or rate < 0 and not isfinite(rate)):
                    continue
                charge_cost = max(0.0, rate) * power / 4
                if budget_consumed + charge_cost > demand.remaining_budget_amount + 1e-9:
                    continue
                budget_consumed += charge_cost
            if demand.remaining_duration_minutes is not None:
                if len(chosen) * 15 >= demand.remaining_duration_minutes:
                    break
            elif (demand.remaining_budget_amount is None
                    and delivered + 1e-9 >= demand.remaining_grid_kwh):
                break
            if economic_draw and not demand.continuous_charging:
                # Last quarter: use the smallest verified grid step that
                # covers the residual, instead of buying needless energy.
                first, _, step, factor = grid
                required_kw = max(0.0, demand.remaining_grid_kwh-delivered)*4
                reduced = round(first + max(0, ceil(
                    (required_kw/factor-first)/step-1e-9))*step, 6)
                if reduced < current:
                    current, power = reduced, round(reduced*factor, 6)
            chosen.append((slot, selected_mode, power, current))
            delivered += expected_power(power) / 4
        chosen.sort(key=lambda item: item[0])
        strategy[uid] = ",".join(sorted({method for _, method, _, _ in chosen})) if chosen else mode
        for slot, method, power, current in chosen:
            if conservative and not indicative_only and not incomplete_current:
                boostable[(uid, slot)] = (demand, method)
            allocations.append(PlannedChargeSlot(
                charger_uid=uid, asset_uid=demand.asset_uid, start=slot,
                end=slot + QUARTER, power_kw=power,
                current_a=current if adjustable else None, strategy=method,
                planning_power_kw=(expected_power(power)
                                   if expected_power(power) < power-1e-9 else None),
            ))
            active.setdefault(slot, set()).add(uid)
            used_kw[slot] = used_kw.get(slot, 0.0) + power
            if current is not None:
                phases_used = used_phase_a.setdefault(slot, {})
                for phase in phases:
                    phases_used[phase] = phases_used.get(phase, 0) + current
                if charger.circuit_id:
                    circuits = used_circuit_a.setdefault(slot, {})
                    circuits[charger.circuit_id] = (
                        circuits.get(charger.circuit_id, 0) + current
                    )
        proposed[uid] = round(delivered, 5)
        shortfall[uid] = (
            round(max(0.0, demand.remaining_grid_kwh - delivered), 5)
            if demand.remaining_grid_kwh is not None else None
        )
        completed = (
            budget_consumed + 1e-9 >= demand.remaining_budget_amount
            if demand.remaining_budget_amount is not None
            else len(chosen) * 15 >= demand.remaining_duration_minutes
            if demand.remaining_duration_minutes is not None
            else delivered + 1e-9 >= demand.remaining_grid_kwh
        )
        if completed:
            reasons[uid] = "PROPOSED"
            coverage[uid] = "COMPLETE"
        else:
            reasons[uid] = (
                "BUDGET_DURATION_SAFETY_LIMIT" if (
                    demand.remaining_budget_amount is not None
                    and len(chosen) * 15 + 15 > budget_time_available
                    and budget_consumed + 1e-9 < demand.remaining_budget_amount)
                else "BINDING_CAPACITY_UNAVAILABLE" if missing_binding
                else "SOLAR_UNAVAILABLE" if mode == "Solar" and missing_solar
                else "BUDGET_EFFECTIVE_TARIFF_UNAVAILABLE" if (
                    demand.remaining_budget_amount is not None and missing_price)
                else "PRICE_UNAVAILABLE" if (
                    mode == "Economy" and missing_price
                    and demand.maximum_price_per_kwh is None
                    and demand.low_price_trigger_per_kwh is None)
                else "PRICE_SOURCE_UNAVAILABLE" if missing_price
                else "PRICE_LIMIT_BLOCKED" if blocked_price
                else "CHARGING_WINDOW_LIMITED" if outside_window
                else "INSUFFICIENT_CAPACITY_OR_TIME"
            )
            coverage[uid] = "INCOMPLETE"

    # All minimum allocations and existing reservations have been accounted
    # for before spending any residual capacity. Boost only selected energy
    # quarters, without dropping fallback time or inflating expected kWh.
    for index, row in enumerate(allocations):
        selected = boostable.get((row.charger_uid, row.start))
        if selected is None:
            continue
        demand, method = selected
        charger = chargers[row.charger_uid]
        stamp, finish = row.start, row.end
        grid = grids[row.charger_uid]
        if grid is None:
            continue
        first, last, step, factor = grid
        cap = group_cap
        if binding is not None:
            bound = binding_index.get(stamp)
            if bound is None or binding_start > stamp or binding_end < finish:
                continue
            cap = min(cap, bound.max_charging_kw)
        if mode == "Solar" or method == "solar":
            source = solar_index.get(stamp)
            if source is None:
                continue
            cap = min(cap, source.max_charging_kw)
        remaining = max(0.0, cap - used_kw[stamp]) + row.power_kw
        limit = remaining
        if demand.max_power_kw is not None:
            limit = min(limit, demand.max_power_kw)
        amp_cap = min(last, limit / factor)
        if controller.phase_limits_a is not None:
            amp_cap = min(amp_cap, *(
                controller.phase_limits_a[phase] -
                used_phase_a.get(stamp, {}).get(phase, 0) + row.current_a
                for phase in charger.phase_ids
            ))
        if charger.circuit_id:
            amp_cap = min(amp_cap, charger.circuit_limit_a -
                          used_circuit_a.get(stamp, {}).get(charger.circuit_id, 0)
                          + row.current_a)
        if amp_cap + 1e-9 < first:
            continue
        current = round(first + floor((amp_cap - first) / step + 1e-9) * step, 6)
        if current <= row.current_a + 1e-6:
            continue
        power = round(current * factor, 6)
        delta = current - row.current_a
        used_kw[stamp] += power - row.power_kw
        for phase in charger.phase_ids:
            phase_usage = used_phase_a.setdefault(stamp, {})
            phase_usage[phase] = phase_usage.get(phase, 0) + delta
        if charger.circuit_id:
            circuits = used_circuit_a.setdefault(stamp, {})
            circuits[charger.circuit_id] = circuits.get(charger.circuit_id, 0) + delta
        allocations[index] = replace(row, power_kw=power, current_a=current,
                                     planning_power_kw=row.expected_power_kw)

    allocations.sort(key=lambda s: (s.start, s.charger_uid))
    signature = "|".join((
        controller.uid, mode,
        *((repr(binding),) if binding is not None else ()),
        *(f"locked:{s.charger_uid}:{s.start.isoformat()}:{s.power_kw}:{s.current_a}"
          for s in reserved_slots),
        *(
            f"{s.charger_uid}:{s.start.isoformat()}:{s.power_kw}:{s.current_a}:{s.planning_power_kw}:{s.strategy}"
            for s in allocations
        ),
        *(f"{uid}:{reasons[uid]}:{strategy.get(uid, '')}" for uid in sorted(reasons)),
    ))
    revision = sha256(signature.encode("utf-8")).hexdigest()[:16]
    plan = ChargePlan(
        controller_uid=controller.uid,
        revision=revision,
        generated_at=at,
        status=(
            "proposed" if allocations or mode == "Off"
            or (reasons and all(reason == "TARGET_MET" for reason in reasons.values()))
            else "unavailable"
        ),
        slots=tuple(allocations),
    )
    assessment = PlanAssessment(
        plan=plan,
        reasons=reasons,
        shortfall_kwh=shortfall,
        proposed_kwh=proposed,
        coverage=coverage,
        strategy=strategy,
        effective_price_caps=effective_price_caps,
    )
    # Compare whole-site proposals, not just the first charger in ID/deadline
    # order. Every alternative uses the same admission and allocation code;
    # deadlines stay hard constraints even when processing order changes.
    ordinary_economics = (mode in ("Economy", "Automatic") and not _recovery_ids
                          and bool(ranked)
                          and all(d.minimum_priority_kwh == 0 and d.low_soc_priority_kwh == 0
                                  and d.low_price_trigger_per_kwh is None
                                  and d.remaining_budget_amount is None for d in ranked))
    economic_compare = (ordinary_economics
                        and all(value in ("COMPLETE", "NOT_REQUIRED") for value in coverage.values()))

    def comparable_cost(candidate):
        total, bases, solar_energy = 0.0, set(), 0.0
        by_quarter = {}
        for row in candidate.plan.slots:
            quote = indexed((tariffs or {}).get(row.charger_uid, ())).get(row.start)
            if mode == "Solar":
                # Solar-only is valued by foregone export, never import.
                quote = export_index.get(row.start)
            if quote is None:
                return None
            bases.add((quote.currency, quote.basis))
            by_quarter.setdefault(row.start, []).append((row.expected_power_kw, quote))
        for stamp, rows in by_quarter.items():
            power = sum(value for value, _ in rows)
            source = solar_index.get(stamp) if mode == "Automatic" else None
            available = max(0.0, source.max_charging_kw-reserved_kw.get(stamp, 0.0)) if source else 0.0
            if mode == "Solar":
                # The ordinary allocator already ensures qualified surplus
                # for each reservation. The export quote is the marginal
                # value of the full planned draw in this explicit mode.
                total += sum(value/4 * quote.effective_price_per_kwh for value, quote in rows)
                solar_energy += power/4
            elif available > 1e-9:
                # Shared solar belongs to the site quarter, not whichever
                # charger ID happens to sort first. Distinct import rates
                # would need qualified source attribution, not an arbitrary split.
                rates = {(quote.currency, quote.basis, quote.effective_price_per_kwh)
                         for _, quote in rows}
                if len(rates) != 1:
                    return None
                value = marginal_rate(stamp, power, reserved_kw.get(stamp, 0.0), rows[0][1])
                if value is None:
                    return None
                rate, solar_kw = value
                total += power/4 * rate
                solar_energy += solar_kw/4
            else:
                total += sum(value/4 * quote.effective_price_per_kwh for value, quote in rows)
        return (total, next(iter(bases)), solar_energy) if len(bases) == 1 else None

    baseline = assessment
    trials = 1
    requests = {d.charger_uid: d for d in ranked}

    if not _constrained_first and (economic_compare or
            any(value == "INCOMPLETE" for value in coverage.values())):
        orders = [sorted(ranked, key=constrained_order)]
        if len(ranked) > 1 and ordinary_economics and (economic_compare or any(
                value == "INCOMPLETE" for value in coverage.values())):
            # Scarce time windows can deserve earlier allocation even when
            # another equal-priority asset has an earlier absolute deadline.
            orders.append(sorted(ranked, key=lambda demand: (
                -demand.priority, flexibility(demand),
                *priority_deadline(demand)[1:], demand.charger_uid, demand.asset_uid)))
        if ordinary_economics:
            def economic_order(demand):
                charger = chargers[demand.charger_uid]
                power = minimum_planning_power(charger)
                if demand.observed_session_draw_kw is not None:
                    power = min(power, demand.observed_session_draw_kw)
                # A scarce cheap quarter saves more on larger expected energy.
                # Never change explicit priority; actual per-owner deadlines
                # and windows are still checked during every allocation.
                return (-demand.priority, -power, *priority_deadline(demand)[1:],
                        demand.charger_uid, demand.asset_uid)

            orders.append(sorted(ranked, key=economic_order))
            # A concrete three-owner counterexample defeats deadline,
            # scarcity and high-power orderings. For small contended groups
            # test every priority-respecting order (at most six total).
            # Larger groups keep bounded heuristic trials; no factorial
            # expansion or separate executable solver.
            contended = (controller.max_parallel < len(ranked)
                         or sum(chargers[d.charger_uid].rated_power_kw for d in ranked) > group_cap+1e-9
                         or bool(reserved_slots or binding or controller.phase_limits_a or solar)
                         or any(chargers[d.charger_uid].circuit_id for d in ranked))
            if 2 <= len(ranked) <= 3 and contended:
                orders.extend(order for order in permutations(ranked)
                              if all(a.priority >= b.priority for a, b in zip(order, order[1:])))
        evaluated = {tuple(d.charger_uid for d in ranked)}
        for order in orders:
            signature = tuple(d.charger_uid for d in order)
            if signature in evaluated:
                continue
            evaluated.add(signature)
            trials += 1
            alternative = compile_plan(
                controller, chargers, demands, now, mode=mode, tariffs=tariffs,
                solar=solar, export_tariffs=export_tariffs, binding=binding, horizon_hours=horizon_hours,
                reserved_slots=reserved_slots, charging_windows=charging_windows,
                site_time_zone=site_time_zone, indicative_only=indicative_only,
                _constrained_first=True, _economic_order=signature,
                _recovery_ids=_recovery_ids,
            )
            assessment = _compare_alternative(
                assessment, alternative, ordinary_economics=ordinary_economics,
                requests=requests, comparable_cost=comparable_cost, begin=begin,
                continuing=continuing, preferred=preferred,
            )
        if (ordinary_economics and not indicative_only and (continuing or preferred)
                and all(value in ("COMPLETE", "NOT_REQUIRED") for value in assessment.coverage.values())):
            # One bounded stability trial. No locked future grants and no
            # bypass of the ordinary physical admission or price checks.
            order = tuple(d.charger_uid for d in sorted(ranked, key=lambda d: (
                -d.priority, d.charger_uid not in continuing, *priority_deadline(d)[1:],
                d.charger_uid, d.asset_uid)))
            trials += 1
            alternative = compile_plan(
                controller, chargers, demands, now, mode=mode, tariffs=tariffs,
                solar=solar, export_tariffs=export_tariffs, binding=binding,
                horizon_hours=horizon_hours, reserved_slots=reserved_slots,
                charging_windows=charging_windows, site_time_zone=site_time_zone,
                continuing_assets=continuing_assets, previous_slots=previous_slots,
                _constrained_first=True, _economic_order=order,
                _prefer_continuity=True,
            )
            assessment = _compare_alternative(
                assessment, alternative, ordinary_economics=ordinary_economics,
                requests=requests, comparable_cost=comparable_cost, begin=begin,
                continuing=continuing, preferred=preferred,
            )
        if (ordinary_economics and not indicative_only and any(
                d.remaining_grid_kwh is not None and not d.continuous_charging
                and d.observed_session_draw_kw is not None
                and d.observed_draw_setpoint_kw is not None
                and min(d.observed_session_draw_kw, d.observed_draw_setpoint_kw)
                    > minimum_planning_power(chargers[d.charger_uid])+1e-6
                and chargers[d.charger_uid].control_kind == "variable_current"
                for d in ranked)):
            # Bound work to one extra verified-draw trial, preserving every
            # constraint and accepting it only at equivalent service quality.
            trials += 1
            alternative = compile_plan(
                controller, chargers, demands, now, mode=mode, tariffs=tariffs,
                solar=solar, export_tariffs=export_tariffs, binding=binding, horizon_hours=horizon_hours,
                reserved_slots=reserved_slots, charging_windows=charging_windows,
                site_time_zone=site_time_zone, indicative_only=False,
                _constrained_first=True,
                _economic_order=tuple(d.charger_uid for d in ranked),
                _economic_current=True,
            )
            assessment = _compare_alternative(
                assessment, alternative, ordinary_economics=ordinary_economics,
                requests=requests, comparable_cost=comparable_cost, begin=begin,
                continuing=continuing, preferred=preferred,
            )
    # Reuse the same planner once for endangered energy deadlines. A higher
    # verified setpoint is a recovery request, not proof of battery draw.
    if not _recovery_ids and not _constrained_first and not indicative_only and mode in (
            "Automatic", "Ready By", "Economy", "Solar"):
        endangered = frozenset(
            d.charger_uid for d in demands
            if d.charger_uid in chargers and d.ready_by is not None
            and _utc(d.ready_by) <= ends
            and d.remaining_grid_kwh is not None and d.remaining_grid_kwh > 0
            and d.remaining_budget_amount is None and d.remaining_duration_minutes is None
            and chargers[d.charger_uid].control_kind == "variable_current"
            and not missing_current_conversion(chargers[d.charger_uid])
            and assessment.reasons.get(d.charger_uid) in (
                "INSUFFICIENT_CAPACITY_OR_TIME", "CONTIGUOUS_WINDOW_UNAVAILABLE")
        )
        if endangered:
            candidate = compile_plan(
                controller, chargers, demands, now, mode=mode, tariffs=tariffs,
                solar=solar, export_tariffs=export_tariffs, binding=binding, horizon_hours=horizon_hours,
                reserved_slots=reserved_slots, charging_windows=charging_windows,
                site_time_zone=site_time_zone, indicative_only=False,
                _recovery_ids=endangered,
            )
            if (all(candidate.coverage.get(uid) == "COMPLETE"
                    for uid, quality in assessment.coverage.items() if quality == "COMPLETE")
                    and all(candidate.proposed_kwh.get(uid, 0) + 1e-6 >= value
                            for uid, value in assessment.proposed_kwh.items()
                            if assessment.coverage.get(uid) != "COMPLETE")
                    and any(candidate.proposed_kwh.get(uid, 0) >
                            assessment.proposed_kwh.get(uid, 0) + 1e-6 for uid in endangered)):
                assessment = candidate
                trials += 1

    final_cost = comparable_cost(assessment)
    original_cost = comparable_cost(baseline) if assessment is not baseline else final_cost
    equivalent = (assessment.coverage == baseline.coverage
                  and assessment.proposed_kwh.keys() == baseline.proposed_kwh.keys()
                  and _equivalent_energy(baseline, assessment, requests))
    comparable = (equivalent and final_cost is not None and original_cost is not None
                  and final_cost[1] == original_cost[1])
    continuity = _retained_continuity(assessment, requests, begin, continuing, preferred)
    return replace(assessment, economics={
        "quality": "qualified_estimate" if final_cost is not None else "unavailable",
        "scope": "modeled_energy_only",
        "valuation": ("solar_opportunity" if mode == "Solar" else
                      "site_marginal_energy" if mode == "Automatic" else "import_tariff_reference"),
        "all_goals_covered": all(value in ("COMPLETE", "NOT_REQUIRED")
                                 for value in assessment.coverage.values()),
        "baseline_kind": "initial_proposal_same_inputs",
        "solar_forecast_quarters": len(solar_index),
        "export_tariff_quarters": len(export_index),
        "expected_energy_kwh": round(sum(row.expected_power_kw/4 for row in assessment.plan.slots), 6),
        "estimated_cost": round(final_cost[0], 6) if final_cost is not None else None,
        "currency": final_cost[1][0] if final_cost is not None else None,
        "price_basis": final_cost[1][1] if final_cost is not None else None,
        "modeled_solar_kwh": round(final_cost[2], 6) if final_cost is not None and mode in ("Automatic", "Solar") else None,
        "baseline_cost": round(original_cost[0], 6) if comparable else None,
        "baseline_comparable": comparable,
        "estimated_saving": round(original_cost[0]-final_cost[0], 6) if comparable else None,
        "candidate_count": trials,
        "planned_runs": -continuity[1],
        "baseline_runs": _run_count(baseline),
        "continuing_owned_chargers": len(continuing),
        "retained_owned_continuations": continuity[0],
        "retained_previous_quarters": continuity[2],
        "minimum_deadline_margin_minutes": min((
            round((_utc(requests[uid].ready_by)-end).total_seconds()/60, 3)
            for uid, end in {
                row.charger_uid: row.end for row in assessment.plan.slots
            }.items()
            if requests[uid].ready_by is not None
            and assessment.coverage.get(uid) == "COMPLETE"), default=None),
    })
