"""Real read-only Home Assistant Recorder telemetry for quarter-hour actuals.

No fabricated historical values. Incomplete, stale or missing source periods
are returned as unknown and never coerced into zero delivered energy.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from copy import deepcopy
from datetime import datetime, time, timedelta, timezone
from functools import cached_property
from zoneinfo import ZoneInfo
from math import isfinite
from time import perf_counter
from types import SimpleNamespace

from .configuration import forecast_tariff_source
from .source_evidence import finite_number

QUARTER = timedelta(minutes=15)
MAX_OBSERVATION_AGE = timedelta(minutes=30)


def reconcile_power_bindings(previous, configuration, at, *, field="power_entity"):
    """Retain binding metadata, not measured values, in the existing Store.

    On legacy migration the current source is the only known binding; no
    earlier undocumented changes can be reconstructed. Later remaps start
    at their actual runtime application time, including deletion tombstones.
    """
    at = at.astimezone(timezone.utc)
    current = {c["id"]: c.get(field) for c in configuration["chargers"]}
    if previous is None:
        return {uid: [{"start": None, "entity": entity}]
                for uid, entity in current.items()}
    bindings = deepcopy(previous)
    if not isinstance(bindings, dict):
        raise ValueError("invalid stored power bindings")
    for uid, epochs in bindings.items():
        if not isinstance(uid, str) or not isinstance(epochs, list) or not epochs or len(epochs) > 256:
            raise ValueError("invalid stored power binding epochs")
        last = None
        for index, epoch in enumerate(epochs):
            if not isinstance(epoch, dict) or set(epoch) != {"start", "entity"}:
                raise ValueError("invalid power binding epoch")
            entity = epoch["entity"]
            if entity is not None and (not isinstance(entity, str) or "." not in entity):
                raise ValueError("invalid power binding source")
            stamp = epoch["start"]
            if stamp is None and index == 0:
                continue
            moment = datetime.fromisoformat(stamp)
            if moment.utcoffset() is None or (last is not None and moment <= last):
                raise ValueError("invalid power binding timestamp")
            if moment > at:
                raise ValueError("future power binding timestamp")
            last = moment
    for uid in set(bindings) | set(current):
        entity = current.get(uid)
        epochs = bindings.setdefault(uid, [])
        if not epochs or epochs[-1]["entity"] != entity:
            change = {"start": at.isoformat(), "entity": entity}
            if epochs and epochs[-1]["start"] == change["start"]:
                epochs[-1] = change
            else:
                epochs.append(change)
            bindings[uid] = epochs[-256:]
    return bindings


def reconcile_tariff_bindings(previous, configuration, at):
    """Same epoch contract as physical meter sources, no price data in Store."""
    ctl = configuration["controller"]
    return reconcile_power_bindings(previous, {"chargers": [{
        "id": "site", "price_entity": forecast_tariff_source(ctl),
    }]}, at, field="price_entity")


def _bound_entities(epochs, first, end):
    """Native sources with an original binding overlapping this read interval."""
    return {
        epoch["entity"] for index, epoch in enumerate(epochs)
        if epoch["entity"]
        and (epoch["start"] is None or datetime.fromisoformat(epoch["start"]) < end)
        and (index + 1 == len(epochs)
             or datetime.fromisoformat(epochs[index + 1]["start"]) > first)
    }


def _binding_for_interval(epochs, start, end):
    """A whole interval must belong to one known native source."""
    selected = None
    for epoch in epochs:
        edge = datetime.fromisoformat(epoch["start"]) if epoch["start"] else None
        if edge is not None and start < edge < end:
            return None
        if edge is None or edge <= start:
            selected = epoch["entity"]
    return selected


def _sample(state):
    """Keep invalid native readings as gaps, never bridge over unavailable."""
    try:
        stamp = state.last_updated
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            return None
        stamp = stamp.astimezone(timezone.utc)
        factor = {"W": 0.001, "kW": 1.0}[state.attributes["unit_of_measurement"]]
        value = finite_number(state.state) * factor
        if not isfinite(value) or value < 0:
            value = None
        return stamp, value
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        try:
            timestamp = state.last_updated
            if timestamp.tzinfo is not None and timestamp.utcoffset() is not None:
                return timestamp.astimezone(timezone.utc), None
        except (AttributeError, TypeError, ValueError, OverflowError):
            pass
        return None


class _RecorderSamples:
    """Request-local, lazy indexes of one exact native Recorder result.

    No cross-query cache: a late Recorder sample, changed binding, new receipt
    or new request is never hidden. Each physical source is normalized once
    for the quarter, civil-day, receipt and observed-run projections.
    """

    def __init__(self, states, bounds=None):
        self.states = states
        self.bounds = bounds

    @cached_property
    def span_index(self):
        spans = _build_power_spans(self, *self.bounds)
        return spans, [a for a, _, _ in spans]

    def __iter__(self):
        return iter(self.states)

    @cached_property
    def power_index(self):
        samples = _power_samples(self.states)
        return samples, [stamp for stamp, _ in samples]

    @cached_property
    def energy_index(self):
        samples = _energy_samples(self.states)
        stamps = [stamp for stamp, _ in samples]
        unique = all(a != b for a, b in zip(stamps, stamps[1:]))
        return samples, stamps, unique


def _power_index(states):
    if isinstance(states, _RecorderSamples):
        return states.power_index
    samples = _power_samples(states)
    return samples, [stamp for stamp, _ in samples]


def _power_samples(states):
    """One normalization rule for all historical power projections."""
    if isinstance(states, _RecorderSamples):
        return states.power_index[0]
    samples = {}
    for state in states:
        reading = _sample(state)
        if reading is None:
            continue
        stamp, value = reading
        # An ambiguous timestamp stays unknown even after a third reading.
        samples[stamp] = (None if stamp in samples and samples[stamp] != value
                          else value)
    return sorted(samples.items())


def _quarter_actuals(states, first, last, now):
    """Integrate the same qualified spans used for session and civil costs."""
    last = min(last, now)
    spans = _power_spans(states, first, last)
    edges = [a for a, _, _ in spans]
    series = []
    slot = first.replace(minute=(first.minute//15)*15, second=0, microsecond=0)
    if slot < first:
        slot += QUARTER
    while slot + QUARTER <= last:
        finish = slot + QUARTER
        energy, observed = _interval_power_evidence(spans, edges, slot, finish)
        valid = abs(observed-QUARTER.total_seconds()) < 0.001
        series.append({
            "start": slot.isoformat(), "end": finish.isoformat(),
            "actual_power_kw": round(energy * 4, 6) if valid else None,
            "actual_energy_kwh": round(energy, 6) if valid else None,
            "quality": "measured_power_integral" if valid else "unknown",
        })
        slot = finish
    return series

def receipt_overlaps(receipt, start, end):
    """Use original aware session boundaries, never current owner mapping."""
    try:
        return (datetime.fromisoformat(receipt["started_at"]) < end
                and datetime.fromisoformat(receipt["ended_at"]) >= start)
    except (KeyError, ValueError, TypeError, OverflowError):
        return False


def _confirmed_session_intervals(receipts, charger_id, start, end):
    """Original closed receipt claims overlapping the requested interval."""
    intervals = []
    for receipt in receipts:
        if (receipt.get("charger_id") != charger_id
                or receipt.get("physical_stop_confirmed") is not True):
            continue
        try:
            since = datetime.fromisoformat(receipt["started_at"])
            until = datetime.fromisoformat(receipt["ended_at"])
            if (since.utcoffset() is None or until.utcoffset() is None
                    or not since < until or since >= end or until <= start):
                continue
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
        intervals.append((since, until, receipt.get("asset_id")))
    return intervals


def _exclusive_session_asset(intervals, start, end):
    """A partially overlapping competing receipt is also ambiguous."""
    matches = [(a, b, asset) for a, b, asset in intervals
               if a < end and b > start]
    if len(matches) == 1 and matches[0][0] <= start and end <= matches[0][1]:
        return matches[0][2]
    return None


def _session_asset_at_time(receipts, charger_id, start, end):
    """Whole-interval attribution, never the current charger assignment."""
    return _exclusive_session_asset(
        _confirmed_session_intervals(receipts, charger_id, start, end), start, end,
    )


def _measured_asset_portions(intervals, spans, edges, start, end):
    """Partition complete power evidence at original session boundaries."""
    if not intervals:
        return []
    previous_end = start
    for a, b, _ in sorted(intervals, key=lambda row: row[0]):
        if max(start, a) < previous_end:
            return []  # conflicting original receipt claims
        previous_end = min(end, b)
    cuts = sorted({start, end} | {t for a, b, _ in intervals for t in (a, b)
                                  if start < t < end})
    portions = []
    for a, b in zip(cuts, cuts[1:]):
        energy, observed = _interval_power_evidence(spans, edges, a, b)
        seconds = (b-a).total_seconds()
        if abs(observed-seconds) >= 0.001:
            return []
        asset = _exclusive_session_asset(intervals, a, b)
        portions.append({
            "start": a.isoformat(), "end": b.isoformat(),
            "asset_id": asset,
            "asset_provenance": ("confirmed_closed_session" if asset is not None
                                 else "unattributed_charger_actual"),
            # Preserve the measured integral before owner selection; rounding
            # a tiny positive unattributed contribution to zero is not proof.
            "actual_energy_kwh": energy,
            "actual_power_kw": round(energy*3600/seconds, 6),
            "quality": "measured_power_integral",
        })
    return portions


def _estimated_session_variable_cost(receipt, metric, price_slots, now):
    """Expose the stricter legacy effective-tariff view of qualified metrics.

    The shared session projection owns physical integration, source/receipt
    exclusivity and exact price coverage. This compatibility view never
    performs another energy or cost calculation.
    """
    if (receipt.get("physical_stop_confirmed") is not True
            or receipt.get("energy_quality") != "measured"):
        return None
    metered = receipt.get("actual_energy_kwh")
    if (type(metered) not in (int, float) or not isfinite(metered) or metered < 0):
        return None
    try:
        start = datetime.fromisoformat(receipt["started_at"])
        end = datetime.fromisoformat(receipt["ended_at"])
        if (start.utcoffset() is None or end.utcoffset() is None
                or now.utcoffset() is None):
            return None
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        return None
    if (not start < end <= now or end-start > timedelta(hours=48)
            or metric.get("peak_power_kw") is None
            or metric.get("estimated_cost_basis") != "effective"
            or metric.get("estimated_cost") is None
            or any(q.basis != "effective" for q in price_slots
                   if q.start < end and q.end > start)):
        return None
    return {
        "estimated_variable_cost": metric["estimated_cost"],
        "estimated_variable_cost_currency": metric["estimated_cost_currency"],
        "estimated_variable_cost_energy_kwh": metric["observed_energy_kwh"],
        "estimated_variable_cost_quality": "observed_power_integral_effective_tariff",
        "estimated_variable_cost_basis": "indicative_variable_energy_only",
    }



def _observed_runs(states, first, last, now):
    """Continuous positive-power observations, not command/session receipts.

    A real zero-to-positive transition establishes a start; a qualified
    positive-to-zero transition establishes an observed end. Missing samples,
    stale spans, source boundaries and window edges never become STOP proof.
    """
    last = min(last, now)
    samples, stamps = _power_index(states)
    if first >= last or not samples:
        return []
    # Keep the immediate predecessor for exact zero-to-positive continuity,
    # but do not revisit a day's samples before each binding epoch.
    start_index = max(0, bisect_left(stamps, first)-1)
    end_index = bisect_right(stamps, last)
    result = []
    run = None
    previous = None

    def finish(ended_known=False, ongoing=False):
        nonlocal run
        if run and run["segments"]:
            run["end_known"] = ended_known
            run["ongoing"] = ongoing
            result.append(run)
        run = None

    for i in range(start_index, end_index):
        stamp, value = samples[i]
        if stamp < first and i+1 < len(samples) and samples[i+1][0] <= first:
            previous = (stamp, value)
            continue
        right = min(samples[i+1][0] if i+1 < len(samples) else last, last)
        left = max(first, stamp)
        if left > last:
            break
        fresh_end = min(right, stamp + MAX_OBSERVATION_AGE)
        if value is None or fresh_end < left:
            finish()
            previous = (stamp, None)
            continue
        if value <= 0.05:
            if run:
                finish(ended_known=run["segments"][-1][1] == stamp and stamp <= last)
            previous = (stamp, value)
            continue
        if run and run["segments"][-1][1] != left:
            finish()
        if run is None:
            known = (stamp >= first and previous is not None
                     and previous[1] is not None and previous[1] <= 0.05
                     and stamp - previous[0] <= MAX_OBSERVATION_AGE)
            run = {"start_known": known, "segments": []}
        if fresh_end > left:
            run["segments"].append((left, fresh_end, value))
        if fresh_end < right:
            finish()
            previous = (stamp, None)
        else:
            previous = (stamp, value)
        if right == last and (i+1 == len(samples) or samples[i+1][0] > last):
            finish(ongoing=last == now and fresh_end == last)
    finish()
    return result


def _run_valuation(segments, price_slots, *, partition=None):
    """Exact overlap of measured power with the shared unique price partition."""
    if not segments:
        return None
    try:
        normalized = [
            (a.astimezone(timezone.utc), b.astimezone(timezone.utc), power)
            for a, b, power in segments
            if a.utcoffset() is not None and b.utcoffset() is not None
            and isfinite(power) and power >= 0
        ]
        if len(normalized) != len(segments) or any(a >= b for a, b, _ in normalized):
            return None
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None
    if partition is None:
        spans = _price_spans(price_slots, min(a for a, _, _ in normalized),
                             max(b for _, b, _ in normalized))
        starts = [a for a, _, _ in spans]
    else:
        spans, starts = partition
    total = 0.0
    kinds = set()
    for start, end, power in normalized:
        index = max(0, bisect_right(starts, start)-1)
        while index < len(spans) and spans[index][0] < end:
            a, b, quote = spans[index]
            left, right = max(a, start), min(b, end)
            if left < right:
                if quote is None:
                    return None
                kinds.add((quote.currency, quote.basis))
                total += power*(right-left).total_seconds()/3600*quote.effective_price_per_kwh
            index += 1
    if len(kinds) != 1 or not isfinite(total):
        return None
    currency, basis = next(iter(kinds))
    return {"estimated_cost": round(total, 6),
            "estimated_cost_currency": currency, "estimated_cost_basis": basis}


def planned_costs(slots, price_slots, at, *, until=None, controller_only=False):
    """Single read-only valuation of proposed executable plan, by stable owner.

    Only future energy in the current planner's actual slots is counted.
    Conditional alternatives and accepted historical slots are not added.
    Unknown/mixed prices never become a zero or a deceptively complete total.
    Controller-only chart views skip unused owner valuation; the default
    remains the complete owner breakdown.
    """
    groups = {"controller": {"site": []}, "charger": {}, "asset": {}}
    for row in slots:
        start, end = max(at, row.start), min(until, row.end) if until else row.end
        power = getattr(row, "expected_power_kw", row.power_kw)
        if end <= start or power <= 0:
            continue
        segment = (start, end, power)
        groups["controller"]["site"].append(segment)
        if not controller_only:
            groups["charger"].setdefault(row.charger_uid, []).append(segment)
            if row.asset_uid is not None:
                groups["asset"].setdefault(row.asset_uid, []).append(segment)
    # All owner groups are subsets of the same site segments. Reuse the
    # exact UTC quote partition, retaining each group's own quality.
    site = groups["controller"]["site"]
    partition = None
    if site and all(a.utcoffset() is not None and b.utcoffset() is not None
                    for a, b, _ in site):
        spans = _price_spans(
            price_slots, min(a.astimezone(timezone.utc) for a, _, _ in site),
            max(b.astimezone(timezone.utc) for _, b, _ in site),
        )
        partition = (spans, [a for a, _, _ in spans])
    result = {}
    for kind, owners in groups.items():
        result[kind] = {}
        for uid, segments in owners.items():
            energy = sum(power * (end-start).total_seconds()/3600
                         for start, end, power in segments)
            value = _run_valuation(segments, price_slots, partition=partition) if segments else None
            cost = value["estimated_cost"] if value is not None else None
            result[kind][uid] = {
                "energy_kwh": round(energy, 6),
                "cost": cost,
                "currency": value["estimated_cost_currency"] if value else None,
                "basis": value["estimated_cost_basis"] if value else None,
                "average_price_per_kwh": round(cost/energy, 6) if cost is not None and energy else None,
                "quality": "qualified_plan_estimate" if value else (
                    "no_planned_energy" if not segments else "incomplete_tariff"
                ),
            }
    return result


def _energy_samples(states):
    """Native cumulative kWh observations; invalid values split evidence."""
    if isinstance(states, _RecorderSamples):
        return states.energy_index[0]
    samples = []
    for state in states:
        try:
            stamp = state.last_updated
            if stamp.utcoffset() is None:
                continue
            factor = {"Wh": 0.001, "kWh": 1.0}[state.attributes["unit_of_measurement"]]
            value = finite_number(state.state)*factor
            if not isfinite(value) or value < 0:
                value = None
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            stamp = getattr(state, "last_updated", None)
            if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
                continue
            value = None
        samples.append((stamp.astimezone(timezone.utc), value))
    samples.sort(key=lambda row: row[0])
    return samples


def _energy_index(states):
    if isinstance(states, _RecorderSamples):
        return states.energy_index
    samples = _energy_samples(states)
    stamps = [stamp for stamp, _ in samples]
    return samples, stamps, all(a != b for a, b in zip(stamps, stamps[1:]))


def _meter_delta(states, power_states, start, end, now, ongoing):
    """Use cumulative kWh only with known idle boundaries and no meter reset."""
    samples, stamps, unique = _energy_index(states)
    if not samples or not unique:
        return None
    baseline_index = bisect_right(stamps, start)-1
    if baseline_index < 0:
        return None
    a, initial = samples[baseline_index]
    if initial is None or start-a > MAX_OBSERVATION_AGE:
        return None
    if a < start:
        idle = _covered_power_segments(power_states, a, start)
        if not idle or any(power > 0.05 for _, _, power in idle):
            return None
    if ongoing:
        final_index = bisect_right(stamps, end)-1
        if (final_index <= baseline_index or end-stamps[final_index] > MAX_OBSERVATION_AGE):
            return None
        b, final = samples[final_index]
    else:
        final_index = bisect_left(stamps, end)
        if final_index >= len(stamps) or stamps[final_index] > min(now, end+MAX_OBSERVATION_AGE):
            return None
        b, final = samples[final_index]
        if b > end:
            idle = _covered_power_segments(power_states, end, b)
            if not idle or any(power > 0.05 for _, _, power in idle):
                return None
    values = [value for _, value in samples[baseline_index:final_index+1]]
    if (final is None or any(value is None for value in values)
            or any(y < x-0.00001 for x, y in zip(values, values[1:]))):
        return None
    return {"meter_energy_kwh": round(max(0, final-initial), 6),
            "meter_baseline_at": a.isoformat(),
            "meter_observed_at": b.isoformat()}


def _bound_session_meter(historical, bindings, energy_bindings, uid, start, end,
                         now, ongoing, power_claims, meter_claims):
    """One native meter recovery for owned receipts and external observations."""
    meter_epochs = energy_bindings.get(uid, ())
    power_epochs = bindings.get(uid, ())
    meter = _binding_for_interval(meter_epochs, start, end)
    if not meter:
        return None
    power = _binding_for_interval(power_epochs, start, end)
    evidence = _meter_delta(historical.get(meter, ()), historical.get(power, ()),
                            start, end, now, ongoing)
    if evidence is None:
        return None
    a = datetime.fromisoformat(evidence["meter_baseline_at"])
    b = max(end, datetime.fromisoformat(evidence["meter_observed_at"]))
    if (_binding_for_interval(meter_epochs, a, b) != meter
            or any(other != uid and left < b and right > a
                   for other, left, right in meter_claims.get(meter, ()))):
        return None
    # Power is necessary only when an idle boundary bridges a meter sample.
    if a < start or b > end:
        if (not power or _binding_for_interval(power_epochs, a, b) != power
                or any(other != uid and left < b and right > a
                       for other, left, right in power_claims.get(power, ()))):
            return None
    return evidence


def _owned_run_index(owned):
    """Union of physical ownership intervals, never an asset attribution."""
    merged = []
    for left, right in sorted(owned):
        if left >= right:
            continue
        if merged and left <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(right, merged[-1][1]))
        else:
            merged.append((left, right))
    return merged, [b for _, b in merged]


def _unowned_run_parts(run, owned_index):
    """Subtract only overlapping union intervals, preserving run boundaries."""
    original = run["segments"]
    owned, ends = owned_index
    remaining = []
    for start, end, power in original:
        pieces = []
        cursor = start
        for i in range(bisect_right(ends, start), len(owned)):
            left, right = owned[i]
            if left >= end:
                break
            if cursor < left:
                pieces.append((cursor, left))
            cursor = max(cursor, right)
            if cursor >= end:
                break
        if cursor < end:
            pieces.append((cursor, end))
        for a, b in pieces:
            if remaining and remaining[-1][-1][1] == a:
                remaining[-1].append((a, b, power))
            else:
                remaining.append([(a, b, power)])
    return [{
        "segments": segments,
        "start_known": run["start_known"] and segments[0][0] == original[0][0],
        "end_known": run["end_known"] and segments[-1][1] == original[-1][1],
        "ongoing": run["ongoing"] and segments[-1][1] == original[-1][1],
    } for segments in remaining]


def _observed_session_rows(historical, bindings, selected, first, last, now,
                           receipts, active_sessions, price_slots, energy_bindings=None,
                           *, price_partition=None):
    """Project native charging observations using existing source epochs.

    Never duplicate an executor-owned receipt or infer vehicle identity from
    the current selected asset. A clipped run is an observed portion only.
    """
    rows = []
    last = min(last, now)
    partition = _price_partition(price_slots, first, last, price_partition)
    energy_bindings = energy_bindings or {}
    power_claims = _source_claims(bindings, first-MAX_OBSERVATION_AGE, now)
    meter_claims = _source_claims(energy_bindings, first-MAX_OBSERVATION_AGE, now)
    ownership = {}
    for receipt in (*receipts, *active_sessions.values()):
        try:
            a = datetime.fromisoformat(receipt["started_at"])
            b = datetime.fromisoformat(receipt["ended_at"]) if receipt.get("ended_at") else now
            if a.utcoffset() is not None and b.utcoffset() is not None and a < b:
                ownership.setdefault(receipt.get("charger_id"), []).append((a, b))
        except (ValueError, TypeError, KeyError):
            continue
    for uid in selected:
        owned = _owned_run_index(ownership.get(uid, ()))
        epochs = bindings.get(uid, ())
        for i, epoch in enumerate(epochs):
            entity = epoch["entity"]
            if not entity:
                continue
            start = max(first, datetime.fromisoformat(epoch["start"])) if epoch["start"] else first
            end = min(last, datetime.fromisoformat(epochs[i+1]["start"])) if i+1 < len(epochs) else last
            if start >= end:
                continue
            runs = _observed_runs(historical.get(entity, ()), start, end, now)
            for run in (part for observed in runs for part in _unowned_run_parts(observed, owned)):
                segments = run["segments"]
                a, b = segments[0][0], segments[-1][1]
                hours = sum((right-left).total_seconds()/3600 for left, right, _ in segments)
                kwh = sum(power*(right-left).total_seconds()/3600 for left, right, power in segments)
                complete = run["start_known"] and (run["end_known"] or run["ongoing"])
                estimate = _run_valuation(segments, price_slots, partition=partition)
                meter = (_bound_session_meter(
                    historical, bindings, energy_bindings, uid, a, b,
                    now, run["ongoing"], power_claims, meter_claims,
                ) if complete and energy_bindings else None)
                rows.append({
                    "charger_id": uid, "asset_id": None,
                    "started_at": a.isoformat(), "ended_at": b.isoformat(),
                    "start_known": run["start_known"], "end_known": run["end_known"],
                    "ongoing": run["ongoing"], "complete_observed_window": complete,
                    "observed_energy_kwh": round(kwh, 6),
                    "observed_duration_minutes": round(hours*60, 3),
                    "average_power_kw": round(kwh/hours, 6),
                    "peak_power_kw": round(max(power for _, _, power in segments), 6),
                    "energy_quality": "observed_power_integral",
                    "estimated_cost": None, **(estimate or {}), **(meter or {}),
                })
    return sorted(rows, key=lambda row: (row["ended_at"], row["charger_id"]))



def _day_tariff_snapshot_key(hass, state, stamp):
    """Only the day-list parser is invariant inside one local civil day.

    Explicit validity timestamps, arbitrary provider series and spot inputs
    must still be normalized at their own observation timestamp.
    """
    attrs = state.attributes
    if attrs.get("kind") == "effective_price_kwh" or "raw_today" in attrs:
        return None
    if "today" in attrs and attrs.get("unit_of_measurement") in ("EUR/kWh", "€/kWh"):
        fields = ("today", "tomorrow")
    elif "prices_today" in attrs:
        fields = ("prices_today", "prices_tomorrow")
    else:
        return None
    zone_name = attrs.get("time_zone") or getattr(getattr(hass, "config", None), "time_zone", None)
    if not isinstance(zone_name, str) or not zone_name:
        return None
    return (stamp.astimezone(ZoneInfo(zone_name)).date(), zone_name, state.state,
            attrs.get("snapshot_stale"), attrs.get("unit_of_measurement"),
            attrs.get("currency"), fields, *(attrs.get(field) for field in fields))


def _historical_reference_quotes(hass, historical, entity, current, first, last):
    """Only explicit native historical tariff intervals, never a settled bill.

    A changed/revised price for the same interval remains ambiguous instead
    of silently replacing an earlier quote. Current selected source history
    is a reference valuation, not proof that it was the billing tariff.
    """
    from .source_evidence import intervals_from_state
    unique = {}
    previous_key = None
    previous_result = None
    previous_stamp = None
    for state in historical.get(entity, ()):
        try:
            stamp = state.last_updated
            if stamp.utcoffset() is None or stamp > last:
                continue
            # Recorder often stores many identical native day lists. Reuse
            # only exact matching, day-qualified snapshots in this read.
            # Per-record timestamp filtering below remains unchanged.
            key = _day_tariff_snapshot_key(hass, state, stamp)
            if key is not None and key == previous_key:
                quotes, quality = previous_result
                # A later identical day-list report cannot add a quote: all
                # its eligible interval ends were already covered by the
                # earlier report. Preserve reversed/out-of-order evidence.
                if stamp >= previous_stamp:
                    continue
                previous_stamp = stamp
            else:
                quotes, quality = intervals_from_state(hass, state, "price", stamp)
                previous_key, previous_result, previous_stamp = key, (quotes, quality), stamp
            if quality != "OK":
                continue
        except (AttributeError, TypeError, ValueError, OverflowError, KeyError):
            continue
        for row in quotes:
            if row.end > first and row.start < last and stamp < row.end:
                unique[(row.start, row.end, row.currency, row.basis,
                        row.effective_price_per_kwh)] = row
    for row in current:
        if row.end > first and row.start < last:
            unique[(row.start, row.end, row.currency, row.basis,
                    row.effective_price_per_kwh)] = row
    return tuple(unique.values())


def _quotes_at_binding(hass, historical, epochs, current_entity, current, first, last):
    """Use each original tariff source only during its recorded binding epoch.

    Do not value a former source's intervals using the current provider or
    let its future forecasts spill across a remap. A boundary within a quote
    is clipped to the actual change instant, never extrapolated.
    """
    result = []
    for i, epoch in enumerate(epochs):
        entity = epoch["entity"]
        if not entity:
            continue
        begin = max(first, datetime.fromisoformat(epoch["start"])) if epoch["start"] else first
        end = min(last, datetime.fromisoformat(epochs[i+1]["start"])) if i+1 < len(epochs) else last
        if begin >= end:
            continue
        quotes = _historical_reference_quotes(
            hass, historical, entity,
            current if entity == current_entity and i+1 == len(epochs) else (),
            begin, end,
        )
        for row in quotes:
            left = max(begin, row.start.astimezone(timezone.utc))
            right = min(end, row.end.astimezone(timezone.utc))
            if left < right:
                result.append(type(row)(
                    start=left, end=right, effective_price_per_kwh=row.effective_price_per_kwh,
                    currency=row.currency, basis=row.basis,
                ))
    return tuple(result)


def _covered_power_segments(states, start, end):
    """Return complete coverage only, using the canonical power partition."""
    if end <= start:
        return None
    spans = _power_spans(states, start, end)
    return spans if spans and all(power is not None for _, _, power in spans) else None

def _receipt_view_metrics(historical, bindings, selected, first, last, now,
                          receipts, active_sessions, quotes, asset_id, energy_bindings=None,
                          *, price_partition=None):
    """Enrich the existing receipt/readback, never create a second receipt."""
    result = {}
    partition = _price_partition(quotes, first, last, price_partition)
    energy_bindings = energy_bindings or {}
    power_claims = _source_claims(bindings, first-MAX_OBSERVATION_AGE, now)
    meter_claims = _source_claims(energy_bindings, first-MAX_OBSERVATION_AGE, now)
    all_receipts = [*receipts, *active_sessions.values()]
    intervals_by_charger = {}
    for receipt in all_receipts:
        try:
            a = datetime.fromisoformat(receipt["started_at"])
            b = datetime.fromisoformat(receipt["ended_at"]) if receipt.get("ended_at") else now
            if a.utcoffset() is not None and b.utcoffset() is not None and a < b:
                intervals_by_charger.setdefault(receipt["charger_id"], []).append((a, b, receipt))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    for receipt in all_receipts:
        uid = receipt.get("charger_id")
        if uid not in selected or (asset_id is not None and receipt.get("asset_id") != asset_id):
            continue
        try:
            a = datetime.fromisoformat(receipt["started_at"])
            b = datetime.fromisoformat(receipt["ended_at"]) if receipt.get("ended_at") else now
            if a.utcoffset() is None or b.utcoffset() is None or not a < b <= now:
                continue
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
        if b < first or a > last:
            continue
        duration = (b-a).total_seconds()/60
        metrics = {"elapsed_minutes": round(duration, 3)}
        # Elapsed time is not draw duration. Retain independently observed
        # power coverage even when the original receipt has measured kWh.
        metrics["power_coverage"] = {"expected_seconds": round((b-a).total_seconds(), 3),
                                     "observed_seconds": 0.0, "as_of": b.isoformat()}
        energy = receipt.get("actual_energy_kwh")
        if type(energy) in (int, float) and isfinite(energy) and energy >= 0:
            metrics["average_power_kw"] = round(energy*60/duration, 6)
        if a >= first and b <= last:
            source = _binding_for_interval(bindings.get(uid, ()), a, b)
            peers = intervals_by_charger.get(uid, ())
            overlapping = any(other is not receipt and left < b and right > a
                              for left, right, other in peers)
            if overlapping:
                result[(uid, receipt["started_at"], receipt.get("ended_at"))] = metrics
                continue
            if (energy is None and receipt.get("ended_at")
                    and receipt.get("physical_stop_confirmed") is True):
                recovered = _bound_session_meter(
                    historical, bindings, energy_bindings, uid, a, b,
                    now, False, power_claims, meter_claims,
                )
                if recovered:
                    baseline = datetime.fromisoformat(recovered["meter_baseline_at"])
                    observed = datetime.fromisoformat(recovered["meter_observed_at"])
                    if not any(other is not receipt and left < observed and right > baseline
                               for left, right, other in peers):
                        metrics["recovered_meter"] = recovered
                        metrics["average_power_kw"] = round(recovered["meter_energy_kwh"]*60/duration, 6)
            source_shared = any(other != uid and left < b and right > a
                                for other, left, right in power_claims.get(source, ()))
            spans = (_power_spans(historical.get(source, ()), a, b)
                     if source and not source_shared else [])
            segments = [span for span in spans if span[2] is not None]
            complete_power = bool(spans) and len(segments) == len(spans)
            metrics["power_coverage"]["observed_seconds"] = round(sum(
                (right-left).total_seconds() for left, right, _ in segments), 3)
            # Native recorded power duration is a projection of observed
            # positive draw, not the switch-enabled/control intent duration.
            # Missing spans remain unknown, never treated as zero.
            if segments:
                metrics["observed_draw_minutes"] = round(sum(
                    (right-left).total_seconds() for left, right, power in segments
                    if power > 0)/60, 3)
                metrics["draw_duration_quality"] = "complete_power_history" if complete_power else "partial_power_history"
            if complete_power:
                metrics["peak_power_kw"] = round(max(power for _, _, power in segments), 6)
                measured = sum(power*(right-left).total_seconds()/3600 for left, right, power in segments)
                # The cost estimator's denominator is the same observed power
                # integral, not an independent meter delta with different coverage.
                metrics["observed_energy_kwh"] = round(measured, 6)
                if energy is None and "recovered_meter" not in metrics:
                    metrics["average_power_kw"] = round(measured*60/duration, 6)
                metrics.update(_run_valuation(segments, quotes, partition=partition) or {})
            if not complete_power or "estimated_cost" not in metrics:
                # Same source/ownership/price reconciliation as civil costs.
                # No peak power from cumulative energy or guessed time split.
                bucket = daily_costs(
                    historical, bindings, {"chargers": [{"id": uid}], "assets": []},
                    a, b, quotes, energy_bindings=energy_bindings,
                    selected_chargers={uid}, price_partition=partition,
                )["charger"][uid]
                measured = bucket["observed_energy_kwh"]
                complete = abs(bucket["observed_seconds"]-(b-a).total_seconds()) < 0.001
                # Independent session receipt can reveal an incompatible
                # integral. Do not label conflicting energy as full coverage.
                if type(energy) in (int, float) and isfinite(energy) and abs(measured-energy) > 0.0001:
                    complete = False
                if complete and not complete_power:
                    metrics["observed_energy_kwh"] = round(measured, 6)
                    if energy is None and "recovered_meter" not in metrics:
                        metrics["average_power_kw"] = round(measured*60/duration, 6)
                    metrics["energy_evidence"] = "reconciled_native_meter"
                # Preserve the same physical bucket even when its total is
                # incomplete. Keep it separate from full receipt/valuation
                # fields; a priced subset is not total observed energy.
                seconds = bucket["observed_seconds"]
                portion = {"as_of": b.isoformat(), "duration_minutes": round(seconds/60, 3)}
                if seconds > 0 and not complete and not complete_power:
                    portion.update(energy_kwh=round(measured, 6),
                                   average_power_kw=round(measured*3600/seconds, 6))
                if segments and not complete_power:
                    portion.update(peak_power_kw=round(max(power for _, _, power in segments), 6),
                                   power_duration_minutes=round(sum(
                                       (right-left).total_seconds() for left, right, _ in segments)/60, 3))
                if "energy_kwh" in portion or "peak_power_kw" in portion:
                    metrics["observed_portion"] = portion
                pairs = bucket["valuations"]
                if len(pairs) == 1:
                    (currency, basis), (cost, priced) = next(iter(pairs.items()))
                    if complete and bucket["unpriced_energy_kwh"] < 0.000001:
                        metrics.update(estimated_cost=round(cost, 6),
                                       estimated_cost_currency=currency,
                                       estimated_cost_basis=basis)
                    elif priced > 0:
                        metrics.update(estimated_covered_cost=round(cost, 6),
                                       estimated_covered_energy_kwh=round(priced, 6),
                                       estimated_cost_currency=currency,
                                       estimated_cost_basis=basis)
        result[(uid, receipt["started_at"], receipt.get("ended_at"))] = metrics
    return result


def _session_energy_evidence(row, observed_only):
    """Independent physical total, never the financial denominator."""
    def valid(value):
        return type(value) in (int, float) and isfinite(value) and value >= 0

    if observed_only:
        if not row.get("complete_observed_window"):
            return None, "partial_observation"
        if valid(row.get("meter_energy_kwh")):
            return row["meter_energy_kwh"], "observed_native_meter"
    else:
        actual = row.get("actual_energy_kwh")
        if valid(actual) and row.get("energy_quality") in (None, "measured"):
            return actual, ("measured_receipt" if row.get("energy_quality") == "measured"
                            else "receipt_reported")
        recovered = (row.get("recovered_meter") or {}).get("meter_energy_kwh")
        if valid(recovered):
            return recovered, "recovered_meter"
    derived = row.get("observed_energy_kwh")
    if valid(derived):
        return derived, ("reconciled_native_meter" if row.get("energy_evidence")
                         == "reconciled_native_meter" else "observed_power_integral")
    return None, ("partial_observation" if row.get("observed_portion") else "unknown")


def session_financial_evidence(row, phase, observed_only=False):
    """One owner-qualified cost and priced-energy projection for all session views."""
    uid = row["charger_id"]
    asset = (None if observed_only or (phase == "last"
             and row.get("physical_stop_confirmed") is not True)
             else row.get("asset_id"))
    evidence = row
    verified = (not observed_only and phase == "last"
                and row.get("physical_stop_confirmed") is True
                and row.get("cost_quality") == "qualified_effective_tariff")
    if verified:
        cost, currency, basis = row.get("cost"), row.get("currency"), "effective"
        energy = row.get("actual_energy_kwh")
        quality = "qualified_effective_tariff"
    else:
        cost = evidence.get("estimated_cost")
        currency = evidence.get("estimated_cost_currency")
        basis = evidence.get("estimated_cost_basis")
        energy = evidence.get("observed_energy_kwh")
        if cost is None:
            cost = evidence.get("estimated_variable_cost")
            currency = evidence.get("estimated_variable_cost_currency")
            basis = "effective" if cost is not None else None
            energy = evidence.get("estimated_variable_cost_energy_kwh")
        quality = "reference_estimate"
        if cost is None and evidence.get("estimated_covered_cost") is not None:
            cost = evidence["estimated_covered_cost"]
            energy = evidence.get("estimated_covered_energy_kwh")
            currency = evidence.get("estimated_cost_currency")
            basis = evidence.get("estimated_cost_basis")
            quality = "partial_observation"
        if observed_only and not row.get("complete_observed_window"):
            quality = "partial_observation"
    if (type(cost) not in (int, float) or not isfinite(cost)
            or not currency or not basis):
        cost, currency, basis, quality = None, None, None, "unknown"
    physical_energy, physical_quality = _session_energy_evidence(row, observed_only)
    priced_energy = (energy if cost is not None and type(energy) in (int, float)
                     and isfinite(energy) and energy >= 0 else None)
    comparison = difference = None
    if physical_energy is not None and priced_energy is not None:
        difference = round(priced_energy - physical_energy, 6)
        comparison = ("aligned" if difference == 0 else
                      "partial_priced_energy" if quality == "partial_observation" and difference < 0
                      else "different_energy_basis")
    projection = {
        "session_energy_kwh": physical_energy, "session_energy_quality": physical_quality,
        "priced_energy_kwh": priced_energy,
        "energy_comparison": comparison, "priced_minus_session_energy_kwh": difference,
        "charger_id": uid, "asset_id": asset,
        "started_at": row["started_at"], "ended_at": row.get("ended_at"),
        "cost": None if quality == "partial_observation" else cost,
        "covered_cost": cost, "currency": currency, "basis": basis,
        "quality": quality, "energy_kwh": energy,
        "average_price_per_kwh": (
            round(cost/energy, 6) if cost is not None
            and type(energy) in (int, float) and isfinite(energy) and energy > 0 else None),
    }
    for key in ("observed_portion", "power_coverage", "elapsed_minutes",
                "observed_draw_minutes", "draw_duration_quality"):
        if row.get(key) is not None:
            projection[key] = row[key]
    return projection


def session_costs(receipts, active_sessions, observed, estimates, metrics):
    """Select the current/last cost evidence on each existing logical owner.

    An external observation has no inferred vehicle identity. Cost estimates
    retain their own measured denominator; receipts are never rewritten.
    """
    groups = {"controller": {"site": {"active": [], "last": []}},
              "charger": {}, "asset": {}}

    def add(row, phase, observed_only=False):
        uid = row["charger_id"]
        key = (uid, row["started_at"], row.get("ended_at"))
        projection = session_financial_evidence(
            {**row, **metrics.get(key, {}), **estimates.get(key, {})},
            phase, observed_only,
        )
        asset = projection["asset_id"]
        if phase == "active":
            groups["controller"]["site"][phase].append(projection)
        groups["charger"].setdefault(uid, {"active": [], "last": []})[phase].append(projection)
        if asset is not None:
            groups["asset"].setdefault(asset, {"active": [], "last": []})[phase].append(projection)

    for uid, row in active_sessions.items():
        add({**row, "charger_id": uid}, "active")
    # Only the latest closed receipt per owner contributes to this summary.
    # Older receipts remain in the durable history and interval valuations.
    latest = {}
    for index, row in enumerate(receipts):
        ended = datetime.fromisoformat(row["ended_at"])
        owners = [("charger", row["charger_id"])]
        if row.get("physical_stop_confirmed") is True and row.get("asset_id") is not None:
            owners.append(("asset", row["asset_id"]))
        for owner in owners:
            if owner not in latest or ended > latest[owner][0]:
                latest[owner] = (ended, index, row)
    selected = {index: row for _, index, row in latest.values()}
    for index in sorted(selected):
        add(selected[index], "last")
    for row in observed:
        if row.get("ongoing"):
            add(row, "active", True)
        elif row.get("end_known"):
            add(row, "last", True)

    result = {}
    for kind, owners in groups.items():
        result[kind] = {}
        for uid, phases in owners.items():
            result[kind][uid] = {}
            for phase, rows in phases.items():
                if not rows:
                    continue
                if phase == "last":
                    if kind != "controller":
                        result[kind][uid][phase] = max(
                            rows, key=lambda r: datetime.fromisoformat(r["ended_at"]))
                    continue
                if kind != "controller" and len(rows) == 1:
                    result[kind][uid][phase] = rows[0]
                    continue
                valued = [r for r in rows if r["covered_cost"] is not None]
                kinds = {(r["currency"], r["basis"]) for r in valued}
                compatible = len(kinds) == 1
                complete = compatible and all(r["cost"] is not None for r in rows)
                currency, basis = next(iter(kinds)) if compatible else (None, None)
                subtotal = round(sum(r["covered_cost"] for r in valued), 6) if compatible else None
                cost = subtotal if complete else None
                covered = [r["priced_energy_kwh"] for r in valued]
                covered_energy = (round(sum(covered), 6) if covered and all(
                    type(v) in (int, float) and isfinite(v) for v in covered) else None)
                energies = [r["energy_kwh"] for r in rows]
                energy = (round(sum(energies), 6) if all(
                    type(v) in (int, float) and isfinite(v) for v in energies) else None)
                physical = [r["session_energy_kwh"] for r in rows]
                physical_total = (round(sum(physical), 6) if all(
                    type(v) in (int, float) and isfinite(v) for v in physical) else None)
                result[kind][uid][phase] = {
                    "session_energy_kwh": physical_total,
                    "session_energy_quality": ("combined_session_evidence" if physical_total is not None
                                               else "incomplete_coverage"),
                    "priced_energy_kwh": covered_energy if compatible else None,
                    "cost": cost, "covered_cost": subtotal, "currency": currency, "basis": basis,
                    "energy_kwh": energy, "covered_energy_kwh": covered_energy,
                    "quality": "reference_estimate" if complete else "incomplete_coverage",
                    "average_price_per_kwh": round(subtotal/covered_energy, 6)
                        if subtotal is not None and covered_energy else None,
                    "session_count": len(rows), "scope": "observed_sessions_only",
                }
    return result


def civil_cost_days(at, zone, first_day=None, last_day=None):
    """Exact UTC boundaries of a bounded local civil range, never future days."""
    local = at.astimezone(ZoneInfo(zone))
    day = first_day if first_day is not None else local.date().replace(month=1, day=1)
    last = last_day if last_day is not None else local.date()
    if not day <= last <= local.date() or (last-day).days >= 366:
        raise ValueError("financial period must contain 1..366 civil days ending no later than today")
    result = {}
    while day <= last:
        start = datetime.combine(day, time.min, local.tzinfo).astimezone(timezone.utc)
        end = datetime.combine(day+timedelta(days=1), time.min, local.tzinfo).astimezone(timezone.utc)
        result[day.isoformat()] = (start, min(end, at))
        day += timedelta(days=1)
    return result


# Additive evidence for confirmed asset sessions. Legacy archive slices
# have no scope marker; their original site-wide coverage remains intact.
SESSION_COVERAGE_FIELDS = ("session_expected_seconds", "session_observed_seconds",
                           "session_scope_seconds")


def _cost_bucket():
    return {"expected_seconds": 0.0, "observed_seconds": 0.0,
            "observed_energy_kwh": 0.0, "unpriced_energy_kwh": 0.0,
            "unattributed_energy_kwh": 0.0, "valuations": {},
            **dict.fromkeys(SESSION_COVERAGE_FIELDS, 0.0)}


def _add_cost_bucket(target, source):
    for key in target.keys() - {"valuations"}:
        target[key] += source.get(key, 0.0) if key in SESSION_COVERAGE_FIELDS else source[key]
    for key, value in source["valuations"].items():
        bucket = target["valuations"].setdefault(key, [0.0, 0.0])
        bucket[0] += value[0]
        bucket[1] += value[1]


def _power_spans(states, first, last):
    """Partition a bounded native source timeline into known and unknown spans.

    A state can support at most MAX_OBSERVATION_AGE after its last update.
    Missing or duplicate conflicting readings remain explicit gaps.
    """
    if first >= last:
        return []
    if (isinstance(states, _RecorderSamples) and states.bounds is not None
            and states.bounds[0] <= first < last <= states.bounds[1]):
        spans, edges = states.span_index
        return [(max(a, first), min(b, last), power)
                for a, b, power in spans[max(0, bisect_right(edges, first)-1):bisect_left(edges, last)]]
    return _build_power_spans(states, first, last)


def _build_power_spans(states, first, last):
    samples, stamps = _power_index(states)
    # Older samples cannot contribute either a fresh value or an internal
    # expiry boundary. Limit edge construction to this actual interval.
    relevant = stamps[bisect_left(stamps, first-MAX_OBSERVATION_AGE):bisect_left(stamps, last)]
    edges = sorted({first, last} | {edge for stamp in relevant
                    for edge in (stamp, stamp+MAX_OBSERVATION_AGE)
                    if first < edge < last})
    spans = []
    for a, b in zip(edges, edges[1:]):
        index = bisect_right(stamps, a)-1
        value = None
        if index >= 0 and b-stamps[index] <= MAX_OBSERVATION_AGE:
            value = samples[index][1]
        spans.append((a, b, value))
    return spans


def _price_spans(quotes, first, last):
    """Qualified, unique source quote at each boundary, including explicit gaps."""
    rows = []
    for row in quotes:
        try:
            a = row.start.astimezone(timezone.utc)
            b = row.end.astimezone(timezone.utc)
            if (row.start.utcoffset() is None or row.end.utcoffset() is None
                    or b <= a or row.basis not in ("effective", "spot", "variable_reference")
                    or not isfinite(row.effective_price_per_kwh) or not row.currency):
                continue
        except (AttributeError, TypeError, ValueError, OverflowError):
            continue
        if a < last and b > first:
            rows.append((a, b, row))
    # Sweep once across the clipped quote boundaries. Distinct row indices
    # keep duplicate/overlapping observations ambiguous, including identical prices.
    opens, closes = {}, {}
    for index, (a, b, row) in enumerate(rows):
        opens.setdefault(max(first, a), []).append((index, row))
        closes.setdefault(min(last, b), []).append(index)
    edges = sorted({first, last} | opens.keys() | closes.keys())
    active = {}
    result = []
    for a, b in zip(edges, edges[1:]):
        for index in closes.get(a, ()):
            active.pop(index, None)
        active.update(opens.get(a, ()))
        result.append((a, b, next(iter(active.values())) if len(active) == 1 else None))
    return result


def _price_partition(quotes, first, last, shared=None):
    """Reuse a request-local quote partition for an exact contained range."""
    if first >= last:
        return [], []
    if shared is not None:
        spans, starts = shared
        if spans and spans[0][0] <= first < last <= spans[-1][1]:
            if first == spans[0][0] and last == spans[-1][1]:
                return shared
            spans = [(max(a, first), min(b, last), quote)
                     for a, b, quote in spans[max(0, bisect_right(starts, first)-1):
                                              bisect_left(starts, last)]]
            return spans, [a for a, _, _ in spans]
    spans = _price_spans(quotes, first, last)
    return spans, [a for a, _, _ in spans]


def _source_claims(bindings, first, last):
    """Physical source ownership intervals, including historical remaps."""
    claims = {}
    for uid, epochs in bindings.items():
        for i, epoch in enumerate(epochs):
            if not epoch["entity"]:
                continue
            a = max(first, datetime.fromisoformat(epoch["start"])) if epoch["start"] else first
            b = min(last, datetime.fromisoformat(epochs[i+1]["start"])) if i+1 < len(epochs) else last
            if a < b:
                claims.setdefault(epoch["entity"], []).append((uid, a, b))
    return claims


def _meter_gap_blocks(historical, meter_epochs, uid, start, end,
                      meter_claims, other_claims, spans, span_edges, price_spans,
                      attribution, cache):
    """Exact whole meter increments repair missing energy coverage, not power.

    No interpolation at a tariff, source, session or archive boundary. A
    multi-price increment remains unpriced; an ambiguous session is not
    attributed. Fully covered power intervals retain the existing estimate.
    """
    if not meter_epochs:
        return []
    # Dense, fully observed power is already authoritative for the existing
    # integral. Avoid indexing/inspecting every cumulative meter increment
    # merely to reject it. Only exact intervals intersecting a gap need work.
    gap_spans = [(max(start, a), min(end, b)) for a, b, power in
                 spans[max(0, bisect_right(span_edges, start)-1):bisect_left(span_edges, end)]
                 if power is None and a < end and b > start]
    if not gap_spans:
        return []
    gap_ends = [b for _, b in gap_spans]
    blocks = []
    price_edges = [row[0] for row in price_spans]
    # A source reused in several binding epochs needs only one indexed scan;
    # the exact whole-interval epoch check below still rejects remaps.
    for entity in dict.fromkeys(epoch["entity"] for epoch in meter_epochs if epoch["entity"]):
        if entity not in cache:
            samples, stamps, unique = _energy_index(historical.get(entity, ()))
            # Duplicate stamps, including conflicting readings, cannot bound
            # an independently measured interval.
            cache[entity] = (samples, stamps) if unique else ([], [])
        samples, stamps = cache[entity]
        # Bounded indexed slice: a high-frequency native meter must not be
        # rescanned from the start of the day for each quarter/hour.
        relevant = samples[bisect_left(stamps, start):bisect_right(stamps, end)]
        for (a, initial), (b, final) in zip(relevant, relevant[1:]):
            if (not start <= a < b <= end or initial is None or final is None
                    or final < initial
                    or _binding_for_interval(meter_epochs, a, b) != entity
                    or any(left < b and right > a for left, right in other_claims)
                    or any(other != uid and left < b and right > a
                           for other, left, right in meter_claims.get(entity, ()))):
                continue
            gap_index = bisect_right(gap_ends, a)
            if gap_index >= len(gap_spans) or gap_spans[gap_index][0] >= b:
                continue
            known, observed = _interval_power_evidence(spans, span_edges, a, b)
            delta = final-initial
            if observed >= (b-a).total_seconds() or known > delta+0.00001:
                continue  # preserve complete power evidence or expose conflict
            prices = [p for left, right, p in price_spans[
                max(0, bisect_right(price_edges, a)-1):bisect_left(price_edges, b)
            ] if left < b and right > a]
            signatures = {(p.currency, p.basis, p.effective_price_per_kwh)
                          for p in prices if p is not None}
            price = (prices[0] if prices and all(p is not None for p in prices)
                     and len(signatures) == 1 else None)
            asset = _exclusive_session_asset(attribution, a, b)
            blocks.append((a, b, delta, price, asset))
    # A repeated source epoch can reference the same samples. Retain each
    # physical increment once; overlapping source claims were rejected above.
    return sorted({(a, b): (a, b, e, p, uid)
                   for a, b, e, p, uid in blocks}.values(), key=lambda row: row[0])


def _interval_power_evidence(spans, edges, first, last):
    """Measured power integral and seconds, not a filled/assumed gap."""
    energy, observed = 0.0, 0.0
    for index in range(max(0, bisect_right(edges, first)-1), len(spans)):
        a, b, power = spans[index]
        if a >= last:
            break
        seconds = (min(b, last)-max(a, first)).total_seconds()
        if power is not None and seconds > 0:
            observed += seconds
            energy += power*seconds/3600
    return energy, observed


def reconciled_quarter_history(historical, bindings, energy_bindings, selected,
                               receipts, asset_id, first, last, now):
    """One physical quarter per owner; exact native meter repair only.

    A recovered average is labelled as energy-derived, never represented
    as an independently measured instantaneous power. Unknown source
    remaps, shared owners, resets and cross-quarter meter deltas stay gaps.
    """
    empty = _quarter_actuals([], first, last, now)
    receipts_by_charger = {}
    for receipt in receipts:
        receipts_by_charger.setdefault(receipt.get("charger_id"), []).append(receipt)
    power_claims = _source_claims(bindings, first, last)
    meter_claims = _source_claims(energy_bindings, first, last)
    power_cache, meter_cache, by_source = {}, {}, {}
    result = []
    for uid in selected:
        epochs = bindings.get(uid, ())
        meter_epochs = energy_bindings.get(uid, ())
        for unknown in empty:
            since = datetime.fromisoformat(unknown["start"])
            until = datetime.fromisoformat(unknown["end"])
            source = _binding_for_interval(epochs, since, until)
            meter = _binding_for_interval(meter_epochs, since, until)
            overlaps = [(a, b) for other, a, b in power_claims.get(source, ())
                        if other != uid and a < until and b > since]
            row = dict(unknown)
            if source and not overlaps:
                if source not in by_source:
                    by_source[source] = {r["start"]: r for r in _quarter_actuals(
                        historical.get(source, ()), first, last, now)}
                row = dict(by_source[source].get(unknown["start"], unknown))
            # An ambiguous power remap or overlapping physical owner is not
            # repaired by assigning its kWh to an arbitrary logical owner.
            remap = any(epoch["start"] is not None and
                        since < datetime.fromisoformat(epoch["start"]) < until
                        for epoch in epochs)
            if (row["quality"] != "measured_power_integral" and meter
                    and not overlaps and not remap):
                if source not in power_cache:
                    spans = _power_spans(historical.get(source, ()), first, last)
                    power_cache[source] = (spans, [r[0] for r in spans])
                spans, edges = power_cache[source]
                blocks = _meter_gap_blocks(
                    historical, meter_epochs, uid, since, until, meter_claims,
                    overlaps, spans, edges, (), (), meter_cache,
                )
                energy, observed = _interval_power_evidence(spans, edges, since, until)
                for a, b, delta, _, _ in blocks:
                    already, seconds = _interval_power_evidence(spans, edges, a, b)
                    energy += delta-already
                    observed += (b-a).total_seconds()-seconds
                if blocks and abs(observed-(until-since).total_seconds()) < 0.001:
                    row.update(actual_energy_kwh=round(energy, 6),
                               actual_power_kw=round(energy*4, 6),
                               quality="measured_energy_delta")
            attributed, portions = None, []
            if (source or meter) and not overlaps and not remap:
                intervals = _confirmed_session_intervals(
                    receipts_by_charger.get(uid, ()), uid, since, until,
                )
                attributed = _exclusive_session_asset(intervals, since, until)
                if (attributed is None and intervals and source
                        and row["quality"] == "measured_power_integral"):
                    if source not in power_cache:
                        spans = _power_spans(historical.get(source, ()), first, last)
                        power_cache[source] = (spans, [r[0] for r in spans])
                    spans, edges = power_cache[source]
                    portions = _measured_asset_portions(
                        intervals, spans, edges, since, until,
                    )
                    owners = {part["asset_id"] for part in portions
                              if part["actual_energy_kwh"] > 0}
                    if len(owners) == 1 and None not in owners:
                        attributed = next(iter(owners))
                        portions = []
                    elif not (owners - {None}):
                        portions = []
            row.update(charger_id=uid, asset_id=attributed,
                       asset_provenance=("confirmed_closed_session" if attributed is not None
                                         else "unattributed_charger_actual"))
            if portions:
                if asset_id is not None:
                    portions = [part for part in portions if part["asset_id"] == asset_id]
                    if not portions:
                        continue
                    energy = round(sum(part["actual_energy_kwh"] for part in portions), 6)
                    row.update(asset_id=asset_id, asset_provenance="confirmed_closed_session",
                               actual_energy_kwh=energy, actual_power_kw=round(energy*4, 6))
                row["asset_portions"] = portions
                result.append(row)
            elif asset_id is None or asset_id == attributed:
                result.append(row)
    return result


def daily_costs(historical, bindings, configuration, first, last, quotes,
                receipts=(), active_sessions=None, *, energy_bindings=None,
                selected_chargers=None, session_partition=None, price_partition=None):
    """Project one civil day from native power and the original tariff intervals.

    Every physical span is counted once at Charger/Site, then attributed to
    an asset only on a confirmed session interval. No session-average
    proration, assumed idle, duplicated native ledger or current assignment.
    """
    cfg_chargers = {row["id"] for row in configuration["chargers"]}
    cfg_assets = {row["id"] for row in configuration["assets"]}
    groups = {"controller": {"site": _cost_bucket()}, "charger": {},
              "asset": {uid: _cost_bucket() for uid in cfg_assets}}
    if last <= first:
        return groups
    price_spans, price_edges = _price_partition(quotes, first, last, price_partition)
    sessions = {}
    for row in (*receipts, *(dict(row, charger_id=uid)
                              for uid, row in (active_sessions or {}).items())):
        if (row.get("ended_at") is not None
                and row.get("physical_stop_confirmed") is not True):
            continue
        try:
            a = datetime.fromisoformat(row["started_at"])
            b = datetime.fromisoformat(row["ended_at"]) if row.get("ended_at") else last
            if a.utcoffset() is None or b.utcoffset() is None:
                continue
            a, b = a.astimezone(timezone.utc), b.astimezone(timezone.utc)
            if a < b and a < last and b > first:
                # Anonymous confirmed sessions compete with assigned ones.
                sessions.setdefault(row["charger_id"], []).append((a, b, row.get("asset_id")))
                if row.get("asset_id") is not None:
                    groups["asset"].setdefault(row["asset_id"], _cost_bucket())
        except (KeyError, TypeError, ValueError, OverflowError):
            continue

    # A physical source may be reused sequentially, never charged twice for
    # overlapping historic claims. Keep the exclusive portions and disclose
    # ambiguous periods as missing coverage, without assigning an arbitrary owner.
    claims = _source_claims(bindings, first, last)
    energy_bindings = energy_bindings or {}
    meter_claims = _source_claims(energy_bindings, first, last)
    meter_cache = {}
    power_cache = {}

    def record_energy(bucket, energy, price, asset, uid, a, b):
        # Optional, ephemeral drilldown uses the VERY SAME physical pieces
        # counted at site/charger level. Never split a meter increment or
        # choose between overlapping session claims.
        session_bucket = None
        asset_bucket = None
        if session_partition is not None:
            matches = [row for row in session_partition.get(uid, ())
                       if row["first"] < b and row["last"] > a]
            if (len(matches) == 1 and matches[0]["first"] <= a
                    and b <= matches[0]["last"]):
                session_bucket = matches[0]["bucket"]
                session_bucket["observed_seconds"] += (b-a).total_seconds()
                if asset is not None and asset == matches[0]["asset_id"]:
                    asset_bucket = matches[0]["asset_bucket"]
                    asset_bucket["observed_seconds"] += (b-a).total_seconds()
        if asset is not None:
            groups["asset"][asset]["session_observed_seconds"] += (b-a).total_seconds()
        if energy == 0:
            return  # verified zero has no tariff requirement
        targets = [bucket]
        if session_bucket is not None:
            targets.append(session_bucket)
        if asset_bucket is not None:
            targets.append(asset_bucket)
        if asset is not None:
            targets.append(groups["asset"].setdefault(asset, _cost_bucket()))
        else:
            bucket["unattributed_energy_kwh"] += energy
        for target in targets:
            target["observed_energy_kwh"] += energy
            if price is None:
                target["unpriced_energy_kwh"] += energy
            else:
                key = (price.currency, price.basis)
                value = target["valuations"].setdefault(key, [0.0, 0.0])
                value[0] += energy*price.effective_price_per_kwh
                value[1] += energy
    for uid in sorted(cfg_chargers | set(bindings)):
        if selected_chargers is not None and uid not in selected_chargers:
            continue
        bucket = groups["charger"].setdefault(uid, _cost_bucket())
        epochs = bindings.get(uid, ()) or ({"start": None, "entity": None},)
        attribution = sessions.get(uid, ())
        owner_edges = sorted({edge for a, b, _ in attribution for edge in (a, b)
                              if first < edge < last} | {edge
                              for row in (session_partition or {}).get(uid, ())
                              for edge in (row["first"], row["last"]) if first < edge < last})
        for i, epoch in enumerate(epochs):
            start = max(first, datetime.fromisoformat(epoch["start"])) if epoch["start"] else first
            end = min(last, datetime.fromisoformat(epochs[i+1]["start"])) if i+1 < len(epochs) else last
            entity = epoch["entity"]
            if start >= end:
                continue
            # A retired charger's final None epoch is a deletion tombstone,
            # while a configured charger without a source is missing evidence.
            if not entity and uid not in cfg_chargers and i+1 == len(epochs):
                continue
            bucket["expected_seconds"] += (end-start).total_seconds()
            # Count each claimed asset interval once per physical charger,
            # even if the source is missing or another receipt competes.
            # Only exclusive, observed pieces below qualify as covered.
            edges = sorted({start, end} | {edge for a, b, _ in attribution
                                          for edge in (a, b) if start < edge < end})
            for left, right in zip(edges, edges[1:]):
                owners = {asset for a, b, asset in attribution
                          if asset is not None and a < right and b > left}
                for asset in owners:
                    groups["asset"][asset]["session_expected_seconds"] += (right-left).total_seconds()
            # A configured energy-only owner can independently prove exact
            # cumulative increments. Missing instantaneous power remains
            # unknown; the same meter-gap qualification as the chart applies.
            if entity not in power_cache:
                spans = _power_spans(historical.get(entity, ()) if entity else (), first, last)
                power_cache[entity] = (spans, [row[0] for row in spans])
            spans, span_edges = power_cache[entity]
            index = max(0, bisect_right(span_edges, start)-1)
            other_claims = [(a, b) for other, a, b in claims.get(entity, ()) if other != uid
                            and a < end and b > start]
            claim_edges = sorted({edge for a, b in other_claims for edge in (a, b)})
            blocks = _meter_gap_blocks(
                historical, energy_bindings.get(uid, ()), uid, start, end,
                meter_claims, other_claims, spans, span_edges, price_spans,
                attribution, meter_cache,
            )
            block_starts = [row[0] for row in blocks]
            block_edges = sorted({edge for a, b, *_ in blocks for edge in (a, b)})
            for a, b, energy, price, asset in blocks:
                bucket["observed_seconds"] += (b-a).total_seconds()
                record_energy(bucket, energy, price, asset, uid, a, b)
            for span_index in range(index, len(spans)):
                left, right, power = spans[span_index]
                if left >= end:
                    break
                a, b = max(left, start), min(right, end)
                if a >= b or power is None:
                    continue
                # Split at exact physical/session/tariff boundaries; the
                # measured power remains constant only inside this span.
                edges = sorted({a, b} | {
                    edge for edge in claim_edges[bisect_right(claim_edges, a):bisect_left(claim_edges, b)]
                } | {
                    edge for edge in owner_edges[bisect_right(owner_edges, a):bisect_left(owner_edges, b)]
                } | {
                    edge for edge in price_edges[bisect_right(price_edges, a):bisect_left(price_edges, b)]
                } | {
                    edge for edge in block_edges[bisect_right(block_edges, a):bisect_left(block_edges, b)]
                })
                for x, y in zip(edges, edges[1:]):
                    if any(left < y and right > x for left, right in other_claims):
                        continue
                    block_index = bisect_right(block_starts, x)-1
                    if block_index >= 0 and blocks[block_index][1] >= y:
                        continue  # this exact native meter increment was already counted
                    bucket["observed_seconds"] += (y-x).total_seconds()
                    asset = _exclusive_session_asset(attribution, x, y)
                    if power == 0 and session_partition is None and asset is None:
                        continue  # proven idle does not require a tariff
                    energy = power*(y-x).total_seconds()/3600
                    price_index = bisect_right(price_edges, x)-1
                    price = price_spans[price_index][2] if price_index >= 0 else None
                    record_energy(bucket, energy, price, asset, uid, x, y)
        _add_cost_bucket(groups["controller"]["site"], bucket)
    # Asset attribution completeness depends on all site observations, not
    # only the periods where an asset could already be identified.
    site = groups["controller"]["site"]
    for bucket in groups["asset"].values():
        bucket["expected_seconds"] = site["expected_seconds"]
        bucket["observed_seconds"] = site["observed_seconds"]
        bucket["unattributed_energy_kwh"] = site["unattributed_energy_kwh"]
        bucket["session_scope_seconds"] = site["expected_seconds"]
    # A fully observed zero-energy day is a real zero only if the currency
    # is known; it must not introduce a second basis into a charged period.
    known_prices = {(price.currency, price.basis) for _, _, price in price_spans if price}
    if len(known_prices) == 1:
        key = next(iter(known_prices))
        for owners in groups.values():
            for bucket in owners.values():
                if (bucket["expected_seconds"] > 0
                        and abs(bucket["expected_seconds"]-bucket["observed_seconds"]) < 0.001
                        and bucket["observed_energy_kwh"] == 0):
                    bucket["valuations"][key] = [0.0, 0.0]
    return groups


def session_day_partition(historical, bindings, configuration, first, last, quotes,
                          receipts, active_sessions, observed, energy_bindings,
                          *, price_partition=None):
    """One raw-day projection and session portions with explicit residuals.

    Historic aggregate archives do not fabricate raw session details. Each
    counted physical segment belongs to at most one non-overlapping session.
    Full-session meter/receipt totals remain separately available.
    """
    partition = {}
    for row in [*(row for row in receipts if row.get("physical_stop_confirmed") is True),
                *active_sessions.values(), *observed]:
        if row.get("physical_stop_confirmed") is False:
            continue  # recovery interval is not a confirmed physical session
        uid = row.get("charger_id")
        try:
            a = max(first, datetime.fromisoformat(row["started_at"]))
            b = min(last, datetime.fromisoformat(row["ended_at"])) if row.get("ended_at") else last
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if not uid or a >= b:
            continue
        bucket = _cost_bucket()
        bucket["expected_seconds"] = (b-a).total_seconds()
        asset_bucket = _cost_bucket()
        asset_bucket["expected_seconds"] = (b-a).total_seconds()
        partition.setdefault(uid, []).append({
            "first": a, "last": b, "bucket": bucket,
            "asset_id": row.get("asset_id"), "asset_bucket": asset_bucket,
            "key": (uid, row["started_at"], row.get("ended_at")),
        })
    raw = daily_costs(historical, bindings, configuration, first, last, quotes,
                      receipts, active_sessions, energy_bindings=energy_bindings,
                      session_partition=partition, price_partition=price_partition)
    day = first.isoformat()[:10]
    bounds = {day: (first, last)}
    groups = civil_period_costs(bounds, {day: raw})
    def summarize(bucket):
        scope = {"controller": {"site": bucket}, "charger": {}, "asset": {}}
        return civil_period_costs(bounds, {day: scope})["controller"]["site"]["today"]
    details = {}
    by_charger, by_asset, all_portions = {}, {}, []
    for uid, rows in partition.items():
        for row in rows:
            portion = summarize(row["bucket"])
            asset_portion = summarize(row["asset_bucket"]) if row["asset_id"] is not None else None
            details[row["key"]] = {"physical": portion, "asset": asset_portion}
            by_charger.setdefault(uid, []).append(portion)
            all_portions.append(portion)
            if asset_portion is not None:
                by_asset.setdefault(row["asset_id"], []).append(asset_portion)
    # Same native partition, exact signed covered subtotal, no prorating.
    residual = {"controller": {"site": _cost_remainder(groups["controller"]["site"]["today"], all_portions)},
                "charger": {}, "asset": {}}
    for kind, mapped in (("charger", by_charger), ("asset", by_asset)):
        for uid, periods in groups[kind].items():
            residual[kind][uid] = _cost_remainder(periods["today"], mapped.get(uid, ()))
    return {"groups": groups, "session_portions": details, "session_reconciliation": residual}


def civil_period_costs(days, available, periods=None, *, incomplete_days=(),
                       entry_created_at=None):
    """Merge day evidence using one valuation path for all requested periods."""
    if not days:
        return {}
    today = next(reversed(days))
    if periods is None:
        periods = {
            "today": [today],
            "month": [day for day in days if day[:7] == today[:7]],
            "year": list(days),
        }
    # A real native config-entry creation timestamp is lifecycle evidence,
    # not proof that older Recorder data is absent or never monitored.
    # Keep full civil totals and their original completeness semantics.
    created = (entry_created_at if isinstance(entry_created_at, datetime)
               and entry_created_at.utcoffset() is not None else None)
    owners = {"controller": {"site"}, "charger": set(), "asset": set()}
    for day in available.values():
        for kind, values in day.items():
            owners[kind].update(values)
    # Calendar boundaries and projected-day presence are independent of
    # owner attribution. Compute once per period; keep owner coverage separate.
    period_context = {}
    for period, keys in periods.items():
        present_keys = [day for day in keys if day in available]
        partial_days = sum(day in incomplete_days for day in keys)
        before_entry = [day for day in keys if created is not None and days[day][1] <= created]
        missing_before = sum(day not in available for day in before_entry)
        lifecycle = {
            "entry_created_at": created.isoformat() if created is not None else None,
            "days_before_entry_creation": len(before_entry) if created is not None else None,
            "missing_days_before_entry_creation": missing_before if created is not None else None,
            "missing_days_since_entry_creation": len(keys)-len(present_keys)-missing_before if created is not None else None,
        }
        period_context[period] = (keys, present_keys, partial_days, lifecycle)
    result = {kind: {} for kind in owners}
    for kind, ids in owners.items():
        for uid in ids:
            result[kind][uid] = {}
            for period, (keys, present_keys, partial_days, lifecycle) in period_context.items():
                bucket = _cost_bucket()
                present = len(present_keys)
                observed_days = full_observation_days = 0
                for day in present_keys:
                    daily = available[day].get(kind, {}).get(uid)
                    if daily is not None:
                        _add_cost_bucket(bucket, daily)
                    elif kind == "asset":
                        site = available[day]["controller"]["site"]
                        bucket["expected_seconds"] += site["expected_seconds"]
                        bucket["observed_seconds"] += site["observed_seconds"]
                        bucket["unattributed_energy_kwh"] += site["unattributed_energy_kwh"]
                    # "Checked" means a projected day exists, even if its
                    # Recorder evidence is empty. Keep the two distinct.
                    coverage = daily if daily is not None else (
                        available[day]["controller"]["site"] if kind == "asset" else None
                    )
                    if coverage is not None and coverage["observed_seconds"] > 0:
                        observed_days += 1
                        if (day not in incomplete_days and coverage["expected_seconds"] > 0
                                and abs(coverage["expected_seconds"]-coverage["observed_seconds"]) < 0.001):
                            full_observation_days += 1
                values = bucket["valuations"]
                # Idle days have zero monetary impact and cannot make a
                # charged period mixed merely because their quote basis differs.
                charged_values = {key: value for key, value in values.items() if value[1] > 0}
                values = charged_values or values
                currency, basis = next(iter(values)) if len(values) == 1 else (None, None)
                covered_cost, covered_energy = values[(currency, basis)] if currency else (None, None)
                complete = (present == len(keys) and not partial_days
                            and abs(bucket["expected_seconds"]-bucket["observed_seconds"]) < 0.001
                            and bucket["unpriced_energy_kwh"] < 0.000001
                            and (kind != "asset" or bucket["unattributed_energy_kwh"] < 0.000001)
                            and bucket["expected_seconds"] > 0)
                coverage_reasons = []
                if present != len(keys):
                    coverage_reasons.append("HISTORY_DAYS_MISSING")
                if partial_days:
                    coverage_reasons.append("ARCHIVE_SLICES_MISSING")
                if bucket["expected_seconds"] <= 0:
                    coverage_reasons.append("NO_MONITORED_INTERVAL")
                elif bucket["expected_seconds"]-bucket["observed_seconds"] > 0.001:
                    coverage_reasons.append("PHYSICAL_OBSERVATION_GAPS")
                if bucket["unpriced_energy_kwh"] >= 0.000001:
                    coverage_reasons.append("TARIFF_COVERAGE_GAPS")
                if kind == "asset" and bucket["unattributed_energy_kwh"] >= 0.000001:
                    coverage_reasons.append("ASSET_ATTRIBUTION_UNRESOLVED")
                if len(values) > 1:
                    coverage_reasons.append("MIXED_PRICE_BASIS_OR_CURRENCY")
                row = {
                    "monitoring_lifecycle": dict(lifecycle),
                    "coverage_reasons": coverage_reasons,
                    "start": days[keys[0]][0].isoformat(),
                    "end": days[keys[-1]][1].isoformat(),
                    "days_available": present, "days_expected": len(keys),
                    "days_partial": partial_days,
                    "days_with_observations": observed_days,
                    "days_with_full_observations": full_observation_days,
                    "cost": round(covered_cost, 6) if complete and covered_cost is not None else None,
                    "covered_cost": round(covered_cost, 6) if covered_cost is not None else None,
                    "covered_energy_kwh": round(covered_energy, 6) if covered_energy is not None else None,
                    "observed_energy_kwh": round(bucket["observed_energy_kwh"], 6),
                    "unpriced_energy_kwh": round(bucket["unpriced_energy_kwh"], 6),
                    "unattributed_energy_kwh": round(bucket["unattributed_energy_kwh"], 6),
                    "observed_seconds": round(bucket["observed_seconds"], 3),
                    "expected_seconds": round(bucket["expected_seconds"], 3),
                    "currency": currency, "basis": basis,
                    "average_price_per_kwh": round(covered_cost/covered_energy, 6)
                        if covered_cost is not None and covered_energy else None,
                    "quality": ("qualified_reference_estimate" if complete and currency else
                                "no_charging" if complete and not values else
                                "mixed_price_basis_or_currency" if len(values) > 1 else
                                "partial_coverage" if present else "history_pending"),
                }
                if kind == "asset":
                    scoped = bucket["session_scope_seconds"]
                    expected = bucket["session_expected_seconds"]
                    observed = bucket["session_observed_seconds"]
                    scope_complete = (present == len(keys) and not partial_days
                                      and scoped > 0 and abs(scoped-bucket["expected_seconds"]) < 0.001)
                    row["confirmed_session_coverage"] = {
                        "expected_seconds": round(expected, 3),
                        "observed_seconds": round(observed, 3),
                        "scope_complete": scope_complete,
                        "quality": ("unknown" if scoped <= 0 else
                                    "partial_confirmed_sessions" if not scope_complete or expected-observed > 0.001 else
                                    "no_confirmed_sessions" if expected <= 0 else "complete_confirmed_sessions"),
                    }
                result[kind][uid][period] = row
    return result


def _cost_remainder(total, rows, *, unattributed=False):
    """Compare only observed and compatibly valued pieces of one partition."""
    known = [row for row in rows if row.get("observed_seconds", 0) > 0]
    if total.get("observed_seconds", 0) <= 0:
        return {"energy_kwh": None, "covered_cost": None, "quality": "history_pending"}
    energy = total["observed_energy_kwh"]-sum(r["observed_energy_kwh"] for r in known)
    if abs(energy) < 0.00001:
        energy = 0.0
    signature = (total.get("currency"), total.get("basis"))
    valued = [r for r in known if r.get("covered_cost") is not None]
    compatible = (total.get("covered_cost") is not None and signature[0]
                  and all((r.get("currency"), r.get("basis")) == signature
                          or r.get("covered_energy_kwh") == 0 for r in valued)
                  and all(r.get("covered_cost") is not None
                          or abs(r["observed_energy_kwh"]-r["unpriced_energy_kwh"]) < 0.00001
                          for r in known))
    remainder = total["covered_cost"]-sum(r["covered_cost"] for r in valued) if compatible else None
    if remainder is not None and abs(remainder) < 0.00001:
        remainder = 0.0
    return {"energy_kwh": round(energy, 6),
            "covered_cost": round(remainder, 6) if remainder is not None else None,
            "currency": signature[0] if compatible else None,
            "basis": signature[1] if compatible else None,
            "quality": ("reconciled_observed_energy" if energy == 0 else
                        "unattributed_energy" if unattributed and energy > 0 else
                        "unreconciled_observed_energy")}


def period_cost_reconciliation(period_costs):
    """Same-snapshot site reconciliation; owner dimensions are alternatives."""
    result = {}
    for period, site in period_costs.get("controller", {}).get("site", {}).items():
        result[period] = {}
        for kind in ("asset", "charger"):
            rows = [periods[period] for periods in period_costs.get(kind, {}).values()
                    if period in periods]
            result[period][kind] = _cost_remainder(site, rows, unattributed=kind == "asset")
    return result


async def read_recorder_samples(hass, first, end, entities):
    """Exact native Recorder range, without a second history authority."""
    from homeassistant.components.recorder import get_instance, history

    return await get_instance(hass).async_add_executor_job(
        history.get_significant_states,
        hass, first, end, list(entities), None, True, False, False, False, False,
    )


async def read_actual_history(hass, configuration, start, end, *,
                              charger_id=None, asset_id=None,
                              session_receipts=(), price_slots=(),
                              include_valuations=False, power_bindings=None,
                              include_observed_sessions=False, active_sessions=None,
                              tariff_entity=None, energy_bindings=None, tariff_bindings=None,
                              financial_days=None, as_of=None, include_quarters=True,
                              read_samples=None, include_retired_chargers=False, include_session_partition=False,
                              record_performance=None, record_duration=None):
    """Query native Recorder once; background finance need not build graph rows."""
    now = as_of or datetime.now(timezone.utc)
    first, last = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
    if last <= first or last-first > timedelta(hours=49):
        raise ValueError("historical view must be bounded to two civil days (<=49h)")
    history_end = min(last, now)
    history_first = min(first, history_end-timedelta(hours=48)) if include_observed_sessions else first
    active_sessions = {uid: {**row, "charger_id": uid}
                       for uid, row in (active_sessions or {}).items()}

    bindings = (power_bindings if power_bindings is not None else
                {c["id"]: [{"start": None, "entity": c.get("power_entity")}]
                 for c in configuration["chargers"]})
    energy_bindings = (energy_bindings if energy_bindings is not None else
                       {c["id"]: [{"start": None, "entity": c.get("energy_entity")}]
                        for c in configuration["chargers"]})
    selected = [c["id"] for c in configuration["chargers"]
                if charger_id is None or c["id"] == charger_id]
    if charger_id is not None and charger_id in bindings and not selected:
        selected = [charger_id]

    if financial_days is not None or (include_retired_chargers and charger_id is None):
        selected = sorted(set(selected) | set(bindings))

    # Avoid scanning years of irrelevant receipts in each measured quarter
    # or tariff partition. All overlapping owners remain in scope, including
    # ambiguous attribution and previously deleted logical assets.
    session_receipts = [
        row for row in session_receipts
        if row.get("charger_id") in selected
        and row.get("continuity_quality") != "unknown"
        and receipt_overlaps(row, history_first, history_end)
    ]

    # Capture HA-owned metadata on its loop before dispatching pure work.
    tariff_context = SimpleNamespace(config=SimpleNamespace(
        time_zone=getattr(hass.config, "time_zone", None)))
    stage_timings = []

    def measure(operation, function, *args):
        started = perf_counter()
        try:
            return function(*args)
        finally:
            stage_timings.append((operation + "_worker", perf_counter() - started))

    async def project(function, *args):
        """One worker for dependent projections; no intermediate loop resumes."""
        submitted = perf_counter()
        finished = []

        def work():
            entered = perf_counter()
            try:
                return function(*args)
            finally:
                finished.append((entered, perf_counter(), tuple(stage_timings)))

        try:
            return await hass.async_add_executor_job(work)
        finally:
            resumed = perf_counter()
            if record_duration is not None:
                record_duration("history_executor", resumed - submitted)
                # A cancelled await may precede worker completion. Do not
                # publish a partial stage breakdown or invent a resume delay.
                if finished and finished[0][1] <= resumed:
                    entered, ended, stages = finished[0]
                    record_duration("history_executor_queue", entered - submitted)
                    record_duration("history_executor_worker", ended - entered)
                    record_duration("history_executor_resume", max(0.0, resumed - ended))
                    for operation, elapsed in stages:
                        record_duration(operation, elapsed)
            elif record_performance is not None:
                record_performance("history_executor", submitted)

    def reply(rows, quality, historical=None):
        if not include_valuations and not include_observed_sessions and financial_days is None:
            return rows, quality
        quotes = price_slots
        # Tariff normalization may parse a full native day at every recorded
        # price update. Keep it off the HA event loop just like meter history.
        # The parser only needs the site's timezone, not live HA state.
        if historical is not None and (tariff_bindings is not None or tariff_entity):
            if tariff_bindings is not None:
                quotes = measure("history_tariff_projection", _quotes_at_binding,
                    tariff_context, historical, tariff_bindings.get("site", ()), tariff_entity,
                    price_slots, history_first, history_end)
            else:
                quotes = measure("history_tariff_projection", _historical_reference_quotes,
                    tariff_context, historical, tariff_entity, price_slots, history_first, history_end)
        # All dependent projections use the same normalized tariff boundaries.
        # This is local to the exact Recorder reply, never a live-price cache.
        price_partition = (_price_partition(quotes, history_first, history_end)
                           if historical is not None else None)
        day_projection = None
        if financial_days is not None:
            # Computation is independent of physical control and off the HA
            # event loop; the raw data came from this same Recorder query.
            def project_days():
                return {
                    day: daily_costs(
                        historical or {}, bindings, configuration, a, min(b, history_end),
                        quotes if historical is not None else (), session_receipts, active_sessions,
                        energy_bindings=energy_bindings, price_partition=price_partition,
                    )
                    for day, (a, b) in financial_days.items()
                    if history_first <= a <= b <= history_end
                }
            day_projection = measure("history_day_projection", project_days)
            if not include_valuations and not include_observed_sessions:
                return rows, quality, day_projection
        def project_sessions():
            # Pure Recorder projections can be CPU-heavy with frequent power
            # samples; never occupy the HA event loop or its physical guards.
            valued = {}
            metrics = _receipt_view_metrics(
                historical, bindings, selected, history_first, history_end, now,
                session_receipts, active_sessions, quotes, asset_id, energy_bindings,
                price_partition=price_partition,
            )
            if include_valuations and historical is not None and quotes:
                for receipt in session_receipts:
                    charger = receipt.get("charger_id")
                    if (charger not in selected
                            or charger_id is not None and charger_id != charger
                            or asset_id is not None and asset_id != receipt.get("asset_id")):
                        continue
                    try:
                        started = datetime.fromisoformat(receipt["started_at"])
                        ended = datetime.fromisoformat(receipt["ended_at"])
                        if (started.utcoffset() is None or ended.utcoffset() is None
                                or started < first or ended > min(last, now)):
                            continue
                    except (KeyError, ValueError, TypeError, OverflowError):
                        continue
                    key = (charger, receipt["started_at"], receipt["ended_at"])
                    metric = metrics.get(key, {})
                    evidence = _estimated_session_variable_cost(receipt, metric, quotes, now)
                    if evidence is not None:
                        valued[key] = evidence
            if not include_observed_sessions:
                return (rows, quality, valued)
            observed = (_observed_session_rows(
                historical, bindings, selected, history_first, history_end, now,
                session_receipts, active_sessions, quotes, energy_bindings,
                price_partition=price_partition,
            ) if asset_id is None else [])
            result = (rows, quality, valued, observed, metrics)
            if include_session_partition:
                result += (session_day_partition(historical, bindings, configuration, first, history_end, quotes,
                            session_receipts, active_sessions, observed, energy_bindings,
                            price_partition=price_partition),)
            return result

        if historical is None:
            result = ((rows, quality, {}, [], {}) if include_observed_sessions
                      else (rows, quality, {}))
            if include_session_partition:
                result += (None,)
        else:
            result = measure("history_session_projection", project_sessions)
        return (*result, day_projection) if financial_days is not None else result
    async def empty_reply(quality):
        # Missing/future-only graph reads need no worker. Financial empty
        # buckets still use the same pure projection as a populated result.
        if financial_days is not None:
            return await project(reply, [], quality)
        return reply([], quality)

    if not selected:
        return await empty_reply("NO_MATCHING_CHARGER")
    if history_first >= history_end:
        return await empty_reply("FUTURE_ONLY")
    # Include only sources actually bound during the requested interval.
    # A native source shared between roles is queried once.
    entities = set()
    for uid in selected:
        for epochs in (bindings, energy_bindings):
            entities.update(_bound_entities(epochs.get(uid, ()), history_first, history_end))
    if not entities:
        return await empty_reply("POWER_METER_NOT_CONFIGURED")
    if include_observed_sessions or include_valuations or financial_days is not None:
        entities.update(_bound_entities((tariff_bindings or {}).get("site", ()),
                                        history_first, history_end))
        if tariff_bindings is None and tariff_entity:
            entities.add(tariff_entity)
    entities = sorted(entities)
    if "recorder" not in hass.config.components:
        return await empty_reply("RECORDER_NOT_LOADED")
    try:
        # The runtime can share an identical in-flight native query. The
        # projection still uses its own exact as-of, owner and binding scope.
        query_end = min(now, history_end+timedelta(microseconds=1))
        if read_samples is None:
            historical = await read_recorder_samples(hass, history_first, query_end, entities)
        else:
            historical = await read_samples(history_first, query_end, entities)
        # The same exact samples feed all projections. Their lazy indexes
        # live only until this read completes, including off-loop work.
        historical = {entity: _RecorderSamples(states, (history_first, history_end))
                      for entity, states in historical.items()}
    except (ImportError, RuntimeError, ValueError, OSError, KeyError):
        return await empty_reply("RECORDER_UNAVAILABLE")
    def project_history():
        if financial_days is not None and not include_valuations and not include_observed_sessions:
            return reply([], "FINANCIAL_DAY", historical)
        if first >= now:
            return reply([], "FUTURE_ONLY", historical)
        if not include_quarters:
            # Session-only reads never calculate unused chart rows. Keep raw
            # absence explicit, distinct from retained aggregate statistics.
            quality = ("SESSION_HISTORY" if any(row.states for row in historical.values())
                       else "NO_RECORDER_SAMPLES") if include_retired_chargers else "QUARTERS_NOT_REQUESTED"
            return reply([], quality, historical)
        # The same bounded Recorder evidence feeds both measured and exact
        # energy-reconciled quarters, off the HA event loop.
        result = measure("history_quarter_projection",
            reconciled_quarter_history, historical, bindings, energy_bindings, selected,
            session_receipts, asset_id, first, last, now,
        )
        if not result:
            return reply([], (
                "NO_CONFIRMED_ASSET_HISTORY" if asset_id is not None
                else "NO_RECORDED_QUARTERS"
            ), historical)
        if any(row["quality"] not in ("measured_power_integral", "measured_energy_delta")
               for row in result):
            return reply(result, "INCOMPLETE_POWER_HISTORY", historical)
        if any(row["quality"] == "measured_energy_delta" for row in result):
            return reply(result, "MEASURED_ENERGY_HISTORY", historical)
        return reply(result, "MEASURED_POWER_HISTORY", historical)

    return await project(project_history)
